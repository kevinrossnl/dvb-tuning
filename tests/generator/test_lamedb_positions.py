"""The orbital position of a lamedb line is the position of the satellites.xml entry the receiver tuned with, band
step included (enigma2 stores eDVBFrontendParametersSatellite.orbital_position of the tuned entry; lib/dvb/scan.cpp
keeps the tuned position for transponders found through the NIT). The reader takes it as stored: adding the band step
again would put a C-band transponder of 37.5W at -377 instead of -376 (the position in satellites.xml)."""
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder
from dvbgen.sources import lamedb

LINES = "\n".join([
	"eDVB services /5/",
	"t:f2470000:0001:0001,s:4000000:27500000:0:3:3224:2:0:0:1:0:2",  # C band, 37.5W listed at -376 (3224)
	"t:00c20000:0001:0001,s:20000000:27500000:1:3:194:2:0:1:2:0:2",  # Ka band, 19.2E listed at 194
	"t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2",  # Ku band, 19.2E at 192
]) + "\n"


def test_positions_are_taken_as_stored():
	obs = lamedb.parse(LINES, "anna/box", "box")
	assert [o.position for o in obs] == [-376, 194, 192]
	assert [o.satellite for o in obs] == ["37.5W (box)", "19.2E (box)", "19.2E (box)"]  # the name shows the real position


def test_lamedb_and_satellites_xml_lines_meet_on_one_position():
	scan = lamedb.parse(LINES, "anna/box", "box")[0]
	listed = Observation("oe-alliance", -376, "37.5W C-band NSS 10", Transponder(4000000, 0, 27500000, 3, 0, 1))
	result = combine([scan, listed], Config(min_sources=2, align_distance=0))
	assert [s.position for s in result.satellites] == [-376]
	assert len(result.satellites[0].transponders) == 1


# 180.0E C band is listed at 1801 and Ka band at 1802 (oe-alliance: <sat name="180.0E C-band Intelsat 18"
# position="1801">). enigma2 stores the tuned entry, so a scan there has 1801/1802 - not 179.9W / 179.8W.
import pytest  # noqa: E402

from dvbgen import gate, model, namespace  # noqa: E402

C, KU, KA = 4000000, 11000000, 20000000


@pytest.mark.parametrize("stored,frequency,signed", [
	(1799, KU, 1799),   # 179.9E
	(1800, KU, 1800),   # 180.0
	(1800, C, 1800),    # 179.9E C band
	(1801, C, 1801),    # 180.0E C band
	(1802, KA, 1802),   # 180.0E Ka band
	(1801, KU, -1799),  # 179.9W
	(1802, C, -1798),   # 179.7W C band
	(3599, KU, -1),     # 0.1W
	(-1, KU, -1),       # already signed
	(1, C, 1),          # 0.0 C band
	(0, KU, 0),
])
def test_stored_position_to_satellites_xml_position(stored, frequency, signed):
	assert model.signed_position(stored, frequency) == signed
	assert namespace.enigma2_position(model.signed_position(stored, frequency)) == namespace.enigma2_position(stored)  # there and back


def test_180_east_c_and_ka_band_keep_their_real_position():
	for stored, frequency in ((1801, C), (1802, KA)):
		position, _tp = lamedb.transponder(f"{frequency}:27500000:0:3:{stored}:2:0")
		assert position == stored
		assert gate.real_tenths(position, frequency) == 1800
		assert model.band_position(1800, frequency) == stored
	assert model.band_position(0, C) == 1 and model.signed_position(1, C) == 1


def test_lamedb_values_are_read_as_enigma2_reads_them():
	"""Found by tests/generator/test_parser_properties.py: with 8 to 10 values the reader took DVB-S, while enigma2 reads the
	system (and modulation) that is there; with 12 or 13 values it dropped the is_id enigma2 reads. A value that is
	not there keeps enigma2's default."""
	position, tp = lamedb.transponder("11229000:22000000:1:2:192:2:0:1")
	assert (position, tp.system, tp.modulation) == (192, 1, 1)
	assert lamedb.transponder("11229000:22000000:1:2:192:2:0:1:2")[1].modulation == 2
	assert lamedb.transponder("11229000:22000000:1:2:192:2:0:1:2:0:2:7")[1].is_id == 7
	assert lamedb.transponder("11229000:22000000:1:2:192:2")[1] is None and lamedb.transponder("11229000:22000000:1:2:192:2")[0] is None
	assert lamedb.transponder("11229000:22000000:1:2:3550:2:0")[0] == -50
