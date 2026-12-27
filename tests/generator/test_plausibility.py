"""Physical plausibility of the lines of the output (dvbgen/plausibility.py), warnings in the report only."""
import os
import subprocess
import sys
from pathlib import Path

from dvbgen import plausibility as p
from dvbgen.model import CABLE, FEC, MODULATIONS, TERRESTRIAL, CableTransponder, Network, Satellite, TerrestrialTransponder, Transponder

ROOT = Path(__file__).resolve().parents[2]


def sat(*tps, position=192):
	return Satellite(position, "19.2E Astra", transponders=list(tps))


def tp(freq=11229000, sr=22000000, system=0, mod="QPSK", fec="3/4", pol=0, **kw):
	return Transponder(freq, pol, sr, FEC[fec], system, MODULATIONS[mod], **kw)


def checks(findings):
	return [f.check for f in findings]


def test_dvb_s_has_qpsk_and_five_code_rates_only():
	assert checks(p.satellites([sat(tp(fec="7/8"), tp(11300000, fec="auto"))])) == []
	assert checks(p.satellites([sat(tp(fec="8/9"))])) == ["dvb-s"]  # 38.2E 10794 in the report of 18-12-2026
	assert checks(p.satellites([sat(tp(mod="8PSK"))])) == ["dvb-s"]


def test_dvb_s2_code_rate_per_modulation():
	good = [tp(system=1, mod="8PSK", fec="3/5"), tp(11300000, system=1, mod="QPSK", fec="9/10"),
		tp(11400000, system=1, mod="16APSK", fec="2/3"), tp(11500000, system=1, mod="32APSK", fec="3/4"),
		tp(11600000, system=1, mod="8PSK", fec="auto"), tp(11700000, system=1, mod="auto", fec="1/2")]
	assert checks(p.satellites([sat(*good)])) == []
	assert checks(p.satellites([sat(tp(system=1, mod="8PSK", fec="4/5"))])) == ["dvb-s2"]  # 120.1E 4000
	assert checks(p.satellites([sat(tp(system=1, mod="8PSK", fec="1/2"))])) == ["dvb-s2"]  # 40.5W 11480
	assert checks(p.satellites([sat(tp(system=1, mod="16APSK", fec="3/5"))])) == ["dvb-s2"]  # 75.1E 3871
	assert checks(p.satellites([sat(tp(system=1, mod="QPSK", fec="6/7"))])) == ["dvb-s2"]


def test_bandwidth_band_and_overlap():
	assert checks(p.satellites([sat(tp(3871000, sr=51430000, system=1, mod="8PSK", fec="2/3"))])) == []  # 61.7 MHz
	assert checks(p.satellites([sat(tp(3871000, sr=61000000, system=1, mod="8PSK", fec="2/3"))])) == ["bandwidth"]
	assert checks(p.satellites([sat(tp(13553000))])) == ["band"]  # 7.2W 13553
	old_new = [tp(12666000, sr=27500000, pol=1), tp(12673000, sr=27500000, pol=1)]  # 13.0E 12666/12673 V
	found = p.satellites([sat(*old_new, position=130)])
	assert checks(found) == ["overlap"] and "12666" in found[0].line and "12673" in found[0].line
	other_pol = [tp(12666000, sr=27500000, pol=0), tp(12673000, sr=27500000, pol=1)]
	neighbours = [tp(11720000, sr=27500000), tp(11758000, sr=27500000)]
	streams = [tp(11720000, sr=27500000, system=1, is_id=1), tp(11720000, sr=27500000, system=1, is_id=2)]
	assert checks(p.satellites([sat(*other_pol), sat(*neighbours, position=282), sat(*streams, position=100)])) == []
	dvb_s = [tp(is_id=1), tp(pls_mode=1, pls_code=5), tp(is_id=-1)]  # only DVB-S2 has streams and scrambling
	assert "dvb-s" in checks(p.satellites([sat(dvb_s[0])])) and "dvb-s" in checks(p.satellites([sat(dvb_s[1])]))
	assert checks(p.satellites([sat(dvb_s[2])])) == []


def test_cable_width_and_spacing():
	net = Network("DE-x", "Kabel X", transponders=[CableTransponder(306000, 6900000), CableTransponder(314000, 6900000)])
	assert p.networks([net], CABLE) == []
	wide = Network("DE-y", "Kabel Y", transponders=[CableTransponder(306000, 7100000), CableTransponder(310000, 6900000)])
	assert sorted(checks(p.networks([wide], CABLE))) == ["cable-spacing", "cable-width"]


def test_terrestrial_raster_of_the_european_plan():
	def t(hz):
		return TerrestrialTransponder(hz)
	good = Network("NL-x", "NL", transponders=[t(474000000), t(698166000), t(177500000), t(178000000), t(68000000)])
	assert p.networks([good], TERRESTRIAL) == []
	bad = Network("DE-x", "DE", transponders=[t(476000000), t(690500000)])
	assert checks(p.networks([bad], TERRESTRIAL)) == ["raster", "raster"]
	other_plans = [Network("AU-x", "Australia", transponders=[t(529500000)]), Network("BR-x", "Brazil", transponders=[t(473142857)])]
	assert p.networks(other_plans, TERRESTRIAL) == []


def test_the_report_section_and_the_scripts(tmp_path):
	text = "\n".join(p.markdown(p.satellites([sat(tp(fec="8/9"))]), "satellites.xml"))
	assert text.startswith("## Plausibility: satellites.xml (1)") and "| DVB-S with a modulation" in text and "warnings only" in text
	assert "None." in "\n".join(p.markdown([], "cables.xml"))
	# the output checks append the section to the report and still pass (warnings only)
	xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="19.2E Astra" flags="1" position="192">\n'
		'\t\t<transponder frequency="10794000" symbol_rate="22000000" polarization="0" fec_inner="6" system="0" modulation="1" />\n'
		'\t</sat>\n</satellites>\n')
	(tmp_path / "satellites.xml").write_text(xml)
	(tmp_path / "README.md").write_text("# R\n")
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "satellites" / "check_output.py"), str(tmp_path / "satellites.xml"),
		"--report", str(tmp_path / "README.md")], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout + r.stderr
	assert "## Plausibility: satellites.xml (1)" in (tmp_path / "README.md").read_text()
	assert "1 plausibility warnings" in r.stdout


# values that can not exist are errors that stop the publication (the output checks
# exit 1); the doubtful cases above stay warnings.
def test_impossible_satellite_values_are_errors():
	ok = [tp(), tp(3410000, sr=80000, system=1, mod="8PSK", fec="3/4"), tp(21620000, system=1, mod="QPSK", fec="1/2"),
		tp(13553000), tp(10492000)]  # the band warnings of today (7.2W 13553, 26.0E 10492) are no errors
	assert p.impossible_satellites([sat(*ok)]) == []
	bad = [tp(1550000), tp(23000000), tp(sr=0), tp(sr=120000000), tp(pol=4), tp(system=2), tp(fec="3/4"), tp()]
	bad[6].fec_inner = 11
	bad[7].modulation = 9
	found = p.impossible_satellites([sat(*bad)])
	assert checks(found) == ["sat-frequency", "sat-frequency", "symbol-rate", "symbol-rate", "value", "value", "value", "value"]
	assert all(f.check in p.IMPOSSIBLE for f in found)
	assert "polarization 4" in found[4].why and "1550 H" in found[0].line and found[0].why == "1550 MHz"


def test_impossible_cable_and_terrestrial_values_are_errors():
	good = Network("DE-x", "Kabel X", transponders=[CableTransponder(306000, 6900000, modulation=6), CableTransponder(314000, 7000000, 5)])
	assert p.impossible_networks([good], CABLE) == []  # 6: QAM_AUTO of the brute-force lists, tuned as auto
	bad = Network("DE-y", "Kabel Y", transponders=[CableTransponder(306000, 0), CableTransponder(314000, 8100000),
		CableTransponder(322000, 6900000, modulation=7), CableTransponder(330000, 6900000, fec_inner=12),
		CableTransponder(338000, 6900000, inversion=3), CableTransponder(346000, 6900000, system=2)])
	assert checks(p.impossible_networks([bad], CABLE)) == ["symbol-rate", "symbol-rate", "value", "value", "value", "value"]
	t = TerrestrialTransponder
	good = Network("NL-x", "NL", transponders=[t(474000000), t(482000000, bandwidth=0, constellation=4, system=1, plp_id=2)])
	assert p.impossible_networks([good], TERRESTRIAL) == []
	bad = Network("NL-y", "NL", transponders=[t(474000000, bandwidth=7), t(482000000, constellation=5),
		t(490000000, guard_interval=8), t(498000000, system=2), t(506000000, plp_id=256)])
	assert checks(p.impossible_networks([bad], TERRESTRIAL)) == ["value"] * 5


def test_an_impossible_value_stops_the_output_check(tmp_path):
	xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="19.2E Astra" flags="1" position="192">\n'
		'\t\t<transponder frequency="11229000" symbol_rate="0" polarization="0" fec_inner="3" system="0" modulation="1" />\n'
		'\t\t<transponder frequency="11300000" symbol_rate="22000000" polarization="7" fec_inner="3" system="0" modulation="1" />\n'
		'\t\t<transponder frequency="11400000" symbol_rate="22000000" polarization="0" fec_inner="3" system="0" modulation="1" />\n'
		'\t</sat>\n</satellites>\n')
	env = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}  # plain lines, not annotations, also in CI
	(tmp_path / "satellites.xml").write_text(xml)
	(tmp_path / "README.md").write_text("# R\n")
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "satellites" / "check_output.py"), str(tmp_path / "satellites.xml"),
		"--report", str(tmp_path / "README.md")], capture_output=True, text=True, env=env)
	assert r.returncode == 1, r.stdout + r.stderr
	assert "error: 19.2E Ku (192): 11229 H 0: symbol rate 0" in r.stdout
	assert "error: line 5: " in r.stdout  # the polarization 7 the reader skips is an error too
	report = (tmp_path / "README.md").read_text()
	assert "Impossible values (errors, they stop the publication)" in report
	net = ('<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n\t<cable name="Kabel X" flags="9" countrycode="DEU">\n'
		'\t\t<transponder frequency="306000" symbol_rate="8100000" fec_inner="0" modulation="5" />\n\t</cable>\n</cables>\n')
	(tmp_path / "cables.xml").write_text(net)
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "cables-terrestrial" / "check_output.py"), str(tmp_path / "cables.xml")],
		capture_output=True, text=True, env=env)
	assert r.returncode == 1 and "symbol rate 8100 kS/s" in r.stdout, r.stdout + r.stderr  # (a symbol rate 0 enigma2 skips itself)
