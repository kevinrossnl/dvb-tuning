"""Belarus: the transmitters of Beltelecom per region (curated/terrestrial/by-channel-plan.json)."""
import json
from collections import Counter, defaultdict
from datetime import date

import pytest

from dvbgen import region_ids
from dvbgen.official import channelplan, guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_by_beltelecom as by

from test_ge_comcom import ROOT, run

# Region -> the rows of the table for multiplex 1, 2, 3, regional and HD
ROWS = {"Brest": (11, 10, 10, 3, 0), "Gomel": (15, 14, 14, 2, 0), "Grodno": (15, 15, 15, 0, 0), "Minsk": (22, 21, 21, 3, 1),
	"Mogilev": (13, 11, 11, 1, 0), "Vitebsk": (18, 18, 18, 2, 0)}
MULTIPLEXES = ("1", "2", "3", "regional", "HD")
# The stations of the type RTPS in the table, one per region: they keep a region of their own
MAIN = {"Rakitnitsa (Brest)": [34, 40, 44, 47], "Gomel": [24, 30, 38, 44], "Grodno": [34, 37, 42], "Kolodishchi (Minsk)": [27, 29, 32, 33, 48],
	"Polykovichi (Mogilev)": [21, 32, 33, 48], "Vitebsk": [31, 41, 43, 48]}


def text():
	return (ROOT / by.FILE).read_text(encoding="utf-8")


def sites():
	return json.loads(text())["areas"]


def parse():
	return by.parse(text(), Counter())


def mhz(channels):
	return [306 + 8 * c for c in sorted(channels)]


def test_every_row_of_the_table_is_there():
	"""284 rows; the table names one station in three ways (Kolodishchi) and one in two (Volosovichi)."""
	got = {cc: tuple(sum(m in s["multiplexes"] for s in sites() if s["area"] == f"{cc} Region") for m in MULTIPLEXES) for cc in ROWS}
	assert got == ROWS and sum(map(sum, got.values())) == 284 == len(parse())
	assert len(sites()) == 94 and sum(len(s["official"].split(", ")) for s in sites()) == 97


def test_the_channels_of_a_site_are_those_of_its_multiplexes():
	assert all(s["channels"] == sorted(s["multiplexes"].values()) for s in sites())
	found = {s["name"]: s["multiplexes"] for s in sites()}
	assert found["Minsk"] == {"1": 48} and found["Bobruysk"] == {"1": 47, "2": 28, "3": 40}
	assert found["Kopyl"] == {"1": 34, "2": 43, "3": 47} and found["Braslav"] == {"1": 43, "2": 23, "3": 21}
	assert found["Dolginovo (Minsk Region)"] == {"1": 44, "2": 41, "3": 34} and found["Dolginovo (Vitebsk Region)"] == {"1": 43, "2": 23, "3": 21}


def test_the_lines_have_the_area_and_no_system():
	lines = parse()
	assert {l.area for l in lines} == {f"{cc} Region" for cc in ROWS}
	assert all(l.values == {"centre_frequency": l.frequency * 1000, "bandwidth": 0} for l in lines)
	assert len({l.network for l in lines}) == 94


def test_the_regions_of_the_output(tmp_path, monkeypatch):
	"""The country list, a list per region and the six main stations; the relays are in the list of their region."""
	got, regions = run(tmp_path, monkeypatch, by)
	assert [name for name, _ in got] == ["Belarus: channels in use", *(f"Belarus: {cc} Region, all sites" for cc in sorted(ROWS)), *sorted(MAIN)]
	got, per = dict(got), defaultdict(set)
	for s in sites():
		per[s["area"]] |= set(s["channels"])
	assert got["Belarus: channels in use"] == mhz(set().union(*per.values())) == list(range(474, 691, 8))
	assert all(got[f"Belarus: {area}, all sites"] == mhz(channels) for area, channels in per.items())
	assert {name: got[name] for name in MAIN} == {name: mhz(channels) for name, channels in MAIN.items()}
	ids = {channelplan.plain(r["name"]): r["id"] for r in regions}
	assert ids["Belarus: channels in use"] == "by:in-use" and ids["Belarus: Mogilev Region, all sites"] == "by:area:BY-MA"
	assert set(region_ids.AREA_CODES["BY"]) == {f"{cc} Region" for cc in ROWS}


def test_the_feed_is_the_plan():
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / by.FEED.feed))
	key = lambda l: (l.network, l.name, l.area, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, parse()))
	checked = json.loads(text())["checked"]
	assert date.fromisoformat(checked) and header["source_fetched"][:10] == checked and header["source"] == by.FEED.name


def test_it_is_never_fetched_and_not_complete():
	assert by.FEED in registry.MAINTAINERS and by.FEED not in registry.WORKFLOW and not by.FEED.complete
	assert by.FEED.feed in guard.read_baseline(guard.BASELINE)


@pytest.mark.parametrize("bad", [{"country": "RU"}, {"areas": []}, {"system": "DVB-S"}])
def test_what_is_not_the_plan_is_refused(bad):
	with pytest.raises(ValueError):
		by.parse(json.dumps({**json.loads(text()), **bad}), Counter())
