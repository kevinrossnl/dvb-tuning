"""MPY (FI cable): the list the maintainers read (dvbgen/official/parsers/cables_fi_mpy.py). DOCUMENT has the headings of the edition of 11/2025; the
other texts are made up."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_fi_mpy as mpy

MHZ = [*range(154, 298, 8), *range(322, 466, 8)]  # 36
TOP = "MPY kanavaniput ja taajuudet 11/2025\nSymbolinopeus 6875, modulaatio 256-QAM, verkkotunnus 191\n"
LIST = TOP + "\n".join(f"Kanavanippu {i}   {m} MHz   Yle TV1 (1), MTV3 ({200 + i})" for i, m in enumerate(MHZ, 1))
TABLE = TOP + "\n".join(["Nippu    Taajuus (MHz)    Kanavat", *(f"{i:<9}{m:^13}    Kanava {300 + i}" for i, m in enumerate(MHZ, 1))])


# The channel bundles 1 to 37 of the document, without 33 (0)
BUNDLES = [234, 370, 362, 354, 346, 338, 322, 314, 434, 306, 298, 290, 282, 274, 266, 250, 258, 330, 186, 194, 202, 210, 218, 226, 378, 386, 394, 242,
	402, 410, 418, 426, 0, 442, 450, 458, 466]
DOCUMENT = ("MPY KAAPELI-TV, kanavaniput                                 11/2025\n\nKaikki kanavat QAM256, Symbol rate 6,875 Msym/s. Network-ID: 191.\n"
	+ "".join(f"Kanavanippu {n} ({mhz} MHz)                                      Ohj. Nro     Salaus    CableReadyHD\nTV5 HD                 {200 + n}   Vapaa   x\n"
		for n, mhz in enumerate(BUNDLES, 1) if mhz) + "Kanavanippu 2 (370 MHz)   Ohj. Nro   Salaus CableReadyHD\n")


def test_the_document_of_november_2025():
	"""36 bundles, one without channels a second time on the last page; the network ID goes with every line."""
	lines = mpy.parse(DOCUMENT, Stats())
	assert [x.frequency for x in lines] == [1000 * m for m in range(186, 467, 8)] and len(lines) == 36
	assert {(x.values["symbol_rate"], x.values["modulation"], x.nid) for x in lines} == {(6875000, 5, 191)}
	with pytest.raises(ValueError):
		mpy.parse(DOCUMENT.replace("Network-ID: 191.", "Network-ID: 191. Network-ID: 192."), Stats())


@pytest.mark.parametrize("text", [LIST, TABLE, TABLE.replace("6875", "6,875")], ids=["with the unit", "a table", "the rate in MBd"])
def test_every_frequency_with_the_one_rate_and_modulation(text):
	lines = mpy.parse(text, Stats())
	assert [(x.network, x.values) for x in lines] == [("FI-mpy", {"frequency": m * 1000, "symbol_rate": 6875000, "modulation": 5}) for m in MHZ]


@pytest.mark.parametrize("old, new", [("6875", "6875 tai 6900"), ("6875", "-"), ("256-QAM", "64-QAM ja 256-QAM"), ("256-QAM", "-"), ("162", "158"), ("MHz", "")],
	ids=["two rates", "no rate", "two modulations", "no modulation", "too close", "no frequencies"])
def test_another_document_is_refused(old, new):
	assert old in LIST
	with pytest.raises(ValueError):
		mpy.parse(LIST.replace(old, new), Stats())


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert mpy.FEED.maintainers and mpy.FEED.feed == "cables/fi-mpy.json"
	assert guard.read_baseline(guard.BASELINE)[mpy.FEED.feed] == {"transponders": 36, "networks": 1}
