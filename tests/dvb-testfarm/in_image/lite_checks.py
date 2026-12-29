# -*- coding: utf-8 -*-
"""lite_checks.py PLUGIN_DIR T KIND: the logic of Channel Lists Update Lite with the image's own Python (2.7 or 3) and
the script that opkg installed next to it. Prints "@@ <id> <ok|fail|skip> <note>" lines like inside.sh.
Not tested here: the screens (ChoiceBox, Console, MessageBox need a running enigma2)."""
from __future__ import absolute_import, division, print_function

import hashlib
import os
import sys

try:
	import py_compile
except ImportError:  # Python 3 images often leave it out (they ship .pyc)
	py_compile = None

plugin_dir, T, kind = sys.argv[1], sys.argv[2], sys.argv[3]
LISTS = os.path.join(T, "feed", "formats", "enigma2")
OLDER = os.path.join(T, "feed-older", "formats", "enigma2")
D = "/etc/enigma2" if kind == "oe-a" else "/etc/tuxbox"
CONF = "/etc/channel-lists-update.conf"
sys.path.insert(0, plugin_dir)


def res(key, state, note):
	print("@@ lite.%s %s %s" % (key, state, note))
	sys.stdout.flush()


def md5(path):
	try:
		with open(path, "rb") as f:
			return hashlib.md5(f.read()).hexdigest()
	except (IOError, OSError):
		return None


def guard(key, fn):
	try:
		fn()
	except Exception as e:  # one broken check must not hide the others
		res(key, "fail", "%s: %s" % (type(e).__name__, e))


import logic  # noqa: E402  (from plugin_dir)


def run(command):
	"""What the plugin's Console runs: the command line of logic, output to the console and to logic.OUTPUT."""
	line = logic.command_line(command)
	print("$ " + line)
	rc = os.system(line)
	text = logic.read_output()
	print(text)
	return rc, text


def compile_all():
	for name in ("logic.py", "i18n.py", "plugin.py", "__init__.py"):
		path = os.path.join(plugin_dir, name)
		if py_compile:
			py_compile.compile(path, doraise=True)
		else:
			with open(path) as f:
				compile(f.read(), path, "exec")
	how = "py_compile" if py_compile else "compile()"
	res("compile", "ok", "%s of plugin.py, logic.py, i18n.py with Python %d.%d" % ((how,) + sys.version_info[:2]))


def i18n():
	import i18n as t
	got = []
	for code in ("nl_NL", "de_DE"):
		if not t.set_language(code):
			raise AssertionError("no translation for %s" % code)
		catalog = getattr(t._state["translation"], "_catalog", {})
		got.append("%s %d texts" % (code[:2], len(catalog)))
	t.set_language(None)
	res("i18n", "ok", "gettext loads the .mo files of the package: " + ", ".join(got))


def status():
	rc, text = run("status")
	if rc == 0 and D in text and not logic.script_missing():
		res("status", "ok", "status through the plugin's command line (tee to %s)" % logic.OUTPUT)
	else:
		res("status", "fail", "rc=%s" % rc)


def update():
	with open(CONF, "w") as f:
		f.write("SOURCE=%s\n" % LISTS)
	rc, text = run("update")
	first = logic.needs_restart(text)
	rc2, text2 = run("update")
	second = logic.needs_restart(text2)
	if rc == 0 and rc2 == 0 and first and not second and md5(os.path.join(D, "satellites.xml")) == md5(os.path.join(LISTS, "satellites.xml")):
		res("update", "ok", "update with SOURCE=: list installed, restart line found; second run unchanged, no restart asked")
	else:
		res("update", "fail", "rc=%s/%s, restart line %s/%s" % (rc, rc2, first, second))


def previous():
	rc0 = os.system("/bin/sh %s -l satellites -s %s >/dev/null 2>&1" % (logic.shell_quote(logic.SCRIPT), logic.shell_quote(OLDER)))
	rc, text = run("previous")
	if rc0 == 0 and rc == 0 and logic.needs_restart(text) and md5(os.path.join(D, "satellites.xml")) == md5(os.path.join(LISTS, "satellites.xml")):
		res("previous", "ok", "previous: the list of before the last update back, restart asked")
	else:
		res("previous", "fail", "rc=%s/%s" % (rc0, rc))


def schedule():
	state = logic.schedule_state()
	if not logic.cron_available():
		if state == "unavailable":
			res("cron_unavailable", "ok", "no crontab: the menu entry says not available")
		else:
			res("cron_unavailable", "fail", "state %s" % state)
		return
	rc1, text1 = run("cron")
	on = logic.schedule_state()
	rc2, _ = run("uncron")
	off = logic.schedule_state()
	if state == "off" and on == "on" and off == "off" and rc1 == 0 and rc2 == 0:
		res("cron", "ok", "weekly job on and off (crontab -l read by schedule_state)")
	elif "cron is not available on this image" in text1 and state == on == off == "off":
		# a crontab command without crond: the script only says so (the Console pipes it into tee: rc 0)
		res("cron", "ok", "crontab without crond: the console says that cron is not available, the job stays off")
	else:
		res("cron", "fail", "states %s -> %s -> %s" % (state, on, off))
	run("cron")  # stays on, so that opkg remove must take it away (inside.sh checks)


def restore():
	rc, text = run("restore")
	gone = not os.path.exists(os.path.join(D, "satellites.xml")) if D == "/etc/enigma2" else not os.path.exists("/etc/tuxbox/satellites.xml.orig")
	if rc == 0 and gone:
		res("restore", "ok", "restore: the lists of before the first update")
	else:
		res("restore", "fail", "rc=%s" % rc)
	try:
		os.remove(CONF)
	except OSError:
		pass


def lists_which():
	"""Which lists: the proposal of the script as the menu reads it, a country ticked (set), and the
	next update puts the list together from the parts."""
	if not hasattr(logic, "read_proposal"):
		res("lists_which", "skip", "this lite plugin has no lists per country")
		return
	with open(CONF, "w") as f:
		f.write("SOURCE=%s\n" % LISTS)
	tz = None
	if os.path.exists("/etc/timezone"):
		with open("/etc/timezone") as f:
			tz = f.read()
	with open("/etc/timezone", "w") as f:
		f.write("Europe/Berlin\n")
	try:
		# what the plugin does at the start of enigma2: the tuners file, in the folder where the script keeps the index
		logic.write_tuners(logic.format_tuners([192, 130]))
		rc0, _ = run("update")
		p = logic.read_proposal()
		cab = p.get("cables", {})
		ok = rc0 == 0 and "de" in cab.get("proposal", []) and cab.get("near") and cab.get("have")
		line = logic.set_line("CABLE_COUNTRIES", "de,nl")
		print("$ " + line)
		rc1 = os.system(line)
		p2 = logic.read_proposal().get("cables", {})
		ok = ok and rc1 == 0 and p2.get("choice") == "de,nl" and logic.countries_of(p2.get("choice")) == ["de", "nl"]
		rc2 = os.system("/bin/sh %s -l cables -s %s > /tmp/lite-lists.out 2>&1" % (logic.shell_quote(logic.SCRIPT), logic.shell_quote(LISTS)))
		with open("/tmp/lite-lists.out") as f:
			out = f.read()
		print(out)
		ok = ok and rc2 == 0 and "put together from" in out
		os.system(logic.set_line("CABLE_COUNTRIES", ""))
		if ok:
			res("lists_which", "ok", "proposal de (time zone) with border area %s, CABLE_COUNTRIES=de,nl saved through set, cables.xml put together from the parts" % ",".join(cab.get("near", [])))
		else:
			res("lists_which", "fail", "rc=%s/%s/%s, proposal %r, after set %r" % (rc0, rc1, rc2, cab, p2))
	finally:
		try:
			os.remove(logic.TUNERS_FILE)
		except OSError:
			pass
		if tz is None:
			os.remove("/etc/timezone")
		else:
			with open("/etc/timezone", "w") as f:
				f.write(tz)


def lists_all():
	"""All lists for now: the full lists once, whatever the choice; then the choice again."""
	if not hasattr(logic, "all_lists_line"):
		res("lists_all", "skip", "this lite plugin has no lists per country")
		return
	with open(CONF, "w") as f:
		f.write("SOURCE=%s\nPOSITIONS=19.2E\n" % LISTS)
	line = logic.all_lists_line()
	print("$ " + line)
	rc = os.system(line)
	full = md5(os.path.join(D, "satellites.xml")) == md5(os.path.join(LISTS, "satellites.xml"))
	rc2, text = run("update")
	n = 0
	try:
		with open(os.path.join(D, "satellites.xml")) as f:
			n = f.read().count("<sat ")
	except (IOError, OSError):
		pass
	with open(CONF, "w") as f:
		f.write("SOURCE=%s\n" % LISTS)
	if rc == 0 and full and rc2 == 0 and n == 1:
		res("lists_all", "ok", "All lists for now: the full satellites.xml with POSITIONS=19.2E saved; the next update: one position again")
	else:
		res("lists_all", "fail", "rc=%s/%s, full %s, positions after %d" % (rc, rc2, full, n))


for key, fn in (("compile", compile_all), ("i18n", i18n), ("status", status), ("update", update),
		("previous", previous), ("lists_which", lists_which), ("lists_all", lists_all), ("cron", schedule),
		("restore", restore)):
	guard(key, fn)
