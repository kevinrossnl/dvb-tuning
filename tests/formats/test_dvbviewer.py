"""DVBViewer/TransEdit export (dvbgen/formats/dvbviewer.py, scripts/results/export_format.py dvbviewer,
docs/data/formats/dvbviewer.md).

tests/data/dvbviewer/expected/*.ini are written by hand from the documented format, for the lists in tests/data/vdr/;
README.md there is the README of the module.
"""
import configparser
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import provenance
from dvbgen.formats import dvbviewer, registry, satxml
from dvbgen.model import FEC, MODULATIONS, SYSTEMS, Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
LISTS = ROOT / "tests" / "data" / "vdr"
EXPECTED = ROOT / "tests" / "data" / "dvbviewer" / "expected"
SCRIPT = ROOT / "scripts" / "results" / "export_format.py"

# An independent reading of the format: a line is MHz, polarization, kS/s, the digits of the FEC, system, modulation.
READ_FEC = {"Auto": "auto", "12": "1/2", "23": "2/3", "34": "3/4", "56": "5/6", "78": "7/8", "89": "8/9", "35": "3/5",
	"45": "4/5", "91": "9/10", "67": "6/7"}
READ_SYSTEM = {"DVB-S": "DVB-S", "S2": "DVB-S2"}


def read_ini(text):
	"""-> (position in tenths, west negative; name; [(MHz, polarization, kS/s, FEC, system, modulation)])."""
	parser = configparser.RawConfigParser(delimiters=("=",))
	parser.read_string(text)
	raw = int(parser["SATTYPE"]["1"])
	dvb = parser["DVB"]
	lines = [dvb[str(n)].split(",") for n in range(1, int(dvb["0"]) + 1)]
	assert len(dvb) == len(lines) + 1
	return raw - 3600 if raw > 1800 else raw, parser["SATTYPE"]["2"], [(int(f), pol, int(sr), READ_FEC[fec],
		READ_SYSTEM[system], modulation) for f, pol, sr, fec, system, modulation in lines]


def one(tp, position=192, name="19.2E Test"):
	files, left = dvbviewer.export([Satellite(position, name, 1, [tp])])
	return {n: t for n, t in files.items() if n != "README.md"}, left


def test_the_command_writes_the_golden_files(tmp_path):
	out = tmp_path / "dvbviewer"
	r = subprocess.run([sys.executable, str(SCRIPT), "dvbviewer", str(LISTS / "satellites.xml"), str(out), "--provenance",
		str(LISTS / "satellites-provenance.json"), "--cables", str(LISTS / "cables.xml"), "--terrestrial",
		str(LISTS / "terrestrial.xml")], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert r.stdout == f"2 files to {out}; left out: 1 licence, 1 multistream, 3 scrambled\n"
	assert sorted(p.name for p in out.iterdir()) == sorted(p.name for p in EXPECTED.iterdir())
	for p in EXPECTED.iterdir():
		assert (out / p.name).read_bytes() == p.read_bytes(), p.name


def test_every_transponder_reads_back():
	sats = satxml.read(str(LISTS / "satellites.xml"))
	files, _, _ = registry.export(registry.get("dvbviewer"), {"satellite": sats},
		provenance=provenance.read(str(LISTS / "satellites-provenance.json")))
	position, name, lines = read_ini(files["0192.ini"])
	assert position == 192 and name.startswith("19.2E Astra 1N/1P")
	fec = {v: k for k, v in FEC.items()}
	names = {v: k for k, v in MODULATIONS.items()}
	want = []
	for tp in (tp for s in sats if s.position == 192 for tp in s.transponders):
		if tp.pls_code or tp.is_id is not None:
			continue
		modulation = names[tp.modulation] if tp.modulation in (1, 2, 4, 5) else ("AUTO" if tp.system else "QPSK")
		want.append((tp.frequency // 1000, "HVLR"[tp.polarization], tp.symbol_rate // 1000, fec[tp.fec_inner],
			"DVB-S2" if tp.system else "DVB-S", modulation))
	assert lines == want


@pytest.mark.parametrize("position,name,number", [(192, "19.2E X", "0192"), (-8, "0.8W X", "3592"), (0, "0.0E X", "0000"),
	(1800, "180.0E X", "1800"), (-1799, "179.9W X", "1801"), (-300, "30.0W X", "3300")])
def test_the_position_as_the_author_of_transedit_gives_it(position, name, number):
	files, _ = one(Transponder(11000000, 0, 22000000, 3, 0, 1), position, name)
	assert list(files) == [number + ".ini"] and f"\r\n1={number}\r\n" in files[number + ".ini"]


def test_the_bands_of_a_position_share_a_file():
	ku = Satellite(48, "4.8E Ku-band Astra 4A & SES 5", 1, [Transponder(11727000, 0, 27500000, 5, 0, 1)])
	c = Satellite(49, "4.8E C-band Astra 4A & SES 5", 1, [Transponder(3700500, 2, 2099600, 1, 1, 1)])
	files, _ = dvbviewer.export([ku, c])
	assert sorted(files) == ["0048.ini", "README.md"]
	position, name, lines = read_ini(files["0048.ini"])
	assert (position, name) == (48, "4.8E Astra 4A & SES 5")
	assert lines == [(3701, "L", 2100, "1/2", "DVB-S2", "QPSK"), (11727, "H", 27500, "7/8", "DVB-S", "QPSK")]


def test_what_the_format_has_no_field_for_is_left_out_and_counted():
	for values, reason in (({"is_id": 0}, "multistream"), ({"is_id": 5}, "multistream"),
			({"pls_mode": 1, "pls_code": 8, "is_id": 5}, "scrambled")):
		assert one(Transponder(11000000, 0, 22000000, 3, 1, 2, **values)) == ({}, {reason: 1})
	files, left = one(Transponder(11000000, 0, 22000000, 3, 1, 2, t2mi_plp_id=0, t2mi_pid=4096))
	assert len(files) == 1 and left == {}  # the outer stream, as in the dvbv5 and VDR files
	assert one(Transponder(11000000, 0, 22000000, 3, 0, 2)) == ({}, {"modulation": 1})  # 8PSK does not exist in DVB-S


def test_a_line_that_is_the_same_after_rounding_is_written_once():
	sat = Satellite(192, "19.2E Test", 1, [Transponder(11000000, 0, 22000000), Transponder(11000400, 0, 22000000)])
	files, left = dvbviewer.export([sat])
	assert len(read_ini(files["0192.ini"])[2]) == 1 and left == {"duplicate": 1}


def test_every_value_is_accepted_by_the_check():
	for system in SYSTEMS.values():
		for fec in FEC.values():
			for modulation in MODULATIONS.values():
				for name, text in one(Transponder(11000000, 3, 22000000, fec, system, modulation))[0].items():
					assert dvbviewer.validate(text, name) == []


@pytest.mark.parametrize("old,new,problem", [
	("0=1", "0=2", "0=2, but the file has 1 transponders"),
	("1=11000,", "2=11000,", "line 6: number 2, expected 1"),
	(",34,", ",3/4,", "line 6: FEC '3/4'"),
	(",H,", ",X,", "line 6: polarization 'X'"),
	("QPSK", "8PSK", "line 6: 8PSK does not exist in DVB-S"),
	("DVB-S,", "DVB-T,", "line 6: system 'DVB-T'"),
	("11000", "11000000", "line 6: frequency 11000000"),
	(",22000,", ",0,", "line 6: symbol rate 0"),
	("1=0192", "1=0193", "position 0193 in a file named 0192.ini"),
	("Test", "T\u00e9st", "not ASCII"),
	("[DVB]", "[X]", "[DVB]"),
	("\r\n", "\n", "line ends"),
	("22000,34,DVB-S,QPSK", "22000,34", "line 6: 4 fields"),
])
def test_the_check_finds_what_is_wrong(old, new, problem):
	files, _ = one(Transponder(11000000, 0, 22000000, 3, 0, 1))
	text = files["0192.ini"]
	assert dvbviewer.validate(text, "0192.ini") == []
	assert problem in "\n".join(dvbviewer.validate(text.replace(old, new), "0192.ini"))


def test_folder_and_archive(tmp_path):
	import shutil
	import tarfile
	folder = tmp_path / "dvbviewer"
	shutil.copytree(EXPECTED, folder)
	first = Path(dvbviewer.archive(str(folder))).read_bytes()
	assert Path(dvbviewer.archive(str(folder))).read_bytes() == first
	with tarfile.open(folder / "dvbviewer.tar.gz") as tar:
		assert tar.getnames() == ["dvbviewer/0192.ini", "dvbviewer/3300.ini", "dvbviewer/README.md"]
		assert {m.mtime for m in tar} == {0}
	assert dvbviewer.validate_folder(str(folder)) == (2, [])
	(folder / "Astra.ini").write_text("x")
	(folder / "stray.txt").write_text("x")
	assert dvbviewer.validate_folder(str(folder)) == (2, ["Astra.ini: not a file of the DVBViewer folder",
		"stray.txt: not a file of the DVBViewer folder"])


def test_readme_and_docs():
	assert (EXPECTED / "README.md").read_text(encoding="utf-8") == dvbviewer.README
	doc = (ROOT / "docs" / "data" / "formats" / "dvbviewer.md").read_text(encoding="utf-8")
	for word in ("multistream", "GPL-2.0-or-later", "Not certain"):
		assert word.lower() in doc.lower() and word.lower() in (doc + dvbviewer.README).lower()
