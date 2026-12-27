"""One (HU cable): the start frequency (dvbgen/official/parsers/cables_hu_one.py).
The text is made up in the layout of the document."""
from collections import Counter

import pytest

from dvbgen.official import guard
from dvbgen.official.parsers import cables_hu_one

TEXT = ("  a kártya                 9. Frekvencia beírása: 346000 KHz vagy 346 MHz.\n                         10. J  elsebesség megadása: 6.9 MS/s vagy\n"
	"                             6900 kS/s.\n                         11. Moduláció megadása: QAM 64 vagy 64.\nVáros  43 116\nFalu  43 125\n")


def got(text):
	return [(x.network, x.name, x.nid, x.values["frequency"], x.values["symbol_rate"], x.values.get("modulation")) for x in cables_hu_one.parse(text, Counter())]


def test_the_values_of_the_document():
	assert got(TEXT) == [("HU-one", "One (start frequency)", None, 346000, 6900000, 3)]


def test_the_feed_is_a_start_frequency_of_the_maintainers():
	feed = cables_hu_one.FEED
	assert feed.maintainers and feed.start_values and not feed.complete
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 1, "networks": 1}


@pytest.mark.parametrize("old, new", [("346000 KHz", "34600 KHz"), ("6900 kS/s", "6.9 MS/s"), ("QAM 64", "QAM 63")],
	ids=["no frequency", "no symbol rate", "no modulation"])
def test_another_document_is_refused(old, new):
	assert old in TEXT
	with pytest.raises(ValueError):
		cables_hu_one.parse(TEXT.replace(old, new, 1), Counter())
