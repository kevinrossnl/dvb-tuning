"""Bulgaria, Cyprus and Greece: the channels per area kept by hand (curated/terrestrial/<cc>-channel-plan.json with "areas",
dvbgen/official/parsers/_nationalplan.py), their feeds and the regions they give. The tests of the
three are here; test_cy_dvbt2.py and test_gr_fek.py have what is of one country only."""
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen import bandlimits, report_pages
from dvbgen import networks as nw
from dvbgen.official import guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_bg_vivacom, terrestrial_cy_dvbt2, terrestrial_gr_fek

ROOT = Path(__file__).resolve().parents[2]
MODULES = pytest.mark.parametrize("module", [terrestrial_bg_vivacom, terrestrial_cy_dvbt2, terrestrial_gr_fek], ids=["BG", "CY", "GR"])
BULGARIA = {"Blagoevgrad": [538], "Burgas": [642], "Varna": [538], "Vidin": [562], "Kardzhali": [666], "Pleven": [634], "Plovdiv": [586],
	"Ruse": [514], "Smolyan": [578], "Sofia": [522, 626], "Stara Zagora": [602], "Shumen": [626]}


# Annex A of the frequency map (Government Gazette B 1752/2020, page 18107): area -> channels, with 36 and 47 of annex A3 for Evros
GREECE = {"Evros": "27 30 32 33 35 36 39 43 47", "Plaka": "24 27 30 31 33 36 43", "Thasos": "22 23 32 35 37 39 41",
	"Pangaion": "22 23 26 32 35 40 43", "Thessaloniki": "24 27 30 36 43 47 48", "Chalkidiki": "27 29 31 34 36 38 46",
	"Florina": "23 26 32 34 35 40 44", "Metaxas": "25 26 28 29 32 41 44", "Ioannina": "22 24 25 30 32 33 34",
	"Thesprotia and Corfu": "21 22 29 33 34 41 45", "Larissa": "21 22 23 31 33 34 35", "Acarnania and Ainos": "23 27 28 31 35 39 43",
	"Volos": "25 26 28 32 37 39 40", "Lamia": "29 33 35 36 38 41 42", "Karpenisi": "24 25 26 29 30 32 36", "Patras": "24 25 26 30 32 36 37",
	"Corinth": "39 40 43 44 45 46 47", "Athens": "21 22 24 27 28 30 31 34", "Pyrgos": "21 22 29 33 34 41 45", "Tripoli": "23 24 25 26 27 28 30",
	"Nafplio": "29 32 33 35 36 37 38", "Kalamata": "31 32 35 37 39 44 48", "Sparta": "21 22 34 40 41 42 43",
	"West Crete": "24 25 27 31 33 35 36", "Central Crete": "21 34 37 38 39 41 44", "East Crete": "25 31 33 34 37 41 46",
	"Dodecanese": "21 24 27 35 36 42 43", "Cyclades": "26 29 32 38 39 44 47", "Samos": "21 27 31 34 35 36 43",
	"Lesbos": "25 29 33 39 42 46 47", "Kastellorizo": "23 25 29 33 35 37 41"}
GREECE = {name: [306 + 8 * int(c) for c in channels.split()] for name, channels in GREECE.items()}


def text(module):
	return (ROOT / module.FILE).read_text(encoding="utf-8")


def areas(module):
	out = {}
	for line in module.parse(text(module), Counter()):
		out.setdefault(line.name, []).append(line.frequency // 1000)
	return {name: sorted(mhz) for name, mhz in out.items()}


def region(name, country, *mhz):
	return (f'\t<terrestrial name="{name}" flags="5" countrycode="{country}">\n'
		+ "".join(f'\t\t<transponder centre_frequency="{m}000000" bandwidth="0" system="0" />\n' for m in mhz) + "\t</terrestrial>\n")


def run(tmp_path, monkeypatch, *regions, modules=(terrestrial_bg_vivacom, terrestrial_cy_dvbt2, terrestrial_gr_fek), more=None):
	"""terrestrial.xml of the feeds of the modules and an open list, with the settings of the repository. more: {feed: bytes},
	other feeds. -> {region: [MHz]}, report"""
	from dvbgen.__main__ import main
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	feeds, src, out, report = tmp_path / "feeds", tmp_path / "src.xml", tmp_path / "out.xml", tmp_path / "out.md"
	(feeds / "terrestrial").mkdir(parents=True)
	for module in modules:
		(feeds / module.FEED.feed).write_bytes((ROOT / "inputs" / "feeds" / module.FEED.feed).read_bytes())
	for name, content in (more or {}).items():
		(feeds / name).write_bytes(content)
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n' + "".join(regions) + region("Oslo", "NOR", 474) + "</locations>\n",
		encoding="utf-8")
	pages = tmp_path / "pages"
	pages.mkdir()
	with report_pages.collecting(pages):
		assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={src}:1", "--feeds", str(feeds),
		"--out", str(out), "--report", str(report), "--regions", str(ROOT / "curated" / "terrestrial" / "regions.json"),
		"--region-ids", str(ROOT / "curated" / "terrestrial" / "region-ids.json"), "--regions-out", str(tmp_path / "terrestrial-regions.json"),
		"--band-limits", str(ROOT / bandlimits.PATH)]) == 0
		rows = "".join(report_pages.markdown(kind, code, parts) for (kind, code), parts in report_pages.pages().items())
	got = {n.name: [t.centre_frequency // 1000000 for t in n.transponders] for n in nw.read_output(str(out), "terrestrial")}
	assert got.pop("Oslo") == [474]
	return got, report.read_text(encoding="utf-8") + rows


def test_bulgaria_has_twelve_areas_with_dvb_t():
	"""One channel per single-frequency network; Sofia also has the channel of the private programmes in the city."""
	assert areas(terrestrial_bg_vivacom) == BULGARIA
	lines = terrestrial_bg_vivacom.parse(text(terrestrial_bg_vivacom), Counter())
	assert all(l.values == {"centre_frequency": l.frequency * 1000, "bandwidth": 0, "system": 0} for l in lines)


def test_the_regions(tmp_path, monkeypatch):
	"""Bulgaria and Greece: a region per area and the country list, and in Greece the lists per prefecture (test_gr_ert.py). Cyprus: test_cy_dvbt2.py."""
	got, _ = run(tmp_path, monkeypatch)
	assert got.pop("Bulgaria: channels in use") == sorted({m for mhz in BULGARIA.values() for m in mhz})
	assert "Cyprus: channels in use" not in got
	for name in ("Cyprus: all possible channels", "Cyprus: commercial channels", "Famagusta"):
		del got[name]
	assert got.pop("Greece: channels in use") == [306 + 8 * c for c in range(21, 49)]
	assert {name: mhz for name, mhz in got.items() if not name.startswith("Greece: ")} == {**BULGARIA, **GREECE}


def test_the_old_channel_of_sofia_leaves(tmp_path, monkeypatch):
	"""490 MHz is in the open list only; the plan has no such channel anywhere in Bulgaria."""
	got, report = run(tmp_path, monkeypatch, region("Sofia", "BGR", 490, 626))
	assert got["Sofia"] == [522, 626] and 490 not in got["Bulgaria: channels in use"]
	assert "| Sofia (BG-sofia) | 490 MHz | channel no longer in use in BG (since 2021-01-06) | dtv-scan-tables |" in report


@pytest.mark.parametrize("module,cc", [(terrestrial_bg_vivacom, "BG"), (terrestrial_gr_fek, "GR")], ids=["BG", "GR"])
def test_the_channels_in_use_are_those_of_the_plan(module, cc):
	in_use = bandlimits.read(str(ROOT / bandlimits.PATH)).in_use
	assert list(in_use[cc].mhz) == sorted({m for mhz in areas(module).values() for m in mhz})


@MODULES
def test_the_feed_is_the_plan(module):
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / module.FEED.feed))
	key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, module.parse(text(module), Counter())))
	checked = json.loads(text(module))["checked"]
	assert date.fromisoformat(checked) and header["source_fetched"][:10] == checked and header["source"] == module.FEED.name


@MODULES
def test_it_is_never_fetched_and_not_complete(module):
	assert module.FEED in registry.MAINTAINERS and module.FEED not in registry.WORKFLOW and not module.FEED.complete
	assert module.FEED.feed in guard.read_baseline(guard.BASELINE)


@MODULES
def test_what_is_not_the_plan_is_refused(module):
	plan = json.loads(text(module))
	first = plan["areas"][0]
	for bad in ({"country": "HR"}, {"areas": []}, {"areas": [first, first]}, {"areas": [{**first, "channels": [99]}]}, {"areas": [{**first, "channels": []}]},
			{"areas": [{**first, "channels": first["channels"][:1] * 2}]}, {"channels": [21]}, {"system": "DVB-S"}):
		with pytest.raises(ValueError):
			module.parse(json.dumps({**plan, **bad}), Counter())
