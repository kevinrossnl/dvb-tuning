"""VDR export (dvbgen/formats/vdr.py, scripts/results/export_format.py vdr, docs/data/formats/vdr.md).

The golden files in tests/data/vdr/expected/ are the export of the enigma2 lists next to them. After an intended change
of the format, write them again with
	python3 scripts/results/export_format.py vdr tests/data/vdr/satellites.xml tests/data/vdr/expected \
		--provenance tests/data/vdr/satellites-provenance.json --cables tests/data/vdr/cables.xml \
		--terrestrial tests/data/vdr/terrestrial.xml
and check the difference line by line against docs/data/formats/vdr.md.
"""
import json
import subprocess
import sys
from pathlib import Path

from dvbgen.formats import networkxml, registry, satxml, vdr
from dvbgen.model import CableTransponder, Network, Satellite, TerrestrialTransponder, Transponder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "vdr"
EXPECTED = DATA / "expected"

# cDvbTransponderParameters::ToString of VDR 2.6 (dvbdevice.c), written out here independently of the module: per key
# the sources it is written for and the delivery systems ("*" all, "1" first, "2" second generation); 999 is not
# written. Polarization first, for satellite channels.
TOSTRING = [("B", "T", "*"), ("C", "CST", "*"), ("D", "T", "*"), ("G", "T", "*"), ("I", "CST", "*"), ("M", "CST", "*"),
	("N", "S", "2"), ("O", "S", "2"), ("P", "ST", "2"), ("Q", "T", "2"), ("S", "ST", "*"), ("T", "T", "*"),
	("X", "T", "2"), ("Y", "T", "*")]
# What VDR keeps for a key that is not in the field (cDvbTransponderParameters::Parse), as written by ToString
DEFAULTS = {"B": 999, "C": 999, "D": 999, "G": 999, "I": 999, "M": 999, "N": 999, "O": 0, "P": 0, "Q": 0, "S": 0,
	"T": 999, "X": 0, "Y": 999}


def vdr_tostring(parameters, source):
	"""The parameter field as VDR writes it back after reading it."""
	values, _ = vdr.parse_parameters(parameters)
	letter = source[0]
	system = "2" if values.get("S") == 1 else "1"
	out = next((k for k in values if k in "HVLR"), "") if letter == "S" else ""
	for key, sources, systems in TOSTRING:
		if letter in sources and (systems == "*" or systems == system):
			value = values.get(key, DEFAULTS[key])
			if value != 999:
				out += f"{key}{value}"
	return out


def export_fixtures():
	lists = {"satellite": satxml.read(str(DATA / "satellites.xml")), "cable": networkxml.read(str(DATA / "cables.xml"), "cable"),
		"terrestrial": networkxml.read(str(DATA / "terrestrial.xml"), "terrestrial")}
	files, licence, left = registry.export(registry.get("vdr"), lists, json.loads((DATA / "satellites-provenance.json").read_text()))
	return files, {"licence": licence, **left}


def lines(text):
	return [line.split(":") for line in text.splitlines() if not line.startswith(":")]


def test_golden_files():
	files, left_out = export_fixtures()
	expected = {str(p.relative_to(EXPECTED)).replace("\\", "/"): p.read_text(encoding="utf-8")
		for p in EXPECTED.rglob("*") if p.is_file()}
	assert sorted(files) == sorted(expected)
	for name, text in files.items():
		assert text == expected[name], name
	assert left_out == {"licence": 1, "scrambled": 3, "annex C": 1}


def test_every_file_is_valid_and_written_as_vdr_writes_it():
	files, _ = export_fixtures()
	for name, text in files.items():
		if name == "README.md":
			continue
		assert vdr.validate(text, vdr.SOURCE_LETTER[name.split("/")[0]], name) == []
		assert text.startswith(":") and text.endswith("\n")
		for f in lines(text):
			assert len(f) == 13
			assert vdr_tostring(f[2], f[3]) == f[2] or f[2] == "M999", (name, f[2])


def test_satellite_values():
	files, _ = export_fixtures()
	astra = {f[1]: f for f in lines(files["dvb-s/Astra-1N-1P-19.2E.conf"])}
	assert astra["10729"][2:5] == ["VC34M5O0P0S1", "S19.2E", "23500"]
	assert astra["10743"][2] == "HM2S0"  # DVB-S, modulation auto: QPSK
	assert astra["12600"][2] == "LC67M5O0P3S1" and astra["12600"][0].startswith("12600 L 27500 stream 3;")
	assert "11330" not in astra and "11390" not in astra and "12536" not in astra  # PLS: VDR can not tune them
	assert [f[9] for f in lines(files["dvb-s/Astra-1N-1P-19.2E.conf"])] == ["1", "1", "1", "4", "1"]  # 1 + the stream
	assert all(f[10:] == ["0", "0", "0"] for f in astra.values())
	assert "dvb-s/NSS-10-C-band-37.5W.conf" not in files  # its only transponder: a restricted source
	assert files["dvb-s/Hispasat-30W-5-30W-6-30.0W.conf"].splitlines()[1].split(":")[3] == "S30.0W"


def test_cable_and_terrestrial_values():
	files, _ = export_fixtures()
	ziggo = lines(files["dvb-c/nl-Ziggo.conf"])
	assert [(f[1], f[2], f[3], f[4]) for f in ziggo] == [("156000", "M256", "C", "6900"), ("164000", "C0M64", "C", "6900"),
		("172000", "C34M128", "C", "6875")]
	assert lines(files["dvb-c/auto-CableBruteforce_Kurz.conf"])[0][2] == "M999"  # never an empty field
	assert not any("333000" in t for t in files.values())  # annex C
	wh = lines(files["dvb-t/uk-Winter_Hill.conf"])
	assert [f[2] for f in wh] == ["B8C23G32M64S0T8Y0", "B8C23G128M256P0Q0S1T32X0", "B8C34D67M16P2Q0S1X0"]
	assert wh[2][1] == "474167" and wh[2][4] == "0"  # kHz, rounded; DVB-T has no symbol rate
	both = lines(files["dvb-t/auto-Europe_Ch_21_48_474_690_MHz.conf"])
	assert [f[2] for f in both] == ["B8S0", "B8P0Q0S1X0"] and [f[9] for f in both] == ["1", "257"]  # T or T2: two lines
	nl = {f[0].split(";")[0]: f[2] for f in lines(files["dvb-t/nl-Nederland.conf"])}
	assert nl["174.928 MHz T"] == "B1712S0" and nl["602 MHz T"] == "B10S0" and nl["226.5 MHz T"] == "B7C78M2S0"


def test_every_enigma2_value_has_a_vdr_value():
	for table, key in ((vdr.SAT_FEC, "C"), (vdr.SAT_MODULATION, "M"), (vdr.CABLE_FEC, "C"), (vdr.CABLE_MODULATION, "M"),
			(vdr.T_BANDWIDTH, "B"), (vdr.T_FEC, "C"), (vdr.T_CONSTELLATION, "M"), (vdr.T_MODE, "T"), (vdr.T_GUARD, "G"),
			(vdr.T_HIERARCHY, "Y")):
		assert set(table.values()) <= vdr.VALUES[key], key
	for fec in vdr.SAT_FEC:
		for modulation in vdr.SAT_MODULATION:
			for system in (0, 1):
				for pol in range(4):
					tp = Transponder(11000000, pol, 27500000, fec, system, modulation, is_id=5)
					p = vdr.sat_parameters(tp)
					assert vdr_tostring(p, "S19.2E") == p
	for hp in vdr.T_FEC:
		for guard in vdr.T_GUARD:
			for mode in vdr.T_MODE:
				tp = TerrestrialTransponder(474000000, 0, 2, hp, hp, guard, mode, 0, 2, 1, 3)
				for system in (0, 1):
					p = vdr.terrestrial_parameters(tp, system)
					assert vdr_tostring(p, "T") == p


def test_frequency_units():
	cable = Network("DE-x", "X", "DEU", 9, [CableTransponder(1002000, 6900000, 5), CableTransponder(999999, 6900000, 5)])
	text = "\n".join(vdr.network_lines(cable, "cable")[0]) + "\n"
	assert [f[1] for f in lines(text)] == ["1002000000", "999999"]  # from 1 GHz on in Hz, VDR reads it right
	assert vdr._hz(1002000000) == 1002000000 and vdr._hz(999999) == 999999000 and vdr._hz(1002000) == 1002000
	assert vdr.validate(text, "C") == []
	assert "1.002 MHz" not in text
	sat = Satellite(192, "19.2E Test", 1, [Transponder(10743500, 0, 22000500, 3, 0, 1)])
	text, _ = vdr.satellite_file(sat)
	assert lines(text)[0][1:5] == ["10744", "HC34M2S0", "S19.2E", "22001"]  # MHz and kS/s, rounded


def test_transponder_line_ids():
	"""The SID of a transponder line comes from the stream, so one transponder has one channel ID in every file (VDR keeps
	one line when files are put together) and two signals on one frequency have two; one MHz after rounding: + 1000."""
	assert (vdr.seed_sid(), vdr.seed_sid(3), vdr.seed_sid(0, True), vdr.seed_sid(2, True)) == (1, 4, 257, 259)
	sat = Satellite(192, "19.2E Test", 1, [Transponder(10743000, 0, 22000000, 3, 0, 1),
		Transponder(10743400, 0, 22000000, 3, 0, 1), Transponder(11000000, 1, 27500000, 3, 1, 2, is_id=0),
		Transponder(11000000, 1, 27500000, 3, 1, 2, is_id=7)])
	text, _ = vdr.satellite_file(sat)
	assert [f[9] for f in lines(text)] == ["1", "1001", "1", "8"] and vdr.validate(text, "S") == []
	ter = Network("NL-x", "X", "NLD", 5, [TerrestrialTransponder(474000000, 0, 2, system=1, plp_id=0),
		TerrestrialTransponder(474000000, 0, 2, system=1, plp_id=1)])
	region = Network("NL-y", "Y", "NLD", 5, ter.transponders[:1])
	both = "\n".join(vdr.network_lines(ter, "terrestrial")[0] + vdr.network_lines(region, "terrestrial")[0]) + "\n"
	assert [f[9] for f in lines(both)] == ["257", "258", "257"]
	assert [p.split(": ", 1)[1] for p in vdr.validate(both, "T")] == ["the channel ID of line 1 (VDR keeps only the first)"]


def test_names():
	assert vdr.name_text("A: B, C; D\x07E", "x") == "A| B. C. D E"
	assert vdr.name_text("  ", "fallback") == "fallback"
	assert vdr.channel_line("N", "", 474000, "B8S0", "T", 0, 3) == "N:474000:B8S0:T:0:0:0:0:0:3:0:0:0"
	assert vdr.channel_line("", "P", 474000, "B8S0", "T", 0, 3).startswith("Service 3;P:")


def test_validate_finds_what_vdr_refuses():
	good = "Ch;Prov:11494:HC23M5O0P0S1:S19.2E:22000:0:0:0:0:1:0:0:0\n"
	assert vdr.validate(good, "S") == []
	cases = {
		"# comment\n" + good: "fields",  # VDR reads channels.conf without comments
		good.replace("HC23", "C23H"): "starts with one polarization",
		good.replace("HC23M5O0P0S1", "HC23M5O0P0S1Z1"): "unknown parameter key",
		good.replace("M5", "M3"): "invalid value 3",
		good.replace("O0P0S1", "S1"): "DVB-S2 without O and P",
		good.replace("HC23M5O0P0S1", "HM5C23O0P0S1"): "VDR's order",
		good.replace(":1:0:0:0\n", ":0:0:0:0\n"): "SID 0",
		good.replace(":1:0:0:0\n", ":1:0:0:2\n"): "RID 2",
		good + good: "channel ID of line 1",
		good.replace(":11494:", ":1494:"): "outside 2000-22200",
		good.replace("HC23M5O0P0S1", ""): "empty parameter field",
		good.replace("S19.2E", "S19.2X"): "source",
		good.replace(":22000:", ":22k:"): "not a whole number",
		good.rstrip("\n"): "no new line",
		good.replace("Ch;Prov", ";Prov"): "no name",
		good + "\n": "empty line",
	}
	for text, problem in cases.items():
		found = vdr.validate(text, "S")
		assert any(problem in p for p in found), (text, found)
	assert any("polarization for source C" in p for p in vdr.validate("X:346000:HM256:C:6900:0:0:0:0:1:0:0:0\n", "C"))
	assert any("source S19.2E in a file of source C" in p for p in vdr.validate(good, "C"))
	# two transponders with one MHz and polarization: the same ID with NID/TID 0, also when the SID is the same
	dup = good + good.replace("HC23", "HC34")
	assert any("channel ID" in p for p in vdr.validate(dup, "S"))
	second = good.replace("HC23", "HC34").replace(":1:0:0:0\n", ":2:0:0:0\n")
	assert vdr.validate(good + second, "S") == []  # another SID: another ID (the numbering of the transponder lines)


def services(delivery, group, transponders):
	return {"format": "dvb-tuning-services", "version": 1, "delivery": delivery, "group": group, "generated": "2026-12-19",
		"summary": {}, "transponders": transponders}


def test_service_channels():
	sat = services("satellite", "19.2E", [
		{"tsid": 1050, "onid": 1, "frequency": 10729000, "polarization": "V", "symbol_rate": 23500000, "fec": "3/4",
			"system": "DVB-S2", "modulation": "8PSK", "services": [
				{"sid": 11400, "name": "La 1: UHD", "provider": "SES", "type": 31},
				{"sid": 11401, "name": "Data", "provider": "SES", "type": 12},  # not a type VDR adds
				{"sid": 0, "name": "No SID", "provider": "SES", "type": 1},
				{"sid": 11402, "name": "Radio, one", "provider": "", "type": 2},
				{"sid": 11402, "name": "Twice", "provider": "", "type": 2}]},
		{"tsid": 1, "onid": 1, "frequency": 11330000, "polarization": "H", "symbol_rate": 9140000, "fec": "3/4",
			"system": "DVB-S2", "modulation": "8PSK", "pls_mode": 1, "pls_code": 174526,
			"services": [{"sid": 5, "name": "Scrambled", "provider": "x", "type": 1}]}])
	text = vdr.service_channels(sat)
	assert text.splitlines() == [":19.2E",
		"La 1| UHD;SES:10729:VC34M5O0P0S1:S19.2E:23500:0:0:0:0:11400:1:1050:0",
		"Radio. one:10729:VC34M5O0P0S1:S19.2E:23500:0:0:0:0:11402:1:1050:0"]
	assert vdr.validate(text, "S") == []
	cable = services("cable", "NL-ziggo", [{"frequency": 474000, "symbol_rate": 6900000, "modulation": 5, "fec_inner": 0,
		"inversion": 2, "system": 0, "tsid": 7, "onid": 41, "services": [{"sid": 101, "name": "NPO 1", "provider": "Ziggo",
		"type": 0x19}]}, {"frequency": 333000, "symbol_rate": 5274000, "modulation": 5, "fec_inner": 0, "inversion": 2,
		"system": 1, "services": [{"sid": 1, "name": "Annex C", "type": 1}]}])
	assert vdr.service_channels(cable).splitlines() == [":NL-ziggo", "NPO 1;Ziggo:474000:M256:C:6900:0:0:0:0:101:41:7:0"]
	ter = services("terrestrial", "NL-digitenne", [{"centre_frequency": 506000000, "bandwidth": 0, "constellation": 2,
		"code_rate_hp": 5, "code_rate_lp": 5, "guard_interval": 4, "transmission_mode": 2, "hierarchy_information": 4,
		"inversion": 2, "system": -1, "plp_id": 0, "services": [{"sid": 1, "name": "A", "type": 1}]}])
	text = vdr.service_channels(ter)
	assert text.splitlines() == [":NL-digitenne", "A:506000:B8M64S0:T:0:0:0:0:0:1:0:0:0"]  # T or T2: one ID, the first
	assert vdr.validate(text, "T") == []


def test_export_script_and_check(tmp_path):
	out = tmp_path / "vdr"
	result = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "vdr", str(DATA / "satellites.xml"),
		str(out), "--provenance", str(DATA / "satellites-provenance.json"), "--cables", str(DATA / "cables.xml"),
		"--terrestrial", str(DATA / "terrestrial.xml")], capture_output=True, text=True)
	assert result.returncode == 0, result.stderr
	assert "3 files to" in result.stdout and "left out: 1 annex C, 1 licence, 3 scrambled" in result.stdout
	check = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "--check", "vdr", str(out)],
		capture_output=True, text=True)
	assert check.returncode == 0 and "in the format" in check.stdout
	(out / "dvb-s" / "Astra-1N-1P-19.2E.conf").write_text("# not for VDR\n")
	(out / "stray.txt").write_text("x")
	check = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "--check", "vdr", str(out)],
		capture_output=True, text=True)
	assert check.returncode == 1 and "stray.txt: not a file of the VDR folder" in check.stderr


def test_archive_is_reproducible(tmp_path):
	import tarfile
	files, _ = export_fixtures()
	sums = []
	for n in ("a", "b"):
		d = tmp_path / n
		registry.write_files(registry.get("vdr"), str(d), files)
		sums.append((Path(vdr.archive(str(d)))).read_bytes())
	assert sums[0] == sums[1]
	with tarfile.open(tmp_path / "a" / vdr.ARCHIVE) as tar:
		names = tar.getnames()
	assert names[0] == "vdr/README.md" and "vdr/dvb-s/Astra-1N-1P-19.2E.conf" in names
	assert vdr.validate_folder(str(tmp_path / "a")) == (len(files) - 1, [])
