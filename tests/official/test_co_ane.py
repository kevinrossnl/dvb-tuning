"""Colombia: the television plan of ANE per municipality (curated/terrestrial/co-channel-plan.json,
dvbgen/official/parsers/terrestrial_co_ane.py), its feed and the lists it gives."""
import json
from collections import Counter
from datetime import date

import pytest

from dvbgen import bandlimits, countries, region_ids
from dvbgen import networks as nw
from dvbgen.official import channelplan, guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_co_ane as ane

from test_bg_vivacom import ROOT, region

PLAN = json.loads((ROOT / ane.FILE).read_text(encoding="utf-8"))
FEED = ROOT / "inputs" / "feeds" / ane.FEED.feed
ARCHIPELAGO = "Archipiélago de San Andrés, Providencia y Santa Catalina"


def mhz(channel):
	return 389 + 6 * channel


def parse(doc=PLAN):
	return ane.parse(json.dumps(doc), Counter())


def test_the_channel_plan_is_the_american_uhf_raster_without_channel_37():
	plan = channelplan.plan_of("CO")
	assert [plan.frequency(c) for c in (13, 14, 36, 37, 38, 51, 52)] == [None, 473000, 605000, None, 617000, 695000, None]
	assert plan.bandwidth(473000) == channelplan.BANDWIDTH_6MHZ and plan.bandwidth(611000) is None


def test_every_municipality_is_there_once_with_its_department():
	"""1121 codes in the annex, in 33 departments (Bogotá is one of them); the code starts with that of the department."""
	areas = PLAN["areas"]
	assert len(areas) == len({a["number"] for a in areas}) == len({a["name"] for a in areas}) == 1121
	of = {}
	for a in areas:
		of.setdefault(a["number"][:2], set()).add(a["area"])
	assert len(of) == 33 and all(len(names) == 1 for names in of.values())
	lines = parse()
	assert len({line.network for line in lines}) == 1121 and len(lines) == sum(len(a["channels"]) for a in areas) == 5450


@pytest.mark.parametrize("name, area, expected", [
	("Medellín (Antioquia)", "Antioquia", [14, 15, 16, 18, 28, 33]),
	("Angostura (Antioquia)", "Antioquia", [16, 18, 19, 21, 43, 44]),
	("Anorí (Antioquia)", "Antioquia", [16, 18, 43, 44]),
	("Apartadó (Antioquia)", "Antioquia", [21, 24, 27, 28, 32]),
	("Condoto (Chocó)", "Chocó", [14, 15, 17, 21, 25]),
	("Carmen del Darién (Chocó)", "Chocó", [14, 15, 16, 17]),
	("San Andrés (San Andrés)", ARCHIPELAGO, [22, 23, 25, 26, 28, 29]),
	("Providencia (San Andrés)", ARCHIPELAGO, [22, 23, 25, 26])])
def test_channels_read_from_the_annex_apart_from_the_file(name, area, expected):
	"""Without the channels of "Nacional privado futuro" (Medellín 19, Anorí 46, Apartadó 38, San Andrés 27, Providencia 35)."""
	lines = [line for line in parse() if line.name == name]
	assert sorted(line.frequency // 1000 for line in lines) == [mhz(c) for c in expected] and {line.area for line in lines} == {area}


def test_the_channels_of_a_future_network_are_planned_and_in_no_list():
	"""1127 rows "Nacional privado futuro", 33 without a channel; Barrancominas has its channel in two rows."""
	planned = network_feed.read(str(FEED), statuses=("planned",))[1]
	assert len(planned) == sum(len(a.get("planned", [])) for a in PLAN["areas"]) == 1127 - 33 - 1 and len({x.network for x in planned}) == 1089
	of = {}
	for line in planned:
		of.setdefault(line.name, []).append(line.frequency // 1000)
	assert {name: of.get(name) for name in ("Medellín (Antioquia)", "Anorí (Antioquia)", "Apartadó (Antioquia)", "San Andrés (San Andrés)", "Providencia (San Andrés)",
		"Angostura (Antioquia)", "Barrancominas (Guainía)")} == {"Medellín (Antioquia)": [mhz(19)], "Anorí (Antioquia)": [mhz(46)], "Apartadó (Antioquia)": [mhz(38)],
		"San Andrés (San Andrés)": [mhz(27)], "Providencia (San Andrés)": [mhz(35)], "Angostura (Antioquia)": None, "Barrancominas (Guainía)": [mhz(19)]}
	assert not {(x.network, x.frequency) for x in planned} & {(x.network, x.frequency) for x in parse()}


def test_no_system_and_six_mhz():
	"""The plan does not name the system, so a scan tries DVB-T and DVB-T2."""
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 2} for line in parse())


def run(tmp_path, monkeypatch, *regions):
	"""terrestrial.xml of the feed and an open list, with the settings of the repository. -> {region: [MHz]}"""
	from dvbgen.__main__ import main
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	feeds, src, out = tmp_path / "feeds", tmp_path / "src.xml", tmp_path / "out.xml"
	(feeds / "terrestrial").mkdir(parents=True)
	(feeds / ane.FEED.feed).write_bytes(FEED.read_bytes())
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n' + "".join(regions) + region("Oslo", "NOR", 474) + "</locations>\n",
		encoding="utf-8")
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={src}:1", "--feeds", str(feeds),
		"--out", str(out), "--report", str(tmp_path / "out.md"), "--regions", str(ROOT / "curated" / "terrestrial" / "regions.json"),
		"--region-ids", str(ROOT / "curated" / "terrestrial" / "region-ids.json"), "--regions-out", str(tmp_path / "terrestrial-regions.json"),
		"--band-limits", str(ROOT / bandlimits.PATH)]) == 0
	got = {n.name: [t.centre_frequency // 1000000 for t in n.transponders] for n in nw.read_output(str(out), "terrestrial")}
	assert got.pop("Oslo") == [474]
	return got


def test_a_list_per_department_and_one_of_the_country(tmp_path, monkeypatch):
	"""No region per municipality; the scan list of the open lists, with six channels, is not a second list of the country."""
	got = run(tmp_path, monkeypatch, region("Colombia: all possible channels", "COL", 473, 479, 485, 491, 551, 557))
	departments = {a["area"] for a in PLAN["areas"]}
	assert set(got) == {"Colombia: channels in use"} | {f"Colombia: {d}, all sites" for d in departments} and len(got) == 34
	assert got["Colombia: channels in use"] == [mhz(c) for c in range(14, 51) if c != 37]
	for name in ("Vichada", "Bogotá, D.C.", ARCHIPELAGO):
		used = {c for a in PLAN["areas"] if a["area"] == name for c in a["channels"]}
		assert got[f"Colombia: {name}, all sites"] == sorted(map(mhz, used))
	regions = json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]
	assert len({r["id"] for r in regions}) == len(regions) == 35 and countries.alpha3("CO") == "COL"
	assert {r["id"] for r in regions if r["key"].startswith("CO-")} == {"co:in-use"} | {f"co:area:{code}" for code in region_ids.AREA_CODES["CO"].values()}


def test_the_channels_in_use_are_those_of_the_plan():
	assert list(bandlimits.read(str(ROOT / bandlimits.PATH)).in_use["CO"].mhz) == sorted({line.frequency // 1000 for line in parse()})


def test_the_feed_is_the_plan_never_fetched_and_not_complete():
	header, lines = network_feed.read(str(FEED))
	key = lambda x: (x.network, x.name, x.area, x.frequency, sorted(x.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, parse())) and header["source"] == "co-ane"
	assert date.fromisoformat(PLAN["checked"]) and header["source_fetched"][:10] == PLAN["checked"]
	assert ane.FEED in registry.MAINTAINERS and not ane.FEED.complete and ane.FEED.feed in guard.read_baseline(guard.BASELINE)


def test_an_area_name_must_be_a_text():
	first = PLAN["areas"][0]
	for bad in (5, ""):
		with pytest.raises(ValueError, match="area"):
			parse({**PLAN, "areas": [{**first, "area": bad}]})
	with pytest.raises(ValueError):
		parse({**PLAN, "areas": [{**first, "channels": [37]}]})
