# -*- coding: utf-8 -*-
"""The part of Channel Lists Update Lite without enigma2: the command lines for the shell script, the weekly job in the
crontab and what the output of a run means. Python 2.7 and 3: no f-strings, standard library only.

The script (channel-lists-update.sh, bundled with lists-common.sh inside) lies next to this file and does the work:
download, checks, backup, restore, cron. The plugin only starts it and shows what it prints.
"""
from __future__ import absolute_import, division, print_function

import os
import re

VERSION = "1.1"
HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "channel-lists-update.sh")
# The output of a run is also written here, so that the plugin can read it after the console closes.
OUTPUT = "/tmp/channellistsupdate-lite.out"  # NOSONAR - single-user box: only root writes /tmp; the menu reads the output back
# The last line of a run that changed a list (channel-lists-update.sh); enigma2 reads the lists only when it starts.
RESTART_LINE = "restart the GUI to read the lists again"
# Why the script refuses to download (lists-common.sh): BusyBox wget can not check the certificate of the server. The menu
# then offers curl from the feed of the image; it never runs the script with -k, which skips that check.
NO_SAFE_DOWNLOAD = "this image has only BusyBox wget"
# The weekly job of the script ends in this marker, whatever the path of the script.
CRON_MARK = "# channel-lists-update.sh"
COMMANDS = ("update", "status", "restore", "previous", "cron", "uncron", "proposal")
# The lists per country and position: the choice is kept by the script in its settings file (set KEY=VALUE), shared
# with the full plugin. The tuners file tells the script the positions of the tuners (enigma2 knows them; the script
# alone only reads /etc/enigma2/settings).
TUNERS_FILE = "/etc/enigma2/channellistsupdate/tuners"
SETTINGS = "/etc/enigma2/settings"  # enigma2's settings (the tuner setup, when enigma2 gives no satellites)
LIST_KEYS = {"satellites": "POSITIONS", "cables": "CABLE_COUNTRIES", "terrestrial": "TERRESTRIAL_COUNTRIES"}
# The regions and providers of the tuners that have another name in the list the script installed: one per line,
# list<TAB>from<TAB>to<TAB>todo or done (keep_names in the script).
NAMES_FILE = "/etc/enigma2/channellistsupdate/region-names"
# The attributes below config.Nims[n]: OpenATV, then OpenPLi, VTi and older images.
NAME_KEYS = {"cables": (("dvbc", "scan_provider"), ("cable", "scan_provider")),
	"terrestrial": (("dvbt", "terrestrial"), ("terrestrial",))}
RANGES = ("30W-45E", "60W-75E")
# Where an image keeps crontab (BusyBox: /usr/bin/crontab, a link); the PATH of enigma2 is not needed for it.
PROGRAM_FOLDERS = os.pathsep.join(("/bin", "/usr/bin", "/sbin", "/usr/sbin", "/usr/local/bin"))


def shell_quote(text):
	"""text as one word for /bin/sh (pipes.quote is gone in Python 3, shlex.quote missing in Python 2)."""
	return "'" + text.replace("'", "'\\''") + "'"


def command_line(command, script=SCRIPT, output=OUTPUT):
	"""The shell line that runs the script with one command; its output goes to the console and to output."""
	if command not in COMMANDS:
		raise ValueError("unknown command %r" % (command,))
	return "/bin/sh %s %s 2>&1 | tee %s" % (shell_quote(script), command, shell_quote(output))


def find_program(name, path=None):
	"""The full path of program name in the folders of path (default: the folders of programs on an image), or None."""
	for folder in (path or PROGRAM_FOLDERS).split(os.pathsep):
		candidate = os.path.join(folder, name)
		if folder and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
			return candidate
	return None


def cron_available(path=None):
	"""True when the image has a crontab command (VTi has none: the weekly job is not available there)."""
	return find_program("crontab", path) is not None


def cron_job(crontab_text):
	"""The weekly job of the script in the text of `crontab -l`, or None."""
	for line in (crontab_text or "").splitlines():
		stripped = line.strip()
		if stripped and not stripped.startswith("#") and stripped.endswith(CRON_MARK):
			return stripped
	return None


def read_crontab(crontab="crontab"):
	"""The text of root's crontab ("" when there is none or it can not be read)."""
	try:
		pipe = os.popen("%s -l 2>/dev/null" % shell_quote(crontab))
		try:
			text = getattr(pipe, "buffer", pipe).read()  # Python 3: the bytes, a crontab may not be UTF-8
			return text if isinstance(text, str) else text.decode("utf-8", "replace")
		finally:
			pipe.close()
	except (OSError, IOError):
		return ""


def schedule_state(path=None, crontab_text=None):
	""""unavailable" (no crontab), "on" (the weekly job is there) or "off"."""
	program = find_program("crontab", path)
	if program is None:
		return "unavailable"
	if crontab_text is None:
		crontab_text = read_crontab(program)
	return "on" if cron_job(crontab_text) else "off"


def read_output(output=OUTPUT):
	try:
		with open(output, "rb") as f:
			data = f.read()
	except (OSError, IOError):
		return ""
	return data.decode("utf-8", "replace")


def needs_restart(text):
	"""True when the run changed a list, so enigma2 must start again to read it."""
	return RESTART_LINE in (text or "")


def error_in(text):
	"""What the first error line of the script says ("ERROR: ..." or, for a wrong value, "error: ..."), or ""."""
	for line in (text or "").splitlines():
		word, sep, reason = line.partition(":")
		if sep and word in ("ERROR", "error"):
			# str for a message: read_output gives unicode in Python 2 too, where enigma2 expects UTF-8 byte strings
			reason = reason.strip()
			return reason if isinstance(reason, str) else reason.encode("utf-8")
	return ""


def script_missing(script=SCRIPT):
	return not os.path.isfile(script)


def set_line(key, value, script=SCRIPT, output=OUTPUT):
	"""The shell line that saves one choice of the lists (an empty value: the default)."""
	if key not in tuple(LIST_KEYS.values()) + ("COUNTRIES", "SEARCH_LISTS"):
		raise ValueError("unknown key %r" % (key,))
	return "/bin/sh %s set %s 2>&1 | tee %s" % (shell_quote(script), shell_quote("%s=%s" % (key, value)), shell_quote(output))


def all_lists_line(script=SCRIPT, output=OUTPUT):
	"""The full lists this once, whatever the choice (to set up a new tuner, region or provider)."""
	return "/bin/sh %s -c all -p all update 2>&1 | tee %s" % (shell_quote(script), shell_quote(output))


def can_not_download(text):
	"""True when the script refused the download because only BusyBox wget is there."""
	return NO_SAFE_DOWNLOAD in error_in(text)


def install_curl_line(output=OUTPUT):
	"""The shell line that installs curl from the feed of the image, as every other package of it (`opkg update` also
	fails when only one of several feeds does not answer, so its result does not decide)."""
	return "(opkg update; opkg install curl) 2>&1 | tee %s" % shell_quote(output)


def parse_proposal(text):
	"""The output of `channel-lists-update.sh proposal`: {kind: {"choice", "proposal": [...], "near": [...],
	"have": [(code, name)], "tuner": True, False or None (unknown; older scripts)}}. atsc: only on a box with a tuner for
	it, and nothing to choose (always the full atsc.xml). search: only the choice, short or extended (older scripts do
	not give it)."""
	out = {}
	for line in (text or "").splitlines():
		bits = line.split("\t")
		if len(bits) < 5 or bits[0] not in tuple(LIST_KEYS) + ("atsc", "search"):
			continue
		split = lambda t: [x for x in t.split(",") if x]
		have = []
		for item in bits[4].split(";"):
			code, sep, name = item.partition("=")
			if sep and code:
				have.append((code, name))
		tuner = {"yes": True, "no": False}.get(bits[5].strip()) if len(bits) > 5 else None
		out[bits[0]] = {"choice": bits[1], "proposal": split(bits[2]), "near": split(bits[3]), "have": have, "tuner": tuner}
	return out


def read_proposal(script=SCRIPT):
	"""The proposal of the script (it reads the files of the box and the index of its last update; no download)."""
	try:
		pipe = os.popen("/bin/sh %s proposal 2>/dev/null" % shell_quote(script))
		try:
			return parse_proposal(pipe.read())
		finally:
			pipe.close()
	except (OSError, IOError):
		return {}


def format_tuners(positions, rotor=False):
	"""The tuners file (one position per line, tenths west negative; "rotor" for a positioner), as the full plugin
	writes it. 3600 and 3601 (automatic, nothing connected in enigma2) are no positions."""
	tenths = set(int(x) - 3600 if int(x) > 1800 else int(x) for x in positions if -1800 <= int(x) < 3600)
	lines = ["%d" % p for p in sorted(tenths)]
	if rotor:
		lines.append("rotor")
	return "\n".join(lines) + "\n"


IDLE_MODES = ("nothing", "equal", "loopthrough", "satposdepends")  # configMode of a tuner without a dish of its own


def settings_tuners(text):
	"""(positions, rotor) of the satellite tuners in enigma2's settings file, in both forms of the keys: OpenATV
	(config.Nims.N.dvbs.diseqcA) and OpenPLi, VTi and older images (config.Nims.N.diseqcA). For an image that does not
	read the form of the keys that is there (VTi with the keys of OpenATV): enigma2 then gives no satellites, the script
	reads the same keys (tuner_positions)."""
	positions, rotor, settings = set(), False, []
	for line in (text or "").splitlines():
		m = re.match(r"^config\.Nims\.(\d+)\.(?:dvbs\.)?(.+?)=(.*)$", line.strip())  # NOSONAR - polynomial at worst; one short line or text of the box itself
		if m:
			settings.append((m.group(1), m.group(2), m.group(3).strip()))
	# a tuner that follows another one or is not used has no dish of its own: what is left of its earlier setting
	# does not count (as the script and the full plugin read the settings)
	idle = set(slot for slot, key, value in settings if key == "configMode" and value in IDLE_MODES)
	for slot, key, value in settings:
		if slot in idle:
			continue
		if re.match(r"^diseqc[ABCD]$", key) and re.match(r"^-?\d{1,4}$", value):
			pos = int(value)
			if pos < 3600:  # 3600/3601 (automatic, nothing connected) is no position
				positions.add(pos - 3600 if pos > 1800 else pos)
		elif re.match(r"^advanced\.sat\.\d{1,4}\.lnb$", key) and value not in ("", "0"):
			pos = int(key.split(".")[2])
			if pos > 3600:  # 3601-3604: every satellite on one LNB
				rotor = True
			else:
				positions.add(pos - 3600 if pos > 1800 else pos)
		elif key == "diseqcMode" and value.startswith("positioner"):
			rotor = True
		elif re.match(r"^advanced\.lnb\.\d+\.diseqcMode$", key) and value == "1_2":
			rotor = True
	return sorted(positions), rotor


def read_settings_tuners(path=SETTINGS):
	try:
		with open(path, "r") as f:
			return settings_tuners(f.read())
	except (OSError, IOError):
		return [], False


def write_tuners(text, path=TUNERS_FILE):
	"""Written only when it changed (no flash write at every start). -> True when written."""
	try:
		with open(path, "r") as f:
			if f.read() == text:
				return False
	except (OSError, IOError):
		pass
	folder = os.path.dirname(path)
	if not os.path.isdir(folder):
		os.makedirs(folder)
	tmp = path + ".tmp"
	with open(tmp, "w") as f:
		f.write(text)
	os.rename(tmp, path)
	return True


def read_names(path=NAMES_FILE):
	"""[[list, from, to, state]] of the names file; [] when there is none. The names are str in Python 2 and 3."""
	try:
		with open(path, "rb") as f:
			text = f.read()
	except (OSError, IOError):
		return []
	if not isinstance(text, str):
		text = text.decode("utf-8", "surrogateescape")
	rows = [line.split("\t") for line in text.split("\n")]
	return [r for r in rows if len(r) == 4 and r[0] in NAME_KEYS and r[1] and r[2]]


def write_names(rows, path=NAMES_FILE):
	text = "".join("\t".join(r) + "\n" for r in rows)
	if not isinstance(text, bytes):
		text = text.encode("utf-8", "surrogateescape")
	with open(path + ".tmp", "wb") as f:
		f.write(text)
	os.rename(path + ".tmp", path)


def name_element(slot, kind):
	"""The setting of enigma2 with the provider or region of a tuner, in either form of the keys, or None."""
	for keys in NAME_KEYS[kind]:
		item = slot
		try:
			for key in keys:
				item = getattr(item, key)
			if hasattr(item, "saved_value") and hasattr(item, "choices"):
				return item
		except (AttributeError, KeyError):
			continue
	return None


def set_names(rows, slots):
	"""Sets the names to do in the tuners. -> (rows with their new state, True when a setting changed). A tuner is only
	changed while it still has the old name, and only to a name enigma2 has loaded; else the row waits."""
	out, changed = [], False
	for kind, old, new, state in rows:
		if state == "todo":
			waits = False
			for slot in slots:
				element = name_element(slot, kind)
				# a name the loaded list lacks is only in saved_value: the value is then the first entry
				if element is None or old not in (element.saved_value, element.value):
					continue
				if new not in list(element.choices):
					waits = True
					continue
				element.value = new
				element.save_forced = True  # also the first entry of a list is written
				element.save()
				changed = True
			if not waits:
				state = "done"
		out.append([kind, old, new, state])
	return out, changed


def countries_of(choice):
	"""The codes of a choice "nl,de" ([] for auto, all or "")."""
	if choice in ("", "auto", "all"):
		return []
	return [c for c in choice.split(",") if c]


def position_text(code):
	"""A position as the full plugin shows it: "130" (tenths, west negative, as the tuners file and the script have
	it) -> "13.0E", "-300" -> "30.0W"; anything else ("19.2e", "30W-45E", "rotor") in capitals."""
	try:
		tenths = int(code)
	except (TypeError, ValueError):
		return str(code).upper()
	if tenths > 1800:
		tenths -= 3600
	return "%d.%d%s" % (abs(tenths) // 10, abs(tenths) % 10, "W" if tenths < 0 else "E")


def short_list(items, limit):
	"""At most limit items, then "+N" for the rest: "DE,AT +5" (a menu line of a ChoiceBox is not cut off)."""
	items = list(items)
	if len(items) <= limit:
		return ",".join(items)
	return "%s +%d" % (",".join(items[:limit]), len(items) - limit)
