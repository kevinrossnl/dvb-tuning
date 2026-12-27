"""Uzdigital TV (UZ): the HTML table of the frequencies to scan (dvbgen/official/parsers/terrestrial_uz_uzdtv.py), on a trimmed copy of
the source."""
import json
from collections import Counter
from pathlib import Path

import pytest

from dvbgen.official import channelplan, guard, network_feed as feed, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_uz_uzdtv as uz

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"uz-uzdtv": "uzdtv-sample.html"}
ROOT = Path(__file__).resolve().parents[2]


def page():
	return data("uzdtv-sample.html", "r")


def test_one_region_per_region_of_the_table_with_the_channels_of_all_its_places():
	"""Tashkent has three rows, the second and third without a name. 1 is DVB-T2, 0 DVB-T, None "DVB-T or T2"."""
	nets = by_network(uz.parse(page(), Stats()))
	got = {k: {line.frequency // 1000: line.values.get("system") for line in v} for k, v in nets.items()}
	assert got == {
		"UZ-tashkent": {642: 0, 634: 0, 538: 0, 554: 1, 602: None, 546: 1, 626: 1, 586: 0},
		"UZ-tashkentregion": {690: 1, 658: None, 682: 1},
		"UZ-navoi": {634: 1, 650: 1, 666: 1, 546: None, 530: 1, 570: None, 594: 1, 562: 1, 578: 1},
		"UZ-fergana": {498: 1, 482: 1, 538: 1, 626: None, 642: None, 666: None},
		"UZ-kashkadarya": {666: 1, 682: None, 626: 1},
		"UZ-khoresm": {522: 1}}
	assert all(len(v) == len(got[k]) for k, v in nets.items())  # one line per frequency
	assert {line.name for line in nets["UZ-tashkentregion"]} == {"Tashkent Region"}


def test_a_channel_with_two_systems_in_one_region_is_open():
	"""546 MHz is only "T" in Langar and DVB-T2 in Uchkuduk."""
	lines = by_network(uz.parse(page(), Stats()))["UZ-navoi"]
	assert [line.values for line in lines if line.frequency == 546000] == [{"centre_frequency": 546000000, "bandwidth": 0}]


def test_a_cell_whose_channel_is_not_its_frequency_is_not_in_the_lists():
	stats = Stats()
	uz.parse(page(), stats)
	assert [(line.name, line.frequency // 1000, line.status, line.more["extra"]) for line in stats.rest] == [
		("Tashkent Region", 530, "implausible", {"channel": 34, "site": "Куёшлик"}),
		("Tashkent Region", 458, "implausible", {"channel": 25, "site": "Куёшлик"})]


@pytest.mark.parametrize("text, want", [("42 ТВК (DVB-Т – 642 МГц)", [(42, 642, 0)]), ("37 ТВК (Т – 602 МГц)", [(37, 602, None)]),
	("42 ТВК (Т 2 - 642 МГц)", [(42, 642, None)]), ("22 ТВК (ТDVB-Т2 - 482 МГц)", [(22, 482, 1)]), ("33 ТВК (566-574 МГц)**", [(33, 570, None)]),
	("40 ТВК (DVB-Т2 - 626 ТВК)**", [(40, 626, 1)]), ("27 ТВК (DVB-Т2- 522 МГц", [(27, 522, 1)]), ("", []),
	("45 ТВК (DVB-Т2 - 666 МГц) 47 ТВК (Т -682 МГц)", [(45, 666, 1), (47, 682, None)])])
def test_the_ways_a_cell_is_written(text, want):
	assert uz.cell(text) == want


@pytest.mark.parametrize("change", [
	lambda p: p.replace("Социальный пакет", "Пакет"),
	lambda p: p.replace("Навойинская область", "Новая область"),
	lambda p: p.replace("36 ТВК (DVB-Т2 - 594 МГц)", "36 ТВК (DVB-Т2 - 594 МГц) скоро"),
	lambda p: p.replace("36 ТВК (DVB-Т2 - 594 МГц)", "594"),
	lambda p: "<html></html>"], ids=["another heading", "an unknown region", "more text in a cell", "another way to write a cell", "no table"])
def test_a_page_that_looks_different_is_refused(change):
	"""The previous feed then stays (feeds.export)."""
	assert change(page()) != page()
	with pytest.raises(ValueError):
		uz.parse(change(page()), Counter())


def test_the_regions_keep_the_ids_they_had():
	"""The open lists had thirteen regions; the table has twelve of them (not Surkhandarya) and the region around Tashkent."""
	ids = {r["key"]: r["id"] for r in json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]}
	from dvbgen.networks import network_key
	keys = {network_key("UZ", name) for name in uz.REGIONS.values()}
	had = {"UZ-" + n for n in ("andijan", "bukhara", "djizak", "fergana", "karakalpakstan", "kashkadarya", "khoresm", "namangan", "navoi",
		"samarkand", "syrdarya", "tashkent")}
	assert keys - {"UZ-tashkentregion"} == had <= set(ids) and len(keys) == 13


def test_the_source_is_read_by_the_workflow():
	assert uz.FEED in registry.WORKFLOW and not uz.FEED.complete and uz.FEED.feed in guard.read_baseline(guard.BASELINE)


def output(tmp_path, monkeypatch, lines, regions):
	"""terrestrial.xml of the feed lines and an open list with the given regions, with the settings of the repository. -> {region: [MHz]} in
	the order of the file, and {region: ID}."""
	from dvbgen import networks as nw
	from dvbgen.__main__ import main
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	feeds, src, out, ids = tmp_path / "feeds", tmp_path / "src.xml", tmp_path / "out.xml", tmp_path / "terrestrial-regions.json"
	(feeds / "terrestrial").mkdir(parents=True)
	feed.write(str(feeds / uz.FEED.feed), lines, uz.FEED.name, "terrestrial", "2026-12-23", weight_hint=2.0)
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
	"""The region keeps its ID and the channels only the open list has; one the table does not have goes to the country list."""
	got, ids = output(tmp_path, monkeypatch, uz.parse(page(), Stats()), [("Khoresm Uzbekistan (Aziya DVB-T/T2)", "UZB", [626, 650]),
		("Surkhandarya Uzbekistan (Aziya DVB-T/T2)", "UZB", [482, 610])])
	assert list(got) == ["Uzbekistan: channels in use", "Fergana", "Kashkadarya", "Khoresm", "Navoi", "Tashkent", "Tashkent Region"]
	assert got["Khoresm"] == [522, 626, 650] and {482, 610, 522, 690} <= set(got["Uzbekistan: channels in use"])
	assert ids["Khoresm"] == "uz:khoresm" and ids["Uzbekistan: channels in use"] == "uz:in-use"
