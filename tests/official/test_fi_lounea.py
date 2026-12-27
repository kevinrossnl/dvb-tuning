"""Lounea (FI cable): the multiplexes per area
(dvbgen/official/parsers/cables_fi_lounea.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.common import NOT_UNDERSTOOD
from dvbgen.official.parsers import cables_fi_lounea

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"fi-lounea": "lounea-sample.txt"}


def test_lounea_one_network_per_area_with_every_multiplex():
	stats = Counter()
	lines = cables_fi_lounea.parse(data("lounea-sample.txt", "r"), stats)
	nets = by_network(lines)
	assert set(nets) == {"FI-louneaforssa", "FI-louneakaarinankeskusta", "FI-lounealohja"}
	first = nets["FI-louneaforssa"][0]
	assert first.name == "Lounea Forssa" and first.values == {"frequency": 298000, "symbol_rate": 6875000, "modulation": 4}
	assert [l.values["frequency"] for l in nets["FI-louneakaarinankeskusta"]] == [170000, 370000, 362000]
	assert nets["FI-lounealohja"][0].values["frequency"] == 234000  # "234 MHZ"
	with pytest.raises(ValueError):
		cables_fi_lounea.parse("Kanavanippu 1\n101 Yle TV1 HD\n", Counter())


@pytest.mark.parametrize("row", ["  02      306,5 MHz     6.875 MBd     128 Qam", "  02      306 MHz       6.875 MBd     128", "  02  306  6.875 MBd  128 Qam"])
def test_a_row_in_another_notation_is_counted_and_never_an_area(row):
	text = data("lounea-sample.txt", "r")
	old = "  02      306 MHz     6.875 MBd     128 Qam"
	assert old in text
	stats = Counter()
	nets = by_network(cables_fi_lounea.parse(text.replace(old, row), stats))
	assert set(nets) == {"FI-louneaforssa", "FI-louneakaarinankeskusta", "FI-lounealohja"} and stats[NOT_UNDERSTOOD] == 1
	assert [l.values["frequency"] for l in nets["FI-louneaforssa"]] == [298000, 314000, 322000]
