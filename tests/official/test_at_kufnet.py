"""The cable networks of which only the start frequency is known, kept by hand (curated/cables/start-values.json,
dvbgen/official/parsers/_startvalues.py), and their feeds. The tests of all of them are here; the test file of each has its values."""
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen import networks
from dvbgen.official import guard, network_feed, registry
from dvbgen.official.parsers import _startvalues

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / _startvalues.FILE).read_text(encoding="utf-8")
ENTRIES = {e["feed"]: e for e in json.loads(TEXT)["networks"]}
FEEDS = pytest.mark.parametrize("feed", list(ENTRIES))


def value(feed):
	"""(network key, kHz, kBd, modulation, network ID) of the one line of a feed."""
	line, = registry.BY_NAME[feed].parse(TEXT, Counter())
	return line.network, line.frequency, line.values["symbol_rate"] // 1000, line.values["modulation"], line.nid


def test_kufnet():
	assert value("at-kufnet") == ("AT-kufnet", 402000, 6900, 5, 1)


def test_every_entry_is_a_feed_and_the_other_way_round():
	assert set(ENTRIES) == {s.name for s in registry.SOURCES if s.start_values and s.kind == "json"}


@FEEDS
def test_the_name_says_that_it_is_the_start_frequency_only(feed):
	line, = registry.BY_NAME[feed].parse(TEXT, Counter())
	assert line.name == ENTRIES[feed]["name"] + " (start frequency)" and "start frequency only" in registry.BY_NAME[feed].title
	country = ENTRIES[feed]["country"]
	assert line.network == networks.network_key(country, line.name) == networks.network_key(country, ENTRIES[feed]["name"])


@FEEDS
def test_it_is_kept_by_hand_and_not_complete(feed):
	source, e = registry.BY_NAME[feed], ENTRIES[feed]
	assert source in registry.MAINTAINERS and source.start_values and not source.complete
	assert source.page == e["url"] and source.country == e["country"]
	assert date.fromisoformat(e["checked"]) and (e["dated"] is None or date.fromisoformat(e["dated"]))
	assert guard.read_baseline(guard.BASELINE)[source.feed] == {"transponders": 1, "networks": 1}


@FEEDS
def test_the_feed_is_the_entry(feed):
	source = registry.BY_NAME[feed]
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / source.feed))
	assert [network_feed.record(l) for l in lines] == [network_feed.record(l) for l in source.parse(TEXT, Counter())]
	assert header["source_fetched"][:10] == ENTRIES[feed]["checked"] and header["source"] == feed


@pytest.mark.parametrize("change", [{"symbol_rate": None}, {"symbol_rate": 6875000}, {"frequency": 402}, {"qam": 257}, {"network_id": 0},
	{"feed": "at-other"}], ids=["no symbol rate", "symbol rate in Bd", "MHz", "modulation", "network ID", "no entry"])
def test_a_missing_or_wrong_value_is_refused(change):
	doc = {"format": 1, "networks": [{**ENTRIES["at-kufnet"], **change}]}
	with pytest.raises(ValueError):
		_startvalues.parse(json.dumps(doc), Counter(), "at-kufnet")
	for bad in ("x", "{}", "[]"):
		with pytest.raises(ValueError):
			_startvalues.parse(bad, Counter(), "at-kufnet")
