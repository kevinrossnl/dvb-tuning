"""atsc.xml (dvbgen/sources/atsc.py, docs/how-it-works/atsc.md): the layout enigma2 reads, the channels per country, the
files of dtv-scan-tables that are used, and a run from sources to file."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import checks, namespace, networks, outputs, parts
from dvbgen.formats import enigma2, networkxml
from dvbgen.model import ATSC, AtscTransponder, Network
from dvbgen.sources import atsc, e2networks

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "curated" / "atsc" / "plan.json"
# In the form of oe-alliance's src/atsc.xml (comment, no system on the cable lines)
OE = """<?xml version="1.0" encoding="UTF-8"?>
<!-- useable flags are
	1: Network Scan
-->
<locations>
	<atsc name="ATSC Terrestrial TV - 8VSB" flags="1">
		<transponder frequency="57000000" modulation="6"/>
		<transponder frequency="803000000" modulation="6"/>
	</atsc>
	<atsc name="ATSC Cable TV - 256-QAM" flags="1">
		<transponder frequency="57000000" modulation="5"/>
	</atsc>
</locations>
"""


def block(system, frequency, modulation):
	return f"[CHANNEL]\n\tDELIVERY_SYSTEM = {system}\n\tFREQUENCY = {frequency}\n\tMODULATION = {modulation}\n\tINVERSION = AUTO\n\n"


def dtv(tmp_path):
	folder = tmp_path / "dtv" / "atsc"
	folder.mkdir(parents=True)
	files = {
		"us-ATSC-center-frequencies-8VSB": [("ATSC", 57000000, "VSB/8"), ("ATSC", 605000000, "VSB/8"), ("ATSC", 611000000, "VSB/8")],
		"us-ATSC-center-frequencies-8VSB-062009": [("ATSC", 803000000, "VSB/8")],
		"us-NTSC-center-frequencies": [("ATSC", 57000000, "VSB/8")],
		"us-Cable-Standard-center-frequencies-QAM256": [("DVBC/ANNEX_B", 57000000, "QAM/256")],
		"us-Cable-EIA-542-HRC-center-frequencies-QAM256": [("DVBC/ANNEX_B", 55752700, "QAM/256")],
		"us-Cable-HRC-center-frequencies-QAM256": [("DVBC/ANNEX_B", 55752700, "QAM/256")],
		"kr-Cable-8VSB": [("DVBC/ANNEX_B", 57000000, "VSB/8")],
		"us-CA-San-Jose": [("ATSC", 79000000, "VSB/8"), ("ATSC", 503000000, "VSB/8")],
		"us-PA-Philadelphia": [("ATSC", 575000000, "VSB/8"), ("ATSC", 791000000, "VSB/8")],
	}
	for name, rows in files.items():
		(folder / name).write_text("# comment\n" + "".join(block(*r) for r in rows)
			+ "#[CHANNEL]\n#\tDELIVERY_SYSTEM = ATSC\n#\tFREQUENCY = 999000000\n#\tMODULATION = VSB/8\n", encoding="utf-8")
	return folder.parent


def test_channels_and_frequencies():
	assert [atsc.centre(n) for n in (2, 4, 5, 6, 7, 13, 14, 36, 51)] == [57000000, 69000000, 79000000, 85000000, 177000000,
		213000000, 473000000, 605000000, 695000000]
	for n in (1, 70):
		with pytest.raises(ValueError):
			atsc.centre(n)


def test_the_channel_of_a_line():
	assert [atsc.channel(AtscTransponder(f, 6)) for f in (57000000, 57028615, 605000000, 90000000)] == [2, 2, 36, None]
	assert atsc.channel(AtscTransponder(57000000, 5, 2, 1)) is None  # a cable channel has another number


def test_the_plan_of_the_repository():
	plan = atsc.read_plan(PLAN)
	assert sorted(plan) == ["BS", "CA", "DO", "KR", "MX", "US"]
	assert all(37 not in plan[cc] and max(plan[cc]) == 36 for cc in ("CA", "MX", "US")) and plan["KR"] == list(range(14, 52))
	good = json.loads(PLAN.read_text(encoding="utf-8"))
	for change in ({"channels": [[2, 70]]}, {"channels": [[5, 3]]}, {"channels": [[2, 5], [5, 6]]}, {"channels": []}, {"url": "http://x"},
			{"reference": " "}, {"other": 1}):
		bad = json.loads(json.dumps(good))
		bad["countries"]["US"].update(change)
		with pytest.raises(ValueError):
			atsc.check(bad)


def test_the_dominican_republic_has_every_channel_of_the_transition_plan():
	"""Annex A of the plan of INDOTEL (2024), the column "canal físico" of its 48 rows: 39 channels. Until the analogue switch-off a station can
	be on another channel for tests, so the list has all of 2 to 51."""
	annex = [10, 12, 5, 6, 7, 9, 11, 13, 15, 17, 19, 21, 23, 8, 27, 29, 31, 33, 35, 36, 25, 41, 30, 39, 16, 18, 16, 42, 38, 40, 40, 22,
		22, 2, 18, 30, 14, 16, 42, 4, 24, 32, 20, 26, 2, 34, 16, 28]
	plan = atsc.read_plan(PLAN)["DO"]
	assert len(annex) == 48 and len(set(annex)) == 39 and set(annex) < set(plan) and plan == list(range(2, 52))


def test_the_bahamas_have_the_channels_of_the_broadcasting_bands():
	"""The allocation table of URCA (National Spectrum Plan 2026-2029): every channel fits in a band with broadcasting, and every such band is full of
	channels. 608 to 614 MHz (channel 37) is for radio astronomy; 88 to 108 MHz is FM radio, and above 698 MHz no broadcasting is assigned."""
	bands = [(54, 72), (76, 88), (174, 216), (470, 608), (614, 698)]
	plan = atsc.read_plan(PLAN)["BS"]
	assert plan == [n for n in range(2, 52) if n != 37]
	assert all(any(low <= atsc.centre(n) / 1e6 - 3 and atsc.centre(n) / 1e6 + 3 <= high for low, high in bands) for n in plan)
	assert len(plan) * 6 == sum(high - low for low, high in bands)


def test_the_file_as_enigma2_reads_it():
	nets = [Network("US-allchannelsscanlist", "United States: all channels, scan list", "USA", 1,
			[AtscTransponder(57000000, 6), AtscTransponder(605000000, 6)]),
		Network("XX-x", "North America: cable HRC, scan list (QAM256)", "", 1, [AtscTransponder(55752700, 5, 2, 1)])]
	text = networks.write(ATSC, nets, header="File created on X")
	assert '\t<atsc name="United States: all channels, scan list" flags="1">\n\t\t<transponder frequency="57000000" modulation="6" />' in text
	assert '<transponder frequency="55752700" modulation="5" system="1" />' in text
	assert "<locations>" in text and "countrycode" not in text  # readATSC reads no countrycode
	reading = enigma2.read_atsc(text)
	assert reading.problems == []
	assert reading.transponders[nets[1].name] == [{"frequency": 55752700, "modulation": 5, "inversion": 2, "system": 1}]
	assert enigma2.compare_networks(reading, networkxml.parse_layout(text, ATSC)) == []
	assert networkxml.delivery_of(text) == networkxml.delivery_of(OE) == "atsc"
	assert networkxml.delivery_of('<locations>\n\t<terrestrial name="x">') == networkxml.delivery_of("<locations>") == "terrestrial"
	back = networkxml.parse_atsc(text)
	assert [(n.key, n.name, n.countrycode, n.transponders) for n in back] == [
		("US-allchannelsscanlist", nets[0].name, "USA", nets[0].transponders),
		("XX-northamericacablehrcscanlistqam256", nets[1].name, "", nets[1].transponders)]


def test_enigma2_ignores_a_countrycode_there():
	reading = enigma2.read_atsc('<locations><atsc name="x" flags="1" countrycode="USA"><transponder frequency="57000000" /></atsc></locations>')
	assert reading.networks == [("x", 1, "")] and any("countrycode" in p for p in reading.problems)


def test_the_files_of_dtv_scan_tables(tmp_path):
	found = atsc.dtv_observations(str(dtv(tmp_path)), "dtv-scan-tables")
	got = {}
	for o in found:
		assert o.delivery == ATSC
		got.setdefault((o.network, o.satellite, o.scan_list), []).append((o.transponder.frequency_hz, o.transponder.modulation, o.transponder.system))
	assert got == {
		("US-allchannelsscanlist", "United States: all channels, scan list", True): [(57000000, 6, 0), (605000000, 6, 0)],
		("XX-northamericacablestandardscanlistqam256", "North America: cable Standard, scan list (QAM256)", True): [(57000000, 5, 1)],
		("XX-northamericacablehrcscanlistqam256", "North America: cable HRC, scan list (QAM256)", True): [(55752700, 5, 1)],
		("KR-cablescanlist8vsb", "South Korea: cable, scan list (8VSB)", True): [(57000000, 6, 1)],
	}
	assert [o.index for o in found] == list(range(len(found)))
	assert atsc.LEFT_OUT["dtv-scan-tables"] == {"files": ["us-PA-Philadelphia"], "lines": [("us-ATSC-center-frequencies-8VSB", "611 MHz")],
		"covered": [("us-CA-San-Jose", "United States: California, stations")]}
	text = "\n".join(atsc.markdown([]))
	assert "us-PA-Philadelphia" in text and "611 MHz" in text and "ATSC 3.0" in text
	assert "us-CA-San-Jose (United States: California, stations)" in text


def test_a_city_is_only_a_list_where_no_list_of_a_state_has_it(tmp_path):
	"""The channels of a city are those of its state, from the regulator; a place outside the lists per state keeps its own."""
	assert [atsc.area_list(f) for f in ("us-WA-Seattle", "ca-ON-Toronto", "mx-XX-Somewhere", "kr-SE-Seoul", "us-ATSC-center-frequencies-8VSB")] == [
		"United States: Washington, stations", "Canada: Ontario, stations", None, None, None]
	folder = dtv(tmp_path) / "atsc"
	(folder / "kr-SE-Seoul").write_text(block("ATSC", 479000000, "VSB/8"), encoding="utf-8")
	assert {o.satellite for o in atsc.dtv_observations(str(folder), "d") if not o.scan_list} == {"South Korea: Seoul (SE)"}


def test_every_name_gives_its_key_back(tmp_path):
	"""The previous file is read without the provenance: the key of a list comes from its name."""
	(tmp_path / "oe.xml").write_text(OE, encoding="utf-8")
	found = (atsc.dtv_observations(str(dtv(tmp_path)), "d") + atsc.plan_observations(str(PLAN), "p")
		+ e2networks.atsc(str(tmp_path / "oe.xml"), "oe-alliance"))
	result = networks.combine(found, ATSC)
	text = networks.write(ATSC, result.networks, header="x")
	assert [(n.key, n.countrycode) for n in networkxml.parse_atsc(text)] == [(n.key, n.countrycode) for n in result.networks]
	assert checks.check_networks(result.networks, ATSC) == []
	assert outputs.output_for(ATSC).filename == "atsc.xml" and "atsc" not in parts.KINDS


def test_the_namespace_of_both_systems():
	"""eDVBFrontendParameters::getHash: ATSC as terrestrial, DVB-C Annex B as cable; the MHz only without subnetwork."""
	assert namespace.of(ATSC, 1, 1, frequency=57000000) == 0xEEEE0000
	assert namespace.of(ATSC, 1, 1, frequency=57000000, system=1) == 0xFFFF0000
	assert namespace.of(ATSC, 1, 1, frequency=57000000, subnetwork=False) == 0xEEEE0039


def run(tmp_path, *extra):
	(tmp_path / "oe.xml").write_text(OE, encoding="utf-8")
	return subprocess.run([sys.executable, "-m", "dvbgen", "networks", "--delivery", "atsc",
		"--source", f"atscxml:oe-alliance={tmp_path / 'oe.xml'}:1.5", "--source", f"dtv-a:dtv-scan-tables={tmp_path / 'dtv'}:1",
		"--source", f"channel-plan:channel-plan={PLAN}:2", "--corrections", str(ROOT / "curated" / "atsc" / "corrections.json"),
		"--out", str(tmp_path / "atsc.xml"), "--report", str(tmp_path / "r.md"), "--provenance", str(tmp_path / "p.json"),
		"--per-source", str(tmp_path / "sources" / "atsc"), "--changes-json", str(tmp_path / "c.json"),
		"--state-out", str(tmp_path / "s.json"), *extra], cwd=ROOT, capture_output=True, text=True)


def test_the_lists_have_no_region_ids(tmp_path):
	"""compare.sh gives every kind --regions-out; only providers and regions have an ID."""
	(tmp_path / "dtv" / "atsc").mkdir(parents=True)
	r = run(tmp_path, "--region-ids", str(tmp_path / "none.json"), "--regions-out", str(tmp_path / "atsc-regions.json"))
	assert r.returncode == 0, r.stderr
	assert not (tmp_path / "atsc-regions.json").exists() and "Region IDs" not in r.stdout


def test_a_run_and_the_next_one_the_same(tmp_path):
	dtv(tmp_path)
	r = run(tmp_path)
	assert r.returncode == 0, r.stderr
	first = (tmp_path / "atsc.xml").read_text(encoding="utf-8")
	names = re.findall(r'<atsc name="([^"]*)"', first)
	assert names[:4] == ["ATSC Cable TV - 256-QAM", "ATSC Terrestrial TV - 8VSB", "North America: cable HRC, scan list (QAM256)",
		"North America: cable Standard, scan list (QAM256)"]
	assert [n for n in names if n.endswith("all channels, scan list")] == [f"{c}: all channels, scan list" for c in
		("Bahamas", "Canada", "Dominican Republic", "South Korea", "Mexico", "United States")]
	us = first[first.index('"United States: all'):].split("</atsc>")[0]
	assert us.count("<transponder ") == 35  # channels 2 to 36, each once although two sources have some
	report = (tmp_path / "r.md").read_text(encoding="utf-8")
	assert "## ATSC (atsc.xml)" in report and "lists in 6 countries" in report and "6 lists" in report
	assert (tmp_path / "sources" / "atsc" / "channel-plan.xml").is_file()
	(tmp_path / "previous.xml").write_text(first, encoding="utf-8")
	r = run(tmp_path, "--previous", str(tmp_path / "previous.xml"))
	assert r.returncode == 0, r.stderr
	strip = lambda t: re.sub(r"File created on.*", "", t)
	assert strip((tmp_path / "atsc.xml").read_text(encoding="utf-8")) == strip(first)
	assert json.loads((tmp_path / "c.json").read_text())["networks"] == []


def previous(new, old=None, *extra):
	return subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "previous.py"), str(new), *([str(old)] if old else []), *extra],
		capture_output=True, text=True)


def test_the_check_against_the_previous_version(tmp_path):
	new, old = tmp_path / "atsc.xml", tmp_path / "previous-atsc.xml"
	lists = lambda n: "<locations>" + "".join(f'<atsc name="l{i}" flags="1"><transponder frequency="{57000000 + i}" modulation="6" /></atsc>'
		for i in range(n)) + "</locations>"
	old.write_text(lists(8))
	new.write_text(lists(8))
	assert previous(new).returncode == 0 and previous(new, old).returncode == 0
	new.write_text(lists(5))
	r = previous(new, old)
	assert r.returncode == 1 and "3 of the 8 lists on the box are missing" in r.stdout
	assert previous(new, old, "--force").returncode == 0
	new.write_text(lists(8).replace('"6"', '"5"'))  # the same lists, all with another modulation
	r = previous(new, old)
	assert r.returncode == 1 and "8 of the 8 transponders with other values" in r.stdout
	new.write_text(lists(0))
	assert previous(new).returncode == 1
	new.write_text(lists(2).replace('"6"', '"x"'))
	assert previous(new).returncode == 1
