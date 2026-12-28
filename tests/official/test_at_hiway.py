"""HiWay (AT cable): the programme lists of its networks (dvbgen/official/parsers/cables_at_hiway.py), on trimmed copies of the source."""
from collections import Counter

import pytest

from dvbgen.official import fetch
from dvbgen.official.parsers import cables_at_hiway as hiway

from official_samples import folder_files

# the trimmed copies in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir): the text of
# pdftotext -layout of some rows of the four lists
SAMPLES = {"at-hiway": "hiway"}


@pytest.fixture(autouse=True)
def text_samples(monkeypatch):
	monkeypatch.setattr(fetch, "pdf_text", lambda b: b.decode("utf-8"))


def changed(tmp_path, files, name, old, new):
	with open(files[name], encoding="utf-8") as f:
		text = f.read()
	assert old in text
	(tmp_path / name).write_text(text.replace(old, new), encoding="utf-8")
	return {**files, name: str(tmp_path / name)}


def test_two_equal_lists_are_one_network_and_a_list_without_values_is_left_out():
	stats = Counter()
	lines = hiway.parse(folder_files("hiway"), stats)
	# 610 stands alone on its line; 410, 442 and others are only in the lists without values
	assert [x.frequency // 1000 for x in lines] == [306, 322, 330, 578, 610, 626, 722, 738, 746]
	assert {(x.network, x.name, x.nid, x.values["symbol_rate"], x.values["modulation"]) for x in lines} == {("AT-hiway", "HiWay", 111, 6900000, 5)}
	assert stats == {"lists left out: without symbol rate and network ID": 2}


def test_another_pdf_file_of_the_page_is_not_read(tmp_path):
	(tmp_path / "agb.pdf").write_text("Allgemeine   306   MHz", encoding="utf-8")
	stats = Counter()
	assert len(hiway.parse({**folder_files("hiway"), "agb.pdf": str(tmp_path / "agb.pdf")}, stats)) == 9
	assert stats["files left out: no list of programmes"] == 1


@pytest.mark.parametrize("old, new, message", [
	("  738", "  770", "other frequencies"), ("  738", "  739", "off the raster"), ("6900", "6875", "other frequencies"), ("256 QAM", "999 QAM", "QAM999"),
	("  306", "  314", "start 306")], ids=["another frequency", "no channel", "another symbol rate", "no cable modulation", "no start frequency"])
def test_a_changed_list_is_refused(tmp_path, old, new, message):
	with pytest.raises(ValueError, match=message):
		hiway.parse(changed(tmp_path, folder_files("hiway"), "kapfenberg.pdf", old, new), Counter())


def test_without_the_values_of_a_network_there_is_no_feed(tmp_path):
	files = folder_files("hiway")
	for name in ("kapfenberg.pdf", "frohnleiten.pdf"):
		files = changed(tmp_path, files, name, "Netzwerkfrequenz", "Frequenz")
	with pytest.raises(ValueError, match="no list with the values"):
		hiway.parse(files, Counter())


def test_every_pdf_file_of_the_page_also_with_a_relative_address_or_an_umlaut():
	page = '<a href="files/tv/Kapfenberg.pdf">x</a> <a href="/files/tv/F%C3%B6lz.pdf">x</a> <a href="impressum-2.html">x</a>'
	assert hiway.FEED.file_entries(page) == [("F-C3-B6lz.pdf", "https://www.hiway.at/files/tv/F%C3%B6lz.pdf"),
		("Kapfenberg.pdf", "https://www.hiway.at/files/tv/Kapfenberg.pdf")]
	with pytest.raises(ValueError, match="not https"):
		hiway.FEED.file_entries('<a href="http://www.hiway.at/a.pdf">')
