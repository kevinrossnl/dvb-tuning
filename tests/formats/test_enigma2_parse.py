"""dvbgen/formats/enigma2.py: enigma2's own reading rules (eDVBDB::readSatellites) applied to satellites.xml files, and
scripts/checks/enigma2_parse.py. Complements test_roundtrip_is_byte_for_byte: the layout can be right while enigma2
still drops or changes a value without a message."""
import random
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen.formats import enigma2, satxml
from dvbgen.model import Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"
SNAPSHOTS = ["oe-alliance-satellites.xml", "openpli-satellites.xml"]


def wrap(sats):
	return '<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n' + sats + "</satellites>\n"


def one(tp_attrs, sat_attrs='name="19.2E Astra" flags="1" position="192"'):
	return wrap(f"\t<sat {sat_attrs}>\n\t\t<transponder {tp_attrs} />\n\t</sat>\n")


GOOD = 'frequency="11229000" symbol_rate="22000000" polarization="1" fec_inner="2" system="1" modulation="2"'


@pytest.mark.parametrize("name", SNAPSHOTS)
def test_snapshots_are_read_as_meant(name):
	data = (DATA / name).read_bytes()
	reading = enigma2.read(data)
	assert reading.problems == []
	assert enigma2.compare(reading, satxml.parse(data.decode())) == []
	assert sum(len(v) for v in reading.transponders.values()) == sum(len(s.transponders) for s in satxml.parse(data.decode()))


def test_generator_output_is_read_as_meant(tmp_path):
	"""The whole comparison (scripts/results/compare.sh, as the workflow runs it) writes a file enigma2 reads exactly."""
	import test_compare
	work = test_compare.workdir(tmp_path)
	test_compare.run(work)
	out = work / "out" / "satellites.xml"
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "enigma2_parse.py"), str(out)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout + r.stderr
	assert "exactly as meant" in r.stdout


def test_strtol_rules():
	assert enigma2.strtol("3") == 3
	assert enigma2.strtol(" 3") == 3  # leading white space is skipped
	assert enigma2.strtol("+7") == 7 and enigma2.strtol("-1") == -1
	assert enigma2.strtol("3 ") is None  # something after the number: default stays
	assert enigma2.strtol("12.5") is None and enigma2.strtol("0x10") is None and enigma2.strtol("-") is None
	assert enigma2.strtol("") == 0  # no digits, end points at the terminating NUL
	assert enigma2.strtol("99999999999") == 2 ** 31 - 1  # clamped (32-bit long)


def test_decimal_value_keeps_the_default_silently_and_is_reported():
	r = enigma2.read(one(GOOD.replace('fec_inner="2"', 'fec_inner="12.5"')))
	assert r.transponders[192][0]["fec_inner"] == enigma2.FEC_AUTO
	assert any("fec_inner='12.5'" in p for p in r.problems)


def test_leading_space_is_accepted():
	r = enigma2.read(one(GOOD.replace('fec_inner="2"', 'fec_inner=" 3"')))
	assert r.transponders[192][0]["fec_inner"] == 3 and r.problems == []


def test_missing_polarization_drops_the_transponder():
	r = enigma2.read(one(GOOD.replace(' polarization="1"', "")))
	assert r.transponders[192] == []
	assert any("drops it" in p for p in r.problems)


def test_unknown_attribute_is_ignored_and_reported():
	r = enigma2.read(one(GOOD + ' polarisation="1"'))
	assert len(r.transponders[192]) == 1
	assert any("'polarisation' is ignored" in p for p in r.problems)


def test_satellite_without_position_is_skipped_with_its_transponders():
	r = enigma2.read(one(GOOD, sat_attrs='name="19.2E Astra" flags="1"'))
	assert r.satellites == [] and r.transponders == {}
	assert any("enigma2 skips it and its 1 transponders" in p for p in r.problems)


def test_negative_position_becomes_3600_minus():
	r = enigma2.read(one(GOOD.replace('frequency="11229000"', 'frequency="11000000"'), sat_attrs='name="30.0W Hispasat" flags="1" position="-300"'))
	assert r.satellites == [(3300, "30.0W Hispasat", 1)] and 3300 in r.transponders


def test_root_pls_becomes_gold():
	r = enigma2.read(one(GOOD + ' is_id="1" pls_mode="0" pls_code="1"'))
	tp = r.transponders[192][0]
	assert (tp["pls_mode"], tp["pls_code"]) == (enigma2.PLS_GOLD, 0)  # root code 1 is gold code 0
	assert enigma2.root2gold(1) == 0 and enigma2.root2gold(-1) == 0 and enigma2.root2gold(0x40000) == 0
	assert r.problems == []


def test_pls_values_are_masked():
	r = enigma2.read(one(GOOD + ' pls_mode="5" pls_code="300000"'))
	tp = r.transponders[192][0]
	assert tp["pls_mode"] == 5 & 3 and tp["pls_code"] == 300000 & 0x3FFFF


def test_same_position_twice_drops_the_first_list():
	sats = ('\t<sat name="A" flags="1" position="192">\n\t\t<transponder ' + GOOD + ' />\n\t</sat>\n'
		'\t<sat name="B" flags="1" position="192">\n\t</sat>\n')
	r = enigma2.read(wrap(sats))
	assert r.transponders[192] == []
	assert any("position 192 again" in p for p in r.problems)


def test_empty_value_is_reported():
	r = enigma2.read(one(GOOD + ' is_id=""'))
	assert any("empty is_id" in p for p in r.problems)


def test_unreadable_file():
	with pytest.raises(ValueError):
		enigma2.read(b"<satellites><sat name='x'>")


def random_satellites(seed=1):
	rnd = random.Random(seed)
	sats = []
	for position in (-300, 0, 130, 192, 193, 235, 282, 1802):
		tps = []
		for _ in range(rnd.randint(1, 6)):
			tp = Transponder(frequency=rnd.choice([3700000, 11229000, 12603000, 19700000]) + rnd.randint(0, 999) * 1000,
				polarization=rnd.randint(0, 3), symbol_rate=rnd.choice([2000000, 22000000, 27500000, 30000000]),
				fec_inner=rnd.choice([0, 2, 3, 9, 15]), system=rnd.randint(0, 1), modulation=rnd.randint(0, 5))
			if rnd.random() < 0.4:
				tp.is_id = rnd.randint(-1, 255)
				tp.pls_mode = rnd.randint(0, 2)
				tp.pls_code = rnd.randint(0, 0x3FFFF) if tp.pls_mode else rnd.choice([1, 8, 16416])
			if rnd.random() < 0.3:
				tp.t2mi_plp_id = rnd.randint(0, 255)
				tp.t2mi_pid = rnd.randint(4096, 8191)
			tps.append(tp)
		sats.append(Satellite(position=position, name=f'Sat {position} "test" & <co>', flags=rnd.choice([0, 1, 3]), transponders=tps))
	return sats


@pytest.mark.parametrize("seed", range(5))
def test_every_field_arrives_as_written(seed):
	"""model -> satxml.format -> enigma2's reading == model, for every compared field (root PLS as gold)."""
	sats = random_satellites(seed)
	reading = enigma2.read(satxml.format(sats))
	assert reading.problems == []
	assert enigma2.compare(reading, sats) == []


def test_compare_notices_a_change():
	sats = random_satellites(0)
	text = satxml.format(sats).replace('modulation="', 'modulation="9', 1)
	assert enigma2.compare(enigma2.read(text), sats)


def test_check_script_fails_on_a_problem(tmp_path):
	bad = tmp_path / "satellites.xml"
	bad.write_text(one(GOOD.replace('fec_inner="2"', 'fec_inner="2.0"')))
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "enigma2_parse.py"), str(bad)], capture_output=True, text=True)
	assert r.returncode == 1 and "fec_inner='2.0'" in r.stdout


def test_an_unknown_encoding_in_the_declaration_is_a_file_enigma2_can_not_read():
	"""Found by tests/generator/test_parser_properties.py: ElementTree raised LookupError (not ValueError) for an encoding nobody
	knows, so a damaged file stopped the check with a traceback."""
	data = '<?xml version="1.0" encoding="UTF-9"?>\n<satellites></satellites>\n'
	for read in (enigma2.read, enigma2.read_cables, enigma2.read_terrestrials):
		with pytest.raises(ValueError, match="can not read"):
			read(data)
		with pytest.raises(ValueError, match="can not read"):
			read(data.encode())
