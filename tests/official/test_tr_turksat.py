"""Türksat KabloTV (TR cable): every frequency of the list (dvbgen/official/parsers/cables_tr_turksat.py).
The page is made up in the layout of the real one, with other programmes."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_tr_turksat as turksat

# the made-up page in tests/data/cables-terrestrial/ (official_samples.raw_dir)
SAMPLES = {"tr-turksat": "turksat-sample.html"}
HEAD = "<tr><th>No</th><th>Kanal</th><th>Tip</th><th>Frekans</th><th>Analog Frekans</th></tr>"
MHZ = range(298, 531, 8)


def page(rows, head=HEAD):
	return "<html><body><table>" + head + "".join(f"<tr><td>{i}</td><td>Kanal {i}</td><td>HD</td><td>{v}</td><td></td></tr>" for i, v in enumerate(rows, 1)) \
		+ "</table></body></html>"


ROWS = [f"{f} MHz 256 QAM      " for f in MHZ if f != 298] + ["298 Mhz 256 QAM", "530 MHz 256 QAM", "-"]


def test_every_frequency_once_also_written_as_mhz_with_a_small_letter():
	stats = Stats()
	lines = turksat.parse(page(ROWS), stats)
	assert [x.values["frequency"] for x in lines] == [f * 1000 for f in MHZ]
	assert {(x.values["symbol_rate"], x.values["modulation"]) for x in lines} == {(6900000, 5)}
	assert {(x.network, x.name) for x in lines} == {("TR-turksatkablotv", "Türksat KabloTV")}
	assert stats == {"programmes without a digital frequency": 1}


def test_a_row_that_is_not_understood_is_counted():
	stats = Stats()
	turksat.parse(page(ROWS + ["yakında"]), stats)
	assert stats["rows not understood"] == 1


@pytest.mark.parametrize("data", [page(ROWS, HEAD.replace("Frekans<", "Frekanslar<", 1)), page(ROWS + ["306 MHz 64 QAM"]), page(ROWS + ["300 MHz 256 QAM"]),
	page(ROWS[:5]), "<html></html>"], ids=["another table", "another modulation", "not on the raster", "too few", "no table"])
def test_another_page_is_refused(data):
	with pytest.raises(ValueError):
		turksat.parse(data, Stats())


def test_the_feed_says_that_the_symbol_rate_is_not_of_the_provider():
	assert "not confirmed by Türksat" in turksat.FEED.terms and "not confirmed by Türksat" in turksat.FEED.attribution
	assert guard.read_baseline(guard.BASELINE)[turksat.FEED.feed] == {"transponders": 29, "networks": 1}
