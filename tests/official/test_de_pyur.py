"""PŸUR (DE cable): the frequency list of the backbone network
(dvbgen/official/parsers/cables_de_pyur.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_de_pyur

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"de-pyur": "pyur-sample.txt"}


def mhz(lines):
	return [l.values["frequency"] // 1000 for l in lines]


def test_pyur_every_frequency_once():
	lines = cables_de_pyur.parse(data("pyur-sample.txt", "r"), Counter())
	assert mhz(lines) == [306, 370, 434, 466, 490, 514, 538, 570]  # both columns, "D514" too, 306 of two blocks once
	assert {(l.network, l.name, l.nid, l.values["symbol_rate"], l.values["modulation"]) for l in lines} == {
		("DE-pyur", "PYUR", None, 6900000, 5)}


@pytest.mark.parametrize("old, new", [("Kanal:", "Channel:"), ("Const.: 256 QAM", "Const.: 64 QAM"), ("Symb.:", "Rate:")],
	ids=["no channels", "two modulations", "no symbol rate"])
def test_pyur_a_changed_document_is_refused(old, new):
	text = data("pyur-sample.txt", "r")
	with pytest.raises(ValueError, match="has the document changed"):
		cables_de_pyur.parse(text.replace(old, new, 1 if "64" in new else -1), Counter())


def test_pyur_the_link_to_the_backbone_list_on_the_page():
	page = ('<a href="//assets.ctfassets.net/a/b/c/Standardsenderliste_Backbone_20260601.pdf">x</a>'
		'<a href="//assets.ctfassets.net/a/d/e/Frequenzliste_Berlin_20260601.pdf">x</a>'
		'<a href="//assets.ctfassets.net/a/f/g/Frequenzliste_Backbone_20260601.pdf">x</a>')
	assert cables_de_pyur.FEED.file_url(page) == "https://assets.ctfassets.net/a/f/g/Frequenzliste_Backbone_20260601.pdf"
