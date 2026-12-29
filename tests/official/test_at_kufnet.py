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
ENTRIES = {}  # feed: its entries, one per network
for e in json.loads(TEXT)["networks"]:
	ENTRIES.setdefault(e["feed"], []).append(e)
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
	assert ("start frequency only" if len(ENTRIES[feed]) == 1 else "start frequencies only") in registry.BY_NAME[feed].title
	for line, e in zip(registry.BY_NAME[feed].parse(TEXT, Counter()), ENTRIES[feed]):
		assert line.name == e["name"] + " (start frequency)"
		assert line.network == networks.network_key(e["country"], line.name) == networks.network_key(e["country"], e["name"])


@FEEDS
def test_it_is_kept_by_hand_and_not_complete(feed):
	source = registry.BY_NAME[feed]
	assert source in registry.MAINTAINERS and source.start_values and not source.complete
	for e in ENTRIES[feed]:
		assert source.page == e["url"] and source.country == e["country"]
		assert date.fromisoformat(e["checked"]) and (e["dated"] is None or date.fromisoformat(e["dated"]))
	assert guard.read_baseline(guard.BASELINE)[source.feed] == {"transponders": len(ENTRIES[feed]), "networks": len(ENTRIES[feed])}


@FEEDS
def test_the_feed_is_the_entry(feed):
	source = registry.BY_NAME[feed]
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / source.feed))
	assert [network_feed.record(l) for l in lines] == [network_feed.record(l) for l in network_feed.unique(source.parse(TEXT, Counter()))]
	assert {header["source_fetched"][:10]} == {e["checked"] for e in ENTRIES[feed]} and header["source"] == feed


@pytest.mark.parametrize("change", [{"symbol_rate": None}, {"symbol_rate": 6875000}, {"frequency": 402}, {"qam": 257}, {"network_id": 0},
	{"feed": "at-other"}], ids=["no symbol rate", "symbol rate in Bd", "MHz", "modulation", "network ID", "no entry"])
def test_a_missing_or_wrong_value_is_refused(change):
	doc = {"format": 1, "networks": [{**ENTRIES["at-kufnet"][0], **change}]}
	with pytest.raises(ValueError):
		_startvalues.parse(json.dumps(doc), Counter(), "at-kufnet")
	for bad in ("x", "{}", "[]"):
		with pytest.raises(ValueError):
			_startvalues.parse(bad, Counter(), "at-kufnet")


def test_a_network_that_is_there_twice_is_refused():
	entry = ENTRIES["at-kufnet"][0]
	for second, count in (({"name": "Other"}, 2), ({}, None)):
		text = json.dumps({"format": 1, "networks": [entry, {**entry, **second}]})
		if count:
			assert len(_startvalues.parse(text, Counter(), "at-kufnet")) == count
			continue
		with pytest.raises(ValueError, match="twice"):
			_startvalues.parse(text, Counter(), "at-kufnet")
