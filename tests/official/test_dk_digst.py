"""Digitaliseringsstyrelsen (DK): the annexes of the two licences of the terrestrial network
(dvbgen/official/parsers/terrestrial_dk_digst.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import fetch, network_feed as feed, registry as sources

from official_samples import by_network, folder_files

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir): the text of
# pdftotext -layout of four of the 46 sites, without the antenna tables
SAMPLES = {"dk-digst": "digst"}


@pytest.fixture(autouse=True)
def text_samples(monkeypatch):
	monkeypatch.setattr(fetch, "pdf_text", lambda b: b.decode("utf-8"))


def parser():
	from dvbgen.official.parsers import terrestrial_dk_digst
	return terrestrial_dk_digst


def test_one_network_per_site_with_the_channels_of_both_licences():
	stats = Counter()
	lines = feed.unique(parser().parse(folder_files("digst"), stats))
	nets = by_network(lines)
	channels = {k: sorted((l.frequency - 306000) // 8000 for l in v) for k, v in nets.items()}
	assert channels == {"DK-thisted": [21, 22, 27, 31, 45], "DK-ro": [32, 33, 39, 40, 45],
		"DK-laeso": [23, 33, 34, 42, 48], "DK-kobenhavnvest": [23, 31, 33, 40, 42]}
	assert {l.name for l in lines} == {"Thisted", "Rø", "Læsø", "København Vest"}
	assert all(l.values["bandwidth"] == 0 and "system" not in l.values and l.area is None for l in lines)
	assert not stats


def test_the_names_have_the_danish_letters_the_document_writes_out():
	names = {"AABENRAA": "Aabenraa", "HELSINGOER": "Helsingør", "VIDEBAEK": "Videbæk", "EBELTOFT N": "Ebeltoft N", "VIBORG BY": "Viborg By"}
	assert {k: parser().site_name(k) for k in names} == names


def test_a_page_that_does_not_add_up_is_left_out_and_counted():
	page = "   ENS referencenavn for sendepositionen    NIBE\n   Centerfrekvens   {}   MHz\n   Kanal   39\n"
	stats = Counter()
	good, wrong = page.format("618"), page.format("626")
	assert [l.frequency for l in parser().lines_of(good + "\f" + wrong + "\f" + "Bilag 1\n" + "\f", stats)] == [618000]
	assert stats == {"pages left out: channel and frequency do not agree": 1, "pages left out: no site, frequency or channel": 1}


def test_both_annexes_are_needed(tmp_path):
	files = folder_files("digst")
	with pytest.raises(ValueError, match="boxer.pdf missing"):
		parser().parse({"dr.pdf": files["dr.pdf"]}, Counter())
	(tmp_path / "boxer.pdf").write_text("Bilag 1 til frekvenstilladelse\n", encoding="utf-8")
	with pytest.raises(ValueError, match="boxer.pdf: no transmitter"):
		parser().parse({"dr.pdf": files["dr.pdf"], "boxer.pdf": str(tmp_path / "boxer.pdf")}, Counter())


def test_the_workflow_reads_two_fixed_files_and_the_list_removes_nothing():
	s = sources.BY_NAME["dk-digst"]
	assert [n for n, _ in s.file_entries()] == ["dr.pdf", "boxer.pdf"] and all(u.startswith("https://digst.dk/media/") for _, u in s.file_entries())
	assert s in sources.WORKFLOW and not s.complete
