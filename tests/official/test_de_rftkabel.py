"""RFT kabel (DE cable): the channel list with the values per programme
(dvbgen/official/parsers/cables_de_rftkabel.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_de_rftkabel

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"de-rftkabel": "rftkabel-sample.txt"}


def mhz(lines):
	return [l.values["frequency"] // 1000 for l in lines]


def test_rftkabel_every_frequency_with_its_values():
	lines = cables_de_rftkabel.parse(data("rftkabel-sample.txt", "r"), Counter())
	assert mhz(lines) == [330, 338, 370, 634, 642]
	assert {(l.network, l.name, l.values["symbol_rate"], l.values["modulation"]) for l in lines} == {
		("DE-rftkabelbrandenburg", "RFT Kabel Brandenburg", 6900000, 5)}


def test_rftkabel_two_values_on_one_frequency_and_a_changed_document():
	text, stats = data("rftkabel-sample.txt", "r"), Counter()
	assert mhz(cables_de_rftkabel.parse(text.replace("QAM 256", "QAM 64", 1), stats)) == [338, 370, 634, 642]
	assert sum(stats.values()) == 1
	with pytest.raises(ValueError):
		cables_de_rftkabel.parse(text.replace("MHz", "kHz"), Counter())
