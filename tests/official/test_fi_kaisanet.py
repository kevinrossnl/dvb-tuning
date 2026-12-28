"""Kaisanet (FI cable): every frequency of the list (dvbgen/official/parsers/cables_fi_kaisanet.py).
The text is made up in the layout of the document, with other programmes."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_fi_kaisanet as kaisanet


def values(lines):
	return {x.values["frequency"] // 1000: (x.values["symbol_rate"], x.values.get("modulation")) for x in lines}


MUXES = {n: 210 + 8 * (n - 1) for n in range(2, 36)}  # 218 to 482 MHz
KAISANET = "Kanavanippu Taajuus (MHz)       Kanavatunniste            Kanavapaikka\n\n" + "".join(
	f"MUX {n:<6}   {mhz}                 Kanava {n} HD {extra}       {n}\n" for n, mhz in MUXES.items() for extra in ("", "(alueellinen)"))


def test_only_the_frequencies_whose_symbol_rate_an_open_list_gives():
	stats = Stats()
	lines = kaisanet.parse(KAISANET, stats)
	assert values(lines) == {mhz: (6875000, None) for mhz in range(218, 459, 8)}  # the document gives no modulation, so the line has none
	assert stats == {"frequencies without a symbol rate": 3}  # 466, 474 and 482 MHz
	assert {(x.network, x.name) for x in lines} == {("FI-kaisanet", "Kaisanet")}


@pytest.mark.parametrize("old, new, times", [("   218   ", "   210   ", 1), ("   218   ", "   226   ", -1), ("   218   ", "   219   ", -1), ("MUX", "Nippu", -1)],
	ids=["a multiplex with two frequencies", "two multiplexes on one frequency", "not on the raster", "no rows"])
def test_another_document_is_refused(old, new, times):
	assert old in KAISANET
	with pytest.raises(ValueError):
		kaisanet.parse(KAISANET.replace(old, new, times), Stats())


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert kaisanet.FEED.maintainers and not kaisanet.FEED.start_values and not kaisanet.FEED.complete
	assert guard.read_baseline(guard.BASELINE)[kaisanet.FEED.feed] == {"transponders": 31, "networks": 1}
	with pytest.raises(ValueError):
		kaisanet.parse("nothing of the list\n", Stats())


def test_the_feed_says_that_the_symbol_rate_is_not_of_the_provider():
	assert "not confirmed by Kaisanet" in kaisanet.FEED.terms \
		and kaisanet.FEED.attribution == "Source: Kaisanet (symbol rate: darkball.net, not confirmed by Kaisanet)"
	assert kaisanet.RATE_PAGE.startswith("https://darkball.net/")
