"""Leucom (CH cable): the start frequencies of two networks (dvbgen/official/parsers/cables_ch_leucom.py).
The text is made up in the layout of the document."""
from collections import Counter

import pytest

from dvbgen.official import guard
from dvbgen.official.parsers import cables_ch_leucom

TEXT = ("Sendersuchlauf Digital TV Stafag Gebiet\nSendersuchlauf Digital TV in Eschlikon\nSendersuchlauf Digital TV Stafag Gebiet\n\nText\n\nNetzwerk-ID: 200\n"
	"Frequenz: 458000\nSymbolrate: 6900\nQAM: 64 QAM\nLCN: Ein\n\nSendersuchlauf Sony mit DVB-C\n\nSendersuchlauf Digital TV in Eschlikon\n\nEschlikon\n"
	"Netzwerk-ID: 43051\nNetzwerk-Frequenz: 426000\nSymbolrate: 6900\nQAM-Modulation: 64 QAM\nLCN: Aus\n")


def got(text):
	return [(x.network, x.name, x.nid, x.values["frequency"], x.values["symbol_rate"], x.values.get("modulation")) for x in cables_ch_leucom.parse(text, Counter())]


def test_the_values_of_the_document():
	assert got(TEXT) == [("CH-leucomstafag", "Leucom, Stafag (start frequency)", 200, 458000, 6900000, 3),
		("CH-leucomeschlikon", "Leucom, Eschlikon (start frequency)", 43051, 426000, 6900000, 3)]
	assert got(TEXT.encode()) == got(TEXT)  # the file of an upload


def test_the_feed_is_a_start_frequency_of_the_maintainers():
	feed = cables_ch_leucom.FEED
	assert feed.maintainers and feed.start_values and not feed.complete
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 2, "networks": 2}


@pytest.mark.parametrize("old, new", [("Symbolrate: 6900\nQAM:", "QAM:"), ("in Eschlikon\n\nEschlikon", "in Musterdorf\n\nMusterdorf"), ("Netzwerk-ID: 43051", ""), ("Netzwerk-ID: 43051", "Netzwerk-ID: 70000"), ("Frequenz: 458000\n", "Frequenz: 458000\nFrequenz: 466000\n")],
	ids=["no symbol rate", "another network", "no network ID", "another network ID", "two frequencies"])
def test_another_document_is_refused(old, new):
	assert old in TEXT
	with pytest.raises(ValueError):
		cables_ch_leucom.parse(TEXT.replace(old, new, 1), Counter())
