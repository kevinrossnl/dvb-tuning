"""RKM Mölltal (AT cable): the frequencies of the programme list (dvbgen/official/parsers/cables_at_rkm.py), on a trimmed copy of it."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_at_rkm

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"at-rkm": "rkm-sample.txt"}


def test_one_line_per_frequency():
	lines = cables_at_rkm.parse(data("rkm-sample.txt", "r"), Counter())
	assert [(l.network, l.values) for l in lines] == [("AT-rkmmolltal", {"frequency": f, "symbol_rate": 6900000, "modulation": 5})
		for f in (330000, 474000, 674000)]


@pytest.mark.parametrize("old, new", [("S 24    330,00 MHz     6900", "S 24    330,00 MHz     6875"), ("QAM 256", "256 QAM"), ("QAM 256", "QAM 99")],
	ids=["two symbol rates", "a row that can not be read", "no such modulation"])
def test_a_changed_document_is_refused(old, new):
	with pytest.raises(ValueError):
		cables_at_rkm.parse(data("rkm-sample.txt", "r").replace(old, new, 1), Counter())


def test_the_newest_edition_is_taken_from_the_page():
	page = '<a href="/sites/default/files/2026-10/20261021-TV-Programmuebersicht-Digital.pdf">RKM TV</a> <a href="/sites/default/files/x-Liste.pdf">'
	assert cables_at_rkm.FEED.file_url(page) == "https://www.rkm.at/sites/default/files/2026-10/20261021-TV-Programmuebersicht-Digital.pdf"
