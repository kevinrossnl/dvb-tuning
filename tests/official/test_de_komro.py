"""komro (DE cable): every frequency of the list (dvbgen/official/parsers/cables_de_komro.py).
The text is made up in the layout of the document, with other programmes."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_komro as komro


def values(lines):
	return {x.values["frequency"] // 1000: (x.values["symbol_rate"], x.values.get("modulation")) for x in lines}


RASTER = [266 + 8 * n for n in range(24)]
KOMRO = ("Kabel TV\n" + "".join(f"Sender {mhz}                 {mhz}          deu       Kanal {mhz} HD         {mhz}   deu\n" for mhz in RASTER[1:])
	+ "Technische Daten für den Sendersuchlauf\n\n    Symbolrate: 6.900\n    Modulation: QAM 256\n    Netz-ID: 11111\n    Erste TV-Frequenz: 266 MHz\n"
	"    Letzte TV-Frequenz: 610 MHz\n\f    MHz         TV Sender nach Frequenz                HD / SD          354   Sender mit Name       SD\n"
	+ "".join(f"     {a}        Sender 1-2-3.tv                    HD            {b}   Eins, Zwei und Drei         SD\n" for a, b in zip(RASTER[::2], RASTER[1::2])))


def test_a_line_per_frequency_with_the_values_for_the_whole_network():
	lines = komro.parse(KOMRO, Stats())  # 266 MHz is only in the table by frequency, as one frequency of the real list
	assert values(lines) == {mhz: (6900000, 5) for mhz in RASTER}
	assert {(x.network, x.name, x.nid) for x in lines} == {("DE-komrorosenheim", "komro Rosenheim", 11111)}  # the network of the open lists


@pytest.mark.parametrize("old, new", [("Symbolrate: 6.900", "Symbolrate: siehe unten"), ("QAM 256", "QAM 255"), ("Netz-ID: 11111", "Netz-ID: 11111\n    Netz-ID: 2"),
	("Erste TV-Frequenz: 266", "Erste TV-Frequenz: 274"), ("Letzte TV-Frequenz: 610", "Letzte TV-Frequenz: 442"), ("Sender 274                 274", "Sender 274                 602"),
	("     266        Sender", "     267        Sender")],
	ids=["no symbol rate", "no modulation", "two network IDs", "first", "last", "a frequency of another table", "not on the raster"])
def test_another_document_is_refused(old, new):
	assert old in KOMRO
	with pytest.raises(ValueError):
		komro.parse(KOMRO.replace(old, new, 1), Stats())


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert komro.FEED.maintainers and not komro.FEED.start_values and not komro.FEED.complete
	assert guard.read_baseline(guard.BASELINE)[komro.FEED.feed] == {"transponders": 27, "networks": 1}
	with pytest.raises(ValueError):
		komro.parse("nothing of the list\n", Stats())
