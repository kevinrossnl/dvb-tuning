"""S+K ServiceKabel (DE cable): the programme overview (dvbgen/official/parsers/cables_de_servicekabel.py). The text is made up in the layout of
the document, with other programmes."""
import pytest

from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_servicekabel as servicekabel

from official_samples import data

SAMPLES = {"de-servicekabel": "servicekabel-sample.txt"}


def test_every_frequency_in_use_also_below_the_raster():
	stats = Stats()
	lines = servicekabel.parse(data("servicekabel-sample.txt", "r"), stats)
	assert [x.frequency // 1000 for x in lines] == [121, 262, 270, *(m for m in range(306, 467, 8) if m not in (386, 442)), *range(490, 547, 8), 850]
	assert [x.frequency // 1000 for x in lines if x.values["modulation"] == 3] == [121, 850]
	assert {(x.network, x.name, x.values["symbol_rate"]) for x in lines} == {("DE-skservicekabel", "S+K ServiceKabel", 6900000)}
	assert [(x.frequency // 1000, x.status) for x in stats.rest] == [(386, "inactive"), (442, "inactive")]
	assert stats.day == "2026-06"


@pytest.mark.parametrize("old, new, message", [
	("Kanal: S 25", "Kanal: S 26", "338 MHz is there twice, or"), ("Symbolrate 6900)", "Symbolrate)", "not one symbol rate"), ("Kanal: S 25 / Modulation: QAM 256", "Kanal: S 25", "a frequency without a block"),
	("Kanal: S 25 / Modulation: QAM 256", "Kanal: S 25 / Modulation: 256", "not understood"), ("QAM 64", "QAM 65", "65-QAM"), ("262 MHz", "270 MHz", "270 MHz is there twice"),
	("              zur Zeit nicht belegt", "", "no programmes"), ("zur Zeit nicht belegt", "Sender HD, zur Zeit nicht belegt", "free, but")],
	ids=["another channel", "no symbol rate", "no modulation", "another way of writing", "no modulation of cable", "twice", "nothing under it", "free with a programme"])
def test_another_document_is_refused(old, new, message):
	text = data("servicekabel-sample.txt", "r")
	assert old in text
	with pytest.raises(ValueError, match=message):
		servicekabel.parse(text.replace(old, new), Stats())


def test_a_short_list_is_refused():
	text = data("servicekabel-sample.txt", "r")
	with pytest.raises(ValueError, match="fewer than 30"):
		servicekabel.parse(text[:text.index("506 MHz")], Stats())


def test_the_link_of_the_newest_edition():
	page = ('<a href="https://www.servicekabel.de/wp-content/uploads/2026/10/Programmuebersicht-digitaler-Hoerfunk-10-2026.pdf">'
		'<a href="https://www.servicekabel.de/wp-content/uploads/2026/07/Programmuebersicht-digitaler-TV-Empfang-06-2026.pdf">')
	assert servicekabel.FEED.file_url(page).endswith("/2026/07/Programmuebersicht-digitaler-TV-Empfang-06-2026.pdf")
