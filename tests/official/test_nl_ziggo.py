"""Ziggo (NL cable): the start values of the help page
(dvbgen/official/parsers/cables_nl_ziggo.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import registry as sources

from official_samples import data


def test_ziggo_the_start_values_of_the_help_page():
	"""Ziggo (NL cable): the text of the help page "Frequentiewijziging" as text. One
	line: 474 MHz, 6900 kS/s, 256-QAM (start values for a network scan); the network IDs depend on the kind of
	customer, so the line has none (counted). A page with two different frequencies, or none, is refused."""
	from dvbgen.official.parsers import cables_nl_ziggo as nl_ziggo
	stats = Counter()
	lines = nl_ziggo.parse(data("ziggo-sample.txt", "r"), stats)
	assert [(l.network, l.name, l.values, l.nid) for l in lines] == [
		("NL-ziggo", "Ziggo", {"frequency": 474000, "symbol_rate": 6900000, "modulation": 5}, None)]
	assert stats["network IDs on the page (per kind of customer, not written)"] == 4
	assert nl_ziggo.values(data("ziggo-sample.txt", "r"))[3] == [3333, 4444, 5555, 6666]
	assert nl_ziggo.parse(data("ziggo-sample.txt"), Counter()) == lines  # bytes too
	for bad in ("Frequentie: 474 MHz\nFrequentie: 482 MHz\nModulatie: QAM256\nSymboolsnelheid: 6900",
			"Modulatie: QAM256\nSymboolsnelheid: 6900"):
		with pytest.raises(ValueError):
			nl_ziggo.parse(bad, Counter())
	f = nl_ziggo.FEED
	assert f.maintainers and f.start_values and not f.complete and f.delivery == "cable" and f in sources.MAINTAINERS
	assert f.attribution == "Source: Ziggo"
