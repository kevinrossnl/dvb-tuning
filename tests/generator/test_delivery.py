"""Delivery systems: satellite goes through combine(), cable and terrestrial through dvbgen/networks.py (tests in
test_networks.py); feeds and receiver uploads still carry satellite only."""
import json
import sys
from pathlib import Path

import pytest

from dvbgen import combine as combine_mod, feed, outputs
from dvbgen.formats import enigma2, satxml
from dvbgen.combine import Config, combine
from dvbgen.model import (ATSC, CABLE, DELIVERY_SYSTEMS, SATELLITE, SUPPORTED_DELIVERY, TERRESTRIAL, CableTransponder, Observation,
	TerrestrialTransponder, Transponder)
from dvbgen.sources import lamedb

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "checks"))
import receiver_pr as check_receiver_pr  # noqa: E402

SAT = "t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2"
CAB = "t:ffff0000:0001:0001,c:3120000:6900000:0:3:0:0:0"
TER = "t:eeee0000:0001:0001,t:474000000:0:2:5:2:4:2:4:2:0:1:0"


def obs(source="a", **kw):
	return Observation(source, 192, "Astra", Transponder(11229000, 0, 22000000, 3, 1, 2), **kw)


def test_delivery_defaults_to_satellite():
	assert obs().delivery == SATELLITE
	assert DELIVERY_SYSTEMS == (SATELLITE, CABLE, TERRESTRIAL, ATSC) and SUPPORTED_DELIVERY == {SATELLITE}


def test_cable_and_terrestrial_transponders_have_enigma2_defaults():
	c = CableTransponder(346000, 6900000)
	assert (c.modulation, c.fec_inner, c.inversion, c.system) == (3, 0, 2, 0)  # QAM64, auto, unknown, annex A
	assert c.label() == "346 MHz 6900 kS/s"
	t = TerrestrialTransponder(474000000, plp_id=1)
	assert (t.bandwidth, t.constellation, t.system) == (3, 3, -1)  # auto, auto, DVB-T/T2
	assert t.label() == "474 MHz PLP 1"


def test_combine_refuses_a_delivery_system_without_rules_and_leaves_cable_to_networks():
	with pytest.raises(ValueError, match="not supported yet"):
		combine([obs(), obs("b", delivery="radio")], Config(min_sources=1))
	with pytest.raises(ValueError, match="dvbgen.networks.combine"):
		combine([obs(), obs("b", delivery=CABLE)], Config(min_sources=1))
	assert set(combine_mod.DELIVERY_RULES) == {SATELLITE, CABLE, TERRESTRIAL, ATSC}


def test_combine_of_satellite_lines_is_unchanged():
	result = combine([obs("a"), obs("b")], Config(min_sources=2))
	assert len(result.satellites) == 1 and result.satellites[0].transponders[0].frequency == 11229000


def test_feed_without_delivery_reads_as_satellite_and_writes_no_delivery():
	text = feed.dumps([obs()], "x", "2026-12-13")
	assert '"delivery"' not in text  # satellite feeds stay byte for byte as they were
	back = feed.loads(text)
	assert back[0].delivery == SATELLITE


def test_feed_with_delivery_satellite_is_read():
	data = json.loads(feed.dumps([obs()], "x", "2026-12-13"))
	data["observations"][0]["delivery"] = "satellite"
	assert feed.loads(json.dumps(data))[0].delivery == SATELLITE


@pytest.mark.parametrize("value,message", [("cable", "not supported yet"), ("terrestrial", "not supported yet"), ("radio", "unknown delivery")])
def test_feed_refuses_other_delivery_systems(value, message):
	data = json.loads(feed.dumps([obs()], "x", "2026-12-13"))
	data["observations"][0]["delivery"] = value
	with pytest.raises(feed.FeedError, match=message):
		feed.loads(json.dumps(data))


def test_lamedb_skips_cable_and_terrestrial_with_a_count(tmp_path, capsys):
	text = "eDVB services /5/\n" + "\n".join([SAT, CAB, TER]) + "\n"
	assert len(lamedb.parse(text, "x")) == 1
	assert lamedb.skipped(text) == {"cable": 1, "terrestrial": 1}
	f = tmp_path / "x.lamedb5"
	f.write_text(text)
	assert len(lamedb.observations(str(f), "x")) == 1
	assert "skipped 1 cable, 1 terrestrial transponders" in capsys.readouterr().err
	v4 = "eDVB services /4/\ntransponders\n00c00000:03ea:0001\n\ts 11229000:22000000:1:2:192:2:0:1:2:0:2\n/\nffff0000:0001:0001\n\tc 3120000:6900000:0:3:0:0:0\n/\nend\n"
	assert len(lamedb.parse(v4, "x")) == 1 and lamedb.skipped(v4) == {"cable": 1}


def test_receiver_check_accepts_cable_and_terrestrial_only_with_the_opt_in():
	assert check_receiver_pr.ALLOWED_DELIVERY == {"satellite", "cable", "terrestrial"}
	problems = []
	check_receiver_pr.check_lamedb(("eDVB services /5/\n" + SAT + "\n" + CAB + "\n").encode(), problems)
	assert len(problems) == 1 and problems[0].startswith("line 3: cable transponders are only accepted with the explicit opt-in")
	problems = []
	cable = "t:ffff0000:0001:0001,c:312000:6900000:0:3:0:0:0"  # kHz, as enigma2 writes it
	check_receiver_pr.check_lamedb(("eDVB services /5/\n" + SAT + "\n" + cable + "\n" + TER + "\n").encode(), problems, {"satellite", "cable", "terrestrial"})
	assert problems == []
	check_receiver_pr.check_lamedb(("eDVB services /5/\n" + CAB + "\n").encode(), problems, {"cable"})
	assert problems == ["line 2: cable frequency 3120000 kHz out of range"]
	problems = []
	check_receiver_pr.check_lamedb(b"eDVB services /5/\nt:00000000:0001:0001,a:177000000:2:0:0:0\n", problems, {"satellite", "cable", "terrestrial"})
	assert any("atsc transponders are not accepted" in p for p in problems)


def test_output_and_reader_registries():
	out = outputs.output_for(SATELLITE)
	assert out.filename == "satellites.xml" and out.write is satxml.format and out.enigma2_read is enigma2.read
	assert enigma2.READERS == {SATELLITE: enigma2.read, CABLE: enigma2.read_cables, TERRESTRIAL: enigma2.read_terrestrials,
		ATSC: enigma2.read_atsc}
	assert outputs.ENIGMA2_PATHS[CABLE] == ("/etc/enigma2/cables.xml", "/etc/tuxbox/cables.xml")
	assert outputs.output_for(CABLE).filename == "cables.xml"
	with pytest.raises(ValueError, match="no output file"):
		outputs.output_for("radio")


def test_receiver_check_splits_lines_as_the_readers_do():
	"""Found by tests/generator/test_parser_properties.py: the check split lines with str.splitlines(), which also breaks at
	U+2028, U+0085, \\x0b and more, while enigma2 and the generator split at "\\n" only: two t: lines joined by U+2028
	were two transponders for the check and none for the generator. And a line longer than enigma2's 1023 bytes is cut
	by enigma2 (the rest becomes another line), so the service on it is lost."""
	second = "t:011a0000:0bb8:0002,s:10773000:22000000:0:4:282:2:0:1:2:0:2"
	for sep in (" ", " ", "\x85", "\x0b", "\x0c", "\x1c"):
		problems = []
		check_receiver_pr.check_lamedb(("eDVB services /5/\n" + SAT + sep + second + "\n").encode(), problems)
		assert problems, repr(sep)
		assert lamedb.parse("eDVB services /5/\n" + SAT + sep + second + "\n", "a/b") == []
	problems = []
	check_receiver_pr.check_lamedb(("eDVB services /5/\r\n" + SAT + "\r\n" + second + "\r\n").encode(), problems)
	assert problems == []  # a final \r is still fine
	long = 's:0001:00c00000:03ea:0001:1:0:0,"' + "\U0001F600" * 255 + '"'
	problems = []
	check_receiver_pr.check_lamedb(("eDVB services /5/\n" + SAT + "\n" + long + "\n").encode(), problems)
	assert problems == ["line 3: longer than 1023 bytes; enigma2 cuts it and reads the rest as another line"]



def _other(line, allowed=("cable", "terrestrial")):
	problems = []
	check_receiver_pr.check_lamedb(("eDVB services /5/\n" + line + "\n").encode(), problems, set(allowed) | {"satellite"})
	return problems


def test_receiver_check_limits_every_cable_and_terrestrial_field():
	"""Every field of a cable or terrestrial line within the enums of enigma2 (dvbgen/networks.py VALUE_NAMES); system
	-1 (DVB-T/T2) never: enigma2 stores such a transponder as DVB-T in lamedb5 (lib/dvb/db.cpp)."""
	ok_t = "t:eeee0000:0001:0001,t:474000000:0:2:5:2:1:2:4:2:0:1:0"
	ok_c = "t:ffff0000:0001:0001,c:312000:6900000:2:5:0:0:0"
	assert _other(ok_t) == [] and _other(ok_c) == []
	fields_t = ["bandwidth", "code rate HP", "code rate LP", "modulation", "transmission mode", "guard interval", "hierarchy", "inversion"]
	bad_t = {1: "7", 2: "10", 3: "10", 4: "5", 5: "7", 6: "8", 7: "5", 8: "3"}
	for i, field in enumerate(fields_t, 1):
		parts = ok_t.split(",t:")[1].split(":")
		parts[i] = bad_t[i]
		problems = _other("t:eeee0000:0001:0001,t:" + ":".join(parts))
		assert len(problems) == 1 and f"terrestrial {field} {bad_t[i]}" in problems[0], (field, problems)
	parts = ok_t.split(",t:")[1].split(":")
	parts[10] = "-1"
	assert "terrestrial system -1" in _other("t:eeee0000:0001:0001,t:" + ":".join(parts))[0]
	for i, (field, value) in enumerate([("inversion", "3"), ("modulation", "6"), ("FEC", "12")], 2):
		parts = ok_c.split(",c:")[1].split(":")
		parts[i] = value
		problems = _other("t:ffff0000:0001:0001,c:" + ":".join(parts))
		assert len(problems) == 1 and f"cable {field} {value}" in problems[0], (field, problems)


def _lines(*specs):
	"""t: lines: ("s", n) satellite, ("c", n) cable, ("t", n) terrestrial transponders, frequencies counting up."""
	out = []
	for kind, n, start in specs:
		for i in range(n):
			if kind == "s":
				out.append(f"t:00c00000:{i:04x}:0001,s:{11000000 + 1000 * (i + start)}:22000000:1:2:192:2:0")
			elif kind == "c":
				out.append(f"t:ffff0000:{i:04x}:0001,c:{114000 + 8000 * (i + start)}:6900000:2:5:0:0:0")
			else:
				out.append(f"t:eeee0000:{i:04x}:0001,t:{474000000 + 8000000 * (i + start)}:0:2:5:2:1:2:4:2:0:1:0")
	return out


def test_the_size_checks_of_a_scan_count_per_delivery_system():
	"""Less than half, more than twice and most lines changed are counted per delivery system: dropping half of the
	satellite lines is a reason even when cable lines grow at the same time; removing the cable or terrestrial lines
	(an opt-in switched off) is none."""
	old = _lines(("s", 40, 0), ("c", 10, 0))
	assert check_receiver_pr.count_reasons(old, old) == []
	reasons = check_receiver_pr.count_reasons(old, _lines(("s", 15, 0), ("c", 40, 0)))
	assert len(reasons) == 2 and "satellite: the scan has 15" in reasons[0] and "less than half of the 40" in reasons[0]
	assert "cable: the scan has 40 transponders, more than twice the 10" in reasons[1]
	assert check_receiver_pr.count_reasons(old, _lines(("s", 40, 0))) == []  # cable switched off
	assert check_receiver_pr.count_reasons(_lines(("s", 40, 0)), _lines(("s", 40, 0), ("t", 30, 0))) == []  # new opt-in: its own reason
	changed = check_receiver_pr.count_reasons(old, _lines(("s", 40, 100), ("c", 10, 0)))
	assert changed == ["satellite: 40 of its 40 transponders are new or changed since its previous version"]


NETWORKS_CABLES = """<?xml version="1.0" encoding="UTF-8"?>
<cables>
	<cable name="Kabel Musterstadt" flags="9" countrycode="DEU">
		<transponder frequency="114000" symbol_rate="6900000" fec_inner="0" modulation="5" />
		<transponder frequency="122000" symbol_rate="6900000" fec_inner="0" modulation="5" />
	</cable>
	<cable name="Beispielnetz" flags="9" countrycode="AUT">
		<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="5" />
	</cable>
</cables>
"""


def test_cable_and_terrestrial_frequencies_unknown_in_the_lists_of_the_country_need_review(tmp_path):
	"""A frequency of a new cable or terrestrial line that no list of that country in cables.xml / terrestrial.xml has
	(within 2 MHz) is read by a maintainer; without a list for the country the reason says so."""
	(tmp_path / "cables.xml").write_text(NETWORKS_CABLES)
	meta = {"opt_in": ["cable"], "cable": {"country": "DE", "provider": "Kabel Musterstadt"}}
	known = _lines(("c", 2, 0))
	assert check_receiver_pr.frequency_reasons([], known, meta, str(tmp_path)) == []
	reasons = check_receiver_pr.frequency_reasons(known, known + _lines(("c", 1, 30)), meta, str(tmp_path))
	assert len(reasons) == 1 and "1 cable frequencies" in reasons[0] and "354 MHz" in reasons[0] and "DE" in reasons[0]
	assert check_receiver_pr.frequency_reasons(known + _lines(("c", 1, 30)), known + _lines(("c", 1, 30)), meta, str(tmp_path)) == []
	other = {"opt_in": ["cable"], "cable": {"country": "PL", "provider": "Kablownia"}}
	reasons = check_receiver_pr.frequency_reasons([], known, other, str(tmp_path))
	assert len(reasons) == 1 and "no cables.xml list for PL" in reasons[0]
	# the operator list of that country names where a maintainer can compare (curated/cables/operators.json)
	ops = json.loads((Path(__file__).resolve().parents[2] / "curated" / "cables" / "operators.json").read_text())
	cc = next(c for c in ops["countries"] if c not in ("DE", "AT"))
	first = ops["countries"][cc][0]["name"]
	reasons = check_receiver_pr.frequency_reasons([], known, {"opt_in": ["cable"], "cable": {"country": cc, "provider": "x"}}, str(tmp_path))
	assert f"curated/cables/operators.json names {first}" in reasons[0]
	reasons = check_receiver_pr.frequency_reasons(known, known + _lines(("c", 1, 30)), meta, str(tmp_path))
	de = [e["name"] for e in ops["countries"].get("DE", [])]
	assert not de or f"curated/cables/operators.json names {de[0]}" in reasons[0]
	terr = {"opt_in": ["terrestrial"], "terrestrial": {"country": "DE", "region": "Musterland"}}
	reasons = check_receiver_pr.frequency_reasons([], _lines(("t", 1, 0)), terr, str(tmp_path))
	assert len(reasons) == 1 and "terrestrial.xml" in reasons[0]  # no terrestrial.xml at all: not checked, said so
	assert check_receiver_pr.frequency_reasons([], known, meta, None) == []  # no files given: no check


def test_the_receiver_workflow_gives_the_check_the_lists_of_the_results():
	text = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "receiver-uploads.yml").read_text()
	assert "kinds=$(python3 -m dvbgen.deliveries folders --networks)" in text
	assert 'for f in $kinds; do get "formats/enigma2/$f.xml" results "/tmp/networks/$f.xml"; done' in text
	assert "--networks /tmp/networks" in text
