"""Ålcom (AX cable): the multiplexes with their TSID (dvbgen/official/parsers/cables_ax_alcom.py), on a trimmed copy of the page."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_ax_alcom

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"ax-alcom": "alcom-sample.html"}


def test_every_multiplex_with_its_tsid():
	lines = cables_ax_alcom.parse(data("alcom-sample.html"), Counter())
	assert [(l.network, l.frequency, l.tsid) for l in lines] == [("AX-alcom", 130000, 1), ("AX-alcom", 298000, 21), ("AX-alcom", 346000, 27)]
	assert all(l.values["symbol_rate"] == 6900000 and l.values["modulation"] == 5 for l in lines)


@pytest.mark.parametrize("old, new", [("Symbolrate 6,9 MBd", ""), ("256QAM", "257QAM"), (">TSID<", ">ID<"), ("298 ", "130 ")],
	ids=["no symbol rate", "no such modulation", "another table", "a frequency twice"])
def test_a_changed_page_is_refused(old, new):
	with pytest.raises(ValueError):
		cables_ax_alcom.parse(data("alcom-sample.html", "r").replace(old, new), Counter())
