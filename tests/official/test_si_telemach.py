"""Telemach (SI cable): the start frequency (dvbgen/official/parsers/cables_si_telemach.py).
The text is made up in the layout of the document."""
from collections import Counter

import pytest

from dvbgen.official import guard
from dvbgen.official.parsers import cables_si_telemach

TEXT = "   • Frekvenca: 434000kHz\n   • Modulacija: 64 QAM\n   • Simbolna hitrost: 6875\n   • ID omrežja (ONID): 501\n"


def got(text):
	return [(x.network, x.name, x.nid, x.values["frequency"], x.values["symbol_rate"], x.values.get("modulation")) for x in cables_si_telemach.parse(text, Counter())]


def test_the_values_of_the_document():
	assert got(TEXT) == [("SI-telemach", "Telemach (start frequency)", 501, 434000, 6875000, 3)]


def test_the_feed_is_a_start_frequency_of_the_maintainers():
	feed = cables_si_telemach.FEED
	assert feed.maintainers and feed.start_values and not feed.complete
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 1, "networks": 1}


@pytest.mark.parametrize("old, new", [("(ONID): 501", "(ONID): "), ("6875", "9999"), ("434000", "934000000")],
	ids=["no network ID", "another symbol rate", "no frequency"])
def test_another_document_is_refused(old, new):
	assert old in TEXT
	with pytest.raises(ValueError):
		cables_si_telemach.parse(TEXT.replace(old, new, 1), Counter())
