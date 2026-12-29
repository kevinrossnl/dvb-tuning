"""The lists per country and per position on the box (clients/common/channel_lists_update.py, docs/how-it-works/
lists-per-country.md): the choice in the settings shared with the script, the proposal from the tuner settings and the
time zone (never the language), the strength of the box, the parts downloaded, checked against the index and put
together, the three pitfalls of the design (the exact counts instead of the fixed minimums, the deviation check only
against a list of the same choice, a region or provider set in a tuner always in the list) and a frozen full list."""
import hashlib
import json
import os

import pytest

from test_receiver import RECEIVER, load

from dvbgen import networks, parts
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder

up = load("channel_lists_update_lists", os.path.join(RECEIVER, "channel_lists_update.py"))
CREATED = "Saturday, 19th of December 2026 23:56:58 [UTC]"
S = up.normalize({"upstream": "org/dvb-tuning"})


def terrestrial(per_country=None, extra=()):
	per_country = per_country or {"DEU": 12, "ITA": 7, "NLD": 11}
	nets = [Network("XX-default", "Default", "", 5, [TerrestrialTransponder(474000000)])]
	nets += list(extra)
	for alpha3 in sorted(per_country):
		for n in range(per_country[alpha3]):
			nets.append(Network("%s-r%d" % (alpha3[:2], n), "%s region %d" % (alpha3, n), alpha3, 5,
				[TerrestrialTransponder(474000000 + 8000000 * (n % 30)), TerrestrialTransponder(698000000)]))
	return networks.write(TERRESTRIAL, nets, header="File created on " + CREATED)


def cables():
	nets = [Network("XX-cbf-all", "CableBruteforce All", "", 9, [CableTransponder(114000, 6900000)]),
		Network("XX-cbf-kurz", "CableBruteforce Kurz", "", 9, [CableTransponder(306000, 6900000)])]
	for alpha3, count in (("DEU", 4), ("LUX", 3), ("NLD", 8)):
		for n in range(count):
			nets.append(Network("%s-p%d" % (alpha3[:2], n), "%s provider %d" % (alpha3, n), alpha3, 9,
				[CableTransponder(113000 + 8000 * n, 6900000)]))
	return networks.write(CABLE, nets, header="File created on " + CREATED)


def satellites(positions=(-300, 0, 130, 192, 235, 282, 390)):
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", "\tFile created on " + CREATED, "-->", "<satellites>"]
	for pos in positions:
		out.append('\t<sat name="%s Test" flags="1" position="%d">' % (parts.position_code(pos).upper(), pos))
		for f in (11000, 11500):
			out.append('\t\t<transponder frequency="%d000" symbol_rate="27500000" polarization="0" fec_inner="3" system="0" modulation="1" />' % (f + abs(pos) % 100))
		out.append("\t</sat>")
	out.append("</satellites>")
	return "\n".join(out) + "\n"


class Results:
	"""The results branch as the box downloads it: formats/enigma2/ with the parts, index.json and SHA256SUMS."""

	def __init__(self, tmp_path, terr=None, write=True):
		self.root = tmp_path / "results"
		folder = self.root / "formats" / "enigma2"
		folder.mkdir(parents=True)
		(folder / "terrestrial.xml").write_text(terr or terrestrial(), encoding="utf-8")
		(folder / "cables.xml").write_text(cables(), encoding="utf-8")
		(folder / "satellites.xml").write_text(satellites(), encoding="utf-8")
		if write:
			parts.write(str(self.root), say=lambda text: None)
		self.folder = folder
		self.sums()
		self.requests = []

	def sums(self):
		lines = []
		for root, _dirs, files in os.walk(self.folder):
			for n in sorted(files):
				if n == "SHA256SUMS":
					continue
				path = os.path.join(root, n)
				rel = os.path.relpath(path, self.folder).replace(os.sep, "/")
				lines.append("%s  %s\n" % (hashlib.sha256(open(path, "rb").read()).hexdigest(), rel))
		(self.folder / "SHA256SUMS").write_text("".join(sorted(lines)))

	def __call__(self, method, url, headers, body, timeout):
		self.requests.append(url)
		marker = "/refs/heads/results/formats/enigma2/"
		if marker not in url:
			return 404, b"{}"
		path = self.folder / url.split(marker, 1)[1]
		return (200, path.read_bytes()) if path.is_file() else (404, b"{}")


def ctx(conf=None, settings="", tuners=None, timezone="Europe/Amsterdam", strength="middle", temporary_all=False):
	return {"conf": dict(conf or {}), "settings": up.tuner_settings(settings), "tuners": tuners, "timezone": timezone,
		"strength": strength, "temporary_all": temporary_all, "zone_tab": (), "fingerprint": "f"}


def box(tmp_path):
	work = tmp_path / "box" / "channellistsupdate"
	work.mkdir(parents=True, exist_ok=True)
	return str(tmp_path / "box"), str(work), str(work / "state.json")


def update(kind, results, tmp_path, context, **kw):
	folder, work, state = box(tmp_path)
	out = []
	target = os.path.join(folder, up.file_name(kind))
	if kind == "satellites":
		r = up.update_satellites(S, results, target=target, workdir=work, state_path=state, out=out.append,
			image=os.path.join(folder, "image.xml"), changes_path=None, lists=context, **kw)
	else:
		r = up.update_network(kind, S, results, target=target, workdir=work, state_path=state, out=out.append,
			image=os.path.join(folder, "image-" + up.file_name(kind)), tuners={"cable", "terrestrial"}, lists=context, **kw)
	return r, out, target, state


# --- the choice --------------------------------------------------------------------------------------------------

def test_parse_and_format_the_choice():
	assert up.parse_selection("satellites", "19.2E, 13.0e,192") == ("list", [192, 130])
	assert up.parse_selection("satellites", "30W-45E") == ("range", (-300, 450))
	assert up.parse_selection("satellites", "auto") == ("auto", None)
	assert up.parse_selection("cables", "NL,de,nl") == ("list", ["nl", "de"])
	assert up.parse_selection("terrestrial", "") is None
	for kind, bad in (("cables", "xx"), ("cables", "nld"), ("satellites", "19.2N"), ("satellites", "3000")):
		with pytest.raises(up.UploadError):
			up.parse_selection(kind, bad)
	assert up.format_selection("satellites", "range", (-300, 450)) == "30.0W-45.0E"
	assert up.format_selection("satellites", "list", [192, -8]) == "19.2E,0.8W"
	assert up.parse_selection("satellites", up.format_selection("satellites", "range", (-300, 450))) == ("range", (-300, 450))


def test_the_settings_file_is_shared_with_the_script(tmp_path):
	conf = tmp_path / "channel-lists-update.conf"
	conf.write_text("URL=https://example.org/lists\nLISTS=auto\r\nCOUNTRIES=nl\n# a comment\n")
	assert up.read_lists_conf(str(conf)) == {"COUNTRIES": "nl"}
	up.write_lists_conf({"COUNTRIES": "nl,de", "POSITIONS": "19.2E", "SEARCH_LISTS": None}, str(conf))
	text = conf.read_text()
	assert "URL=https://example.org/lists\n" in text and "# a comment" in text and text.count("COUNTRIES=") == 1
	assert up.read_lists_conf(str(conf)) == {"COUNTRIES": "nl,de", "POSITIONS": "19.2E"}
	assert up.selection_text("terrestrial", {"COUNTRIES": "nl", "TERRESTRIAL_COUNTRIES": "de"}) == "de"
	assert up.selection_text("cables", {"COUNTRIES": "nl"}) == "nl"
	with pytest.raises(ValueError):
		up.write_lists_conf({"URL": "x"}, str(conf))


def test_the_default_for_every_key_leaves_no_empty_settings_file(tmp_path):
	"""Setting the keys back to the default removes them; a file that is empty then is removed, and one that is not
	there is not made."""
	conf = tmp_path / "channel-lists-update.conf"
	up.write_lists_conf({"COUNTRIES": None}, str(conf))
	assert not conf.exists()
	up.write_lists_conf({"COUNTRIES": "nl"}, str(conf))
	up.write_lists_conf({"COUNTRIES": ""}, str(conf))
	assert not conf.exists()
	conf.write_text("URL=https://example.org/x\nCOUNTRIES=nl\n")
	up.write_lists_conf({"COUNTRIES": None}, str(conf))
	assert conf.read_text() == "URL=https://example.org/x\n"


@pytest.mark.parametrize("machine, kb, strength", [("mips", 3000000, "weak"), ("armv7l", 3 * 1024 * 1024, "strong"),
	("armv7l", 700 * 1024, "strong"), ("aarch64", 400 * 1024, "middle"), ("armv7l", 200 * 1024, "weak"),
	("x86_64", 8 * 1024 * 1024, "middle"), ("armv7l", 0, "middle")])
def test_the_strength_of_the_box(tmp_path, machine, kb, strength):
	meminfo = tmp_path / "meminfo"
	meminfo.write_text("MemTotal:       %d kB\nMemFree: 1 kB\n" % kb if kb else "")
	assert up.box_strength(machine, str(meminfo)) == strength


def test_the_default_depends_on_the_box_for_satellites_only():
	assert up.default_selection("satellites", "weak") == "auto"
	assert up.default_selection("satellites", "strong") == "all" and up.default_selection("satellites", "middle") == "all"
	assert up.default_selection("cables", "strong") == "auto" and up.default_selection("terrestrial", "weak") == "auto"


# --- what the tuners say -----------------------------------------------------------------------------------------

OPENATV = """config.Nims.0.dvbs.configMode=simple
config.Nims.0.dvbs.diseqcMode=diseqc_a_b
config.Nims.0.dvbs.diseqcA=192
config.Nims.0.dvbs.diseqcB=130
config.Nims.1.dvbs.advanced.sat.235.lnb=2
config.Nims.1.dvbs.advanced.sat.282.lnb=0
config.Nims.2.dvbc.scan_provider=NLD provider 3
config.Nims.3.dvbt.terrestrial=DEU region 4
"""
OPENPLI = """config.Nims.0.diseqcMode=positioner
config.Nims.0.longitude=5.100
config.Nims.0.latitude=51.900
config.Nims.1.cable.scan_provider=LUX provider 1
config.Nims.1.cable.scan_type=provider
config.Nims.2.terrestrial=Default
"""


def test_tuner_settings_of_openatv_and_openpli():
	t = up.tuner_settings(OPENATV)
	assert t["positions"] == [130, 192, 235] and not t["rotor"]
	assert t["cables"] == ["NLD provider 3"] and t["terrestrial"] == ["DEU region 4"]
	p = up.tuner_settings(OPENPLI)
	assert p["rotor"] and p["site"] == (5.1, 51.9)
	assert p["cables"] == ["LUX provider 1"] and p["terrestrial"] == ["Default"]
	assert up.tuner_fingerprint(OPENATV) != up.tuner_fingerprint(OPENATV.replace("192", "282"))
	assert up.tuner_fingerprint(OPENATV + "config.misc.x=1\n") == up.tuner_fingerprint(OPENATV)


def test_tuners_file_of_the_plugin_and_the_lite_plugin(tmp_path):
	text = up.format_tuners([192, 130, 3592], rotor=True, site=(5.1, 51.9))
	assert text == "-8\n130\n192\nrotor\nsite 5.10 51.90\n"
	assert up.parse_tuners(text) == {"positions": [-8, 130, 192], "rotor": True, "site": (5.1, 51.9)}
	path = str(tmp_path / "tuners")
	assert up.remember_tuners_file([192], path=path) and not up.remember_tuners_file([192], path=path)
	assert up.read_tuners(path)["positions"] == [192] and up.read_tuners(str(tmp_path / "none")) is None
	# the site of a positioner survives the file (read_tuners split every word onto its own line and lost it)
	rotor = str(tmp_path / "tuners-rotor")
	up.remember_tuners_file([], rotor=True, site=(6.2, 51.8), path=rotor)
	assert up.read_tuners(rotor) == {"positions": [], "rotor": True, "site": (6.2, 51.8)}

RECEIVERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "receivers")


@pytest.mark.parametrize("box", ["openatv801-vusolo4k", "openbh52-vuduo4k"])
def test_tuner_settings_of_real_boxes_with_idle_tuners(box):
	"""Real settings: one tuner in advanced mode, the others equal or nothing, one with diseqcA..D=3601 (nothing
	connected) left over: neither 0.1E nor the leftovers count."""
	with open(os.path.join(RECEIVERS, box, "settings"), encoding="utf-8") as f:
		t = up.tuner_settings(f.read())
	assert t["positions"] == [130, 192, 235, 282] and not t["rotor"] and t["site"] is None


def test_tuner_settings_nothing_connected_and_idle_modes():
	text = """config.Nims.0.dvbs.diseqcMode=diseqc_a_b_c_d
config.Nims.0.dvbs.diseqcA=192
config.Nims.0.dvbs.diseqcB=3601
config.Nims.0.dvbs.diseqcC=3600
config.Nims.0.dvbs.diseqcD=3601
config.Nims.1.dvbs.configMode=loopthrough
config.Nims.1.dvbs.diseqcA=130
config.Nims.2.dvbs.configMode=nothing
config.Nims.2.dvbs.advanced.sat.235.lnb=1
config.Nims.2.dvbt.terrestrial=DEU region 4
config.Nims.3.configMode=satposdepends
config.Nims.3.diseqcMode=positioner
config.Nims.3.longitude=5.100
config.Nims.3.latitude=51.900
"""
	t = up.tuner_settings(text)
	assert t["positions"] == [192] and not t["rotor"] and t["site"] is None
	assert t["terrestrial"] == ["DEU region 4"]  # the terrestrial part of a combined tuner still counts
	assert up.tuner_settings(text.replace("=satposdepends", "=advanced"))["rotor"]


def test_tuners_file_never_has_nothing_connected():
	assert up.format_tuners([192, 3601, 3600, 3592]) == "-8\n192\n"
	assert up.parse_tuners("192\n3601\n3600\n-300\n")["positions"] == [-300, 192]



def test_visible_arc_of_a_positioner():
	west, east = up.visible_arc(5.1, 51.9)
	assert -600 < west < -480 and 580 < east < 700  # about 54W-64E from the Netherlands at 10 degrees
	assert up.visible_arc(5.1, 89.0) is None


# --- the proposal ------------------------------------------------------------------------------------------------

def index_of(tmp_path):
	results = Results(tmp_path)
	return results, json.loads((results.folder / "index.json").read_text())


def test_proposal_from_the_tuner_setting_then_the_time_zone_never_the_language(tmp_path):
	_r, index = index_of(tmp_path)
	current = terrestrial().encode()
	p = up.suggest_networks("terrestrial", index, ["DEU region 4"], current, "Europe/Amsterdam", ())
	assert p["codes"] == ["de"] and p["required"] == ["de"] and p["why"] == "tuner"
	assert p["neighbours"] == ["nl"]  # the border area: the neighbours that have a list
	p = up.suggest_networks("terrestrial", index, ["Unknown region"], current, "Europe/Amsterdam", ())
	assert p["codes"] == ["nl"] and p["why"] == "timezone" and p["unknown"] == ["Unknown region"]
	p = up.suggest_networks("terrestrial", index, [], current, "", ())
	assert p["codes"] == [] and "no country found" in p["note"]
	p = up.suggest_networks("terrestrial", index, [], current, "Europe/Paris", ())
	assert p["codes"] == [] and "of FR" in p["note"]
	p = up.suggest_networks("terrestrial", index, ["Default"], current, "Europe/Rome", ())
	assert p["codes"] == ["it"] and p["names"] == ["Default"]  # a list without a country: in the common part


def test_proposal_of_positions(tmp_path):
	_r, index = index_of(tmp_path)
	assert up.suggest_positions(index, {"positions": [192, 130, 3], "rotor": False, "site": None})["value"] == [192, 130]
	arc = up.suggest_positions(index, {"positions": [], "rotor": True, "site": (5.1, 51.9)})
	assert arc["mode"] == "range" and arc["why"] == "arc"
	assert up.suggest_positions(index, {"positions": [], "rotor": True, "site": None})["mode"] == "all"
	assert up.suggest_positions(index, None)["mode"] == "all"


def test_parts_in_index_order_with_the_short_search_list(tmp_path):
	_r, index = index_of(tmp_path)
	chosen, missing = up.plan_parts("cables", index, ("list", ["nl", "de", "fr"]), ["lu"])
	assert [p["code"] for p in chosen] == ["_common-short", "de", "lu", "nl"] and missing == ["fr"]
	chosen, _ = up.plan_parts("cables", index, ("list", ["nl"]), [], search="extended")
	assert [p["code"] for p in chosen] == ["_common", "nl"]
	chosen, _ = up.plan_parts("satellites", index, ("range", (-300, 200)), [282])
	assert [p["code"] for p in chosen] == ["30.0w", "0.0e", "13.0e", "19.2e", "28.2e"]


def test_merge_is_the_same_as_the_generator(tmp_path):
	found = parts.make_parts(terrestrial(), "terrestrial")
	data = [p["data"] for p in found]
	assert up.merge_parts(data) == parts.merge(data) == terrestrial().encode()
	assert up.merge_parts([data[0], data[2]]) == parts.merge([data[0], data[2]])


# --- download, check, install ----------------------------------------------------------------------------------

def test_a_country_with_fewer_than_ten_regions_is_installed_with_the_exact_count(tmp_path):
	results = Results(tmp_path)
	r, out, target, state = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "it"}))
	assert r["action"] == "installed" and r["networks"] == 8  # Default + 7 regions of IT: below the fixed minimum of 10
	assert b"ITA region 6" in open(target, "rb").read() and b"NLD region" not in open(target, "rb").read()
	assert json.load(open(state))["terrestrial"]["selection"] == "_common,it"
	assert any("terrestrial.xml: it" in line for line in out)
	assert not any("terrestrial.xml" in u and "/terrestrial/" not in u and u.endswith("terrestrial.xml") for u in results.requests)


def test_a_region_set_in_a_tuner_stays_in_the_list_outside_the_choice(tmp_path):
	results = Results(tmp_path)
	folder, _work, _state = box(tmp_path)
	with open(os.path.join(folder, "terrestrial.xml"), "w", encoding="utf-8") as f:
		f.write(terrestrial())  # the list on the box knows the country of the name
	context = ctx({"COUNTRIES": "it"}, settings="config.Nims.0.dvbt.terrestrial=DEU region 4\n")
	r, out, target, _state = update("terrestrial", results, tmp_path, context, force=True)
	data = open(target, "rb").read()
	assert b"DEU region 4" in data and b"ITA region 0" in data and b"NLD region" not in data
	assert any("also DE: set in a tuner" in line for line in out)


def test_cable_takes_the_short_search_list_unless_extended(tmp_path):
	results = Results(tmp_path)
	r, _out, target, _state = update("cables", results, tmp_path, ctx({"COUNTRIES": "lu"}))
	data = open(target, "rb").read()
	assert b"CableBruteforce Kurz" in data and b"CableBruteforce All" not in data and r["networks"] == 4
	r, _out, target, _state = update("cables", results, tmp_path / "b", ctx({"COUNTRIES": "lu", "SEARCH_LISTS": "extended"}))
	assert b"CableBruteforce All" in open(target, "rb").read() and r["networks"] == 5


def test_the_deviation_check_only_against_a_list_of_the_same_choice(tmp_path):
	results = Results(tmp_path)
	r, _out, target, state = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "all"}))
	assert r["action"] == "installed" and json.load(open(state))["terrestrial"]["selection"] == "all"
	# all -> NL: 30 regions "lost", the choice changed: installed without the deviation rules
	r, out, _t, _s = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "nl"}))
	assert r["action"] == "installed" and r["unchecked"] == "a list of another choice of countries"
	# the same choice, and NL loses half of its regions: refused as before
	smaller = Results(tmp_path / "next", terrestrial({"DEU": 12, "ITA": 7, "NLD": 5}))
	with pytest.raises(up.NetworkDeviation):
		update("terrestrial", smaller, tmp_path, ctx({"COUNTRIES": "nl"}))


def test_previous_puts_back_the_choice_of_the_list_it_puts_back(tmp_path):
	"""previous swaps the list and its backup, and with them the choice each stands for: the next update of the full
	list after a list of one country put back is compared as another choice, not refused as twice as large."""
	results = Results(tmp_path)
	update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "nl"}))
	update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "all"}))
	folder, work, state = box(tmp_path)
	target = os.path.join(folder, "terrestrial.xml")
	up.restore_network("terrestrial", "previous", target=target, workdir=work, state_path=state)
	assert b"DEU region" not in open(target, "rb").read()
	assert json.load(open(state))["terrestrial"]["selection"] == "_common,nl"
	r, _out, _t, _s = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "all"}))
	assert r["action"] == "installed" and r["unchecked"] == "a list of another choice of countries"
	assert json.load(open(state))["terrestrial"]["selection"] == "all"
	# twice goes back again, with the choice
	up.restore_network("terrestrial", "previous", target=target, workdir=work, state_path=state)
	assert json.load(open(state))["terrestrial"]["selection"] == "_common,nl"
	up.restore_network("terrestrial", "previous", target=target, workdir=work, state_path=state)
	assert json.load(open(state))["terrestrial"]["selection"] == "all"
	# the image's file again: the removed list is the backup, with its choice
	up.restore_network("terrestrial", "previous", target=target, workdir=work, state_path=state)
	up.restore_network("terrestrial", "image", target=target, workdir=work, state_path=state)
	assert json.load(open(state))["terrestrial"]["selection"] == "all"
	up.restore_network("terrestrial", "previous", target=target, workdir=work, state_path=state)
	assert json.load(open(state))["terrestrial"]["selection"] == "_common,nl"


def test_previous_puts_back_the_choice_of_the_satellites_it_puts_back(tmp_path):
	results = Results(tmp_path)
	tuners = {"positions": [192, 130], "rotor": False, "site": None}
	update("satellites", results, tmp_path, ctx({"POSITIONS": "auto"}, tuners=tuners))
	update("satellites", results, tmp_path, ctx({"POSITIONS": "30W-45E"}, tuners=tuners))
	folder, work, state = box(tmp_path)
	target = os.path.join(folder, "satellites.xml")
	up.restore_satellites("previous", target=target, workdir=work, state_path=state)
	assert json.load(open(state))["satellites"]["selection"] == "13.0e,19.2e"
	r, _out, _t, _s = update("satellites", results, tmp_path, ctx({"POSITIONS": "30W-45E"}, tuners=tuners))
	assert r["action"] == "installed" and "unchecked" not in r  # the whole list is compared, whatever the choice


def with_another_kind(results):
	"""A newer results branch: a list and a part of a kind the client does not know, in SHA256SUMS and index.json."""
	(results.folder / "isdb.xml").write_text("<locations></locations>\n")
	(results.folder / "isdb").mkdir()
	(results.folder / "isdb" / "br.xml").write_text("<locations></locations>\n")
	index = json.loads((results.folder / "index.json").read_text())
	index["parts"].insert(0, {"kind": "isdb", "code": "br", "group": "country", "path": "isdb/br.xml", "sha256": "0" * 64,
		"alpha3": "BRA", "networks": 1, "transponders": 1})
	(results.folder / "index.json").write_text(json.dumps(index, indent=1))
	results.sums()
	return results


@pytest.mark.parametrize("kind, conf", [("terrestrial", {"terrestrial_countries": "it"}), ("cables", {"cable_countries": "nl"}),
	("satellites", {"POSITIONS": "13.0e,19.2e"})])
def test_a_kind_of_list_the_client_does_not_know_changes_nothing(tmp_path, kind, conf):
	(tmp_path / "a").mkdir()
	(tmp_path / "b").mkdir()
	plain = update(kind, Results(tmp_path / "a"), tmp_path / "a", ctx(conf))
	newer = with_another_kind(Results(tmp_path / "b"))
	got = update(kind, newer, tmp_path / "b", ctx(conf))
	assert open(plain[2], "rb").read() == open(got[2], "rb").read()
	assert got[0]["action"] == plain[0]["action"] == "installed"
	assert not any("isdb" in url for url in newer.requests)
	assert any("/index.json" in url for url in newer.requests)


def test_a_part_of_a_known_kind_outside_the_folder_still_refuses_the_index(tmp_path):
	r = Results(tmp_path)
	index = json.loads((r.folder / "index.json").read_text())
	index["parts"][0]["path"] = "../../etc/passwd"
	(r.folder / "index.json").write_text(json.dumps(index))
	r.sums()
	assert up.download_index(S, r, "results", "formats/enigma2") is None


def test_a_part_that_does_not_match_its_index_is_not_installed(tmp_path):
	results = Results(tmp_path)
	nl = results.folder / "terrestrial" / "nl.xml"
	nl.write_text(nl.read_text().replace("NLD region 3", "NLD region X"))
	with pytest.raises(up.UploadError, match="does not match index.json"):
		update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "nl"}))


def test_counts_that_differ_from_the_index_are_refused():
	info = {"networks": 5, "transponders": 9, "names": ["a"]}
	with pytest.raises(up.UploadError, match="the index says"):
		up.check_selection("terrestrial", info, {"networks": 6, "transponders": 9})
	with pytest.raises(up.UploadError, match="set in a tuner"):
		up.check_selection("terrestrial", info, {"networks": 5, "transponders": 9, "names": ["b"]})
	up.check_selection("terrestrial", info, {"networks": 5, "transponders": 9, "names": ["a"]})


def test_satellites_of_the_tuners_below_the_fixed_minimum(tmp_path):
	results = Results(tmp_path)
	tuners = {"positions": [192, 130], "rotor": False, "site": None}
	r, out, target, state = update("satellites", results, tmp_path, ctx({"POSITIONS": "auto"}, tuners=tuners))
	assert r["action"] == "installed" and r["satellites"] == 2
	assert json.load(open(state))["satellites"]["selection"] == "13.0e,19.2e"
	r, out, target, state = update("satellites", results, tmp_path / "w", ctx({}, tuners=tuners, strength="weak"))
	assert r["satellites"] == 2  # a weak box takes the positions of its tuners by default
	with pytest.raises(up.UploadError, match="at least 50"):  # the full list, with its minimum (the test list is small)
		update("satellites", results, tmp_path / "s", ctx({}, tuners=tuners, strength="strong"))
	assert results.requests[-2].endswith("/formats/enigma2/satellites.xml")  # every other box: all satellites


def test_the_visible_arc_of_a_positioner_is_what_is_installed(tmp_path):
	"""The satellites the dish can turn to, by the place of the receiver: no less and no more."""
	results = Results(tmp_path)
	far = (-1000, -300, 0, 130, 192, 390, 1000)
	(results.folder / "satellites.xml").write_text(satellites(far), encoding="utf-8")
	parts.write(str(results.root), say=lambda text: None)
	results.sums()
	tuners = up.parse_tuners("rotor\nsite 5.1 51.9\n")
	r, out, target, _s = update("satellites", results, tmp_path, ctx({"POSITIONS": "auto"}, tuners=tuners))
	with open(target, encoding="utf-8") as f:
		text = f.read()
	assert r["satellites"] == 5 and [p for p in far if 'position="%d"' % p in text] == [-300, 0, 130, 192, 390]


def test_auto_without_a_country_takes_the_full_list(tmp_path):
	results = Results(tmp_path)
	r, out, _t, state = update("terrestrial", results, tmp_path, ctx({}, timezone=""))
	assert r["networks"] == 31 and any("no country found" in line for line in out)
	assert json.load(open(state))["terrestrial"]["selection"] == "all"


def test_temporary_all_whatever_the_choice(tmp_path):
	results = Results(tmp_path)
	r, out, _t, _s = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "nl"}, temporary_all=True))
	assert r["networks"] == 31 and any("all lists, for now" in line for line in out)


def test_without_an_index_the_full_list_as_before(tmp_path):
	results = Results(tmp_path, write=False)
	r, out, _t, _s = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "nl"}))
	assert r["networks"] == 31 and any("no lists per country" in line for line in out)


def test_a_server_that_does_not_answer_the_index_is_not_asked_for_the_list(tmp_path):
	"""The index comes first: when the server does not answer it (a timeout), the run ends with that one timeout and
	does not wait a second time for the full list."""
	import socket
	calls = []

	def silent(method, url, headers, body, timeout):
		calls.append(url)
		raise socket.timeout("timed out")

	with pytest.raises(up.TemporaryError):
		update("terrestrial", silent, tmp_path, ctx({"COUNTRIES": "nl"}))
	assert len(calls) == 1 and calls[0].endswith("/SHA256SUMS"), calls  # of the table of region names, before the index


def test_an_index_that_is_not_there_still_gives_the_full_list(tmp_path):
	"""An index the source does not have (404) gives the full list; a server error for it says nothing about that, so
	the run ends with an error that is worth another try (test_an_index_that_can_not_be_read_for_a_moment)."""
	results = Results(tmp_path, write=False)
	r, _out, _t, _s = update("terrestrial", faulty(results, "index.json", (404, b"404: Not Found")), tmp_path, ctx({"COUNTRIES": "nl"}))
	assert r["networks"] == 31


def test_a_frozen_full_list_is_put_together_for_all(tmp_path, monkeypatch):
	old = terrestrial()
	new = terrestrial({"DEU": 30, "ITA": 7, "NLD": 11})
	monkeypatch.setattr(parts, "LIMIT", (len(old) + len(new)) // 2)
	results = Results(tmp_path, terr=new, write=False)
	previous = tmp_path / "open"
	previous.mkdir()
	(previous / "previous-terrestrial.xml").write_text(old, encoding="utf-8")
	parts.write(str(results.root), str(previous), say=lambda text: None)
	results.sums()
	assert (results.folder / "terrestrial.xml").read_text() == old
	r, out, target, _s = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "all"}))
	assert open(target, "rb").read() == new.encode() and any("is frozen" in line for line in out)


def test_what_is_new_of_chosen_positions_only():
	data = {"summary": "3 satellites changed", "satellites": [{"position": 192, "name": "Astra 1"},
		{"position": -300, "name": "Hispasat"}], "counts": {"x": 1}}
	got = up.changes_of_positions(data, [192, 130])
	assert [x["name"] for x in got["satellites"]] == ["Astra 1"] and got["summary"].startswith("1 of your satellites")
	assert up.changes_of_positions(data, [130]) is None


def test_command_line_saves_and_suggests(tmp_path, monkeypatch):
	conf = tmp_path / "channel-lists-update.conf"
	monkeypatch.setattr(up, "LISTS_CONF", str(conf))
	out = []
	assert up.main(["--countries", "nl,de", "--positions", "19.2E", "--save-lists"], out=out.append) == 0
	assert up.read_lists_conf(str(conf)) == {"COUNTRIES": "nl,de", "POSITIONS": "19.2E"}
	assert up.main(["--countries", "xx", "--save-lists"], out=out.append) == 2
	results = Results(tmp_path)
	monkeypatch.setattr(up, "lists_context", lambda **kw: ctx(up.read_lists_conf(str(conf)), tuners=None))
	out = []
	assert up.main(["--suggest-lists"], transport=results, out=out.append) == 0
	text = "\n".join(out)
	assert "terrestrial.xml: choice nl,de; proposal nl (border area: de) (the time zone)" in text


def test_suggest_lists_reads_a_private_upstream_with_the_token(tmp_path, monkeypatch):
	"""--suggest-lists downloads index.json the way the update does: raw.githubusercontent.com first, and for a
	private repository (404 there) the contents API with the token of the settings."""
	token = tmp_path / "channellistsupdate.token"
	token.write_text("tok123\n")
	config = tmp_path / "channellistsupdate.conf"
	config.write_text(up.format_config(up.normalize({"upstream": "org/dvb-tuning", "token_file": str(token)})))
	monkeypatch.setattr(up, "CONFIG", str(config))
	results = Results(tmp_path)

	def private(method, url, headers, body, timeout):
		if url.startswith(up.RAW_HOST):
			return 404, b"404: Not Found"
		assert headers.get("Authorization") == "Bearer tok123" and "/contents/formats/enigma2/" in url
		path = results.folder / url.split("/contents/formats/enigma2/", 1)[1].split("?", 1)[0]
		return (200, path.read_bytes()) if path.is_file() else (404, b"{}")
	monkeypatch.setattr(up, "lists_context", lambda **kw: ctx({}, tuners=None))
	out = []
	assert up.main(["--suggest-lists"], transport=private, out=out.append) == 0
	assert not any("no lists per country" in line for line in out) and any("terrestrial.xml" in line for line in out)


@pytest.mark.parametrize("bad", ["../../../../other/repo/refs/heads/main/x.xml", "/etc/enigma2/x.xml",
	"terrestrial/../../x.xml", "terrestrial/de.txt", "terrestrial\\de.xml", "terrestrial/sub/de.xml"])
def test_an_index_with_a_part_outside_the_lists_is_not_used(tmp_path, bad):
	"""The path of a part comes from index.json of the results branch: only <kind>/<name>.xml in the lists folder;
	anything else (up a folder, absolute, another extension or folder) and the whole index is not used (the full list
	is taken instead), and nothing is asked outside the folder."""
	results = Results(tmp_path)
	index_path = results.folder / up.INDEX_NAME
	index = json.loads(index_path.read_text())
	assert up.download_index(S, results, "results", "formats/enigma2") is not None
	index["parts"][0]["path"] = bad
	index_path.write_text(json.dumps(index))
	results.sums()
	assert up.download_index(S, results, "results", "formats/enigma2") is None
	assert not [u for u in results.requests if "other/repo" in u or "/etc/" in u]


# --- what changed, when the choice itself changed -----------------------------------------------------------------

def changes_of(state, kind="terrestrial"):
	return json.load(open(state))[kind]["changes"]


def numbers(c):
	return c["transponders_added"], c["transponders_removed"]


def test_another_choice_of_countries_is_no_loss(tmp_path):
	"""All countries, then only NL: the regions of the other countries leave by the choice, so they are not counted."""
	results = Results(tmp_path)
	_r, _out, _t, state = update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "all"}))
	assert "own_choice" not in changes_of(state)  # the first installation
	update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "nl"}))
	assert changes_of(state)["own_choice"] is True and numbers(changes_of(state)) == (0, 0)
	update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "it"}))  # nothing in common but the part without a country
	assert changes_of(state)["own_choice"] is True and numbers(changes_of(state)) == (0, 0)
	update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "all"}))
	assert changes_of(state)["own_choice"] is True and numbers(changes_of(state)) == (0, 0)


def test_a_real_change_in_a_country_that_stayed_is_counted(tmp_path):
	results = Results(tmp_path)
	update("terrestrial", results, tmp_path, ctx({"COUNTRIES": "all"}))
	one_less = Results(tmp_path / "next", terrestrial({"DEU": 12, "ITA": 7, "NLD": 10}))
	_r, _out, target, state = update("terrestrial", one_less, tmp_path, ctx({"COUNTRIES": "nl"}))
	before = terrestrial().split('name="NLD region 10"', 1)[1].split("</terrestrial>", 1)[0].count("<transponder")
	assert b"NLD region 9" in open(target, "rb").read() and before > 0
	assert changes_of(state)["own_choice"] is True and numbers(changes_of(state)) == (0, before)


def test_the_same_choice_counts_everything(tmp_path):
	update("terrestrial", Results(tmp_path), tmp_path, ctx({"COUNTRIES": "nl"}))
	one_less = Results(tmp_path / "next", terrestrial({"DEU": 12, "ITA": 7, "NLD": 10}))
	_r, _out, _t, state = update("terrestrial", one_less, tmp_path, ctx({"COUNTRIES": "nl"}))
	assert "own_choice" not in changes_of(state) and changes_of(state)["transponders_removed"] > 0


def test_the_changes_of_the_results_keep_the_note_of_the_choice(tmp_path):
	state = tmp_path / "state.json"
	data = {"generated": "2026-12-22", "counts": {"new_transponders": 3}}
	for before, after in (({"own_choice": True}, True), ({}, None)):
		state.write_text(json.dumps({"cables": {"changes": before}}))
		up.apply_repository_changes("cables", data, str(state))
		assert changes_of(state, "cables").get("own_choice") is after and changes_of(state, "cables")["transponders_added"] == 3


def test_a_satellite_that_left_by_the_choice_is_no_news_for_this_box(tmp_path):
	"""With a positioner the satellites of the channel list count as own; one outside the new choice did not disappear."""
	old, new = satellites().encode(), None
	gone = old.split(b"<sat ")
	new = b"<sat ".join(gone[:1] + [x for x in gone[1:] if b'position="130"' not in x])
	if b"</satellites>" not in new:
		new += b"</satellites>"
	c = ctx(tuners={"positions": [130, 192], "rotor": False, "site": None})
	assert [e["short"] for e in up.own_changes("satellites", old, new, c)] == ["13.0E"]
	assert up.own_changes("satellites", old, new, c, other_choice=True) == []


# --- a tuner set to a search list, and an index that can not be read for a moment ---------------------------------

def image_with(tmp_path, *names):
	folder, _work, _state = box(tmp_path)
	path = os.path.join(folder, "image-cables.xml")
	nets = [Network("XX-%d" % n, name, "", 9, [CableTransponder(306000, 6900000)]) for n, name in enumerate(names)]
	with open(path, "w", encoding="utf-8") as f:
		f.write(networks.write(CABLE, nets, header="File created on " + CREATED))


@pytest.mark.parametrize("conf", [{}, {"CABLE_COUNTRIES": "nl"}], ids=["proposal", "chosen"])
def test_a_search_list_set_in_a_tuner_is_in_the_list(tmp_path, conf):
	"""The short search list is the default, but a tuner set to another one needs that one: without it the update was
	refused at every try."""
	image_with(tmp_path, "CableBruteforce All", "CableBruteforce Kurz")
	context = ctx(conf, settings="config.Nims.1.dvbc.scan_provider=CableBruteforce All\n")
	r, _out, target, state = update("cables", Results(tmp_path), tmp_path, context)
	data = open(target, "rb").read()
	assert r["action"] == "installed" and b"CableBruteforce All" in data and b"NLD provider 3" in data and b"DEU" not in data
	again, _out, _t, _s = update("cables", Results(tmp_path / "again"), tmp_path, ctx(conf, settings="config.Nims.1.dvbc.scan_provider=CableBruteforce All\n"))
	assert again["action"] == "unchanged"


def test_the_short_search_list_set_in_a_tuner_stays_short(tmp_path):
	image_with(tmp_path, "CableBruteforce All", "CableBruteforce Kurz")
	_r, _out, target, _s = update("cables", Results(tmp_path), tmp_path, ctx(settings="config.Nims.1.dvbc.scan_provider=CableBruteforce Kurz\n"))
	assert b"CableBruteforce All" not in open(target, "rb").read()


def test_a_name_that_no_list_has_is_still_refused(tmp_path):
	image_with(tmp_path, "CableBruteforce Gone")
	with pytest.raises(up.UploadError, match="set in a tuner but not in the list: CableBruteforce Gone"):
		update("cables", Results(tmp_path), tmp_path, ctx(settings="config.Nims.1.dvbc.scan_provider=CableBruteforce Gone\n"))


def faulty(results, name, answer):
	def transport(method, url, headers, body, timeout):
		return answer if url.endswith("/formats/enigma2/" + name) else results(method, url, headers, body, timeout)
	return transport


@pytest.mark.parametrize("name", ["index.json", "SHA256SUMS"])
@pytest.mark.parametrize("answer", [(500, b""), (429, b""), (200, b"{")], ids=["500", "429", "half"])
@pytest.mark.parametrize("kind", ["cables", "terrestrial", "satellites"])
def test_an_index_that_can_not_be_read_for_a_moment(tmp_path, kind, answer, name):
	"""It is there, so the lists of this box are not replaced by, or compared with, the lists of every country: the run
	ends with an error that is worth another try, and the list stays."""
	conf = {"COUNTRIES": "nl", "POSITIONS": "19.2E,13.0E"}
	results = Results(tmp_path)
	_r, _out, target, _s = update(kind, results, tmp_path, ctx(conf))
	before = open(target, "rb").read()
	if name == "SHA256SUMS" and answer == (200, b"{"):
		pytest.skip("a SHA256SUMS without index.json is that of a source without lists per country")
	with pytest.raises(up.TemporaryError) as e:
		update(kind, faulty(results, name, answer), tmp_path, ctx(conf))
	assert "differs too much" not in str(e.value)
	assert open(target, "rb").read() == before


def test_all_lists_do_not_need_the_index(tmp_path):
	"""Who takes the full lists still gets them."""
	results = Results(tmp_path)
	r, _out, _t, _s = update("cables", faulty(results, "index.json", (500, b"")), tmp_path, ctx({"COUNTRIES": "all"}))
	assert r["action"] == "installed" and r["networks"] == 17


def test_suggest_says_that_the_index_can_not_be_read(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "lists_context", lambda **kw: ctx({}))
	out = []
	assert up.main(["--suggest-lists"], transport=faulty(Results(tmp_path), "index.json", (500, b"")), out=out.append) == 1
	assert out == ["error: index.json: GitHub answered 500 (a server error); it is tried again later"]


def test_a_provider_with_another_name_does_not_need_every_search_list(tmp_path):
	"""The table of names knows it: the short search list stays."""
	class Table:
		def names_for(self, name):
			return [name, "NLD provider 3"] if name == "Old provider" else [name]
	image_with(tmp_path, "CableBruteforce Kurz")
	context = ctx({"CABLE_COUNTRIES": "nl"})
	context["region_tables"] = {"cables": Table()}
	data = open(update("cables", Results(tmp_path), tmp_path, ctx({"CABLE_COUNTRIES": "nl"}))[2], "rb").read()
	assert up.names_not_in(data, ["Old provider", "CableBruteforce All"], context, "cables") == ["CableBruteforce All"]
