"""metadata/left-out.json (dvbgen/left_out.py): the lines of the feeds that are not for the lists."""
import json

from dvbgen import feed, layout, left_out, network_pages, networks, provenance, region_ids, report, report_pages, run_numbers
from dvbgen.__main__ import main
from dvbgen.combine import Config, combine
from dvbgen.formats import satxml
from dvbgen.model import TERRESTRIAL, Network, Observation, TerrestrialTransponder, Transponder
from dvbgen.official import network_feed


def folders(tmp_path):
	(tmp_path / "feeds").mkdir()
	(tmp_path / "net" / "terrestrial").mkdir(parents=True)
	lines = [Observation("x", 192, "Astra", Transponder(f, 0, 27500000, 3, 1, 2), status=s) for f, s in ((11700000, None), (12600000, "test"))]
	feed.write(str(tmp_path / "feeds" / "x.json"), lines, "x", "2026-12-22")
	sites = [network_feed.make_line(TERRESTRIAL, "PL", name, {"centre_frequency": 546000000}) for name in ("Alfa", "Beta", "Gamma")]
	sites[1].status, sites[1].note, sites[2].status = "inactive", "no licence in force", "data"
	network_feed.write(str(tmp_path / "net" / "terrestrial" / "pl-uke.json"), sites, "pl-uke", TERRESTRIAL, "2026-12-22")
	return ["left-out", "--feeds", str(tmp_path / "feeds"), "--network-feeds", str(tmp_path / "net"), "--out", str(tmp_path / "out.json")]


def test_the_file_has_every_line_with_a_status(tmp_path, capsys):
	args = folders(tmp_path)
	assert main(args) == 0
	assert capsys.readouterr().out == ("Lines of the feeds that are not for the lists: 3 (data 1, inactive 1, test 1), in "
		"[left-out.json](left-out.json)\n")
	text = (tmp_path / "out.json").read_text()
	data = json.loads(text)
	assert data["count"] == {"pl-uke": {"data": 1, "inactive": 1}, "x": {"test": 1}} and set(data["statuses"]) >= {"data", "test"}
	assert [(line["source"], line["delivery"], line["status"], line.get("note")) for line in data["lines"]] == [
		("pl-uke", "terrestrial", "inactive", "no licence in force"), ("pl-uke", "terrestrial", "data", None), ("x", "satellite", "test", None)]
	assert len(text.splitlines()) == 2 + 3 + 1
	main(args)
	assert (tmp_path / "out.json").read_text() == text
	assert layout.place(left_out.NAME) == "metadata/left-out.json"


def test_a_feed_that_can_not_be_read_is_named_and_does_not_stop_the_run(tmp_path, capsys):
	args = folders(tmp_path)
	(tmp_path / "feeds" / "bad.json").write_text("{")
	assert main(args) == 0
	assert "bad.json: not readable" in capsys.readouterr().err
	(tmp_path / "empty").mkdir()
	assert main(["left-out", "--feeds", str(tmp_path / "empty"), "--out", str(tmp_path / "none.json")]) == 0
	assert capsys.readouterr().out.strip().endswith(": none") and json.loads((tmp_path / "none.json").read_text())["lines"] == []


# --- on the report pages ---

def tp(mhz, pol=0, sr=30000000):
	return Transponder(mhz * 1000, pol, sr, 3, 1, 2)


def test_a_satellite_line_with_a_status_is_on_the_page_of_its_position_once(tmp_path):
	"""The list has 12399 H; the vote leaves out 10747 H (one source); the feeds say what the other lines are."""
	(tmp_path / "feeds").mkdir()
	(tmp_path / "rows").mkdir()
	normal = [Observation(s, -8, "0.8W Thor", tp(f)) for s, f in (("a", 12399), ("b", 12399), ("a", 10747))]
	other = [("x", -8, tp(10804), "unlisted", None), ("y", -10, tp(10805), "feed", "news and sports links"),  # one transponder of two sources
		("x", -8, tp(12399), "unlisted", None), ("x", -8, tp(10747), "inactive", None),  # in the list; in that part already
		("x", -8, tp(11000, 1), "test", None), ("x", 500, tp(11100), "implausible", "a position without a satellite")]
	for name in ("x", "y"):
		feed.write(str(tmp_path / "feeds" / f"{name}.json"), [Observation(s, p, "S", t, status=st, note=n) for s, p, t, st, n in other if s == name],
			name, "2026-12-22")
	with report_pages.collecting(tmp_path / "rows"):
		result = combine(normal, Config(weights={"a": 1, "b": 1}, min_sources=99, single_source_weight=2))
		report.markdown(result)
		(tmp_path / "satellites.xml").write_text(satxml.format(result.satellites))
		assert report.finish(result.satellites)
		before = report.numbers()
		assert main(["left-out", "--feeds", str(tmp_path / "feeds"), "--out", str(tmp_path / "left-out.json")]) == 0
		assert left_out.main([str(tmp_path)]) == 0
		page = report_pages.collected("satellites", "0.8w")["left_out"]
		assert page.rows == [["0.8W Ku (-8)", "10747 H 30000 DVB-S2 8PSK 3/4", "too few sources: weight 1, needed 2", "a: 1"],
			["0.8W Ku (-8)", "10804 H 30000 DVB-S2 8PSK 3/4", "unlisted: the source shows it, but leaves it out of the list it publishes; "
				"feed: temporary use (news and sports links) (news and sports links)", "x, y"],
			["0.8W Ku (-8)", "11000 V 30000 DVB-S2 8PSK 3/4", "test: a test signal", "x"]]
		assert report_pages.collected("satellites", "50.0e")["left_out"].rows[0][2].startswith("implausible: ")
		after = report.numbers()
		assert (before["left_out"], after["left_out"]) == (1, 4) and sum(after["left_out_why"].values()) == 4
		assert after["left_out_why"] == {"too few sources": 1, "unlisted": 1, "test": 1, "implausible": 1}
		report_pages.write(str(tmp_path))
	assert "## Not in the list (3)" in (tmp_path / "reports" / "satellites" / "0.8w.md").read_text()


def test_a_region_line_with_a_status_is_on_the_page_of_its_country(tmp_path):
	"""Alfa has a region, Beta is part of the list of the country, Gamma has nothing in the lists."""
	(tmp_path / "net" / "terrestrial").mkdir(parents=True)
	(tmp_path / "rows").mkdir()
	nets = [Network("PL-allchannelsinuse", "Poland: channels in use", "POL", 5, [TerrestrialTransponder(474000000), TerrestrialTransponder(490000000)]),
		Network("PL-alfa", "Alfa", "POL", 5, [TerrestrialTransponder(474000000)])]
	(tmp_path / "terrestrial.xml").write_text(networks.write(TERRESTRIAL, nets), encoding="utf-8")
	region_ids.write(str(tmp_path / "terrestrial-regions.json"), nets, {n.key: f"pl:{i}" for i, n in enumerate(nets)}, {nets[0].key: ["PL-alfa", "PL-beta"]})
	provenance.write(str(tmp_path / "terrestrial-provenance.json"), [{"network": "PL-allchannelsinuse", "name": nets[0].name, "transponder": "490 MHz",
		"sources": ["pl-uke"], "sites": [{"network": "PL-beta", "name": "Beta", "sources": ["pl-uke"]}]}])
	lines = []
	for name, mhz, st in (("Alfa", 474, "data"), ("Alfa", 482, "inactive"), ("Alfa", 506, "planned"), ("Beta", 490, "data"), ("Beta", 498, "planned"),
			("Gamma", 474, "regional")):
		lines.append(network_feed.make_line(TERRESTRIAL, "PL", name, {"centre_frequency": mhz * 1000000}))
		lines[-1].status = st
	network_feed.write(str(tmp_path / "net" / "terrestrial" / "pl-uke.json"), lines, "pl-uke", TERRESTRIAL, "2026-12-22")
	with report_pages.collecting(tmp_path / "rows"):
		network_pages.put(TERRESTRIAL, "left_out", network_pages.LEFT_OUT_COLUMNS, [("PL-alfa", ["Alfa (PL-alfa)", "482 MHz", "too few sources: x", "y"])])
		run_numbers.note("terrestrial", left_out={"too_few_sources": 1}, lines=3)
		assert main(["left-out", "--feeds", str(tmp_path / "none"), "--network-feeds", str(tmp_path / "net"), "--out", str(tmp_path / "left-out.json")]) == 0
		assert left_out.main([str(tmp_path)]) == 0
		rows = report_pages.collected("terrestrial", "pl")["left_out"].rows
		numbers = run_numbers.numbers("terrestrial")
	assert [(r[0], r[1], r[2].split(":")[0], r[3]) for r in rows] == [("Alfa (PL-alfa)", "482 MHz", "too few sources", "y"),
		("Alfa (PL-alfa)", "506 MHz", "planned", "pl-uke"),
		("Beta (PL-beta), now in Poland: channels in use (PL-allchannelsinuse)", "498 MHz", "planned", "pl-uke"),
		("Gamma (PL-gamma), not in the list", "474 MHz", "regional", "pl-uke")]
	assert numbers["left_out"] == {"too_few_sources": 1, "planned": 2, "regional": 1} and numbers["lines"] == 3
	assert sum(numbers["left_out"].values()) == len(rows)
