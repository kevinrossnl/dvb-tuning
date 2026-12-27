"""lamedb5 with services: writer and the port of enigma2's lamedb5 reader (dvbgen/formats/lamedb5.py)."""
from pathlib import Path

import pytest

from dvbgen.formats import lamedb5

SAMPLE = Path(__file__).parent.parent / "data" / "lamedb5-services-sample"


def test_sscanf_like_c():
	assert lamedb5.sscanf("1f:2:3", "xxx") == [0x1F, 2, 3]
	assert lamedb5.sscanf("0x1f: 2:-3", "xdd") == [0x1F, 2, -3]
	assert lamedb5.sscanf("12:zz:3", "ddd") == [12]
	assert lamedb5.sscanf("12;3", "dd") == [12]
	assert lamedb5.sscanf("ffffffff", "x") == [-1]  # into an int


def test_fgets_cuts_long_lines():
	line = "s:" + "a" * 1500
	parts = list(lamedb5.fgets_lines(line))
	assert len(parts[0].encode()) == 1023 and "".join(parts) == line


def test_reads_the_sample_like_enigma2():
	r = lamedb5.read(SAMPLE.read_text(encoding="utf-8"))
	assert len(r.channels) == 235 + 8 + 1 and not r.problems
	assert r.channels[(0xEEEE0000, 0x101, 0xF002)] == ("t", r.channels[(0xEEEE0000, 0x101, 0xF002)][1])
	letter, values = r.channels[(0xEEEE0000, 0x101, 0xF002)]
	assert values["frequency"] == 474000000 and values["bandwidth"] == 8000000
	letter, values = r.channels[(0xFFFF0000, 1, 0xF001)]
	assert letter == "c" and values["symbol_rate"] == 6875000 and values["modulation"] == 5
	t2mi = r.channels[(0x00EBAFFD, 0x0C9E, 3)][1]
	assert t2mi["t2mi_plp_id"] == 0 and t2mi["t2mi_pid"] == 4096
	assert r.services[(0x1001, 0xFFFF0000, 5, 0xF001, 1)] == {"name": "Cable service 1", "provider": "Cable provider"}


def test_name_and_provider_rules():
	text = "\n".join([lamedb5.HEADER,
		's:0001:00c00000:0001:0001:1:0:0,"A, B",p:X,Y,c:000100',  # a comma in a name is fine, in a provider it ends it
		's:0002:00c00000:0001:0001:1:0:0,"Say "hi"",p:Z',  # the name ends at the second quote
		's:0003:00c00000:0001:0001:1:0:0,"No end',
		's:0004:00c00000:0001:0001:1,"short reference"',
		's:0005:00c00000:0001:0001:2:0:0,"Radio"',
		's:0005:00c00000:0001:0001:2:0:0,"Radio again"',
		"t:00c00000:0001:0001,x:1:2", "t:00c00000:0001,s:1:2:3", "# comment", ""])
	r = lamedb5.read(text)
	assert r.services[(1, 0xC00000, 1, 1, 1)] == {"name": "A, B", "provider": "X"}
	assert r.services[(2, 0xC00000, 1, 1, 1)]["name"] == "Say "
	assert (3, 0xC00000, 1, 1, 1) not in r.services and (4, 0xC00000, 1, 1, 1) not in r.services
	assert r.services[(5, 0xC00000, 1, 1, 2)]["name"] == "Radio again"
	assert not r.channels
	assert len(r.problems) == 5


def test_not_a_lamedb5():
	with pytest.raises(ValueError):
		lamedb5.read("eDVB services /4/\ntransponders\n")


def _data(delivery="satellite", transponders=None):
	return {"format": "dvb-tuning-services", "version": 1, "delivery": delivery, "group": "19.2E", "generated": "2026-12-14",
		"summary": {"transponders": 1, "services": 1, "new": 1, "gone": 0, "receivers": 0}, "transponders": transponders}


SAT = {"namespace": "00c00000", "tsid": 1003, "onid": 1, "position": 192, "frequency": 11229000, "polarization": "V",
	"symbol_rate": 22000000, "fec": "2/3", "system": "DVB-S2", "modulation": "8PSK",
	"services": [{"sid": 28006, "name": "Das Erste HD", "provider": "ARD", "type": 25}, {"sid": 28007, "name": "Radio", "provider": "", "type": 2}]}


def test_writer_and_reader_agree_for_every_delivery_system():
	mis = dict(SAT, namespace="00c0abdd", tsid=5, onid=0, is_id=4, pls_mode=0, pls_code=8, t2mi_plp_id=1, t2mi_pid=4097)
	dvbs = dict(SAT, tsid=6, system="DVB-S", modulation="8PSK", is_id=3)  # DVB-S: enigma2 keeps no modulation/MIS
	west = dict(SAT, namespace="0e080000", position=-8, tsid=7, onid=70)
	for data in (_data(transponders=[SAT, mis, dvbs, west]),
			_data("cable", [{"namespace": "ffff0000", "tsid": 1, "onid": 2, "frequency": 474000, "symbol_rate": 6900000,
				"modulation": 5, "fec_inner": 0, "inversion": 2, "system": 0, "services": SAT["services"]}]),
			_data("terrestrial", [{"namespace": "eeee0000", "tsid": 1, "onid": 2, "centre_frequency": 474000000, "bandwidth": 0,
				"constellation": 2, "code_rate_hp": 5, "code_rate_lp": 5, "guard_interval": 4, "transmission_mode": 2,
				"hierarchy_information": 4, "inversion": 2, "system": 1, "plp_id": 3, "services": SAT["services"]}])):
		text = lamedb5.dumps(data)
		assert text.startswith("eDVB services /5/\n#")
		assert lamedb5.compare(lamedb5.read(text), data) == [], data["delivery"]
	text = lamedb5.dumps(_data(transponders=[SAT, mis]))
	assert 't:00c0abdd:0005:0000,s:11229000:22000000:1:2:192:2:0:1:2:0:2,MIS/PLS:4:' in text
	assert ",T2MI:1:4097" in text
	assert 's:6d66:00c00000:03eb:0001:25:0:0,"Das Erste HD",p:ARD' in text
	assert 's:6d67:00c00000:03eb:0001:2:0:0,"Radio"\n' in text
	assert "t:0e080000:0007:0046,s:11229000:22000000:1:2:-8:2:0" in lamedb5.dumps(_data(transponders=[west]))


def test_compare_finds_what_enigma2_reads_differently():
	data = _data(transponders=[SAT])
	text = lamedb5.dumps(data)
	assert lamedb5.compare(lamedb5.read(text.replace('"Das Erste HD"', '"Das "Erste HD"')), data)
	assert lamedb5.compare(lamedb5.read(text.replace(":22000000:", ":27500000:")), data)
	assert lamedb5.compare(lamedb5.read(text + 's:0001:00c00000:0001:0001:1:0:0,"extra"\n'), data)
	assert lamedb5.compare(lamedb5.read(text.replace("t:00c00000", "t:00c00001")), data)
	bad = _data(transponders=[dict(SAT, services=[{"sid": 1, "name": "A", "provider": "X,Y", "type": 1}])])
	assert any("provider" in p for p in lamedb5.compare(lamedb5.read(lamedb5.dumps(bad)), bad))
