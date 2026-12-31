"""Self-test and problem report of the plugin: no enigma2 here, so it runs from the command line and in tests.

	results = run(settings, sections, extra=[...])    # list of (status, area, text); status OK/WARN/FAIL/INFO
	text = format_results(results)
	report = report_markdown(results)                  # scrubbed: no token, IP or MAC addresses, host names or serials
	fields = report_fields(results)                    # the fields of the issue form receiver-problem.yml, scrubbed
	url = issue_url(upstream, title, fields)           # https://github.com/<upstream>/issues/new?... (report shortened)
	data = to_json(results, trigger="update")          # the stable JSON of --self-test --json (docs/plugin/self-test-json.md)

The plugin adds what only enigma2 knows (features of the image, the tuners) as extra results.
"""
import os
import re
import shutil
import subprocess
import sys
import json
import time
import urllib.parse

try:
	from . import channel_lists_update as uploader
except ImportError:  # loaded as a plain module (command line, tests)
	import channel_lists_update as uploader

OK, WARN, FAIL, INFO = "OK", "WARN", "FAIL", "INFO"
# Every text of a result is a Message: English in the report (str), in the language of the box on the TV
# (layout.selftest_text translates its template and values).
M = uploader.Message


def N_(text):  # marks texts for translation (shown with the plugin's _(), see i18n.py)
	return text


def data(value):
	"""A value that is not translated (a model, a version, a path) as a result text."""
	return M("%(value)s", value=value)
ENIGMA_INFO = "/usr/lib/enigma.info"
ISSUE = "/etc/issue"
FEED_CONF = "/etc/opkg/channellistsupdate-feed.conf"
WGET = "/usr/bin/wget"  # what libopkg's wget backend runs for every feed download
MIN_FREE_MB = 5
ISSUE_TEMPLATE = "receiver-problem.yml"  # a GitHub issue form: the link fills in its fields by their id
# The ids of the fields of .github/ISSUE_TEMPLATE/receiver-problem.yml, in its order (tests compare the two).
FORM_FIELDS = ("image", "box", "plugin-version", "python", "what-happened", "report")
URL_LIMIT = 6000  # characters of the whole new-issue link; browsers and GitHub accept more, phones not always
REPORT_NAME = "report.txt"  # in uploader.private_dir(): /tmp/channellistsupdate/report.txt
JSON_NAME = "selftest.json"  # the last self-test of the plugin as JSON (to_json), in the same folder
CLI_JSON_NAME = "selftest-cli.json"  # the last --self-test --json of the command line: never the data of a notice
JSON_FORMAT = "channel-lists-update-selftest"
JSON_VERSION = 1  # raised only when a field changes meaning or goes; new fields keep the version
TRIGGERS = ("cli", "update", "manual")
CMDLINE = "/proc/cmdline"
ENIGMA_SETTINGS = "/etc/enigma2/settings"  # enigma2's settings: only the values that differ from their default
# Where the STARTUP files of a multiboot box can be: the boot partition, mounted on /boot by most images (OpenPLi,
# OpenViX, and every image in a kexec slot) and on / in the root image of a kexec box (OpenATV). Only read here.
STARTUP_DIRS = ("/boot", "/")


def _read(path, limit=65536):
	try:
		with open(path, encoding="utf-8", errors="replace") as f:
			return f.read(limit)
	except OSError:
		return None


def parse_enigma_info(text):
	"""key=value lines of /usr/lib/enigma.info (OE-A images) -> dict, quotes removed."""
	out = {}
	for line in (text or "").splitlines():
		m = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$", line)  # NOSONAR - polynomial at worst; one short line or text of the box itself
		if m:
			out[m.group(1)] = m.group(2).strip("'\"")
	return out


def _cmdline_args(text):
	out = {}
	for word in (text or "").split():
		name, sep, value = word.strip("'\"").partition("=")
		out[name] = value if sep else ""
	return out


def _slot_of(rootsubdir):
	m = re.fullmatch(r"linuxrootfs(\d+)", rootsubdir or "")
	return int(m.group(1)) if m else None


def _slot_text(slot):
	if slot is None:
		return M(N_("slot unknown"))
	return M(N_("slot 0 (root image)")) if slot == 0 else M(N_("slot %(slot)s"), slot=slot)


def multiboot(cmdline=CMDLINE, startup_dirs=STARTUP_DIRS):
	"""In which multiboot slot the image runs, from the kernel command line (and the STARTUP files of the boot
	partition): "kexec, slot N" (Vu+ 4K boxes with kexec multiboot: kexec=1 rootsubdir=linuxrootfsN, linuxrootfs0 is
	the root image), "rootsubdir, slot N", "STARTUP, slot X" (boxes that pick a partition with STARTUP files) or
	"none"; the report puts "multiboot:" in front. Only the kind and the slot are reported, never device names.
	-> [(INFO, "multiboot", text)]"""
	args = _cmdline_args(_read(cmdline, 4096))
	if args.get("kexec") == "1":
		return [(INFO, "multiboot", M("%(kind)s, %(slot)s", kind="kexec", slot=_slot_text(_slot_of(args.get("rootsubdir")))))]
	if args.get("rootsubdir"):
		return [(INFO, "multiboot", M("%(kind)s, %(slot)s", kind="rootsubdir", slot=_slot_text(_slot_of(args.get("rootsubdir")))))]
	for folder in startup_dirs:
		try:
			names = sorted(n for n in os.listdir(folder) if re.fullmatch(r"STARTUP_[A-Za-z0-9_]+", n))
		except OSError:
			continue
		if not names:
			continue
		current = None
		for name in names:
			values = _cmdline_args(_read(os.path.join(folder, name), 4096))
			root = values.get("root")
			if root and root == args.get("root") and values.get("rootsubdir", "") == args.get("rootsubdir", ""):
				current = name[len("STARTUP_"):]
				break
		if current is None:
			return [(INFO, "multiboot", M("%(kind)s, %(slot)s", kind="STARTUP", slot=_slot_text(None)))]
		return [(INFO, "multiboot", M("%(kind)s, %(slot)s", kind="STARTUP", slot=M(N_("slot %(slot)s"), slot=current.lower())))]
	return [(INFO, "multiboot", M(N_("none")))]


def box_info(enigma_info=ENIGMA_INFO, issue=ISSUE):
	"""-> [(status, area, text)] about the box, the image, Python and the plugin."""
	info = parse_enigma_info(_read(enigma_info))
	results = []
	model = " ".join(x for x in (info.get("displaybrand") or info.get("brand"), info.get("displaymodel") or info.get("model") or info.get("machinebuild")) if x)
	image = " ".join(x for x in (info.get("displaydistro") or info.get("distro"), info.get("imageversion"), info.get("imagebuild") and "build " + info.get("imagebuild")) if x)
	if not image:
		first = (_read(issue) or "").strip().splitlines()
		image = re.sub(r"\\[nl]", "", first[-1]).strip() if first else ""
	results.append((INFO if model else WARN, "box", data(model) if model else M(N_("model unknown (no %(path)s)"), path=enigma_info)))
	results.append((INFO if image else WARN, "image", data(image) if image else M(N_("image unknown"))))
	py = "%d.%d.%d" % tuple(sys.version_info[:3])
	if tuple(sys.version_info[:2]) < uploader.MINIMUM_PYTHON:
		results.append((FAIL, "python", M(N_("%(version)s (%(minimum)s or newer is needed)"), version=py,
			minimum="%d.%d" % uploader.MINIMUM_PYTHON)))
	else:
		results.append((OK, "python", data(py)))
	results.append((INFO, "plugin", M(N_("version %(version)s"), version=uploader.package_version())))
	return results


def satellites_file(ours=uploader.SATELLITES, image=uploader.SAT_IMAGE):
	"""Which satellites.xml enigma2 reads: /etc/enigma2/satellites.xml when it exists, else the image's file."""
	path = ours if os.path.exists(ours) else image
	if not os.path.exists(path):
		return [(FAIL, "satellites.xml", M(N_("neither %(ours)s nor %(image)s exists"), ours=ours, image=image))]
	data = None
	try:
		with open(path, "rb") as f:
			data = f.read(uploader.SAT_MAX_BYTES + 1)
	except OSError as e:
		return [(FAIL, "satellites.xml", M("%(path)s: %(error)s", path=path, error=str(e)))]
	created = uploader.created_on(data)
	summary = uploader.summary_of(data)
	extra = ""
	if summary:
		extra = M(N_(", %(positions)d positions, %(transponders)d transponders"), positions=len(summary[0]), transponders=summary[1])
	return [(OK if summary else WARN, "satellites.xml", reads(path, path == ours, created, extra))]


def reads(path, ours, created, extra):
	"""'enigma2 reads <path> (this project's file / the image's file), created <date><extra>'"""
	template = N_("enigma2 reads %(path)s (this project's file), created %(created)s%(extra)s") if ours else N_(
		"enigma2 reads %(path)s (the image's file), created %(created)s%(extra)s")
	return M(template, path=path, created=created.isoformat() if created else M(N_("unknown")), extra=extra)


def network_files(tuners=None, target=None, image=None):
	"""Which cables.xml / terrestrial.xml enigma2 reads, only for the tuners of the box (none: nothing to say).
	target, image: kind -> path (tests)."""
	tuners = uploader.tuner_deliveries() if tuners is None else tuners
	out = []
	for kind in uploader.network_kinds(tuners):
		name = uploader.file_name(kind)
		ours = (target or {}).get(kind) or uploader.network_target(kind)
		theirs = (image or {}).get(kind) or uploader.network_image(kind)
		path = ours if os.path.exists(ours) else theirs
		data = _read_bytes(path, uploader.MERGED_MAX_BYTES + 1)
		if data is None:
			out.append((WARN, name, M(N_("neither %(ours)s nor %(image)s can be read"), ours=ours, image=theirs)))
			continue
		summary = uploader.network_summary(data, kind)
		created = uploader.created_on(data)
		extra = M(NETWORK_COUNTS[kind], networks=len(summary[0]), transponders=len(summary[1])) if summary else ""
		out.append((OK if summary else WARN, name, reads(path, path == ours, created, extra)))
	return out


NETWORK_COUNTS = {"cables": N_(", %(networks)d providers, %(transponders)d transponders"),
	"terrestrial": N_(", %(networks)d regions, %(transponders)d transponders"),
	"atsc": N_(", %(networks)d lists, %(transponders)d transponders")}
NETWORK_DOWNLOADED = {"cables": N_("%(file)s downloaded and checked against SHA256SUMS: %(networks)d providers, %(transponders)d transponders"),
	"terrestrial": N_("%(file)s downloaded and checked against SHA256SUMS: %(networks)d regions, %(transponders)d transponders"),
	"atsc": N_("%(file)s downloaded and checked against SHA256SUMS: %(networks)d lists, %(transponders)d transponders")}


def _read_bytes(path, limit):
	try:
		with open(path, "rb") as f:
			return f.read(limit)
	except OSError:
		return None


def free_space(paths=("/etc/enigma2", "/tmp"), min_mb=MIN_FREE_MB):  # NOSONAR - only the free space of /tmp is read
	out = []
	for path in paths:
		try:
			free = shutil.disk_usage(path).free // (1024 * 1024)
		except OSError as e:
			out.append((WARN, "space", M("%(path)s: %(error)s", path=path, error=str(e))))
			continue
		out.append((OK if free >= min_mb else FAIL, "space", M(N_("%(path)s: %(free)d MB free"), path=path, free=free)))
	return out


def feed(path=FEED_CONF):
	text = _read(path)
	if text is None:
		return [(WARN, "feed", M(N_("%(path)s missing: plugin updates do not come with the image's software update"), path=path))]
	line = next((l.strip() for l in text.splitlines() if l.strip().startswith("src")), "")
	return [(OK if line else WARN, "feed", data(line) if line else M(N_("%(path)s has no src line"), path=path))]


def _wget_version(path):
	"""The output of `<path> --version` ("" when it can not run): GNU Wget names itself on the first line, BusyBox
	wget does not know --version and prints its usage."""
	try:
		done = subprocess.run([path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=5)
	except (OSError, subprocess.SubprocessError):
		return ""
	return done.stdout.decode("utf-8", "replace")


def wget(path=WGET, version=None):
	"""opkg (wget backend) leaves the certificate check of the feeds to the wget it runs. GNU Wget checks it (measured
	on OpenATV 8.0.1, docs/plugin/update-chain.md); BusyBox wget only when BusyBox was built for it. -> INFO with the GNU
	Wget version, a warning (not a failure) for BusyBox or a wget that does not say what it is, nothing without
	<path>. version: the output of --version (tests)."""
	if not os.path.lexists(path):
		return []
	busybox = os.path.basename(os.path.realpath(path)).startswith("busybox")
	if version is None and not busybox:
		version = _wget_version(path)
	first = (version or "").strip().splitlines()[:1]
	gnu = re.match(r"GNU Wget \S+", first[0]) if first else None
	if gnu and not busybox:
		return [(INFO, "wget", data(gnu.group(0)))]
	kind = "BusyBox wget" if busybox or "BusyBox" in (version or "") else path
	return [(WARN, "wget", M(N_("%(wget)s: opkg leaves the certificate check of the feeds to wget, and this wget may "
		"not do it (GNU Wget does)"), wget=kind))]


NOT_IN_LIST = re.compile(r"not in the list(?: on the box, so the country is unknown)?: (.+?)(?:;|$)")  # messages of the tool


def region_names(state):
	"""The regions and providers of the tuners that a saved message can name (without_accounts takes them out)."""
	state = state or {}
	names = set()
	for slots in (state.get("regions") or {}).values():
		for e in slots.values():
			names.update([e.get("current"), e.get("other"), e.get("chosen"), *(e.get("ask") or ())])
	for entry in state.values():  # a tuner that was changed since the start
		for found in NOT_IN_LIST.findall(str(entry.get("message", ""))) if isinstance(entry, dict) else ():
			names.update([found, *found.split(", ")])
	return sorted(n for n in names if n)


def last_runs(state):
	out = []
	names = region_names(state)
	for key, label in (("scan", N_("last scan")), ("upload", N_("last upload")), ("satellites", N_("last satellites.xml update")),
			("cables", N_("last cables.xml update")), ("terrestrial", N_("last terrestrial.xml update")),
			("atsc", N_("last atsc.xml update"))):
		label = M(label)
		entry = (state or {}).get(key)
		if not entry and key in ("cables", "terrestrial", "atsc"):
			continue  # only on a box that ever used them
		if not entry:
			out.append((INFO, "state", M(N_("%(label)s: never"), label=label)))
			continue
		when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry.get("time", 0)))
		template = N_("%(label)s: %(when)s OK - %(message)s") if entry.get("ok") else N_("%(label)s: %(when)s FAILED - %(message)s")
		out.append((OK if entry.get("ok") else WARN, "state", M(template, label=label, when=when, message=str(entry.get("message", "")), regions=names)))
		weak = entry.get("weak") if key == "scan" else None
		if weak:  # help to point the dish (scanlogic.weak_transponders)
			shown = ", ".join("%s %s %s %s dB" % tuple(w) for w in weak if isinstance(w, list) and len(w) == 4)
			more = max(0, int(entry.get("weak_count") or 0) - len(weak))
			out.append((INFO, "signal", M(N_("little margin in the last scan (dB above the SNR needed): %(transponders)s%(more)s"),
				transponders=shown, more=M(N_(" and %(count)d more"), count=more) if more else "")))
	return out + earlier_installs(state, names)


def earlier_installs(state, names=()):
	"""The lists the box had before the ones last_runs() names, the newest first (channel_lists_update.remember_install)."""
	out = []
	for entry in (state or {}).get("installs") or []:
		kind = entry.get("kind")
		if entry.get("time") == ((state or {}).get(kind) or {}).get("installed_time"):
			continue
		when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry.get("time", 0)))
		out.append((INFO, "state", M(N_("%(label)s: %(when)s OK - %(message)s"), label="%s.xml" % kind, when=when, message=str(entry.get("message", "")),
			regions=names)))
	return out


# The region or provider of a tuner after a change of the lists (regionchoice.py): the note on the TV and the self-test.
_RENAMED = N_("Tuner %(tuner)s: the region or provider %(old)s is now called %(new)s.")
_REPLACED = N_("Tuner %(tuner)s: %(old)s is not in this list; %(new)s is used now.")
REGION_TEXTS = {"same": _RENAMED, "back": _RENAMED, "split": _REPLACED, "country": _REPLACED,
	"missing": N_("Tuner %(tuner)s: %(old)s is not in the list. Choose the region or provider again in the tuner configuration."),
	"suggestion": N_("Tuner %(tuner)s: no region chosen yet. Suggestion: %(new)s")}
REGIONS = "regions"  # the area; the names in it tell roughly where the box is and never go into a report (without_accounts)


def region_line(item):
	"""{"tuner", "how", "old", "new"} of a tuner as a text."""
	return M(REGION_TEXTS[item["how"]], tuner=item["tuner"], old=item["old"], new=item["new"])


def regions(state):
	"""The tuners whose region or provider was converted, is missing from the list or was never chosen."""
	out = []
	for kind, slots in sorted(((state or {}).get("regions") or {}).items()):
		for number, e in sorted(slots.items()):
			item = {"tuner": chr(ord("A") + int(number)), "how": e.get("how", "same"), "old": e.get("other", ""), "new": e.get("current", "")}
			if e.get("missing"):
				out.append((WARN, REGIONS, region_line(dict(item, how="missing", old=e.get("current", "")))))
			elif e.get("by") == "plugin":
				out.append((OK, REGIONS, region_line(item)))
	return out + [(INFO, REGIONS, region_line(x)) for x in (state or {}).get("region_suggestions") or ()]


def satellite_tuners(sections, positions=None, state=None):
	"""A warning when the scan is on ([scan] schedule not off, or contributing) with a scan as source while no tuner has
	a satellite set: every scan then stops at once ("no satellites configured for the tuners"). positions: the orbital
	positions of the tuners (the plugin asks enigma2); None without enigma2 (command line): then the positions the
	plugin saved in state.json ("tuners"), else the last scan tells. The text names what is on: the scan, or only
	"Contribute scans"."""
	sections = sections or {}
	scan = sections.get("scan") or {}
	if str(scan.get("source", "scan")).strip().lower() == "lamedb":  # the box's channel list: no tuner needed
		return []
	scheduled = str(scan.get("schedule", "weekly")).strip().lower() != "off"
	contribute = str((sections.get("plugin") or {}).get("contribute", "")).strip().lower() in ("1", "yes", "true", "on")
	if not (scheduled or contribute):
		return []
	saved = (state or {}).get("tuners")
	if positions is None and isinstance(saved, dict) and isinstance(saved.get("positions"), list):
		positions = saved["positions"]
	if positions is None:
		last = (state or {}).get("scan") or {}
		missing = not last.get("ok") and "no satellites configured" in str(last.get("message", ""))
	else:
		missing = not positions
	if not missing:
		return []
	if not scheduled:
		return [(WARN, "tuners", M(N_("\"%(setting)s\" is on, but no tuner has a satellite set, so every scan stops at once: set "
			"up the tuners in Menu > Setup > Service searching > Tuner configuration"), setting=M(N_("Contribute scans"))))]
	return [(WARN, "tuners", M(N_("the scan is on, but no tuner has a satellite set, so every scan stops at once: set up the "
		"tuners in Menu > Setup > Service searching > Tuner configuration, or choose the source \"No scan: the box's "
		"channel list\"")))]


def ours_on_box(current, kind, target):
	"""The file on the box is a list of this project (uploader.installed_by_us) of all positions or countries: only
	then are the deviation rules checked, as the update does. Against the image's own list they are not, nor against a list of a chosen set of positions or countries ("My positions"): the
	self-test downloads the full list, and the update compares only lists of the same choice (same_selection)."""
	if current is None:
		return False
	entry = uploader.load_json(uploader.SAT_STATE).get(kind)
	if isinstance(entry, dict) and entry.get("selection", "all") != "all":
		return False
	return uploader.installed_by_us(current, entry, target)


def repository(s, source=None, transport=uploader.urllib_transport, current=None):
	"""The upstream repository: reachable, satellites.xml downloadable and usable on this box (a dry run of the checks)."""
	try:
		data = uploader.download_satellites(s, transport, source)
	except uploader.UploadError as e:
		hint = "" if s.get("token") or "without a token" in str(e) else M(N_(" (without a token only a public repository can be read)"))
		return [(FAIL, "repository", M("%(repo)s: %(error)s%(hint)s", repo=uploader.upstream(s), error=uploader.message_of(e), hint=hint))]
	out = [(OK, "repository", M(N_("%(repo)s: satellites.xml downloaded, %(size)d KB"), repo=uploader.upstream(s), size=len(data) // 1024))]
	try:
		info = uploader.validate_satellites(data)
	except uploader.UploadError as e:
		return out + [(FAIL, "repository", M(N_("the download would be refused: %(error)s"), error=uploader.message_of(e)))]
	out.append((OK, "repository", M(N_("the download passes the checks: %(satellites)d satellites, %(transponders)d transponders"),
		satellites=info["satellites"], transponders=info["transponders"])))
	ours = True  # a current file given by the caller (tests) is compared
	if current is None:
		current = _read_bytes(uploader.SATELLITES, uploader.SAT_MAX_BYTES + 1)
		ours = ours_on_box(current, "satellites", uploader.SATELLITES)
	reason = uploader.deviation(info, current) if ours else ""
	if reason:
		out.append((WARN, "repository", M(N_("the download differs a lot from the file on the box: %(reason)s"), reason=reason)))
	return out


def network_repository(s, source=None, transport=uploader.urllib_transport, tuners=None, current=None):
	"""cables.xml and terrestrial.xml as the update would get them, only for the tuners of the box: downloaded, checked
	against SHA256SUMS and by the checks of the box (a dry run). current: kind -> bytes of the file on the box (tests)."""
	out = []
	for kind in uploader.network_kinds(tuners):
		f = uploader.NETWORK_FILES[kind]
		branch, path = uploader.network_source(kind, source)
		try:
			data, _checked = uploader.download_verified(s, transport, branch, path, uploader.NET_MAX_BYTES, required=True)
			info = uploader.validate_network(data, kind)
		except uploader.UploadError as e:
			out.append((FAIL, "repository", M("%(file)s: %(error)s", file=f["file"], error=uploader.message_of(e))))
			continue
		out.append((OK, "repository", M(NETWORK_DOWNLOADED[kind], file=f["file"], networks=info["networks"], transponders=info["transponders"])))
		if current is not None and kind in current:
			now, ours = current[kind], True
		else:
			target = uploader.network_target(kind)
			now = _read_bytes(target, uploader.MERGED_MAX_BYTES + 1)
			ours = ours_on_box(now, kind, target)
		reason = uploader.network_deviation(info, now, kind) if ours else ""
		if reason:
			out.append((WARN, "repository", M(N_("%(file)s: the download differs a lot from the file on the box: %(reason)s"), file=f["file"], reason=reason)))
	return out


def token(s, transport=uploader.urllib_transport):
	ok, lines = uploader.test_connection(s, transport)
	if not ok and not s["token"] and [getattr(text, "field", None) for _state, text in lines] == ["token"]:
		lines = [(uploader.WARN, lines[0][1])]  # not connected (yet): nothing is sent, but the lists work
	out = [(WARN if state == uploader.WARN else OK if state else FAIL if state is False else INFO, "account",
		text if hasattr(text, "template") else data(text)) for state, text in lines]
	return out or [(FAIL if not ok else OK, "account", M(N_("connection test")))]


# --- the checks of the settings: on the TV and on the command line ------------------------------------------------
# The plugin adds them through selftest_facts (with config.OpenWebif of the running enigma2), the command line through
# cli_settings_checks (with enigma2's settings file). Only on the TV: the functions of enigma2 the plugin uses (image:
# component_scan, fe_params, nimmanager, raw_channel, restart, tsid_onid) and what the tuners are set up for (positioner,
# unicable); the command line lists their names from /proc/bus/nim_sockets.

def _plugin_modules():
	try:
		from . import layout, scanlogic
	except ImportError:
		import layout
		import scanlogic
	return layout, scanlogic


def schedules(now, sections, state, sat):
	"""The lines of the two schedules (window and next chance) and of a satellites.xml that is not active yet.
	sat: layout.sat_settings(sections)."""
	layout, scanlogic = _plugin_modules()
	state = state or {}
	out = [(INFO, "schedule", scanlogic.schedule_report(now, layout.N_("satellites.xml update"), sat, state.get("satellites_scheduled", 0)))]
	if layout.plugin_settings(sections)["contribute"]:
		out.append((INFO, "schedule", scanlogic.schedule_report(now, layout.N_("scan"), scanlogic.scan_settings(sections.get("scan")), state.get("scheduled", 0))))
	sat_state = state.get("satellites") or {}
	if sat_state.get("active") is False:  # also after a later failed download
		chance = scanlogic.restart_chance(now, sat)
		when = M(N_("in the next window (%(chance)s)"), chance=scanlogic.chance_text(chance, day=True)) if chance else M(
			N_("as soon as the receiver allows it"))
		out.append((WARN, "schedule", M(N_("a new satellites.xml is installed but not active yet: the GUI restarts "
			"in standby %(when)s, or restart it yourself"), when=when)))
	return out


def security(s, auth):
	"""With a token on the box: whether OpenWebif asks for a password (auth). Without one anyone on the network can
	control the receiver through OpenWebif (also answer the question on the TV); the token can then be misused."""
	if not (s or {}).get("token"):
		return []
	if auth:
		return [(OK, "security", M(N_("OpenWebif asks for a password")))]
	return [(WARN, "security", M(N_("OpenWebif has no password while an access token is set: anyone on "
		"your network can control this receiver, change its settings and answer its questions on the TV; switch on "
		"authentication in OpenWebif (Settings, Enable HTTP Authentication) and set a root password (passwd)")))]


def clock(now):
	text = uploader.clock_text(now)
	return [(FAIL, "clock", text if hasattr(text, "template") else data(text))] if text else []


def openwebif_auth_from_settings(path=None):
	"""config.OpenWebif.auth from enigma2's settings file (the command line has no running enigma2). The file holds
	only values that differ from the default, and OpenWebif's default is no login: missing means no password."""
	try:
		with open(path or ENIGMA_SETTINGS, encoding="utf-8", errors="replace") as f:
			for line in f:
				name, sep, value = line.strip().partition("=")
				if sep and name == "config.OpenWebif.auth":
					return value.strip().lower() in ("true", "yes", "1", "on")
	except OSError:
		pass
	return False


def cli_tuners():
	"""The tuners by name, without enigma2 (uploader.tuner_names)."""
	names = uploader.tuner_names()
	if not names:
		return [(WARN, "tuners", M(N_("no tuners found")))]
	return [(INFO, "tuners", data("%s (%s)" % (name, kind) if kind else name)) for name, kind in names]


def cli_settings_checks(s, sections, state, now=None):
	"""The lines that the plugin adds on the TV (selftest_facts), for the command line: the tuners, the schedules, the
	clock, the regions of the tuners and the security of OpenWebif. Every part catches its own errors."""
	now = time.time() if now is None else now
	out = cli_tuners()
	try:
		layout, _scanlogic = _plugin_modules()
		sections, _unused = layout.fill_in(sections)
		out += schedules(now, sections, state, layout.sat_settings(sections))
	except Exception as e:  # a self-test must never crash
		out.append((WARN, "schedule", data("%s: %s" % (type(e).__name__, e))))
	out += clock(now)
	try:
		out += regions(state)
	except Exception as e:
		out.append((WARN, "tuners", data("%s: %s" % (type(e).__name__, e))))
	try:
		out += security(s, openwebif_auth_from_settings())
	except Exception as e:
		out.append((WARN, "security", data("%s: %s" % (type(e).__name__, e))))
	return out


TV_ONLY_NOTE = ("the self-test on the TV also checks the functions of enigma2 the plugin uses and how the tuners are set up "
	"(Channel Lists Update > Test and report a problem)")


def run(s, sections=None, state=None, transport=uploader.urllib_transport, extra=(), contribute=False, source=None,
		enigma_info=ENIGMA_INFO, issue=ISSUE, feed_conf=FEED_CONF, space_paths=("/etc/enigma2", "/tmp"), cmdline=CMDLINE,  # NOSONAR - only the free space of /tmp is read
		startup_dirs=STARTUP_DIRS, wget_path=WGET, tuners_from_state=True):
	"""All checks -> list of (status, area, text). Every check catches its own errors, so one failure never hides the rest.
	tuners_from_state: whether the tuners without a satellite are judged by the last scan (no enigma2: the command
	line); the plugin adds that line itself from enigma2 (extra)."""
	results = []

	def guard(fn, area, *args, **kw):
		try:
			results.extend(fn(*args, **kw))
		except Exception as e:  # a self-test must never crash
			results.append((FAIL, area, M("%(kind)s: %(error)s", kind=type(e).__name__, error=str(e))))

	guard(box_info, "box", enigma_info, issue)
	guard(multiboot, "multiboot", cmdline, startup_dirs)
	results.extend(extra)
	if tuners_from_state:
		guard(satellite_tuners, "tuners", sections, None, state)
	guard(satellites_file, "satellites.xml")
	guard(network_files, "cables/terrestrial")
	guard(repository, "repository", s, source, transport)
	guard(network_repository, "repository", s, source, transport)
	if contribute:
		guard(token, "account", s, transport)
	else:
		results.append((INFO, "account", M(N_("contributing scans is off: no account needed"))))
	guard(free_space, "space", space_paths)
	guard(last_runs, "state", state)
	guard(feed, "feed", feed_conf)
	guard(wget, "wget", wget_path)
	return results


def feature_status(value):
	"""Self-test status of an enigma2 function the plugin probed: present OK, missing FAIL, could not tell INFO (the
	scan still works without it, e.g. tsid/onid that some images do not show to Python)."""
	return OK if value else FAIL if value is False else INFO


def format_results(results):
	return "\n".join("%-4s  %s: %s" % (status, area, text) for status, area, text in results)


def counts(results):
	"""-> (OK, warnings, failures) of the results."""
	return tuple(sum(1 for r in results if r[0] == k) for k in (OK, WARN, FAIL))


def summary(results):
	"""'1 OK, 1 warning, 2 failures': English, for the report (the TV shows layout.selftest_summary)."""
	ok, warnings, failures = counts(results)
	return "%d OK, %d warning%s, %d failure%s" % (ok, warnings, "" if warnings == 1 else "s", failures, "" if failures == 1 else "s")


# --- report -------------------------------------------------------------------------------------------------------

ALLOWED_HOSTS = ("github.com", "api.github.com", "raw.githubusercontent.com")
TOKEN_RE = re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|[0-9a-f]{40})\b")
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
IPV6_RE = re.compile(r"\b(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{0,4}\b|\B::(?:[0-9A-Fa-f]{1,4}:?){1,7}\b")
MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b")
URL_HOST_RE = re.compile(r"\b(https?://)([^/\s:]+)")
HOST_RE = re.compile(r"\b(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:local|lan|home|internal|localdomain|fritz\.box|box)\b", re.I)
SERIAL_RE = re.compile(r"(?i)\b(serial(?:\s*number)?|s/?n|chipid|mac(?:\s*address)?)\s*[:=]\s*\S+")


def scrub(text, s=None):
	"""Removes what must not be in a public issue: the token (from the settings and anything that looks like one), IP
	and MAC addresses, host names on the local network and serial numbers. URLs keep only GitHub host names."""
	if s:
		text = uploader.scrub(text, s)
	text = TOKEN_RE.sub("[token]", text)
	text = MAC_RE.sub("[mac]", text)
	text = IPV4_RE.sub("[ip]", text)
	text = IPV6_RE.sub(lambda m: "[ip]" if ":" in m.group(0) and len(m.group(0)) > 4 else m.group(0), text)
	text = SERIAL_RE.sub(lambda m: m.group(1) + ": [removed]", text)
	text = URL_HOST_RE.sub(lambda m: m.group(1) + (m.group(2) if m.group(2).lower() in ALLOWED_HOSTS else "[host]"), text)
	text = HOST_RE.sub("[host]", text)
	return text


def without_accounts(text, results, s=None):
	"""Text without the GitHub accounts of the self-test (the user of the token, the owner of the fork): the report
	goes into a public issue and may be passed on, and needs only whether the fork is the user's own. The regions and
	providers of the tuners (the area REGIONS, and region_names in a saved message) tell where the box is: they are
	written as <region>. The user is
	written as <account>, another owner of the fork as <other account>; the owner of the project itself stays."""
	user, owners = "", set()
	for _status, _area, line in results or ():
		values = getattr(line, "values", None) or {}
		if values.get("user"):
			user = str(values["user"])
		if values.get("fork") and "/" in str(values["fork"]):
			owners.add(str(values["fork"]).split("/", 1)[0])
	if (s or {}).get("fork_owner"):
		owners.add(str(s["fork_owner"]))
	project = uploader.upstream(s or uploader.normalize({})).split("/", 1)[0].lower()
	regions_named = set()
	for _status, area, line in results or ():
		values = getattr(line, "values", None) or {}
		regions_named.update(values.get("regions") or ())
		if area == REGIONS:
			regions_named.update(str(values.get(k) or "") for k in ("old", "new"))
	for name in sorted(regions_named - {""}, key=lambda n: (-len(n), n)):
		text = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(name), "<region>", text)
	names = [(user, "<account>")] if user else []
	names += [(o, "<account>" if o.lower() == user.lower() else "<other account>") for o in sorted(owners)]
	for name, mask in names:
		if name and name.lower() != project:
			text = re.sub(r"(?<![\w.-])%s(?![\w-])" % re.escape(name), mask, text, flags=re.I)
	return text


def report_markdown(results, s=None, description=""):
	"""The report for a GitHub issue, scrubbed (also of the GitHub accounts, without_accounts)."""
	lines = ["## What happened", "", description.strip() or "(describe what you did and what went wrong)", "",
		"## Self-test", "", "```", format_results(results), "```", "", summary(results), ""]
	return without_accounts(scrub("\n".join(lines), s), results, s)


DESCRIBE = "(describe what you did and what went wrong)"
WHAT_HAPPENED_KEEP = 1000  # characters of "what went wrong" kept before the report is shortened


def report_fields(results, s=None, description=""):
	"""The fields of the issue form (FORM_FIELDS -> text), each scrubbed on its own (scrub, without_accounts): image,
	box, plugin version and Python from the results, what happened, and the self-test lines with the summary."""
	first = lambda area: next((str(t) for st, a, t in results if a == area), "")
	py = first("python").split(" ", 1)[0]
	plugin = first("plugin")
	plugin = plugin[len("version "):] if plugin.startswith("version ") else plugin
	fields = {"image": first("image"), "box": first("box"), "plugin-version": plugin, "python": py,
		"what-happened": description.strip() or DESCRIBE, "report": format_results(results) + "\n\n" + summary(results)}
	return dict((k, without_accounts(scrub(v, s), results, s)) for k, v in fields.items())


def _shorten(build, fields, name, note):
	"""fields with fields[name] shortened (with note) to the longest prefix for which build(fields) still fits."""
	text = fields[name]
	low, high = 0, len(text)
	while low < high:
		mid = (low + high + 1) // 2
		if build(dict(fields, **{name: text[:mid] + note})):
			low = mid
		else:
			high = mid - 1
	return dict(fields, **{name: text[:low] + note})


def issue_url(upstream, title, fields, limit=URL_LIMIT):
	"""The new-issue link of the issue form ISSUE_TEMPLATE with the title and its fields filled in (fields: id -> text,
	report_fields; a plain text is the report). A long report is shortened to fit the limit, with a note where the full
	one is (a long "what went wrong" is cut to WHAT_HAPPENED_KEEP first); then, if still needed, what happened and the
	title."""
	if not isinstance(fields, dict):
		fields = {"report": str(fields)}
	base = "https://github.com/%s/issues/new?" % upstream
	note = "\n\n(shortened: copy the full report from the phone page of the plugin, or from %s on the box)" % (uploader.RUN_DIR + "/" + REPORT_NAME)
	order = [k for k in FORM_FIELDS if k in fields] + sorted(k for k in fields if k not in FORM_FIELDS)

	def build(values, t=title):
		return base + urllib.parse.urlencode([("template", ISSUE_TEMPLATE), ("title", t)] + [(k, values[k]) for k in order if values[k]])

	fits = lambda values: len(build(values)) <= limit
	if fits(fields):
		return build(fields)
	if len(fields.get("what-happened", "")) > WHAT_HAPPENED_KEEP:  # the report gets the room first
		fields = dict(fields, **{"what-happened": fields["what-happened"][:WHAT_HAPPENED_KEEP] + "..."})
	for name in ("report", "what-happened"):
		if name in fields:
			fields = _shorten(fits, fields, name, note if name == "report" else "...")
			if fits(fields):
				return build(fields)
	return build(dict((k, "") for k in fields), title[:40])  # only the form and a short title: never a broken link


QR_URL_LIMIT = 500  # characters of the link in the QR code: a dense code can not be read from a TV screen
QR_BODY_CHARS = 300


def qr_body(results, s=None):
	"""A short report for the link in the QR code: the warnings and failures, the summary and where the full report is
	(about QR_BODY_CHARS characters), scrubbed."""
	lines = ["%s %s: %s" % (status, area, text) for status, area, text in results if status in (FAIL, WARN)]
	lines.append(summary(results))
	text = "\n".join(without_accounts(line, results, s)[:120] for line in lines)  # before a name can be cut
	if len(text) > QR_BODY_CHARS:
		text = text[:QR_BODY_CHARS].rsplit("\n", 1)[0] + "\n..."
	return without_accounts(scrub(text + "\n\nFull report: phone page of the plugin (Test and report a problem).", s), results, s)


def qr_issue_url(upstream, title, results, s=None):
	"""The new-issue link for the QR code on the TV when the phone page is not available: the title and the short fields
	only (image, box, versions, qr_body as the report), so the code stays readable."""
	fields = report_fields(results, s)
	fields = dict((k, fields[k][:60]) for k in ("image", "box", "plugin-version", "python"))
	fields["report"] = qr_body(results, s)
	return issue_url(upstream, title[:80], fields, limit=QR_URL_LIMIT)


# --- JSON ---------------------------------------------------------------------------------------------------------

RANK = {INFO: 0, OK: 1, WARN: 2, FAIL: 3}


def worst(statuses):
	"""The worst of the statuses (FAIL > WARN > OK > INFO); OK for none."""
	return max(statuses, key=lambda x: RANK.get(x, 0), default=OK)


def key_template(text):
	"""The English template of a Message with the templates of the Messages among its values filled in (the label of
	a state line: "last upload: %(when)s OK - %(message)s"); the other values stay placeholders. None for plain text."""
	template = getattr(text, "template", None)
	if template is None:
		return None
	values = getattr(text, "values", None) or {}

	def fill(m):
		inner = key_template(values.get(m.group(1)))
		return inner if inner is not None else m.group(0)
	return re.sub(r"%\(([a-z_]+)\)[sd]", fill, template)


def result_key(area, text, clean=None):
	"""A stable name of the kind of a result ("repository: %(file)s: %(error)s"): the area and the English template of
	the text (without the values), else the text, cleaned (clean: the scrubbing of to_json, which also takes out the
	GitHub accounts) before its numbers become #, so no account or host name stays in it. Same problem, same key, on
	every box: dvb-testfarm makes one issue per key."""
	template = key_template(text)
	words = re.sub(r"%\([a-z_]+\)[sd]|%[sd]", "", template or "")
	if re.search(r"[A-Za-z]{2}", words):
		base = template
	else:
		base = (clean or scrub)(str(text))
	return ("%s: %s" % (area, re.sub(r"\d+", "#", base)))[:160]


def to_json(results, s=None, trigger="cli", now=None):
	"""The self-test as a dict for JSON, format JSON_FORMAT version JSON_VERSION (docs/plugin/self-test-json.md):
	every text scrubbed like the report (no token, IP or MAC addresses, host names, serial numbers or GitHub accounts),
	the counts per status, the worst status per area and in all."""
	clean = lambda text: without_accounts(scrub(str(text), s), results, s)
	fields = report_fields(results, s)
	rows = [{"status": st, "area": area, "text": clean(text), "key": result_key(area, text, clean)} for st, area, text in results]
	areas = {}
	for row in rows:
		areas[row["area"]] = worst([areas.get(row["area"], INFO), row["status"]])
	return {
		"format": JSON_FORMAT, "version": JSON_VERSION,
		"created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if now is None else now)),
		"trigger": trigger if trigger in TRIGGERS else "cli",
		"plugin": fields["plugin-version"], "python": fields["python"], "image": fields["image"], "box": fields["box"],
		"status": worst([r["status"] for r in rows if r["status"] != INFO]),
		"counts": dict((k, sum(1 for r in rows if r["status"] == k)) for k in (OK, WARN, FAIL, INFO)),
		"areas": areas,
		"results": rows,
	}


def failures(data):
	"""The FAIL results of a to_json dict: [(key, area, text)], one per key."""
	seen, out = set(), []
	for row in (data or {}).get("results") or ():
		if row.get("status") == FAIL and row.get("key") not in seen:
			seen.add(row.get("key"))
			out.append((row.get("key"), row.get("area"), row.get("text")))
	return out


def report_notice(enabled, data, notified=None):
	"""Whether the plugin shows its notice after an update: only with "Report problems" on (enabled) and a FAIL in the
	self-test (data: to_json), and once per set of failures (notified: the keys of the last notice). -> (show, the keys
	to remember). Without a FAIL the memory is cleared, so the same failure later is shown again; with the setting off
	nothing is shown and the memory stays."""
	keys = sorted(set(k for k, _area, _text in failures(data)))
	if not keys:
		return False, []
	before = sorted(notified) if isinstance(notified, list) else []
	if not enabled:
		return False, before
	return keys != before, keys


def write_json(data, path=None):
	"""The to_json dict in the private folder of the plugin (mode 600, never through a link). -> its path."""
	path = path or os.path.join(uploader.private_dir(), JSON_NAME)
	uploader.write_file(path, json.dumps(data, indent=1, sort_keys=True) + "\n")
	return path


def load_json(path=None):
	"""The last saved self-test (write_json), None when missing or not of this format."""
	path = path or os.path.join(uploader.private_dir(), JSON_NAME)
	try:
		with open(path, encoding="utf-8") as f:
			data = json.load(f)
	except (OSError, ValueError):
		return None
	if not (isinstance(data, dict) and data.get("format") == JSON_FORMAT):
		return None
	return data


def write_report(text, path=None):
	"""The report in the private folder of the plugin (mode 600, never through a link). -> its path."""
	path = path or os.path.join(uploader.private_dir(), REPORT_NAME)
	uploader.write_file(path, text)
	return path
