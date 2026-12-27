"""Oschatz (DE cable): every frequency of the list (dvbgen/official/parsers/cables_de_oschatz.py).
The text is made up in the layout of the document, with other programmes."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_oschatz as oschatz


def values(lines):
	return {x.values["frequency"] // 1000: (x.values["symbol_rate"], x.values.get("modulation")) for x in lines}


def table(left, right):
	"""Rows of two tables next to each other: the MHz of the left one (None: none) and of the right one."""
	return "".join(f"{'Sender A':<48}{(f'{a} MHz' if a else ''):<18}{'Sender B':<42}{b} MHz\n{'':<49}(S 1)\n" for a, b in zip(left, right))


OSCHATZ = ("Hörfunk                     Frequenz\nSymbolrate: 6900 QAM: 64     (Kanal)\n                             402 MHz\n"
	"Symbolrate 6900 QAM: 256     (Kanal)\n                             137 MHz\n\f"
	+ f"{'Symbolrate: 6900 - QAM 64':<49}{'(Kanal)':<17}{'Symbolrate: 6900 - QAM 256':<43}(Kanal)\n"
	+ table([338, 362, 402, 442], [129, 137, 145, 290]) + table([None] * 10, range(474, 547, 8))
	+ f"{'':<66}{'Symbolrate: 6900 - QAM 256':<43}(Kanal)\n" + table([450] + [None] * 7, range(554, 611, 8)))


def test_a_frequency_has_the_values_of_the_head_of_its_column():
	lines = oschatz.parse(OSCHATZ, Stats())
	assert values(lines) == {**{mhz: (6900000, 3) for mhz in (338, 362, 402, 442, 450)}, **{mhz: (6900000, 5) for mhz in (129, 137, 145, 290, *range(474, 611, 8))}}
	assert {(x.network, x.name) for x in lines} == {("DE-oschatzerwohnstatten", "Oschatzer Wohnstätten")}


@pytest.mark.parametrize("old, new", [("  137 MHz\n\f", "  402 MHz\n\f"), ("(Kanal)", "       "), ("QAM: 64     (Kanal)", "QAM: 64     (Kanal)      (Kanal)"),
	("Sender A                                        338 MHz", "Sender A         338 MHz                               "), ("362 MHz", "340 MHz"), ("QAM 64", "QAM 63"), ("402 MHz", "902 MHz")],
	ids=["two modulations", "a head without a column", "a column without a head", "no head above it", "too close", "no modulation", "no frequency"])
def test_another_document_is_refused(old, new):
	assert old in OSCHATZ
	with pytest.raises(ValueError):
		oschatz.parse(OSCHATZ.replace(old, new, 1), Stats())


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert oschatz.FEED.maintainers and not oschatz.FEED.start_values and not oschatz.FEED.complete
	assert guard.read_baseline(guard.BASELINE)[oschatz.FEED.feed] == {"transponders": 37, "networks": 1}
	with pytest.raises(ValueError):
		oschatz.parse("nothing of the list\n", Stats())
