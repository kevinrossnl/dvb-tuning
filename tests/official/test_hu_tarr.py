"""Tarr (HU cable): the start values
(dvbgen/official/parsers/cables_hu_tarr.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_hu_tarr

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"hu-tarr": "tarr-sample.html"}


def test_tarr_start_values():
	line, = cables_hu_tarr.parse(data("tarr-sample.html"), Counter())
	assert (line.network, line.name, line.nid) == ("HU-tarr", "Tarr (start frequency)", 102)
	assert line.values == {"frequency": 370000, "symbol_rate": 6875000, "modulation": 5}


@pytest.mark.parametrize("old, new", [("Moduláció", "M"), ("256QA", "999QA"), ("6875kS/s", "9999kS/s"), ("</ul>", "</ul><p>Kezdőfrekvencia: 378MHz</p>"),
	("</strong> 102</p></li>", "</strong> 70000</p></li>")],
	ids=["no modulation", "no cable modulation", "no symbol rate of cable", "two frequencies", "no network ID"])
def test_tarr_a_changed_page(old, new):
	text = data("tarr-sample.html", "r")
	assert old in text
	with pytest.raises(ValueError):
		cables_hu_tarr.parse(text.replace(old, new), Counter())
