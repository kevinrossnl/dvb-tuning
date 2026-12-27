"""kabelplus (AT cable): the programme list with the values of every transponder
(dvbgen/official/parsers/cables_at_kabelplus.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_at_kabelplus

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"at-kabelplus": "kabelplus-sample.txt"}


def mhz(lines):
	return [l.values["frequency"] // 1000 for l in lines]


def test_kabelplus_the_frequencies_of_the_television_programmes():
	lines = cables_at_kabelplus.parse(data("kabelplus-sample.txt", "r"), Counter())
	assert mhz(lines) == [298, 354, 362, 402, 410, 458, 466]  # not 418 and 426, only in the radio table of the sample
	assert {(l.network, l.name, l.nid, l.values["symbol_rate"], l.values["modulation"]) for l in lines} == {
		("AT-kabelsignal", "Kabelsignal Austria", 222, 6900000, 5)}


@pytest.mark.parametrize("old, new", [("Symbolrate 6.900", ""), ("QAM 256", "QAM 999"), ("Unterhaltung", "1")],
	ids=["no values", "no cable modulation", "other columns"])
def test_kabelplus_a_changed_document(old, new):
	text = data("kabelplus-sample.txt", "r").replace(old, new)
	if new == "1":
		text = "\n".join(l for l in text.splitlines() if "Nachrichten" not in l and "Musik" not in l and "Sport" not in l)
	with pytest.raises(ValueError):
		cables_at_kabelplus.parse(text, Counter())
