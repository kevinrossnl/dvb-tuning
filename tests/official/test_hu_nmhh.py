"""NMHH (HU): the national and the local networks
(dvbgen/official/parsers/terrestrial_hu_nmhh.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import registry as sources
from dvbgen.official.parsers import terrestrial_hu_nmhh

from official_samples import by_network, data, folder_files

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"hu-nmhh": "nmhh"}


def test_nmhh_one_network_per_site_system_from_the_caption():
	stats = Counter()
	lines = terrestrial_hu_nmhh.parse(folder_files("nmhh"), stats)
	nets = by_network(lines)
	aggtelek = sorted((l.values["centre_frequency"] // 1000000, l.values.get("system")) for l in nets["HU-aggtelek"])
	assert aggtelek == [(530, 1), (554, 1), (586, 0), (666, 0), (690, 1)]  # A 45, B 35 (DVB-T); C 28, D 31, E 48 (DVB-T2)
	assert all(l.values["system"] == 0 for l in nets["HU-balatonkeresztur"])  # the local page: DVB-T
	assert not stats


def test_nmhh_needs_both_pages_with_station_rows(tmp_path):
	files = folder_files("nmhh")
	with pytest.raises(ValueError):
		terrestrial_hu_nmhh.parse({"national.html": files["national.html"]}, Counter())
	(tmp_path / "local.html").write_text("<html><table><tr><td>nothing</td></tr></table></html>")
	with pytest.raises(ValueError):
		terrestrial_hu_nmhh.parse({"national.html": files["national.html"], "local.html": str(tmp_path / "local.html")}, Counter())
	assert terrestrial_hu_nmhh.updated(data("nmhh/national.html")) == "3 December 2026"


def test_nmhh_reads_two_fixed_pages():
	entries = sources.BY_NAME["hu-nmhh"].file_entries()
	assert [n for n, _ in entries] == ["national.html", "local.html"] and all(u.startswith("https://english.nmhh.hu/") for _, u in entries)
