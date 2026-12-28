"""Antenne Hohenmölsen (DE cable): the television programmes (dvbgen/official/parsers/cables_de_hohenmoelsen.py). The text is made up in the
layout of the document, with other programmes."""
import pytest

from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_hohenmoelsen as hohenmoelsen

from official_samples import data

SAMPLES = {"de-hohenmoelsen": "hohenmoelsen-sample.txt"}


def test_every_frequency_in_use():
	stats = Stats()
	lines = hohenmoelsen.parse(data("hohenmoelsen-sample.txt", "r"), stats)
	assert [x.frequency // 1000 for x in lines] == [m for m in range(114, 379, 8) if m != 202]
	assert [x.frequency // 1000 for x in lines if x.values["modulation"] == 3] == [m for m in range(122, 379, 32)]
	assert {(x.network, x.name, x.values["symbol_rate"]) for x in lines} == {("DE-antennehohenmolsen", "Antenne Hohenmölsen", 6900000)}
	assert [(x.frequency // 1000, x.status) for x in stats.rest] == [(202, "planned")]
	assert stats.day == "2025-10"  # the newest of the two pages


@pytest.mark.parametrize("old, new, message", [
	("    250  ", "    258  ", "258 MHz is there twice"), ("    250  ", "    251  ", "251 MHz"), ("6.900      (HbbTV)", "(HbbTV)", "not understood"), ("6.900      (HbbTV)", "9.900      (HbbTV)", "9900 kBd"),
	("Sender 7, Sender 8", "reserviert", "1 reserved"), ("Digitale Fernsehprogramme", "Digitale Radioprogramme", "not the list")],
	ids=["twice", "no channel", "no symbol rate", "no symbol rate of cable", "reserved outside a row", "another list"])
def test_another_document_is_refused(old, new, message):
	text = data("hohenmoelsen-sample.txt", "r")
	assert old in text
	with pytest.raises(ValueError, match=message):
		hohenmoelsen.parse(text.replace(old, new), Stats())


def test_the_link_of_the_television_programmes():
	page = ('<a href="/images/programm/AVH%20-%20Digitale%20Radioprogramme%2009-2026.pdf">'
		'<a href="/images/programm/AVH%20-%20Digitale%20Fernsehprogramme%2009-2026.pdf">')
	assert hohenmoelsen.FEED.file_url(page) == "https://www.antenne-hohenmoelsen.de/images/programm/AVH%20-%20Digitale%20Fernsehprogramme%2009-2026.pdf"
