"""HACA (MA): the PDF of the frequencies assigned to digital television (dvbgen/official/parsers/terrestrial_ma_haca.py), on a
trimmed copy of the source."""
import json
from collections import Counter
from pathlib import Path

import pytest

from dvbgen.official import channelplan, feeds, guard, network_feed as feed, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_ma_haca as ma

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"ma-haca": "haca-sample.txt"}
ROOT = Path(__file__).resolve().parents[2]
ROW = "Abteh                                      618 MHz/39                        682 MHz/47\n"


def text():
	return data("haca-sample.txt", "r")


def values(lines):
	return sorted((line.frequency // 1000, line.values["system"]) for line in lines)


def test_two_multiplexes_per_site_in_dvb_t_and_the_third_in_dvb_t2():
	nets = by_network(ma.parse(text(), Stats()))
	assert {k: values(v) for k, v in nets.items()} == {"MA-abteh": [(618, 0), (682, 0)], "MA-ainchair": [(578, 0)],
		"MA-casablanca": [(538, 1), (570, 0), (690, 0)], "MA-moulaybouazza": [(634, 0)], "MA-nkoub": [(570, 0), (618, 0)],
		"MA-oukaimeden": [(530, 0)], "MA-rabat": [(474, 1), (490, 0), (546, 0)], "MA-tangerville": [(602, 0), (626, 0)],
		"MA-taliwine2": [(522, 0), (690, 0)], "MA-tharessouk": [(490, 0), (530, 0)], "MA-youssoufia": [(474, 0), (690, 0)]}
	assert {line.name for line in nets["MA-tharessouk"]} == {"Thar Es-Souk"}
	assert all(line.values["bandwidth"] == 0 for lines in nets.values() for line in lines)


def test_a_channel_that_is_not_the_frequency_is_not_in_the_lists_but_stays_in_the_feed():
	stats = Stats()
	ma.parse(text(), stats)
	assert [(line.name, line.frequency // 1000, line.status, line.more["extra"]) for line in stats.rest] == [
		("Ain Chair", 554, "implausible", {"channel": 35}), ("Moulay Bouazza", 610, "implausible", {"channel": 31}),
		("Oukaimeden", 610, "implausible", {"channel": 36})]


@pytest.mark.parametrize("change", [
	lambda t: t.replace("(DVB-T)", ""),
	lambda t: t.replace("(DVB-T2)", ""),
	lambda t: t.replace("Multiplex n°2", "Multiplex n°4"),
	lambda t: t.replace(ROW, ROW.replace("618 MHz/39", "")),
	lambda t: t.replace(ROW, ROW.rstrip("\n") + "   700 MHz/49\n"),
	lambda t: t.replace(ROW, ROW + ROW),
	lambda t: ""], ids=["no system", "no system of the third", "another multiplex", "a cell less", "a column more", "a site twice", "empty"])
def test_a_document_that_looks_different_is_refused(change):
	"""The previous feed then stays (feeds.export)."""
	assert ROW in text() and change(text()) != text()
	with pytest.raises(ValueError):
		ma.parse(change(text()), Counter())


def test_a_site_in_western_sahara_has_the_code_of_iso_3166():
	lines = ma.parse(text().replace(ROW, ROW + ROW.replace(ROW.split("  ")[0].strip() or ROW.split()[0], "Laayoune")), Counter())
	assert {line.network for line in lines if line.name == "Laayoune"} == {"EH-laayoune"}


def test_the_pdf_is_the_one_the_page_links():
	"""A new edition can have another address: the link of the page is followed, not the menu and not the other PDFs."""
	page = ('<a href="/fr/fr%C3%A9quences-tnt">Fréquences TNT</a> <a href="/fr/printpdf/1434">PDF</a> '
		'<a href="/sites/default/files/upload/documents/RP%201er%20TR%20VF%202024.pdf">T1</a> '
		'<a href="/sites/default/files/upload/Fr%C3%A9quences%20TNT_1.pdf" target="_blank">Téléchargement.pdf</a>')
	assert ma.FEED.file_url(page) == "https://www.haca.ma/sites/default/files/upload/Fr%C3%A9quences%20TNT_1.pdf"
	with pytest.raises(ValueError):
		ma.FEED.file_url(page.replace("TNT_1", "FM"))


def test_the_source_is_read_by_the_workflow_and_named():
	assert ma.FEED in registry.WORKFLOW and not ma.FEED.complete and ma.FEED.feed in guard.read_baseline(guard.BASELINE)
	assert "www.haca.ma" in ma.FEED.attribution and "droits réservés" in ma.FEED.attribution
	assert "non-commercial" in ma.FEED.terms


def test_the_feed_holds_the_lines_that_are_left_out(tmp_path):
	(tmp_path / "ma-haca.pdf").write_bytes(b"%PDF-")
	real, feeds.fetching.pdf_text = feeds.fetching.pdf_text, lambda _: text()
	try:
		lines, stats = feeds.parse_source(ma.FEED, str(tmp_path))
	finally:
		feeds.fetching.pdf_text = real
	header, every = feed.loads(feed.dumps(lines + stats.rest, "ma-haca", "terrestrial", "2026-12-23"), statuses=None)
	assert header["schema_version"] == 4 and len(every) == len(lines) + 3


def output(tmp_path, monkeypatch, lines, regions):
	"""terrestrial.xml of the feed lines and an open list with the given regions, with the settings of the repository. -> {region: [MHz]} in
	the order of the file, and {region: ID}."""
	from dvbgen import networks as nw
	from dvbgen.__main__ import main
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	feeds, src, out, ids = tmp_path / "feeds", tmp_path / "src.xml", tmp_path / "out.xml", tmp_path / "terrestrial-regions.json"
	(feeds / "terrestrial").mkdir(parents=True)
	feed.write(str(feeds / ma.FEED.feed), lines, ma.FEED.name, "terrestrial", "2026-12-23", weight_hint=2.0)
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n' + "".join(f'\t<terrestrial name="{name}" flags="5" countrycode="{cc}">\n'
		+ "".join(f'\t\t<transponder centre_frequency="{mhz}000000" bandwidth="0" constellation="3" />\n' for mhz in channels) + "\t</terrestrial>\n"
		for name, cc, channels in regions) + "</locations>\n", encoding="utf-8")
	settings = ROOT / "curated" / "terrestrial"
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={src}:1", "--feeds", str(feeds),
		"--out", str(out), "--report", str(tmp_path / "out.md"), "--regions", str(settings / "regions.json"),
		"--region-ids", str(settings / "region-ids.json"), "--regions-out", str(ids)]) == 0
	nets = nw.read_output(str(out), "terrestrial")
	return ({n.name: [t.centre_frequency // 1000000 for t in n.transponders] for n in nets},
		{channelplan.plain(r["name"]): r["id"] for r in json.loads(ids.read_text(encoding="utf-8"))["regions"]})


def test_the_regions_of_the_output(tmp_path, monkeypatch):
	"""The sites named after the seat of a province or prefecture are regions, the others are only in the country list."""
	got, ids = output(tmp_path, monkeypatch, ma.parse(text(), Stats()), [("Oslo", "NOR", [474])])
	assert set(got) - {"Oslo"} == {"Morocco: channels in use", "Casablanca", "Rabat", "Tanger Ville", "Youssoufia"}
	assert got["Casablanca"] == [538, 570, 690] and {618, 682, 578} <= set(got["Morocco: channels in use"])
	assert ids["Morocco: channels in use"] == "ma:in-use" and ids["Rabat"] == "ma:haca:rabat"


def test_every_main_station_of_the_settings_can_be_a_key():
	main = [k for k in json.loads((ROOT / "curated" / "terrestrial" / "regions.json").read_text(encoding="utf-8"))["main"] if k.startswith(("MA-", "EH-"))]
	assert len(main) == len(set(main)) == 39
