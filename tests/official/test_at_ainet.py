"""AiNet (AT cable): the frequency list (dvbgen/official/parsers/cables_at_ainet.py), on a trimmed copy of the source."""
import pytest

from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_at_ainet as ainet

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"at-ainet": "ainet-sample.txt"}


def test_one_line_per_frequency_with_radio_sky_and_the_channels_below_470_mhz():
	stats = Stats()
	lines = ainet.parse(data("ainet-sample.txt", "r"), stats)
	assert [x.frequency // 1000 for x in lines] == [434, 450, 474, 490, 522, 538, 586, 602, 610, 642, 658, 666, 674, 706, 754, 770]
	assert {(x.network, x.nid, x.values["symbol_rate"], x.values["modulation"]) for x in lines} == {
		("AT-ainettelekommunikationsnetzwerk", 1, 6900000, 5)}
	assert stats.day == "2026-09"


def test_a_row_with_the_frequency_of_another_channel_is_left_out():
	stats = Stats()
	ainet.parse(data("ainet-sample.txt", "r"), stats)
	assert stats == {"left out: channel and frequency do not agree": 3}
	assert [(x.frequency // 1000, x.status, x.more["extra"]["channel"]) for x in stats.rest] == [
		(522, "implausible", "C38"), (586, "implausible", "C27"), (610, "implausible", "C35")]


@pytest.mark.parametrize("old, new, message", [
	("Symbolrate: 6900", "", "symbol rate"), ("Netzwerk ID: 1", "Netzwerk ID: 1 Netzwerk ID: 2", "network ID"), ("256 QAM", "999 QAM", "QAM 999"),
	("Startfrequenz: 474", "Startfrequenz: 482", "start frequency"), ("C44   658", "C44   MHz", "without a frequency"),
	("S39                450", "S39", "without a frequency")],
	ids=["no symbol rate", "two network IDs", "no cable modulation", "another start", "a channel alone", "a channel alone, next to its name"])
def test_a_changed_document_is_refused(old, new, message):
	text = data("ainet-sample.txt", "r")
	assert old in text
	with pytest.raises(ValueError, match=message):
		ainet.parse(text.replace(old, new), Stats())


def test_the_link_is_the_one_under_its_heading():
	card = '<h3>{}</h3><p>PDF</p><p><a class="btn" href="/web/content/{}?unique=50ca1e" target="_blank">Download</a></p>'
	page = card.format("Preise", 9001) + card.format("Kabel-TV Frequenzliste", 9093) + card.format("Formulare", 9100)
	assert ainet.FEED.file_url(page) == "https://www.ainet.at/web/content/9093?unique=50ca1e"
	with pytest.raises(ValueError, match="no link"):
		ainet.FEED.file_url("<h3>Kabel-TV Frequenzliste</h3>" + card.format("Formulare", 9100))
