"""ČTÚ (CZ): the register of TV transmitter licences
(dvbgen/official/parsers/terrestrial_cz_ctu.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import terrestrial_cz_ctu as cz_ctu

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"cz-ctu": "ctu-sample.csv"}


def test_ctu_one_network_per_site_with_the_ids_of_the_register():
	stats = Counter()
	lines = cz_ctu.parse(data("ctu-sample.csv"), stats)
	nets = by_network(lines)
	assert {"CZ-brno", "CZ-ostrava", "CZ-plzen", "CZ-jihlava", "CZ-zlin", "CZ-komarov"} <= set(nets)
	komarov = nets["CZ-komarov"]
	assert komarov[0].name == "Komarov"
	first = next(l for l in komarov if l.values["centre_frequency"] == 514000000)  # channel 26
	assert first.tsid == 0x2111 and first.nid == 0x3140
	assert first.values == {"centre_frequency": 514000000, "bandwidth": 0}  # no system: the register says DVB-T for all
	assert not stats


def test_ctu_refuses_a_csv_without_its_columns_and_skips_bad_rows():
	with pytest.raises(ValueError):
		cz_ctu.parse("Name,Channel\nX,26\n".encode(), Counter())
	stats = Counter()
	text = data("ctu-sample.csv").decode("utf-8-sig").splitlines()
	bad = text[0] + "\n" + text[1].replace(",26,", ",x,", 1) + "\n"
	assert cz_ctu.parse(bad.encode(), stats) == [] and sum(stats.values()) == 1
