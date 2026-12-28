"""NTV (NO): the text file the maintainers make of the coverage map (dvbgen/official/parsers/terrestrial_no_ntv.py), and the counties and main stations
of its sites (curated/terrestrial/regions.json). The rows are made up."""
import json
from pathlib import Path

import pytest

from dvbgen import networks, region_ids, regions
from dvbgen.combine import Config
from dvbgen.model import TERRESTRIAL, Observation, TerrestrialTransponder
from dvbgen.official import channelplan, guard, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_no_ntv as ntv

CURATED = Path(__file__).resolve().parents[2] / "curated" / "terrestrial"
SETTINGS = regions.read(str(CURATED / "regions.json"))
HEAD = "kind\tname\tchannels\tlatitude\tlongitude"
COUNTIES = {key: area for key, area in SETTINGS["areas"].items() if key.startswith("NO-")}
MAIN = [key for key in SETTINGS["main"] if key.startswith("NO-")]


def text(extra=(), head=HEAD, sites=380, channels="24,34,37,38"):
	return "\n".join([head, *(f"transmitter\tSITE {n}\t{channels}\t60.1\t10.2" for n in range(sites)), *extra]) + "\n"


def channels(lines, name):
	return [(line.frequency // 1000 - 306) // 8 for line in lines if line.name == name]


def test_every_station_is_a_site_and_no_place_goes_to_the_feed():
	lines = ntv.parse(text(["transmitter\tNORD I ÅS, FJELL PÅ TOPPEN 2\t21,22,23,24\t60\t10", "gap filler\tSITE 1\t48\t60\t10"]).encode(), Stats())
	assert channels(lines, "Site 1") == [24, 34, 37, 38] and channels(lines, "Site 1 (gap filler)") == [48]
	assert channels(lines, "Nord i Ås, Fjell på Toppen 2") == [21, 22, 23, 24]
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0} and line.area is None for line in lines)
	assert channelplan.problems(lines, "NO") == []


def test_a_site_that_is_there_twice_is_one():
	assert channels(ntv.parse(text(["transmitter\tTWICE\t21,22,23,24\t\t", "transmitter\tTWICE\t30\t\t"]), Stats()), "Twice") == [21, 22, 23, 24, 30]


@pytest.mark.parametrize("bad", [text(head="name\tchannels"), text(sites=200), text(channels="24"), text(["radio\tX\t21,22,23,24\t\t"]), text(["transmitter\tX\t21,49\t\t"]),
	text(["transmitter\tX\t\t\t"]), text(["transmitter\tX"]), text(["transmitter\t \t21\t\t"]), "", "<html>403</html>"],
	ids=["another heading", "too few", "one channel per site", "another kind", "a channel of mobile networks", "no channels", "a short row", "no name", "empty", "a page"])
def test_another_file_is_refused(bad):
	with pytest.raises(ValueError):
		ntv.parse(bad, Stats())


def test_every_county_of_norway_has_sites():
	codes = {region_ids.area_code("NO", county) for county in COUNTIES.values()}
	assert None not in codes and len(codes) == len(set(COUNTIES.values())) == 15
	assert {COUNTIES[key] for key in ("NO-bergenulriken", "NO-kristiansandodderoya", "NO-tromso2floya")} == {"Vestland", "Agder", "Troms"}
	assert set(MAIN) <= set(COUNTIES) and len(MAIN) + 15 + 1 <= regions.LIMIT


def test_a_county_has_the_channels_of_its_gap_fillers_and_a_new_site_only_joins_the_country():
	"""A site that has no county yet does not stop the list: the report names it."""
	lines = ntv.parse(text(["transmitter\tBERGEN, ULRIKEN\t33,39,41,43\t\t", "gap filler\tBOLSTADØYRI\t45\t\t", "transmitter\tNEW\t22,26,30,47\t\t"], sites=360), Stats())
	assert COUNTIES["NO-bolstadoyrigapfiller"] == "Vestland"
	found = [Observation("no-ntv", 0, line.network, TerrestrialTransponder(line.frequency * 1000), index=i, delivery=TERRESTRIAL, network=line.network)
		for i, line in enumerate(lines)]
	rg = regions.regroup(networks.combine(found, TERRESTRIAL, Config(weights={"no-ntv": 2.0})), lines, SETTINGS)
	got = {n.name: [(t.frequency // 1000 - 306) // 8 for t in n.transponders] for n in rg.networks}
	assert got["Norway: Vestland, all sites"] == [33, 39, 41, 43, 45] and got["Bergen, Ulriken"] == [33, 39, 41, 43]
	assert {22, 26, 30, 47, 45} <= set(got["Norway: channels in use"]) and "New" in rg.unmapped["NO"] and len(got) == 3


def test_the_source():
	feed = ntv.FEED
	assert feed in registry.MAINTAINERS and feed.feed == "terrestrial/no-ntv.json" and not feed.complete and feed.feed in guard.read_baseline(guard.BASELINE)
	ids = {r["id"] for r in json.loads((CURATED / "region-ids.json").read_text(encoding="utf-8"))["regions"] if r["id"].startswith("no:")}
	assert {i for i in ids if i.startswith("no:area:")} == {f"no:area:{region_ids.area_code('NO', county)}" for county in COUNTIES.values()}
	assert "no:in-use" in ids and "no:ntv:bergenulriken" in ids and len(ids) == 15 + 1 + len(MAIN) + 2  # and the region of the open list and "all possible channels"
