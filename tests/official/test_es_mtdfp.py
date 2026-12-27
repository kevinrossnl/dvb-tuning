"""MTDFP (ES): the station lists of the national and the regional multiplexes
(dvbgen/official/parsers/terrestrial_es_mtdfp.py), on a trimmed copy of the source."""
import os
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed, registry as sources
from dvbgen.official.common import MAX_FILES
from dvbgen.official.parsers import terrestrial_es_mtdfp as es_mtdfp

from official_samples import DATA, by_network, folder_files

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"es-mtdfp": "mtdfp", "es-mtdfpregional": "mtdfp-regional"}


def mtdfp_files(folder=None):
	folder = folder or os.path.join(DATA, "mtdfp")
	return {n: os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".ods")}


def test_mtdfp_one_network_per_province_with_the_channels_of_every_national_multiplex():
	stats = Counter()
	lines = feed.unique(es_mtdfp.parse(mtdfp_files(), stats))
	nets = {k: sorted(l.values["centre_frequency"] // 1000000 for l in v) for k, v in by_network(lines).items()}
	# RGE1 and MPE1, each with its own and its extension stations (trimmed copies of the ministry's files)
	assert nets == {"ES-acoruna": [482, 586, 674], "ES-madrid": [562, 570], "ES-larioja": [562, 594, 674]}
	assert {l.name for l in lines} == {"A Coruña", "Madrid", "La Rioja"}
	assert all(l.values["bandwidth"] == 0 and "system" not in l.values for l in lines) and not stats


@pytest.mark.parametrize("text, name", [("Coruña (A)", "A Coruña"), ("Rioja (La)", "La Rioja"), ("La Rioja", "La Rioja"),
	("Palmas (Las)", "Las Palmas"), ("Balears (Illes)", "Illes Balears"), ("Valencia/València", "Valencia/València"),
	("  Madrid ", "Madrid")])
def test_mtdfp_province_names_in_the_usual_order(text, name):
	assert es_mtdfp.province_name(text) == name


def test_mtdfp_refuses_a_file_that_is_no_station_list(tmp_path):
	with pytest.raises(ValueError):
		es_mtdfp.parse({}, Counter())
	(tmp_path / "x.ods").write_bytes(b"not a zip")
	with pytest.raises(ValueError, match="not an ODS"):
		es_mtdfp.parse({"x.ods": str(tmp_path / "x.ods")}, Counter())
	stats = Counter()
	rows = [["Provincia", "Centro", "Canal"], ["Madrid", "TORRESPAÑA", "x"], ["", "", ""], ["Madrid", "", "33"]]
	assert es_mtdfp.lines_of_rows(rows, stats) == [] and sum(stats.values()) == 2


def test_mtdfp_regional_multiplexes_one_network_per_province():
	stats = Counter()
	lines = es_mtdfp.parse(folder_files("mtdfp-regional"), stats)
	assert {l.network for l in lines} == {"ES-huesca", "ES-teruel", "ES-zaragoza"} and not stats
	s = sources.BY_NAME["es-mtdfpregional"]
	html = '<a href="/content/dam/p/tdautonomico/multipledigitaldearagon.ods"><a href="/content/dam/p/tdestatal/x.ods">'
	assert s.file_urls(html) == ["https://digital.gob.es/content/dam/p/tdautonomico/multipledigitaldearagon.ods"]


def test_the_mtdfp_files_are_every_station_list_on_its_page():
	s = sources.BY_NAME["es-mtdfp"]
	base = "/content/dam/portal-mtdfp/x/television-digital/tdestatal/"
	html = "".join(f'<a href="{base}{n}.ods">' for n in ("redglobaldecoberturaestatal11", "multipleprivadodecoberturaestatal11",
		"redglobaldecoberturaestatal11")) + '<a href="/content/dam/other/tdautonomico/x.ods">'
	assert s.file_urls(html) == ["https://digital.gob.es" + base + "multipleprivadodecoberturaestatal11.ods",
		"https://digital.gob.es" + base + "redglobaldecoberturaestatal11.ods"]
	with pytest.raises(ValueError):
		s.file_urls("<html></html>")
	with pytest.raises(ValueError):
		s.file_urls("".join(f'<a href="{base}f{i}.ods">' for i in range(MAX_FILES + 1)))
