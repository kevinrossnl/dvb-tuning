"""RDI (NL): the DVB-T2 rows of the transmitter list
(dvbgen/official/parsers/terrestrial_nl_rdi.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed
from dvbgen.official.parsers import terrestrial_nl_rdi

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"nl-rdi": "rdi-sample.txt"}


def test_rdi_dvb_t2_rows_only_one_network_per_town():
	stats = Counter()
	lines = terrestrial_nl_rdi.parse(data("rdi-sample.txt"), stats)
	nets = by_network(feed.unique(lines))
	assert set(nets) == {"NL-venlo", "NL-tjerkgaast", "NL-amsterdam", "NL-utrecht", "NL-denhaag"}
	assert sorted(l.values["centre_frequency"] // 1000000 for l in nets["NL-denhaag"]) == [498, 522]
	assert all(l.values["system"] == 1 and l.values["bandwidth"] == 0 for l in lines)
	assert stats["rows left out: DAB+ (band III channel)"] == 3
	assert nets["NL-tjerkgaast"][0].name == "Tjerkgaast"


@pytest.mark.parametrize("text, name", [("Den Haag 1", "Den Haag"), ("Amsterdam_DC2", "Amsterdam"),
	("Utrecht - Galghenwer", "Utrecht"), ("TJERKGAAST", "Tjerkgaast"), ("Loon op Zand", "Loon op Zand")])
def test_rdi_site_names(text, name):
	assert terrestrial_nl_rdi.site_name(text) == name


def test_rdi_refuses_another_file():
	with pytest.raises(ValueError):
		terrestrial_nl_rdi.parse(b"Name;Channel\nX;21\n", Counter())
