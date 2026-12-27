"""Georgia: the three commercial multiplexes per broadcasting zone (curated/terrestrial/ge-channel-plan.json)."""
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen import bandlimits
from dvbgen.official import channelplan, guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_ge_comcom as ge

ROOT = Path(__file__).resolve().parents[2]
SCAN = "Georgia: all possible channels"
# Zone -> the channels of MUX B, MUX D and MUX E at its sites
ZONES = {"Tbilisi": "21 26 28", "Kakheti": "21 22 26 28 34 36 43 44 47", "Dusheti and Tianeti": "21 26 28",
	"Kazbegi and Gudauri": "27 36 41", "Shida Kartli": "21 26 28 31 33 45", "Kvemo Kartli": "21 26 27 28 33 36",
	"Samtskhe-Javakheti": "21 26 28 32 41", "Imereti": "21 23 32 41 43 48", "Racha": "21 29 32 36 41 47", "Tsageri and Lentekhi": "21 32 41",
	"Samegrelo": "21 27 30 32 33 36 40 41", "Mestia": "21 32 41", "Guria": "21 27 32 33 36 41", "Adjara": "21 27 32 33 36 41"}
ZONES = {name: [306 + 8 * int(c) for c in channels.split()] for name, channels in ZONES.items()}
# The channel columns of the annexes, sites 1 to 69 in their order; 43 to 50 have an asterisk: not built (PLANNED)
MUX_B = "30 30 30 27 27 27 27" + " 21" * 23 + " 27 27 27 27 21 21 21 21 21 22 22 22" + " 0" * 8 + " 21 21 21 21 21 27 34 21 21 23 29 21 27 21 21 21 21 27 31"
MUX_D = "36 36 36 36 36 40 36" + " 41" * 18 + " 28 28 28 28 28 41 36 36 36 28 28 28 28 28 47 47 47" + " 0" * 8 + " 28 28 41 41 28 41 44 28 28 43 47 28 36 41 41 41 41 36 45"
MUX_E = "33" + " 33" * 6 + " 32" * 18 + " 26 26 26 26 26 36 33 33 33 26 26 26 26 26 43 43 43" + " 0" * 8 + " 26 26 32 32 26 36 36 26 26 48 36 26 33 32 32 32 32 33 33"


PLANNED = {43: (28, 48, 43), 44: (28, 48, 43), 45: (28, 48, 43), 46: (28, 43, 40), 47: (28, 43, 40), 48: (28, 43, 40), 49: (22, 37, 25), 50: (22, 37, 25)}


def text():
	return (ROOT / ge.FILE).read_text(encoding="utf-8")


def parse(doc=None):
	return ge.parse(text() if doc is None else json.dumps(doc), Counter())


def test_the_regions_are_the_zones_and_a_scan_list_of_the_country():
	"""The public multiplex is in none of the licences, so the list of the whole country has every UHF channel. No system: the licences name none."""
	got = {}
	for line in parse():
		got.setdefault(line.name, []).append(line.frequency // 1000)
		assert line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0}
	assert got.pop(SCAN) == list(range(474, 691, 8))
	assert got == ZONES


def test_every_site_has_the_channels_of_the_three_annexes():
	want = {n: tuple(c) for n, c in enumerate(zip(*(map(int, m.split()) for m in (MUX_B, MUX_D, MUX_E))), 1) if c[0]}
	every = [s for a in json.loads(text())["areas"] for s in a["sites"]]
	sites = [s for s in every if not s.get("planned")]
	assert len(every) == len({s["name"] for s in every}) == 69
	assert {s["number"]: (s["B"], s["D"], s["E"]) for s in sites} == want and len(sites) == len(want) == 61
	assert len({s["name"] for s in sites}) == len({s["official"] for s in sites}) == 61


def test_a_zone_has_the_channels_of_its_sites_and_no_others():
	for area in json.loads(text())["areas"]:
		built, later = ({s[mux] for s in area["sites"] if s.get("planned", False) is planned for mux in "BDE"} for planned in (False, True))
		assert area["channels"] == sorted(built) and area.get("planned", []) == sorted(later - built), area["name"]


def test_the_sites_that_are_not_built_are_planned_and_in_no_list():
	"""Numbers 43 to 50 have no power and no coordinates (note 1 of the annexes). Channel 25 (506 MHz) and 37 (602 MHz) are planned only there."""
	sites = {s["number"]: (a["zone"], s["B"], s["D"], s["E"]) for a in json.loads(text())["areas"] for s in a["sites"] if s.get("planned")}
	assert sites == {n: ("5" if n > 48 else "15", *channels) for n, channels in PLANNED.items()}
	planned = network_feed.read(str(ROOT / "inputs" / "feeds" / ge.FEED.feed), statuses=("planned",))[1]
	assert {(line.name, (line.frequency // 1000 - 306) // 8) for line in planned} == {("Shida Kartli", c) for c in (22, 25, 37)} | {
		("Sokhumi and Gali", c) for c in (28, 40, 43, 48)} and all("to be built later" in line.note for line in planned)
	assert "Sokhumi and Gali" not in {line.name for line in parse()}
	assert not {506, 602} & {m for mhz in ZONES.values() for m in mhz}


def test_the_highest_channel_is_below_the_limit_of_the_neighbours():
	"""Kharagauli has channel 48 (690 MHz). Georgia has no band limit of its own, and the one of the EU is above it."""
	limits = bandlimits.read(str(ROOT / bandlimits.PATH))
	assert "GE" not in limits.in_use and max(m for mhz in ZONES.values() for m in mhz) == 690
	site = next(s for a in json.loads(text())["areas"] for s in a["sites"] if s["name"] == "Kharagauli")
	assert (site["number"], site["B"], site["D"], site["E"]) == (60, 23, 43, 48)


def test_the_feed_is_the_plan():
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / ge.FEED.feed))
	key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, parse()))
	checked = json.loads(text())["checked"]
	assert date.fromisoformat(checked) and header["source_fetched"][:10] == checked and header["source"] == ge.FEED.name


def test_it_is_never_fetched_and_not_complete():
	assert ge.FEED in registry.MAINTAINERS and ge.FEED not in registry.WORKFLOW and not ge.FEED.complete
	assert ge.FEED.feed in guard.read_baseline(guard.BASELINE)


@pytest.mark.parametrize("bad", [{"country": "GR"}, {"areas": []}, {"channels": [21]}, {"scan_list": [48, 21]}])
def test_what_is_not_the_plan_is_refused(bad):
	with pytest.raises(ValueError):
		parse({**json.loads(text()), **bad})


def run(tmp_path, monkeypatch, module):
	"""terrestrial.xml of the feed of a module and an open list of another country, with the settings of the repository.
	-> [(region, [MHz])] in the order of the file, and the regions of terrestrial-regions.json"""
	from dvbgen import networks as nw
	from dvbgen.__main__ import main
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	feeds, src, out, ids = tmp_path / "feeds", tmp_path / "src.xml", tmp_path / "out.xml", tmp_path / "terrestrial-regions.json"
	(feeds / "terrestrial").mkdir(parents=True)
	(feeds / module.FEED.feed).write_bytes((ROOT / "inputs" / "feeds" / module.FEED.feed).read_bytes())
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n\t<terrestrial name="Oslo" flags="5" countrycode="NOR">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" system="0" />\n\t</terrestrial>\n</locations>\n', encoding="utf-8")
	settings = ROOT / "curated" / "terrestrial"
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={src}:1", "--feeds", str(feeds),
		"--out", str(out), "--report", str(tmp_path / "out.md"), "--regions", str(settings / "regions.json"),
		"--region-ids", str(settings / "region-ids.json"), "--regions-out", str(ids), "--band-limits", str(ROOT / bandlimits.PATH)]) == 0
	got = [(n.name, [t.centre_frequency // 1000000 for t in n.transponders]) for n in nw.read_output(str(out), "terrestrial")]
	return [g for g in got if g[0] != "Oslo"], json.loads(ids.read_text(encoding="utf-8"))["regions"]


def test_the_regions_of_the_output(tmp_path, monkeypatch):
	got, regions = run(tmp_path, monkeypatch, ge)
	assert dict(got) == {**ZONES, SCAN: list(range(474, 691, 8))}
	assert {channelplan.plain(r["name"]): r["id"] for r in regions}[SCAN] == "ge:possible" and "ge:in-use" not in {r["id"] for r in regions}
