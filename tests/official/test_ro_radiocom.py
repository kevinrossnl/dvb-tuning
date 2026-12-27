"""Radiocom (RO): the PDF of the transmitters of MUX 1
(dvbgen/official/parsers/terrestrial_ro_radiocom.py), on a trimmed copy of the source."""
from collections import Counter
from pathlib import Path

import pytest

from dvbgen import region_ids
from dvbgen.official import network_feed as feed, registry as sources

from official_samples import by_network, data

ROOT = Path(__file__).resolve().parents[2]
# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"ro-radiocom": "radiocom-sample.txt"}


def read():
	from dvbgen.official.parsers import terrestrial_ro_radiocom as ro_radiocom
	stats = Counter()
	return ro_radiocom, feed.unique(ro_radiocom.parse(data("radiocom-sample.txt", "r"), stats)), stats


def test_radiocom_one_network_per_site_with_its_county():
	"""One network per site, its county (județ) as the area, DVB-T2 (the page of the list: "Proiect DVB-T2 MUX1")."""
	_, lines, _ = read()
	nets = by_network(lines)
	assert len(nets) == len(lines) == 14
	value = lambda key: [(l.name, l.area, l.frequency, l.values["system"], l.values["bandwidth"]) for l in nets[key]]
	assert value("RO-vadumotilor") == [("Vadu Moților", "Alba", 546000, 1, 0)]
	assert value("RO-cicau") == [("Cicău", "Alba", 474000, 1, 0)]
	assert value("RO-cncr") == [("CNCR", "București", 546000, 1, 0)]
	assert value("RO-satumare") == [("Satu Mare", "Satu Mare", 474000, 1, 0)]


@pytest.mark.parametrize("key, name, county", [("RO-sant", "Șanț", "Bistrița-Năsăud"),
	("RO-silivasudecampie", "Silivașu de Câmpie", "Bistrița-Năsăud"), ("RO-bistritaheniu", "Bistrița Heniu", "Bistrița-Năsăud"),
	("RO-nasaud", "Năsăud", "Bistrița-Năsăud"), ("RO-oravita", "Oravița", "Caraș-Severin"), ("RO-mehadia", "Mehadia", "Caraș-Severin"),
	("RO-campulungmoldovenesc", "Câmpulung Moldovenesc", "Suceava"), ("RO-suceava", "Suceava", "Suceava")])
def test_radiocom_a_name_over_two_lines(key, name, county):
	"""The names of two counties and one site are broken over two lines, in every order the text of the PDF has."""
	_, lines, _ = read()
	assert [(l.name, l.area) for l in by_network(lines)[key]] == [(name, county)]


def test_radiocom_rows_that_are_not_understood_are_left_out_and_counted():
	"""Made up: a channel that is no UHF channel, a row without all its values, a county that does not exist."""
	_, lines, stats = read()
	assert not {"RO-baraolt", "RO-targusecuiesc", "RO-tulcea"} & set(by_network(lines))
	assert stats == {"rows left out: no UHF channel": 1, "rows left out: values missing": 1, "rows left out: no county or site": 1}


def test_radiocom_a_changed_document_is_refused():
	ro_radiocom, _, _ = read()
	for text in ("", "Informații privind rețeaua MUX1 RADIOCOM\n", "1. Alba  Cicău  19  0,2  21  01.02.2020\n"):
		with pytest.raises(ValueError):
			ro_radiocom.parse(text, Counter())


def test_radiocom_every_county_has_its_code():
	"""București and the 41 counties: the area lists get their stable ID from it."""
	ro_radiocom, _, _ = read()
	codes = {region_ids.area_code("RO", c) for c in ro_radiocom.COUNTIES}
	assert len(ro_radiocom.COUNTIES) == len(codes) == 42 and None not in codes


def test_radiocom_is_a_source_of_the_workflow_and_not_complete():
	ro_radiocom, _, _ = read()
	assert ro_radiocom.FEED in sources.WORKFLOW and not ro_radiocom.FEED.maintainers and not ro_radiocom.FEED.complete
	assert ro_radiocom.FEED.min_interval is None  # the rule for every source: at most once a week


def test_radiocom_the_sites_are_folded_into_a_list_per_county_and_a_country_list():
	"""228 sites are too many regions: with the settings of curated/terrestrial/regions.json only the lists stay."""
	from dvbgen import networks, regions
	from dvbgen.combine import Config
	from dvbgen.model import TERRESTRIAL, Observation, TerrestrialTransponder
	_, lines, _ = read()
	found = [Observation("ro-radiocom", 0, l.network, TerrestrialTransponder(l.frequency * 1000, system=1), index=i, delivery=TERRESTRIAL,
		network=l.network) for i, l in enumerate(lines)]
	result = networks.combine(found, TERRESTRIAL, Config(weights={"ro-radiocom": 2.0}))
	rg = regions.regroup(result, lines, regions.read(ROOT / "curated" / "terrestrial" / "regions.json"))
	assert rg.countries["RO"]["areas"] == 8 and rg.countries["RO"]["lists"] == 1 and rg.countries["RO"]["folded"] == 14
	assert len([n for n in rg.networks if n.key.startswith("RO-")]) == 9 and not rg.unmapped
