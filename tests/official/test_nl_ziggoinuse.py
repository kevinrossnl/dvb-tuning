"""Ziggo (NL cable): the frequencies in use in July 2025, kept by hand (curated/cables/nl-ziggo-in-use.json), and their feed
(dvbgen/official/parsers/cables_nl_ziggoinuse.py)."""
import json
from collections import Counter
from pathlib import Path

import pytest

from dvbgen import networks
from dvbgen.model import CABLE
from dvbgen.official import guard, network_feed, vote
from dvbgen.official.parsers import cables_nl_ziggoinuse as ziggo

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "curated" / "cables" / "nl-ziggo-in-use.json").read_text(encoding="utf-8")
VALUES = sorted([(mhz * 1000, 6900000, 5) for mhz in range(266, 475, 8)] + [(474000, 6875000, 5)])


def values(lines):
	return sorted((x.frequency, x.values["symbol_rate"], x.values["modulation"]) for x in lines)


def test_27_frequencies_and_474_mhz_with_two_symbol_rates():
	lines = ziggo.parse(TEXT, Counter())
	assert values(lines) == VALUES and len({x.frequency for x in lines}) == 27
	assert {x.network for x in lines} == {"NL-ziggochannelsinuse"}  # not the long list, "NL-ziggo"


def test_both_lines_of_474_mhz_reach_the_list():
	path = ROOT / "inputs" / "feeds" / ziggo.FEED.feed
	header, lines = network_feed.read(str(path))
	assert values(lines) == VALUES and header["generated"] == json.loads(TEXT)["checked"]
	net, = networks.combine(vote.observations(header["source"], lines, CABLE), CABLE).networks
	assert sorted((t.frequency, t.symbol_rate, t.modulation) for t in net.transponders) == VALUES


def test_the_feed_says_that_it_is_not_from_ziggo():
	feed = ziggo.FEED
	assert feed.maintainers and feed.basis is None and not feed.start_values and not feed.complete
	assert "unofficial" in feed.attribution and "not confirmed by Ziggo" in feed.terms
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 28, "networks": 1}


@pytest.mark.parametrize("change", [{"format": 2}, {"country": "BE"}, {"frequencies": {"64": [266], "256": [266, 474]}}, {"other_symbol_rates": {"6875": [482]}},
	{"other_symbol_rates": {"6900": [474]}}], ids=["format", "country", "a frequency twice", "a frequency that is not in the list", "the same symbol rate"])
def test_another_file_is_refused(change):
	with pytest.raises(ValueError):
		ziggo.parse(json.dumps({**json.loads(TEXT), **change}), Counter())
	with pytest.raises(ValueError):
		ziggo.parse("no json", Counter())
