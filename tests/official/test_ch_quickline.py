"""Quickline (CH cable): the frequency lists of its partner networks and their parameters
(dvbgen/official/parsers/cables_ch_quickline.py), on trimmed copies of the source."""
from collections import Counter

import pytest

from dvbgen.official import feeds, fetch
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_ch_quickline as quickline

from official_samples import by_network, folder_files, opener

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir): the text of
# pdftotext -layout of some rows of every list, and the table of the parameters
SAMPLES = {"ch-quickline": "quickline"}
PARAMETERS = "frequenzliste_parameter_ql.pdf"


@pytest.fixture(autouse=True)
def text_samples(monkeypatch):
	monkeypatch.setattr(fetch, "pdf_text", lambda b: b.decode("utf-8"))


def sample(name):
	with open(folder_files("quickline")[name], encoding="utf-8") as f:
		return f.read()


def test_every_network_with_its_id():
	stats = Stats()
	nets = by_network(quickline.parse(folder_files("quickline"), stats))
	assert len(nets) == len(quickline.NETWORKS) == 22 and not stats and stats.day == "2026-09-17"
	ids = {k: {x.nid for x in v} for k, v in nets.items()}
	assert all(len(v) == 1 for v in ids.values())
	# the keys of the open lists stay
	assert (ids["CH-quicklineewaarberg"], ids["CH-quicklineggsnet"], ids["CH-intergga"]) == ({563}, {566}, {555})
	assert (ids["CH-quicklinelocalnet"], ids["CH-quicklineswllenzburg"], ids["CH-quicklinerenet"]) == ({556}, {556}, {555})
	aarberg = sorted((x.frequency // 1000, x.tsid, x.values["modulation"]) for x in nets["CH-quicklineewaarberg"])
	assert aarberg == [(306, 601, 5), (314, 621, 5), (322, 602, 5), (330, 603, 5), (346, 622, 5), (362, 605, 5), (378, 607, 5), (594, 668, 3)]


def test_the_parameters_also_of_a_name_of_two_lines():
	rows = quickline.parameters(sample(PARAMETERS))
	assert len(rows) == 23 and set(rows.values()) >= {(6900, 551), (6900, 555)}
	assert rows["Gemeinschaftsantennen-Anlage Region Grenchen AG"] == (6900, 551)
	assert rows["Genossenschaft Licht- und Kraftwerke Glattfelden"] == (6900, 555)
	assert set(rows) - {p.row for p in quickline.NETWORKS.values()} == {"WWZ Telekom AG"}  # no list


def test_the_symbol_rate_is_the_one_of_the_parameters(tmp_path):
	files = folder_files("quickline")
	assert {x.values["symbol_rate"] for x in quickline.parse(files, Stats())} == {6900000}
	text = sample(PARAMETERS)
	row = next(line for line in text.splitlines() if line.startswith("Localnet"))
	(tmp_path / PARAMETERS).write_text(text.replace(row, row.replace("6.900", "6.875")), encoding="utf-8")
	files[PARAMETERS] = str(tmp_path / PARAMETERS)
	assert {x.network for x in quickline.parse(files, Stats()) if x.values["symbol_rate"] == 6875000} == {"CH-quicklinelocalnet"}


@pytest.mark.parametrize("name, old, new, message", [
	("20260917-frequenzliste_ggsnet.pdf", "QAM", "Mod", "ggsnet: no programmes"),
	("20260917-frequenzliste_ggsnet.pdf", "NID=", "Netz=", "ggsnet: expected"),
	("20260917-frequenzliste_ggsnet.pdf", "NID=566", "NID=565", "ggsnet: expected"),
	(PARAMETERS, "00566", "00567", "ggsnet: the parameters"),
	(PARAMETERS, "interGGA ", "interGGA2", "intergga: the parameters"),
	(PARAMETERS, "Auto          00566", "Auto", "parameters: a row"),
	(PARAMETERS, "Renet AG  ", "SWL Energie AG  ", "parameters: the row of SWL"),
	(PARAMETERS, "QAM", "Mod", "parameters: no parameters")])
def test_a_changed_document_is_refused(tmp_path, name, old, new, message):
	text = sample(name)
	assert old in text
	(tmp_path / name).write_text(text.replace(old, new), encoding="utf-8")
	with pytest.raises(ValueError, match=message):
		quickline.parse({**folder_files("quickline"), name: str(tmp_path / name)}, Counter())


def test_a_missing_document_is_refused_and_an_unknown_list_is_counted(tmp_path):
	files = folder_files("quickline")
	for part, message in (("ggsnet", "the list of ggsnet"), ("parameter", "parameters is missing")):
		with pytest.raises(ValueError, match=message):
			quickline.parse({k: v for k, v in files.items() if part not in k}, Counter())
	stats = Stats()
	new = files["20260917-frequenzliste_renet.pdf"]
	assert len(quickline.parse({**files, "20260917-frequenzliste_new-net.pdf": new}, stats)) == len(quickline.parse(files, Stats()))
	assert stats == {"lists left out: a network that is not known": 1}


def test_of_two_editions_the_newest_counts(tmp_path):
	new = "20270101-frequenzliste_ggsnet.pdf"
	(tmp_path / new).write_text(sample("20260917-frequenzliste_ggsnet.pdf").replace("362000", "498000"), encoding="utf-8")
	nets = by_network(quickline.parse({**folder_files("quickline"), new: str(tmp_path / new)}, Stats()))
	assert 498000 in {x.frequency for x in nets["CH-quicklineggsnet"]} and 362000 not in {x.frequency for x in nets["CH-quicklineggsnet"]}


def test_the_lists_of_one_page_and_the_parameters_of_another(tmp_path):
	"""The parameters are linked at another host and read from the site itself. Without them nothing is written."""
	s = quickline.FEED
	names = sorted(n for n in folder_files("quickline") if n != PARAMETERS)
	linked, at = (f"https://{host}/f/1/x/b/{PARAMETERS}" for host in ("a.storyblok.com", "www.quickline.ch/download"))
	pages = {s.url: "".join(f'<a href="/download/f/1/x/a/{n}">x</a>' for n in names).encode(),
		quickline.PARAMETER_PAGE: f'<a href="https://a.storyblok.com/f/1/x/c/other.pdf">x</a><a href="{linked}">Frequenzliste</a>'.encode(),
		at: b"p", **{f"https://www.quickline.ch/download/f/1/x/a/{n}": b"x" for n in names}}

	def run(folder):
		open_url, asked = opener(pages)
		index = feeds.fetch(str(folder), fetcher=fetch.Fetcher(open_url=open_url, sleep=lambda s: None), only={s.name}, out_print=lambda text: None)
		return index["sources"][s.name], [u for u, _ in asked]
	entry, asked = run(tmp_path / "ok")
	assert set(entry["files"]) == {*names, PARAMETERS} and at in asked and not [u for u in asked if "storyblok" in u]
	pages[quickline.PARAMETER_PAGE] = b"<html></html>"
	entry, _ = run(tmp_path / "none")
	assert "no link to the file on " + quickline.PARAMETER_PAGE in entry["error"] and not (tmp_path / "none" / s.name).exists()


def test_the_pages_of_the_links_are_part_of_the_mark_of_the_parser():
	import dataclasses
	assert feeds.parser_mark(quickline.FEED) != feeds.parser_mark(dataclasses.replace(quickline.FEED, linked=()))
