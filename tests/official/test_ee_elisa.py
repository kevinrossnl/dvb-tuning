"""Elisa (EE cable): the multiplexes of "Klassik" (dvbgen/official/parsers/cables_ee_elisa.py), on a trimmed copy of the page."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_ee_elisa

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"ee-elisa": "elisa-ee-sample.html"}


def test_every_multiplex():
	lines = cables_ee_elisa.parse(data("elisa-ee-sample.html"), Counter())
	assert [(l.network, l.values) for l in lines] == [("EE-elisa", {"frequency": f, "symbol_rate": 6875000, "modulation": 5})
		for f in (266000, 322000, 570000)]


@pytest.mark.parametrize("old, new", [("6,875", "6875"), ("QAM 256", "QAM"), ("MUX22", "MUX8"), ("570000", "578000")],
	ids=["no symbol rate", "no modulation", "a multiplex twice", "another last frequency"])
def test_a_changed_page_is_refused(old, new):
	with pytest.raises(ValueError):
		cables_ee_elisa.parse(data("elisa-ee-sample.html", "r").replace(old, new), Counter())
