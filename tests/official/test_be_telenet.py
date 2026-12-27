"""Telenet (BE cable): the start values
(dvbgen/official/parsers/cables_be_telenet.py), on a trimmed copy of the source."""
from collections import Counter

from dvbgen.official.parsers import cables_be_telenet

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"be-telenet": "telenet-sample.txt"}


def test_telenet_start_values():
	lines = cables_be_telenet.parse(data("telenet-sample.txt", "r"), Counter())
	assert [(l.network, l.values) for l in lines] == [("BE-telenet", {"frequency": 322000, "symbol_rate": 6875000, "modulation": 5})]
