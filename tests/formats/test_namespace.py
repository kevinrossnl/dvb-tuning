"""The DVB namespace as enigma2 computes it (dvbgen/namespace.py), against a real lamedb5 of a test receiver."""
import re
from pathlib import Path

from dvbgen import namespace as ns
from dvbgen.model import CABLE, SATELLITE, TERRESTRIAL, Transponder
from dvbgen.sources import lamedb

DATA = Path(__file__).parent.parent / "data"
SAMPLE = DATA / "lamedb5-services-sample"
T_LINE = re.compile(r"^t:([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}),([sct]):(.*)$", re.M)


def test_valid_onid_tsid_as_in_scan_cpp():
	assert not ns.is_valid_onid_tsid(0, 5)
	assert not ns.is_valid_onid_tsid(1, 0) and not ns.is_valid_onid_tsid(1, 1)
	assert ns.is_valid_onid_tsid(1, 2)
	assert not ns.is_valid_onid_tsid(0xFF00, 1) and not ns.is_valid_onid_tsid(0xFFFF, 1)
	assert ns.is_valid_onid_tsid(0xFEFF, 1) and ns.is_valid_onid_tsid(0x13E, 0x578)


def test_satellite_hash_and_namespace():
	# 19.2E 11229 V, ONID 1 TSID 1003: the frequency part is dropped
	assert ns.satellite_hash(192, 11229000, 1) == 0x00C0ABDD
	assert ns.satellite(192, 11229000, 1, 1, 1003) == 0x00C00000
	# an invalid ONID keeps frequency and polarization bit (V/R = bit 15, H/L none)
	assert ns.satellite(192, 11229000, 1, 0, 1003) == 0x00C0ABDD
	assert ns.satellite(192, 11229000, 0, 0, 1003) == 0x00C02BDD
	assert ns.satellite(192, 11229000, 3, 0xFF01, 7) == 0x00C0ABDD  # R counts as V
	# west: 3600 - x, the same for -8 and 3592
	assert ns.satellite(-8, 10717000, 1, 70, 1) == ns.satellite(3592, 10717000, 1, 70, 1) == 0x0E080000
	# the receiver setting "subnetwork" off keeps the frequency for every ONID
	assert ns.satellite(192, 11229000, 1, 1, 1003, subnetwork=False) == 0x00C0ABDD
	assert ns.text(0xC00000) == "00c00000"


def test_cable_and_terrestrial():
	assert ns.cable(394000) == ns.CABLE_NAMESPACE == 0xFFFF0000
	assert ns.cable(394000, subnetwork=False) == 0xFFFF018A
	assert ns.terrestrial(570000000) == ns.TERRESTRIAL_NAMESPACE == 0xEEEE0000
	assert ns.terrestrial(570000000, subnetwork=False) == 0xEEEE023A
	# the ONID does not matter for cable and terrestrial
	assert ns.cable(394000, 0, 0) == ns.cable(394000, 1, 1) == 0xFFFF0000
	assert ns.of(CABLE, 1, 1, frequency=394000) == 0xFFFF0000
	assert ns.of(TERRESTRIAL, 1, 1, frequency=570000000) == 0xEEEE0000
	assert ns.of(SATELLITE, 1, 1003, position=192, frequency=11229000, polarization=1) == 0xC00000


def test_difference_as_calculate_difference():
	a = Transponder(11305000, 0, 27500000)
	assert ns.satellite_difference(282, a, 282, Transponder(11307000, 0, 27500000)) == 2000
	assert ns.satellite_difference(282, a, 282, Transponder(11306000, 0, 27500500)) == 1500
	assert ns.satellite_difference(282, a, 282, Transponder(11305000, 1, 27500000)) == 1 << 28
	assert ns.satellite_difference(282, a, 283, a) == 1 << 29
	assert ns.satellite_difference(282, a, 282, Transponder(11305000, 0, 27500000, system=1, t2mi_plp_id=0)) == 1 << 27


def test_assign_keeps_duplicates_apart_like_openatv():
	h = Transponder(10775000, 0, 29900000, system=1)
	other_pol = Transponder(10775000, 2, 29900000, system=1)
	close = Transponder(10776000, 0, 29900000, system=1)
	got = ns.assign([(130, h, 0x13E, 0x2C24), (130, other_pol, 0x13E, 0x2C24), (130, close, 0x13E, 0x2C24)])
	assert got == [(0x00820000, "default"), (0x00822A17, "collision"), (0x00820000, "same")]
	# another TSID: no collision
	assert ns.assign([(130, h, 0x13E, 1), (130, other_pol, 0x13E, 2)]) == [(0x820000, "default"), (0x820000, "default")]


def _rows(text):
	rows = []
	for m in T_LINE.finditer(text):
		rows.append((int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16), m.group(4), m.group(5)))
	return rows


def test_every_namespace_of_a_real_lamedb5_is_explained():
	"""Every t: line of the test receiver: the namespace enigma2 stored is the one of build(), or (OpenATV) the full hash
	because another transponder with the same TSID/ONID already had the short one and differs by 2000 or more."""
	text = SAMPLE.read_text(encoding="utf-8")
	rows = _rows(text)
	sat = []
	default = collision = 0
	for stored, tsid, onid, kind, rest in rows:
		if kind == "s":
			m = lamedb.LAMEDB5.match("t:00000000:0000:0000,s:" + rest)
			position, tp = lamedb.transponder(lamedb.lamedb5_fields(m))
			sat.append((stored, tsid, onid, position, tp))
			continue
		f = [int(x) for x in rest.split(":")]
		assert stored == (ns.cable(f[0], onid, tsid) if kind == "c" else ns.terrestrial(f[0], onid, tsid))
		default += 1
	for stored, tsid, onid, position, tp in sat:
		short = ns.satellite(position, tp.frequency, tp.polarization, onid, tsid)
		if stored == short:
			default += 1
			continue
		assert stored == ns.satellite_hash(position, tp.frequency, tp.polarization), (hex(stored), tp)
		others = [(p, t) for s, ts, on, p, t in sat if (s, ts, on) == (short, tsid, onid)]
		assert others and all(ns.satellite_difference(position, tp, p, t) >= ns.COLLISION_DIFFERENCE for p, t in others)
		collision += 1
	assert len(sat) == 235 and collision == 3 and default == len(rows) - 3


def test_assign_in_scan_order_reproduces_the_receiver():
	"""With the transponders that got the short namespace first, assign() gives exactly what the receiver stored."""
	text = SAMPLE.read_text(encoding="utf-8")
	sat = []
	for stored, tsid, onid, kind, rest in _rows(text):
		if kind == "s":
			m = lamedb.LAMEDB5.match("t:00000000:0000:0000,s:" + rest)
			position, tp = lamedb.transponder(lamedb.lamedb5_fields(m))
			short = ns.satellite(position, tp.frequency, tp.polarization, onid, tsid)
			sat.append((stored != short, stored, position, tp, onid, tsid))
	sat.sort(key=lambda r: r[0])
	got = ns.assign([(p, t, on, ts) for _, _, p, t, on, ts in sat])
	assert [g[0] for g in got] == [r[1] for r in sat]
	assert sum(1 for g in got if g[1] == "collision") == 3


def test_source_mentions_the_enigma2_commits():
	doc = ns.__doc__
	assert "fc4d2a45f113176644c1d444c03a610a9f7cf259" in doc and "144715639b83c258b35b0f1ec0c52c819f9d95bd" in doc
	assert "lib/dvb/scan.cpp" in doc and "lib/dvb/frontend.cpp" in doc
