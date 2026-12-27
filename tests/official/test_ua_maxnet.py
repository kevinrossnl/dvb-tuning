"""Maxnet (UA cable): the frequencies for manual tuning (dvbgen/official/parsers/cables_ua_maxnet.py), on a trimmed copy of the page."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_ua_maxnet

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"ua-maxnet": "maxnet-sample.html"}


def test_the_frequencies_for_manual_tuning_and_not_the_start_of_a_scan():
	lines = cables_ua_maxnet.parse(data("maxnet-sample.html"), Counter())
	assert [(l.network, l.values) for l in lines] == [("UA-maxnet", {"frequency": f, "symbol_rate": 6875000, "modulation": 5})
		for f in (274000, 282000, 314000)]


@pytest.mark.parametrize("old, new", [("rate - 6875", "rate - auto"), ("256 QAM", "250 QAM"), ("274, 282, 314", "274, 274, 314"),
	("274, 282, 314", "274, 282.5, 314"), ("274, 282, 314", "27, 282, 314"), ("Megahertz", "channels")],
	ids=["no symbol rate", "no such modulation", "a frequency twice", "another notation", "not a frequency", "no list"])
def test_a_changed_page_is_refused(old, new):
	text = data("maxnet-sample.html", "r")
	assert old in text
	with pytest.raises(ValueError):
		cables_ua_maxnet.parse(text.replace(old, new), Counter())
