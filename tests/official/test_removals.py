"""Why a line left a list and where a region went (dvbgen/removals.py): "why" and "now_in" of the full changes file, the same in
words in CHANGES.md, and the last sources of a line in the state of the retention."""
import json
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest

from dvbgen import __main__ as cli, changes, network_changes, networks, provenance, removals, retention
from dvbgen.combine import Config
from dvbgen.formats import satxml
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, Satellite, TerrestrialTransponder, Transponder
from dvbgen.official import network_feed, vote

from test_complete_feeds import MARKED, marked_complete, region, write_feed, xml  # noqa: F401 - a fixture
from test_regions import CONFIG, line, obs

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "satellites"))
import keep_missing  # noqa: E402


def write(path, data):
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
	return str(path)


@contextmanager
def provenance_of_before(tmp_path, kind, entries):
	"""The run before had these entries in the provenance of its results, which are next to its lists."""
	def of_results(results, folder):
		assert Path(results) == tmp_path / "open" / "previous-results"
		return list(entries) if folder == kind else []
	with pytest.MonkeyPatch.context() as patch:
		patch.setattr(provenance, "of_results", of_results)
		yield


def run(tmp_path, delivery, sources, previous, *more, was=(), days=1):
	"""One run of a list with the list of before; sources: {name: (text, weight)}; was: the provenance of the run before.
	-> ({name: entry of the full changes file}, the section of CHANGES.md, the state)."""
	kind = {"cable": "cablesxml", "terrestrial": "terrestrialxml"}[delivery]
	folder = {"cable": "cables", "terrestrial": "terrestrial"}[delivery]
	args = ["networks", "--delivery", delivery]
	for name, (text, weight) in sources.items():
		args += ["--source", f"{kind}:{name}={write(tmp_path / f'{name}.xml', text)}:{weight}"]
	md = tmp_path / "CHANGES.md"
	md.write_text("")
	with provenance_of_before(tmp_path, folder, was):
		assert cli.main([*args, "--previous", write(tmp_path / "open" / "previous.xml", previous), "--state", str(tmp_path / "state.json"),
			"--state-out", str(tmp_path / "state.json"), "--remove-after-days", str(days), "--out", str(tmp_path / "out.xml"),
			"--report", str(tmp_path / "report.md"), "--changes-json", str(tmp_path / "changes.json"), "--changes-md", str(md), *more]) == 0
	data = json.loads((tmp_path / "changes.json").read_text(encoding="utf-8"))
	return {n["name"]: n for n in data["networks"]}, md.read_text(encoding="utf-8"), json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))


def cables(name, *mhz):
	return networks.write(CABLE, [Network("", name, "DEU", 9, [CableTransponder(f * 1000, 6900000) for f in mhz])])


def test_a_line_no_source_lists_keeps_its_last_sources_in_the_state_until_it_leaves(tmp_path):
	"""The provenance has the sources only until the day a line goes missing."""
	was = [{"network": "DE-kabela", "transponder": "314 MHz 6900 kS/s", "sources": ["de-kabela", "dtv-scan-tables"]}]
	found, _, state = run(tmp_path, CABLE, {"dtv-scan-tables": (cables("Kabel A", 306), 1.5)}, cables("Kabel A", 306, 314), was=was, days=2)
	assert not found and [m["last_sources"] for m in state["missing"]] == [["de-kabela", "dtv-scan-tables"]]
	state["missing"][0]["days"] = ["2026-01-01"]
	write(tmp_path / "state.json", state)
	found, md, state = run(tmp_path, CABLE, {"dtv-scan-tables": (cables("Kabel A", 306), 1.5)}, cables("Kabel A", 306, 314), days=2)
	assert found["Kabel A"]["lines"] == ["Removed: 314 MHz 6900 kS/s"]  # the text a receiver shows
	assert found["Kabel A"]["why"] == [{"line": "314 MHz 6900 kS/s", "reason": "too_few_sources", "last_sources": ["de-kabela", "dtv-scan-tables"]}]
	assert "- Removed: 314 MHz 6900 kS/s. No source lists it any more. Last listed by de-kabela and dtv-scan-tables.\n" in md
	assert state["removed"][0]["last_sources"] == ["de-kabela", "dtv-scan-tables"]


def test_a_region_without_enough_sources_names_the_weight_and_a_region_that_is_gone_has_every_reason_once(tmp_path):
	was = [{"network": "DE-kabela", "transponder": f"{f} MHz 6900 kS/s", "sources": ["openpli"]} for f in (306, 314)]
	found, md, _ = run(tmp_path, CABLE, {"openpli": (cables("Kabel A", 306), 0.5)}, cables("Kabel A", 306, 314, 330), was=was)
	assert [(w["line"][:3], w["reason"], w["last_sources"], w.get("listed_by"), w.get("weight"), w.get("needed")) for w in found["Kabel A"]["why"]] == [
		("306", "too_few_sources", ["openpli"], ["openpli"], 0.5, 1.0), ("314", "too_few_sources", ["openpli"], None, None, None),
		("330", "too_few_sources", [], None, None, None)]
	assert "now_in" not in found["Kabel A"] and found["Kabel A"]["lines"] == ["Removed from cables.xml."]
	assert ("- Removed from cables.xml.\n- 306 MHz 6900 kS/s: Too few sources: only openpli still lists it (weight 0.5, needed 1).\n"
		"- 314 MHz 6900 kS/s: No source lists it any more. Last listed by openpli.\n- 330 MHz 6900 kS/s: No source lists it any more.\n") in md


def test_a_complete_official_list_and_the_end_of_the_band_are_named(tmp_path, monkeypatch):
	from dvbgen.official import complete
	monkeypatch.setenv(vote.SETTING, "on")
	monkeypatch.setattr(complete, "BASELINE", str(tmp_path / "none.json"))
	sites = {f"Place {i}": [474, 490] for i in range(12)}
	write_feed(tmp_path / "feeds", MARKED, sites)
	name = "Hungary, Place 1"
	found, md, _ = run(tmp_path, TERRESTRIAL, {"dtv-scan-tables": (xml(region(name, "HUN", [474, 490, 562, 706])), 1.5)},
		xml(region(name, "HUN", [474, 490, 562, 706])), "--feeds", str(tmp_path / "feeds"),
		"--band-limits", str(ROOT / "curated" / "terrestrial" / "band-limits.json"))
	(entry,) = [n for n in found.values() if n.get("why")]
	assert entry["why"] == [
		{"line": "562 MHz", "reason": "complete_list", "source": MARKED, "read": date.today().isoformat(), "last_sources": ["dtv-scan-tables"]},
		{"line": "706 MHz", "reason": "above_band", "last_sources": ["dtv-scan-tables"], "limit_mhz": 694}]
	assert f"- Removed: 562 MHz. Not in the complete official list of {MARKED} (read {date.today().isoformat()}). Listed by dtv-scan-tables.\n" in md
	assert "- Removed: 706 MHz. Above 694 MHz, the end of the TV band there. Listed by dtv-scan-tables.\n" in md


def test_a_correction_and_a_channel_no_longer_in_use(tmp_path):
	fix = {"about": "", "format": 1, "corrections": [{"action": "remove", "network": "DE-kabela", "transponder": {"frequency": 314000, "symbol_rate": 6900000},
		"reason": "A test channel.", "evidence": "https://example.org/", "date": "2026-12-01"}]}
	found, md, _ = run(tmp_path, CABLE, {"dtv-scan-tables": (cables("Kabel A", 306, 314), 1.5)}, cables("Kabel A", 306, 314),
		"--corrections", write(tmp_path / "corrections.json", fix))
	assert found["Kabel A"]["why"] == [{"line": "314 MHz 6900 kS/s", "reason": "correction", "last_sources": ["dtv-scan-tables"], "note": "A test channel."}]
	assert "Removed: 314 MHz 6900 kS/s. Taken out by the maintainers: A test channel.\n" in md
	limits = {"about": "", "format": 1, "groups": [], "countries": {}, "in_use": {"BG": {"mhz": [474], "from": "2026-01-01", "reference": "x: y", "url": ""}}}
	(tmp_path / "state.json").unlink()
	found, md, _ = run(tmp_path, TERRESTRIAL, {"dtv-scan-tables": (xml(region("Sofia", "BGR", [474, 562])), 1.5)}, xml(region("Sofia", "BGR", [474, 562])),
		"--band-limits", write(tmp_path / "limits.json", limits))
	assert found["Sofia"]["why"] == [{"line": "562 MHz", "reason": "not_in_use", "last_sources": ["dtv-scan-tables"]}]
	assert "Removed: 562 MHz. This channel is no longer in use there. Listed by dtv-scan-tables.\n" in md
	limits["in_use"] = {"HK": {"mhz": [], "system": "DTMB", "from": "2026-01-01", "reference": "x: y", "url": ""}}
	hongkong = xml(region("HongKong", "HKG", [482]))
	(tmp_path / "state.json").unlink()
	found, md, _ = run(tmp_path, TERRESTRIAL, {"dtv-scan-tables": (xml(region("HongKong", "HKG", [482]), region("Sofia", "BGR", [474])), 1.5)}, hongkong,
		"--band-limits", write(tmp_path / "limits.json", limits))
	assert found["HongKong"]["why"] == [{"line": "482 MHz", "reason": "not_in_use", "last_sources": ["dtv-scan-tables"],
		"note": "The television there is DTMB, which a DVB-T tuner can not receive."}]
	assert "482 MHz: The television there is DTMB, which a DVB-T tuner can not receive. Listed by dtv-scan-tables." in md


def test_a_region_that_became_part_of_another_says_where_it_is_now(tmp_path, monkeypatch):
	"""A site of an official list that is folded into its area and the country list, in the run itself and after the retention."""
	monkeypatch.setenv(vote.SETTING, "on")
	(tmp_path / "feeds" / "terrestrial").mkdir(parents=True)
	network_feed.write(str(tmp_path / "feeds" / "terrestrial" / "se-teracom.json"), [line("SE", "Gävle", 474, "Gävleborgs län"),
		line("SE", "Hudiksvall", 482, "Gävleborgs län")], "se-teracom", TERRESTRIAL, date.today().isoformat())
	ids = {"about": "", "format": 1, "regions": [{"id": "se:in-use", "key": "SE-allchannelsinuse"}, {"id": "se:area:SE-X", "key": "SE-gavleborgslanallsites"}]}
	more = ("--feeds", str(tmp_path / "feeds"), "--regions", write(tmp_path / "regions.json", CONFIG), "--region-ids", write(tmp_path / "ids.json", ids),
		"--regions-out", str(tmp_path / "regions-out.json"))
	oe = {"dtv-scan-tables": (xml(region("Gävle", "SWE", [474])), 1.5)}
	found, md, _ = run(tmp_path, TERRESTRIAL, oe, xml(region("Gävle", "SWE", [474])), *more)
	assert found["Gävle"]["now_in"] == ["se:area:SE-X", "se:in-use"] and found["Gävle"]["status"] == "removed"
	assert [w["reason"] for w in found["Gävle"]["why"]] == ["region_moved"]
	assert "### Gävle\n\n- Removed from terrestrial.xml. Now in: Sweden: Gävleborgs län, all sites; Sweden: channels in use.\n" in md
	# a region no source has any more: the regions file of before said where it went
	before = [{"id": "se:old", "key": "SE-oldplace", "name": "Old Place", "countrycode": "SWE", "kept": True, "goes_to": "se:area:SE-X"}]
	found, md, _ = run(tmp_path, TERRESTRIAL, oe, xml(region("Old Place", "SWE", [778])), *more,
		"--previous-regions", write(tmp_path / "before.json", {"regions": before}))
	assert found["Old Place"]["now_in"] == ["se:area:SE-X"]
	assert "- Removed from terrestrial.xml. Now in: Sweden: Gävleborgs län, all sites.\n- 778 MHz: No source lists it any more.\n" in md


def test_a_region_under_another_name_is_in_the_changes_as_the_same_region(tmp_path):
	old, new = Network("NL-a", "Old name", "NLD", 5, [TerrestrialTransponder(474000000)]), Network("NL-a", "New name", "NLD", 5, [TerrestrialTransponder(474000000)])
	found = removals.Networks(networks.combine([obs("x", "NL-a", 474)], TERRESTRIAL, Config(weights={"x": 1.0})), [new])
	left = removals.Regions(found, lambda key, label: ["x"], ids={"NL-a": "nl:a"}, nets=[new])
	gone = next(e for e in network_changes.compare([old], [new], TERRESTRIAL, left) if e["status"] == "removed")
	assert gone["now_in"] == [("nl:a", "New name")] and [w["reason"] for w in gone["why"]] == ["region_moved"]


@pytest.mark.parametrize("why, text", [
	({"reason": "too_few_sources", "listed_by": ["dtv-scan-tables"], "last_sources": ["lyngsat", "dtv-scan-tables"], "weight": 1.5, "needed": 2.0},
		"Too few sources: only dtv-scan-tables still lists it (weight 1.5, needed 2). lyngsat stopped."),
	({"reason": "too_few_sources", "listed_by": ["receiver scans"], "last_sources": ["receiver scans"]}, "Too few sources: only receiver scans still list it."),
	({"reason": "too_few_sources", "last_sources": []}, "No source lists it any more."),
	({"reason": "above_band", "last_sources": ["a", "b", "c"]}, "Outside the TV bands. Listed by a, b and c."),
	({"reason": "same_line", "note": "474 MHz", "last_sources": ["a"]}, "It is one line with 474 MHz now."),
])
def test_the_reasons_in_words(why, text):
	assert removals.text(why) == text


def test_every_reason_has_a_text_and_receivers_are_never_named():
	for reason in removals.REASONS:
		assert removals.text({"line": "x", "reason": reason, "last_sources": [], "source": "s"}).endswith(".")
	assert removals.public(["someone/box", "receiver scans (2)", "lyngsat"]) == ["lyngsat", "receiver scans"]


# --- satellites ---

A, B = Transponder(11244000, 0, 22000000, 3, 0, 1), Transponder(11492000, 1, 1080000, 3, 1, 2)


def satellites(*tps):
	return satxml.format([Satellite(865, "86.5E KazSat 2", 1, list(tps))])


def satellite_run(tmp_path, state=None, days=1, was=()):
	"""combine, keep_missing.py apply, changes: as scripts/results/compare.sh. kingofsat has both lines, lyngsat only A."""
	out, before = tmp_path / "out", tmp_path / "open" / "previous.xml"
	out.mkdir(exist_ok=True)
	write(before, satellites(A, B))
	assert cli.main(["combine", "--source", f"kingofsat={write(tmp_path / 'oe.xml', satellites(A, B))}:1.5",
		"--source", f"lyngsat={write(tmp_path / 'lyngsat.xml', satellites(A))}:1.5", "--min-sources", "99", "--single-source-weight", "2",
		"--previous", str(before), "--out", str(out / "satellites.xml"), "--report", str(out / "README.md"),
		"--provenance", str(out / "satellites-provenance.json")]) == 0
	args = ["--previous", str(before), "--days", str(days)]
	with provenance_of_before(tmp_path, "satellites", was):
		assert keep_missing.apply(str(out), args + (["--state", write(tmp_path / "state.json", state)] if state else [])) == 0
	assert not (out / removals.MISSING).exists()  # between two steps of a run, never published
	assert cli.main(["changes", "--old", str(before), "--new", str(out / "satellites.xml"), "--provenance", str(out / "satellites-provenance.json"),
		"--out", str(out / "CHANGES.md"), "--json", str(out / "satellites-changes.json")]) == 0
	assert keep_missing.annotate(str(out)) == 0
	return (json.loads((out / "satellites-changes.json").read_text()), (out / "CHANGES.md").read_text(),
		json.loads((out / "satellites-retention.json").read_text()))


def test_a_removed_transponder_has_its_reason_and_the_sources_of_the_day_it_went_missing(tmp_path):
	was = [{"position": 865, "transponder": B.label(), "sources": ["kingofsat", "lyngsat", "someone/box"]}]
	data, md, state = satellite_run(tmp_path, days=2, was=was)
	assert data["satellites"] == [] and data["kept"] == 1
	assert state["missing"][0]["last_sources"] == ["kingofsat", "lyngsat", "receiver scans"]
	state["missing"][0]["days"] = ["2026-01-01"]
	data, md, _ = satellite_run(tmp_path, state, days=2)
	(sat,) = data["satellites"]
	assert sat["lines"] == ["Removed: 11492 V (DVB-S2, 1080)"]
	assert sat["why"] == [{"line": "11492 V (DVB-S2, 1080)", "reason": "too_few_sources", "last_sources": ["kingofsat", "lyngsat", "receiver scans"],
		"listed_by": ["kingofsat"], "weight": 1.5, "needed": 2.0}]
	assert ("- Removed: 11492 V (DVB-S2, 1080). Too few sources: only kingofsat still lists it (weight 1.5, needed 2). "
		"lyngsat and receiver scans stopped.\n") in md


# --- the receivers ---

def test_the_small_file_has_now_in_but_no_reasons_and_the_receiver_reads_it_as_before(tmp_path):
	for p in (ROOT / "clients" / "common", ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"):
		sys.path.insert(0, str(p))
	import channel_lists_update as tool
	import changes as plugin_changes
	why = [{"line": f"{474 + i} MHz", "reason": "complete_list", "source": "gb-ofcom", "last_sources": ["kingofsat"]} for i in range(30)]
	entry = {"key": "GB-a", "name": "A", "status": "removed", "new": [], "removed": [w["line"] for w in why], "changed": [], "transponders": 0,
		"why": why, "now_in": [("gb:in-use", "United Kingdom: channels in use")]}
	full = network_changes.as_json([entry], TERRESTRIAL, generated="2026-12-24 01:00 UTC")
	write(tmp_path / "terrestrial-changes.json", full)
	changes.keep_last_run(str(tmp_path), None)
	small = json.loads((tmp_path / "terrestrial-changes.json").read_text())
	(net,) = small["networks"]
	assert net["now_in"] == ["gb:in-use"] and "why" not in net
	assert json.loads((tmp_path / "terrestrial-changes-full.json").read_text())["networks"][0]["why"] == why
	assert (tmp_path / "terrestrial-changes.json").stat().st_size < changes.RECEIVER_MAX_BYTES < min(tool.CHANGES_MAX_BYTES, plugin_changes.MAX_BYTES)
	plain = {k: v for k, v in entry.items() if k not in ("why", "now_in")}
	before = tool.repository_changes(tool.this_run(network_changes.as_json([plain], TERRESTRIAL, generated="2026-12-24 01:00 UTC")))
	read = tool.repository_changes(tool.this_run(small))
	shown = [plugin_changes.network_details({"terrestrial": {"installed_sha": "x", "changes": c}}) for c in (before, read)]
	assert shown[0] == shown[1] and any("Removed from terrestrial.xml." in text for text in shown[1])


def test_without_the_provenance_of_before_there_is_a_reason_too():
	last = removals.last_sources("/nowhere/previous.xml", "cables", "network")
	assert last("DE-a", "306 MHz") == []
	_, state, _, removed = retention.apply([Satellite(865, "x", 1, [A, B])], [Satellite(865, "x", 1, [A])], None, 1)
	assert "last_sources" not in removed[0] and removals.from_state("/nowhere")(865, B) == {"reason": "too_few_sources"}
