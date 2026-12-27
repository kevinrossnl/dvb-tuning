"""Teracom (SE): the county pages
(dvbgen/official/parsers/terrestrial_se_teracom.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import registry as sources
from dvbgen.official.common import MAX_FILES
from dvbgen.official.parsers import terrestrial_se_teracom as se_teracom

from official_samples import by_network, folder_files

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"se-teracom": "teracom"}


def test_teracom_county_pages_one_network_per_site_from_the_html():
	"""Two county pages (/tv/frekvenstabeller/<county>) as GitHub Actions reads them (the HTML), trimmed."""
	stats = Counter()
	lines = se_teracom.parse(folder_files("teracom"), stats)
	nets = by_network(lines)
	assert set(nets) == {"SE-falkenbergringsegard", "SE-halmstadhamnen", "SE-fagerstajattasen", "SE-vasteraslillharad"}
	assert nets["SE-vasteraslillharad"][0].name == "Västerås Lillhärad"
	assert [l.values for l in nets["SE-halmstadhamnen"]] == [{"centre_frequency": 474000000, "bandwidth": 0}]  # channel 21
	# "37/44": two channels of one network, both with their detail line (602 and 658 MHz)
	assert sorted(l.values["centre_frequency"] for l in nets["SE-vasteraslillharad"]) == [602000000, 658000000]
	assert all("system" not in l.values and l.tsid is None for l in lines)  # the table does not say DVB-T or T2
	# Vessigebro: channel 41 with 534 MHz (channel 29) in its detail line: the source contradicts itself, left out;
	# the script of the page ("Sändare ... 99") is not read
	assert stats == Counter({"channels left out: the frequency is not the one of the channel": 1})


def test_teracom_pages_without_a_table_or_with_bad_rows_are_refused_or_counted():
	with pytest.raises(ValueError):  # the index page: no table
		se_teracom.parse_html(['<html><body><h1>Frekvenstabeller TV</h1><a href="/tv/frekvenstabeller/blekinge">'
			'Blekinge län</a></body></html>'], Counter())
	stats = Counter()
	row = ('<li><details class="station-table__station"><summary class="station-table__row"><span class="station-table__name">'
		'{}</span><span class="station-table__net"><span class="visually-hidden">Nät 1, kanal</span><span class="mud-chip '
		'my-0">{}</span></span></summary></details></li>')
	page = '<ul class="station-table__rows">' + row.format("X", "99") + row.format("", "30") + row.format("Y", "30") + "</ul>"
	lines = se_teracom.parse_html([page], stats)
	assert [(l.name, l.values["centre_frequency"]) for l in lines] == [("Y", 546000000)]
	assert stats == Counter({"channels left out: no site or no European channel": 2})


def test_teracom_a_row_with_a_second_network_gives_a_line_per_network():
	"""Every network column of a row is read (Sweden has one multiplex since January 2026, so the pages show one
	column; a second "Nät" would give a second line of the same site, with its detail line checked)."""
	net = ('<span class="station-table__net"><span class="visually-hidden">Nät {}, kanal</span><span class="mud-chip my-0">'
		'{}</span></span>')
	page = ('<ul class="station-table__rows"><li><details class="station-table__station"><summary class="station-table__row">'
		'<span class="station-table__name">Exampleby</span>' + net.format(1, "21") + net.format(2, "37") + '</summary>'
		'<p>K21 • 474 MHz</p><p>K37 • 602 MHz</p></details></li></ul>')
	stats = Counter()
	lines = se_teracom.parse_html([page], stats)
	assert [(l.network, l.values["centre_frequency"]) for l in lines] == [("SE-exampleby", 474000000), ("SE-exampleby", 602000000)]
	assert not stats


def test_teracom_links_only_the_county_pages_at_most_30_never_the_api():
	s = sources.BY_NAME["se-teracom"]
	assert not s.maintainers and s.multi and s in sources.WORKFLOW
	page = ('<a href="/tv/frekvenstabeller/blekinge">x</a><a href="/tv/frekvenstabeller/vastra-gotaland">x</a>'
		'<a href="/tv/frekvenstabeller">x</a><a href="/tv/frekvenstabeller#innehall">x</a><a href="/radio/frekvenstabeller/skane">'
		'<a href="/api/FrequencyTable/tv">x</a><a href="/tv/frekvenstabeller/../../api/x">x</a><a href="https://example.org/tv/frekvenstabeller/x">')
	assert s.file_entries(page) == [("blekinge.html", "https://driftstatus.teracom.se/tv/frekvenstabeller/blekinge"),
		("vastra-gotaland.html", "https://driftstatus.teracom.se/tv/frekvenstabeller/vastra-gotaland")]
	assert s.max_files == 30 > MAX_FILES
	assert len(s.file_entries("".join(f'<a href="/tv/frekvenstabeller/c{i}">' for i in range(30)))) == 30
	with pytest.raises(ValueError):
		s.file_entries("".join(f'<a href="/tv/frekvenstabeller/c{i}">' for i in range(31)))
	assert all("/api/" not in u for u in (s.url, s.page))
