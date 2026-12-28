"""Vodafone (DE cable): the plan of after the change of 2025/2026 (dvbgen/official/parsers/cables_de_vodafone.py). The page is made up in the layout of the
real one, with other programmes."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_vodafone as vodafone

CHANNELS = [(f"S{n}", 306 + 8 * (n - 21), 256) for n in range(26, 42)] + [(f"E{n}", 474 + 8 * (n - 21), 256) for n in range(21, 31)] + [("E38", 610, 64)]
PAGE = ("<html><body><h1 id=\"firstHeading\">DVB-C/2026 (nach der Umbelegung)</h1>\n<table><tbody><tr><td>Chronik</td></tr><tr><td><table><tr><td>2025</td></tr></table></td></tr></table>\n"
	"<table><tbody><tr><th rowspan=\"2\">Technische Parameter\n</th><th rowspan=\"2\">Anbieter\n</th><th colspan=\"2\">Sender<br />(TV)\n</th></tr>\n"
	"<tr><th>Vodafone Deutschland\n</th><th>Vodafone West\n</th></tr>\n"
	+ "".join(f"<tr><td align=\"center\">{c} / {mhz} MHz / {qam}QAM\n</td><td>Vodafone\n</td><td colspan=\"2\">Sender 114<br />Sender B\n</td></tr>\n" for c, mhz, qam in CHANNELS)
	+ "</tbody></table></body></html>")


def test_a_line_per_channel_with_the_symbol_rate_of_the_other_page():
	lines = vodafone.parse(PAGE.encode(), Stats())
	assert [(x.frequency // 1000, x.values["symbol_rate"], x.values["modulation"]) for x in lines] == [(mhz, 6900000, 3 if qam == 64 else 5) for _, mhz, qam in CHANNELS]
	assert {(x.network, x.name) for x in lines} == {("DE-vodafone", "Vodafone Deutschland")}


def test_the_page_of_a_later_year_is_read_too():
	assert len(vodafone.parse(PAGE.replace("2026 (nach der Umbelegung)", "2027"), Stats())) == len(CHANNELS)


@pytest.mark.parametrize("old, new, message", [
	("nach der Umbelegung", "vor der Umbelegung", "not the page"),
	("DVB-C/2026 (nach der Umbelegung)", "DVB-C/2023", "not the page"),
	("Technische Parameter", "Kanal", "0 tables"),
	("Vodafone West", "Vodafone Ost", "no channel"),
	("S26 / 346 MHz", "S26 / 354 MHz", "not on 354 MHz"),
	("S27 / 354 MHz", "S26 / 346 MHz", "there twice"),
	("S27 / 354 MHz / 256QAM", "S27 / 354 MHz", "no channel"),
	("S27 / 354 MHz / 256QAM", "S27 / 354 MHz / 1024QAM", "no channel")])
def test_another_page_is_refused(old, new, message):
	assert old in PAGE
	with pytest.raises(ValueError, match=message):
		vodafone.parse(PAGE.replace(old, new), Stats())


def test_half_a_table_is_refused():
	with pytest.raises(ValueError, match="channels instead of"):
		vodafone.parse(PAGE[:PAGE.index("<tr><td align=\"center\">S41")] + "</tbody></table></body></html>", Stats())


def test_the_feed_is_of_the_maintainers_and_says_what_the_site_is():
	assert vodafone.FEED.maintainers and vodafone.FEED.basis is None and "unofficial" in vodafone.FEED.attribution
	assert guard.read_baseline(guard.BASELINE)[vodafone.FEED.feed] == {"transponders": 27, "networks": 1}
