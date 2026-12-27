"""DVB-T2 HD (DE): the PDF with the sites and channels
(dvbgen/official/parsers/terrestrial_de_dvbt2hd.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import registry as sources
from dvbgen.official.parsers import terrestrial_de_dvbt2hd as de_dvbt2hd

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"de-dvbt2hd": "dvbt2hd-sample.txt"}


def test_dvbt2hd_channels_per_site_on_pages_with_other_column_widths():
	text = data("dvbt2hd-sample.txt", "r")
	assert de_dvbt2hd.stand(text) == "2026-11-03"
	rows = dict(de_dvbt2hd.rows(text))
	assert rows["Stuttgart (Frauenkopf)"] == [32, 28, 23, 26, 25, 45]
	assert rows["Aalen"] == [32, 28, 23]
	assert rows["Rhön (Bischhofsheim)"] == [26]
	assert rows["Bremen"] == [29, 30, 46, 35, 42, 48, 22]  # "30+46": two channels
	assert rows["Hamburg (Moorfleet)"] == [23, 41]  # polarisation H/V
	assert rows["Helgoland"] == [26, 47, 39, 44]  # the channels continue on the next line
	assert rows["Saarbrücken"] == [37, 35, 44, 45] and rows["Saarbrücken (Halberg)"] == [32]
	assert rows["Untersberg"] == [31, 30, 34]  # "BY (AUT)"
	lines = de_dvbt2hd.parse(text, Counter())
	stuttgart = by_network(lines)["DE-stuttgartfrauenkopf"]  # the key oe-alliance's "Stuttgart-Frauenkopf" gets too
	assert {l.values["centre_frequency"] for l in stuttgart} == {(306 + 8 * c) * 1000000 for c in (32, 28, 23, 26, 25, 45)}
	assert all(l.values["system"] == 1 and l.values["bandwidth"] == 0 for l in lines)


def test_dvbt2hd_refuses_a_text_without_rows():
	with pytest.raises(ValueError):
		de_dvbt2hd.parse("DVB-T2 Standort- und Kanalübersicht\nnothing here\n", Counter())


def test_the_dvbt2hd_file_is_found_on_its_download_page():
	s = sources.BY_NAME["de-dvbt2hd"]
	html = '<a href="/files/2/DVB-T2_Standort-_und_Kanaluebersicht_2027.pdf">Liste</a>'
	assert s.file_url(html) == "https://www.dvb-t2hd.de/files/2/DVB-T2_Standort-_und_Kanaluebersicht_2027.pdf"
	with pytest.raises(ValueError):
		s.file_url("<html></html>")


def test_a_site_without_readable_channels_is_counted():
	from dvbgen.official.common import NOT_UNDERSTOOD
	from dvbgen.official.parsers import terrestrial_de_dvbt2hd as dvbt2hd
	text = data("dvbt2hd-sample.txt", "r")
	stats = Counter()
	usual = len(dvbt2hd.sites(text, stats))
	assert stats[NOT_UNDERSTOOD] == 0
	broken = text.replace("V    24   35   22   43   28   26", "V    K24   K35")
	assert broken != text and len(dvbt2hd.sites(broken, stats)) == usual - 1 and stats[NOT_UNDERSTOOD] == 1
