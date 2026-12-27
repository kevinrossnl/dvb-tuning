"""Quickline (CH cable): the frequency lists of three of its partner networks
(dvbgen/official/parsers/cables_ch_quickline.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import fetch
from dvbgen.official.parsers import cables_ch_quickline as quickline

from official_samples import by_network, folder_files

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir): the text of
# pdftotext -layout of the first rows of the three lists
SAMPLES = {"ch-quickline": "quickline"}


@pytest.fixture(autouse=True)
def text_samples(monkeypatch):
	monkeypatch.setattr(fetch, "pdf_text", lambda b: b.decode("utf-8"))


def test_three_networks_under_the_keys_of_the_lists():
	nets = by_network(quickline.parse(folder_files("quickline"), Counter()))
	assert set(nets) == {"CH-quicklineewaarberg", "CH-quicklineggsnet", "CH-intergga"}
	assert {k: {x.nid for x in v} for k, v in nets.items()} == {"CH-quicklineewaarberg": {563}, "CH-quicklineggsnet": {566}, "CH-intergga": {555}}
	aarberg = sorted((x.frequency // 1000, x.tsid, x.values["modulation"]) for x in nets["CH-quicklineewaarberg"])
	assert aarberg == [(306, 601, 5), (314, 621, 5), (322, 602, 5), (330, 603, 5), (346, 622, 5), (362, 605, 5), (378, 607, 5), (594, 668, 3)]


def test_the_symbol_rate_is_the_one_of_the_open_list_of_the_network_and_the_feed_says_so():
	assert {x.values["symbol_rate"] for x in quickline.parse(folder_files("quickline"), Counter())} == {6900000}
	assert {n.source for n in quickline.NETWORKS.values()} == {"oe-alliance", "dtv-scan-tables"}
	for text in (quickline.FEED.terms, quickline.FEED.attribution):
		assert "symbol rate" in text and "oe-alliance" in text and "dtv-scan-tables" in text


def test_a_missing_list_or_another_document_is_refused(tmp_path):
	files = folder_files("quickline")
	with pytest.raises(ValueError, match="ggsnet"):
		quickline.parse({k: v for k, v in files.items() if "ggsnet" not in k}, Counter())
	for old, new in (("QAM", "Mod"), ("NID=", "Netz="), ("NID=566", "NID=565")):
		changed = dict(files)
		name = next(k for k in files if "ggsnet" in k)
		with open(files[name], encoding="utf-8") as f:
			(tmp_path / name).write_text(f.read().replace(old, new), encoding="utf-8")
		changed[name] = str(tmp_path / name)
		with pytest.raises(ValueError, match="ggsnet"):
			quickline.parse(changed, Counter())


def test_only_the_links_of_the_three_lists():
	page = "".join(f'<a href="/download/f/1/x/a/20260917-frequenzliste_{n}.pdf">x</a>' for n in
		("evolon-region-aarberg", "evolon-region-lyss", "ggsnet", "gagnet-ag", "intergga", "renet"))
	assert [u.rsplit("_", 1)[-1] for u in quickline.FEED.file_urls(page)] == ["evolon-region-aarberg.pdf", "ggsnet.pdf", "intergga.pdf"]
