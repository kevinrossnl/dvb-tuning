"""VOO (BE cable) near Namur: the frequencies of January 2020, kept by hand (curated/cables/be-voo-namur.json), and their feed
(dvbgen/official/parsers/cables_be_voonamur.py)."""
import json
from collections import Counter
from pathlib import Path

import pytest

from dvbgen.official import guard, network_feed
from dvbgen.official.parsers import cables_be_voonamur as voo

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / "curated" / "cables" / "be-voo-namur.json").read_text(encoding="utf-8")
QAM64 = (118500, 126500, 134500, 142500, 150500, 330000, 338000, 346000, 354000, 434000)
QAM256 = (274000, 282000, 306000, 314000, 322000, 362000, 370000, 378000, 386000, 394000, 402000, 410000, 418000)
VALUES = sorted([(khz, 6875000, 3) for khz in QAM64] + [(khz, 6875000, 5) for khz in QAM256])


def values(lines):
	return sorted((x.frequency, x.values["symbol_rate"], x.values["modulation"]) for x in lines)


def test_23_frequencies_also_those_with_half_a_mhz():
	lines = voo.parse(TEXT, Counter())
	assert values(lines) == VALUES and len(VALUES) == 23
	assert {x.network for x in lines} == {"BE-voonamur"}  # not the long list, "BE-voo"


def test_the_feed_has_the_same_lines():
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / voo.FEED.feed))
	assert values(lines) == VALUES and header["generated"] == json.loads(TEXT)["checked"]


def test_the_feed_says_that_it_is_not_from_voo():
	feed = voo.FEED
	assert feed.maintainers and feed.basis is None and not feed.start_values and not feed.complete
	assert "unofficial" in feed.attribution and "not confirmed by VOO" in feed.terms
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 23, "networks": 1}


@pytest.mark.parametrize("change", [{"format": 2}, {"country": "NL"}, {"frequencies": {"64": [274], "256": [274]}}], ids=["format", "country", "a frequency twice"])
def test_another_file_is_refused(change):
	with pytest.raises(ValueError):
		voo.parse(json.dumps({**json.loads(TEXT), **change}), Counter())
