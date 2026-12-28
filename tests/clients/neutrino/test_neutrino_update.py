"""clients/neutrino/channel-lists-update-neutrino.sh: the scan lists of a Neutrino receiver from formats/neutrino/ of the
results branch, run with sh, dash and BusyBox sh against a fake results folder (file:// with curl, or a local copy)."""
import hashlib
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "clients" / "neutrino" / "channel-lists-update-neutrino.sh"
LIB = ROOT / "clients" / "shell" / "lists-common.sh"
LUA = ROOT / "clients" / "neutrino" / "channel-lists-update.lua"
SHELLS = [s for s in ("sh", "dash", "busybox") if shutil.which(s)]
HEADER = ('<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tNeutrino {what}, made from the enigma2 lists of this run\n'
	'\tFile created on {date}\n-->\n')


def shell_cmd(shell):
	return ["busybox", "sh"] if shell == "busybox" else [shell]


def satellites(n=60, tps=1, date="Saturday, 19th of December 2026 12:00:00 [UTC]", name="Sat"):
	out = [HEADER.format(what="satellites.xml", date=date), "<satellites>\n"]
	for i in range(n):
		out.append(f'\t<sat name="{i}.0E {name} {i}" flags="1" position="{i * 10}">\n')
		for t in range(tps):
			out.append(f'\t\t<transponder frequency="{10700000 + t * 1000}" symbol_rate="27500000" polarization="0" '
				'fec_inner="3" system="0" modulation="1" />\n')
		out.append("\t</sat>\n")
	out.append("</satellites>\n")
	return "".join(out)


def cables(n=3, tps=2, date="Saturday, 19th of December 2026 12:00:00 [UTC]"):
	out = [HEADER.format(what="cables.xml", date=date), "<cables>\n"]
	for i in range(n):
		out.append(f'\t<cable name="Provider {i}" flags="9">\n')
		for t in range(tps):
			out.append(f'\t\t<transponder frequency="{114000 + t * 8000}" symbol_rate="6900000" fec_inner="9" '
				'modulation="5" system="0" />\n')
		out.append("\t</cable>\n")
	out.append("</cables>\n")
	return "".join(out)


def terrestrial(country, n=2, tps=2, date="Saturday, 19th of December 2026 12:00:00 [UTC]"):
	out = [HEADER.format(what="terrestrial.xml", date=date), "<locations>\n"]
	for i in range(n):
		out.append(f'\t<terrestrial name="{country} region {i} &amp; more" flags="5">\n')
		for t in range(tps):
			out.append(f'\t\t<transponder frequency="{474000 + t * 8000}" bandwidth="0" constellation="6" '
				'transmission_mode="2" code_rate_HP="9" code_rate_LP="9" guard_interval="4" hierarchy="4" system="0" />\n')
		out.append("\t</terrestrial>\n")
	out.append("</locations>\n")
	return "".join(out)


def results(path, files=None, sums=True):
	"""A fake formats/neutrino/ folder: satellites, cables, nl, generic and gb in two parts, with SHA256SUMS."""
	files = files if files is not None else {
		"satellites.xml": satellites(), "cables.xml": cables(),
		"terrestrial/nl.xml": terrestrial("nl"), "terrestrial/generic.xml": terrestrial("generic", 1),
		"terrestrial/gb-1.xml": terrestrial("gb-a", 3), "terrestrial/gb-2.xml": terrestrial("gb-b", 4)}
	path.mkdir(parents=True, exist_ok=True)
	lines = []
	for name, text in files.items():
		(path / name).parent.mkdir(parents=True, exist_ok=True)
		(path / name).write_text(text)
		lines.append(f"{hashlib.sha256(text.encode()).hexdigest()}  {name}\n")
	if sums:
		(path / "SHA256SUMS").write_text("".join(sorted(lines)))
	return path


@pytest.fixture(params=SHELLS)
def box(request, tmp_path):
	"""A fake Neutrino file system under tmp_path/root with the image's own lists in /var/tuxbox/config."""
	root = tmp_path / "root"
	config = root / "var" / "tuxbox" / "config"
	config.mkdir(parents=True)
	(config / "satellites.xml").write_text(satellites(40, name="Image"))
	(config / "cables.xml").write_text(cables(1))
	(tmp_path / "tmpfs").mkdir()
	return {"root": root, "config": config, "shell": request.param, "tmp": tmp_path, "log": tmp_path / "update.log",
		"results": results(tmp_path / "results"), "bin": None}


def env_of(box, **extra):
	env = dict(os.environ, SATUPD_ROOT=str(box["root"]), SATUPD_LOG=str(box["log"]), SATUPD_TMP=str(box["tmp"] / "tmpfs"),
		SATUPD_DOWNLOADER="curl")
	if box["bin"]:
		env["PATH"] = f"{box['bin']}:{os.environ.get('PATH', '/usr/bin:/bin')}"
	env.update({k: str(v) for k, v in extra.items()})
	return env


def run(box, *args, url=True, **extra):
	cmd = shell_cmd(box["shell"]) + [str(SCRIPT)]
	if url:
		cmd += ["-u", (box["results"]).as_uri()]
	return subprocess.run(cmd + list(args), capture_output=True, text=True, env=env_of(box, **extra))


def fake(box, name, body):
	"""A program of the box (pidof, pzapit, curl, wget, crontab) in PATH; BusyBox sh runs its own applets instead."""
	if box["shell"] == "busybox" and name in ("pidof", "wget", "sync", "mkdir", "mktemp"):
		pytest.skip("busybox sh runs its own applets, not the fake ones in PATH")
	box["bin"] = box["bin"] or box["tmp"] / "bin"
	box["bin"].mkdir(exist_ok=True)
	(box["bin"] / name).write_text("#!/bin/sh\n" + body)
	(box["bin"] / name).chmod(0o755)


def leftovers(box):
	return sorted(p.name for p in box["config"].iterdir() if p.name.startswith("."))


# --- basics ---------------------------------------------------------------------------------------------------------

def test_syntax_in_every_shell():
	for shell in SHELLS:
		for path in (SCRIPT, LIB):
			assert subprocess.run(shell_cmd(shell) + ["-n", str(path)]).returncode == 0, (shell, path)


def test_shellcheck_when_installed():
	if not shutil.which("shellcheck"):
		pytest.skip("shellcheck not installed (the lint job runs it)")
	r = subprocess.run(["shellcheck", "-x", str(SCRIPT), str(LIB)], capture_output=True, text=True)
	assert r.returncode == 0, r.stdout


def test_unknown_option_and_command_show_usage(box):
	for args in (["-x"], ["frobnicate"]):
		r = run(box, *args, url=False)
		assert r.returncode == 2 and "Usage" in r.stdout, args


@pytest.mark.parametrize("args", [["-c", "NL"], ["-c", "nl-x"], ["-c", "x; rm -rf /"], ["-p", "a"], ["-R", "reboot"],
	["-o", "satellites,services"]], ids=["upper", "part", "shell", "cable-part", "reload", "lists"])
def test_wrong_values_are_refused(box, args):
	r = run(box, *args)
	assert r.returncode == 2, r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")


def test_the_shared_functions_come_from_lists_common(box, tmp_path):
	"""The script keeps no copy of the download and log functions; without lists-common.sh it says so."""
	text = SCRIPT.read_text()
	for name in ("fetch()", "busybox_wget()", "sha256_of()", "trim_log()", "copy_whole()"):
		assert name in LIB.read_text() and name not in text, name
	lone = tmp_path / "lone"
	lone.mkdir()
	shutil.copy(SCRIPT, lone / SCRIPT.name)
	r = subprocess.run(shell_cmd(box["shell"]) + [str(lone / SCRIPT.name), "status"], capture_output=True, text=True,
		env=env_of(box))
	assert r.returncode == 1 and "lists-common.sh not found" in r.stdout
	shutil.copy(LIB, lone / LIB.name)  # as in the release archive: both in one folder
	r = subprocess.run(shell_cmd(box["shell"]) + [str(lone / SCRIPT.name), "status"], capture_output=True, text=True,
		env=env_of(box))
	assert r.returncode == 0 and "satellites.xml: 40 entries" in r.stdout, r.stdout


# --- download, checks, install ----------------------------------------------------------------------------------------

def test_download_installs_the_three_lists_with_backups_of_the_image(box):
	r = run(box, "-c", "nl")
	assert r.returncode == 0, r.stdout + r.stderr
	res, cfg = box["results"], box["config"]
	assert (cfg / "satellites.xml").read_text() == (res / "satellites.xml").read_text()
	assert (cfg / "cables.xml").read_text() == (res / "cables.xml").read_text()
	assert (cfg / "terrestrial.xml").read_text() == (res / "terrestrial" / "nl.xml").read_text()
	assert (cfg / "satellites.xml.orig").read_text() == satellites(40, name="Image")
	assert (cfg / "terrestrial.xml.channel-lists-update").exists()  # the image had none
	assert (cfg / "terrestrial.xml.channel-lists-update.source").read_text().strip() == "terrestrial/nl.xml"
	assert "COUNTRY=nl" in (cfg / "channel-lists-update-neutrino.conf").read_text()
	assert r.stdout.count("checksum matches SHA256SUMS") == 3
	assert "Neutrino is not running" in r.stdout or "pzapit" in r.stdout
	assert leftovers(box) == [] and not list((box["tmp"] / "tmpfs").iterdir())
	# the next run reads the country from the settings file; a new date line alone is no change
	results(box["results"], {"satellites.xml": satellites(date="Sunday"), "cables.xml": cables(),
		"terrestrial/nl.xml": terrestrial("nl")})
	r = run(box)
	assert r.returncode == 0 and "up to date" in r.stdout, r.stdout
	assert (cfg / "satellites.xml").read_text() == satellites()  # not rewritten for the date


def test_gui_neutrino_of_tuxbox_keeps_its_lists_in_etc_neutrino_config(box):
	"""The images of tuxbox-neutrino (gui-neutrino on Yocto) have no /var/tuxbox/config: the lists and the settings
	file go to /etc/neutrino/config, and no /var/tuxbox/config is made."""
	shutil.rmtree(box["root"] / "var")
	config = box["root"] / "etc" / "neutrino" / "config"
	config.mkdir(parents=True)
	(config / "satellites.xml").write_text(satellites(40, name="Image"))
	r = run(box, "-c", "nl", "-o", "all", "-R", "none")
	assert r.returncode == 0, r.stdout + r.stderr
	assert "Sat 59" in (config / "satellites.xml").read_text() and (config / "terrestrial.xml").exists()
	assert (config / "channel-lists-update-neutrino.conf").read_text() == "COUNTRY=nl\n"
	assert not (box["root"] / "var").exists()
	r = run(box, "status", url=False)
	assert "lists in: %s/etc/neutrino/config" % box["root"] in r.stdout and "country of terrestrial.xml: nl" in r.stdout, r.stdout


def test_without_a_country_terrestrial_is_left_alone(box):
	r = run(box)
	assert r.returncode == 0 and "no country chosen" in r.stdout, r.stdout
	assert not (box["config"] / "terrestrial.xml").exists()
	assert (box["config"] / "satellites.xml").read_text() == satellites()


def test_only_some_lists(box):
	r = run(box, "-o", "cables")
	assert r.returncode == 0, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables()
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")


def test_a_checksum_error_installs_nothing(box):
	(box["results"] / "cables.xml").write_text(cables(4))  # SHA256SUMS still has the old one
	r = run(box, "-c", "nl")
	assert r.returncode == 1 and "cables.xml does not match SHA256SUMS" in r.stdout, r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")  # not even satellites
	assert not (box["config"] / "terrestrial.xml").exists()
	assert not (box["config"] / "channel-lists-update-neutrino.conf").exists()  # the choice is not kept either
	assert leftovers(box) == []


HALF = satellites()[: len(satellites()) // 2]


@pytest.mark.parametrize("name,text,reason", [
	("satellites.xml", HALF, "incomplete"),
	("satellites.xml", satellites().replace("</sat>\n", "", 1), "damaged"),
	("satellites.xml", satellites(20), "at least 50"),
	("satellites.xml", "not xml\n", "not an XML file"),
	("satellites.xml", satellites().replace("<satellites>", '<!DOCTYPE x [<!ENTITY a "b">]>\n<satellites>'), "DOCTYPE"),
	("satellites.xml", satellites().replace('polarization="0" ', "", 1), "without polarization"),
	("satellites.xml", satellites().replace('position="0"', 'position="x"', 1), "without a position"),
	("satellites.xml", satellites().replace('encoding="UTF-8"', 'encoding="ISO-8859-1"'), "UTF-8"),
	("cables.xml", cables().replace('symbol_rate="6900000" ', "", 1), "without symbol_rate"),
	("cables.xml", cables(256, 1), "at most 255"),
	("terrestrial/nl.xml", terrestrial("nl", 240, 1), "at most 239"),
	("terrestrial/nl.xml", terrestrial("nl").replace(" />", ">", 1), "not closed"),
], ids=["half", "unbalanced", "few", "not-xml", "doctype", "no-pol", "no-position", "latin1", "no-sr", "cables-limit",
	"terrestrial-limit", "not-closed"])
# Short ids: a whole file in an id ends up in PYTEST_CURRENT_TEST, too large for the environment of a subprocess.
def test_bad_lists_are_refused_and_nothing_changes(box, name, text, reason):
	files = {"satellites.xml": satellites(), "cables.xml": cables(), "terrestrial/nl.xml": terrestrial("nl")}
	files[name] = text
	results(box["results"], files)
	r = run(box, "-c", "nl")
	assert r.returncode == 1 and reason in r.stdout, r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")
	assert (box["config"] / "cables.xml").read_text() == cables(1)
	assert not (box["config"] / "terrestrial.xml").exists() and leftovers(box) == []


def test_xmllint_when_installed_refuses_what_grep_lets_through(box):
	if not shutil.which("xmllint"):
		pytest.skip("xmllint not installed")
	results(box["results"], {"satellites.xml": satellites().replace('name="1.0E', 'name="1.0E <', 1),
		"cables.xml": cables()})
	r = run(box)
	assert r.returncode == 1 and "not well-formed" in r.stdout, r.stdout


def test_a_large_drop_is_refused_unless_forced_but_not_for_another_country(box):
	assert run(box, "-c", "nl").returncode == 0
	results(box["results"], {"satellites.xml": satellites(60), "cables.xml": cables(3, 1),
		"terrestrial/nl.xml": terrestrial("nl"), "terrestrial/generic.xml": terrestrial("generic", 1, 1)})
	r = run(box)
	assert r.returncode == 1 and "more than 25% fewer" in r.stdout and "-f" in r.stdout, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables()
	r = run(box, "-f")
	assert r.returncode == 0 and (box["config"] / "cables.xml").read_text() == cables(3, 1)
	# another country is another list: 2 transponders instead of 4 is no drop
	r = run(box, "-o", "terrestrial", "-c", "generic")
	assert r.returncode == 0, r.stdout
	assert (box["config"] / "terrestrial.xml").read_text() == terrestrial("generic", 1, 1)


def test_the_first_install_is_not_compared_with_the_image(box):
	"""The image's own cables.xml (here 1 provider, 2 transponders) is much smaller than the published one."""
	results(box["results"], {"satellites.xml": satellites(), "cables.xml": cables(50, 4)})
	r = run(box)
	assert r.returncode == 0, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables(50, 4)


def test_dry_run_changes_nothing(box):
	r = run(box, "-n", "-c", "nl")
	assert r.returncode == 0 and r.stdout.count("would install") == 3, r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")
	assert sorted(p.name for p in box["config"].iterdir()) == ["cables.xml", "satellites.xml"]


# --- countries and parts ----------------------------------------------------------------------------------------------

def test_countries_and_the_regions_of_each_part(box):
	r = run(box, "countries")
	assert r.returncode == 0, r.stdout
	assert r.stdout.splitlines() == ["gb (2 parts: gb-1 to gb-2)", "generic", "nl"]
	r = run(box, "countries", "gb")
	assert r.stdout.splitlines() == ["gb-1  3 regions: gb-a region 0 & more ... gb-a region 2 & more",
		"gb-2  4 regions: gb-b region 0 & more ... gb-b region 3 & more"], r.stdout
	r = run(box, "countries", "xx")
	assert r.returncode == 1 and "no terrestrial list for xx" in r.stdout


def test_a_country_in_parts_needs_a_part(box):
	r = run(box, "-c", "gb")
	assert r.returncode == 1 and "published in parts" in r.stdout and "-c gb-1" in r.stdout, r.stdout
	assert not (box["config"] / "terrestrial.xml").exists()
	r = run(box, "-c", "gb-2")
	assert r.returncode == 0, r.stdout
	assert (box["config"] / "terrestrial.xml").read_text() == terrestrial("gb-b", 4)
	assert "from terrestrial/gb-2.xml" in run(box, "status").stdout


def test_an_unknown_country_is_an_error(box):
	r = run(box, "-c", "xx")
	assert r.returncode == 1 and "no terrestrial list for xx" in r.stdout


def test_cables_in_parts(box):
	results(box["results"], {"satellites.xml": satellites(), "cables-1.xml": cables(2), "cables-2.xml": cables(5)})
	r = run(box, "-o", "cables")
	assert r.returncode == 0 and "choose one with -p" in r.stdout, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables(1)
	r = run(box, "-o", "cables", "-p", "2")
	assert r.returncode == 0 and (box["config"] / "cables.xml").read_text() == cables(5)


# --- restore ----------------------------------------------------------------------------------------------------------

def test_previous_swaps_and_original_gives_the_image_lists(box):
	cfg = box["config"]
	assert run(box, "-c", "nl").returncode == 0
	results(box["results"], {"satellites.xml": satellites(60, 2), "cables.xml": cables(),
		"terrestrial/nl.xml": terrestrial("nl"), "terrestrial/gb-1.xml": terrestrial("gb-a", 3)})
	assert run(box, "-c", "gb-1").returncode == 0
	assert (cfg / "satellites.xml").read_text() == satellites(60, 2)
	r = run(box, "previous", url=False)
	assert r.returncode == 0, r.stdout
	assert (cfg / "satellites.xml").read_text() == satellites()
	assert (cfg / "terrestrial.xml").read_text() == terrestrial("nl")
	assert "from terrestrial/nl.xml" in run(box, "status", url=False).stdout
	r = run(box, "previous", url=False)  # again: undo
	assert (cfg / "satellites.xml").read_text() == satellites(60, 2)
	assert (cfg / "terrestrial.xml").read_text() == terrestrial("gb-a", 3)
	r = run(box, "original", url=False)
	assert r.returncode == 0, r.stdout
	assert (cfg / "satellites.xml").read_text() == satellites(40, name="Image")
	assert (cfg / "cables.xml").read_text() == cables(1)
	assert not (cfg / "terrestrial.xml").exists()  # the image had none
	assert sorted(p.name for p in cfg.iterdir()) == ["cables.xml", "channel-lists-update-neutrino.conf", "satellites.xml"]
	r = run(box, "original", url=False)
	assert r.returncode == 0 and "nothing to put back" in r.stdout


def test_an_incomplete_backup_is_never_put_back(box):
	assert run(box).returncode == 0
	(box["config"] / "satellites.xml.orig").write_text(HALF)
	r = run(box, "original", url=False)
	assert r.returncode == 1 and "incomplete" in r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites()


def test_a_failed_copy_leaves_no_half_backup(box):
	"""A full flash: cp writes half a file. The update stops, no half .orig or backup stays, the list is untouched."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own cp applet, not the fake one in PATH")
	fake(box, "cp", 'eval "last=\\${$#}"\nhead -c 100 "$1" > "$last"\nexit 1\n')
	r = run(box)
	assert r.returncode == 1 and "flash full" in r.stdout, r.stdout
	assert not (box["config"] / "satellites.xml.orig").exists() and leftovers(box) == []
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")


def files_of(box):
	return {p.name: p.read_bytes() for p in box["config"].iterdir()}


def small_flash(box, room):
	"""A flash with room bytes in all: cp writes what still fits and fails, as on a full one (a file with two names counts
	once)."""
	fake(box, "cp", 'for last in "$@"; do :; done\n'
		f'case $last in "{box["config"]}"/*) ;; *) exec {shutil.which("cp")} "$@" ;; esac\n'
		f'used=$(find "{box["config"]}" -type f -printf "%i %s\\n" | sort -u | awk \'{{ n += $2 }} END {{ print n + 0 }}\')\n'
		f'left=$(({room} - used)); size=$(wc -c < "$1")\n'
		f'[ "$size" -le "$left" ] && exec {shutil.which("cp")} "$@"\n'
		'[ "$left" -gt 0 ] || left=0\nhead -c "$left" "$1" > "$last"\nexit 1\n')


def failing_mv(box, name):
	"""The first rename to this file fails, every other one is done."""
	once = box["tmp"] / "mv-failed"
	fake(box, "mv", f'for last in "$@"; do :; done\ncase $last in "{box["config"]}/{name}") [ -f "{once}" ] || {{ : > "{once}"; exit 1; }} ;; esac\n'
		f'exec {shutil.which("mv")} "$@"\n')


def applets(box):
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own cp and mv applets, not the fake ones in PATH")


def big_cables():
	return cables(200, 20)


def test_a_list_that_does_not_fit_is_named_and_the_others_are_read(box):
	"""satellites.xml fits on the flash and cables.xml does not: the run said "nothing changed" (the documentation), had
	replaced satellites.xml and did not let zapit read it."""
	applets(box)
	trace = neutrino(box)
	results(box["results"], {"satellites.xml": satellites(), "cables.xml": big_cables()})
	before = files_of(box)
	small_flash(box, sum(len(x) for x in before.values()) + 40000)
	r = run(box)
	assert r.returncode == 1, r.stdout
	after = files_of(box)
	assert after["satellites.xml"].decode() == satellites() and after["cables.xml"] == before["cables.xml"]
	assert after["satellites.xml.orig"] == before["satellites.xml"]
	assert not [n for n in after if n.startswith("cables.xml.") or n.endswith((".new", ".old"))], sorted(after)
	assert trace.read_text() == "pzapit -c\n"  # what changed is read
	assert "updated: satellites.xml; not updated: cables.xml" in r.stdout and "flash full" in r.stdout, r.stdout
	assert r.stdout.strip().splitlines()[-1].startswith("ERROR: ") and leftovers(box) == []


@pytest.mark.parametrize("second", [False, True], ids=["first-update", "later-update"])
def test_a_list_that_can_not_be_replaced_leaves_every_list_as_it_was(box, second):
	applets(box)
	if second:
		assert run(box, "-c", "nl").returncode == 0
		results(box["results"], {"satellites.xml": satellites(60, 2), "cables.xml": cables(4), "terrestrial/nl.xml": terrestrial("nl", 3)})
	trace = neutrino(box)
	before = files_of(box)
	failing_mv(box, "terrestrial.xml")  # the last one
	r = run(box, "-c", "nl")
	assert r.returncode == 1 and "every list stays as it was" in r.stdout, r.stdout
	after = files_of(box)
	after.pop("channel-lists-update-neutrino.conf"), before.pop("channel-lists-update-neutrino.conf", None)
	assert after == before and not trace.exists()
	(box["bin"] / "mv").unlink()  # and the next run installs them
	assert run(box, "-c", "nl").returncode == 0
	assert (box["config"] / "terrestrial.xml").read_text() == terrestrial("nl", 3 if second else 2)
	assert not [n for n in files_of(box) if n.endswith((".new", ".old"))]


def test_a_small_flash_takes_the_lists_one_at_a_time(box):
	"""Room for one new list next to the lists and their backups, not for all of them: still every list is updated."""
	applets(box)
	first = {"satellites.xml": satellites(60, 6), "cables.xml": cables(100, 6)}
	results(box["results"], first)
	assert run(box).returncode == 0
	second = {"satellites.xml": satellites(60, 7), "cables.xml": cables(100, 7)}
	results(box["results"], second)
	assert run(box).returncode == 0
	third = {"satellites.xml": satellites(60, 8), "cables.xml": cables(100, 8)}
	results(box["results"], third)
	trace = neutrino(box)
	grows = sum(len(third[n]) - len(first[n]) for n in third)
	small_flash(box, sum(len(x) for x in files_of(box).values()) + grows + max(len(x) for x in third.values()) + 1000)
	r = run(box)
	assert r.returncode == 0 and "one at a time" in r.stdout, r.stdout
	after = files_of(box)
	for name in third:
		assert after[name].decode() == third[name] and after[name + ".channel-lists-update.bak"].decode() == second[name]
	assert trace.read_text() == "pzapit -c\n" and not [n for n in after if n.endswith((".new", ".old"))]


def test_a_hangup_while_the_lists_are_put_ready_changes_nothing(box):
	applets(box)
	before = files_of(box)
	fake(box, "cp", f'for last in "$@"; do :; done\n{shutil.which("cp")} "$@"\ncase $last in "{box["config"]}"/.cables.xml.*) kill -HUP $PPID ;; esac\n')
	r = run(box)
	assert r.returncode == 1 and "installed" not in r.stdout, r.stdout
	assert files_of(box) == before
	assert not list((box["tmp"] / "tmpfs").iterdir())


@pytest.mark.parametrize("command", ["previous", "original"])
def test_going_back_reads_what_changed_when_one_list_fails(box, command):
	applets(box)
	assert run(box).returncode == 0
	trace = neutrino(box)
	before = files_of(box)
	failing_mv(box, "cables.xml")
	r = run(box, command, url=False)
	assert r.returncode == 1 and "could not put back" in r.stdout, r.stdout
	after = files_of(box)
	assert after["satellites.xml"].decode() == satellites(40, name="Image")
	assert {n: x for n, x in after.items() if n.startswith("cables")} == {n: x for n, x in before.items() if n.startswith("cables")}
	assert trace.read_text() == "pzapit -c\n"


def test_a_run_cut_off_by_a_power_cut_is_tidied_up(box):
	"""In every shell: the files put ready next to the lists, and a backup moved aside, when the box lost its power."""
	cfg = box["config"]
	assert run(box).returncode == 0
	results(box["results"], {"satellites.xml": satellites(60, 2), "cables.xml": cables(4)})
	assert run(box).returncode == 0
	want = files_of(box)
	tag = ".channel-lists-update"
	# satellites.xml: before its rename (the backup is the list itself, the old backup is aside)
	(cfg / f"satellites.xml{tag}.new").write_text(HALF)
	(cfg / f"satellites.xml{tag}.bak").rename(cfg / f"satellites.xml{tag}.bak.old")
	(cfg / f"satellites.xml{tag}.bak").write_text(satellites(60, 2))
	(cfg / f"satellites.xml{tag}.source.new").write_text("other.xml\n")
	# cables.xml: after its rename, the names of the files in the source not yet
	(cfg / f"cables.xml{tag}.bak.old").write_text(cables(1))
	(cfg / f"cables.xml{tag}.source").write_text("old.xml\n")
	(cfg / f"cables.xml{tag}.source.new").write_text("cables.xml\n")
	want[f"cables.xml{tag}.bak.source"] = b"old.xml\n"
	(cfg / ".cables.xml.4321").write_text(HALF)  # half a copy
	r = run(box)
	assert r.returncode == 0 and "up to date" in r.stdout, r.stdout
	assert files_of(box) == want


# --- reload -----------------------------------------------------------------------------------------------------------

def neutrino(box, running=True):
	trace = box["tmp"] / "trace"
	fake(box, "pidof", "exit 0\n" if running else "exit 1\n")
	fake(box, "pzapit", f'echo "pzapit $*" >> "{trace}"\n')
	return trace


def test_zapit_reads_the_lists_again(box):
	trace = neutrino(box)
	r = run(box)
	assert r.returncode == 0 and "zapit read the lists again" in r.stdout, r.stdout
	assert trace.read_text() == "pzapit -c\n"
	assert "restart of Neutrino" in r.stdout  # other satellites than the image's: names changed
	# only transponders changed: no restart needed
	results(box["results"], {"satellites.xml": satellites().replace('frequency="10700000"', 'frequency="10701000"', 1),
		"cables.xml": cables()})
	r = run(box)
	assert r.returncode == 0 and "zapit read the lists again" in r.stdout and "restart of Neutrino" not in r.stdout
	# nothing changed: zapit is not asked
	trace.write_text("")
	assert run(box).returncode == 0 and trace.read_text() == ""


def test_no_reload_when_neutrino_is_not_running_or_none_is_asked(box):
	trace = neutrino(box, running=False)
	r = run(box)
	assert "Neutrino is not running" in r.stdout and not trace.exists()
	neutrino(box)
	assert run(box, "previous", "-R", "none", url=False).returncode == 0
	assert not trace.exists()


def test_restart_through_the_web_interface(box):
	trace = neutrino(box)
	calls = box["tmp"] / "curl-calls"
	fake(box, "curl",
		f'out=""; url=""\nwhile [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; --max-time|--max-filesize) shift 2 ;; '
		f'-*) shift ;; *) url=$1; shift ;; esac; done\necho "$url" >> "{calls}"\n'
		f'case $url in http://127.0.0.1/control/restart) echo ok > "$out"; exit 0 ;; esac\n'
		f'exec {shutil.which("curl")} -fsSL -o "$out" "$url"\n')
	r = run(box, "-R", "restart")
	assert r.returncode == 0 and "asked Neutrino to restart" in r.stdout, r.stdout
	assert "http://127.0.0.1/control/restart" in calls.read_text() and not trace.exists()
	# a web interface that answers otherwise (password, neutrino-ddt): pzapit -c instead
	(box["config"] / "channel-lists-update-neutrino.conf").write_text("WEBIF=http://127.0.0.1:81\n")
	r = run(box, "-R", "restart", "previous", url=False)
	assert "did not restart it" in r.stdout and trace.read_text() == "pzapit -c\n", r.stdout


def test_the_restart_with_gnu_wget_tries_once(box):
	"""GNU wget tries 20 times by default: also the call of the web interface has --tries=1 (BusyBox wget: no option)."""
	trace = neutrino(box)
	calls = box["tmp"] / "wget-calls"
	fake(box, "wget",
		f'for a in "$@"; do case $a in --help) echo "GNU Wget 1.21.4"; exit 0 ;; esac; done\necho "$*" >> "{calls}"\n'
		f'out=""; url=""\nwhile [ $# -gt 0 ]; do case $1 in -O) out=$2; shift 2 ;; -T) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'case $url in file://*) f=${{url#file://}}; [ -f "$f" ] || exit 8; if [ "$out" = - ]; then cat "$f"; else cat "$f" > "$out"; fi; exit 0 ;; esac\n'
		f'echo ok > "$out"\n')
	r = run(box, "-R", "restart", SATUPD_DOWNLOADER="wget")
	assert "asked Neutrino to restart" in r.stdout, r.stdout + r.stderr
	assert "--tries=1" in calls.read_text() and not trace.exists()


# --- sources ----------------------------------------------------------------------------------------------------------

def test_a_local_copy_without_sha256sums_gets_the_content_checks(box, tmp_path):
	local = results(tmp_path / "unpacked", sums=False)
	r = run(box, "-s", str(local), "-c", "gb-1", url=False)
	assert r.returncode == 0 and "only the content was checked" in r.stdout, r.stdout
	assert (box["config"] / "terrestrial.xml").read_text() == terrestrial("gb-a", 3)
	assert "gb (2 parts" in run(box, "-s", str(local), "countries", url=False).stdout
	(local / "satellites.xml").write_text(HALF)
	r = run(box, "-s", str(local), url=False)
	assert r.returncode == 1 and "incomplete" in r.stdout


def default_source(box, serve):
	"""A fake curl for the default source: serves the files of `serve` by their path after formats/neutrino/."""
	fake(box, "curl",
		'out=""; url=""\nwhile [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; --max-time|--max-filesize) shift 2 ;; '
		'-*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'f="{serve}/${{url#*/formats/neutrino/}}"\n[ -f "$f" ] || exit 22\ncat "$f" > "$out"\n')


def test_the_default_source_needs_its_sha256sums(box, tmp_path):
	"""As in the enigma2 script: the default source always publishes SHA256SUMS; without it nothing is installed."""
	default_source(box, results(tmp_path / "nosums", sums=False))
	r = run(box, url=False)
	assert r.returncode == 1 and "SHA256SUMS of the default source" in r.stdout and "or the lists moved" in r.stdout, r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")
	box["bin"] = None
	default_source(box, box["results"])
	r = run(box, url=False)
	assert r.returncode == 0 and r.stdout.count("checksum matches") == 2, r.stdout
	assert "kevinrossnl/dvb-tuning/results/formats/neutrino" in r.stdout


def test_busybox_wget_without_certificate_check_is_refused(box):
	res = box["results"]
	fake(box, "wget",
		'for a in "$@"; do case $a in --help) echo "BusyBox v1.36.1 multi-call binary."; exit 0 ;; esac; done\n'
		'url=""\nwhile [ $# -gt 0 ]; do case $1 in -O) shift 2 ;; -T) shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'cat "{res}/${{url#*/neutrino/}}"\n')
	conf = box["config"] / "channel-lists-update-neutrino.conf"
	conf.write_text("URL=https://example.org/x/neutrino\n")
	r = run(box, url=False, SATUPD_DOWNLOADER="wget")
	assert r.returncode == 1 and "can not check the certificate" in r.stdout, r.stdout
	r = run(box, "-k", url=False, SATUPD_DOWNLOADER="wget")
	assert r.returncode == 0 and "without a certificate check" in r.stdout, r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites()


def test_a_second_run_waits_for_the_first(box):
	(box["tmp"] / "tmpfs" / "channel-lists-update-neutrino.lock").mkdir()
	r = run(box)
	assert r.returncode == 1 and "another run is busy" in r.stdout
	assert (box["tmp"] / "tmpfs" / "channel-lists-update-neutrino.lock").is_dir()  # not removed by the second run


def test_cron_install_and_remove(box):
	store = box["tmp"] / "crontab"
	store.write_text("0 3 * * * /usr/bin/other\n")
	fake(box, "crontab", f'if [ "$1" = -l ]; then cat "{store}"; else cat > "{store}"; fi\n')
	r = run(box, "cron", url=False, SATUPD_CRONTAB=box["bin"] / "crontab")
	assert r.returncode == 0, r.stdout
	lines = store.read_text().splitlines()
	assert lines[0] == "0 3 * * * /usr/bin/other" and lines[1].endswith("channel-lists-update-neutrino.sh -q # channel-lists-update-neutrino.sh")
	minute, hour = lines[1].split()[:2]
	assert 0 <= int(minute) < 60 and 1 <= int(hour) <= 5
	assert run(box, "cron", url=False, SATUPD_CRONTAB=box["bin"] / "crontab").returncode == 0
	assert len(store.read_text().splitlines()) == 2  # replaced, not added twice
	assert run(box, "uncron", url=False, SATUPD_CRONTAB=box["bin"] / "crontab").returncode == 0
	assert store.read_text().splitlines() == ["0 3 * * * /usr/bin/other"]


def test_status_shows_the_cron_job(box):
	"""NI: status showed the lists but not the weekly job; without a crontab command it says that cron is not
	available, and cron changes nothing."""
	store = box["tmp"] / "crontab"
	store.write_text("0 3 * * * /usr/bin/other\n")
	fake(box, "crontab", f'if [ "$1" = -l ]; then cat "{store}"; else cat > "{store}"; fi\n')
	crontab = box["bin"] / "crontab"
	r = run(box, "status", url=False, SATUPD_CRONTAB=crontab)
	assert r.returncode == 0 and "cron: no weekly job (install it with:" in r.stdout, r.stdout
	assert run(box, "cron", url=False, SATUPD_CRONTAB=crontab).returncode == 0
	r = run(box, "status", url=False, SATUPD_CRONTAB=crontab)
	job = store.read_text().splitlines()[1]
	assert "cron: " + job in r.stdout, r.stdout
	missing = box["tmp"] / "no-such-crontab"
	r = run(box, "status", url=False, SATUPD_CRONTAB=missing)
	assert "cron: not available on this image" in r.stdout, r.stdout
	r = run(box, "cron", url=False, SATUPD_CRONTAB=missing)
	assert r.returncode == 0 and "not available on this image" in r.stdout and "ERROR" not in r.stdout, r.stdout


@pytest.mark.parametrize("command", ["previous", "original"])
def test_going_back_says_that_the_weekly_job_updates_again(box, command):
	store = box["tmp"] / "crontab"
	store.write_text("0 3 * * * /usr/bin/other\n")
	fake(box, "crontab", f'if [ "$1" = -l ]; then cat "{store}"; else cat > "{store}"; fi\n')
	crontab = box["bin"] / "crontab"
	assert run(box, "-c", "nl").returncode == 0
	results(box["results"], {"satellites.xml": satellites(60, 2), "cables.xml": cables(4), "terrestrial/nl.xml": terrestrial("nl", 3)})
	assert run(box, "-c", "nl").returncode == 0
	r = run(box, command, url=False, SATUPD_CRONTAB=crontab)
	assert r.returncode == 0 and "uncron" not in r.stdout, r.stdout
	assert run(box, "-c", "nl").returncode == 0
	assert run(box, "cron", url=False, SATUPD_CRONTAB=crontab).returncode == 0
	r = run(box, "-n", command, url=False, SATUPD_CRONTAB=crontab)
	assert r.returncode == 0 and "uncron" not in r.stdout, r.stdout
	r = run(box, command, url=False, SATUPD_CRONTAB=crontab)
	assert r.returncode == 0, r.stdout
	last = r.stdout.splitlines()[-1]
	assert "weekly job" in last and "channel-lists-update-neutrino.sh uncron" in last, r.stdout


def test_status_names_the_chosen_lists(box):
	"""A box without nim_sockets (Coolstream) with LISTS=satellites: status said that an update handles all three lists,
	while it handles only the chosen one."""
	conf = box["config"] / "channel-lists-update-neutrino.conf"
	conf.write_text("LISTS=satellites\n")
	r = run(box, "status", url=False)
	assert r.returncode == 0 and "all three lists" not in r.stdout, r.stdout
	assert "lists of an update: satellites.xml\n" in r.stdout, r.stdout
	r = run(box, "-o", "cables,terrestrial", "status", url=False)
	assert "lists of an update: cables.xml, terrestrial.xml\n" in r.stdout, r.stdout
	conf.unlink()
	r = run(box, "status", url=False)
	assert "an update handles all three lists" in r.stdout and "lists of an update:" not in r.stdout, r.stdout


def test_cron_finds_its_job_by_its_marker(box):
	"""The job ends in its marker; the job of the enigma2 script, the plugin's upload line and lines that only
	mention the name stay; under another file name the job is not added twice; a job of an older version without the
	marker (the path of the script itself) is replaced; uncron says when there was nothing to remove."""
	others = ["0 3 * * * /usr/bin/other",
		"37 2 * * 3 /usr/bin/channel-lists-update --tool cron 2>&1 | logger -t channel-lists-update-neutrino",
		"40 1 * * 5 /usr/bin/channel-lists-update.sh -q # channel-lists-update.sh"]
	store = box["tmp"] / "crontab"
	folder = box["tmp"] / "elsewhere"
	folder.mkdir()
	script = folder / "clu-ni.sh"
	shutil.copy(SCRIPT, script)
	shutil.copy(LIB, folder / "lists-common.sh")
	old = f"10 2 * * 1 {script} -q"
	store.write_text("\n".join(others + [old]) + "\n")
	fake(box, "crontab", f'if [ "$1" = -l ]; then cat "{store}"; else cat > "{store}"; fi\n')
	env = env_of(box, SATUPD_CRONTAB=box["bin"] / "crontab")
	for _ in range(2):
		r = subprocess.run(shell_cmd(box["shell"]) + [str(script), "cron"], capture_output=True, text=True, env=env)
		assert r.returncode == 0, r.stdout + r.stderr
	lines = store.read_text().splitlines()
	assert lines[:3] == others and len(lines) == 4 and lines[3].endswith(f"{script} -q # channel-lists-update-neutrino.sh"), lines
	for _ in range(2):
		r = subprocess.run(shell_cmd(box["shell"]) + [str(script), "uncron"], capture_output=True, text=True, env=env)
		assert r.returncode == 0 and store.read_text().splitlines() == others, r.stdout
	assert "nothing removed" in r.stdout and "job removed" not in r.stdout


def test_the_log_stays_small(box):
	box["log"].write_text("old line\n" * 20000)
	assert run(box, "-n").returncode == 0
	assert len(box["log"].read_text().splitlines()) <= 510


# --- the Lua plugin -----------------------------------------------------------------------------------------------------

LUA_STUBS = r"""
calls = {}
MENU_RETURN = { REPAINT = 1, EXIT_ALL = 2 }
local Menu = {}
Menu.__index = Menu
menu = { new = function(t) local m = setmetatable({ name = t.name, items = {} }, Menu); table.insert(calls, "menu " .. t.name); return m end }
function Menu:addItem(t) table.insert(self.items, t) end
function Menu:exec() menus = menus or {}; table.insert(menus, self) end
hintbox = { new = function(t) return { paint = function() end, hide = function() end } end }
messagebox = { exec = function(t) table.insert(calls, "box " .. t.text); return answer or "yes" end }
"""


def lua_program(names, check="return"):
	"""The first of these Luas that runs check. Without one the test is skipped, except in the job that installs Lua 5.2
	(NEEDS_EXTRA_MODULES=1): there it fails, so these tests are never skipped everywhere without anyone seeing it."""
	for name in names:
		exe = shutil.which(name)
		if exe and subprocess.run([exe, "-e", check], capture_output=True).returncode == 0:
			return exe
	if os.environ.get("NEEDS_EXTRA_MODULES") == "1":
		pytest.fail("no Lua, which this job installs")
	pytest.skip("no Lua")


def test_a_missing_lua_fails_the_job_that_installs_it(monkeypatch):
	monkeypatch.setenv("NEEDS_EXTRA_MODULES", "1")
	with pytest.raises(pytest.fail.Exception):
		lua_program(["no-such-lua"])
	monkeypatch.delenv("NEEDS_EXTRA_MODULES")
	with pytest.raises(pytest.skip.Exception):
		lua_program(["no-such-lua"])


def lua(tmp_path, script_body, steps):
	exe = lua_program(["lua5.2", "lua5.4", "lua5.3", "lua5.1", "lua"])
	plugin = tmp_path / "plugins"
	plugin.mkdir()
	shutil.copy(LUA, plugin / LUA.name)
	(plugin / SCRIPT.name).write_text(script_body)
	runner = tmp_path / "run.lua"
	runner.write_text(LUA_STUBS + f'dofile("{plugin / LUA.name}")\n' + steps + '\nfor _, c in ipairs(calls) do print(c) end\n')
	r = subprocess.run([exe, str(runner)], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	return r.stdout


def test_the_lua_plugin_runs_the_script_next_to_it(tmp_path):
	out = lua(tmp_path, 'echo "args: $*"\n', 'update_now()\nrestore_previous()\nanswer = "no"\nrestore_original()\n'
		'set_country("gb-2")\nset_country("x; echo injected")\nset_country("ERROR:")')
	assert "menu Channel Lists Update" in out
	assert "args: -R zapit-bg update" in out and "args: -R zapit-bg previous" in out
	assert "args: -R zapit-bg original" not in out  # answered no
	assert "args: -R zapit-bg -o terrestrial -c gb-2 update" in out
	assert "injected" not in out and "ERROR:" not in out, out  # not a country code: the script is not run
	assert out.count("args: ") == 3, out


def test_the_lua_plugin_shows_an_error_instead_of_a_menu_of_countries(tmp_path):
	"""The first word of an error ("ERROR:") was taken for a country code: a menu with the error as its only country."""
	out = lua(tmp_path, 'echo "ERROR: this source has no SHA256SUMS"; exit 1\n', 'choose_country()\nchoose_part("gb")')
	assert out.count("box ERROR: this source has no SHA256SUMS") == 2, out


def test_the_lua_plugin_lists_countries_and_parts(tmp_path):
	script = ('case "$1 $2" in "countries ") printf "gb (2 parts: gb-1 to gb-2)\\nnl\\n" ;;\n'
		'"countries gb") printf "gb-1  3 regions: a ... b\\ngb-2  4 regions: c ... d\\n" ;; esac\n')
	out = lua(tmp_path, script, 'choose_country()\nchoose_part("gb")\n'
		'for _, m in ipairs(menus) do for _, i in ipairs(m.items) do if i.id then print(m.name .. "|" .. i.action .. "|" .. i.id) end end end')
	assert "Country of terrestrial.xml|choose_part|gb" in out and "Country of terrestrial.xml|set_country|nl" in out
	assert "terrestrial.xml: gb|set_country|gb-1" in out and "terrestrial.xml: gb|set_country|gb-2" in out


def test_the_plugin_cfg_is_a_lua_plugin_in_the_service_menu():
	cfg = dict(line.split("=", 1) for line in (ROOT / "clients" / "neutrino" / "channel-lists-update.cfg").read_text().splitlines())
	assert cfg["type"] == "4" and cfg["integration"] == "4" and cfg["name"] == "Channel Lists Update"


# --- an NI image: BusyBox 1.38 without head -c, an ash without the command builtin, no sha256sum ------------------------

RECEIVERS = ROOT / "tests" / "data" / "receivers"
NO_COMMAND = 'command() { echo "sh: command: not found" >&2; return 127; }; . "$0"'
NI_TOOLS = ("awk", "sed", "grep", "tail", "wc", "date", "cat", "cmp", "cp", "mv", "rm", "chmod", "sync", "mktemp",
	"dirname", "basename", "tr", "mkdir", "rmdir", "ls", "sort", "dd", "openssl", "curl", "sh", "dash", "busybox")


def ni(box, programs=None, nim=True):
	"""The box as NI has it: its nim_sockets (satellite tuners only) and version file, and the tools of the image: a
	head without -c, no sha256sum (openssl instead), no which; programs: fake ones (name: body)."""
	(box["root"] / ".version").write_text((RECEIVERS / "ni-vusolo4k" / "image-version").read_text())
	if nim:
		(box["root"] / "proc" / "bus").mkdir(parents=True, exist_ok=True)
		(box["root"] / "proc" / "bus" / "nim_sockets").write_text((RECEIVERS / "ni-vusolo4k" / "nim_sockets").read_text())
	bin_dir = box["tmp"] / "ni-bin"
	bin_dir.mkdir(exist_ok=True)
	sh = shutil.which("dash") or "/bin/sh"
	for tool in NI_TOOLS:
		where = shutil.which(tool)
		if where and not (bin_dir / tool).exists():
			(bin_dir / tool).symlink_to(where)
	(bin_dir / "head").write_text(
		'#!%s\nfor a in "$@"; do case $a in -c*) echo "head: invalid option -- \'c\'" >&2; exit 1 ;; esac; done\n'
		'exec %s "$@"\n' % (sh, shutil.which("head")))
	(bin_dir / "head").chmod(0o755)
	for name, body in (programs or {}).items():
		(bin_dir / name).write_text(f"#!{sh}\n" + body)
		(bin_dir / name).chmod(0o755)
	return bin_dir


def run_ni(box, bin_dir, *args, url=True, **extra):
	cmd = shell_cmd(box["shell"]) + ["-c", NO_COMMAND, str(SCRIPT)]
	if url:
		cmd += ["-u", box["results"].as_uri()]
	env = dict(env_of(box, **extra), PATH=str(bin_dir))
	return subprocess.run(cmd + list(args), capture_output=True, text=True, env=env)


def test_no_head_c_and_no_command_v():
	text = SCRIPT.read_text()
	assert "head -c" not in text and "command -v" not in text


def test_an_ni_box_installs_with_curl_and_openssl(box):
	"""On NI the script failed at once ("cannot read .../satellites.xml", downloader and pzapit not found)."""
	bin_dir = ni(box, {"pzapit": f'echo "pzapit $*" >> "{box["tmp"]}/trace"\n', "pidof": "exit 0\n"})
	r = run_ni(box, bin_dir, "-c", "nl")
	assert r.returncode == 0, r.stdout + r.stderr
	assert (box["config"] / "satellites.xml").read_text() == satellites()
	assert "satellites.xml: checksum matches" in r.stdout or box["shell"] == "busybox", r.stdout
	if box["shell"] != "busybox":  # busybox sh runs its own pidof applet: no Neutrino running here
		assert "zapit read the lists again" in r.stdout and "pzapit -c" in (box["tmp"] / "trace").read_text()
	# a local copy (-s), as tested on the box
	r = run_ni(box, bin_dir, "-s", str(box["results"]), "previous", url=False)
	assert r.returncode == 0 and (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image"), r.stdout
	r = run_ni(box, bin_dir, "-s", str(box["results"]), url=False)
	assert r.returncode == 0 and "installed satellites.xml" in r.stdout, r.stdout


# --- an NI image without sha256sum and openssl: the Coolstream image of 2025 has Lua only ---------------------------

def lua_with_bits():
	"""A Lua that can do the checksum: bit32 (5.2, the version of Neutrino) or the operators of 5.3 and later."""
	return lua_program(["lua5.2", "lua5.3", "lua5.4", "lua5.5", "lua"], 'assert(bit32 or load("return 1 | 2"))')


def ni_without_openssl(box, with_lua=True):
	if box["shell"] == "busybox":
		pytest.skip("busybox sh finds its own sha256sum applet")
	bin_dir = ni(box)
	for tool in ("openssl", "sha256sum", "curl"):
		(bin_dir / tool).unlink(missing_ok=True)
	(bin_dir / "curl").write_text(  # the default source, answered from the fake results folder
		'#!/bin/sh\nout=""; url=""\n'
		'while [ $# -gt 0 ]; do case $1 in -o) out=$2; shift 2 ;; --cacert|--max-time|--max-filesize) shift 2 ;; '
		'-*) shift ;; *) url=$1; shift ;; esac; done\n'
		f'f="{box["results"]}/${{url#*/formats/neutrino/}}"\n[ -f "$f" ] || exit 22\ncp "$f" "$out"\n')
	(bin_dir / "curl").chmod(0o755)
	if with_lua:
		(bin_dir / "lua").symlink_to(lua_with_bits())
	return bin_dir


def test_without_sha256sum_and_openssl_lua_checks_the_default_source(box):
	"""The Coolstream image has neither: every update from the default source was refused, though the image has Lua."""
	bin_dir = ni_without_openssl(box)
	r = run_ni(box, bin_dir, "-c", "nl", "-R", "none", url=False)
	assert r.returncode == 0 and "satellites.xml: checksum matches SHA256SUMS" in r.stdout, r.stdout + r.stderr
	assert (box["config"] / "satellites.xml").read_text() == satellites()


def test_lua_refuses_a_list_that_does_not_match(box):
	bin_dir = ni_without_openssl(box)
	before = (box["config"] / "satellites.xml").read_text()
	with (box["results"] / "satellites.xml").open("a") as f:
		f.write("<!-- changed -->\n")
	r = run_ni(box, bin_dir, "-R", "none", url=False)
	assert r.returncode == 1 and "does not match SHA256SUMS" in r.stdout, r.stdout + r.stderr
	assert (box["config"] / "satellites.xml").read_text() == before


def test_without_any_sha256_tool_the_default_source_is_refused(box):
	bin_dir = ni_without_openssl(box, with_lua=False)
	r = run_ni(box, bin_dir, "-R", "none", url=False)
	assert r.returncode == 1 and "no sha256sum, openssl or lua" in r.stdout, r.stdout + r.stderr


def test_the_checksum_of_lua_is_the_sha256(tmp_path):
	"""Every length around the block border, bytes above 127 and an empty file."""
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	for tool in ("sh", "awk", "cat"):
		(bin_dir / tool).symlink_to(shutil.which(tool))
	(bin_dir / "lua").symlink_to(lua_with_bits())
	f = tmp_path / "a file"
	for size in (0, 1, 3, 55, 56, 57, 63, 64, 65, 119, 120, 1000, 70000):
		data = bytes((i * 7 + size) % 256 for i in range(size))
		f.write_bytes(data)
		r = subprocess.run([str(bin_dir / "sh"), "-c", f'. "{LIB}"; sha256_of "$1"', "sh", str(f)], capture_output=True, text=True,
			env={"PATH": str(bin_dir)})
		assert r.stdout.strip() == hashlib.sha256(data).hexdigest(), (size, r.stderr)


def test_lists_without_a_tuner_are_skipped_unless_asked_for(box):
	"""Neutrino reads cables.xml and terrestrial.xml only with a cable or terrestrial tuner (as the enigma2 script
	decides): with satellite tuners only they are left alone; named with -o they are installed, with a note."""
	bin_dir = ni(box)
	r = run_ni(box, bin_dir, "-c", "nl", "-R", "none")
	assert r.returncode == 0, r.stdout
	assert "no cable tuner" in r.stdout and "no terrestrial tuner" in r.stdout, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables(1)
	assert not (box["config"] / "terrestrial.xml").exists()
	assert (box["config"] / "satellites.xml").read_text() == satellites()
	r = run_ni(box, bin_dir, "-o", "cables,terrestrial", "-c", "nl", "-R", "none")
	assert r.returncode == 0, r.stdout
	assert "this box has no cable tuner; cables.xml is installed because -o asks for it" in r.stdout, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables()
	assert (box["config"] / "terrestrial.xml").read_text() == terrestrial("nl")
	r = run_ni(box, bin_dir, "status", url=False)
	assert "tuners (" in r.stdout and "satellite yes, cable no, terrestrial no" in r.stdout, r.stdout


def test_a_multi_standard_tuner_gets_every_list(box):
	bin_dir = ni(box)
	(box["root"] / "proc" / "bus" / "nim_sockets").write_text(
		"NIM Socket 0:\n\tType: DVB-S2\nNIM Socket 1:\n\tType: DVB-T2\n\tMode 0: DVB-T2\n\tMode 1: DVB-C\n")
	r = run_ni(box, bin_dir, "-c", "nl", "-R", "none")
	assert r.returncode == 0 and "tuner in" not in r.stdout and "no cable tuner" not in r.stdout, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables()
	assert (box["config"] / "terrestrial.xml").read_text() == terrestrial("nl")


def test_busybox_wget_without_k_is_refused_as_such_for_the_default_source(box):
	"""Not "could not read SHA256SUMS (no network ...)": the default source over BusyBox wget without -k says why."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own wget applet, not the fake one in PATH")
	bin_dir = ni(box, {"wget": 'case $* in *--help*) echo "BusyBox v1.38.0 multi-call binary."; exit 0 ;; esac\nexit 0\n'})
	(bin_dir / "curl").unlink()
	r = run_ni(box, bin_dir, url=False, SATUPD_DOWNLOADER="")
	assert r.returncode == 1 and "can not check the certificate" in r.stdout and "-k" in r.stdout, r.stdout
	assert "SHA256SUMS" not in r.stdout, r.stdout
	r = run_ni(box, bin_dir, url=False)  # curl asked for, but not installed
	assert r.returncode == 1 and "curl is not installed" in r.stdout, r.stdout
	r = run_ni(box, bin_dir, "countries", url=False, SATUPD_DOWNLOADER="")
	assert r.returncode == 1 and "can not check the certificate" in r.stdout, r.stdout


def test_the_lua_plugin_says_how_the_update_went(tmp_path):
	"""After "Update the lists now" the message starts with the result, then the last lines of the script."""
	script = ('case "$*" in *update*) echo "installed satellites.xml as /x"; exit 0 ;; *previous*) echo "ERROR: no"; exit 1 ;; esac\n')
	out = lua(tmp_path, script, 'update_now()\nrestore_previous()')
	assert "box Lists updated." in out, out
	assert "box Failed: no" in out, out
	up = tmp_path / "up"
	up.mkdir()
	out = lua(up, 'echo "nothing to install: the lists are up to date"\n', "update_now()")
	assert "box The lists are up to date." in out, out


# --- a run that is killed (closed pipe, dropped ssh session) leaves no lock behind ----------------------------------

def test_a_run_killed_by_a_closed_pipe_leaves_no_lock_and_no_work_folder(box):
	tmpfs = box["tmp"] / "tmpfs"
	cmd = shell_cmd(box["shell"]) + [str(SCRIPT), "-u", box["results"].as_uri()]
	p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_of(box))
	p.stdout.readline()
	p.stdout.close()  # like "| head -n 1": the next line kills the script with SIGPIPE
	err = p.stderr.read().decode()
	p.wait(timeout=60)
	assert err == "", err  # quietly: no "write error: Broken pipe" (BusyBox) or "echo: I/O error" (dash)
	assert [x.name for x in tmpfs.iterdir()] == []
	r = run(box)
	assert "another run is busy" not in r.stdout, r.stdout


@pytest.mark.parametrize("program", ["mkdir", "mktemp"])
def test_a_hangup_while_the_lock_or_the_work_folder_is_made_leaves_neither(box, program):
	"""The signal comes when the folder is there, but the script does not know that yet."""
	fake(box, program, f'{shutil.which(program)} "$@"; rc=$?\ncase $* in *channel-lists-update-neutrino.*) kill -HUP $PPID ;; esac\nexit $rc\n')
	r = run(box)
	assert r.returncode == 1 and "installed" not in r.stdout, r.stdout
	assert [x.name for x in (box["tmp"] / "tmpfs").iterdir()] == []


def test_a_run_killed_by_a_hangup_leaves_no_lock_and_no_work_folder(box):
	import signal
	import time
	real = shutil.which("curl")
	if not real:
		pytest.skip("no curl")
	fake(box, "curl", f'sleep 1\nexec "{real}" "$@"\n')  # slow: the hangup comes while a download runs
	tmpfs = box["tmp"] / "tmpfs"
	lock = tmpfs / "channel-lists-update-neutrino.lock"
	cmd = shell_cmd(box["shell"]) + [str(SCRIPT), "-u", box["results"].as_uri()]
	p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env_of(box))
	for _ in range(300):
		if lock.exists():
			break
		time.sleep(0.02)
	assert lock.exists()
	p.send_signal(signal.SIGHUP)
	p.wait(timeout=60)
	assert [x.name for x in tmpfs.iterdir()] == []
	r = run(box)
	assert "another run is busy" not in r.stdout, r.stdout


def test_cron_without_a_crontabs_folder_says_cron_is_not_available(box):
	"""neutrino-ddt: the crontab and crond applets but no crontabs folder and nothing that starts crond."""
	fake(box, "crontab", "if [ \"$1\" = -l ]; then exit 1; fi\ncat > /dev/null\n"
		"echo \"crontab: can't change directory to '/var/spool/cron/crontabs'\" >&2\nexit 1\n")
	r = run(box, "cron", url=False, SATUPD_CRONTAB=box["bin"] / "crontab")
	assert r.returncode == 1 and "cron is not available on this image" in r.stdout and "/var/spool/cron/crontabs" in r.stdout, r.stdout


# --- countries and positions: -c auto, -c nl,de, -C, -P -----------------------------------------------------------------

def country_results(box, **more):
	"""formats/neutrino/ with cables/<country>.xml too; nl and de share a region name."""
	files = {"satellites.xml": satellites(), "cables.xml": cables(5), "cables/nl.xml": cables(2),
		"cables/de.xml": cables(3), "cables/generic.xml": cables(1),
		"terrestrial/nl.xml": terrestrial("x", 2), "terrestrial/de.xml": terrestrial("x", 3, 3),
		"terrestrial/generic.xml": terrestrial("generic", 1),
		"terrestrial/gb-1.xml": terrestrial("gb-a", 3), "terrestrial/gb-2.xml": terrestrial("gb-b", 4)}
	files.update({k.replace("__", "/") + ".xml": v for k, v in more.items()})
	shutil.rmtree(box["results"])
	results(box["results"], files)
	return files


def entries(path, tag):
	return [(e.get("name"), len(e)) for e in ET.parse(path).getroot().iter(tag)]


def conf(box):
	path = box["config"] / "channel-lists-update-neutrino.conf"
	return path.read_text() if path.exists() else ""


def scan_conf(box, **keys):
	(box["config"] / "scan.conf").write_text("bouquetMode=1\n" + "".join(f"{k}={v}\n" for k, v in keys.items()))


def zone(box, name, tab=True, menu=None):
	(box["root"] / "etc").mkdir(exist_ok=True)
	(box["root"] / "etc" / "timezone").write_text(name + "\n")
	if tab:
		info = box["root"] / "usr" / "share" / "zoneinfo"
		info.mkdir(parents=True, exist_ok=True)
		(info / "zone.tab").write_text("# comment\nDE\t+5230+01322\tEurope/Berlin\tmost of Germany\n"
			"IE\t+5320-00615\tEurope/Dublin\nNL\t+5222+00454\tEurope/Amsterdam\nFI\t+6010+02458\tEurope/Helsinki\n")
	if menu:
		(box["root"] / "etc" / "timezone.xml").write_text(f'<timezone>\n\t<zone name="{menu}" zone="{name}" />\n</timezone>\n')


def test_several_countries_make_one_terrestrial_list(box):
	country_results(box)
	r = run(box, "-c", "nl,de,nl", "-R", "none")
	assert r.returncode == 0, r.stdout + r.stderr
	target = box["config"] / "terrestrial.xml"
	# Neutrino finds an entry by its name: a name both countries have is numbered
	assert entries(target, "terrestrial") == [("x region 0 & more", 2), ("x region 1 & more", 2),
		("x region 0 & more (2)", 3), ("x region 1 & more (2)", 3), ("x region 2 & more", 3)]
	text = target.read_text()
	assert text.count("<?xml") == text.count("<locations>") == text.count("</locations>") == 1
	assert "COUNTRY=nl,de\n" in conf(box)
	r = run(box, "-R", "none")
	assert r.returncode == 0 and "up to date" in r.stdout, r.stdout
	assert "from terrestrial/nl.xml terrestrial/de.xml" in run(box, "status").stdout
	# one country less is another choice, not a loss of transponders
	r = run(box, "-c", "nl", "-R", "none")
	assert r.returncode == 0 and target.read_text() == terrestrial("x", 2), r.stdout
	assert run(box, "previous", "-R", "none").returncode == 0 and target.read_text() == text


def test_several_countries_keep_to_the_limit_of_neutrino(box):
	country_results(box, terrestrial__nl=terrestrial("nl", 120, 1), terrestrial__de=terrestrial("de", 120, 1))
	r = run(box, "-c", "nl,de")
	assert r.returncode == 1 and "240 entries together" in r.stdout and "at most 239" in r.stdout, r.stdout
	assert not (box["config"] / "terrestrial.xml").exists() and conf(box) == ""
	assert (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")  # nothing at all installed
	country_results(box, terrestrial__nl=terrestrial("nl", 120, 1), terrestrial__de=terrestrial("de", 119, 1))
	assert run(box, "-c", "nl,de", "-R", "none").returncode == 0
	assert len(entries(box["config"] / "terrestrial.xml", "terrestrial")) == 239


@pytest.mark.parametrize("args,reason", [(["-c", "nl,xx"], "no terrestrial list for xx"), (["-c", "nl,gb"], "published in parts"),
	(["-C", "nl,xx"], "no cable list for xx (there are: de generic nl)")])
def test_one_missing_country_stops_the_update(box, args, reason):
	country_results(box)
	r = run(box, *args)
	assert r.returncode == 1 and reason in r.stdout, r.stdout
	assert conf(box) == "" and (box["config"] / "satellites.xml").read_text() == satellites(40, name="Image")


@pytest.mark.parametrize("args", [["-c", "nl,"], ["-c", ",nl"], ["-c", "nl,,de"], ["-c", "nl,auto"], ["-c", "nl de"], ["-c", "*"],
	["-C", "auto"], ["-C", "nl;x"], ["-P", "19.2"], ["-P", "19.2E,"], ["-P", "5W-20E,28.2E"], ["-P", "x"]])
def test_wrong_choices_are_refused(box, args):
	assert run(box, *args).returncode == 2


@pytest.mark.parametrize("line", ["COUNTRY=nl,x", "CABLE_COUNTRIES=auto", "POSITIONS=19.2", "COUNTRY=$(reboot)"])
def test_wrong_choices_in_the_settings_file_are_refused(box, line):
	(box["config"] / "channel-lists-update-neutrino.conf").write_text(line + "\n")
	r = run(box)
	assert r.returncode == 2 and line.split("=")[0] in r.stdout, r.stdout


@pytest.mark.parametrize("scan,country", [
	({"terrestrialName": "Leipzig (DVB-T2)", "cableName": "Ziggo Groningen"}, "de"),
	({"terrestrialName": "DVB-T/T2-Auto", "cableName": "Ziggo Groningen"}, "nl"),
	({"terrestrialName": "", "cableName": "Kabel Deutschland (626/Q256)"}, "de")])
def test_auto_takes_the_country_of_the_scan_settings(box, scan, country):
	"""terrestrialName and cableName of scan.conf (CScanSettings::loadSettings in src/system/settings.cpp)."""
	country_results(box)
	scan_conf(box, **scan)
	zone(box, "Europe/Dublin")
	r = run(box, "-n", "-c", "auto")
	assert r.returncode == 0 and f"auto: country {country}, from" in r.stdout and conf(box) == "", r.stdout
	r = run(box, "-c", "auto", "-R", "none")
	assert r.returncode == 0, r.stdout
	assert conf(box) == f"COUNTRY={country}\n"  # the country found, so a later run does not change it
	assert (box["config"] / "terrestrial.xml.channel-lists-update.source").read_text() == f"terrestrial/{country}.xml\n"


def test_auto_without_a_scan_setting_takes_the_time_zone(box):
	country_results(box)
	scan_conf(box, terrestrialName="", cableName="KMS Frankfurt")  # filled in by Neutrino itself: says nothing
	zone(box, "Europe/Amsterdam")
	(box["config"] / "channel-lists-update-neutrino.conf").write_text("COUNTRY=auto\n")
	r = run(box, "-R", "none")
	assert r.returncode == 0 and "auto: country nl, from the time zone Europe/Amsterdam" in r.stdout, r.stdout
	assert conf(box) == "COUNTRY=nl\n"


@pytest.mark.parametrize("name,tab,menu", [("CET", True, None), ("Europe/Amsterdam", False, None),
	("Europe/Dublin", True, "(GMT) Greenwich Mean Time : Dublin, Lisbon, London"), ("Europe/Helsinki", True, None)],
	ids=["cet", "no-zone-tab", "zone-of-several-countries", "country-without-a-list"])
def test_auto_that_finds_no_country_leaves_terrestrial_alone(box, name, tab, menu):
	"""NI and neutrino-tangos have the zone CET and no zone.tab; Neutrino's menu gives London the zone of Dublin."""
	country_results(box)
	zone(box, name, tab, menu)
	r = run(box, "-c", "auto", "-R", "none")
	assert r.returncode == 0 and "auto:" in r.stdout and "choose one with -c" in r.stdout, r.stdout
	assert not (box["config"] / "terrestrial.xml").exists() and "COUNTRY" not in conf(box)
	assert (box["config"] / "satellites.xml").read_text() == satellites()  # the other lists go on


def test_auto_knows_a_region_of_a_list_installed_before(box):
	country_results(box)
	assert run(box, "-c", "nl", "-R", "none").returncode == 0
	(box["config"] / "channel-lists-update-neutrino.conf").unlink()
	scan_conf(box, terrestrialName="x region 1 & more")
	assert "auto: country nl" in run(box, "-n", "-c", "auto").stdout
	scan_conf(box, terrestrialName="x region 0 & more")  # the first: Neutrino fills that one in by itself
	assert "no country found" in run(box, "-n", "-c", "auto").stdout


def test_countries_of_cables(box):
	files = country_results(box)
	r = run(box, "-o", "cables", "-C", "de", "-R", "none")
	assert r.returncode == 0 and (box["config"] / "cables.xml").read_text() == files["cables/de.xml"], r.stdout
	assert conf(box) == "CABLE_COUNTRIES=de\n"
	r = run(box, "-o", "cables", "-C", "nl,generic", "-R", "none")
	assert r.returncode == 0 and len(entries(box["config"] / "cables.xml", "cable")) == 3, r.stdout
	r = run(box, "-o", "cables", "-C", "all", "-R", "none")
	assert r.returncode == 0 and (box["config"] / "cables.xml").read_text() == files["cables.xml"], r.stdout


def test_a_source_without_cables_per_country_gives_the_whole_list(box):
	r = run(box, "-o", "cables", "-C", "nl", "-R", "none")
	assert r.returncode == 0 and "not published per country" in r.stdout, r.stdout
	assert (box["config"] / "cables.xml").read_text() == cables()


FRONTEND = ("fe0_diseqcType=0\nfe0_position_30=30,-1,-1,-1,0,0,9750,10600,11700,0,0,1\n"
	"fe0_0_position_40=40,-1,-1,-1,0,0,9750,10600,11700,0,0,1\nfe0_position_50=50,-1,-1,-1,0,0,9750,10600,11700,0,0,0\n"
	"fe1_position_3601=3601,-1,-1,-1,0,0,9750,10600,11700,0,0,1\nfe0_satellites=30,40\n")


def positions(box):
	return [int(p) for p in re.findall(r'position="(-?\d+)"', (box["config"] / "satellites.xml").read_text())]


def test_satellites_by_position(box):
	"""frontend.conf: feN_position_P and feA_N_position_P of zapit's CFEManager, the last of 12 values: configured."""
	r = run(box, "-o", "satellites", "-P", "auto", "-R", "none", "-n")
	assert r.returncode == 0 and "no satellite is set up" in r.stdout and "60 entries" in r.stdout, r.stdout
	(box["config"] / "zapit").mkdir()
	(box["config"] / "zapit" / "frontend.conf").write_text(FRONTEND)
	r = run(box, "-o", "satellites", "-P", "auto", "-R", "none")
	assert r.returncode == 0 and positions(box) == [30, 40], r.stdout
	assert conf(box) == "POSITIONS=auto\n"
	assert "up to date" in run(box, "-o", "satellites", "-R", "none").stdout
	r = run(box, "-o", "satellites", "-P", "19.0E,1E", "-R", "none")  # those set up always stay
	assert r.returncode == 0 and positions(box) == [10, 30, 40, 190], r.stdout
	r = run(box, "-o", "satellites", "-P", "5W-2.0E", "-R", "none")
	assert r.returncode == 0 and positions(box) == [0, 10, 20, 30, 40], r.stdout
	ET.parse(box["config"] / "satellites.xml")
	r = run(box, "-o", "satellites", "-P", "all", "-R", "none")
	assert r.returncode == 0 and (box["config"] / "satellites.xml").read_text() == satellites(), r.stdout


def no_nim_sockets(box, frontends, services="", **scan):
	"""A box whose drivers give no nim_sockets (Coolstream), with Neutrino's own settings: frontends says per tuner
	what is set up in it (positions; from 0xE00 on cable and terrestrial entries)."""
	zapit = box["config"] / "zapit"
	zapit.mkdir(exist_ok=True)
	lines = []
	for fe, places in frontends.items():
		lines += [f"{fe}_diseqcType=0", f"{fe}_mode=1", f"{fe}_satellites=" + ",".join(str(p) for p in places)]
		lines += [f"{fe}_position_{p}={p},-1,-1,-1,0,0,9750,10600,11700,0,0,1" for p in places]
	(zapit / "frontend.conf").write_text("\n".join(lines) + "\n")
	(zapit / "services.xml").write_text(f"<zapit>\n{services}</zapit>\n")
	scan_conf(box, **scan)


@pytest.mark.parametrize("second", ["fe1", "fe1_0"])
def test_without_nim_sockets_a_box_with_only_satellites_set_up_keeps_its_cables_xml(box, second):
	"""Coolstream: no nim_sockets, so every update installed cables.xml (1 MB of a small flash) on a satellite box."""
	no_nim_sockets(box, {"fe0": [192, 130], second: [192]}, '\t<sat name="Astra" position="192">\n\t</sat>\n', cableName="none")
	r = run(box, "-c", "nl", "-R", "none")
	assert r.returncode == 0, r.stdout
	assert (box["config"] / "satellites.xml").read_text() == satellites()
	assert (box["config"] / "cables.xml").read_text() == cables(1)
	assert not (box["config"] / "terrestrial.xml").exists()
	assert "cables.xml: left as it is" in r.stdout and "-o cables installs it" in r.stdout, r.stdout
	r = run(box, "status", url=False)
	assert "only satellites are set up in Neutrino: an update handles satellites.xml" in r.stdout, r.stdout
	r = run(box, "-o", "cables", "-R", "none")
	assert r.returncode == 0 and (box["config"] / "cables.xml").read_text() == cables(), r.stdout


@pytest.mark.parametrize("what", ["a tuner without a satellite", "a cable entry", "a provider", "cable channels", "no tuner"])
def test_without_nim_sockets_cables_xml_comes_when_there_may_be_a_cable_tuner(box, what):
	frontends = {"fe0": [192], "fe1": [192]}
	more = {}
	services = ""
	if what == "a tuner without a satellite":
		frontends["fe1"] = []
	elif what == "a cable entry":
		frontends["fe1"] = [192, 0xF00]
	elif what == "a provider":
		more["cableName"] = "Ziggo"
	elif what == "cable channels":
		services = '\t<cable name="Ziggo">\n\t</cable>\n'
	else:
		frontends = {}
	no_nim_sockets(box, frontends, services, **more)
	r = run(box, "-c", "nl", "-R", "none")
	assert r.returncode == 0 and (box["config"] / "cables.xml").read_text() == cables(), r.stdout
	assert "an update handles satellites.xml\n" not in run(box, "status", url=False).stdout


def test_a_position_that_is_not_in_the_list_is_an_error(box):
	r = run(box, "-P", "100W")
	assert r.returncode == 1 and "none of the positions 100W" in r.stdout, r.stdout


def test_notes_about_the_scan_setting_and_the_channel_list(box):
	country_results(box, terrestrial__nl=terrestrial("nl", 200, 1), cables=cables(100, 1))
	scan_conf(box, terrestrialName="Leipzig (DVB-T2)")
	(box["config"] / "zapit").mkdir()
	(box["config"] / "zapit" / "services.xml").write_text("<zapit>\n" + "".join(
		f'\t<terrestrial name="Old {i}">\n\t</terrestrial>\n' for i in range(40)) + "</zapit>\n")
	r = run(box, "-c", "nl", "-R", "none")
	assert r.returncode == 0, r.stdout
	assert '"Leipzig (DVB-T2)", set in Neutrino\'s terrestrial scan, is not in the new terrestrial.xml' in r.stdout
	assert "200 entries and Neutrino's channel list 40 others" in r.stdout
	assert "have 300 entries together; neutrino-ddt tells only 256 apart" in r.stdout
	r = run(box, "-c", "nl", "-C", "nl", "-R", "none")
	assert "neutrino-ddt" not in r.stdout, r.stdout


def test_the_lua_plugin_offers_the_proposal(tmp_path):
	script = ('case "$*" in countries) echo nl ;; *"-c auto"*) echo "auto: country nl, from the time zone"; '
		'echo "args: $*" ;; esac\n')
	out = lua(tmp_path, script, 'choose_country()\nset_country("auto")\n'
		'for _, i in ipairs(menus[#menus].items) do if i.id then print(i.action .. "|" .. i.id) end end')
	assert "set_country|auto" in out and "set_country|nl" in out
	assert "args: -R zapit-bg -o terrestrial -c auto update" in out and "terrestrial.xml of nl installed." in out


def test_the_weekly_job_of_a_script_that_is_not_executable_runs_it_with_sh(box, tmp_path):
	"""The menu starts the script with sh, so it works without chmod 755; cron could not run it."""
	folder = tmp_path / "plugins"
	folder.mkdir()
	script = shutil.copy(SCRIPT, folder / "channel-lists-update-neutrino.sh")
	shutil.copy(LIB, folder / "lists-common.sh")
	os.chmod(script, 0o644)
	store = tmp_path / "crontab.txt"
	store.write_text("")
	fake(box, "crontab", f'if [ "$1" = -l ]; then cat "{store}"; else cat > "{store}"; fi\n')
	r = subprocess.run(shell_cmd(box["shell"]) + [str(script), "cron"], capture_output=True, text=True,
		env=env_of(box, SATUPD_CRONTAB=box["bin"] / "crontab"))
	assert r.returncode == 0, r.stdout + r.stderr
	assert f" /bin/sh {script} -q # channel-lists-update-neutrino.sh" in store.read_text(), store.read_text()


def test_the_lock_of_a_run_that_was_killed_is_taken_over(box):
	"""kill -9 or too little memory: the weekly job refused every week until the box restarted."""
	lock = box["tmp"] / "tmpfs" / "channel-lists-update-neutrino.lock"
	lock.mkdir()
	(lock / "pid").write_text("999999999\n")  # no process has this number
	r = run(box, "-o", "satellites")
	assert r.returncode == 0 and "installed satellites.xml" in r.stdout, r.stdout + r.stderr
	assert not list(lock.parent.iterdir())
	lock.mkdir()
	(lock / "pid").write_text(f"{os.getpid()}\n")  # a run that is busy
	r = run(box, "-o", "satellites")
	assert r.returncode == 1 and "another run is busy" in r.stdout and lock.is_dir(), r.stdout


def test_a_satellite_less_in_neutrino_is_no_broken_list(box):
	"""-P auto after a dish went away: another list on purpose, not one that lost its satellites. It was refused at every
	weekly run, and the other lists with it. The same satellites with fewer transponders are still refused."""
	(box["config"] / "zapit").mkdir()
	frontend = box["config"] / "zapit" / "frontend.conf"
	line = "fe0_position_%d=%d,0,0,0,0,0,9750,10600,11700,0,0,%d\n"
	frontend.write_text(line % (100, 100, 1) + line % (190, 190, 1))
	r = run(box, "-o", "satellites", "-P", "auto")
	assert r.returncode == 0 and positions(box) == [100, 190], r.stdout + r.stderr
	frontend.write_text(line % (100, 100, 1) + line % (190, 190, 0))
	r = run(box, "-o", "satellites")
	assert r.returncode == 0 and positions(box) == [100], r.stdout + r.stderr
	assert run(box, "-u", results(box["tmp"] / "more", {"satellites.xml": satellites(tps=4)}).as_uri(), "-o", "satellites",
		"-f", url=False).returncode == 0
	r = run(box, "-o", "satellites")
	assert r.returncode == 1 and "more than 25% fewer" in r.stdout, r.stdout
