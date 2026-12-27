"""Cable and terrestrial (dvbgen/networks.py, dvbgen/formats/networkxml.py, the enigma2 reader ports, the source readers and the
command "networks"). Provider and region names in these tests are invented or taken from the public source files."""
import json
import os
from datetime import date

import pytest

from dvbgen import __main__ as cli
from dvbgen.formats import enigma2, networkxml
from dvbgen import networks, outputs
from dvbgen.combine import DELIVERY_RULES, Config, combine, rules_for
from dvbgen.countries import ALPHA3, NO_COUNTRY, alpha2, alpha3, plugin
from dvbgen.model import CABLE, SATELLITE, TERRESTRIAL, CableTransponder, Network, Observation, TerrestrialTransponder
from dvbgen.sources import dtv_scan_tables, e2networks

CABLES_XML = """<?xml version="1.0" encoding="iso-8859-1"?>
<!-- invented example -->
<cables>
	<cable name="CableBruteforce Test" satfeed="true" flags="9">
		<transponder frequency="113000" symbol_rate="6900000" fec_inner="0" modulation="3" />
	</cable>
	<cable name="Kabel Musterstadt" satfeed="true" flags="9" countrycode="DEU">
		<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="5" />
		<transponder frequency="314000000" symbol_rate="6900000" fec_inner="0" modulation="5" />
	</cable>
	<cable name="Beispielnetz (AT)" flags="8" countrycode="AUT">
		<transponder frequency="330000" symbol_rate="6875000" fec_inner="0" modulation="3" />
	</cable>
</cables>
"""

TERRESTRIAL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<locations>
	<terrestrial name="Europe: DVB-T/T2 (Ch 21-22)" flags="5">
		<transponder centre_frequency="474000000" bandwidth="0" constellation="3" />
		<transponder centre_frequency="482000000" bandwidth="0" constellation="3" />
	</terrestrial>
	<terrestrial name="Winter Hill (Europe DVB-T/T2)" flags="5" countrycode="GBR">
		<transponder centre_frequency="474000000" bandwidth="0" constellation="3" />
		<transponder centre_frequency="498000000" bandwidth="0" constellation="3" system="1" plp_id="0" />
	</terrestrial>
</locations>
"""

DVB_T = """# location and provider: UK, Winter Hill
[C21]
	DELIVERY_SYSTEM = DVBT
	FREQUENCY = 474166000
	BANDWIDTH_HZ = 8000000
	CODE_RATE_HP = 3/5
	CODE_RATE_LP = NONE
	MODULATION = QAM/64
	TRANSMISSION_MODE = 8K
	GUARD_INTERVAL = 1/32
	HIERARCHY = NONE
	INVERSION = AUTO

[C24 T2]
	DELIVERY_SYSTEM = DVBT2
	FREQUENCY = 498000000
	BANDWIDTH_HZ = 8000000
	MODULATION = QAM/256
	STREAM_ID = 4294967295
"""

DVB_C = """# Kabel Musterstadt (invented)
[CHANNEL]
	DELIVERY_SYSTEM = DVBC/ANNEX_A
	FREQUENCY = 306000000
	SYMBOL_RATE = 6900000
	INNER_FEC = NONE
	MODULATION = QAM/256
	INVERSION = AUTO

[CHANNEL]
	DELIVERY_SYSTEM = DVBC/ANNEX_A
	FREQUENCY = 322000000
	SYMBOL_RATE = 6900000
	INNER_FEC = NONE
	MODULATION = QAM/256
	INVERSION = AUTO
"""


def files(tmp_path):
	(tmp_path / "cables.xml").write_bytes(CABLES_XML.encode("iso-8859-1"))
	(tmp_path / "terrestrial.xml").write_text(TERRESTRIAL_XML, encoding="utf-8")
	dtv = tmp_path / "dtv"
	(dtv / "dvb-c").mkdir(parents=True)
	(dtv / "dvb-t").mkdir()
	(dtv / "dvb-c" / "de-Kabel_Musterstadt").write_text(DVB_C, encoding="utf-8")
	(dtv / "dvb-t" / "uk-WinterHill").write_text(DVB_T, encoding="utf-8")
	(dtv / "dvb-t" / "auto-Default").write_text(DVB_T.replace("DVBT2", "DVBT"), encoding="utf-8")
	(dtv / "dvb-t" / "zz-Nowhere").write_text(DVB_T, encoding="utf-8")  # not a country: left out
	return tmp_path


# --- countries and network keys ---

def test_alpha3_table_is_complete_and_matches_the_plugin_countries():
	assert len(ALPHA3) == 250 and set(ALPHA3.values()) == set(plugin.COUNTRIES)  # the 249 of ISO 3166-1 and XK
	assert alpha2("DEU") == "DE" and alpha2("gbr") == "GB" and alpha2("uk") == "GB" and alpha2("se") == "SE"
	assert alpha2("Deutschland") == "DE" and alpha2("") is None and alpha2("XYZ") is None
	assert alpha3("NL") == "NLD" and alpha3(NO_COUNTRY) == ""


def test_kosovo_is_a_country_of_the_lists():
	"""XK and XKX are no codes of ISO 3166-1, so they are added to the table (dvbgen/countries.py)."""
	assert alpha2("XKX") == alpha2("xk") == alpha2("Kosovo") == "XK" and alpha3("XK") == "XKX"
	assert plugin.name("XK") == "Kosovo" and networks.network_key("XK", "Kosovo: channels in use") == "XK-allchannelsinuse"


@pytest.mark.parametrize("country,name,key", [
	("GB", "Winter Hill (Europe DVB-T/T2)", "GB-winterhill"),
	("GB", "WinterHill", "GB-winterhill"),
	("IE", "Cork, (Bandon, Europe DVB-T)", "IE-corkbandon"),
	("RU", "Russia, Volgodonsk: DVB-T/T2", "RU-volgodonsk"),
	("PL", "Polska, Bialystok (Europe DVB-T/T2)", "PL-bialystok"),
	("IT", "Italia (Europe DVB-T/T2)", "IT-italia"),
	("AT", "Beispielnetz (AT)", "AT-beispielnetz"),
	("DE", "Kabel Musterstadt", "DE-kabelmusterstadt"),
	(None, "Europe: DVB-T/T2 (Ch 21-22)", "XX-europech2122"),
], ids=lambda v: str(v)[:30])
def test_network_key(country, name, key):
	assert networks.network_key(country, name) == key


def test_the_note_of_a_start_frequency_is_in_the_name_and_not_in_the_key():
	assert networks.start_name("Glenten") == "Glenten (start frequency)"
	assert networks.network_key("DK", "Glenten (start frequency)") == networks.network_key("DK", "Glenten") == "DK-glenten"
	assert networks.network_key("MC", networks.start_name("Monaco Telecom")) == "MC-monacotelecom"


def test_clean_region_removes_the_system_notes():
	assert networks.clean_region("Cork, (Bandon, Europe DVB-T)") == "Cork, (Bandon)"
	assert networks.clean_region("Canberra (Australia DVB-T)") == "Canberra"
	assert networks.clean_region("Noord Holland (Europe DVB-T2)") == "Noord Holland"


# --- enigma2 reader ports ---

def test_read_cables_as_enigma2():
	r = enigma2.read_cables(CABLES_XML.encode("iso-8859-1"))
	assert [n[0] for n in r.networks] == ["CableBruteforce Test", "Kabel Musterstadt", "Beispielnetz (AT)"]
	assert r.networks[1] == ("Kabel Musterstadt", 9, "DEU") and r.networks[0][2] == ""
	tps = r.transponders["Kabel Musterstadt"]
	assert tps[1]["frequency"] == 314000  # Hz divided down to 6 digits (kHz), as enigma2 does
	assert tps[0] == {"frequency": 306000, "symbol_rate": 6900000, "modulation": 5, "fec_inner": 0, "inversion": 2, "system": 0}
	assert any("satfeed" in p for p in r.problems)  # enigma2 does not read it


def test_read_cables_drops_and_defaults_like_enigma2():
	text = ('<cables><cable flags="1"><transponder frequency="1" symbol_rate="1"/></cable>'
		'<cable name="A"><transponder frequency="306000" symbol_rate="0"/><transponder frequency="306000" symbol_rate="6900000" modulation="5.0"/></cable>'
		'<cable name="A" countrycode=""><transponder frequency="314000" symbol_rate="6900000" x="1"/></cable></cables>')
	r = enigma2.read_cables(text)
	assert [n[0] for n in r.networks] == ["A", "A"]  # the one without a name is skipped
	assert r.transponders["A"] == [{"frequency": 314000, "symbol_rate": 6900000, "modulation": 3, "fec_inner": 0, "inversion": 2, "system": 0}]
	joined = " | ".join(r.problems)
	for part in ("no name", "drops it", "modulation='5.0' is not a whole number", "name used before", "empty countrycode", "'x' is ignored"):
		assert part in joined


def test_read_terrestrials_as_enigma2():
	text = ('<locations><terrestrial name="T" countrycode="GBR"><transponder centre_frequency="474000000" bandwidth="0"/>'
		'<transponder centre_frequency="482000000" bandwidth="9" code_rate_hp="8" code_rate_lp="7" system="1" plp_id="2"/>'
		'<transponder bandwidth="1"/></terrestrial></locations>')
	r = enigma2.read_terrestrials(text)
	a, b = r.transponders["T"]
	assert a["bandwidth"] == 8000000 and a["system"] == -1 and a["constellation"] == 3 and a["code_rate_hp"] == 5
	assert b["bandwidth"] == 0 and b["code_rate_hp"] == 5 and b["code_rate_lp"] == 7 and b["plp_id"] == 2  # 8 > FEC_8_9: auto
	assert any("drops it" in p for p in r.problems)
	assert enigma2.READERS[TERRESTRIAL] is enigma2.read_terrestrials and enigma2.READERS[CABLE] is enigma2.read_cables


def test_unreadable_file_raises():
	with pytest.raises(ValueError, match="can not read"):
		enigma2.read_cables(b"<cables><cable")


# --- writers ---

def test_writers_use_the_oe_alliance_layout_and_read_back_as_meant():
	cab = [Network("DE-x", 'A "B" & C', "DEU", 9, [CableTransponder(306000, 6900000, 5), CableTransponder(314000, 6900000, 5, inversion=0, system=1)])]
	text = networkxml.format_cables(cab, header="File created on test")
	assert '<cables>\n\t<cable name="A &quot;B&quot; &amp; C" flags="9" countrycode="DEU">\n' in text
	assert '\t\t<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="5" />' in text
	assert 'inversion="0" system="1" />' in text and "satfeed" not in text
	assert enigma2.compare_networks(enigma2.read_cables(text), cab) == [] and enigma2.read_cables(text).problems == []
	ter = [Network("XX-y", "Any", "", 5, [TerrestrialTransponder(474000000, bandwidth=0), TerrestrialTransponder(498000000, 0, 4, system=1, plp_id=3)])]
	text = networkxml.format_terrestrial(ter, header="File created on test")
	assert '<locations>\n\t<terrestrial name="Any" flags="5">\n' in text
	assert '<transponder centre_frequency="474000000" bandwidth="0" constellation="3" />' in text
	assert 'constellation="4" system="1" plp_id="3" />' in text
	assert enigma2.compare_networks(enigma2.read_terrestrials(text), ter) == []
	back = networkxml.parse_layout(text, TERRESTRIAL)
	assert back[0].transponders == ter[0].transponders and back[0].key == "XX-any"


def test_compare_networks_finds_differences():
	ter = [Network("GB-a", "A", "GBR", 5, [TerrestrialTransponder(474000000, bandwidth=0, code_rate_hp=8)])]
	text = networkxml.format_terrestrial(ter)
	assert enigma2.compare_networks(enigma2.read_terrestrials(text), ter) == []  # 8 is expected as auto
	other = [Network("GB-a", "A", "GBR", 1, [TerrestrialTransponder(482000000)]), Network("GB-b", "B", "GBR", 5, [])]
	problems = " | ".join(enigma2.compare_networks(enigma2.read_terrestrials(text), other))
	assert "flags/countrycode" in problems and "B: enigma2 does not find" in problems and "as meant not read" in problems


def test_outputs_know_cable_and_terrestrial():
	assert outputs.output_for(CABLE).filename == "cables.xml" and outputs.output_for(TERRESTRIAL).filename == "terrestrial.xml"
	assert outputs.output_for(CABLE).enigma2_read is enigma2.read_cables


def test_delivery_of_by_root_element():
	assert networkxml.delivery_of(CABLES_XML.encode("iso-8859-1")) == CABLE
	assert networkxml.delivery_of(TERRESTRIAL_XML) == TERRESTRIAL
	assert networkxml.delivery_of('<?xml version="1.0"?>\n<satellites>') == SATELLITE


# --- source readers ---

def test_enigma2_sources_give_observations_with_networks(tmp_path):
	files(tmp_path)
	obs = e2networks.cables(str(tmp_path / "cables.xml"), "oe-alliance")
	assert {o.network for o in obs} == {"XX-cablebruteforcetest", "DE-kabelmusterstadt", "AT-beispielnetz"}
	assert all(o.delivery == CABLE and o.flags is not None for o in obs)
	ter = e2networks.terrestrial(str(tmp_path / "terrestrial.xml"), "oe-alliance")
	assert {o.network for o in ter} == {"XX-europech2122", "GB-winterhill"} and ter[0].satellite.startswith("Europe")


def test_dtv_scan_tables_cable_and_terrestrial(tmp_path):
	files(tmp_path)
	cab = dtv_scan_tables.cable_observations(str(tmp_path / "dtv"), "dtv-scan-tables")
	# INNER_FEC NONE: auto, like the "none" of every other source (model.cable_fec)
	assert [o.transponder for o in cab] == [CableTransponder(306000, 6900000, 5, 0, 2, 0), CableTransponder(322000, 6900000, 5, 0, 2, 0)]
	assert cab[0].network == "DE-kabelmusterstadt" and cab[0].satellite == "Kabel Musterstadt"
	ter = dtv_scan_tables.terrestrial_observations(str(tmp_path / "dtv"), "dtv-scan-tables")
	# zz- is no country; auto-Default is a generic list of every channel, no transmitter: left out, as every
	# terrestrial auto-* list of no country
	assert {o.network for o in ter} == {"GB-winterhill"}
	wh = [o.transponder for o in ter if o.network == "GB-winterhill"]
	assert wh[0] == TerrestrialTransponder(474166000, 0, 2, 5, 5, 0, 1, 0, 2, 0, 0)  # FEC 3/5 -> auto, as enigma2 reads it
	assert wh[1].system == 1 and wh[1].plp_id == 0 and wh[1].constellation == 4  # STREAM_ID 4294967295: no PLP
	assert dtv_scan_tables.network_of("auto-Australia")[0] == "AU-allchannelsscanlist"  # every channel: a scan list
	assert dtv_scan_tables.network_of("auto-With167kHzOffsets")[0].startswith("XX-")


def test_cable_fec_of_the_tuxbox_lists_and_none_are_auto(tmp_path):
	"""fec_inner 9 of oe-alliance/OpenPLi is the Linux DVB API's FEC_AUTO, not enigma2's 9/10; none (15) is auto too:
	DVB-C has no inner code rate and enigma2 tunes 0 and 15 with FEC_AUTO. Nothing else changes."""
	from dvbgen.model import cable_fec
	assert [cable_fec(v, tuxbox_list=True) for v in (0, 3, 5, 9, 15)] == [0, 3, 5, 0, 0]
	assert [cable_fec(v) for v in (0, 3, 9, 15)] == [0, 3, 9, 0]  # a receiver's 9 is what its NIT said
	(tmp_path / "c.xml").write_text(CABLES_XML.replace('fec_inner="0" modulation="5"', 'fec_inner="9" modulation="5"')
		.replace('fec_inner="0" modulation="3"', 'fec_inner="15" modulation="3"'), encoding="iso-8859-1")
	obs = e2networks.cables(str(tmp_path / "c.xml"), "oe-alliance")
	assert {o.transponder.fec_inner for o in obs} == {0}
	(tmp_path / "t.xml").write_text(TERRESTRIAL_XML.replace('constellation="3" />', 'constellation="3" code_rate_hp="9" />'), encoding="utf-8")
	assert {o.transponder.code_rate_hp for o in e2networks.terrestrial(str(tmp_path / "t.xml"), "oe-alliance")} == {5}  # enigma2: >8/9 auto


def test_tuxbox_fec_and_dtv_none_are_no_conflict(tmp_path):
	files(tmp_path)
	(tmp_path / "c.xml").write_text(CABLES_XML.replace('fec_inner="0"', 'fec_inner="9"'), encoding="iso-8859-1")
	obs = e2networks.cables(str(tmp_path / "c.xml"), "oe-alliance") + dtv_scan_tables.cable_observations(str(tmp_path / "dtv"), "dtv-scan-tables")
	result = networks.combine(obs, CABLE, Config(weights={"oe-alliance": 1.5}))
	shared = [c for c in result.clusters if len({o.source for o in c.observations}) == 2]
	assert shared and all("fec_inner" not in c.conflicts for c in shared)
	assert all(tp.fec_inner == 0 for net in result.networks for tp in net.transponders)
	assert 'fec_inner="9"' not in networkxml.format_cables(result.networks)


# --- combine ---

def ter(source, network, mhz, **kw):
	return Observation(source, 0, network, TerrestrialTransponder(int(mhz * 1000000), **kw), delivery=TERRESTRIAL, network=network)


def test_rules_exist_for_every_delivery_system_and_combine_stays_satellite():
	assert set(DELIVERY_RULES) == {SATELLITE, CABLE, TERRESTRIAL, "atsc"}
	assert rules_for(CABLE).TOLERANCE_KHZ == 1000
	with pytest.raises(ValueError, match="dvbgen.networks.combine"):
		combine([ter("a", "GB-x", 474)], Config(min_sources=1))


def test_one_open_source_is_enough_and_sources_are_voted_together():
	obs = [ter("oe", "GB-a", 474, system=-1), ter("dtv", "GB-a", 474.166, system=0, bandwidth=0), ter("dtv", "GB-a", 498),
		ter("dtv", "GB-b", 506)]
	r = networks.combine(obs, TERRESTRIAL, Config(weights={"oe": 1.5}))
	a = next(n for n in r.networks if n.key == "GB-a")
	assert [t.centre_frequency for t in a.transponders] == [474000000, 498000000]  # 474 and 474.166 are one line
	assert a.transponders[0].system == -1  # the heavier source wins
	assert a.countrycode == "GBR" and a.flags == networks.DEFAULT_FLAGS[TERRESTRIAL]
	c = next(c for c in r.clusters if c.position == "GB-a" and len(c.observations) == 2)
	assert set(c.conflicts) == {"centre_frequency", "system", "bandwidth"}


def test_receivers_alone_need_two_accounts():
	obs = [ter("anna/box", "DE-a", 474), ter("anna/box2", "DE-a", 474), ter("bert/box", "DE-b", 482), ter("carl/box", "DE-b", 482)]
	groups = {o.source: "receivers" for o in obs}
	r = networks.combine(obs, TERRESTRIAL, Config(groups=groups))
	assert [n.key for n in r.networks] == ["DE-b"]


def test_duplicates_order_names_and_flags():
	obs = [ter("oe", "XX-europe", 474), ter("oe", "XX-europe", 474), ter("oe", "SE-a", 474), ter("oe", "AT-a", 474),
		ter("dtv", "DE-a", 482)]
	for o in obs:
		o.satellite = "Same"
	obs[2].flags = 1
	r = networks.combine(obs, TERRESTRIAL)
	assert r.duplicates == 1
	assert [n.key for n in r.networks] == ["XX-europe", "AT-a", "DE-a", "SE-a"]  # any country first, then by alpha-3
	assert [n.name for n in r.networks] == ["Same (XX-europe)", "Same (AT)", "Same (DE)", "Same (SE)"]
	assert r.networks[-1].flags == 1


def test_mixed_delivery_or_missing_network_is_refused():
	with pytest.raises(ValueError, match="without a network"):
		networks.combine([Observation("a", 0, "x", TerrestrialTransponder(474000000), delivery=TERRESTRIAL)], TERRESTRIAL)
	with pytest.raises(ValueError, match="in the cable networks"):
		networks.combine([ter("a", "GB-x", 474)], CABLE)


# --- retention ---

def test_a_line_that_leaves_stays_for_the_days_like_a_satellite_transponder():
	old = [Network("DE-a", "A", "DEU", 5, [TerrestrialTransponder(474000000), TerrestrialTransponder(482000000)]),
		Network("DE-b", "B", "DEU", 5, [TerrestrialTransponder(490000000)])]
	new = [Network("DE-a", "A", "DEU", 5, [TerrestrialTransponder(474100000)])]
	nets, state, kept, removed = networks.retain(old, new, TERRESTRIAL, {}, 3, date(2026, 12, 1))
	assert [len(n.transponders) for n in nets] == [2, 1] and len(kept) == 2 and not removed
	nets, state, kept, removed = networks.retain(old, new, TERRESTRIAL, state, 3, date(2026, 12, 1))
	assert kept[0]["days"] == 1  # the same day counts once
	nets, state, kept, removed = networks.retain(old, new, TERRESTRIAL, state, 3, date(2026, 12, 2))
	nets, state, kept, removed = networks.retain(old, new, TERRESTRIAL, state, 3, date(2026, 12, 3))
	assert len(removed) == 2 and [n.key for n in nets] == ["DE-a"] and state["missing"] == []


# --- command line and report ---

def test_command_networks_end_to_end(tmp_path):
	files(tmp_path)
	out = tmp_path / "out"
	out.mkdir()
	report = out / "README.md"
	report.write_text("# Report\n", encoding="utf-8")
	args = ["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={tmp_path / 'terrestrial.xml'}:1.5",
		"--source", f"dtv-t:dtv-scan-tables={tmp_path / 'dtv'}", "--out", str(out / "terrestrial.xml"), "--report", str(report),
		"--per-source", str(out / "sources" / "terrestrial")]
	assert cli.main(args) == 0
	nets = networkxml.read(str(out / "terrestrial.xml"), TERRESTRIAL)
	assert [n.key for n in nets] == ["XX-europech2122", "GB-winterhill"]  # XX-default of dtv-scan-tables left out
	wh = nets[-1]
	assert wh.name == "Winter Hill (Europe DVB-T/T2)" and [t.centre_frequency for t in wh.transponders] == [474000000, 498000000]
	text = report.read_text(encoding="utf-8")
	assert "## Terrestrial (terrestrial.xml)" in text and "### Terrestrial: sources disagree" in text
	assert "[sources/terrestrial/dtv-scan-tables.xml](sources/terrestrial/dtv-scan-tables.xml)" in text and "GPL-2.0" in text
	assert sorted(os.listdir(out / "sources" / "terrestrial")) == ["dtv-scan-tables.xml"]
	# the next day with a source missing: its lines are kept, with a state
	args2 = ["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={tmp_path / 'terrestrial.xml'}:1.5",
		"--out", str(out / "t2.xml"), "--previous", str(out / "terrestrial.xml"), "--state-out", str(out / "state.json"), "--report", str(report)]
	assert cli.main(args2) == 0
	state = json.loads((out / "state.json").read_text(encoding="utf-8"))
	assert not state["kept"]  # Winter Hill still has its lines from oe-alliance; nothing came from dtv-scan-tables alone
	assert len(networkxml.read(str(out / "t2.xml"), TERRESTRIAL)) == 2


def test_check_enigma2_parse_script_reads_cables_and_terrestrial(tmp_path):
	import subprocess
	import sys
	root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	good = tmp_path / "cables.xml"
	good.write_text(networkxml.format_cables([Network("DE-a", "A", "DEU", 9, [CableTransponder(306000, 6900000, 5)])]), encoding="utf-8")
	run = subprocess.run([sys.executable, os.path.join(root, "scripts", "checks", "enigma2_parse.py"), str(good)], capture_output=True, text=True)
	assert run.returncode == 0 and "1 networks and 1 transponders exactly as meant" in run.stdout
	bad = tmp_path / "terrestrial.xml"
	bad.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n\t<terrestrial name="A" flags="5">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" constellation="3" satfeed="1" />\n\t</terrestrial>\n</locations>\n', encoding="utf-8")
	run = subprocess.run([sys.executable, os.path.join(root, "scripts", "checks", "enigma2_parse.py"), str(bad)], capture_output=True, text=True)
	assert run.returncode == 1 and "ignored by enigma2" in run.stdout


def test_the_layout_reader_ignores_unknown_attributes_and_explains_a_missing_one():
	"""Found by tests/generator/test_parser_properties.py: an unknown attribute or a missing frequency raised TypeError (from the
	dataclass) instead of an explained ValueError."""
	from dvbgen.formats import networkxml
	head = '<cables>\n\t<cable name="X" flags="9">\n'
	nets = networkxml.parse_layout(head + '\t\t<transponder frequency="474000" symbol_rate="6900000" satfeed="1" />\n', "cable")
	assert [t.frequency for t in nets[0].transponders] == [474000]
	with pytest.raises(ValueError, match="line 3: transponder without frequency"):
		networkxml.parse_layout(head + '\t\t<transponder symbol_rate="6900000" />\n', "cable")


def test_network_key_keeps_letters_that_have_no_ascii_form_and_a_generic_rest_gets_its_words_back():
	"""ß, æ, ø, ł ... are written out (they fell away before: "Booßen" was DE-booen); umlauts stay as before (ä -> a, so
	the keys of the existing sources keep matching). When taking out the country and the system notes leaves only a
	generic word ("HD", "Telecom") or nothing, the name keeps them."""
	assert networks.network_key("DE", "Booßen") == "DE-boossen"
	assert networks.network_key("DE", "Großenbroderfähre") == "DE-grossenbroderfahre"
	assert networks.network_key("DK", "Søndersø Kabel-TV") == "DK-sonderso" + "kabeltv"
	assert networks.network_key("PL", "Łódź") == "PL-lodz"
	assert networks.network_key("DE", "DVB-T2 HD") == "DE-dvbt2hd"
	assert networks.network_key("MC", "Monaco Telecom") == "MC-monacotelecom"
	# unchanged: a clear rest, the country taken out, umlauts as before
	assert networks.network_key("BE", "VOO-Belgium") == "BE-voo"
	assert networks.network_key("GB", "Winter Hill (Europe DVB-T/T2)") == "GB-winterhill"
	assert networks.network_key("AT", "All") == "AT-all"
	assert networks.network_key("SE", "Hörby") == "SE-horby"
	assert networks.network_key(None, "CableBruteforce All") == "XX-cablebruteforceall"


def test_retention_pairs_lines_one_to_one():
	"""Two lines of the previous file on nearly the same frequency, one or both gone:
	each gone line stays, and kept counts the lines added back."""
	old = [Network("DE-a", "A", "DEU", 9, [CableTransponder(346000, 6900000), CableTransponder(346250, 6111000)])]
	for new_tps, gone in (([CableTransponder(346000, 6900000)], 1), ([CableTransponder(600000, 6900000)], 2)):
		new = [Network("DE-a", "A", "DEU", 9, new_tps)]
		nets, state, kept, removed = networks.retain(old, new, CABLE, {}, 3, date(2026, 12, 1))
		assert len(kept) == gone == len(state["missing"])
		assert len(nets[0].transponders) == len(new_tps) + gone
		assert {(t.frequency, t.symbol_rate) for t in old[0].transponders} <= {(t.frequency, t.symbol_rate) for t in nets[0].transponders}


# --- frequencies outside the broadcasting bands ---

DVB_T_OUT_OF_BAND = """# location and provider: Croatia, all (the unit error of dtv-scan-tables' hr-All)
[CHANNEL]
	DELIVERY_SYSTEM = DVBT
	FREQUENCY = 6180000
	BANDWIDTH_HZ = 8000000

[CHANNEL]
	DELIVERY_SYSTEM = DVBT
	FREQUENCY = 474000000
	BANDWIDTH_HZ = 8000000

[CHANNEL]
	DELIVERY_SYSTEM = DVBT
	FREQUENCY = 1645032704
	BANDWIDTH_HZ = 8000000

[CHANNEL]
	DELIVERY_SYSTEM = DVBT
	FREQUENCY = 52500000
	BANDWIDTH_HZ = 8000000
"""


def test_dtv_scan_tables_skips_and_counts_lines_outside_the_bands(tmp_path):
	"""A 6.18 MHz (or 1645 MHz) line of dtv-scan-tables is left out by the reader and counted, so the source file alone
	can not stop a run; a line in VHF band I (52.5 MHz) is a real channel and stays."""
	dtv = tmp_path / "dtv"
	(dtv / "dvb-t").mkdir(parents=True)
	(dtv / "dvb-t" / "hr-All").write_text(DVB_T_OUT_OF_BAND, encoding="utf-8")
	(dtv / "dvb-c").mkdir()
	(dtv / "dvb-c" / "de-Kabel_Musterstadt").write_text(DVB_C.replace("322000000", "1100000000"), encoding="utf-8")
	ter = dtv_scan_tables.terrestrial_observations(str(dtv), "dtv-scan-tables")
	assert [o.transponder.centre_frequency for o in ter] == [474000000, 52500000]
	assert [o.index for o in ter] == [0, 1]
	skipped = dtv_scan_tables.out_of_band("dtv-scan-tables", TERRESTRIAL)
	assert [f for f, _label in skipped] == ["hr-All", "hr-All"] and "6.18 MHz" in skipped[0][1]
	cab = dtv_scan_tables.cable_observations(str(dtv), "dtv-scan-tables")
	assert [o.transponder.frequency for o in cab] == [306000]
	assert len(dtv_scan_tables.out_of_band("dtv-scan-tables", CABLE)) == 1
	# the command networks names them in the report and publishes the rest
	out = tmp_path / "out"
	out.mkdir()
	report = out / "README.md"
	assert cli.main(["networks", "--delivery", "terrestrial", "--source", f"dtv-t:dtv-scan-tables={dtv}",
		"--out", str(out / "terrestrial.xml"), "--report", str(report)]) == 0
	text = report.read_text(encoding="utf-8")
	assert "outside the broadcasting bands" in text and "dtv-scan-tables: 2" in text and "hr-All 6.18 MHz" in text
	assert [t.centre_frequency for n in networkxml.read(str(out / "terrestrial.xml"), TERRESTRIAL) for t in n.transponders] \
		== [52500000, 474000000]


def test_retention_does_not_keep_a_line_outside_the_bands():
	"""A line of the previous file outside the bands (published before the check existed) leaves at once: kept for the
	retention days it would stop every publication."""
	old = [Network("HR-all", "All (HR)", "HRV", 5, [TerrestrialTransponder(6180000), TerrestrialTransponder(474000000)])]
	new = [Network("HR-all", "All (HR)", "HRV", 5, [TerrestrialTransponder(482000000)])]
	nets, state, kept, removed = networks.retain(old, new, TERRESTRIAL, {}, 3, date(2026, 12, 18))
	assert [t.centre_frequency for t in nets[0].transponders] == [474000000, 482000000]
	assert [k["transponder"] for k in kept] == ["474 MHz"] and [r["transponder"] for r in removed] == ["6.18 MHz"]
	assert all(m["transponder"]["centre_frequency"] != 6180000 for m in state["missing"])


# --- a line without a PLP and a line with one on the same channel ---

def test_a_line_without_plp_joins_the_line_with_a_stated_plp():
	"""Sweden, Orebro Lockhyttan (results of 2026-12-18): "506 MHz PLP 1" of oe-alliance and "506 MHz" of
	dtv-scan-tables (no STREAM_ID) were two lines. One line now, PLP 1, both sources in the provenance."""
	a = ter("oe-alliance", "SE-orebrolockhyttan", 506, plp_id=1, system=1)
	b = ter("dtv-scan-tables", "SE-orebrolockhyttan", 506, system=1)
	b.unstated = ("plp_id",)
	r = networks.combine([a, b], TERRESTRIAL, Config(weights={"oe-alliance": 1.5}))
	assert [(t.centre_frequency, t.plp_id) for n in r.networks for t in n.transponders] == [(506000000, 1)]
	c = next(c for c in r.clusters if c.included)
	assert sorted(c.sources) == ["dtv-scan-tables", "oe-alliance"] and c.provenance["plp_id"] == ["oe-alliance"]
	assert "plp_id" not in c.conflicts
	# the stated PLP wins also against a heavier source without one
	r = networks.combine([a, b], TERRESTRIAL, Config(weights={"dtv-scan-tables": 3}))
	assert [t.plp_id for n in r.networks for t in n.transponders] == [1]
	# the file of the source without a PLP still shows none
	assert [t.plp_id for t in networks.networks_of(r, "dtv-scan-tables")[0].transponders] == [0]


def test_two_stated_plps_on_one_frequency_stay_two_lines():
	a = ter("oe-alliance", "RU-krasnodar", 618, plp_id=0, system=1)
	b = ter("dtv-scan-tables", "RU-krasnodar", 618, plp_id=1, system=1)
	r = networks.combine([a, b], TERRESTRIAL, Config(weights={"oe-alliance": 1.5}))
	assert [(t.centre_frequency, t.plp_id) for n in r.networks for t in n.transponders] == [(618000000, 0), (618000000, 1)]


def test_a_line_without_plp_stays_apart_when_the_plp_is_not_clear():
	"""Two other PLPs on the channel (no way to tell which one), or its own source lists a PLP there too (the line
	without one is the other PLP of a multi-PLP channel): it is not merged."""
	lone = ter("dtv-scan-tables", "RU-a", 618, system=1)
	lone.unstated = ("plp_id",)
	two = [ter("oe-alliance", "RU-a", 618, plp_id=1, system=1), ter("oe-alliance", "RU-a", 618, plp_id=2, system=1)]
	r = networks.combine(two + [lone], TERRESTRIAL, Config(weights={"oe-alliance": 1.5}))
	assert sorted(t.plp_id for n in r.networks for t in n.transponders) == [0, 1, 2]
	own = ter("dtv-scan-tables", "RU-a", 618, plp_id=1, system=1)
	r = networks.combine([lone, own, ter("oe-alliance", "RU-a", 618, plp_id=1, system=1)], TERRESTRIAL,
		Config(weights={"oe-alliance": 1.5}))
	assert sorted(t.plp_id for n in r.networks for t in n.transponders) == [0, 1]


def test_dtv_scan_tables_states_a_plp_only_with_a_stream_id(tmp_path):
	files(tmp_path)
	(tmp_path / "dtv" / "dvb-t" / "uk-WinterHill").write_text(DVB_T + "\n[C30 T2]\n\tDELIVERY_SYSTEM = DVBT2\n"
		"\tFREQUENCY = 546000000\n\tSTREAM_ID = 0\n", encoding="utf-8")
	ter_obs = [o for o in dtv_scan_tables.terrestrial_observations(str(tmp_path / "dtv"), "dtv-scan-tables")
		if o.network == "GB-winterhill"]
	assert [("plp_id" in o.unstated) for o in ter_obs] == [True, True, False]  # none, 4294967295 (none), 0


def test_generic_terrestrial_lists_of_dtv_scan_tables_are_left_out(tmp_path):
	"""auto-Default and auto-With167kHzOffsets list every channel of a band (with and without offsets): generic scan
	lists, no transmitters, which only dtv-scan-tables gave (212 lines on 2026-12-21). Left out and counted; a
	country auto-* list (auto-Australia, its scan list) and the generic lists of oe-alliance stay."""
	dtv = tmp_path / "dvb-t"
	dtv.mkdir()
	for name in ("auto-Default", "auto-With167kHzOffsets", "auto-Australia"):
		(dtv / name).write_text(DVB_T.replace("DVBT2", "DVBT"), encoding="utf-8")
	ter = dtv_scan_tables.terrestrial_observations(str(tmp_path), "dtv-scan-tables")
	assert {o.network for o in ter} == {"AU-allchannelsscanlist"}  # a country auto list: its scan list
	assert dtv_scan_tables.generic_left_out("dtv-scan-tables") == ["auto-Default", "auto-With167kHzOffsets"]


def test_all_regions_of_oe_alliance_is_the_scan_list_of_the_country(tmp_path):
	"""The "All regions, <country>" lists of oe-alliance have every channel of a country, as "<cc>-All" of dtv-scan-tables:
	one scan list per country with both, no confirmation, and Brazil's ISDB-T list and "Italia" (channels 21-49) under their
	own names too; a list of no country and a real region stay as they are."""
	from dvbgen import networks as nw
	from dvbgen.sources import e2networks
	names = [("All regions, Denmark, (Europe DVB-T/T2)", "DNK"), ("All regions, Republic of Ireland, (Europe DVB-T/T2)", "IRL"),
		("All Regions, New Zealand, (Europe DVB-T/T2)", "NZL"), ("Brazil, All Regions. ISDB-T Frequencies", "BRA"),
		("Italia (Europe DVB-T/T2)", "ITA"), ("All regions", ""), ("Copenhagen (Europe DVB-T/T2)", "DNK")]
	xml = tmp_path / "terrestrial.xml"
	xml.write_text("<locations>\n" + "".join(f'\t<terrestrial name="{n}" flags="5"' + (f' countrycode="{c}"' if c else "")
		+ '>\n\t\t<transponder centre_frequency="474000000" bandwidth="0" constellation="3" />\n\t</terrestrial>\n'
		for n, c in names) + "</locations>\n", encoding="utf-8")
	oe = e2networks.terrestrial(str(xml), "oe-alliance")
	assert [(o.network, o.scan_list) for o in oe] == [("DK-allchannelsscanlist", True), ("IE-allchannelsscanlist", True),
		("NZ-allchannelsscanlist", True), ("BR-allchannelsscanlist", True),
		("IT-allchannelsscanlist", True), ("XX-allregions", False), ("DK-copenhagen", False)]
	assert oe[0].satellite == "Denmark: all possible channels" and oe[3].satellite == "Brazil: all possible channels"
	assert oe[4].satellite == "Italy: all possible channels"
	dtv = tmp_path / "dvb-t"
	dtv.mkdir()
	(dtv / "dk-All").write_text(DVB_T.replace("DVBT2", "DVBT"), encoding="utf-8")
	result = nw.combine(oe + dtv_scan_tables.terrestrial_observations(str(tmp_path), "dtv-scan-tables"), TERRESTRIAL)
	assert [n.name for n in result.networks if n.key == "DK-allchannelsscanlist"] == ["Denmark: all possible channels"]
	assert not [n for n in result.networks if n.key.endswith("-allregions") and not n.key.startswith("XX")]


def test_the_two_lists_of_every_channel_of_italy_are_one_and_no_channel_is_lost(tmp_path):
	"""oe-alliance's "Italia" and it-All of dtv-scan-tables: one region with the channels of both, each only once."""
	from dvbgen import networks as nw
	from dvbgen.sources import e2networks
	xml = tmp_path / "terrestrial.xml"
	xml.write_text('<locations>\n\t<terrestrial name="Italia (Europe DVB-T/T2)" flags="5" countrycode="ITA">\n' + "".join(
		f'\t\t<transponder centre_frequency="{f}000000" bandwidth="0" constellation="3" />\n' for f in (474, 482, 690))
		+ "\t</terrestrial>\n</locations>\n", encoding="utf-8")
	dtv = tmp_path / "dvb-t"
	dtv.mkdir()
	(dtv / "it-All").write_text(DVB_T.replace("DVBT2", "DVBT").replace("474166000", "506000000"), encoding="utf-8")
	ter = dtv_scan_tables.terrestrial_observations(str(tmp_path), "dtv-scan-tables")
	oe = e2networks.terrestrial(str(xml), "oe-alliance")
	result = nw.combine(oe + ter, TERRESTRIAL)
	assert [n.key for n in result.networks] == ["IT-allchannelsscanlist"]
	found = [round(t.centre_frequency / 1e6) for t in result.networks[0].transponders]
	assert sorted(found) == [474, 482, 498, 506, 690]  # 498 and 506: only in it-All


def test_country_lists_of_every_channel_are_a_scan_list_of_their_own(tmp_path):
	"""The lists "<cc>-All" and "auto-<country>" of dtv-scan-tables list every channel of a
	country: published as one region "<Country>: all possible channels" (a choice to scan the whole country), marked
	scan_list, so they are no confirmation (dvbgen/networks.py is_scan_list)."""
	from dvbgen import network_report, networks as nw
	key, name = dtv_scan_tables.network_of("nl-All")
	assert (key, name) == ("NL-allchannelsscanlist", "Netherlands: all possible channels")
	assert dtv_scan_tables.network_of("au-ALL")[0] == dtv_scan_tables.network_of("auto-Australia")[0] == "AU-allchannelsscanlist"
	assert dtv_scan_tables.network_of("ru-all")[0] == "RU-allchannelsscanlist"
	assert dtv_scan_tables.network_of("uk-WinterHill")[0] == "GB-winterhill"
	assert nw.is_scan_list("NL-allchannelsscanlist") and not nw.is_scan_list("NL-allchannelsinuse")
	assert nw.network_key("NL", name) == key  # the name gives its key back
	dtv = tmp_path / "dvb-t"
	dtv.mkdir()
	(dtv / "nl-All").write_text(DVB_T.replace("DVBT2", "DVBT"), encoding="utf-8")
	(dtv / "uk-WinterHill").write_text(DVB_T, encoding="utf-8")
	ter = dtv_scan_tables.terrestrial_observations(str(tmp_path), "dtv-scan-tables")
	assert {(o.network, o.scan_list) for o in ter} == {("NL-allchannelsscanlist", True), ("GB-winterhill", False)}
	result = nw.combine(ter, TERRESTRIAL)
	text = "\n".join(network_report.lists(result))
	assert "Scan lists of every channel of a country: 1 regions" in text and "no confirmation" in text


def test_a_region_keeps_its_name_next_to_one_that_leaves():
	"""The old region stays for the days of the retention under a name of its own; the region of this run has its name
	from the first day on (receivers choose by name)."""
	old, new = [ter_net("DE-old", "Foo", 474000000)], [ter_net("DE-foo", "Foo", 490000000)]
	names, state = [], {}
	for day in (1, 2, 3):
		nets, state, _, _ = networks.retain(old, new, TERRESTRIAL, state, 3, date(2026, 12, day))
		names.append([(n.key, n.name) for n in nets])
		old = nets
	assert names == [[("DE-foo", "Foo"), ("DE-old", "Foo [DE-old]")]] * 2 + [[("DE-foo", "Foo")]]
	both = networks.unique_names([ter_net("DE-a", "Foo", 474000000), ter_net("DE-b", "Foo", 474000000)])
	assert [n.name for n in both] == ["Foo (DE) [DE-a]", "Foo (DE) [DE-b]"]


def ter_net(key, name, hz):
	return Network(key, name, "DEU", 5, [TerrestrialTransponder(hz)])
