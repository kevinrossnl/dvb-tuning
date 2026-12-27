"""dvbv5 export (dvbgen/formats/dvbv5.py, scripts/results/export_format.py dvbv5)."""
import json
import re
import subprocess
import sys
from pathlib import Path

from dvbgen.formats import dvbv5, registry, satxml
from dvbgen.model import Satellite, Transponder

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_compare import ct_inputs, run, sample_satellites, workdir  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def blocks(text):
	out = []
	for block in text.strip().split("\n\n"):
		lines = [line for line in block.splitlines() if not line.startswith("#")]
		if not lines:
			continue
		assert lines[0] == "[CHANNEL]"
		out.append(dict(line.strip().split(" = ", 1) for line in lines[1:]))
	return out


def test_channel_fields():
	s2 = Transponder(11229000, 1, 22000000, fec_inner=2, system=1, modulation=2, is_id=4, pls_mode=1, pls_code=8,
		t2mi_plp_id=0, t2mi_pid=4096)
	assert blocks(dvbv5.channel(s2)) == [{"DELIVERY_SYSTEM": "DVBS2", "FREQUENCY": "11229000", "POLARIZATION": "VERTICAL",
		"SYMBOL_RATE": "22000000", "INNER_FEC": "2/3", "MODULATION": "PSK/8", "INVERSION": "AUTO", "STREAM_ID": "4",
		"PLS_CODE": "8", "PLS_MODE": "1"}]  # PLS as TVHeadend reads it; the T2MI values have no field
	s1 = Transponder(10714000, 0, 27500000, fec_inner=0, system=0, modulation=1)
	b = blocks(dvbv5.channel(s1))[0]
	assert b["DELIVERY_SYSTEM"] == "DVBS" and b["INNER_FEC"] == "AUTO" and b["MODULATION"] == "QPSK" and "STREAM_ID" not in b
	assert blocks(dvbv5.channel(Transponder(12000000, 3, 30000000, system=1, modulation=0)))[0]["POLARIZATION"] == "RIGHT"
	assert "MODULATION" not in blocks(dvbv5.channel(Transponder(12000000, 2, 30000000, system=1, modulation=0)))[0]
	assert "APSK/32" in dvbv5.channel(Transponder(12000000, 2, 30000000, system=1, modulation=5))


def test_file_names():
	tp = Transponder(11229000, 0, 22000000)
	c = Transponder(3700000, 0, 30000000)
	assert dvbv5.file_name(Satellite(192, "19.2E Astra 1KR/1L/1M/1N", 1, [tp])) == "Astra-1KR-1L-1M-1N-19.2E"
	assert dvbv5.file_name(Satellite(-376, "37.5W C-band NSS 10", 1, [c])) == "NSS-10-C-band-37.5W"
	assert dvbv5.file_name(Satellite(-1031, "102.9W Ka-band T12 & SES 18", 1, [Transponder(19700000, 0, 1)])) == "T12-SES-18-Ka-band-102.9W"
	assert dvbv5.file_name(Satellite(48, "Astra 4A", 1, [tp])) == "Astra-4A-4.8E"  # no position in the name
	files = dvbv5.export([Satellite(192, "19.2E Astra", 1, [tp]), Satellite(193, "19.2E Astra", 1, [tp])])
	assert len(files) == 2  # two entries never share a file


def test_restricted_list_only_transponders_are_left_out():
	a, b = Transponder(11229000, 0, 22000000), Transponder(11240000, 0, 22000000)
	prov = [{"position": 192, "transponder": a.label(), "sources": ["settings-openpli-community"]},
		{"position": 192, "transponder": b.label(), "sources": ["openpli", "settings-openpli-community"]}]
	files, left_out, _ = registry.export(registry.get("dvbv5"), {"satellite": [Satellite(192, "19.2E Astra", 1, [a, b])]}, prov)
	assert left_out == 1 and [x["FREQUENCY"] for x in blocks(files["dvb-s/Astra-19.2E"])] == ["11240000"]
	files, left_out, _ = registry.export(registry.get("dvbv5"), {"satellite": [Satellite(192, "19.2E Astra", 1, [a])]}, prov)
	assert list(files) == ["README.md"] and left_out == 1  # nothing left: no file


def test_command_and_compare(tmp_path):
	work = workdir(tmp_path)
	sample_satellites(work)
	report = run(work)
	out = work / "out" / "dvbv5"
	names = sorted(p.name for p in (out / "dvb-s").iterdir())
	sats = satxml.read(str(work / "out" / "satellites.xml"))
	assert len(names) == len(sats) and "Astra-1N-1P-19.2E" in names
	total = sum(len(blocks((out / "dvb-s" / n).read_text())) for n in names)
	assert total == sum(len(s.transponders) for s in sats)
	assert "PLS" in (out / "README.md").read_text() and "HansSettings" in (out / "README.md").read_text()
	assert "- dvbv5 export: " in report and str(work) not in report
	prov = json.loads((work / "out" / "satellites-provenance.json").read_text())
	assert prov  # the export read it
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "dvbv5"], capture_output=True, text=True)
	assert r.returncode == 2


def test_workflow_replaces_the_folder():
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert 'PUBLISH_REPLACE="formats ' in text
	assert "scripts/results/export_format.py --check-all out/formats" in text


# --- cables.xml / terrestrial.xml: dvb-c/ and dvb-t/ ---------------------------------------------------------------------

from dataclasses import replace  # noqa: E402
import shutil  # noqa: E402

from dvbgen.formats import networkxml  # noqa: E402
from dvbgen.model import CableTransponder, Network, TerrestrialTransponder, cable_fec  # noqa: E402
from dvbgen.sources import dtv_scan_tables  # noqa: E402

CABLES = [
	Network("DE-kabelmusterstadt", "Kabel Musterstadt", "DEU", 9, [
		CableTransponder(306000, 6900000, modulation=5),
		CableTransponder(314000, 6900000, modulation=3, fec_inner=3, inversion=0),
		CableTransponder(322000, 6875000, modulation=0, fec_inner=9, inversion=1, system=1),
		CableTransponder(858000, 6952000, modulation=4, fec_inner=10)]),
	Network("AT-beispielnetz", "Österreich: Beispielnetz Süd", "AUT", 9, [CableTransponder(130000, 6900000, modulation=1)]),
	Network("XX-cablebruteforce", "CableBruteforce", "", 9, [CableTransponder(113000, 6900000, modulation=2),
		CableTransponder(73000, 6900000, modulation=6)]),  # below 100 MHz; 6: QAM_AUTO of the Linux DVB API
	Network("DE-leer", "Leer", "DEU", 9, []),  # no transponders: no file
]
TERRESTRIAL = [
	Network("GB-winterhill", "Winter Hill (Europe DVB-T/T2)", "GBR", 5, [
		TerrestrialTransponder(474000000, bandwidth=0, constellation=2, code_rate_hp=1, guard_interval=0,
			transmission_mode=1, hierarchy_information=0, system=0),
		TerrestrialTransponder(490000000, bandwidth=0, constellation=4, code_rate_hp=1, code_rate_lp=2,
			guard_interval=6, transmission_mode=6, system=1, plp_id=1),
		TerrestrialTransponder(506000000)]),  # every value auto, DVB-T or T2
	Network("FR-exempleville", "Exempleville", "FRA", 5, [
		TerrestrialTransponder(177500000, bandwidth=1, constellation=0, code_rate_hp=4, code_rate_lp=3, guard_interval=7,
			transmission_mode=3, hierarchy_information=3, inversion=0, system=1),
		TerrestrialTransponder(562000000, bandwidth=5, constellation=1, guard_interval=5, transmission_mode=4,
			hierarchy_information=1, inversion=1, system=0, plp_id=3)]),
]


def keyed(networks):
	"""The networks with the key dvbgen/formats/networkxml.py gives them when it reads cables.xml / terrestrial.xml."""
	from dvbgen.countries import alpha2
	from dvbgen.networks import network_key
	return [replace(n, key=network_key(alpha2(n.countrycode), n.name)) for n in networks]


def as_read(delivery, tp):
	"""What a transponder is after the round trip: a cable FEC none or 9 (tuxbox auto) is auto, as model.cable_fec reads
	it; enigma2's "DVB-T or T2" (system -1, no value in the format) is a DVBT and a DVBT2 line. -> list."""
	if delivery == "cable":  # modulation 6 (QAM_AUTO of the Linux DVB API, in some lists): QAM/AUTO, read as auto
		return [replace(tp, fec_inner=cable_fec(tp.fec_inner), modulation=tp.modulation if 0 <= tp.modulation <= 5 else 0)]
	return [replace(tp, system=0), replace(tp, system=1)] if tp.system == -1 else [tp]


def read_back(files, delivery):
	out = {}
	for name, text in files.items():
		obs = dtv_scan_tables.parse_network_file(text, name, "dtv-scan-tables", delivery)
		assert obs, name
		out[name] = (obs[0].network, [o.transponder for o in obs])
	return out


def test_network_file_names():
	assert dvbv5.network_file_name(CABLES[0]) == "de-Kabel_Musterstadt"
	assert dvbv5.network_file_name(CABLES[1]) == "at-Beispielnetz_Sud"  # country name and accents gone
	assert dvbv5.network_file_name(CABLES[2]) == "auto-CableBruteforce"
	assert dvbv5.network_file_name(TERRESTRIAL[0]) == "uk-Winter_Hill"  # system note gone, "uk" as dtv-scan-tables
	assert dvbv5.network_file_name(Network("DE-x", "Deutschland", "DEU")) == "de-Deutschland"  # only the country: kept
	assert dvbv5.network_file_name(Network("RU-x", "Москва", "RUS")) == "ru-x"  # nothing in ASCII: the key
	odd = Network("NL-x", "a/../b <c> \"d\" e:f\\g", "NLD")
	assert re.fullmatch(r"[a-z]+-[A-Za-z0-9_-]+", dvbv5.network_file_name(odd))
	files = dvbv5.export_networks([Network("DE-a", "Kabel A", "DEU", 9, [CableTransponder(306000, 6900000)]),
		Network("DE-b", "kabel a", "DEU", 9, [CableTransponder(314000, 6900000)])], "cable")
	assert list(files) == ["de-Kabel_A", "de-kabel_a-2"]  # never one file for two networks, not even without case


def test_cable_channel_fields():
	assert blocks(dvbv5.cable_channel(CABLES[0].transponders[1])) == [{"DELIVERY_SYSTEM": "DVBC/ANNEX_A",
		"FREQUENCY": "314000000", "SYMBOL_RATE": "6900000", "INNER_FEC": "3/4", "MODULATION": "QAM/64", "INVERSION": "OFF"}]
	b = blocks(dvbv5.cable_channel(CABLES[0].transponders[2]))[0]
	assert b["DELIVERY_SYSTEM"] == "DVBC/ANNEX_C" and b["MODULATION"] == "QAM/AUTO" and b["INVERSION"] == "ON"
	assert blocks(dvbv5.cable_channel(CABLES[0].transponders[0]))[0]["INNER_FEC"] == "AUTO"
	low = blocks(dvbv5.cable_channel(CABLES[2].transponders[1]))[0]
	assert low["FREQUENCY"] == "73000000" and low["MODULATION"] == "QAM/AUTO"


def test_terrestrial_channel_fields():
	t2 = blocks(dvbv5.terrestrial_channel(TERRESTRIAL[0].transponders[1]))[0]
	assert t2 == {"DELIVERY_SYSTEM": "DVBT2", "FREQUENCY": "490000000", "BANDWIDTH_HZ": "8000000", "CODE_RATE_HP": "2/3",
		"CODE_RATE_LP": "3/4", "MODULATION": "QAM/256", "TRANSMISSION_MODE": "32K", "GUARD_INTERVAL": "19/128",
		"HIERARCHY": "AUTO", "INVERSION": "AUTO", "STREAM_ID": "1"}
	auto, second = blocks(dvbv5.terrestrial_channel(TERRESTRIAL[0].transponders[2]))
	assert second == {**auto, "DELIVERY_SYSTEM": "DVBT2"}  # DVB-T or T2: a line for each, no STREAM_ID (the PLP is not known)
	assert auto == {"DELIVERY_SYSTEM": "DVBT", "FREQUENCY": "506000000", "CODE_RATE_HP": "AUTO", "CODE_RATE_LP": "AUTO",
		"MODULATION": "QAM/AUTO", "TRANSMISSION_MODE": "AUTO", "GUARD_INTERVAL": "AUTO", "HIERARCHY": "AUTO",
		"INVERSION": "AUTO"}  # BANDWIDTH_HZ is a number in libdvbv5: left out for auto; no STREAM_ID for DVB-T
	t = blocks(dvbv5.terrestrial_channel(TERRESTRIAL[0].transponders[0]))[0]
	assert t["HIERARCHY"] == "NONE" and t["GUARD_INTERVAL"] == "1/32" and t["TRANSMISSION_MODE"] == "8K"


def test_dvb_t_or_t2_is_a_line_for_each_system_with_the_values_it_has():
	both = TerrestrialTransponder(474000000, bandwidth=0, constellation=4, code_rate_hp=1, guard_interval=5, transmission_mode=6, plp_id=2)
	t, t2 = blocks(dvbv5.terrestrial_channel(both))
	assert (t["DELIVERY_SYSTEM"], t2["DELIVERY_SYSTEM"]) == ("DVBT", "DVBT2")
	assert (t["MODULATION"], t["TRANSMISSION_MODE"], t["GUARD_INTERVAL"]) == ("QAM/AUTO", "AUTO", "AUTO")  # DVB-T has no such values
	assert (t2["MODULATION"], t2["TRANSMISSION_MODE"], t2["GUARD_INTERVAL"]) == ("QAM/256", "32K", "1/128")
	assert t["CODE_RATE_HP"] == t2["CODE_RATE_HP"] == "2/3" and "STREAM_ID" not in t and t2["STREAM_ID"] == "2"
	narrow = blocks(dvbv5.terrestrial_channel(TerrestrialTransponder(177500000, bandwidth=5)))
	assert [b["DELIVERY_SYSTEM"] for b in narrow] == ["DVBT2"]  # 1.7 MHz: only DVB-T2 has it
	files = dvbv5.export_networks([Network("DK-x", "X", "DNK", 5, [both, both])], "terrestrial")
	assert len(blocks(files["dk-X"])) == 2  # the same block once
	assert dvbv5.validate(files["dk-X"], "dvb-t", "dvb-t/dk-X") == []


def test_network_files_read_back_as_the_same_transponders():
	for delivery, networks in (("cable", CABLES), ("terrestrial", TERRESTRIAL)):
		networks = keyed(networks)
		files = dvbv5.export_networks(networks, delivery)
		assert all(t.startswith("# ") for t in files.values())  # the network name as a comment line
		back = read_back(files, delivery)
		with_lines = [n for n in networks if n.transponders]
		assert len(back) == len(with_lines)
		for net, (key, tps) in zip(with_lines, back.values()):
			assert tps == [t for tp in net.transponders for t in as_read(delivery, tp)]
			assert key == net.key  # the same network key from the file name


def test_command_writes_dvb_c_and_dvb_t(tmp_path):
	sat = tmp_path / "satellites.xml"
	sat.write_text(satxml.format([Satellite(192, "19.2E Astra", 1, [Transponder(11229000, 0, 22000000)])]))
	(tmp_path / "cables.xml").write_text(networkxml.format_cables(CABLES))
	(tmp_path / "terrestrial.xml").write_text(networkxml.format_terrestrial(TERRESTRIAL))
	out = tmp_path / "dvbv5"
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "dvbv5", str(sat), str(out), "--cables",
		str(tmp_path / "cables.xml"), "--terrestrial", str(tmp_path / "terrestrial.xml")], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert "3 files to" in r.stdout and "2 files to" in r.stdout
	assert sorted(p.name for p in (out / "dvb-c").iterdir()) == ["at-Beispielnetz_Sud", "auto-CableBruteforce", "de-Kabel_Musterstadt"]
	assert sorted(p.name for p in (out / "dvb-t").iterdir()) == ["fr-Exempleville", "uk-Winter_Hill"]
	back = dtv_scan_tables.cable_observations(str(tmp_path / "dvbv5"), "x")  # the reader of the source, on the folder
	assert sorted(o.transponder.frequency for o in back) == [73000, 113000, 130000, 306000, 314000, 322000, 858000]
	assert len(dtv_scan_tables.terrestrial_observations(str(tmp_path / "dvbv5"), "x")) == 6  # 5 lines, one of them DVB-T or T2
	readme = (out / "README.md").read_text()
	assert "dvb-c/" in readme and "dvb-t/" in readme and "cables.xml" in readme and "terrestrial.xml" in readme
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "dvbv5", str(sat), str(tmp_path / "only-s")],
		capture_output=True, text=True)
	assert r.returncode == 0 and not (tmp_path / "only-s" / "dvb-c").exists() and not (tmp_path / "only-s" / "dvb-t").exists()


def test_compare_writes_dvb_c_and_dvb_t(tmp_path):
	work = workdir(tmp_path)
	report = run(work)
	assert not (work / "out" / "dvbv5" / "dvb-c").exists()  # no cables.xml in this run: no folder
	assert "formats/dvbv5/dvb-s" in report and "formats/dvbv5/dvb-c" not in report
	ct_inputs(work)
	report = run(work)
	out = work / "out"
	for delivery, folder, xml in (("cable", "dvb-c", "cables.xml"), ("terrestrial", "dvb-t", "terrestrial.xml")):
		nets = networkxml.read(str(out / xml), delivery)
		names = sorted(p.name for p in (out / "dvbv5" / folder).iterdir())
		assert len(names) == len([n for n in nets if n.transponders]) >= 1
		read = (dtv_scan_tables.cable_observations if delivery == "cable" else dtv_scan_tables.terrestrial_observations)(
			str(out / "dvbv5"), "x")
		assert sorted((o.transponder.frequency for o in read)) == sorted(
			t.frequency for n in nets for tp in n.transponders for t in as_read(delivery, tp))
	assert sorted(p.name for p in (out / "dvbv5" / "dvb-t").iterdir()) == ["uk-winterhill"]  # after the stable ID of the region (dvbgen/region_ids.py)
	assert "files to out/dvbv5/dvb-c" not in report and "files to formats/dvbv5/dvb-c" in report  # the published path


# --- mapping per delivery system, the format check, golden files, the archive ----------------------------------------

import gzip  # noqa: E402
import io  # noqa: E402
import tarfile  # noqa: E402

import pytest  # noqa: E402

GOLDEN = ROOT / "tests" / "data" / "dvbv5-golden"
GOLDEN_SATELLITES = [
	Satellite(192, "19.2E Astra 1KR/1L/1M/1N", 1, [
		Transponder(10714000, 0, 22000000, fec_inner=4, system=0, modulation=1),  # DVB-S
		Transponder(11229000, 1, 22000000, fec_inner=2, system=1, modulation=2),  # DVB-S2 8PSK
		Transponder(12000000, 0, 27500000, fec_inner=0, system=1, modulation=0)]),  # every value auto
	Satellite(50, "5.0E SES 5 & Astra 4A", 1, [
		Transponder(11765000, 1, 30000000, fec_inner=9, system=1, modulation=4, is_id=171, pls_mode=1, pls_code=262140),
		Transponder(11766000, 2, 30000000, fec_inner=8, system=1, modulation=5, is_id=0),  # multistream, ISI 0, no PLS
		Transponder(3700000, 3, 30000000, fec_inner=1, system=1, modulation=1, t2mi_plp_id=0, t2mi_pid=4096)]),
]


def golden_files():
	files = {f"dvb-s/{n}": t for n, t in dvbv5.export(GOLDEN_SATELLITES).items()}
	files.update({f"dvb-c/{n}": t for n, t in dvbv5.export_networks(keyed(CABLES), "cable").items()})
	files.update({f"dvb-t/{n}": t for n, t in dvbv5.export_networks(keyed(TERRESTRIAL), "terrestrial").items()})
	return files


def test_golden_files():
	"""The whole output for fixed lists, byte for byte (tests/data/dvbv5-golden; to renew after a meant change:
	DVBV5_GOLDEN=write pytest tests/formats/test_dvbv5.py -k golden)."""
	import os
	files = golden_files()
	if os.environ.get("DVBV5_GOLDEN") == "write":
		for rel, text in files.items():
			(GOLDEN / rel).parent.mkdir(parents=True, exist_ok=True)
			(GOLDEN / rel).write_text(text)
	present = sorted(str(p.relative_to(GOLDEN)) for p in GOLDEN.rglob("*") if p.is_file())
	assert present == sorted(files)
	for rel, text in files.items():
		assert (GOLDEN / rel).read_text() == text, rel


def test_mapping_per_delivery_system():
	s = {b["FREQUENCY"]: b for b in blocks(dvbv5.export(GOLDEN_SATELLITES)["Astra-1KR-1L-1M-1N-19.2E"])}
	assert s["10714000"] == {"DELIVERY_SYSTEM": "DVBS", "FREQUENCY": "10714000", "POLARIZATION": "HORIZONTAL",
		"SYMBOL_RATE": "22000000", "INNER_FEC": "5/6", "MODULATION": "QPSK", "INVERSION": "AUTO"}
	assert s["11229000"]["DELIVERY_SYSTEM"] == "DVBS2" and s["11229000"]["MODULATION"] == "PSK/8"
	assert s["12000000"]["INNER_FEC"] == "AUTO" and "MODULATION" not in s["12000000"]  # auto: AUTO, or left out
	ms = {b["FREQUENCY"]: b for b in blocks(dvbv5.export(GOLDEN_SATELLITES)["SES-5-Astra-4A-5.0E"])}
	assert ms["11765000"]["STREAM_ID"] == "171" and ms["11765000"]["PLS_CODE"] == "262140" and ms["11765000"]["PLS_MODE"] == "1"
	assert ms["11765000"]["INNER_FEC"] == "9/10" and ms["11765000"]["MODULATION"] == "APSK/16"
	assert ms["11766000"]["STREAM_ID"] == "0" and "PLS_CODE" not in ms["11766000"] and ms["11766000"]["POLARIZATION"] == "LEFT"
	assert set(ms["3700000"]) == {"DELIVERY_SYSTEM", "FREQUENCY", "POLARIZATION", "SYMBOL_RATE", "INNER_FEC", "MODULATION",
		"INVERSION"}  # T2MI: no field in the format
	# no scrambling: gold 0 and root 1 write nothing; a root code that is no default (not normalised) keeps its mode
	assert dvbv5.pls_lines(1, 0) == [] and dvbv5.pls_lines(0, 1) == [] and dvbv5.pls_lines(None, None) == []
	assert dvbv5.pls_lines(0, 8) == ["\tPLS_CODE = 8", "\tPLS_MODE = 0"]
	t2 = dvbv5.terrestrial_channel(TerrestrialTransponder(474000000, bandwidth=0, system=1, plp_id=0))
	assert blocks(t2)[0]["STREAM_ID"] == "0"  # DVB-T2 always names its PLP, also 0
	t = dvbv5.terrestrial_channel(TerrestrialTransponder(474000000, system=0, plp_id=0))
	assert "STREAM_ID" not in blocks(t)[0]
	c = blocks(dvbv5.cable_channel(CableTransponder(474000, 6875000, modulation=3)))[0]
	assert c == {"DELIVERY_SYSTEM": "DVBC/ANNEX_A", "FREQUENCY": "474000000", "SYMBOL_RATE": "6875000",
		"INNER_FEC": "AUTO", "MODULATION": "QAM/64", "INVERSION": "AUTO"}


def test_every_file_passes_the_format_check():
	for rel, text in golden_files().items():
		folder, name = rel.split("/")
		assert dvbv5.validate(text, folder, rel) == [], rel
		assert text.startswith("# ") and text.endswith("\n")  # the name as a comment line


@pytest.mark.parametrize("text,folder,problem", [
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBS2\n\tFREQUENCY = 11229000\n\tPOLARIZATION = V\n\tSYMBOL_RATE = 22000000\n",
		"dvb-s", "POLARIZATION = V"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBS2\n\tFREQUENCY = 11229\n\tPOLARIZATION = VERTICAL\n\tSYMBOL_RATE = 22000000\n",
		"dvb-s", "FREQUENCY = 11229:"),  # MHz instead of kHz
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBC/ANNEX_A\n\tFREQUENCY = 474000\n\tSYMBOL_RATE = 6900000\n", "dvb-c",
		"FREQUENCY = 474000:"),  # kHz instead of Hz
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n\tMODULATION = QAM256\n", "dvb-t", "MODULATION = QAM256"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n\tBANDWIDTH_HZ = 8\n", "dvb-t", "BANDWIDTH_HZ = 8"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT2\n\tFREQUENCY = 474000000\n\tSTREAM_ID = 256\n", "dvb-t", "STREAM_ID = 256"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBS\n\tFREQUENCY = 11229000\n\tPOLARIZATION = VERTICAL\n\tSYMBOL_RATE = 22000000\n"
		"\tSTREAM_ID = 1\n", "dvb-s", "STREAM_ID is not a key of DVBS"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n", "dvb-c", "does not belong in dvb-c/"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n\tFREQUENCY = 482000000\n", "dvb-t", "FREQUENCY twice"),
	("[CHANNEL]\n DELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n", "dvb-t", "not a [CHANNEL] heading"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBC/ANNEX_A\n\tSYMBOL_RATE = 6900000\n", "dvb-c", "FREQUENCY missing"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBS2\n\tFREQUENCY = 11229000\n\tPOLARIZATION = VERTICAL\n\tSYMBOL_RATE = 22000000\n"
		"\tPLS_CODE = 8\n", "dvb-s", "PLS_CODE and PLS_MODE go together"),
	("# only a comment\n", "dvb-t", "no [CHANNEL] block"),
	("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000", "dvb-t", "no new line at the end"),
	("# Télé\n[Télé]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n", "dvb-t", "not ASCII outside"),
], ids=lambda v: str(v)[:24])
def test_format_check_finds_problems(text, folder, problem):
	problems = dvbv5.validate(text, folder, "x")
	assert any(problem in p for p in problems), problems


def test_format_check_of_a_folder_and_the_command(tmp_path):
	for rel, text in golden_files().items():
		(tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
		(tmp_path / rel).write_text(text)
	assert dvbv5.validate_folder(str(tmp_path)) == (len(golden_files()), [])
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "--check", "dvbv5", str(tmp_path)],
		capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	(tmp_path / "dvb-t" / "uk-Bad name").write_text("[CHANNEL]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n")
	(tmp_path / "stray.txt").write_text("x")
	count, problems = dvbv5.validate_folder(str(tmp_path))
	assert any("file name" in p for p in problems) and any("stray.txt" in p for p in problems)
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "export_format.py"), "--check", "dvbv5", str(tmp_path)],
		capture_output=True, text=True)
	assert r.returncode == 1 and "stray.txt" in r.stderr


def test_libdvbv5_reads_the_files(tmp_path):
	"""The files read by libdvbv5 itself (dvb-format-convert of v4l-utils, package dvb-tools), when it is installed:
	every [CHANNEL] block becomes one entry, with the same frequencies. Skipped without it (the format check above
	checks the same tables)."""
	tool = shutil.which("dvb-format-convert")
	if not tool:
		pytest.skip("dvb-format-convert (v4l-utils) is not installed")
	for rel, text in golden_files().items():
		src = tmp_path / rel.replace("/", "_")
		src.write_text(text)
		dst = tmp_path / (src.name + ".out")
		r = subprocess.run([tool, "-I", "DVBV5", "-O", "DVBV5", str(src), str(dst)], capture_output=True, text=True)
		assert r.returncode == 0 and dst.exists(), (rel, r.stdout, r.stderr)
		got = re.findall(r"^\tFREQUENCY = (\d+)$", dst.read_text(), re.M)
		assert got == re.findall(r"^\tFREQUENCY = (\d+)$", text, re.M), rel


def test_the_readme_says_vdr_needs_a_scan_before_the_conversion(tmp_path):
	"""dvb-format-convert -O VDR skips every entry without a channel name, and these files have none: converting them
	directly gives an empty channels.conf. The README tells to scan first (when the tool is installed: checked)."""
	assert "dvbv5-scan -o channels.conf" in dvbv5.README and "-I DVBV5 -O VDR channels.conf" in dvbv5.README
	assert "-O VDR dvb-" not in dvbv5.README
	tool = shutil.which("dvb-format-convert")
	if not tool:
		pytest.skip("dvb-format-convert (v4l-utils) is not installed")
	rel, text = next((r, t) for r, t in golden_files().items() if r.startswith("dvb-c/"))
	src, dst = tmp_path / "in", tmp_path / "vdr.conf"
	src.write_text(text)
	subprocess.run([tool, "-I", "DVBV5", "-O", "VDR", str(src), str(dst)], capture_output=True, text=True)
	assert not dst.exists() or dst.read_text().strip() == "", rel


def test_archive_is_the_same_for_the_same_files(tmp_path):
	import os
	import time
	for rel, text in golden_files().items():
		(tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
		(tmp_path / rel).write_text(text)
	(tmp_path / "README.md").write_text(dvbv5.README)
	first = (tmp_path / dvbv5.ARCHIVE)
	dvbv5.archive(str(tmp_path))
	data = first.read_bytes()
	for p in tmp_path.rglob("*"):
		os.utime(p, (time.time() + 99, time.time() + 99))
	dvbv5.archive(str(tmp_path))
	assert first.read_bytes() == data  # no date or owner of this machine in it
	with tarfile.open(fileobj=io.BytesIO(gzip.decompress(data))) as tar:
		names = tar.getnames()
		assert names[0] == "dvbv5/README.md" and dvbv5.ARCHIVE not in " ".join(names)
		assert sorted(names[1:]) == sorted("dvbv5/" + r for r in golden_files())
		member = tar.extractfile("dvbv5/dvb-t/uk-Winter_Hill").read().decode()
		assert member == golden_files()["dvb-t/uk-Winter_Hill"]
