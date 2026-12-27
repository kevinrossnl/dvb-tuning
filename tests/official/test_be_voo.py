"""VOO (BE cable): the start values
(dvbgen/official/parsers/cables_be_voo.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_be_voo

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"be-voo": "voo-sample.txt"}


def test_voo_start_values():
	lines = cables_be_voo.parse(data("voo-sample.txt", "r"), Counter())
	assert [(l.network, l.values) for l in lines] == [("BE-voo", {"frequency": 330000, "symbol_rate": 6875000, "modulation": 3})]
	with pytest.raises(ValueError):  # two different start frequencies: the document changed
		cables_be_voo.parse(data("voo-sample.txt", "r") + "\nFréquence (KHz): 312000\n", Counter())
