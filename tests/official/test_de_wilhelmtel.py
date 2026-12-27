"""wilhelm.tel (DE cable): the channel list with frequencies
(dvbgen/official/parsers/cables_de_wilhelmtel.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_de_wilhelmtel

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"de-wilhelmtel": "wilhelmtel-sample.txt"}


def mhz(lines):
	return [l.values["frequency"] // 1000 for l in lines]


def test_wilhelmtel_every_frequency_without_a_modulation():
	lines = cables_de_wilhelmtel.parse(data("wilhelmtel-sample.txt", "r"), Counter())
	assert mhz(lines) == [610, 634, 682, 738, 754, 762]
	assert {(l.network, l.name, l.values["symbol_rate"]) for l in lines} == {("DE-wilhelmtel", "wilhelm.tel", 6900000)}
	assert all("modulation" not in l.values for l in lines)  # the list says QAM, not which


def test_wilhelmtel_a_frequency_outside_the_band_and_a_changed_document():
	text, stats = data("wilhelmtel-sample.txt", "r"), Counter()
	assert 754 not in mhz(cables_de_wilhelmtel.parse(text.replace(" 754 ", " 054 "), stats)) and sum(stats.values()) == 1
	with pytest.raises(ValueError):
		cables_de_wilhelmtel.parse(text.replace("Symbolrate", "Rate"), Counter())
	with pytest.raises(ValueError):
		cables_de_wilhelmtel.parse("QAM Symbolrate: 6900 kB\n", Counter())
