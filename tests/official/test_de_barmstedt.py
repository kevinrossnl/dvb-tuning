"""Stadtwerke Barmstedt (DE cable): every frequency of the list (dvbgen/official/parsers/cables_de_barmstedt.py).
The text is made up in the layout of the document, with other programmes."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import NOT_UNDERSTOOD, Stats
from dvbgen.official.parsers import cables_de_barmstedt as barmstedt


def values(lines):
	return {x.values["frequency"] // 1000: (x.values["symbol_rate"], x.values.get("modulation")) for x in lines}


CHANNELS = [(f"D{mhz}", mhz) for mhz in range(114, 171, 8)] + [("S21", 306), ("S22", 314)] + [(f"K{n}", 474 + 8 * (n - 21)) for n in range(46, 64)]
BARMSTEDT = "Kanal      Frequenz            Sender               frei     Auflösung   Signal   Symbol-       Modu-\n" + "".join(
	f"  {name}           {mhz}\n                 Sender {mhz} HD           frei        HD        TV       6900         QAM256\n"
	f"                 Welle {mhz}              frei                  Radio    6900       QAM256\n" for name, mhz in CHANNELS)


def test_a_line_per_block():
	stats = Stats()
	lines = barmstedt.parse(BARMSTEDT + "\f   K63           810\n        Noch einer   frei   HD   TV   6900   QAM256\n", stats)  # goes on after a page break
	assert values(lines) == {mhz: (6900000, 5) for _name, mhz in CHANNELS} and not stats
	assert {(x.network, x.name) for x in lines} == {("DE-stadtwerkebarmstedt", "Stadtwerke Barmstedt")}


@pytest.mark.parametrize("old, new", [("K50           706", "K50           714"), ("D114           114", "D114              "),
	("Sender 306 HD           frei        HD        TV       6900         QAM256", "Sender 306 HD           frei        HD        TV       6900         QAM64"),
	("6900         QAM256", "9000         QAM256")], ids=["another channel", "a programme above the first block", "two modulations", "another symbol rate"])
def test_another_document_is_refused(old, new):
	assert old in BARMSTEDT
	with pytest.raises(ValueError):
		barmstedt.parse(BARMSTEDT.replace(old, new, 1), Stats())


def test_a_row_it_can_not_read_is_counted_and_a_block_without_rows_is_refused():
	stats = Stats()
	barmstedt.parse(BARMSTEDT.replace("Radio    6900       QAM256", "Radio    6,9        QAM256", 1), stats)
	assert stats[NOT_UNDERSTOOD] == 1
	with pytest.raises(ValueError):
		barmstedt.parse(BARMSTEDT + "  K64           818\n", Stats())


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert barmstedt.FEED.maintainers and not barmstedt.FEED.start_values and not barmstedt.FEED.complete
	assert guard.read_baseline(guard.BASELINE)[barmstedt.FEED.feed] == {"transponders": 30, "networks": 1}
	with pytest.raises(ValueError):
		barmstedt.parse("nothing of the list\n", Stats())
