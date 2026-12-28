"""Herzo Media (DE cable): the channel list (dvbgen/official/parsers/cables_de_herzo.py). The text is made up in the layout of the document,
with other programmes."""
import pytest

from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_herzo as herzo

from official_samples import data

SAMPLES = {"de-herzo": "herzo-sample.txt"}


def test_every_frequency_once_and_none_from_the_list_of_changes():
	stats = Stats()
	lines = herzo.parse(data("herzo-sample.txt", "r"), stats)
	# 378 has a second block with encrypted programmes; 362 is only in a sentence about what was switched off
	assert [x.frequency // 1000 for x in lines] == [*range(370, 507, 8), *range(618, 723, 8), 794]
	assert {(x.network, x.name, x.values["symbol_rate"], x.values["modulation"]) for x in lines} == {("DE-herzomedia", "Herzo Media", 6900000, 5)}
	assert stats.day == "2026-10-13"


@pytest.mark.parametrize("old, new, message", [
	("S31 - 386 MHz", "S31 - 394 MHz", "S31 is not at 394"), ("386 MHz - 6.900 - Qam 256", "386 MHz - 6.900", "a block without"), ("386 MHz - 6.900", "386 MHz - 6,900", "a block without"),
	("386 MHz - 6.900", "386 MHz - 9.900", "9900 kBd"), ("S31 - 386 MHz", "T31 - 386 MHz", "a block without"), ("K61 - 794 MHz - 6.900 - Qam 256", "S30 - 378 MHz - 6.900 - Qam 64", "two sets"),
	("HERZOkabel Digital", "Digital", "a block without")],
	ids=["another channel", "no modulation", "another way of writing", "no symbol rate of cable", "an unknown channel name", "two sets of values", "another title"])
def test_another_document_is_refused(old, new, message):
	text = data("herzo-sample.txt", "r")
	assert old in text
	with pytest.raises(ValueError, match=message):
		herzo.parse(text.replace(old, new), Stats())


def test_a_short_list_is_refused():
	text = data("herzo-sample.txt", "r")
	with pytest.raises(ValueError, match="fewer than 30"):
		herzo.parse(text[:text.index("K41")], Stats())
