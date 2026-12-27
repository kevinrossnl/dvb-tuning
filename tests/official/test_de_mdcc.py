"""MDCC (DE cable, Magdeburg): the frequency lists of the new and the old channel raster
(dvbgen/official/parsers/cables_de_mdcc.py), on trimmed copies of the source."""
from collections import Counter

import pytest

from dvbgen.official import fetch
from dvbgen.official.parsers import cables_de_mdcc as mdcc

from official_samples import by_network, folder_files

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir): the text of
# pdftotext -layout of the first rows of the two lists
SAMPLES = {"de-mdcc": "mdcc"}


@pytest.fixture(autouse=True)
def text_samples(monkeypatch):
	monkeypatch.setattr(fetch, "pdf_text", lambda b: b.decode("utf-8"))


def test_mdcc_a_network_per_channel_raster():
	nets = by_network(mdcc.parse(folder_files("mdcc"), Counter()))
	assert {k: [x.frequency // 1000 for x in v] for k, v in nets.items()} == {
		"DE-mdccmagdeburg": [282, 290, 298, 306, 322, 330, 338, 346, 370, 410, 450, 466, 482, 530, 538],
		"DE-mdccmagdeburgoldchannelraster": [138, 146, 202, 218, 242, 258, 266, 298]}
	assert {(x.values["symbol_rate"], x.values["modulation"]) for v in nets.values() for x in v} == {(6900000, 5)}
	assert {v[0].name for v in nets.values()} == {"MDCC Magdeburg", "MDCC Magdeburg (old channel raster)"}


@pytest.mark.parametrize("file, old, new", [(mdcc.NEW, "Symbolrate 6900", "Symbolrate"), (mdcc.OLD, "6900", "x")])
def test_mdcc_a_missing_list_or_another_document_is_refused(tmp_path, file, old, new):
	files = folder_files("mdcc")
	with pytest.raises(ValueError, match="missing"):
		mdcc.parse({k: v for k, v in files.items() if k != file}, Counter())
	with open(files[file], encoding="utf-8") as f:
		(tmp_path / file).write_text(f.read().replace(old, new), encoding="utf-8")
	with pytest.raises(ValueError, match="changed"):
		mdcc.parse({**files, file: str(tmp_path / file)}, Counter())


def test_mdcc_the_two_files_have_a_fixed_address():
	assert [name for name, _ in mdcc.FEED.file_entries()] == [mdcc.NEW, mdcc.OLD] and mdcc.FEED.pattern is None
