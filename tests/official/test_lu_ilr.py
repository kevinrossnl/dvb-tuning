"""Luxembourg: the one transmitter of the list of the regulator ILR (the rest of the tests: test_be_rtbf.py)."""
from collections import Counter

from dvbgen.official.parsers import terrestrial_lu_ilr

from test_be_rtbf import text


def test_dudelange_channel_27_with_dvb_t():
	lines = terrestrial_lu_ilr.parse(text(terrestrial_lu_ilr), Counter())
	assert [(line.name, line.values) for line in lines] == [("Dudelange", {"centre_frequency": 522000000, "bandwidth": 0, "system": 0})]
