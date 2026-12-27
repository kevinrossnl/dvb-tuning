"""Elisa (FI cable): the multiplexes of its network (dvbgen/official/parsers/cables_fi_elisa.py), on a trimmed copy of the page."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_fi_elisa

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"fi-elisa": "elisa-fi-sample.html"}


def test_every_multiplex_of_the_table_also_one_without_programmes():
	lines = cables_fi_elisa.parse(data("elisa-fi-sample.html"), Counter())
	assert [(l.network, l.values) for l in lines] == [("FI-elisa", {"frequency": f, "symbol_rate": 6900000, "modulation": 5})
		for f in (122000, 218000, 234000, 354000)]  # not the copy of the table in the script of the page


@pytest.mark.parametrize("old, new", [("QAM256", "QAM"), ("<li>Symbolinopeus: <b>6900", "<li>Symbolinopeus: <b>6875"), ("QAM256", "QAM99"),
	("<th>MHz", "<th>Taajuus")], ids=["no modulation", "two symbol rates", "no such modulation", "another table"])
def test_a_changed_page_is_refused(old, new):
	with pytest.raises(ValueError):
		cables_fi_elisa.parse(data("elisa-fi-sample.html", "r").replace(old, new), Counter())
