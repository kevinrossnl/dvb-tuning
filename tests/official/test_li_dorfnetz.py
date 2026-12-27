"""Dorfnetz (LI cable): the channel list with frequencies
(dvbgen/official/parsers/cables_li_dorfnetz.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_li_dorfnetz

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"li-dorfnetz": "dorfnetz-sample.txt"}


def test_dorfnetz_every_frequency_with_the_values_of_the_network():
	lines = cables_li_dorfnetz.parse(data("dorfnetz-sample.txt", "r"), Counter())
	assert [l.values["frequency"] // 1000 for l in lines] == [378, 450, 458, 554, 562, 586, 610, 618, 650]
	assert {(l.network, l.name, l.nid, l.values["symbol_rate"], l.values["modulation"]) for l in lines} == {
		("LI-kabeldorfnetz", "Kabel Dorfnetz", 335, 6900000, 5)}
	with pytest.raises(ValueError):
		cables_li_dorfnetz.parse("Das Erste HD HD 1 S30 (378)\n", Counter())
