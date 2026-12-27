"""Neutrino export (dvbgen/formats/neutrino.py, scripts/results/export_format.py neutrino, docs/data/formats/neutrino.md).

The golden files in tests/data/neutrino/expected/ are the export of the enigma2 lists next to them. After an intended
change of the format, write them again with
	python3 scripts/results/export_format.py neutrino tests/data/neutrino/satellites.xml tests/data/neutrino/expected \
		--provenance tests/data/neutrino/satellites-provenance.json --cables tests/data/neutrino/cables.xml \
		--terrestrial tests/data/neutrino/terrestrial.xml
and check the difference line by line against docs/data/formats/neutrino.md.
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from dvbgen.formats import networkxml, neutrino, registry, satxml
from dvbgen.formats.enigma2 import root2gold
from dvbgen.model import CableTransponder, Network, Satellite, TerrestrialTransponder, Transponder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "neutrino"
EXPECTED = DATA / "expected"

# The enums of the Linux DVB API (include/uapi/linux/dvb/frontend.h), written out here independently of the module:
# Neutrino puts the cable and terrestrial values into the DTV_* properties as they are.
LINUX_FEC = {0: "NONE", 1: "1/2", 2: "2/3", 3: "3/4", 4: "4/5", 5: "5/6", 6: "6/7", 7: "7/8", 8: "8/9", 9: "AUTO",
	10: "3/5", 11: "9/10"}
LINUX_MODULATION = {0: "QPSK", 1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256", 6: "AUTO"}
LINUX_BANDWIDTH = {0: 8000000, 1: 7000000, 2: 6000000, 3: "AUTO", 4: 5000000, 5: 10000000, 6: 1712000}
# enigma2 (lib/dvb/frontendparms.h)
E2_CABLE_FEC = {0: "AUTO", 1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10",
	10: "6/7", 15: "NONE"}
E2_CABLE_MODULATION = {0: "AUTO", 1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"}
E2_T_FEC = {0: "1/2", 1: "2/3", 2: "3/4", 3: "5/6", 4: "7/8", 5: "AUTO", 6: "6/7", 7: "8/9"}
E2_T_CONSTELLATION = {0: "QPSK", 1: "QAM16", 2: "QAM64", 3: "AUTO", 4: "QAM256"}
E2_BANDWIDTH = {0: 8000000, 1: 7000000, 2: 6000000, 3: "AUTO", 4: 5000000, 5: 1712000, 6: 10000000}


def export_fixtures():
	lists = {"satellite": satxml.read(str(DATA / "satellites.xml")), "cable": networkxml.read(str(DATA / "cables.xml"), "cable"),
		"terrestrial": networkxml.read(str(DATA / "terrestrial.xml"), "terrestrial")}
	return registry.export(registry.get("neutrino"), lists, json.loads((DATA / "satellites-provenance.json").read_text()),
		"File created on Friday, 18th of December 2026 12:00:00 [UTC]")[:2]


def transponders(text):
	return [dict(t.attrib) for t in ET.fromstring(text.encode()).iter("transponder")]


def test_golden_files():
	files, left_out = export_fixtures()
	expected = {str(p.relative_to(EXPECTED)): p.read_text(encoding="utf-8") for p in EXPECTED.rglob("*") if p.is_file()}
	assert sorted(files) == sorted(expected)
	for name, text in files.items():
		assert text == expected[name], name
	assert left_out == 1


def test_every_file_is_well_formed_and_names_are_unique():
	files, _ = export_fixtures()
	roots = {"satellites.xml": ("satellites", "sat"), "cables.xml": ("cables", "cable")}
	shared = set()
	for name in ("satellites.xml", "cables.xml"):
		root = ET.fromstring(files[name].encode())
		assert root.tag == roots[name][0]
		names = [e.get("name") for e in root.findall(roots[name][1])]
		assert len(set(names)) == len(names) and not shared & set(names)
		shared |= set(names)
	positions = [int(e.get("position")) for e in ET.fromstring(files["satellites.xml"].encode()).findall("sat")]
	assert len(set(positions)) == len(positions)  # Neutrino keeps the transponders per position
	for name in (n for n in files if n.startswith("terrestrial/")):
		root = ET.fromstring(files[name].encode())
		assert root.tag == "locations"
		names = [e.get("name") for e in root.findall("terrestrial")]
		assert len(set(names)) == len(names) and not shared & set(names)
		assert len(names) <= neutrino.MAX_TERRESTRIAL
	assert "Ziggo (2)" in files["terrestrial/nl.xml"]  # the cable provider has the name


def test_satellite_values():
	tp = Transponder(11360000, 1, 7200000, fec_inner=9, system=1, modulation=3)  # QAM16: 8APSK in Neutrino
	assert transponders(f"<x>{neutrino.sat_transponder(tp)}</x>") == [{"frequency": "11360000", "symbol_rate": "7200000",
		"polarization": "1", "fec_inner": "9", "system": "1", "modulation": "0"}]
	root = Transponder(11390000, 1, 7200000, system=1, modulation=4, is_id=0, pls_mode=0, pls_code=8)
	a = transponders(f"<x>{neutrino.sat_transponder(root)}</x>")[0]
	assert "is_id" not in a and (a["pls_mode"], a["pls_code"]) == ("1", str(root2gold(8)))
	assert "pls_mode" not in neutrino.sat_transponder(Transponder(1, 0, 1, pls_mode=0, pls_code=1))  # root 1 = gold 0
	assert "pls_mode" not in neutrino.sat_transponder(Transponder(1, 0, 1, pls_mode=1, pls_code=0))
	t2mi = Transponder(12600000, 2, 27500000, system=1, modulation=2, is_id=3, t2mi_plp_id=0, t2mi_pid=4096)
	assert transponders(f"<x>{neutrino.sat_transponder(t2mi)}</x>")[0]["is_id"] == "3"
	assert "t2mi" not in neutrino.sat_transponder(t2mi)
	for e2, value in ((0, "0"), (1, "1"), (2, "2"), (4, "4"), (5, "5")):
		assert f'modulation="{value}"' in neutrino.sat_transponder(Transponder(1, 0, 1, modulation=e2))


def test_two_entries_of_one_position_are_one():
	text = neutrino.satellites_xml([Satellite(192, "19.2E Astra", 1, [Transponder(11240000, 0, 22000000)]),
		Satellite(192, "19.2E Astra", 1, [Transponder(12000000, 1, 27500000)])])
	assert text.count("<sat ") == 1 and [t["frequency"] for t in transponders(text)] == ["11240000", "12000000"]
	assert "<sat " not in neutrino.satellites_xml([Satellite(192, "x", 1, [])])


def test_cable_values_follow_the_linux_enums():
	for fec, name in E2_CABLE_FEC.items():
		for mod, mname in E2_CABLE_MODULATION.items():
			a = transponders(f"<x>{neutrino.cable_transponder(CableTransponder(346000, 6900000, mod, fec))}</x>")[0]
			assert LINUX_FEC[int(a["fec_inner"])] == name and LINUX_MODULATION[int(a["modulation"])] == mname
			assert a["frequency"] == "346000" and a["symbol_rate"] == "6900000" and a["system"] == "0"
	assert 'modulation="6"' in neutrino.cable_transponder(CableTransponder(1, 1, modulation=6))  # unknown: auto
	assert 'system="0"' in neutrino.cable_transponder(CableTransponder(1, 1, system=1))  # annex C: DVB-C


def test_terrestrial_values_follow_the_linux_enums():
	for bw, hz in E2_BANDWIDTH.items():
		for con, cname in E2_T_CONSTELLATION.items():
			for fec, fname in E2_T_FEC.items():
				tp = TerrestrialTransponder(474166667, bandwidth=bw, constellation=con, code_rate_hp=fec, code_rate_lp=fec,
					system=0)
				(a,) = transponders(f"<x>{''.join(neutrino.terrestrial_transponders(tp))}</x>")
				assert LINUX_BANDWIDTH[int(a["bandwidth"])] == hz and LINUX_MODULATION[int(a["constellation"])] == cname
				assert LINUX_FEC[int(a["code_rate_HP"])] == fname == LINUX_FEC[int(a["code_rate_LP"])]
				assert a["frequency"] == "474167" and a["system"] == "0" and "plp_id" not in a
	t2 = transponders("<x>" + "".join(neutrino.terrestrial_transponders(TerrestrialTransponder(490000000, system=1,
		plp_id=2, guard_interval=6, transmission_mode=6, hierarchy_information=0))) + "</x>")
	assert t2 == [{"frequency": "490000", "bandwidth": "3", "constellation": "6", "transmission_mode": "6",
		"code_rate_HP": "9", "code_rate_LP": "9", "guard_interval": "6", "hierarchy": "0", "system": "1", "plp_id": "2"}]
	both = transponders("<x>" + "".join(neutrino.terrestrial_transponders(TerrestrialTransponder(506000000))) + "</x>")
	assert [(t["system"], t.get("plp_id")) for t in both] == [("0", None), ("1", "0")]


def test_large_lists_are_split_below_neutrinos_limits():
	terr = [Network(f"SE-r{i}", f"Region {i}", "SWE", 5, [TerrestrialTransponder(474000000, system=1)]) for i in range(304)]
	terr += [Network("GB-x", "X", "GBR", 5, [TerrestrialTransponder(474000000)]), Network("GB-y", "Y", "GBR", 5, [])]
	files = neutrino.terrestrial_files(terr)
	assert sorted(files) == ["terrestrial/gb.xml", "terrestrial/se-1.xml", "terrestrial/se-2.xml"]
	counts = [files[f"terrestrial/se-{i}.xml"].count("<terrestrial ") for i in (1, 2)]
	assert counts == [152, 152] and "Part 2 of 2" in files["terrestrial/se-2.xml"]
	cables = [Network(f"DE-k{i}", f"Kabel {i % 300}", "DEU", 9, [CableTransponder(346000, 6900000)]) for i in range(600)]
	files = neutrino.cables_files(cables)
	assert sorted(files) == ["cables-1.xml", "cables-2.xml", "cables-3.xml"]
	names = [e.get("name") for f in files.values() for e in ET.fromstring(f.encode()).findall("cable")]
	assert all(f.count("<cable ") <= neutrino.MAX_CABLE for f in files.values())
	assert len(names) == 600 == len(set(names)) and "Kabel 0 (2)" in names
	assert neutrino.MAX_TERRESTRIAL == 239 and neutrino.MAX_CABLE == 255
	assert neutrino.parts(list(range(5)), 239) == [list(range(5))]


def test_cables_per_country_hold_the_whole_list():
	files, _ = export_fixtures()
	per_country = [n for n in files if n.startswith("cables/")]
	assert per_country == ["cables/be.xml", "cables/generic.xml", "cables/jp.xml", "cables/nl.xml"]
	assert sorted(t for n in per_country for t in files[n].splitlines() if "<cable " in t or "<transponder" in t) == \
		sorted(t for t in files["cables.xml"].splitlines() if "<cable " in t or "<transponder" in t)


def test_command(tmp_path):
	out = tmp_path / "out"
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "neutrino", str(DATA / "satellites.xml"), str(out),
		"--provenance", str(DATA / "satellites-provenance.json"), "--cables", str(DATA / "cables.xml"),
		"--terrestrial", str(DATA / "terrestrial.xml")], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert "1 transponders left out (licence)" in r.stdout and "terrestrial: 3 files" in r.stdout
	for p in EXPECTED.rglob("*"):
		if p.is_file():
			assert (out / p.relative_to(EXPECTED)).read_text(encoding="utf-8") == p.read_text(encoding="utf-8")
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "neutrino"], capture_output=True, text=True)
	assert r.returncode == 2


def test_docs_describe_every_attribute():
	doc = (ROOT / "docs" / "data" / "formats" / "neutrino.md").read_text()
	files, _ = export_fixtures()
	attrs = {k for name, text in files.items() if name.endswith(".xml") for t in transponders(text) for k in t}
	for a in attrs | {"position", "flags", "name"}:
		assert f"`{a}`" in doc, a
	assert "getservices.cpp" in doc and "0xE11" in doc


def test_validate_folder(tmp_path):
	assert neutrino.validate_folder(str(EXPECTED)) == (9, [])
	import shutil
	d = tmp_path / "n"
	shutil.copytree(EXPECTED, d)
	sat = (d / "satellites.xml").read_text()
	(d / "satellites.xml").write_text(sat.replace('modulation="4"', 'modulation="3"', 1)
		.replace('position="-300"', 'position="192"'))
	(d / "cables.xml").write_text((d / "cables.xml").read_text().replace('frequency="156000"', 'frequency="156000000"'))
	(d / "terrestrial" / "gb.xml").write_text((d / "terrestrial" / "gb.xml").read_text()
		.replace('name="Winter Hill (Europe DVB-T/T2)"', 'name="Ziggo"').replace(' plp_id="0"', ""))
	(d / "terrestrial" / "uk.txt").write_text("x")
	(d / "stray.xml").write_text("x")
	(d / "cables" / "nl-1.xml").write_text("x")
	(d / "cables" / "be.xml").write_text((d / "cables" / "be.xml").read_text().replace('system="0"', 'system="1"'))
	count, problems = neutrino.validate_folder(str(d))
	text = "\n".join(problems)
	for part in ("modulation='3'", "position 192 twice", "frequency='156000000'", "the name 'Ziggo' is used twice",
			"plp_id on DVB-T2 lines only", "terrestrial/uk.txt", "stray.xml: not a file",
			"cables/nl-1.xml: not a", "cables/be.xml: Telenet: system='1'"):
		assert part in text, part
	many = "".join(f'<terrestrial name="R{i}" flags="5"><transponder frequency="474000" bandwidth="0" constellation="6" '
		'transmission_mode="2" code_rate_HP="9" code_rate_LP="9" guard_interval="4" hierarchy="4" system="0" />'
		"</terrestrial>" for i in range(240))
	assert "240 entries" in "\n".join(neutrino.validate(f"<locations>{many}</locations>", "terrestrial", "x.xml")[0])


def test_archive_is_the_same_for_the_same_files(tmp_path):
	import shutil
	import tarfile
	a, b = tmp_path / "a", tmp_path / "b"
	shutil.copytree(EXPECTED, a)
	shutil.copytree(EXPECTED, b)
	assert Path(neutrino.archive(str(a))).read_bytes() == Path(neutrino.archive(str(b))).read_bytes()
	with tarfile.open(a / neutrino.ARCHIVE) as tar:
		assert tar.getnames() == ["neutrino/README.md", "neutrino/cables/be.xml", "neutrino/cables/generic.xml",
			"neutrino/cables/jp.xml", "neutrino/cables/nl.xml", "neutrino/cables.xml", "neutrino/satellites.xml",
			"neutrino/terrestrial/gb.xml", "neutrino/terrestrial/generic.xml", "neutrino/terrestrial/nl.xml"]
	assert neutrino.validate_folder(str(a)) == (9, [])  # the archive belongs in the folder


def test_check_command(tmp_path):
	script = str(ROOT / "scripts" / "results" / "export_format.py")
	r = subprocess.run([sys.executable, script, "--check", "neutrino", str(EXPECTED)], capture_output=True, text=True)
	assert r.returncode == 0 and "in the format" in r.stdout
	(tmp_path / "x").mkdir()
	r = subprocess.run([sys.executable, script, "--check", "neutrino", str(tmp_path / "x")], capture_output=True, text=True)
	assert r.returncode == 1 and "satellites.xml: missing" in r.stderr


def test_compare_writes_the_neutrino_folder(tmp_path):
	from test_compare import run, sample_satellites, workdir  # tests/results/ (tests/conftest.py)
	work = workdir(tmp_path)
	sample_satellites(work)
	report = run(work)
	out = work / "out" / "neutrino"
	count, problems = neutrino.validate_folder(str(out))
	assert count >= 1 and problems == []
	sats = satxml.read(str(work / "out" / "satellites.xml"))
	assert ET.fromstring((out / "satellites.xml").read_bytes()).findall("sat") and len(sats) >= 1
	assert "- Neutrino export: formats/neutrino/satellites.xml" in report
	assert str(work) not in report
