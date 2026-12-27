"""Stadtwerke Engen (DE cable): the technical programme list
(dvbgen/official/parsers/cables_de_engen.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_de_engen as engen

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"de-engen": "engen-sample.txt"}


def test_engen_every_frequency_with_its_values():
	"""Page 6 also has the hidden values of the first group in its text: 330 MHz stays one line, and 626 MHz has its own values."""
	lines = engen.parse(data("engen-sample.txt", "r"), Counter())
	assert [(l.frequency // 1000, l.values["modulation"]) for l in lines] == [
		(330, 5), (338, 5), (346, 3), (354, 3), (394, 5), (618, 3), (626, 5), (634, 5)]
	assert {(l.network, l.name, l.values["symbol_rate"]) for l in lines} == {("DE-stadtwerkeengen", "Stadtwerke Engen", 6900000)}


def test_engen_two_values_on_one_frequency_and_a_changed_document():
	text, stats = data("engen-sample.txt", "r"), Counter()
	changed = text + "\n   394     6900   64QAM   S32\n"
	assert 394000 not in [l.frequency for l in engen.parse(changed, stats)] and sum(stats.values()) == 1
	with pytest.raises(ValueError):
		engen.parse(text.replace("QAM", ""), Counter())


def test_engen_the_link_of_the_newest_edition():
	page = ('<a href="https://www.stadtwerke-engen.de/wp-content/uploads/2026_11_11_TV-und-Radio-Programmliste.pdf">'
		'<a href="https://www.stadtwerke-engen.de/wp-content/uploads/2026_11_11_Technische-Programmliste-Engen.pdf">')
	assert engen.FEED.file_url(page).endswith("/2026_11_11_Technische-Programmliste-Engen.pdf")
