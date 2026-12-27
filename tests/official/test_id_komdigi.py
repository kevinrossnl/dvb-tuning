"""Indonesia: the frequency master plan of digital television per service area (curated/terrestrial/id-channel-plan.json,
dvbgen/official/parsers/_nationalplan.py), its feed and the lists it gives."""
import json
from collections import Counter, defaultdict
from datetime import date

import pytest

from dvbgen import region_ids
from dvbgen.official import channelplan, guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_id_komdigi as komdigi

from test_bg_vivacom import ROOT, region, run
from test_bg_vivacom import test_what_is_not_the_plan_is_refused as what_is_not_the_plan_is_refused

PLAN = json.loads((ROOT / komdigi.FILE).read_text(encoding="utf-8"))
FEED = ROOT / "inputs" / "feeds" / komdigi.FEED.feed
COUNTRY, SCAN = "Indonesia: channels in use", "Indonesia: all possible channels"
# Read from the pages of annex II, apart from the file: area -> its channels; the ones of 22 to 26 are for the future
PAGES = {"Aceh 1": "29 32 35 38 41 44", "Aceh 9": "27 46 47 48", "Sumatera Utara 3": "30 33 36 39 45", "Riau 3": "40 42 44 46 48", "Riau 4": "32 34 36 38",
	"Kepulauan Riau 3": "28 31 34 37 43", "DKI Jakarta": "24 26 28 31 34 37 40 43", "Jawa Barat 1": "29 32 35 38 41 44", "Jawa Barat 7": "23 25 27 46 47 48",
	"Jawa Timur 8": "25 27 46 47 48", "Kalimantan Barat 3": "34 38 42", "Kalimantan Utara 3": "28 32 34 38 42", "Papua Barat 10": "30 33 36 39 42 45"}
FUTURE = range(22, 27)


def mhz(channel):
	return 306 + 8 * channel


def parse(doc=PLAN):
	return komdigi.parse(json.dumps(doc), Counter())


def test_225_service_areas_in_34_provinces():
	"""1283 channels, five of them for the future; the areas of a province are numbered from 1 up, a province of one area has no number."""
	areas = PLAN["areas"]
	of = defaultdict(list)
	for a in areas:
		of[a["area"]].append(a["name"])
	assert len(areas) == 225 and len(of) == 34 and sum(len(a["places"]) for a in areas) == 514
	for province, names in of.items():
		assert names in ([province], [f"{province} {n}" for n in range(1, len(names) + 1)])
	assert [p for p, names in of.items() if names == [p]] == ["DKI Jakarta", "DI Yogyakarta", "Bali"]
	lines = parse()
	assert len(lines) == 1278 and len({line.network for line in lines}) == 225 and sum(len(a.get("planned", [])) for a in areas) == 5
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0, "system": 1} for line in lines)


@pytest.mark.parametrize("name", PAGES)
def test_channels_read_from_the_pages_apart_from_the_file(name):
	wanted = [int(c) for c in PAGES[name].split()]
	area = next(a for a in PLAN["areas"] if a["name"] == name)
	assert area["channels"] == [c for c in wanted if c not in FUTURE] and area.get("planned", []) == [c for c in wanted if c in FUTURE]


def feed(**kwargs):
	return network_feed.read(str(FEED), **kwargs)


def test_the_channels_for_the_future_are_planned_and_in_no_list():
	planned = feed(statuses=("planned",))[1]
	assert planned and all(line.frequency // 1000 in map(mhz, FUTURE) and line.note for line in planned)
	assert not {line.frequency // 1000 for line in feed()[1]} & set(map(mhz, FUTURE))


def test_a_list_per_province_and_one_of_the_country(tmp_path, monkeypatch):
	"""No region per service area; the scan list of the open lists stays, as it also has the channels for the future."""
	got, _ = run(tmp_path, monkeypatch, region(SCAN, "IDN", *map(mhz, range(22, 49))), modules=[komdigi])
	per = defaultdict(set)
	for line in feed()[1]:
		per[line.area].add(line.frequency // 1000)
	assert next(iter(got)) == COUNTRY and got.pop(SCAN) == [mhz(c) for c in range(22, 49)]
	assert got.pop(COUNTRY) == sorted(set().union(*per.values()))
	assert got == {f"Indonesia: {province}, all sites": sorted(found) for province, found in per.items()} and len(got) == 34
	regions = json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]
	assert {r["id"] for r in regions if r["key"].startswith("ID-")} == {"id:in-use", "id:possible"} | {f"id:area:{c}" for c in region_ids.AREA_CODES["ID"].values()}


def test_the_feed_has_the_areas_and_the_form_of_the_plan():
	"""The feed is read from the document itself, so its channels may be newer than those of the file; the areas and the system stay."""
	header, lines = feed()
	assert {(line.network, line.name, line.area) for line in lines} == {(line.network, line.name, line.area) for line in parse()}
	assert len({(line.network, line.frequency) for line in lines}) == len(lines) and not channelplan.problems(lines, "ID")
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0, "system": 1} for line in lines)
	assert header["source"] == komdigi.FEED.name and date.fromisoformat(header["source_fetched"][:10]) >= date.fromisoformat(PLAN["checked"])


def test_the_file_and_the_source():
	what_is_not_the_plan_is_refused(komdigi)
	source = komdigi.FEED
	assert source in registry.MAINTAINERS and not source.complete and source.basis == "plan" and source.feed in guard.read_baseline(guard.BASELINE)
