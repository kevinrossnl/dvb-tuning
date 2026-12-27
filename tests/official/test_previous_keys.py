"""The network keys of the previous list (dvbgen/names.py with_known_keys): the retention must meet every network of
the list of before under its own key. A key computed from the name is another one for a name without Latin letters and
for a name the names file gives with another country than its source."""
import json
from pathlib import Path

from dvbgen import __main__ as cli, names, networks, region_ids, regions
from dvbgen.formats import networkxml
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder
from dvbgen.official import network_feed

from test_regions import CONFIG, line

ROOT = Path(__file__).resolve().parents[2]
PRATTELN = [{"key": "AT-ggapratteln", "name": "GGA Pratteln (AT)", "countrycode": "CHE", "flags": 9},
	{"key": "CH-ggapratteln", "name": "GGA Pratteln (CH)", "countrycode": "CHE", "flags": 9}]


def back(nets, delivery, tmp_path):
	path = tmp_path / "list.xml"
	path.write_text(networks.write(delivery, nets), encoding="utf-8")
	return networkxml.read(str(path), delivery)


def test_a_provider_with_another_country_than_its_key_comes_back_with_its_key(tmp_path):
	nets = [Network(e["key"], e["name"], "CHE", 9, [CableTransponder(306000, 6900000)]) for e in PRATTELN]
	read = back(nets, CABLE, tmp_path)
	assert read[0].key != "AT-ggapratteln"  # what the reader makes of the name
	assert sorted(n.key for n in names.with_known_keys(read, PRATTELN)) == ["AT-ggapratteln", "CH-ggapratteln"]
	twice = PRATTELN + [{"key": "CH-other", "name": "GGA Pratteln (AT)", "countrycode": "CHE", "flags": 9}]
	assert names.with_known_keys(read, twice)[0].key == read[0].key  # a name listed twice says nothing


def test_the_regions_file_of_the_run_before_wins(tmp_path):
	nets = [Network("RU-amurskayaoblastallsites", "Russia: Амурская область, all sites", "RUS", 5, [TerrestrialTransponder(546000000)])]
	run = tmp_path / "terrestrial-regions.json"
	region_ids.write(str(run), nets, {nets[0].key: "ru:area:amurskayaoblast"})
	read = names.with_known_keys(back(nets, TERRESTRIAL, tmp_path), [], region_ids.read_run(str(run)))
	assert [n.key for n in read] == ["RU-amurskayaoblastallsites"]
	assert region_ids.read_run(str(tmp_path / "none.json")) == []


def test_area_lists_with_cyrillic_names_keep_their_names_run_after_run(tmp_path, monkeypatch):
	"""The runs of 2026-12-22: the second run gave "Russia: ..., all sites" twice, with the key in the name."""
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	src = tmp_path / "oe.xml"
	src.write_text(networks.write(TERRESTRIAL, [Network("DK-copenhagen", "Copenhagen", "DNK", 5, [TerrestrialTransponder(482000000)])]),
		encoding="utf-8")
	(tmp_path / "feeds" / "terrestrial").mkdir(parents=True)
	network_feed.write(str(tmp_path / "feeds" / "terrestrial" / "ru-rtrs.json"),
		[line("RU", "Bogatishchevo", 546, "Московская область"), line("RU", "Kimovsk", 554, "Тульская область")], "ru-rtrs", TERRESTRIAL, "2026-12-22")
	settings = tmp_path / "regions.json"
	settings.write_text(json.dumps(dict(CONFIG, countries={"RU": {"fold": True, "main_channels": None, "areas": "feed"}})), encoding="utf-8")
	want = None
	for run in range(3):
		out = tmp_path / f"terrestrial-{run}.xml"
		args = ["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={src}:1.5", "--feeds", str(tmp_path / "feeds"),
			"--regions", str(settings), "--out", str(out), "--regions-out", str(tmp_path / f"regions-{run}.json")]
		if run:
			args += ["--previous", str(tmp_path / f"terrestrial-{run - 1}.xml"), "--previous-regions", str(tmp_path / f"regions-{run - 1}.json")]
		assert cli.main(args) == 0
		got = [n.name for n in networkxml.read(str(out), TERRESTRIAL)]
		want = want or got
		assert got == want
	assert "Russia: Московская область, all sites (Europe DVB-T)" in want and "Russia: Тульская область, all sites (Europe DVB-T)" in want


def test_the_results_run_gives_the_file_of_the_run_before():
	workflow = (ROOT / ".github" / "workflows" / "results.yml").read_text(encoding="utf-8")
	compare = (ROOT / "scripts" / "results" / "compare.sh").read_text(encoding="utf-8")
	assert 'open/previous-$f-' in workflow and "regions" in workflow
	assert '--previous-regions "$S/previous-$f-regions.json"' in compare


def renamed_run(tmp_path, before, now, entry, state=None, regions_file=True):
	"""One run of cables.xml in which the provider before (Network) is now called now (Network) in its source; entry: its entry in
	region-ids.json; state: the days of the lines that were missing already, under the key of before. -> {name: [MHz]}, the state."""
	write = lambda name, data: (tmp_path / name).write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
	write("before.xml", networks.write(CABLE, [before]))
	write("source.xml", networks.write(CABLE, [now]))
	write("ids.json", {"about": "", "format": 1, "regions": [entry]})
	write("state.json", {"missing": state or []})
	if regions_file:
		region_ids.write(str(tmp_path / "regions-before.json"), [before], {before.key: entry["id"]}, what="cables.xml")
	assert cli.main(["networks", "--delivery", "cable", "--source", f"cablesxml:oe-alliance={tmp_path / 'source.xml'}:2",
		"--previous", str(tmp_path / "before.xml"), "--state", str(tmp_path / "state.json"), "--state-out", str(tmp_path / "state-out.json"),
		"--region-ids", str(tmp_path / "ids.json"), "--previous-regions", str(tmp_path / "regions-before.json"),
		"--regions-out", str(tmp_path / "regions.json"), "--out", str(tmp_path / "out.xml"), "--report", str(tmp_path / "report.md")]) == 0
	rows = region_ids.read_run(str(tmp_path / "regions.json"))
	assert [r["id"] for r in rows] == [entry["id"]] and not any(r.get("kept") for r in rows)
	return ({n.name: [t.frequency // 1000 for t in n.transponders] for n in networkxml.read(str(tmp_path / "out.xml"), CABLE)},
		json.loads((tmp_path / "state-out.json").read_text(encoding="utf-8")))


def provider(name, *mhz):
	return Network(networks.network_key("DE", name), name, "DEU", 9, [CableTransponder(f * 1000, 6900000) for f in mhz])


def test_a_region_its_source_renamed_is_in_the_list_once(tmp_path):
	"""A maintainer moves the old key to former_keys: the region of before is the same region under another key. Before, it was
	kept for days as a region that left, next to the new one."""
	entry = {"id": "de:cable:kabelold", "key": "DE-kabelnew", "former_keys": ["DE-kabelold"]}
	for regions_file in (True, False):  # without the regions file of before the key comes from the name
		got, state = renamed_run(tmp_path, provider("Kabel Old", 306, 314, 330), provider("Kabel New", 306, 314), entry,
			[{"network": "DE-kabelold", "name": "Kabel Old", "transponder": vars(CableTransponder(330000, 6900000)), "days": ["2026-01-01"]}],
			regions_file)
		assert got == {"Kabel New": [306, 314, 330]}
		assert [(m["network"], len(m["days"])) for m in state["missing"]] == [("DE-kabelnew", 2)]  # the days go on
		(tmp_path / "regions-before.json").unlink(missing_ok=True)


def test_a_source_that_goes_back_to_the_old_name_keeps_the_region_once_too(tmp_path):
	entry = {"id": "de:cable:kabelold", "key": "DE-kabelnew", "former_keys": ["DE-kabelold"]}
	got, _ = renamed_run(tmp_path, provider("Kabel New", 306, 314), provider("Kabel Old", 306), entry)
	assert got == {"Kabel Old": [306, 314]}


def test_the_key_of_an_area_list_has_the_whole_name_of_the_area():
	"""Holland and Suomi are names of the country too: Noord-Holland was NL-noord... and Keski-Suomi FI-keski..."""
	recorded = json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]
	former = {e["key"]: e["former_keys"] for e in recorded if e.get("former_keys")}
	for cc, area, key, before in (("NL", "Noord-Holland", "NL-noordhollandallsites", "NL-noordallsites"),
			("NL", "Zuid-Holland", "NL-zuidhollandallsites", "NL-zuidallsites"),
			("FI", "Keski-Suomi", "FI-keskisuomiallsites", "FI-keskiallsites"),
			("FI", "Varsinais-Suomi", "FI-varsinaissuomiallsites", "FI-varsinaisallsites")):
		name = regions.area_list_name(cc, area)
		assert regions.list_key(cc, name) == networks.network_key(cc, name) == key and former[key] == [before]
	assert networks.network_key("NL", "Netherlands: Utrecht, all sites") == "NL-utrechtallsites"
	assert networks.network_key("NL", "Netherlands: channels in use") == "NL-allchannelsinuse"
	assert networks.network_key("NL", "Noord-Holland (Holland)") == "NL-noord"  # a region of an open list: as before
