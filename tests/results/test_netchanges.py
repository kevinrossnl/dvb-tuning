"""What changed in cables.xml and terrestrial.xml (dvbgen/network_changes.py): cables-changes.json, terrestrial-changes.json,
their sections in CHANGES.md, and cables-provenance.json / terrestrial-provenance.json."""
import json

from dvbgen import __main__ as cli
from dvbgen import network_changes as netchanges
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder


def cab(name, *tps, key=None):
	return Network(key or "DE-" + name.lower().replace(" ", ""), name, "DEU", 9, [CableTransponder(*t) for t in tps])


OLD = [cab("Kabel A", (306000, 6900000, 5), (314000, 6900000, 5)), cab("Kabel B", (330000, 6875000, 3))]
NEW = [cab("Kabel A", (306000, 6900000, 5), (322000, 6900000, 5)), cab("Kabel C", (474000, 6900000, 5))]


def test_compare_names_new_removed_and_changed_networks_and_transponders():
	entries = netchanges.compare(OLD, NEW, CABLE)
	by = {e["name"]: e for e in entries}
	assert by["Kabel A"]["status"] == "changed" and by["Kabel A"]["new"] == ["322 MHz 6900 kS/s"]
	assert by["Kabel A"]["removed"] == ["314 MHz 6900 kS/s"]
	assert by["Kabel B"]["status"] == "removed" and by["Kabel C"]["status"] == "new"
	changed = netchanges.compare(OLD, [cab("Kabel A", (306000, 6900000, 3), (314000, 6900000, 5)), OLD[1]], CABLE)
	assert changed[0]["changed"] == ["306 MHz 6900 kS/s modulation QAM256 → QAM64"]
	assert netchanges.compare(OLD, OLD, CABLE) == []


def test_json_and_markdown():
	entries = netchanges.compare(OLD, NEW, CABLE)
	data = netchanges.as_json(entries, CABLE, generated="2026-12-14 12:00 UTC")
	assert data["format"] == 1 and data["delivery"] == "cable" and data["file"] == "cables.xml"
	assert data["counts"] == {"networks": 3, "new_networks": 1, "removed_networks": 1, "new_transponders": 2,
		"removed_transponders": 2, "changed_transponders": 0}
	assert data["summary"].startswith("3 providers changed")
	assert [n["name"] for n in data["networks"]] == ["Kabel A", "Kabel B", "Kabel C"]
	md = netchanges.markdown(entries, CABLE)
	assert md.startswith("## Cable (cables.xml)\n\n**3 providers changed") and "### Kabel A" in md and "- New: 322 MHz 6900 kS/s" in md
	assert netchanges.markdown([], TERRESTRIAL) == "## Terrestrial (terrestrial.xml)\n\nNo changes.\n"
	first = netchanges.as_json([], TERRESTRIAL, first=(3, 7))
	assert first["first_version"] and first["summary"] == "First version: 3 regions, 7 transponders."


def test_terrestrial_labels():
	old = [Network("GB-a", "A", "GBR", 5, [TerrestrialTransponder(474000000, 0)])]
	new = [Network("GB-a", "A", "GBR", 5, [TerrestrialTransponder(474000000, 1), TerrestrialTransponder(482000000, 0, plp_id=1)])]
	e = netchanges.compare(old, new, TERRESTRIAL)[0]
	assert e["new"] == ["482 MHz PLP 1"] and e["changed"] == ["474 MHz bandwidth 8 MHz → 7 MHz"]



def ter(key, *tps):
	return [Network(key, key, "GBR", 5, [TerrestrialTransponder(*t) if isinstance(t, tuple) else t for t in tps])]


def test_a_terrestrial_line_that_moved_within_the_tolerance_is_changed_not_removed_and_new():
	"""Ofcom gives the exact frequency: 474.167 MHz becomes 474.166667 MHz (333 Hz), 474 MHz becomes 474.166667 MHz
	(an offset of 1/6 MHz): one line with another frequency, not a removed and a new line."""
	e = netchanges.compare(ter("GB-a", (474167000, 0), (482000000, 0)), ter("GB-a", (474166667, 0), (482166667, 0)),
		TERRESTRIAL)[0]
	assert e["removed"] == [] and e["new"] == []
	assert e["changed"] == ["474.167 MHz frequency 474.167 → 474.166667 MHz", "482.167 MHz frequency 482 → 482.166667 MHz"]
	data = netchanges.as_json([e], TERRESTRIAL)
	assert data["counts"]["removed_transponders"] == 0 and data["counts"]["changed_transponders"] == 2
	assert data["networks"][0]["lines"][0] == "Changed: 474.167 MHz frequency 474.167 → 474.166667 MHz"


def test_moved_lines_pair_one_to_one_with_the_nearest_of_the_same_plp_and_other_values_are_named():
	old = ter("GB-a", (474000000, 0), (474900000, 0), (490000000, 0, 3, 5, 5, 4, 2, 4, 2, 1, 1), (506000000, 0))
	new = ter("GB-a", (474800000, 0), (490166667, 0, 3, 5, 5, 4, 2, 4, 2, 1, 2), (490166667, 1, 3, 5, 5, 4, 2, 4, 2, 1, 1),
		(507500000, 0))
	e = netchanges.compare(old, new, TERRESTRIAL)[0]
	# 474.8 pairs with 474.9 (nearest), not with 474; PLP 2 is another line than PLP 1; 1.5 MHz is too far
	assert e["changed"] == ["474.8 MHz frequency 474.9 → 474.8 MHz",
		"490.167 MHz PLP 1 frequency 490 → 490.166667 MHz, bandwidth 8 MHz → 7 MHz"]
	assert e["removed"] == ["474 MHz", "506 MHz"] and e["new"] == ["490.167 MHz PLP 2", "507.5 MHz"]


def test_a_cable_line_that_moved_or_got_another_symbol_rate_is_changed():
	e = netchanges.compare([cab("Kabel A", (306000, 6900000, 5), (314000, 6900000, 5))],
		[cab("Kabel A", (306125, 6875000, 5), (314000, 6900000, 5))], CABLE)[0]
	assert e["removed"] == [] and e["new"] == []
	assert e["changed"] == ["306 MHz 6875 kS/s frequency 306 → 306.125 MHz, symbol rate 6900 kS/s → 6875 kS/s"]


def test_the_terrestrial_label_rounds_to_the_kilohertz():
	assert TerrestrialTransponder(474166667).label() == "474.167 MHz"
	assert TerrestrialTransponder(474166000).label() == "474.166 MHz"
	assert TerrestrialTransponder(474999700, plp_id=1).label() == "475 MHz PLP 1"
	assert TerrestrialTransponder(474000400).label() == "474 MHz"


CABLES = """<?xml version="1.0" encoding="UTF-8"?>
<cables>
	<cable name="Kabel A" flags="9" countrycode="DEU">
		<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="5" />
		<transponder frequency="314000" symbol_rate="6900000" fec_inner="0" modulation="5" />
	</cable>
</cables>
"""


def test_command_networks_writes_changes_and_provenance(tmp_path):
	src = tmp_path / "cables.xml"
	src.write_text(CABLES)
	prev = tmp_path / "previous-cables.xml"
	prev.write_text(CABLES.replace('\t\t<transponder frequency="314000" symbol_rate="6900000" fec_inner="0" modulation="5" />\n', ""))
	changes_md = tmp_path / "CHANGES.md"
	changes_md.write_text("## Satellites (satellites.xml)\n\nNo changes.\n")
	args = ["networks", "--delivery", "cable", "--source", f"cablesxml:oe-alliance={src}:2", "--out", str(tmp_path / "out.xml"),
		"--previous", str(prev), "--changes-json", str(tmp_path / "cables-changes.json"), "--changes-md", str(changes_md),
		"--provenance", str(tmp_path / "cables-provenance.json")]
	assert cli.main(args) == 0
	data = json.loads((tmp_path / "cables-changes.json").read_text())
	assert data["counts"]["new_transponders"] == 1 and data["networks"][0]["lines"] == ["New: 314 MHz 6900 kS/s"]
	md = changes_md.read_text()
	assert md.index("## Satellites") < md.index("## Cable (cables.xml)") and "- New: 314 MHz 6900 kS/s" in md
	prov = json.loads((tmp_path / "cables-provenance.json").read_text())
	assert {(p["network"], p["name"], p["transponder"]) for p in prov} == {("DE-kabela", "Kabel A", "306 MHz 6900 kS/s"),
		("DE-kabela", "Kabel A", "314 MHz 6900 kS/s")}
	assert all(p["sources"] == ["oe-alliance"] for p in prov)
	# without a previous file: the first version
	args[args.index("--previous") + 1] = str(tmp_path / "missing.xml")
	assert cli.main(args) == 0
	assert json.loads((tmp_path / "cables-changes.json").read_text())["first_version"] is True


T2_VALUES = (3, 5, 5, 4, 2, 4, 2)  # constellation ... inversion: enigma2's "auto"


def test_lines_of_one_frequency_that_were_joined_are_not_removed():
	"""The lists of a whole country: a DVB-T and a DVB-T2 line of one frequency became one line "DVB-T or T2". The frequency
	is still there, so it is one changed line, and nothing is removed."""
	old = ter("AU-allchannelsscanlist", (177500000, 1, *T2_VALUES, 0), (177500000, 1, *T2_VALUES, 1), (184500000, 1), (191500000, 1))
	new = ter("AU-allchannelsscanlist", (177500000, 1, *T2_VALUES, -1), (184500000, 1))
	(e,) = netchanges.compare(old, new, TERRESTRIAL)
	assert e["changed"] == ["177.5 MHz system DVB-T → DVB-T/T2, lines 2 → 1"]
	assert e["removed"] == ["191.5 MHz"] and e["new"] == []  # a frequency that is gone is still removed
	data = netchanges.as_json([e], TERRESTRIAL)
	assert (data["counts"]["removed_transponders"], data["counts"]["changed_transponders"]) == (1, 1)
	(back,) = netchanges.compare(new, old, TERRESTRIAL)
	assert back["removed"] == [] and back["new"] == ["177.5 MHz", "191.5 MHz"]


def test_joined_lines_without_another_change():
	"""Three lines (two bandwidths, one of them twice) became the two that stay: one changed line, named once."""
	old = ter("CH-all", (658000000, 0), (658000000, 1), (658000000, 0, 1))
	(e,) = netchanges.compare(old, ter("CH-all", (658000000, 0), (658000000, 1)), TERRESTRIAL)
	assert (e["changed"], e["removed"], e["new"]) == (["658 MHz lines 3 → 2"], [], [])
	(e,) = netchanges.compare([cab("Kabel A", (306000, 6900000, 5), (306000, 6875000, 5))], [cab("Kabel A", (306000, 6900000, 5))], CABLE)
	assert (e["changed"], e["removed"]) == (["306 MHz 6900 kS/s lines 2 → 1"], [])


def test_another_plp_or_a_near_frequency_that_is_gone_is_removed():
	old = ter("AT-all", (474000000, 0), (474000000, 0, *T2_VALUES, 1, 1), (482000000, 0), (482166667, 0))
	(e,) = netchanges.compare(old, ter("AT-all", (474000000, 0), (482000000, 0)), TERRESTRIAL)
	assert e["removed"] == ["474 MHz PLP 1", "482.167 MHz"] and e["changed"] == []


def test_a_network_that_is_gone_is_removed():
	(e,) = netchanges.compare(ter("CH-all", (658000000, 0), (658000000, 1)), [], TERRESTRIAL)
	assert e["status"] == "removed" and len(e["removed"]) == 2 and e["changed"] == []
