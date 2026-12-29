"""channel-lists-update.sh with the lists per country and per position (docs/how-it-works/lists-per-country.md): the same
choice as the plugin (-c, -C, -T, -p, -e and the settings file), the parts of index.json put together with awk in
every shell (sh, dash, BusyBox; no gensub, asort or length(array)), byte for byte as the receiver tool does, the exact
counts instead of the fixed minimums, the deviation check only against the same choice, a region set in a tuner
always in the list, the proposal from the tuner settings and the time zone, and the commands suggest, countries and
set."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import networks, parts
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "clients" / "shell" / "channel-lists-update.sh"
SHELLS = [s for s in ("sh", "dash", "busybox") if shutil.which(s)]
CREATED = "Saturday, 19th of December 2026 23:56:58 [UTC]"
sys.path.insert(0, str(ROOT / "clients" / "common"))
import channel_lists_update as up  # noqa: E402


def terrestrial(per_country=None):
	per_country = per_country or {"BEL": 3, "DEU": 12, "ITA": 7, "NLD": 11}
	nets = [Network("XX-default", "Default", "", 5, [TerrestrialTransponder(474000000)])]
	for alpha3 in sorted(per_country):
		for n in range(per_country[alpha3]):
			name = "%s region %d" % (alpha3, n) if n else "%s & co" % alpha3  # an escaped name too
			nets.append(Network("%s-r%d" % (alpha3[:2], n), name, alpha3, 5,
				[TerrestrialTransponder(474000000 + 8000000 * (n % 30)), TerrestrialTransponder(698000000)]))
	return networks.write(TERRESTRIAL, nets, header="File created on " + CREATED)


def cables():
	nets = [Network("XX-cbf-all", "CableBruteforce All", "", 9, [CableTransponder(114000, 6900000)]),
		Network("XX-cbf-kurz", "CableBruteforce Kurz", "", 9, [CableTransponder(306000, 6900000)])]
	for alpha3, count in (("DEU", 4), ("NLD", 8)):
		for n in range(count):
			nets.append(Network("%s-p%d" % (alpha3[:2], n), "%s provider %d" % (alpha3, n), alpha3, 9,
				[CableTransponder(113000 + 8000 * n, 6900000)]))
	return networks.write(CABLE, nets, header="File created on " + CREATED)


def satellites(positions=(-300, 0, 130, 192, 235, 282, 390)):
	out = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", "\tFile created on " + CREATED, "-->", "<satellites>"]
	for pos in positions:
		out.append('\t<sat name="%s Test" flags="1" position="%d">' % (parts.position_code(pos).upper(), pos))
		out.append('\t\t<transponder frequency="11%03d000" symbol_rate="27500000" polarization="0" fec_inner="3" system="0" modulation="1" />' % (abs(pos) % 1000))
		out.append("\t</sat>")
	out.append("</satellites>")
	return "\n".join(out) + "\n"


def results(tmp_path, terr=None, index=True):
	out = tmp_path / "res"
	folder = out / "formats" / "enigma2"
	folder.mkdir(parents=True)
	(folder / "terrestrial.xml").write_text(terr or terrestrial(), encoding="utf-8")
	(folder / "cables.xml").write_text(cables(), encoding="utf-8")
	(folder / "satellites.xml").write_text(satellites(), encoding="utf-8")
	if index:
		parts.write(str(out), say=lambda text: None)
	lines = []
	for root, _dirs, files in os.walk(folder):
		for n in sorted(files):
			rel = os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/")
			lines.append("%s  %s\n" % (hashlib.sha256(open(os.path.join(root, n), "rb").read()).hexdigest(), rel))
	(folder / "SHA256SUMS").write_text("".join(sorted(lines)))
	return folder


@pytest.fixture(params=SHELLS)
def box(request, tmp_path):
	root = tmp_path / "root"
	for d in ("etc/tuxbox", "etc/enigma2/channellistsupdate", "usr/lib", "proc/bus"):
		(root / d).mkdir(parents=True)
	(root / "usr" / "lib" / "enigma.info").write_text("distro=openatv\n")
	(root / "proc" / "bus" / "nim_sockets").write_text("NIM Socket 0:\n\tType: DVB-S2\nNIM Socket 1:\n\tType: DVB-C\n"
		"NIM Socket 2:\n\tType: DVB-T2\n")
	(root / "etc" / "timezone").write_text("Europe/Amsterdam\n")
	(tmp_path / "tmpfs").mkdir()
	meminfo = tmp_path / "meminfo"
	meminfo.write_text("MemTotal:        3000000 kB\n")
	return {"root": root, "shell": request.param, "tmp": tmp_path, "log": tmp_path / "update.log", "meminfo": meminfo}


def run(box, *args, arch="armv7l", gui="no", more=None):
	cmd = (["busybox", "sh"] if box["shell"] == "busybox" else [box["shell"]]) + [str(SCRIPT)] + list(args)
	env = dict(os.environ, SATUPD_ROOT=str(box["root"]), SATUPD_LOG=str(box["log"]), SATUPD_TMP=str(box["tmp"] / "tmpfs"),
		SATUPD_NIM=str(box["root"] / "proc" / "bus" / "nim_sockets"), SATUPD_MEMINFO=str(box["meminfo"]), SATUPD_ARCH=arch, SATUPD_GUI=gui,
		SATUPD_CONF=str(box["root"] / "etc" / "channel-lists-update.conf"), **(more or {}))
	return subprocess.run(cmd, capture_output=True, text=True, env=env)


def target(box, name):
	return box["root"] / "etc" / "enigma2" / name


def test_a_country_below_ten_regions_put_together_byte_for_byte_as_the_receiver_tool(box, tmp_path):
	src = results(tmp_path)
	r = run(box, "-l", "terrestrial", "-c", "it", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr + box["log"].read_text()
	got = target(box, "terrestrial.xml").read_bytes()
	want = up.merge_parts([(src / "terrestrial" / n).read_bytes() for n in ("_common.xml", "it.xml")])
	assert got == want and b"ITA &amp; co" in got and b"NLD" not in got
	assert (target(box, "terrestrial.xml").parent / "terrestrial.xml.channel-lists-update.selection").read_text() == "_common,it\n"
	assert "put together from 2 parts: _common it (chosen)" in box["log"].read_text()


def test_auto_takes_the_country_of_the_tuner_then_the_time_zone(box, tmp_path):
	src = results(tmp_path)
	r = run(box, "-l", "terrestrial", "-s", str(src))  # no tuner setting: the time zone (Europe/Amsterdam)
	assert r.returncode == 0, r.stdout + box["log"].read_text()
	assert b"NLD region 1" in target(box, "terrestrial.xml").read_bytes() and b"DEU" not in target(box, "terrestrial.xml").read_bytes()
	# a region of another country: set after "all lists for now" (only a listed name can be chosen in enigma2)
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(src)).returncode == 0
	(box["root"] / "etc" / "enigma2" / "settings").write_text("config.Nims.2.terrestrial=DEU & co\n")  # OpenPLi form
	r = run(box, "-l", "terrestrial", "-s", str(src))
	data = target(box, "terrestrial.xml").read_bytes()
	assert b"DEU region 3" in data and b"NLD" not in data, box["log"].read_text()
	assert "(set in the tuners)" in box["log"].read_text()


def test_a_region_set_in_a_tuner_stays_in_a_chosen_list(box, tmp_path):
	src = results(tmp_path)
	target(box, "terrestrial.xml").write_text(terrestrial())
	(box["root"] / "etc" / "enigma2" / "settings").write_text("config.Nims.2.dvbt.terrestrial=DEU region 4\n")
	r = run(box, "-l", "terrestrial", "-c", "it", "-s", str(src), "-f")
	assert r.returncode == 0, box["log"].read_text()
	data = target(box, "terrestrial.xml").read_bytes()
	assert b"DEU region 4" in data and b"ITA region 2" in data and b"NLD" not in data
	assert "also DE (set in a tuner)" in box["log"].read_text()
	# the country of the tuner is not called chosen
	assert "put together from 3 parts: _common it (chosen), de (from the tuner)" in box["log"].read_text()


def test_cable_short_search_list_unless_extended(box, tmp_path):
	src = results(tmp_path)
	assert run(box, "-l", "cables", "-C", "de", "-s", str(src)).returncode == 0, box["log"].read_text()
	data = target(box, "cables.xml").read_bytes()
	assert b"CableBruteforce Kurz" in data and b"CableBruteforce All" not in data
	assert run(box, "-l", "cables", "-C", "de", "-e", "-s", str(src)).returncode == 0
	assert b"CableBruteforce All" in target(box, "cables.xml").read_bytes()


def test_satellites_of_the_tuners_or_a_range(box, tmp_path):
	src = results(tmp_path)
	(box["root"] / "etc" / "enigma2" / "channellistsupdate" / "tuners").write_text("192\n130\n")
	r = run(box, "-l", "satellites", "-p", "auto", "-s", str(src))
	assert r.returncode == 0, box["log"].read_text()
	data = target(box, "satellites.xml").read_bytes()
	assert data == up.merge_parts([(src / "satellites" / n).read_bytes() for n in ("13.0e.xml", "19.2e.xml")])
	r = run(box, "-l", "satellites", "-p", "30W-20E", "-s", str(src))
	data = target(box, "satellites.xml").read_bytes()
	assert data.count(b"<sat ") == 4  # 30.0W, 0.0E, 13.0E, 19.2E (the tuners' 13.0E and 19.2E are in it anyway)


def test_a_weak_box_takes_its_positions_by_default(box, tmp_path):
	src = results(tmp_path)
	(box["root"] / "etc" / "enigma2" / "settings").write_text("config.Nims.0.dvbs.diseqcA=192\n")
	assert run(box, "-l", "satellites", "-s", str(src), arch="mips").returncode == 0, box["log"].read_text()
	assert target(box, "satellites.xml").read_bytes().count(b"<sat ") == 1
	r = run(box, "-l", "satellites", "-s", str(src))  # a strong box: all, the full list (7 here: below 50, refused)
	assert r.returncode == 1 and "at least 50 expected" in box["log"].read_text()


def test_the_deviation_check_only_against_the_same_choice(box, tmp_path):
	src = results(tmp_path)
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(src)).returncode == 0
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))  # all -> NL: most regions "lost", but a new choice
	assert r.returncode == 0 and "another choice of the lists" in box["log"].read_text()
	smaller = results(tmp_path / "next", terrestrial({"BEL": 3, "DEU": 12, "ITA": 7, "NLD": 5}))
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(smaller))
	assert r.returncode == 1 and "refused" in box["log"].read_text()


def test_previous_puts_back_the_choice_of_the_list_it_puts_back(box, tmp_path):
	"""-c nl, -c all, previous: the NL list is back with its choice, so the next -c all is another choice (not refused
	as more than twice the transponders of the NL list); restore removes both choices."""
	src = results(tmp_path)
	sel = target(box, "terrestrial.xml").parent / "terrestrial.xml.channel-lists-update.selection"
	assert run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src)).returncode == 0
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(src)).returncode == 0 and not sel.exists()
	assert run(box, "-l", "terrestrial", "previous").returncode == 0
	assert b"DEU" not in target(box, "terrestrial.xml").read_bytes() and sel.read_text() == "_common,nl\n"
	r = run(box, "-l", "terrestrial", "-c", "all", "-s", str(src))
	assert r.returncode == 0 and "refused" not in box["log"].read_text(), box["log"].read_text()
	assert b"DEU region 3" in target(box, "terrestrial.xml").read_bytes() and not sel.exists()
	assert run(box, "-l", "terrestrial", "previous").returncode == 0 and sel.read_text() == "_common,nl\n"
	assert run(box, "-l", "terrestrial", "restore").returncode == 0
	assert not sel.exists() and not list(sel.parent.glob("*.selection*"))


def test_a_kind_of_list_the_script_does_not_know_changes_nothing(box, tmp_path):
	"""A newer results branch: one more list in SHA256SUMS and its parts in index.json."""
	src = results(tmp_path)
	index = (src / "index.json").read_text()
	line = next(x for x in index.split("\n") if x.startswith('{"kind": "terrestrial"'))
	(src / "index.json").write_text(index.replace(line, line.replace('"terrestrial"', '"isdb"').replace("terrestrial/", "isdb/").rstrip(",")
		+ ",\n" + line, 1))
	(src / "isdb.xml").write_text("<locations></locations>\n")
	names = [x.split("  ", 1)[1] for x in (src / "SHA256SUMS").read_text().splitlines()] + ["isdb.xml"]
	(src / "SHA256SUMS").write_text("".join("%s  %s\n" % (hashlib.sha256((src / n).read_bytes()).hexdigest(), n) for n in sorted(names)))
	r = run(box, "-l", "terrestrial", "-c", "it", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr + box["log"].read_text()
	want = up.merge_parts([(src / "terrestrial" / n).read_bytes() for n in ("_common.xml", "it.xml")])
	assert target(box, "terrestrial.xml").read_bytes() == want
	assert not target(box, "isdb.xml").exists()


def test_a_part_that_does_not_match_the_index_is_refused(box, tmp_path):
	src = results(tmp_path)
	nl = src / "terrestrial" / "nl.xml"
	nl.write_text(nl.read_text().replace("NLD region 3", "NLD region X"))
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))
	assert r.returncode == 1 and "does not match index.json" in box["log"].read_text()
	assert not target(box, "terrestrial.xml").exists()


def test_without_an_index_the_full_list(box, tmp_path):
	src = results(tmp_path, index=False)
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))
	assert r.returncode == 0 and "no index of their parts" in box["log"].read_text()
	assert target(box, "terrestrial.xml").read_text() == terrestrial()


def test_an_index_that_does_not_match_its_checksum_is_not_used(box, tmp_path):
	"""A source of one's own: then the full list, which has a checksum of its own, not parts that nothing vouches for."""
	src = results(tmp_path)
	with open(src / "index.json", "a") as f:
		f.write(" ")
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))
	assert r.returncode == 0 and "no index of their parts" in box["log"].read_text()
	assert target(box, "terrestrial.xml").read_text() == terrestrial()


def test_set_to_the_default_leaves_no_empty_settings_file(box):
	"""set KEY= removes the key; a settings file that is empty then is removed, and one that is not there is not made
	(an empty /etc/channel-lists-update.conf stayed behind)."""
	conf = box["root"] / "etc" / "channel-lists-update.conf"
	r = run(box, "set", "COUNTRIES=")
	assert r.returncode == 0 and "removed" in r.stdout and not conf.exists(), r.stdout + r.stderr
	assert run(box, "set", "COUNTRIES=nl").returncode == 0 and conf.read_text() == "COUNTRIES=nl\n"
	assert run(box, "set", "COUNTRIES=").returncode == 0 and not conf.exists()
	conf.write_text("URL=https://example.org/x\nPOSITIONS=19.2e\n")
	assert run(box, "set", "POSITIONS=").returncode == 0 and conf.read_text() == "URL=https://example.org/x\n"


def test_suggest_shows_the_positions_of_the_tuners_as_positions(box, tmp_path):
	"""suggest names the positions of the tuners as the plugins do ("13.0E 19.2E 30.0W"), not in tenths ("130 192")."""
	src = results(tmp_path)
	(box["root"] / "etc" / "enigma2" / "settings").write_text(
		"config.Nims.0.diseqcA=130\nconfig.Nims.0.diseqcB=192\nconfig.Nims.0.diseqcC=3300\n")
	r = run(box, "suggest", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr
	assert "satellites.xml: choice all; set in the tuners: 13.0E 19.2E 30.0W\n" in r.stdout, r.stdout


def test_set_suggest_countries_and_status(box, tmp_path):
	src = results(tmp_path)
	conf = box["root"] / "etc" / "channel-lists-update.conf"
	conf.write_text("URL=https://example.org/x\nCOUNTRIES=de\n")
	assert run(box, "set", "COUNTRIES=NL,BE").returncode == 0
	assert conf.read_text() == "URL=https://example.org/x\nCOUNTRIES=nl,be\n"
	assert run(box, "set", "COUNTRIES=").returncode == 0 and "COUNTRIES" not in conf.read_text()
	assert run(box, "set", "POSITIONS=19.2N").returncode == 2 and run(box, "set", "URL=x").returncode == 2
	assert run(box, "-c", "holland", "update").returncode == 2
	r = run(box, "suggest", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr
	assert "terrestrial.xml: choice auto; proposal nl (the time zone); border area: be,de (add them with -c nl,be,de)" in r.stdout
	r = run(box, "countries", "terrestrial", "-s", str(src))
	assert "nl  Netherlands" in r.stdout and "11 regions" in r.stdout and "cables" not in r.stdout
	r = run(box, "status")
	assert "lists: satellites all, cables auto, terrestrial auto (box: strong" in r.stdout


def test_the_cron_job_repeats_the_choice(box, tmp_path):
	crontab = tmp_path / "crontab"
	fake = tmp_path / "fakecron"
	fake.write_text("#!/bin/sh\nif [ \"$1\" = -l ]; then cat %s 2>/dev/null; else cat > %s; fi\n" % (crontab, crontab))
	fake.chmod(0o755)
	cmd = (["busybox", "sh"] if box["shell"] == "busybox" else [box["shell"]]) + [str(SCRIPT), "-c", "nl,de", "-p", "19.2E", "-e", "cron"]
	env = dict(os.environ, SATUPD_ROOT=str(box["root"]), SATUPD_LOG=str(box["log"]), SATUPD_CRONTAB=str(fake),
		SATUPD_CONF=str(box["root"] / "etc" / "none.conf"))
	assert subprocess.run(cmd, capture_output=True, text=True, env=env).returncode == 0
	assert " -c nl,de -p 19.2E -e # channel-lists-update.sh" in crontab.read_text()


def test_proposal_for_the_lite_plugin_from_the_kept_index(box, tmp_path):
	src = results(tmp_path)
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(src)).returncode == 0  # keeps the index
	assert (box["root"] / "etc" / "enigma2" / "channellistsupdate" / "index.json").read_bytes() == (src / "index.json").read_bytes()
	(box["root"] / "etc" / "enigma2" / "channellistsupdate" / "tuners").write_text("192\n130\n")
	r = run(box, "proposal")
	assert r.returncode == 0, r.stdout + r.stderr
	sys.path.insert(0, str(ROOT / "clients" / "enigma2-lite" / "plugin" / "ChannelListsUpdateLite"))
	import logic  # the lite plugin reads exactly this output
	p = logic.parse_proposal(r.stdout)
	assert p["satellites"] == {"choice": "all", "proposal": ["192", "130"], "near": [], "have": [], "tuner": True}  # in the order of the tuners file
	assert p["cables"]["tuner"] is True and p["terrestrial"]["tuner"] is True
	(box["root"] / "proc" / "bus" / "nim_sockets").write_text("NIM Socket 0:\n\tType: DVB-S2\n")
	p = logic.parse_proposal(run(box, "proposal").stdout)
	assert p["satellites"]["tuner"] is True and p["cables"]["tuner"] is False and p["terrestrial"]["tuner"] is False
	assert p["terrestrial"]["proposal"] == ["nl"] and p["terrestrial"]["near"] == ["be", "de"]
	assert ("it", "Italy") in p["terrestrial"]["have"] and p["cables"]["have"] == [("de", "Germany"), ("nl", "Netherlands")]


def test_the_proposal_before_the_first_update(box):
	"""Without an index of an update: the country of the region or provider set in a tuner, which the image's own list names,
	then that of the time zone. The menu showed no country at all on an image without zone.tab, and on one with it the
	country of the time zone where a tuner had the region of another."""
	def countries_now():
		rows = [x.split("\t") for x in run(box, "proposal").stdout.splitlines()]
		assert not [r for r in rows if r[0] != "search" and (r[3] or r[4])]  # no border area, no countries to tick
		return {r[0]: r[2] for r in rows if r[0] in ("cables", "terrestrial")}
	(box["root"] / "etc" / "timezone").write_text("Europe/Berlin\n")
	assert countries_now() == {"cables": "de", "terrestrial": "de"}
	(box["root"] / "etc" / "tuxbox" / "terrestrial.xml").write_text(terrestrial(), encoding="utf-8")
	settings(box, "config.Nims.2.terrestrial=NLD region 4")
	assert countries_now() == {"cables": "de", "terrestrial": "nl"}
	(box["root"] / "usr" / "share" / "zoneinfo").mkdir(parents=True)
	(box["root"] / "usr" / "share" / "zoneinfo" / "zone.tab").write_text("DE\t+5230+01322\tEurope/Berlin\n")
	assert countries_now() == {"cables": "de", "terrestrial": "nl"}
	assert not list((box["tmp"] / "tmpfs").iterdir())
	assert not (box["root"] / "etc" / "enigma2" / "channellistsupdate" / "index.json").exists()


def test_the_countries_known_before_the_first_update_are_those_of_the_plugin():
	from dvbgen.countries import ALPHA3_OF
	text = SCRIPT.read_text(encoding="utf-8")
	def table(name):
		return dict(pair.split("=") for pair in text.split("\n" + name + '="', 1)[1].split('"', 1)[0].split())
	zones = up.countries.TIMEZONES
	assert table("FIRST_ZONES") == {zone: code.lower() for zone, code in zones.items()}
	codes = set(zones.values()) | set(up.countries.NEIGHBOURS)
	assert table("FIRST_COUNTRIES") == {ALPHA3_OF[code]: code.lower() for code in codes}


def test_proposal_says_which_search_lists_are_chosen(box):
	"""The lite plugin opens its screen of the search lists on this choice; short is the default."""
	sys.path.insert(0, str(ROOT / "clients" / "enigma2-lite" / "plugin" / "ChannelListsUpdateLite"))
	import logic

	def chosen():
		r = run(box, "proposal")
		assert r.returncode == 0, r.stdout + r.stderr
		assert [x for x in r.stdout.splitlines() if x.startswith("search")] == [r.stdout.splitlines()[3]]  # once, after the three lists
		return logic.parse_proposal(r.stdout)["search"]["choice"]

	assert chosen() == "short"
	for value, choice in (("extended", "extended"), ("short", "short"), ("extended", "extended"), ("", "short")):
		assert run(box, "set", "SEARCH_LISTS=" + value).returncode == 0
		assert chosen() == choice


RECEIVERS = ROOT / "tests" / "data" / "receivers"
SIMPLE = """config.Nims.0.dvbs.diseqcMode=diseqc_a_b_c_d
config.Nims.0.dvbs.diseqcA=192
config.Nims.0.dvbs.diseqcB=3601
config.Nims.0.dvbs.diseqcC=3600
config.Nims.0.dvbs.diseqcD=3601
config.Nims.1.dvbs.configMode=loopthrough
config.Nims.1.dvbs.diseqcA=130
config.Nims.2.dvbs.configMode=nothing
config.Nims.2.dvbs.advanced.sat.235.lnb=1
config.Nims.3.dvbs.configMode=satposdepends
config.Nims.3.dvbs.diseqcMode=positioner
"""


@pytest.mark.parametrize("settings,positions", [
	((RECEIVERS / "openatv801-vusolo4k" / "settings").read_text(), ["130", "192", "235", "282"]),
	((RECEIVERS / "openbh52-vuduo4k" / "settings").read_text(), ["130", "192", "235", "282"]),
	(SIMPLE, ["192"]),
	(SIMPLE.replace("\n", "\r\n"), ["192"]),
], ids=["openatv801-vusolo4k", "openbh52-vuduo4k", "simple", "simple-crlf"])
def test_tuner_positions_without_nothing_connected_and_idle_tuners(box, settings, positions):
	"""3600/3601 (automatic, nothing connected) are no positions (they counted as 0.0E and 0.1E), and a tuner in
	configMode equal, loopthrough, satposdepends or nothing has no dish of its own: what is left of its earlier
	setting does not count (real settings of an OpenATV 8.0.1 Solo4K and an OpenBH 5.2 Duo4K)."""
	(box["root"] / "etc" / "enigma2" / "settings").write_text(settings)
	r = run(box, "proposal")
	assert r.returncode == 0, r.stdout + r.stderr
	sys.path.insert(0, str(ROOT / "clients" / "enigma2-lite" / "plugin" / "ChannelListsUpdateLite"))
	import logic
	assert logic.parse_proposal(r.stdout)["satellites"]["proposal"] == positions


def test_tuners_file_without_nothing_connected(box):
	(box["root"] / "etc" / "enigma2" / "channellistsupdate" / "tuners").write_text("192\n3601\n3600\n-300\n")
	r = run(box, "proposal")
	sys.path.insert(0, str(ROOT / "clients" / "enigma2-lite" / "plugin" / "ChannelListsUpdateLite"))
	import logic
	assert logic.parse_proposal(r.stdout)["satellites"]["proposal"] == ["192", "-300"]



def test_set_positions_all_is_kept_where_all_is_the_default(box):
	"""An explicit choice stays in the settings file also when it equals the default of
	this box (all satellites on a box that is not weak), so it survives a change of the default (the limits of a weak
	box are provisional); only the empty value (the default of the box, the lite plugin's "Default of this box")
	removes the key."""
	conf = box["root"] / "etc" / "channel-lists-update.conf"
	assert run(box, "set", "POSITIONS=all").returncode == 0 and conf.read_text() == "POSITIONS=all\n"
	assert run(box, "set", "POSITIONS=").returncode == 0 and not conf.exists()


# --- a region or provider with another name in the new list (the table of names of the results) ---

ROWS = {"DE": [
	{"old": 'Old "Köln" & co', "key": "a", "kind": "1:1", "new": ["de:x:1"], "likely": "de:x:1", "names": ["DEU region 4"], "sources": ["oe-alliance"]},
	{"old": "Old split", "key": "b", "kind": "1:n", "new": ["de:x:1", "de:x:2"], "likely": "de:x:1", "names": ["DEU region 4", "DEU region 5"], "sources": ["oe-alliance"]}],
	"IT": [
	{"old": "Old gone", "key": "c", "kind": "dropped", "new": ["it:in-use"], "likely": "it:in-use", "names": ["Italy: channels in use"], "sources": ["oe-alliance"]},
	{"old": "Old nowhere", "key": "d", "kind": "1:1", "new": ["it:x:9"], "likely": "it:x:9", "names": ["Not in the list"], "sources": ["oe-alliance"]}]}


def with_table(tmp_path, kind="terrestrial", rows=None, good=True, terr=None):
	"""The results with metadata/<kind>-region-map.json, written as region_map.py does."""
	from dvbgen import region_map
	folder = results(tmp_path, terr or terrestrial().replace("DEU region 6", "Germany: channels in use").replace("ITA region 6", "Italy: channels in use"))
	top = folder.parents[1]
	(top / "metadata").mkdir()
	data = region_map.dumps({"about": "test", "source": "test", "countries": rows or ROWS})
	(top / "metadata" / (kind + "-region-map.json")).write_text(data, encoding="utf-8")
	assert json.loads(data)["countries"]
	sha = hashlib.sha256(data.encode("utf-8")).hexdigest() if good else "0" * 64
	(top / "SHA256SUMS").write_text("%s  metadata/%s-region-map.json\n" % (sha, kind))
	return folder


def settings(box, *lines):
	path = box["root"] / "etc" / "enigma2" / "settings"
	path.write_text("".join(x + "\n" for x in ("config.a=1",) + lines + ("config.z=2",)), encoding="utf-8")
	path.chmod(0o600)
	return path


def names_file(box):
	return box["root"] / "etc" / "enigma2" / "channellistsupdate" / "region-names"


def old_list(box, *names):
	"""The list of the image, with the old names."""
	nets = [Network("DE-%d" % i, n, "DEU", 5, [TerrestrialTransponder(474000000 + 8000000 * i)]) for i, n in enumerate(names)]
	path = box["root"] / "etc" / "tuxbox" / "terrestrial.xml"
	path.write_text(networks.write(TERRESTRIAL, nets, header="File created on " + CREATED), encoding="utf-8")


def block(data, name):
	"""The transponders of one region."""
	return data.split(' name="%s"' % name)[1].split(">", 1)[1].split("</terrestrial>")[0]


def test_an_old_name_works_while_enigma2_runs(box, tmp_path):
	"""The running enigma2 writes its settings when it stops: they stay as they are, the list has both names and the
	lite plugin gets the names to set. A second run changes nothing."""
	src = with_table(tmp_path)
	old_list(box, 'Old "Köln" & co')
	path = settings(box, 'config.Nims.2.dvbt.terrestrial=Old "Köln" & co')
	before = path.read_bytes()
	r = run(box, "-l", "terrestrial", "-c", "it", "-s", str(src), gui="yes")
	assert r.returncode == 0, r.stdout + r.stderr
	data = target(box, "terrestrial.xml").read_text(encoding="utf-8")
	assert block(data, "Old &quot;Köln&quot; &amp; co") == block(data, "DEU region 4")
	assert data.count("<terrestrial ") == data.count("</terrestrial>") and "ITA region 1" in data
	assert path.read_bytes() == before
	assert names_file(box).read_text(encoding="utf-8") == 'terrestrial\tOld "Köln" & co\tDEU region 4\ttodo\n'
	r = run(box, "-l", "terrestrial", "-c", "it", "-s", str(src), gui="yes")
	assert r.returncode == 0 and "unchanged" in r.stdout + box["log"].read_text()
	assert target(box, "terrestrial.xml").read_text(encoding="utf-8") == data


def test_an_old_name_is_set_while_enigma2_is_stopped_and_goes_back_with_restore(box, tmp_path):
	src = with_table(tmp_path)
	old_list(box, 'Old "Köln" & co')
	path = settings(box, 'config.Nims.2.terrestrial=Old "Köln" & co', 'config.Nims.2.other=Old "Köln" & co')
	before = path.read_bytes()
	r = run(box, "-l", "terrestrial", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr
	assert path.read_text(encoding="utf-8") == ('config.a=1\nconfig.Nims.2.terrestrial=DEU region 4\n'
		'config.Nims.2.other=Old "Köln" & co\nconfig.z=2\n')
	assert path.stat().st_mode & 0o777 == 0o600
	assert names_file(box).read_text(encoding="utf-8").endswith("\tdone\n")
	# the next update: the new name is in the list, the old one no longer
	assert run(box, "-l", "terrestrial", "-s", str(src)).returncode == 0
	assert "Köln" not in target(box, "terrestrial.xml").read_text(encoding="utf-8")
	r = run(box, "-l", "terrestrial", "restore")
	assert r.returncode == 0, r.stdout + r.stderr
	assert path.read_bytes() == before and not target(box, "terrestrial.xml").exists()


def test_a_country_without_any_list_changes_nothing_on_a_box_that_has_it_set(box, tmp_path):
	"""Brazil has ISDB-T: its names go to an ID no list has (dvbgen/region_map.py). A list without the name in a tuner is not installed
	(enigma2 would take its first region); a chosen country without a list is only a note."""
	src = with_table(tmp_path, rows={"BR": [{"old": "Brazil: all channels, scan list", "kind": "dropped", "new": ["br:all"], "likely": "br:all",
		"names": ["br:all"], "sources": ["own"]}]})
	path = settings(box, "config.Nims.2.dvbt.terrestrial=Brazil: all channels, scan list")
	before = path.read_bytes()
	r = run(box, "-l", "terrestrial", "-c", "br,it", "-s", str(src))
	assert r.returncode == 1 and "'Brazil: all channels, scan list' is set in a tuner but not in the list" in r.stdout + box["log"].read_text()
	assert path.read_bytes() == before and not names_file(box).exists() and not target(box, "terrestrial.xml").exists()
	settings(box)
	r = run(box, "-l", "terrestrial", "-c", "br,it", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr
	assert "no list of BR in the results" in r.stdout + box["log"].read_text() and "ITA region 1" in target(box, "terrestrial.xml").read_text(encoding="utf-8")


def test_restore_while_enigma2_runs_leaves_the_way_back_to_the_lite_plugin(box, tmp_path):
	src = with_table(tmp_path)
	old_list(box, "Old split")
	settings(box, "config.Nims.2.terrestrial=Old split")
	assert run(box, "-l", "terrestrial", "-s", str(src)).returncode == 0
	assert run(box, "-l", "terrestrial", "restore", gui="yes").returncode == 0
	assert names_file(box).read_text(encoding="utf-8") == "terrestrial\tGermany: channels in use\tOld split\ttodo\n"


@pytest.mark.parametrize("old,new", [("Old split", "Germany: channels in use"), ("Old gone", "Italy: channels in use")])
def test_a_split_or_gone_region_gets_the_list_of_the_country(box, tmp_path, old, new):
	src = with_table(tmp_path)
	path = settings(box, "config.Nims.2.dvbt.terrestrial=" + old)  # not in a list on the box: after a flash
	r = run(box, "-l", "terrestrial", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr
	assert "terrestrial=%s\n" % new in path.read_text(encoding="utf-8")


def test_the_full_list_has_the_old_name_too(box, tmp_path):
	src = with_table(tmp_path)
	settings(box, "config.Nims.2.dvbt.terrestrial=Old split")
	r = run(box, "-l", "terrestrial", "-c", "all", "-s", str(src), gui="yes")
	assert r.returncode == 0, r.stdout + r.stderr
	assert ' name="Old split"' in target(box, "terrestrial.xml").read_text(encoding="utf-8")


@pytest.mark.parametrize("old,good", [("Old nowhere", True), ("Unknown", True), ("Old split", False)])
def test_a_name_without_an_answer_is_refused_as_before(box, tmp_path, old, good):
	"""Its region is not in the new list, the table does not know it, or the table does not match its checksum."""
	src = with_table(tmp_path, good=good)
	old_list(box, old)
	path = settings(box, "config.Nims.2.dvbt.terrestrial=" + old)
	before = path.read_bytes()
	r = run(box, "-l", "terrestrial", "-c", "de", "-s", str(src))
	assert r.returncode == 1 and "'%s' is set in a tuner but not in the list put together" % old in box["log"].read_text()
	assert path.read_bytes() == before and not target(box, "terrestrial.xml").exists() and not names_file(box).exists()
	if not good:
		assert "does not match its checksum" in box["log"].read_text()


def test_a_cable_provider_with_another_name(box, tmp_path):
	rows = {"NL": [{"old": "Old cable", "key": "x", "kind": "1:1", "new": ["nl:cable:x"], "likely": "nl:cable:x", "names": ["NLD provider 3"], "sources": ["openpli"]}]}
	src = with_table(tmp_path, "cables", rows)
	path = settings(box, "config.Nims.1.cable.scan_provider=Old cable", "config.Nims.2.terrestrial=Old cable")
	r = run(box, "-l", "cables", "-C", "de", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr
	data = target(box, "cables.xml").read_text()
	assert ' name="Old cable"' in data and "NLD provider 3" in data
	assert "cable.scan_provider=NLD provider 3\nconfig.Nims.2.terrestrial=Old cable\n" in path.read_text()


def test_the_country_is_that_of_the_new_region(box, tmp_path):
	"""The list of the image has a few providers under another country than the results (a German Zug)."""
	rows = {"DE": [{"old": "Zug", "key": "x", "kind": "1:1", "new": ["nl:cable:x"], "likely": "nl:cable:x", "names": ["NLD provider 3"], "sources": ["oe-alliance"]}]}
	src = with_table(tmp_path, "cables", rows)
	nets = [Network("DE-zug", "Zug", "DEU", 9, [CableTransponder(113000, 6900000)])]
	(box["root"] / "etc" / "tuxbox" / "cables.xml").write_text(networks.write(CABLE, nets, header="File created on " + CREATED))
	path = settings(box, "config.Nims.1.dvbc.scan_provider=Zug")
	r = run(box, "-l", "cables", "-s", str(src))
	assert r.returncode == 0, r.stdout + r.stderr
	assert "scan_provider=NLD provider 3\n" in path.read_text() and "DEU" not in target(box, "cables.xml").read_text()


def test_dry_run_leaves_the_names_alone(box, tmp_path):
	src = with_table(tmp_path)
	path = settings(box, "config.Nims.2.dvbt.terrestrial=Old split")
	before = path.read_bytes()
	assert run(box, "-n", "-l", "terrestrial", "-s", str(src)).returncode == 0
	assert path.read_bytes() == before and not names_file(box).exists()
	assert not list((tmp_path / "tmpfs").iterdir())


# --- a list on the box in another encoding: the cables.xml of OpenATV declares iso-8859-1 ---------------------------

def image_cables(box, codec="iso-8859-1"):
	nets = [Network("DE-k", 'Kabel "Köln" é & co', "DEU", 9, [CableTransponder(113000, 6900000)]), Network("DE-l", "Plain", "DEU", 9, [CableTransponder(121000, 6900000)])]
	text = networks.write(CABLE, nets, header="File created on " + CREATED)
	assert 'encoding="UTF-8"' in text
	(box["root"] / "etc" / "tuxbox" / "cables.xml").write_bytes(text.replace("UTF-8", codec, 1).encode(codec))


@pytest.mark.parametrize("codec", ["iso-8859-1", "ISO-8859-15", "windows-1252", "utf-8"])
@pytest.mark.parametrize("name", ['Kabel "Köln" é & co', "Plain"])
def test_the_country_of_a_provider_in_the_encoding_of_the_image(box, tmp_path, name, codec):
	"""The proposal is the country of the provider (Germany), not that of the time zone (the Netherlands)."""
	image_cables(box, codec)
	settings(box, "config.Nims.1.dvbc.scan_provider=" + name)
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(results(tmp_path))).returncode == 0  # keeps the index
	r = run(box, "proposal")
	row = [x for x in r.stdout.splitlines() if x.startswith("cables\t")][0].split("\t")
	assert r.returncode == 0 and row[2] == "de", r.stdout + r.stderr


def test_a_name_of_before_in_the_encoding_of_the_image_goes_back(box, tmp_path):
	old = 'Kabel "Köln" é & co'
	rows = {"DE": [{"old": old, "key": "x", "kind": "1:1", "new": ["nl:cable:x"], "likely": "nl:cable:x", "names": ["NLD provider 3"], "sources": ["openpli"]}]}
	image_cables(box)
	path = settings(box, "config.Nims.1.dvbc.scan_provider=" + old)
	before = path.read_bytes()
	r = run(box, "-l", "cables", "-s", str(with_table(tmp_path, "cables", rows)))
	assert r.returncode == 0 and "scan_provider=NLD provider 3\n" in path.read_text(encoding="utf-8"), r.stdout + r.stderr
	r = run(box, "-l", "cables", "restore")
	assert r.returncode == 0 and path.read_bytes() == before, r.stdout + r.stderr


def test_the_list_of_an_atsc_tuner_in_the_encoding_of_the_image_is_not_lost(box, tmp_path):
	"""enigma2 would silently take the first list: the update is refused, as with a UTF-8 file."""
	from dvbgen.formats import networkxml
	from dvbgen.model import AtscTransponder
	def atsc(names):
		return networkxml.format_atsc([Network("XX-%d" % i, n, transponders=[AtscTransponder(frequency_hz=57000000 + 6000000 * i, modulation=6, system=0)]) for i, n in enumerate(names)])
	src = results(tmp_path)
	data = atsc(["Canada", "United States", "Mexico", "Korea"]).encode("utf-8")
	(src / "atsc.xml").write_bytes(data)
	with open(src / "SHA256SUMS", "a") as f:
		f.write("%s  atsc.xml\n" % hashlib.sha256(data).hexdigest())
	(box["root"] / "etc" / "tuxbox" / "atsc.xml").write_bytes(atsc(["Québec", "Canada"]).replace("UTF-8", "iso-8859-1", 1).encode("iso-8859-1"))
	(box["root"] / "proc" / "bus" / "nim_sockets").write_text("NIM Socket 0:\n\tType: ATSC\n")
	settings(box, "config.Nims.0.atsc.atsc=Québec")
	r = run(box, "-l", "atsc", "-s", str(src))
	assert r.returncode == 1 and "'Québec' is set in a tuner but not in the new list" in box["log"].read_text(encoding="utf-8"), r.stdout + r.stderr


@pytest.mark.parametrize("codec,name", [("iso-8859-15", "Šky €uro œ Ÿ Köln"), ("ISO-8859-15", "Ž"), ("windows-1252", "Šky – €uro “x” … Köln"),
	("iso-8859-1", "¤ ¦ ¨ ´ ¸ ¼ ½ ¾ é")])
def test_the_characters_in_which_the_encodings_differ(box, tmp_path, codec, name):
	nets = [Network("DE-k", name, "DEU", 9, [CableTransponder(113000, 6900000)])]
	text = networks.write(CABLE, nets, header="File created on " + CREATED)
	(box["root"] / "etc" / "tuxbox" / "cables.xml").write_bytes(text.replace("UTF-8", codec, 1).encode(codec))
	settings(box, "config.Nims.1.dvbc.scan_provider=" + name)
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(results(tmp_path))).returncode == 0  # keeps the index
	r = run(box, "proposal")
	row = [x for x in r.stdout.splitlines() if x.startswith("cables\t")][0].split("\t")
	assert r.returncode == 0 and row[2] == "de", r.stdout + r.stderr


def test_a_character_the_encoding_does_not_have_is_not_another_one(box, tmp_path):
	"""In iso-8859-15 the byte of the currency sign is the euro: a provider with the one is not the one with the other."""
	nets = [Network("DE-k", "Kabel €", "DEU", 9, [CableTransponder(113000, 6900000)])]
	text = networks.write(CABLE, nets, header="File created on " + CREATED)
	(box["root"] / "etc" / "tuxbox" / "cables.xml").write_bytes(text.replace("UTF-8", "iso-8859-15", 1).encode("iso-8859-15"))
	settings(box, "config.Nims.1.dvbc.scan_provider=Kabel ¤")
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(results(tmp_path))).returncode == 0
	row = [x for x in run(box, "proposal").stdout.splitlines() if x.startswith("cables\t")][0].split("\t")
	assert row[2] == "nl"  # the time zone


def test_a_download_with_a_nul_byte_is_refused(box, tmp_path):
	src = results(tmp_path, index=False)
	path = src / "terrestrial.xml"
	path.write_bytes(path.read_bytes().replace(b"DEU region 1", b"DEU\0region 1", 1))
	(src / "SHA256SUMS").write_text("%s  terrestrial.xml\n" % hashlib.sha256(path.read_bytes()).hexdigest())
	r = run(box, "-l", "terrestrial", "-c", "all", "-s", str(src))
	assert r.returncode == 1 and "NUL" in box["log"].read_text(), r.stdout + r.stderr
	assert not target(box, "terrestrial.xml").exists()


@pytest.mark.parametrize("choice", [(), ("-C", "de")], ids=["proposal", "chosen"])
def test_a_search_list_set_in_a_tuner_is_in_the_list(box, tmp_path, choice):
	"""The short search list is the default, but a tuner set to another one needs that one (as in the plugin)."""
	src = results(tmp_path)
	(box["root"] / "etc" / "tuxbox" / "cables.xml").write_text(cables(), encoding="utf-8")
	settings(box, "config.Nims.1.dvbc.scan_provider=CableBruteforce All")
	for _ in range(2):  # the second time nothing changes
		r = run(box, "-l", "cables", *choice, "-s", str(src))
		assert r.returncode == 0, box["log"].read_text()
	data = target(box, "cables.xml").read_bytes()
	country, other = (b"DEU", b"NLD") if choice else (b"NLD", b"DEU")
	assert b"CableBruteforce All" in data and country in data and other not in data
	assert "every search list" in box["log"].read_text()


def test_the_index_of_the_default_source_is_always_there(box, tmp_path):
	"""index.json can not be read for a moment: the list of the chosen country stays, not the list of every country
	comes in its place, nor on a box without a list yet. Who takes the full list does not need the index."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget, not the fake one in PATH")
	src = results(tmp_path)
	assert run(box, "-l", "terrestrial", "-c", "it", "-s", str(src)).returncode == 0
	before = target(box, "terrestrial.xml").read_bytes()
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	(bin_dir / "wget").write_text('#!/bin/sh\nfor a in "$@"; do case $a in --help) echo "GNU Wget 1.21"; exit 0 ;; https:*) url=$a ;; esac; done\n'
		'case $url in */index.json) exit 8 ;; */formats/enigma2/*) cat "%s/${url##*/formats/enigma2/}" ;; *) exit 8 ;; esac\n' % src)
	(bin_dir / "wget").chmod(0o755)
	env = {"PATH": "%s:%s" % (bin_dir, os.environ.get("PATH", "/usr/bin:/bin")), "SATUPD_DOWNLOADER": "wget"}
	r = run(box, "-l", "terrestrial", "-c", "it", more=env)
	assert r.returncode == 1 and "index.json" in box["log"].read_text(), box["log"].read_text()
	assert target(box, "terrestrial.xml").read_bytes() == before
	assert run(box, "-l", "cables", more=env).returncode == 1 and not target(box, "cables.xml").exists()
	assert run(box, "-l", "terrestrial", "-c", "all", more=env).returncode == 0, box["log"].read_text()
	assert b"NLD region 3" in target(box, "terrestrial.xml").read_bytes()


def test_a_choice_that_does_not_fit_on_the_flash_leaves_the_settings_file(box):
	"""Back to the default (KEY=) on a full flash: the new settings file stayed empty, was taken for "nothing left", and
	every setting was gone while the script said it was saved."""
	conf = box["tmp"] / "conf"
	text = "URL=https://example.org/x\nCOUNTRIES=nl\nPOSITIONS=all\n"
	conf.write_text(text)
	box["log"] = "/dev/null"
	full = "import os, resource, signal, sys; signal.signal(signal.SIGXFSZ, signal.SIG_IGN); " \
		"resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0)); os.execvp(sys.argv[1], sys.argv[1:])"  # no file can grow
	cmd = ["busybox", "sh"] if box["shell"] == "busybox" else [box["shell"]]
	for pair in ("COUNTRIES=", "COUNTRIES=de"):
		r = subprocess.run([sys.executable, "-c", full] + cmd + [str(SCRIPT), "set", pair], capture_output=True, text=True,
			env=dict(os.environ, SATUPD_ROOT=str(box["root"]), SATUPD_CONF=str(conf), SATUPD_LOG="/dev/null"))
		assert r.returncode == 1 and "ERROR: could not write" in r.stdout, r.stdout + r.stderr
		assert conf.read_text() == text
		assert not list(box["tmp"].glob("conf.new*"))


@pytest.mark.parametrize("stale", ["Universal", "UTC", "Etc/UTC"])
def test_the_time_zone_of_the_link_when_etc_timezone_names_no_place(box, tmp_path, stale):
	"""enigma2 of OpenPLi up to 7.2 sets only the link /etc/localtime; /etc/timezone keeps the Universal of the image."""
	(box["root"] / "etc" / "timezone").write_text(stale + "\n")
	(box["root"] / "etc" / "localtime").symlink_to("/usr/share/zoneinfo/Europe/Amsterdam")
	r = run(box, "-l", "terrestrial", "-s", str(results(tmp_path)))
	assert r.returncode == 0 and "_common nl (the time zone of the box)" in r.stdout, r.stdout + r.stderr
