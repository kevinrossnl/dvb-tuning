"""Telenet (BE cable), the help page: the start frequency (dvbgen/official/parsers/cables_be_telenetcompact.py).
The text is made up in the layout of the document."""
from collections import Counter

import pytest

from dvbgen.official import guard
from dvbgen.official.parsers import cables_be_telenet, cables_be_telenetcompact

TEXT = "Bij Parameters:\na) Frequentie: 290.000 kHz of 290 Mhz\nb) Netwerk-ID: 32 (noord) of 42 (zuid) \nc) Modulatie: 256 QAM \nd)Symboolfrequentie: 6.875 \n"


def got(text):
	return [(x.network, x.name, x.nid, x.values["frequency"], x.values["symbol_rate"], x.values.get("modulation")) for x in cables_be_telenetcompact.parse(text, Counter())]


def test_the_values_of_the_document():
	assert got(TEXT) == [("BE-telenet", "Telenet", None, 290000, 6875000, 5)]
	assert got(TEXT.encode()) == got(TEXT)  # the file of an upload


def test_the_feed_is_a_start_frequency_of_the_maintainers():
	feed = cables_be_telenetcompact.FEED
	assert feed.maintainers and feed.start_values and not feed.complete
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 1, "networks": 1}


@pytest.mark.parametrize("old, new", [("Modulatie: 256", "Modulatie: 999"), ("Symboolfrequentie: 6.875", ""), ("Bij Parameters:", "Frequentie: 298.000 kHz")],
	ids=["no cable modulation", "no symbol rate", "two frequencies"])
def test_another_document_is_refused(old, new):
	assert old in TEXT
	with pytest.raises(ValueError):
		cables_be_telenetcompact.parse(TEXT.replace(old, new, 1), Counter())


def test_the_two_documents_of_telenet_never_give_the_same_line():
	"""One provider, two start frequencies of one network: the page that repeats the frequency of the PDF would count it twice."""
	pdf, = cables_be_telenet.parse("Frequentie de waarde 322000\nModulatie de waarde 256QAM\nSymboolfrequentie de waarde 6875\n", Counter())
	page, = cables_be_telenetcompact.parse(TEXT, Counter())
	assert pdf.network == page.network and pdf.values["frequency"] == cables_be_telenetcompact.OF_THE_PDF != page.values["frequency"]
	with pytest.raises(ValueError, match="not counted twice"):
		cables_be_telenetcompact.parse(TEXT.replace("290.000", "322.000"), Counter())
