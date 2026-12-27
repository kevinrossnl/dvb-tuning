"""Digi (RO cable): the start frequency, without a modulation (dvbgen/official/parsers/cables_ro_digi.py).
The text is made up in the layout of the document."""
from collections import Counter

import pytest

from dvbgen.official import guard
from dvbgen.official.parsers import cables_ro_digi

TEXT = "   setări:\n       A. Frecvenţă: 306000 KHz\n       B. Frecvenţă symbol: 6900 KS/s\n"


def got(text):
	return [(x.network, x.name, x.nid, x.values["frequency"], x.values["symbol_rate"], x.values.get("modulation")) for x in cables_ro_digi.parse(text, Counter())]


def test_the_values_of_the_document():
	assert got(TEXT) == [("RO-digitv", "DigiTV", None, 306000, 6900000, None)]


def test_the_feed_is_a_start_frequency_of_the_maintainers():
	feed = cables_ro_digi.FEED
	assert feed.maintainers and feed.start_values and not feed.complete
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 1, "networks": 1}


@pytest.mark.parametrize("old, new", [("symbol: 6900", "symbol: 690"), ("306000", "966000"), ("   setări:", "Frecvenţă: 322000 KHz")],
	ids=["no symbol rate", "no cable frequency", "two frequencies"])
def test_another_document_is_refused(old, new):
	assert old in TEXT
	with pytest.raises(ValueError):
		cables_ro_digi.parse(TEXT.replace(old, new, 1), Counter())
