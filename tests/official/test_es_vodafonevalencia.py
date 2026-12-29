"""Vodafone Spain (cable) near Valencia: a scan of August 2026, kept by hand (curated/cables/es-vodafone-valencia.json), and its feed
(dvbgen/official/parsers/cables_es_vodafonevalencia.py)."""
import json
from collections import Counter
from pathlib import Path

import pytest

from dvbgen.official import guard, network_feed
from dvbgen.official.parsers import cables_es_vodafonevalencia as vodafone

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "curated" / "cables" / "es-vodafone-valencia.json").read_text(encoding="utf-8")
VALUES = [(mhz * 1000, 6875000, 5) for mhz in (266, *range(330, 451, 8))]


def values(lines):
	return sorted((x.frequency, x.values["symbol_rate"], x.values["modulation"]) for x in lines)


def test_17_frequencies_in_a_network_of_their_own():
	lines = vodafone.parse(TEXT, Counter())
	assert values(lines) == VALUES and len(VALUES) == 17
	assert {x.network for x in lines} == {"ES-vodafonevalencia"}  # not the whole of Spain


def test_the_feed_has_the_same_lines():
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / vodafone.FEED.feed))
	assert values(lines) == VALUES and header["generated"] == json.loads(TEXT)["checked"]


def test_the_feed_says_that_it_is_not_from_vodafone():
	feed = vodafone.FEED
	assert feed.maintainers and feed.basis is None and not feed.start_values and not feed.complete
	assert "unofficial" in feed.attribution and "not confirmed by Vodafone" in feed.terms
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 17, "networks": 1}


@pytest.mark.parametrize("change", [{"format": 2}, {"country": "PT"}, {"frequencies": {"64": [266], "256": [266]}}], ids=["format", "country", "a frequency twice"])
def test_another_file_is_refused(change):
	with pytest.raises(ValueError):
		vodafone.parse(json.dumps({**json.loads(TEXT), **change}), Counter())
