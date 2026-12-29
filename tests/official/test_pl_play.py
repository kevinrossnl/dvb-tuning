"""Play (PL cable, the former UPC networks): the start frequency per voivodeship (dvbgen/official/parsers/cables_pl_play.py). The page is made
up in the form of the real one, with other values."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_pl_play as play

from official_samples import data

SAMPLES = {"pl-play": "play-sample.html"}


def test_one_start_frequency_per_voivodeship():
	lines = play.parse(data("play-sample.html"), Stats())
	assert [(x.network, x.name, x.nid, x.frequency) for x in lines] == [
		("PL-playdolnoslaskie", "Play Dolnośląskie (start frequency)", 40101, 314000),  # the town after it is not in the name
		("PL-playkujawskopomorskie", "Play Kujawsko-Pomorskie (start frequency)", 40102, 322000),
		("PL-playlodzkie", "Play Łódzkie (start frequency)", 40103, 322000)]
	assert {(x.values["symbol_rate"], x.values["modulation"]) for x in lines} == {(6900000, 5)}


@pytest.mark.parametrize("old, new", [("łódzkie", "testowe"), ("łódzkie", "kujawsko-pomorskie"), ("40 103", "40 102"), ("40 103", "70 103"), ("40 103", ""), ("314 000", "314"),
	("314 000", "098 000"), ("Częstotliwość (KHz)", "Częstotliwość (MHz)"), ("<td> 322 000 </td>", "")],
	ids=["an unknown voivodeship", "a voivodeship twice", "a network ID twice", "no network ID of DVB", "no network ID", "MHz", "no frequency of cable", "another head", "a cell less"])
def test_another_page_is_refused(old, new):
	text = data("play-sample.html", "r")
	assert old in text
	with pytest.raises(ValueError):
		play.parse(text.replace(old, new), Stats())


def test_the_feed_says_where_the_symbol_rate_is_from():
	feed = play.FEED
	assert feed.start_values and not feed.maintainers and not feed.complete and "manual of the same module" in feed.terms
	assert guard.read_baseline(guard.BASELINE)[feed.feed] == {"transponders": 14, "networks": 14}
