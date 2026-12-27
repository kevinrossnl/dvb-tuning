"""Salzburg AG (AT cable): the channel list with a frequency per programme
(dvbgen/official/parsers/cables_at_salzburgag.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_at_salzburgag

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"at-salzburgag": "salzburgag-sample.html"}


def mhz(lines):
	return [l.values["frequency"] // 1000 for l in lines]


def test_salzburgag_the_cable_frequencies_of_the_programmes():
	lines = cables_at_salzburgag.parse(data("salzburgag-sample.html"), Counter())
	assert mhz(lines) == [466, 474, 642]  # not 450 (the legend), 482 (an example in the text), 104 (FM)
	assert {(l.network, l.name, l.nid, l.values["symbol_rate"], l.values["modulation"]) for l in lines} == {
		("AT-salzburgag", "Salzburg AG", 1, 6900000, 5)}


@pytest.mark.parametrize("old, new", [("Modulation", "M"), ("256 QAM", "999 QAM"), ("station-list__frequency-unit", "unit")],
	ids=["no modulation", "no cable modulation", "no programmes"])
def test_salzburgag_a_changed_page(old, new):
	with pytest.raises(ValueError):
		cables_at_salzburgag.parse(data("salzburgag-sample.html", "r").replace(old, new), Counter())
