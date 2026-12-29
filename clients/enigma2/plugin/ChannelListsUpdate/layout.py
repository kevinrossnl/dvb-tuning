"""Settings model of the setup screens and the phone page: no enigma2 here, so it can be tested anywhere.

The plugin has two jobs, and most people only want the first one:
- keep satellites.xml up to date: download the newest file of the community repository and use it (no account, no
  token: the repository is public), on its own schedule (section [satellites]);
- contribute scans (optional, needs a GitHub account): check which transponders the box receives and send them as a
  pull request (sections [upload] and [scan]).

Section [plugin] holds the switch "contribute" and "asked" (the question after installing was asked). When contributing
is off, the scan schedule in [scan] is "off" and the schedule the user chose is kept in [plugin] scan_schedule, so that
the scheduler (which only reads [scan]) never scans or uploads, and switching contributing on again restores it.
"""
import re

try:
	from . import countries, languagepack, scanlogic
	from .i18n import N_, _, country_name, machine_translated, ngettext
except ImportError:  # loaded as a plain module (tests)
	import countries
	import languagepack
	import scanlogic
	from i18n import N_, _, country_name, machine_translated, ngettext
try:  # on its own: from the repository it is not in this folder, and the modules above must not be loaded twice for that
	from . import channel_lists_update as uploader
except ImportError:
	import channel_lists_update as uploader

TRUE = ("1", "yes", "true", "on")
SAT_SCHEDULES = ("off", "weekly", "daily")
SAT_DEFAULTS = {"schedule": "off", "weekday": "6", "time": "04:15", "source": "results:formats/enigma2/satellites.xml",
	"whats_new": "yes", "report_problems": "no", "new_channels": "no", "window": "0", "cables": "yes", "terrestrial": "yes", "atsc": "yes"}
# cables.xml and terrestrial.xml: updated with satellites.xml (same schedule, checks and GUI restart), each only on a box
# with a tuner for it and with its own switch (on by default; not shown without such a tuner). atsc.xml: the same with a
# tuner for ATSC or QAM-B cable, but there are no lists per country of it (COUNTRY_KINDS: those that have them).
NETWORK_KINDS = (("cables", "cable", "cables.xml"), ("terrestrial", "terrestrial", "terrestrial.xml"), ("atsc", "atsc", "atsc.xml"))
COUNTRY_KINDS = NETWORK_KINDS[:2]
# The question about a region that was split (regionchoice.py); the lines of the note are in selftest.REGION_TEXTS.
REGION_QUESTION = N_("Tuner %(tuner)s: %(old)s was split into several regions. Which one do you use?")
REGION_LATER = N_("Do not choose; use %(new)s")
# The description in the plugin browser: one short line (OpenPLi cuts a longer one off); the long text is the help of
# the main screen (HELP key).
PLUGIN_DESCRIPTION = N_("Keep satellites.xml, cables.xml and terrestrial.xml up to date")
ABOUT = N_("Keep satellites.xml, cables.xml and terrestrial.xml up to date; optionally contribute what this receiver finds")
# The setting "window" of [scan] and [satellites]: a job starts only within this many minutes after its time. The
# screens show one choice for both, "Catch up a missed time" (the file keeps two keys).
WINDOW_LABEL = N_("Catch up a missed time")
WINDOW_ALWAYS = N_("Always")
WINDOW_WITHIN = N_("only within %(minutes)d min")
WINDOW_OWN = N_("Own setting (see the settings file)")
FIRST_QUESTION = N_("Welcome! Should this plugin keep your receiver's lists up to date?\n\n"
	"This is the list of satellites and frequencies the channel search uses (satellites.xml).\n"
	"• Once a week while the receiver is in standby. The TV stays off.\n"
	"• Your channels and favourites stay as they are.\n"
	"• You can always go back to the list that came with your box.")
SETTINGS_BROKEN = N_("The settings could not be read. The plugin now uses its default settings.\n\nThe old file was kept: %(file)s")
FIRST_YES = N_("Yes, keep up to date")
FIRST_NO = N_("No, not now")
# Shown on the TV and on the web page while no client ID of the GitHub OAuth App is set.
SIGNIN_UNAVAILABLE = N_("Sign in with GitHub is not available yet. Use an access token instead: a fine-grained token "
	"for your fork only (see the user guide).")

# The setup screens: (key, title). The main screen opens the first four with OK; the others open from a line of a
# screen ("When and what" and the rest from Contribute scans, the consent when contributing is switched on).
SCREENS = (
	("satellites", N_("Update lists")),
	("contribute", N_("Contribute scans")),
	("test", N_("Test and report a problem")),
	("advanced", N_("Advanced")),
	("scan", N_("When and what")),  # not just "Scan": enigma2 translates that word in titles
	("satlist", N_("Satellites to scan")),
	("share", N_("Share cable and terrestrial")),
	("consent", N_("Contribute scans - step 1 of 2")),
	("token", N_("Access token")),
	("dishes", N_("Dish size")),
	("dishlayout", N_("Satellites per dish")),
	("lists", N_("Which lists")),
	("countries_cables", N_("Which lists")),
	("countries_terrestrial", N_("Which lists")),
)
MAIN_SCREENS = ("satellites", "contribute", "test", "advanced")
# At most this many lines on the screens for everyone (Advanced is for the few who need it): what fits without scrolling.
MAX_ROWS = 8


def first_question(satellites=True):
	"""satellites: False on a receiver with only a cable or terrestrial tuner in use: without the line about the satellites,
	which is the same line in every language."""
	text = _(FIRST_QUESTION)
	return text if satellites else "\n".join(line for line in text.split("\n") if "satellites.xml" not in line)


def uses_satellites(satellites, tuners):
	"""False when no satellite is set in a tuner and there is a cable or terrestrial tuner; True as well when nothing is set up yet."""
	return bool(satellites) or not any(delivery in tuners for _kind, delivery, _name in NETWORK_KINDS)


def first_answers():
	"""The two answers of the first question, Yes first (the default)."""
	return [(_(FIRST_YES), True), (_(FIRST_NO), False)]


def language_pack_answers():
	"""The two answers of the question about the language pack (languagepack.OFFER), Yes first (the default)."""
	return [(_(languagepack.LABEL), True), (_(FIRST_NO), False)]


CHECK_PROGRESS = N_("Checking %(position)s: %(done)d of %(total)d transponders, %(found)d received.")
FULL_PROGRESS = N_("Full scan of %(position)s: %(services)d channels found so far.")
TIME_LEFT = N_("At most %(minutes)d min left.")
CLOSING_STOPS = N_("Closing this screen stops the scan.")


def _percent(part, whole):
	return max(0, min(100, int(part * 100 / whole))) if whole > 0 else 0


def check_progress(position, before, done, total, rest, found, seconds_each, seconds_more=0):
	"""The progress of the transponder check on the TV. before: transponders of the positions checked already,
	done/total: of this position, rest: of the positions still to come, found: received on this position,
	seconds_each: the most one transponder can take, seconds_more: on top of that (frequencies that can be tuned twice).
	-> (text, percent over all positions)."""
	left = max(0, total - done + rest) * seconds_each + seconds_more
	text = _(CHECK_PROGRESS) % {"position": position, "done": done, "total": total, "found": found}
	text += "\n" + _(TIME_LEFT) % {"minutes": (left + 59) // 60} + " " + _(CLOSING_STOPS)
	return text, _percent(before + done, before + total + rest)


def full_scan_progress(position, index, count, position_percent, services):
	"""The progress of the full scan: position index (0-based) of count, position_percent of eComponentScan.
	-> (text, percent over all positions)."""
	text = _(FULL_PROGRESS) % {"position": position, "services": services} + "\n" + _(CLOSING_STOPS)
	return text, _percent(index * 100 + max(0, min(100, position_percent)), count * 100)


MACHINE_TRANSLATION = N_("These texts are a machine translation; improvements are welcome on GitHub.")


def translation_note():
	"""The note that the texts are a machine translation, in the language itself; '' in English and Dutch."""
	return _(MACHINE_TRANSLATION) if machine_translated() else ""


def screen_title(key):
	"""The translated title of a setup screen."""
	return _(dict(SCREENS)[key])


def to_bool(value):
	return str(value).strip().lower() in TRUE


# --- [plugin] ---------------------------------------------------------------------------------------------------

def plugin_settings(sections):
	"""-> {"contribute": bool, "asked": bool, "scan_schedule": str or None}"""
	p = dict((sections or {}).get("plugin") or {})
	contribute = to_bool(p.get("contribute", "no"))  # only when switched on: never derived from a token or a name
	chosen = str(p.get("scan_schedule", "")).strip().lower()
	return {"contribute": contribute, "asked": to_bool(p.get("asked", "no")),
		"scan_schedule": chosen if chosen in scanlogic.SCHEDULES else None}


# --- [satellites] -----------------------------------------------------------------------------------------------

def sat_settings(sections):
	"""-> typed settings of the satellites.xml update ([satellites]): schedule (off/weekly/daily), weekday, time,
	source, ..."""
	sections = sections or {}
	raw = dict(SAT_DEFAULTS)
	raw.update({k: str(v) for k, v in (sections.get("satellites") or {}).items()})
	schedule = raw["schedule"].strip().lower()
	source = raw["source"].strip()
	return {
		"schedule": schedule if schedule in SAT_SCHEDULES else "off",
		"weekday": scanlogic.int_in(raw["weekday"], 0, 6, 6),
		"time": scanlogic.parse_time(raw["time"]),
		"source": source if re.fullmatch(r"[A-Za-z0-9._/-]+:[A-Za-z0-9._/-]+", source) and ".." not in source else SAT_DEFAULTS["source"],
		"whats_new": to_bool(raw.get("whats_new", "yes")),
		"report_problems": to_bool(raw.get("report_problems", "no")),
		"new_channels": to_bool(raw.get("new_channels", "no")),
		"window": scanlogic.int_in(raw.get("window", "0"), 0, scanlogic.WINDOW_MAX, 0),
		"cables": to_bool(raw.get("cables", "yes")),
		"terrestrial": to_bool(raw.get("terrestrial", "yes")),
		"atsc": to_bool(raw.get("atsc", "yes")),
	}


def sat_section(s):
	return {"schedule": s["schedule"], "weekday": str(s["weekday"]), "time": "%02d:%02d" % tuple(s["time"]), "source": s["source"],
		"whats_new": "yes" if s.get("whats_new", True) else "no",
		"report_problems": "yes" if s.get("report_problems", False) else "no",
		"new_channels": "yes" if s.get("new_channels", False) else "no", "window": str(s.get("window", 0)),
		"cables": "yes" if s.get("cables", True) else "no", "terrestrial": "yes" if s.get("terrestrial", True) else "no",
		"atsc": "yes" if s.get("atsc", True) else "no"}


def network_file(kind):
	"""cables -> cables.xml, terrestrial -> terrestrial.xml (satellites -> satellites.xml)."""
	return dict((k, f) for k, _d, f in NETWORK_KINDS).get(kind, "satellites.xml")


def tuner_for(kind):
	"""The delivery system of the tuner a network file is for: cables -> cable, terrestrial -> terrestrial."""
	return dict((k, d) for k, d, _f in NETWORK_KINDS)[kind]


def network_kinds(sat, tuners):
	"""The network files to update with satellites.xml: a tuner for it and its switch on. sat: sat_settings()."""
	return [kind for kind, delivery, _file in NETWORK_KINDS if delivery in (tuners or ()) and sat.get(kind, True)]


def sat_is_due(now, sat, last_run):
	return scanlogic.is_due(now, sat, last_run)


# --- filling in and saving ---------------------------------------------------------------------------------------

def apply_contribute(sections, contribute, scan_schedule=None):
	"""Sections with the switch applied. scan_schedule: the schedule chosen on the Scan screen (None = keep)."""
	out = {k: dict(v) for k, v in (sections or {}).items()}
	plugin = out.setdefault("plugin", {})
	scan = out.setdefault("scan", {})
	if scan_schedule is None:
		scan_schedule = plugin.get("scan_schedule") or scan.get("schedule") or scanlogic.SCAN_DEFAULTS["schedule"]
		if scan_schedule == "off" and plugin.get("scan_schedule"):
			scan_schedule = plugin["scan_schedule"]
	plugin["contribute"] = "yes" if contribute else "no"
	if contribute:
		scan["schedule"] = scan_schedule
		plugin.pop("scan_schedule", None)
	else:
		scan["schedule"] = "off"
		plugin["scan_schedule"] = scan_schedule
	return out


def displayed_scan_schedule(sections):
	"""The scan schedule to show on the Scan screen (the chosen one, also while contributing is off)."""
	p = plugin_settings(sections)
	if not p["contribute"] and p["scan_schedule"]:
		return p["scan_schedule"]
	return scanlogic.scan_settings((sections or {}).get("scan"))["schedule"]


def fill_in(sections, spread=None):
	"""Fills in what a new installation has not chosen yet.
	-> (sections, changed). spread: {"scan": (weekday, (h, m)), "satellites": ...}, the moments of this box
	(scanlogic.box_moment): a new installation gets them instead of the same Sunday 04:15 / 03:30 for every box; a day
	and time already in the settings are never changed. Contributing is off until it is switched on."""
	sections = {k: dict(v) for k, v in (sections or {}).items()}
	before = repr(sorted((k, sorted(v.items())) for k, v in sections.items()))
	plugin = sections.setdefault("plugin", {})
	if "satellites" not in sections:
		sat = sat_settings(sections)
		if spread and spread.get("satellites"):
			sat["weekday"], sat["time"] = spread["satellites"]
		sections["satellites"] = sat_section(sat)
	if not str(plugin.get("contribute", "")).strip():
		plugin["contribute"] = "no"
	plugin.setdefault("asked", "no")
	contribute = to_bool(plugin["contribute"])
	scan = sections.get("scan") or {}
	if not contribute and (scan.get("schedule", scanlogic.SCAN_DEFAULTS["schedule"]) != "off" or "scan" not in sections):
		sections = apply_contribute(sections, False)
	scan = sections.setdefault("scan", {})
	if spread and spread.get("scan") and "time" not in scan:  # never chosen: the moment of this box
		scan["weekday"], scan["time"] = str(spread["scan"][0]), "%02d:%02d" % tuple(spread["scan"][1])
	after = repr(sorted((k, sorted(v.items())) for k, v in sections.items()))
	return sections, before != after


# --- the question after installing ------------------------------------------------------------------------------

def should_ask(sections, in_standby, recording):
	"""Ask once, only while someone uses the box (not in standby, not during a recording)."""
	return not plugin_settings(sections)["asked"] and not in_standby and not recording


def answer_first_question(sections, yes):
	"""yes: update satellites.xml weekly (on the day and time of this box, see fill_in); no: off. Either way the
	question is not asked again."""
	out = {k: dict(v) for k, v in (sections or {}).items()}
	sat = sat_settings(out)
	sat["schedule"] = "weekly" if yes else "off"
	out["satellites"] = sat_section(sat)
	out.setdefault("plugin", {})["asked"] = "yes"
	return out


# --- what each screen shows -------------------------------------------------------------------------------------
#
# Short labels; what a line means is its description (descriptions()), shown under the list for the line the cursor is
# on, like enigma2's own setup screens. Kinds: "header" (a group heading), "info" (a line to read), both skipped by the
# cursor; "field" (a setting), "action" (OK does something) and "open" (OK opens a screen).

SKIP = ("header", "info")
SIGNED_IN_UNKNOWN = N_("Access token set")
# Linking the receiver to GitHub: sign in (device flow: code and QR code) or paste an access token; one of the two.
LINK_MISSING = N_("Not linked to GitHub yet: sign in with GitHub, or paste an access token.")
SIGNIN_LABEL = N_("Sign in with GitHub via code/QR")
SIGNIN_HINT = N_("Only for public repositories: GitHub gives the sign-in write access to your public repositories.")
TOKEN_LABEL = N_("Or paste an access token")
TOKEN_HINT = N_("Classic token: scope public_repo (repo for a private repository), plus workflow to update your fork "
	"automatically. Or a fine-grained token for your fork only: Contents and Pull requests read and write.")
# Help texts of the advanced repository fields (TV and phone page); the upload mode (pr/direct) is never shown as jargon.
MODE_HINT = N_("Contributions go as a pull request from your fork.")
FORK_OWNER_HINT = N_("Filled in automatically after linking; only needed when your fork is under another account.")
PR_BASE_HINT = N_("The branch of the community repository that receives your pull requests; leave it as it is.")
BRANCH_HINT = N_("The branch that is written to directly; only for repository maintainers.")
LINKED_SIGNIN = N_("Linked as %(login)s via sign-in")
LINKED_TOKEN = N_("Linked as %(login)s via access token")
LINKED_UNKNOWN_SIGNIN = N_("Linked via sign-in")


def masked(text):
	"""A token as the TV shows it: one dot per character (the space enigma2 adds behind a selected text stays)."""
	return "".join("\u00a0" if c == "\u00a0" else "\u2022" for c in str(text or ""))


def linked_text(token, login):
	"""How the receiver is linked to GitHub, translated: "Linked as <login> via sign-in" (or via access token)."""
	signin = uploader.signed_in_token(token)
	if login:
		return _(LINKED_SIGNIN if signin else LINKED_TOKEN) % {"login": login}
	return _(LINKED_UNKNOWN_SIGNIN if signin else SIGNED_IN_UNKNOWN)


# --- what the screens show by default ---------------------------------------------------------------------------

def shown_positions(saved, available):
	"""The satellites ticked under "Satellites to scan": the saved choice, else every satellite of the tuner setup,
	which is what a scan then uses (none saved, or none of the saved ones is set up any more)."""
	return [p for p in saved if p in available] or list(available)


def saved_positions(ticked, available):
	"""What is saved for the ticked satellites: nothing (= all of the tuner setup, also satellites added to it later)
	when all or none are ticked, else the ticked ones in the order of the tuner setup."""
	chosen = [p for p in available if p in ticked]
	return [] if len(chosen) in (0, len(available)) else chosen


def shown_name(saved, model):
	"""The receiver name on the screens: the saved one, else the box model (what an upload uses without a name)."""
	return saved or model


def saved_name(entered, saved, model):
	"""The receiver name to save: empty while it is the box model and no name was saved, so that the upload keeps
	making the default unique in the account's folder (two boxes of one model)."""
	entered = str(entered or "").strip()
	return "" if not saved and entered == model else entered


# --- messages ---------------------------------------------------------------------------------------------------

def translated(message):
	"""A message in the language of the box: a Message of the tool or the page (also inside an exception) by its
	template, its values translated too; any other text as it is."""
	if isinstance(message, BaseException):
		first = message.args[0] if message.args else ""
		message = first if hasattr(first, "template") else str(message)
	template = getattr(message, "template", None)
	if template is None:
		return str(message)
	values = {k: translated(v) if hasattr(v, "template") else v for k, v in (message.values or {}).items()}
	return _(template) % values if values else _(template)


def connection_lines(lines):
	"""The lines of the connection test in the language of the box, as one text."""
	out = []
	for state, text in lines:
		text = translated(text)
		if state == "warn":
			out.append(_("Note: %(warning)s.") % {"warning": text})
		else:
			out.append((_("OK: ") if state else _("ERROR: ") if state is False else "") + text)
	return out


def schedule_choices():
	"""The choices of an automatic update or scan, in the order of the screens."""
	return [("off", _("Not automatically")), ("weekly", _("Weekly")), ("daily", _("Daily"))]


def source_choices():
	"""The scan types in plain words."""
	return [("scan", _("Quick: known transponders")), ("full", _("Thorough: full scan")), ("lamedb", _("No scan: the box's channel list"))]


def main_values(v):
	"""The value on the right of the lines of the main screen: {key: text}."""
	sched = v.get("sat_schedule", "off")
	out = {"satellites": _("On · weekly") if sched == "weekly" else _("On · daily") if sched == "daily" else _("Off")}
	out["contribute"] = contribute_value(v)
	return out


def contribute_value(v):
	if not v.get("contribute"):
		return _("Off")
	if not v.get("token_set"):
		return _("On · not linked")
	return _("On · %(login)s") % {"login": v["login"]} if v.get("login") else _("On")


def github_value(v):
	"""The value of the line GitHub: the account, or that the receiver is not linked."""
	if not v.get("token_set"):
		return _("not linked")
	return "%s \u2713" % v["login"] if v.get("login") else _("linked")


def scan_value(v):
	"""The value of the line "When and what": "Weekly · quick"."""
	when = dict(schedule_choices()).get(v.get("scan_schedule", "off"), "")
	what = {"scan": _("quick"), "full": _("thorough"), "lamedb": _("no scan")}.get(v.get("source"), "")
	return "%s · %s" % (when, what) if when and what else when or what


def satlist_value(v):
	total = len(v.get("satellites") or [])
	if not total:  # not "all 0": the settings page says the same
		return _("no satellites configured for the tuners")
	chosen = len(v.get("ticked") or []) or total
	return _("all %(count)d") % {"count": total} if chosen == total else _("%(chosen)d of %(count)d") % {"chosen": chosen, "count": total}


def share_value(v):
	return _("On") if v.get("share_cable") or v.get("share_terrestrial") else _("Off")


def window_value(v):
	"""The shown value of "Catch up a missed time" (both windows of the file): the minutes, or "own" when they differ."""
	sat, scan = int(v.get("sat_window", 0) or 0), int(v.get("window", 0) or 0)
	return str(sat) if sat == scan else "own"


def window_label(minutes):
	return _(WINDOW_ALWAYS) if not minutes else _(WINDOW_WITHIN) % {"minutes": int(minutes)}


def restore_choices(v):
	"""The ways back of the line Restore: [(key, text)] of what exists on this box."""
	out = []
	if v.get("previous_exists"):
		out.append(("sat_previous", _(RESTORE_PREVIOUS)))
	if v.get("ours_exists"):
		out.append(("sat_image", _(USE_IMAGE)))
	if v.get("own_exists"):
		out.append(("sat_own", _(RESTORE_OWN_FILE) % {"file": "satellites.xml"}))
	if v.get("channels_added"):
		out.append(("channels", _(CHANNELS_BACK)))
	for kind, delivery, name in NETWORK_KINDS:
		if delivery not in (v.get("tuners") or ()):
			continue
		if v.get(kind + "_previous_exists"):
			out.append((kind + "_previous", _(RESTORE_PREVIOUS_FILE) % {"file": name}))
		if v.get(kind + "_ours_exists"):
			out.append((kind + "_image", _(USE_IMAGE_FILE) % {"file": name}))
		if v.get(kind + "_own_exists"):
			out.append((kind + "_own", _(RESTORE_OWN_FILE) % {"file": name}))
	return out


def has_share(v):
	return any(d in (v.get("tuners") or ()) for d in ("cable", "terrestrial"))


def rows(screen, v):
	"""The lines of a setup screen as (kind, key, label).
	v: dict with contribute, mode, token_set, login, sat_schedule, scan_schedule, source, previous_exists, ours_exists,
	satellites (list of (position, name)), web (OpenWebif page available), whats_new (summary or ""), whats_new_date,
	tuners. Kinds: "field" (a setting), "action" (OK does something), "open" (OK opens a screen; its value is shown on
	the right, see values_of), "header" (a group heading) and "info" (a line to read), both skipped by the cursor."""
	if screen == "main":
		out = [("open", key, screen_title(key)) for key in MAIN_SCREENS]
		if v.get("language_pack"):  # the language of the box, while its pack is not installed
			out.append(("action", "language_pack", _(languagepack.LABEL)))
		return out
	if screen == "satellites":
		out = [("field", "sat_schedule", _("Automatic update"))]
		if v.get("sat_schedule") == "weekly":
			out.append(("field", "sat_weekday", _("Day")))
		if v.get("sat_schedule", "off") != "off":
			out.append(("field", "sat_time", _("Time")))
		out.append(("open", "lists", screen_title("lists")))
		if v.get("whats_new"):
			date = v.get("whats_new_date") or ""
			out.append(("action", "whats_new", _("What's new (%(date)s)") % {"date": date} if date else _("What's new")))
		if restore_choices(v):
			out.append(("action", "restore", _("Restore")))
		return out
	if screen == "contribute":
		out = [("field", "contribute", _("Contribute scans"))]
		if not v.get("contribute"):
			return out
		out += [("open", "github", "GitHub"), ("field", "name", _("Receiver name")), ("field", "region", _(COUNTRY_LABEL))]
		if v.get("dishes"):
			out.append(("open", "dishes", _(DISHES_LABEL)))
		out.append(("open", "scan", screen_title("scan")))
		if has_share(v):
			out.append(("open", "share", screen_title("share")))
		out.append(("field", "services", _(SERVICES_LABEL)))
		return out
	if screen == "scan":
		out = [("field", "schedule", _("Automatic scan"))]
		if v.get("scan_schedule") == "weekly":
			out.append(("field", "weekday", _("Day")))
		if v.get("scan_schedule", "off") != "off":
			out.append(("field", "time", _("Time")))
		out.append(("field", "source", _("Scan type")))
		if v.get("source") in ("scan", "full"):
			out.append(("open", "satlist", _("Satellites")))
		return out
	if screen == "satlist":
		return [("field", "sat:%d" % pos, name) for pos, name in v.get("satellites") or []]
	if screen == "share":
		return share_rows(v)
	if screen == "consent":
		return [("field", "region", _(COUNTRY_LABEL))] + ([("open", "dishes", _(DISHES_LABEL))] if v.get("dishes") else []) + [
			("field", "name", _("Receiver name")), ("field", "services", _(SERVICES_LABEL))]
	if screen == "dishes":
		return dish_rows(v)
	if screen == "dishlayout":
		return [("field", "pos:%d" % p, scanlogic.format_position(p % 3600)) for p in v.get("dish_positions") or []]
	if screen == "token":
		return [("field", "token", _("Access token"))]
	if screen == "advanced":
		out = [("header", "adv_lists", screen_title("satellites")), ("field", "catch_up", _(WINDOW_LABEL)),
			("field", "sat_whats_new", _("Show what's new after an update")),
			("field", "sat_report", _(REPORT_PROBLEMS_LABEL))]
		if v.get("satellites"):  # only satellites are searched
			out.append(("field", "sat_new_channels", _(NEW_CHANNELS_LABEL)))
		out += [("header", "adv_contribute", screen_title("contribute")),
			("field", "upload", _("Send right after the scan")), ("field", "positioner", _("Also scan behind a positioner")),
			("field", "sync_fork", _(SYNC_FORK_LABEL))]
		if v.get("web"):
			out += [("header", "adv_other", _("Other")), ("action", "phone", _("Set up from your phone"))]
		# What the project and its maintainers set: in sight, but apart, so nobody changes it by accident.
		out += [("info", "gap", ""), ("header", "developers", _(DEVELOPERS_HEADER)), ("field", "upstream", _("Upstream repository")),
			("field", "mode", _("Upload mode"))]
		if v.get("mode", "pr") == "pr":
			out += [("field", "fork_owner", _("Fork owner")), ("field", "pr_base", _("Pull request to branch"))]
		else:
			out.append(("field", "branch", _("Branch")))
		out.append(("field", "sat_source", _("Source (branch:path)")))
		return out
	if screen == "test":
		return [("action", "selftest", _("Self-test")), ("action", "tunetest", _("Tune test")), ("action", "report", _("Report"))]
	if screen == "lists":
		return lists_rows(v)
	if screen.startswith("countries_"):
		return countries_rows(screen[len("countries_"):], v)
	raise ValueError("unknown screen %r" % screen)


CONSENT_TEXT = N_("%(when)s\n• %(what)s\n• and sends the result to the project, as a proposal under your name.\n"
	"Public: your GitHub name, the name and country of the receiver, the dish sizes, the transponders received and their signal.\n"
	"Never: what you watch, recordings, favourites, your IP address.")
# account.json of the first upload (login and account number), and the driver's name of the tuner in the description
CONSENT_ACCOUNT = N_("Also public: the number of your GitHub account and the name of the tuner.")
# What the providers broadcast about the transponders themselves (si.py), in a sentence of its own.
CONSENT_PROVIDERS = N_("Also public: what the providers broadcast about these transponders.")
QUICK_MINUTES = 25  # about, for the 250 transponders of QUICK_POSITIONS positions (measured, December 2026)
QUICK_POSITIONS = 4
QUICK_NEW = N_("It also tries frequencies that providers announce and that are not in the list yet.")
# the same as a point of the list on the consent screen, where every point goes on from the line above
QUICK_NEW_POINT = N_("also tries frequencies that providers announce and that are not in the list yet")
CONSENT_WHEN = {"weekly": N_("Every %(day)s around %(time)s, in standby:"), "daily": N_("Every day around %(time)s, in standby:"),
	"off": N_("Only when you start it:")}
CONSENT_WHAT = {"scan": N_("the receiver checks the known transponders (about %(minutes)d min)"),
	"full": N_("the receiver scans the satellites completely (up to 45 min)"),
	"lamedb": N_("the receiver takes its channel list (no scan)")}


def quick_minutes(v):
	"""About how long the quick scan takes for the satellites it checks (the ticked ones, none: all of the tuner setup), in
	steps of 5 minutes, rounded up. Without satellites the time of QUICK_POSITIONS of them."""
	count = len(v.get("ticked") or v.get("satellites") or ()) or QUICK_POSITIONS
	return -(-count * QUICK_MINUTES // (QUICK_POSITIONS * 5)) * 5


def source_text(v):
	"""The description of the scan type, on the TV and on the phone page."""
	return _(DESCRIPTIONS["source"]) % {"minutes": quick_minutes(v)} + " " + _(QUICK_NEW)


def consent_text(v, weekday, hm):
	"""The text of the consent screen: when and what happens, what becomes public, what never does.
	v: values (scan_schedule, source); weekday: 0-6 (Monday first); hm: (hour, minute) of the scan."""
	schedule = v.get("scan_schedule", "off")
	when = _(CONSENT_WHEN.get(schedule, CONSENT_WHEN["off"])) % {"day": _(scanlogic.WEEKDAYS[int(weekday)]),
		"time": scanlogic.clock_hm(hm)} if schedule in ("weekly", "daily") else _(CONSENT_WHEN["off"])
	source = v.get("source") if v.get("source") in CONSENT_WHAT else "scan"
	what = _(CONSENT_WHAT[source])
	if source == "scan":
		what = what % {"minutes": quick_minutes(v)} + "\n• " + _(QUICK_NEW_POINT)
	lines = (_(CONSENT_TEXT) % {"when": when, "what": what}).split("\n")
	lines[-2] += " " + _(CONSENT_ACCOUNT)
	if source != "lamedb":
		lines[-2] += " " + _(CONSENT_PROVIDERS)
	return "\n".join(lines)


def consent_lines(s, scan, model):
	"""What contributing sends and when, a line per setting with its value, then "Public: ..." and "Never: ..." of the
	consent text: for the question on the TV when contributing is switched on from the phone page.
	s: the upload settings, scan: scanlogic.scan_settings, model: the name of a receiver without one."""
	def line(label, value):
		return "%s: %s" % (label, value)
	when = dict(schedule_choices())[scan["schedule"]]
	if scan["schedule"] != "off":
		day = _(scanlogic.WEEKDAYS[scan["weekday"]]) + " " if scan["schedule"] == "weekly" else ""
		when += ", " + day + scanlogic.clock_hm(scan["time"])
	what = _("full scan, channel list restored afterwards") if scan["source"] == "full" else dict(source_choices())[scan["source"]]
	out = [line(_("Automatic scan"), when), line(_("Scan type"), what)]
	if scan["positioner"]:
		out.append(line(_("Also scan behind a positioner"), _("on")))
	if scan["upload"]:
		out.append(line(_("Send right after the scan"), _("on")))
	if s.get("services"):
		out.append(line(_(SERVICES_LABEL), _("on")))
	out.append(line(_("Receiver name"), shown_name(s.get("name"), model)))
	if countries.valid(s.get("region")):
		out.append(line(_(COUNTRY_LABEL), country_label(s["region"])))
	sizes = dict(dish_choices())
	dishes = ["%s: %s" % (dish_label(key), sizes.get(size, size)) for key, size in sorted(scanlogic.parse_dishes(s.get("dishes", "")).items())]
	if dishes:
		out.append(", ".join(dishes))
	for share, group in (("share_cable", "cable_provider"), ("share_terrestrial", "terrestrial_region")):
		if s.get(share):
			out.append(line(_(SHARE_LABELS[share]), _("on") + (" (%s)" % s[group] if s.get(group) else "")))
	return out + consent_text({"source": scan["source"]}, 0, (0, 0)).split("\n")[-2:]


DEVELOPERS_HEADER = N_("For developers: only change this if you know what you are doing")


def values_of(screen, v):
	"""The value shown on the right of the "open" lines of a screen: {key: text}."""
	if screen == "main":
		return main_values(v)
	if screen == "contribute":
		return {"github": github_value(v), "scan": scan_value(v), "share": share_value(v), "dishes": dishes_value(v)}
	if screen == "consent":
		return {"dishes": dishes_value(v)}
	if screen == "scan":
		return {"satlist": satlist_value(v)}
	if screen == "satellites":
		return {"lists": lists_value(v)}
	if screen == "lists":
		return dict(("countries_" + kind, countries_value(kind, v)) for kind, _d, _f in COUNTRY_KINDS)
	return {}


# Services (channels) and the opt-in for cable and terrestrial data. The services of the uploaded satellite
# transponders go along unless switched off (on the consent screen and on Contribute scans: a satellite scan says nothing
# about where the box is; switching it on later asks first). Cable and terrestrial are offered only on a box with such a tuner, are off by default and ask before they are
# switched on: the provider, region and frequencies tell roughly where the receiver is.
SERVICES_LABEL = N_("Send the channels too")
# "Update my fork automatically" (sync_fork, mode pr, off by default): the plugin brings the fork up to date itself.
# That needs the workflow permission for the token, which could then change workflow files in all of the person's
# repositories; off, the plugin asks once for Sync fork on github.com when the fork is behind.
SYNC_FORK_LABEL = N_("Update my fork automatically")
# One definition; on, linking asks for "workflow" (and switching it on asks to link again)
SYNC_FORK_HINT = N_("On: the plugin keeps your fork up to date itself (with the permission \"workflow\" that linking "
	"asks for). Off: when your fork is behind, the plugin asks you once to press Sync fork on github.com.")
SYNC_FORK_RELINK = N_("Update my fork automatically is on. For it GitHub must give this receiver the permission "
	"\"workflow\": link again now?")
SYNC_FORK_AGAIN = N_("sign in with GitHub again (or give your token the permission \"workflow\"), so that the plugin "
	"may update your fork")
# An upload that failed because the fork is behind and GitHub refused to bring it up to date (uploader.fork_behind)
FORK_BEHIND = N_("Not sent: your fork is behind. The project changed something in its automatic checks. Your copy (fork) "
	"on GitHub must therefore be updated once. The receiver may not do that itself now.")
FORK_SELF = N_("Do it myself")
FORK_AUTO = N_("Automatically from now on")
FORK_LATER = N_("Later")
FORK_SELF_TEXT = N_("Open your fork on GitHub (scan the code):\n%(url)s\nPress \"Sync fork\" there.\nThen press OK: Try again.")
TRY_AGAIN = N_("Try again")
FORK_TOKEN = N_("Your access token may not update your fork: it lacks the permission \"workflow\" (classic token: tick "
	"workflow; fine-grained token: Workflows, read and write). Make a token with it on github.com and send it via your phone.")
FORK_STATUS = N_("your fork on GitHub is behind; press \"Sync fork\" there")
FORK_PHONE = N_("Open your fork on GitHub")
FORK_NEW_TOKEN = N_("New access token (with the permission \"workflow\")")
FORK_PHONE_HOW = N_("Press \"Sync fork\" there. The receiver sends the scan again at the next scheduled scan, or at once "
	"with Send now on the TV. To have this done automatically: switch on \"Update my fork automatically\" under "
	"Advanced and link again.")


def fork_choices():
	"""The choices of the question on the TV: [(key, label)]; "later" keeps the scan for the next try."""
	return [("self", _(FORK_SELF)), ("auto", _(FORK_AUTO)), ("later", _(FORK_LATER))]


def fork_auto_route(token, signin):
	"""How "Automatically from now on" gets a token that may update the fork: "signin" (link again with the code:
	the receiver was linked that way, or not at all, and signing in is possible) or "token" (a token made by hand:
	say which permission it lacks, a new one comes via the phone). signin: whether Sign in with GitHub is possible."""
	by_hand = bool(token) and not uploader.signed_in_token(token)
	return "signin" if signin and not by_hand else "token"


def fork_self_text(url):
	"""The text next to the QR code of the fork."""
	return _(FORK_SELF_TEXT) % {"url": url}


SHARE_HEADER = N_("Cable and terrestrial (opt-in)")
SHARE_LABELS = {"share_cable": N_("Share cable transponders and channels"),
	"share_terrestrial": N_("Share terrestrial transponders and channels")}
GROUP_LABELS = {"cable_provider": N_("Cable provider"), "terrestrial_region": N_("Terrestrial region or provider")}
SHARE_HINT = N_("Off by default. Provider and region show roughly where you live and become public; no town is sent.")
GROUP_HINT = N_("empty = the most common provider of the channels; region level at most, no town")
SERVICES_HINT = N_("Also send the channels (names and IDs) of the uploaded transponders; nothing of the box itself.")
# The full scan tunes satellites only (the description of the opt-in line when it is on with that scan type).
SHARE_SOURCE_NOTE = N_("Nothing of cable or terrestrial is sent with this scan type: the full scan only scans satellites.")
SHARE_QUESTION, SHARE_WARNING = uploader.SHARE_QUESTION, uploader.SHARE_WARNING  # the command line asks with the same words
SHARE_AGREE = N_("I understand this and want to share it")  # the tick on the phone page


def share_rows(v):
	"""The opt-in lines of the contribute screen: only for the delivery systems the tuners of the box receive."""
	out = []
	for delivery, share, group in (("cable", "share_cable", "cable_provider"), ("terrestrial", "share_terrestrial", "terrestrial_region")):
		if delivery not in (v.get("tuners") or ()):
			continue
		out.append(("field", share, _(SHARE_LABELS[share])))
		if v.get(share):
			out.append(("field", group, _(GROUP_LABELS[group])))
	return out


def only_satellite_for(s):
	"""only_satellite as the screens save it: off exactly when cable or terrestrial data is shared (the opt-in on the
	screen is the explicit choice; the settings file and the command line need both)."""
	return {"only_satellite": not (s.get("share_cable") or s.get("share_terrestrial"))}


# The country of the receiver: a list of every ISO 3166-1 country (countries.py), never free text.
COUNTRY_LABEL = N_("Country")
# The size of every dish (scanlogic.DISH_SIZES): asked when contributing is switched on and on the Contribute scans
# screen; "Don't know" is a valid choice, no choice stops the upload (channel_lists_update.py settings_problem).
DISH_LABEL = N_("Dish %(positions)s")
MOTOR_DISH_LABEL = N_("Motor dish %(positions)s")
DISH_CHOOSE = N_("Choose")
DISH_LARGER = N_("more than 120 cm")
DISH_UNKNOWN = N_("Don't know")
DISH_HINT = N_("Required: the size of this dish (\"Don't know\" is fine). It goes with your scans, so that the signal "
	"values of receivers can be compared.")
DISH_MISSING = N_("Choose the size of every dish: scans are only uploaded once it is chosen.")


def dish_choices():
	"""The choices of the dish size: not chosen yet first, then the sizes and "Don't know"."""
	sizes = [(size, size.replace("-", "\u2013") + " cm") for size in scanlogic.DISH_SIZES if size not in (">120", "unknown")]
	return [("", _(DISH_CHOOSE))] + sizes + [(">120", _(DISH_LARGER)), ("unknown", _(DISH_UNKNOWN))]


def dish_label(key):
	"""The line of one dish: its positions (the first and the last of more than two), a motor named as such."""
	positions, motor = scanlogic.dish_positions(key)
	shown = [scanlogic.format_position(p % 3600) for p in positions]
	text = ", ".join(shown) if len(shown) <= 2 else "%s\u2013%s (%d)" % (shown[0], shown[-1], len(shown))
	return _(MOTOR_DISH_LABEL if motor else DISH_LABEL) % {"positions": text}


DISHES_LABEL = N_("Dishes")
DISH_NUMBER = N_("Dish %(number)d")
DISH_COUNT = N_("%(count)d dishes")
DISHLAYOUT_LABEL = N_("Which dish each satellite is on")
DISHES_HINT = N_("The size of every dish. Required; \"Don't know\" is fine.")
DISHLAYOUT_HINT = N_("Satellites with the same number are on the same dish. Change it when the receiver guessed wrong.")


def dish_rows(v):
	rows = [("field", "dish:" + key, dish_label(key)) for key in v.get("dishes") or []]
	if len(v.get("dish_positions") or ()) > 1:  # one satellite: nothing to lay out
		rows.append(("open", "dishlayout", _(DISHLAYOUT_LABEL)))
	return rows


def dish_number_choices(count):
	"""The choices of "which dish": Dish 1 ... Dish count (as many dishes as satellites at most)."""
	return [(str(n), _(DISH_NUMBER) % {"number": n}) for n in range(1, max(1, count) + 1)]


def dishes_value(v):
	"""The value of the line Dishes: "Choose" while a dish has no size, else the size of the one dish or the number."""
	keys, sizes = v.get("dishes") or [], v.get("dish_sizes") or {}
	if not keys:
		return ""
	if any(not sizes.get(k) for k in keys):
		return _(DISH_CHOOSE)
	if len(keys) == 1:
		return dict(dish_choices()).get(sizes[keys[0]], "")
	return _(DISH_COUNT) % {"count": len(keys)}
CHOOSE_COUNTRY = N_("(choose a country)")
COUNTRY_MISSING = N_("Choose the country of the receiver: scans are only uploaded once it is chosen.")


def country_choices():
	"""[(code, shown name)] for the list: first "(choose a country)" (empty), then every country as "Name (CODE)",
	translated where possible and sorted by that name."""
	return [("", _(CHOOSE_COUNTRY))] + countries.choices(country_name)


RESTORE_PREVIOUS = N_("Restore the previous satellites.xml")
USE_IMAGE = N_("Use the list that came with the box again")
ALSO_UPDATE = N_("Also update %(file)s")
RESTORE_PREVIOUS_FILE = N_("Restore the previous %(file)s")
USE_IMAGE_FILE = N_("Use the %(file)s that came with the box again")
# The user's own file of before the first update (kept once as <file>.own)
RESTORE_OWN_FILE = N_("Put your own %(file)s back")
RESTORE_OWN_QUESTION = N_("Put your own %(file)s back (the one of before the first update)?")
RESTORED_OWN = N_("Your own %(file)s is back; it is used after a GUI restart")
GITHUB_LINKED_SIGNIN = N_("Linked via sign-in with GitHub. Press OK to link again or to remove the link of this receiver.")
GITHUB_LINKED_TOKEN = N_("Linked with an access token. Press OK to link again or to remove the link of this receiver.")
GITHUB_NOT_LINKED = N_("Not linked yet: press OK to link this receiver to your GitHub account.")
CONTRIBUTE_OFF = N_("Switch on: you first see exactly what happens and what becomes public, then you link your GitHub "
	"account (once).")
CONTRIBUTE_ON = N_("Switching off stops scanning and sending; your link stays saved.")
TOKEN_TV_HINT = N_("The token is never shown, only dots. Type it with the number keys or a USB keyboard; easier: "
	"Token via phone.")
DAY_HINT = N_("The day of the week on which this happens.")
TIME_HINT = N_("It starts around this time, only while the receiver is in standby.")
# The descriptions of the lines (key -> text); a few depend on the values (see descriptions()).
REPORT_PROBLEMS_LABEL = N_("Report problems")
# "Add new channels automatically" ([satellites] new_channels): plugin.NewChannelsJob
NEW_CHANNELS_LABEL = N_("Add new channels automatically")
NEW_CHANNELS_HINT = N_("After an update the receiver searches the new and changed transponders of your satellites in "
	"standby and adds the channels it finds. Your own channels and favourites stay as they are.")
CHANNELS_BACK = N_("Remove the channels that were added automatically")
CHANNELS_BACK_QUESTION = N_("Remove the channels that were added automatically? Those in your favourites or timers stay.")
CHANNELS_BACK_DONE = N_("Channels removed: %(count)d")
DESCRIPTIONS = {
	"sat_report": N_("After every update the plugin runs its self-test. If it finds a failure, the box shows the report once with a QR code, so you can open an issue on GitHub yourself. Nothing is sent by itself."),
	"sat_new_channels": NEW_CHANNELS_HINT,
	"main:satellites": N_("Keeps the satellite list (and the cable or terrestrial list if you have such a tuner) up to date. No account needed."),
	"main:contribute": N_("Help make the list better for everyone: your receiver sends the transponders it receives to the project. Free GitHub account needed."),
	"main:test": N_("Check that everything works, or make a report for an issue."),
	"main:advanced": N_("Settings you hardly ever need."),
	"main:language_pack": languagepack.DESCRIPTION,
	"sat_schedule": N_("In standby the receiver checks for a new list. Then only the box's software restarts; the TV stays off. Choose Not automatically to do everything yourself."),
	"catch_up": N_("When the receiver was busy or switched off at the planned time, the update or scan is caught up later. Choose how long after the time that may still happen."),
	"restore": N_("Go back to the project's previous list, or to the list that came with your box."),
	"sat_weekday": DAY_HINT,
	"sat_time": TIME_HINT,
	"weekday": DAY_HINT,
	"time": TIME_HINT,
	"schedule": N_("The receiver scans by itself around the chosen time, only in standby. Not automatically: only when you press Scan now."),
	"sat_whats_new": N_("After an update in standby the TV shows once, for ten seconds after you switch the receiver on, what changed for your satellites and regions. Nothing changed for you: no note."),
	"sat_source": N_("Where the file comes from in the repository; leave it as it is."),
	"phone": N_("Shows a QR code; fill in the settings on your phone."),
	"name": N_("Public. 2 to 32 characters: lower-case letters, digits and -. No room or personal name."),
	"region": N_("Public. Where the receiver is."),
	"upload": N_("Off: the scan stays on the receiver until you press Send now."),
	"upstream": N_("The community repository (owner/repo); leave it as it is."),
	"mode": MODE_HINT,
	"fork_owner": FORK_OWNER_HINT,
	"pr_base": PR_BASE_HINT,
	"branch": BRANCH_HINT,
	"token": TOKEN_TV_HINT,
	"scan": N_("When the receiver scans and which satellites."),
	"source": N_("Quick: about %(minutes)d minutes, your channel list does not change. Thorough: up to 45 minutes, your channel list is put back afterwards. No scan: sends the channel list of the box."),
	"satlist": N_("Which satellites are scanned."),
	"positioner": N_("Also scans positions that only a positioner reaches; this moves the dish."),
	"sat:": N_("none chosen = all"),
	"dish:": DISH_HINT,
	"dishes": DISHES_HINT,
	"dishlayout": DISHLAYOUT_HINT,
	"pos:": DISHLAYOUT_HINT,
	"services": SERVICES_HINT,
	"sync_fork": SYNC_FORK_HINT,
	"share": SHARE_HINT,
	"share_cable": SHARE_HINT,
	"share_terrestrial": SHARE_HINT,
	"cable_provider": GROUP_HINT,
	"terrestrial_region": GROUP_HINT,
	"sat_cables": N_("Same time and checks as the satellite list."),
	"sat_terrestrial": N_("Same time and checks as the satellite list."),
	"sat_atsc": N_("Same time and checks as the satellite list."),
	"lists": N_("Which satellites and countries the lists hold: smaller lists let an older receiver start faster."),
	"lists_satellites": N_("Positions set in a tuner are always in the list."),
	"countries_cables": N_("A region or provider set in a tuner is always in the list."),
	"countries_terrestrial": N_("A region or provider set in a tuner is always in the list."),
	"mode:": N_("A region or provider set in a tuner is always in the list."),
	"cc:": N_("A region or provider set in a tuner is always in the list."),
	"lists_search": N_("Short is enough for most receivers; extended adds every brute-force search list."),
	"all_lists": N_("Installs the full lists once, to set up a new tuner, region or provider; the next update takes your choice again."),
}


def descriptions(screen, v):
	"""The translated description of every line of a screen: {key: text} (lines without one are missing)."""
	out = {}
	for kind, key, _label in rows(screen, v):
		text = DESCRIPTIONS.get("%s:%s" % (screen, key)) if screen == "main" else DESCRIPTIONS.get(
			"sat:" if key.startswith("sat:") else "dish:" if key.startswith("dish:") else "pos:" if key.startswith("pos:")
			else "mode:" if key.startswith("mode:") else "cc:" if key.startswith("cc:") else key)
		if screen == "main":
			out[key] = _(text)
		elif key == "whats_new" and v.get("whats_new"):
			out[key] = v["whats_new"]
		elif key == "contribute":
			out[key] = _(CONTRIBUTE_ON if v.get("contribute") else CONTRIBUTE_OFF)
		elif key == "github":
			out[key] = _(GITHUB_NOT_LINKED if not v.get("token_set") else
				GITHUB_LINKED_SIGNIN if uploader.signed_in_token(v.get("token")) else GITHUB_LINKED_TOKEN)
		elif key == "region" and "region" in v and not countries.valid(v.get("region")):  # a shown country is chosen
			out[key] = _(COUNTRY_MISSING)
		elif key in SHARE_LABELS and v.get(key) and v.get("source") == "full":
			out[key] = _(SHARE_SOURCE_NOTE)  # on, but the scan type sends nothing of cable or terrestrial
		elif key == "source":
			out[key] = source_text(v)
		elif text:
			out[key] = _(text)
	return out


# The screens that show the progress bar of a scan started on the TV: "When and what" has the "Scan now" button,
# Contribute scans opens it.
PROGRESS_SCREENS = ("contribute", "scan")

BUTTONS = {
	"main": {"red": N_("Close"), "green": N_("Open")},
	"satellites": {"red": N_("Cancel"), "green": N_("Save"), "yellow": N_("Update now")},
	"contribute": {"red": N_("Cancel"), "green": N_("Save"), "yellow": N_("Send now"), "blue": N_("Test connection")},
	"scan": {"red": N_("Cancel"), "green": N_("Save"), "yellow": N_("Scan now")},
	"satlist": {"red": N_("Cancel"), "green": N_("Save")},
	"dishes": {"red": N_("Cancel"), "green": N_("Save")},
	"dishlayout": {"red": N_("Cancel"), "green": N_("Save")},
	"share": {"red": N_("Cancel"), "green": N_("Save")},
	"advanced": {"red": N_("Cancel"), "green": N_("Save")},
	"consent": {"red": N_("Cancel"), "green": N_("Agree, continue")},
	"token": {"red": N_("Cancel"), "green": N_("Save")},
	"lists": {"red": N_("Cancel"), "green": N_("Save")},
	"countries_cables": {"red": N_("Cancel"), "green": N_("Save")},
	"countries_terrestrial": {"red": N_("Cancel"), "green": N_("Save")},
	"test": {"red": N_("Close"), "green": N_("Self-test"), "yellow": N_("Tune test"), "blue": N_("Report")},
}


COLORS = ("red", "green", "yellow", "blue")


def used_colors(screen):
	"""The colour buttons a screen can show; the skin only draws these (no empty coloured boxes)."""
	return [c for c in COLORS if c in BUTTONS[screen]]


def first_selectable(kinds):
	"""Index of the first line the cursor may stand on (headings and info lines are skipped); 0 when there is none."""
	return next((i for i, kind in enumerate(kinds) if kind not in SKIP), 0)


def next_selectable(kinds, index, step):
	"""The index the cursor goes to from index with step -1 (up) or +1 (down), skipping headings and info lines and
	wrapping around like enigma2's lists."""
	n = len(kinds)
	if not n or all(kind in SKIP for kind in kinds):
		return index
	i = index
	for _i in range(n):
		i = (i + step) % n
		if kinds[i] not in SKIP:
			return i
	return index


STATUS_LINES = 4
STATUS_WIDTH = 78


def buttons(screen, contribute, changed=False):
	"""The translated texts of the colour buttons of a screen. RED is "Close" while nothing was changed."""
	b = {c: _(text) for c, text in BUTTONS[screen].items()}
	if screen == "contribute" and not contribute:  # off: nothing to send or test (no empty coloured boxes)
		b.pop("yellow")
		b.pop("blue")
	if b.get("red") == _("Cancel") and not changed and screen != "consent":  # the consent: Cancel leaves contributing off
		b["red"] = _("Close")
	return b


# --- report screen ----------------------------------------------------------------------------------------------
#
# The text next to the QR code is a Label of a fixed size; a line that does not fit is cut off by the skin, so the text
# is wrapped and shortened here, with a width in characters that holds for every skin size (all positions and the
# font scale with the skin, see QR_TEXT and qr_text_box).

# The list of the setup screens (the "config" widget) at 1280x720, full HD skins times 1.5. Without its own font the
# list follows the skin: OpenATV's skins draw it at about this size, PLi-HD (OpenPLi) and the ViX skins much smaller
# (about 16 px rows, most of the window empty). The value font is set too: OpenPLi and OpenViX otherwise draw the
# values a fifth smaller than the labels ("secondfont"; OpenATV reads it as valueFont).
LIST_STYLE = {"font": 19, "item_height": 25}
# The boxes of the setup screens at 1280x720 (full HD skins: times 1.5): the list (10 lines), the description of the
# selected line (3 lines of 20 px: the longest descriptions take three lines in some languages) and the status block (6 lines)
# above the colour buttons at 530.
SKIN_BOXES = {"list": 250, "description_y": 266, "description": 84, "status_y": 360, "status": 162}
# The consent screen has its text above the list (intro): its list holds CONSENT_ROWS lines without scrolling (four
# today), the description and the status block move down into the room the other screens use for a longer status.
CONSENT_ROWS = 6
DESCRIPTION_FONT = 20
DESCRIPTION_WIDTH = 880
DESCRIPTION_LINES = 3
# Characters of a description per line: measured on OpenATV (MetrixHD), a Dutch line of 16 px holds about 125
# characters in 880 px; 0.5 font sizes per character leaves room for wider letters.
DESCRIPTION_CHARS = int(DESCRIPTION_WIDTH / (DESCRIPTION_FONT * 0.5))


def skin_boxes(intro=0):
	"""The boxes of a setup screen at 1280x720 (as SKIN_BOXES). intro: the height of a text above the list (the consent
	screen): the list then holds CONSENT_ROWS lines under it ("list" counts from the top, the text included), with the
	description and the status block below it, above the colour buttons at 530."""
	if not intro:
		return dict(SKIN_BOXES)
	gap = SKIN_BOXES["description_y"] - 10 - SKIN_BOXES["list"]
	listed = intro + CONSENT_ROWS * LIST_STYLE["item_height"]
	description_y = 10 + listed + gap
	status_y = description_y + SKIN_BOXES["description"] + gap
	return {"list": listed, "description_y": description_y, "description": SKIN_BOXES["description"], "status_y": status_y,
		"status": 530 - 8 - status_y}


def list_style(factor=1.0):
	"""Skin attributes of the list of the setup screens, scaled like the rest of the screen. -> str"""
	font, height = int(LIST_STYLE["font"] * factor), int(LIST_STYLE["item_height"] * factor)
	return 'font="Regular;%d" secondfont="Regular;%d" itemHeight="%d"' % (font, font, height)


QR_TEXT = {"x": 420, "y": 95, "width": 540, "height": 260, "font": 20}  # at 1280x720; full HD skins: times 1.5
QR_REPORT_TEXT = {"x": 420, "y": 95, "width": 540, "height": 360, "font": 18}  # the report: no status lines below
CHAR_WIDTH = 0.6  # average width of a character of the proportional skin font, in font sizes (generous)
LINE_HEIGHT = 1.3  # height of a line, in font sizes


def qr_text_box(report=False, factor=1.0):
	"""Position, size and font of the text next to the QR code, scaled for the skin. -> dict"""
	box = QR_REPORT_TEXT if report else QR_TEXT
	return {k: int(v * factor) for k, v in box.items()}


def text_capacity(box):
	"""(characters per line, lines) that fit in a text box of qr_text_box()."""
	return max(10, int(box["width"] / (box["font"] * CHAR_WIDTH))), max(1, int(box["height"] / (box["font"] * LINE_HEIGHT)))


def fit_text(text, chars, lines):
	"""Wraps every line of text at chars characters (long words are broken, nothing goes past the right edge) and keeps
	at most lines lines; when something is left out, the last line is "..."."""
	import textwrap
	out = []
	for line in str(text).split("\n"):
		out.extend(textwrap.wrap(line, chars, break_long_words=True, break_on_hyphens=False) or [""])
	if len(out) > lines:
		out = out[:lines - 1] + ["..."]
	return "\n".join(out)


def report_preview(markdown):
	"""What the report screen shows of the report: the self-test part without the Markdown marks (the part "What
	happened" only holds the placeholder on the box), the summary first, then failures, warnings and the rest, so that
	what matters is still there when the end is cut off."""
	lines = str(markdown).split("\n")
	if "## Self-test" in lines:
		lines = lines[lines.index("## Self-test") + 1:]
	lines = [l for l in lines if l.strip() and l.strip() != "```" and not l.startswith("## ")]
	summary = [l for l in lines if re.match(r"^\d+ OK, \d+ warnings?, \d+ failures?$", l)]
	rest = [l for l in lines if l not in summary]
	rank = lambda l: 0 if l.startswith("FAIL") else 1 if l.startswith("WARN") else 2
	return "\n".join(summary + sorted(rest, key=rank))


def report_text(intro, markdown, factor=1.0):
	"""The whole text of the report screen, wrapped and shortened so that it fits the box on every skin."""
	chars, lines = text_capacity(qr_text_box(True, factor))
	return fit_text(intro + "\n\n" + report_preview(markdown), chars, lines)


# --- status lines -----------------------------------------------------------------------------------------------
#
# Built from the fields of state.json (counts, times, outcome), not by shortening the English messages of the tool:
# that left half sentences, and these lines can be translated. One date format everywhere: "13-12 15:22".

def when_text(stamp, end=None):
	"""'13-12 15:22', or '13-12 11:05–12:00' with an end time."""
	text = scanlogic.clock_date(stamp) + " " + scanlogic.clock_time(stamp)
	if end:
		text += "–" + scanlogic.clock_time(end)
	return text


def date_text(stamp):
	"""'13-12'"""
	return scanlogic.clock_date(stamp)


def file_text(entry):
	"""Which satellites.xml an entry of the state describes, in words. entry: {"kind": "community"|"image"|"own",
	"satellites", "time"}."""
	kind = (entry or {}).get("kind")
	if kind == "community" and entry.get("satellites"):
		when = list_date(entry.get("created")) or when_text(entry.get("time"))
		return _("community satellites.xml, %(count)d satellites (%(when)s)") % {"count": entry["satellites"], "when": when}
	if kind == "community":
		return _("community satellites.xml")
	if kind == "own":
		return _("own satellites.xml in /etc/enigma2")
	return _("the satellites.xml that came with the box")


def list_date(created):
	"""'13-12' for the date of a list ("File created on", state "created": "2026-12-13"), '' when unknown (the
	date of the list, not the moment it was installed or restored)."""
	return scanlogic.clock_day(created)


def installed_entry(sat, ours_exists):
	"""The file the last installation or restore put in place (what the state says), as an entry for file_text."""
	if not ours_exists:
		return {"kind": "image"}
	if (sat or {}).get("installed_sha") or (sat or {}).get("satellites"):
		return {"kind": "community", "satellites": sat.get("satellites"), "time": sat.get("installed_time", sat.get("time")),
			"created": sat.get("created")}
	return {"kind": "own"}


def sat_status(state, ours_exists, restart_when=""):
	""""In use now: ..." and, while a new file waits for a GUI restart, "After the next GUI restart: ..." (with the window
	in which the plugin restarts the GUI). A failed last update adds its line."""
	sat = (state or {}).get("satellites") or {}
	installed = installed_entry(sat, ours_exists)
	pending = bool(sat) and sat.get("active") is False  # also after a failed download that followed the installation
	lines = []
	if pending:
		before = sat.get("before") or {"kind": "image"}
		lines.append(_("In use now: %(file)s") % {"file": file_text(before)})
		if restart_when:
			lines.append(_("After the next GUI restart: %(file)s (GUI restart %(when)s or by you)") % {"file": file_text(installed), "when": restart_when})
		else:
			lines.append(_("After the next GUI restart: %(file)s") % {"file": file_text(installed)})
	else:
		lines.append(_("In use now: %(file)s") % {"file": file_text(installed)})
	if sat.get("ok") is False:
		lines.append(_("satellites.xml: the last update failed (%(when)s)") % {"when": when_text(sat.get("time"))})
	return lines


def network_status(state, kind, ours_exists):
	"""One line about cables.xml or terrestrial.xml for the satellites screen (only on a box with such a tuner)."""
	name = dict((k, f) for k, _d, f in NETWORK_KINDS)[kind]
	entry = (state or {}).get(kind) or {}
	if entry.get("ok") is False:
		return _("%(file)s: the last update failed (%(when)s)") % {"file": name, "when": when_text(entry.get("time"))}
	if entry and entry.get("active") is False:
		return _("%(file)s: new file after the next GUI restart") % {"file": name}
	if not ours_exists:
		return _("%(file)s: the file that came with the box") % {"file": name}
	if entry.get("installed_sha"):
		return _("%(file)s: community file, %(count)d transponders (%(when)s)") % {"file": name,
			"count": entry.get("transponders") or 0, "when": when_text(entry.get("installed_time", entry.get("time")))}
	return _("%(file)s: own file in /etc/enigma2") % {"file": name}


def job_status(state, key):
	"""The line of the last scan (key "scan") or upload (key "upload")."""
	job = (state or {}).get(key)
	never = {"scan": _("Last scan: never"), "upload": _("Last upload: never")}
	failed = {"scan": _("Last scan: %(when)s, failed"), "upload": _("Last upload: %(when)s, failed")}
	if not job:
		return never[key]
	when = when_text(job.get("time"))
	if not job.get("ok"):
		if key == "upload" and uploader.fork_behind(job.get("message")):
			return _("Last upload: %(when)s, not sent: your fork is behind") % {"when": when}
		return failed[key] % {"when": when}
	count = job.get("count")
	if key == "scan":
		if count is None:
			return _("Last scan: %(when)s, done") % {"when": when}
		return _("Last scan: %(when)s, %(count)d transponders") % {"when": when, "count": count}
	outcome = {"unchanged": _("nothing changed"), "pr_opened": _("pull request opened"),
		"pr_updated": _("pull request updated"), "pr_needed": _("open the pull request on GitHub"),
		"uploaded": _("uploaded")}.get(job.get("result"), _("uploaded"))
	if count is None:
		return _("Last upload: %(when)s, %(outcome)s") % {"when": when, "outcome": outcome}
	return _("Last upload: %(when)s, %(count)d transponders, %(outcome)s") % {"when": when, "count": count, "outcome": outcome}


def skipped_lines(state):
	"""What the last quick scan did not check of cable and terrestrial and why, a line each (ScanJob: "skipped" in the state)."""
	job = (state or {}).get("scan") or {}
	out = []
	for what, count, set_to in job.get("skipped") or []:
		if set_to:
			text = ngettext("Quick scan: %(count)d %(what)s frequency skipped, the tuner is set to %(type)s",
				"Quick scan: %(count)d %(what)s frequencies skipped, the tuner is set to %(type)s", count)
		else:
			text = ngettext("Quick scan: %(count)d DVB-T2 frequency skipped, the tuner has no DVB-T2",
				"Quick scan: %(count)d DVB-T2 frequencies skipped, the tuner has no DVB-T2", count)
		out.append(text % {"count": count, "what": what, "type": set_to})
	return out


def next_update_line(state, ours_exists, when):
	"""The line about the next automatic update. when: the text of the next chance, None when none is planned. Honest
	about a box that was never updated: "Not updated yet; next check: ..." instead of only "update weekly"."""
	if when is None:
		return _("No automatic update planned")
	sat = (state or {}).get("satellites") or {}
	if not ours_exists and not sat.get("installed_sha") and not sat.get("installed_time"):  # also after a failed try
		return _("Not updated yet; next check: %(when)s") % {"when": when}
	return _("Next automatic update: %(when)s") % {"when": when}


def status_lines(state, screen, ours_exists=False, contribute=False, restart_when="", networks=None, next_update=False):
	"""At most STATUS_LINES short lines for the status block of a screen, from state.json. networks: on the satellites
	screen, {kind: our file exists} of cables.xml / terrestrial.xml for the tuners of the box. next_update: the text of
	the next automatic update (None: none planned; False: no line)."""
	if screen in ("main", "satellites"):
		lines = sat_status(state, ours_exists, restart_when)
		if next_update is not False:
			lines.append(next_update_line(state, ours_exists, next_update))
		if screen == "main" and contribute:
			lines.append(job_status(state, "upload"))
		if screen == "satellites":
			lines += [network_status(state, kind, exists) for kind, exists in sorted((networks or {}).items())]
		return lines[:STATUS_LINES]
	if screen == "contribute":
		return [job_status(state, "upload")] if contribute else [_("Contributing is off: nothing is scanned or uploaded.")]
	if screen == "scan":
		return [job_status(state, "scan")] + skipped_lines(state) if contribute else [_("Contributing is off: nothing is scanned.")]
	return []


ABORT_REASONS = {"a recording started": N_("a recording started"), "the receiver left standby": N_("the receiver was switched on"),
	"setup closed": N_("the screen was closed"), "did not end in time": N_("it did not end in time")}


def wait_reason(reason):
	"""A translated reason why a job waits (scanlogic.may_run)."""
	m = re.match(r"a timer starts at (.+), within the scan window$", reason)
	if m:
		return _("a timer starts at %(time)s, within the time the scan needs") % {"time": m.group(1)}
	if reason == "a recording is running":
		return _("a recording is running")
	return reason


def write_error(e):
	"""A short translated reason why a file could not be written: no space or read-only (the two usual ones on a
	receiver), else the error itself."""
	import errno
	code = getattr(e, "errno", None)
	if code == errno.ENOSPC or "No space left" in str(e) or "not enough free space" in str(e):
		return _("no space left on the flash of the receiver")
	if code == errno.EROFS or "Read-only file system" in str(e):
		return _("the flash of the receiver is read-only")
	return str(e)


def selftest_summary(ok, warnings, failures):
	"""The summary line of the self-test on the TV in the language of the box: '1 OK, 1 warning, 2 failures'."""
	return ", ".join(("%d OK" % ok,
		ngettext("%(count)d warning", "%(count)d warnings", warnings) % {"count": warnings},
		ngettext("%(count)d failure", "%(count)d failures", failures) % {"count": failures}))


# A scan that could not check every position (no free tuner, a failed position of the full scan)
SCAN_INCOMPLETE = N_("incomplete: not every position was scanned; the last complete scan is kept")


def failure_reason(message, token=None):
	"""A short translated reason for the failures of the tool, from its English message, or None.
	token: whether an access token is set (None: not known)."""
	text = str(message)
	if uploader.fork_behind(text):  # before the status codes: its reason can name one (404 of merge-upstream)
		return _(FORK_STATUS)
	if "(404)" in text:
		if token:
			return _("repository or file not found, or the token cannot read it (404)")
		return _("repository not found or private (without a token only a public repository can be read)")
	if "(401)" in text:
		return _("the access token was not accepted (401): check it in the settings")
	if "clock of the receiver is wrong" in text:
		return _("the clock of the receiver is wrong: set the time (time server) in the settings of the image")
	if "rate limit was reached" in text:
		return _("GitHub's limit for this internet connection was reached; it is tried again later")
	if "(a server error)" in text:
		return _("GitHub has a problem (server error); it is tried again later")
	if text.startswith("could not reach"):
		return _("the server could not be reached: check the network connection")
	if text.startswith("busy:"):
		return _("another update or upload is running; try again later")
	if "differs too much" in text and "satellites.xml" not in text:
		return _("not installed: very different from the file in use")
	if "differs too much" in text:
		return _("not installed: very different from the satellites.xml in use")
	if "already uploaded today" in text:
		return _("already uploaded today (at most once a day per receiver)")
	if "has no satellite transponders" in text:
		return _("no satellite transponders to upload; run a scan first")
	if "no satellites configured" in text:
		return _("no satellites configured for the tuners")
	if hasattr(message, "template") or (isinstance(message, BaseException) and message.args and hasattr(message.args[0], "template")):
		return translated(message)
	if text.startswith("settings not complete") or "not uploaded: " in text:
		return _("the settings for contributing are not complete")
	if text.startswith("incomplete:"):
		return _(SCAN_INCOMPLETE)
	m = re.match(r"(?:full scan )?aborted: (.*)$", text)
	if m:
		reason = ABORT_REASONS.get(m.group(1).split(";")[0].strip())
		return _("aborted: %(reason)s") % {"reason": _(reason) if reason else m.group(1)}
	if "no free tuner" in text:
		return _("no free tuner")
	if text.endswith("is running; try again later"):
		return _("another job is running; try again later")
	m = re.match(r"(the quick scan|the full scan|restarting the GUI) is not available on this image", text)
	if m:
		what = {"the quick scan": N_("the quick scan is not available on this image"),
			"the full scan": N_("the full scan is not available on this image"),
			"restarting the GUI": N_("restarting the GUI is not available on this image")}[m.group(1)]
		return _(what)
	if "No space left" in text or "Read-only file system" in text or "not enough free space" in text:
		return write_error(OSError(text))
	return None


def outcome_line(outcome):
	"""The first status line after an action that worked, in words. outcome: {"kind": ..., numbers}."""
	kind = outcome.get("kind")
	if kind == "installed":
		return _("Installed: %(satellites)d satellites, %(transponders)d transponders") % outcome
	if kind == "unchanged":
		return _("satellites.xml is already up to date")
	if kind == "restored_previous":
		return _("The previous satellites.xml is back; it is used after a GUI restart")
	if kind == "restored_image":
		return _("The satellites.xml that came with the box is used again after a GUI restart")
	if kind == "net_installed":
		return _("%(file)s installed: %(networks)d networks, %(transponders)d transponders") % outcome
	if kind == "net_unchanged":
		return _("%(file)s is already up to date") % outcome
	if kind == "net_restored_previous":
		return _("The previous %(file)s is back; it is used after a GUI restart") % outcome
	if kind == "restored_own":
		return _(RESTORED_OWN) % outcome
	if kind == "net_restored_image":
		return _("The %(file)s that came with the box is used again after a GUI restart") % outcome
	if kind == "upload":
		result = outcome.get("result")
		if result == "unchanged":
			return _("Nothing changed: the repository already has these %(count)d transponders") % outcome
		if result == "pr_opened":
			return _("Uploaded: pull request opened")
		if result == "pr_updated":
			return _("Uploaded: pull request updated")
		if result == "pr_needed":
			return _("Uploaded: open the pull request on GitHub once")
		return _("Uploaded: %(count)d transponders") % outcome
	if kind == "scan":
		return _("Scan finished: %(found)d of %(total)d transponders received on %(positions)s") % outcome
	if kind == "full_scan":
		return _("Full scan finished: %(found)d transponders on %(positions)s") % outcome
	return ""


WEAK_INTRO = N_("%(count)d transponders lock with little margin above the signal they need. Pointing the dish more "
	"precisely (or a bigger dish) helps these first:")
WEAK_MORE = N_("and %(count)d more")


def weak_text(weak, count=None):
	"""The weak transponders after a scan (scanlogic.weak_transponders: position, MHz, polarisation, margin in dB),
	weakest first, for the message on the TV; '' when there are none."""
	if not weak:
		return ""
	count = len(weak) if count is None else count
	lines = [_(WEAK_INTRO) % {"count": count}]
	lines += ["%s %d %s: %.1f dB" % (pos, mhz, pol, margin) for pos, mhz, pol, margin in weak]
	if count > len(weak):
		lines.append(_(WEAK_MORE) % {"count": count - len(weak)})
	return "\n".join(lines)


def result_line(ok, message="", token=None, outcome=None):
	"""The first status line after an action: what came out of it (outcome_line) or, when it failed, the reason:
	translated for the known failures (failure_reason); otherwise the English message of the tool when it fits the
	status box whole, else a pointer to the self-test (never a message cut in half)."""
	if ok:
		return outcome_line(outcome or {}) or _("Finished.")
	reason = failure_reason(message, token)
	if reason:
		return _("Failed: %(reason)s") % {"reason": reason}
	text = re.sub(r"\s+", " ", translated(message)).strip()  # a Message of the tool in the language of the box
	if text and len(text) <= 2 * STATUS_WIDTH - 10:
		return _("Failed: %(reason)s") % {"reason": text}
	return _("Failed (details in the self-test)")


def network_result_line(x, token=None):
	"""The status line of cables.xml or terrestrial.xml after an update (x: one entry of the plugin's results)."""
	name = network_file(x.get("kind"))
	if x.get("ok") and x.get("action") == "installed":
		return outcome_line({"kind": "net_installed", "file": name, "networks": x.get("networks") or 0,
			"transponders": x.get("transponders") or 0})
	if x.get("ok"):
		return outcome_line({"kind": "net_unchanged", "file": name})
	return "%s: %s" % (name, result_line(False, x.get("message", ""), token))


# The self-test on the TV: the status and the area of each line in the language of the box (the report keeps the
# English keys: OK, WARN, FAIL, INFO and the areas as below). OK and python are the same in every language.
SELFTEST_STATUS = {"WARN": N_("WARN"), "FAIL": N_("FAIL"), "INFO": N_("INFO")}
SELFTEST_AREAS = {"box": N_("box"), "image": N_("image"), "plugin": N_("plugin"),
	"multiboot": N_("multiboot"), "tuners": N_("tuners"), "schedule": N_("schedule"), "repository": N_("repository"),
	"account": N_("account"), "space": N_("space"), "state": N_("state"), "signal": N_("signal"), "feed": N_("feed"),
	"clock": N_("clock"), "security": N_("security"), "cables/terrestrial": N_("cables/terrestrial")}
SELFTEST_AREAS["regions"] = SELFTEST_AREAS["tuners"]  # selftest.REGIONS: an area of its own, its names stay out of a report


def selftest_status(status):
	return _(SELFTEST_STATUS[status]) if status in SELFTEST_STATUS else status


def selftest_area(area):
	"""The area of a self-test line on the TV; file names (satellites.xml, cables.xml) stay as they are."""
	return _(SELFTEST_AREAS[area]) if area in SELFTEST_AREAS else area


def state_message(message):
	"""A message that the tool saved in state.json in English ("satellites.xml.previous restored", "installed
	(210 satellites, ...)") as the translated status text of that outcome; "" for any other message."""
	text = str(message or "").strip()
	kinds = "|".join(["satellites"] + [kind for kind, _delivery, _file in NETWORK_KINDS])
	m = re.match(r"^(%s)\.xml\.(previous|own) restored$" % kinds, text)
	if m:
		name = m.group(1) + ".xml"
		if m.group(2) == "own":
			return _(RESTORED_OWN) % {"file": name}
		return outcome_line({"kind": "restored_previous"} if name == "satellites.xml" else
			{"kind": "net_restored_previous", "file": name})
	m = re.match(r"^the image's (%s)\.xml is used again$" % kinds, text)
	if m:
		name = m.group(1) + ".xml"
		return outcome_line({"kind": "restored_image"} if name == "satellites.xml" else
			{"kind": "net_restored_image", "file": name})
	m = re.match(r"^installed \((\d+) satellites, (\d+) transponders", text)
	if m:
		return outcome_line({"kind": "installed", "satellites": int(m.group(1)), "transponders": int(m.group(2))})
	return ""


def selftest_date(value):
	"""A date of the self-test ("2026-12-23" or "2026-12-23 04:15", as in the report) in the notation of the box, with the
	year: the list of an image can be years old."""
	day, _sep, hm = str(value).partition(" ")
	day = scanlogic.clock_day(day, year=True)
	return " ".join([day] + ([scanlogic.clock_hm(hm.split(":"))] if hm else [])) if day else value


def selftest_text(text, token=None):
	"""A self-test text on the TV: its template and values translated (translated); an error or a message of the tool
	in it as its short reason where one is known (failure_reason), else translated as well."""
	template = getattr(text, "template", None)
	if template is None:
		return failure_reason(text, token) or str(text)
	values = {}
	for key, value in (text.values or {}).items():
		if key in ("error", "message") and value:
			value = state_message(value) or failure_reason(value, token) or translated(value)
		elif hasattr(value, "template"):
			value = selftest_text(value, token)
		elif key in ("created", "when"):
			value = selftest_date(value)
		values[key] = value
	return _(template) % values if values else _(template)


def selftest_lines(results, token=None):
	"""The details of the self-test on the TV, as selftest.format_results but translated."""
	return "\n".join("%-4s  %s: %s" % (selftest_status(status), selftest_area(area), selftest_text(text, token))
		for status, area, text in results)


def tuner_short(text):
	"""A short tuner name for the summary of the self-test: 'Tuner A: Vuplus DVB-S NIM(7376 FBC) (DVB-S2) (FBC)' ->
	'7376 FBC'."""
	t = re.sub(r"^Tuner \w+:\s*", "", str(text))
	m = re.search(r"NIM\(([^)]+)\)", t)
	if m:
		return m.group(1).strip()
	return re.sub(r"\s*\((?:DVB-S2?|FBC|positioner|unicable)(?:, [^)]*)?\)", "", t).strip()  # NOSONAR - polynomial at worst; one short line or text of the box itself


def advice(status, area, text):
	"""What the user can do about a warning or failure of the self-test, translated, or ''."""
	if status not in ("WARN", "FAIL"):
		return ""
	if area == "repository" and ("differs a lot" in text or "(404)" in text and "without a token" in text):
		return _("The project's list may be wrong for now; wait for the next version.")
	if area in ("repository", "account") and "(401)" in text:
		return _("Check the link with GitHub (Contribute scans > GitHub) or link again.")  # the token, not the network
	if area == "repository":
		return _("Check the network connection of the receiver.")
	if area == "account":
		return _("Check the link with GitHub (Contribute scans > GitHub) or link again.")
	if area == "space":
		return _("Free some space on the receiver.")
	if area == "feed":
		return _("Plugin updates do not come with the software update: install the plugin again from the project's feed.")
	if area == "satellites.xml":
		return _("Update satellites.xml, or use the file that came with the box again.")
	if area == "image":
		return _("This image lacks a part the scan needs; updating satellites.xml still works.")
	if area == "schedule":
		return _("Restart the GUI, or wait for the restart in standby.")
	if area == "tuners":
		return _("Check the tuner setup of the receiver.")
	return ""


# --- Which lists (lists per country and per position, docs/users/update-lists.md) -----------------------------------
# The choice is saved in /etc/channel-lists-update.conf (shared with channel-lists-update.sh and the lite plugin):
# satellites "default" (of this box: all, or on a weak box the positions of the tuners), all, auto (my positions), a
# range; cable and terrestrial per kind "default" (the proposal: the country of the tuner setting, else of the time
# zone), all, or the ticked countries.
SAT_DEFAULT = N_("Default of this box: %(choice)s")
SAT_ALL = N_("All satellites")
SAT_MINE = N_("My positions")
SAT_ARC = N_("Visible arc %(range)s")
COUNTRIES_IN = N_("Countries in %(file)s")
MODE_DEFAULT = N_("Proposal: %(countries)s")
MODE_ALL = N_("All countries")
MODE_CHOSEN = N_("Chosen countries")
BORDER = N_("Border area")
BORDER_HINT = N_("Near a border? Choose \"Chosen countries\" and tick %(countries)s too.")
NO_COUNTRY_FOUND = N_("no country found")
SEARCH_LABEL = N_("Search lists for cable")
SEARCH_SHORT = N_("Short (CableBruteforce Kurz)")
SEARCH_EXTENDED = N_("Extended (all search lists)")
ALL_FOR_NOW = N_("All lists for now")
SAT_RANGES = ("30W-45E", "60W-75E")


def country_label(code):
	""""Nederland (NL)" for "nl": the name in the language of the box, with the code."""
	return countries.label(str(code).upper(), country_name)


def sat_list_choices(strength, arc=None, current=""):
	"""[(value, text)] of the line Satellites. arc: the visible arc of the positioner as text ("54.0W-64.0E"), when
	known; current: a saved choice that is none of these (kept, shown as it is)."""
	default = _(SAT_MINE) if strength == "weak" else _(SAT_ALL)
	out = [("default", _(SAT_DEFAULT) % {"choice": default}), ("all", _(SAT_ALL)), ("auto", _(SAT_MINE))]
	if arc:
		out.append((arc, _(SAT_ARC) % {"range": arc}))
	out += [(r, r) for r in SAT_RANGES if r != arc]
	if current and current not in [k for k, _t in out]:
		out.append((current, current))
	return out


def country_mode_choices(proposal):
	"""[(value, text)] of the line "Countries in ...": the proposal (codes), all, chosen."""
	shown = ", ".join(c.upper() for c in proposal) if proposal else _(NO_COUNTRY_FOUND)
	return [("default", _(MODE_DEFAULT) % {"countries": shown}), ("all", _(MODE_ALL)), ("chosen", _(MODE_CHOSEN))]


def search_choices():
	return [("short", _(SEARCH_SHORT)), ("extended", _(SEARCH_EXTENDED))]


def lists_rows(v):
	tuners = v.get("tuners") or ()
	out = [("field", "lists_satellites", _("Satellites"))]
	for kind, delivery, name in NETWORK_KINDS:
		if delivery in tuners:
			out.append(("field", "sat_" + kind, _(ALSO_UPDATE) % {"file": name}))
			if v.get("sat_" + kind, True) and (kind, delivery, name) in COUNTRY_KINDS:
				out.append(("open", "countries_" + kind, _(COUNTRIES_IN) % {"file": name}))
	if "cable" in tuners and v.get("sat_cables", True):
		out.append(("field", "lists_search", _(SEARCH_LABEL)))
	out.append(("action", "all_lists", _(ALL_FOR_NOW)))
	return out


def lists_value(v):
	"""The value of the line "Which lists" on Update lists: "all", or the short choice per kind. Without a satellite in a tuner
	the choice per file, and nothing about satellites."""
	lists = v.get("lists") or {}
	used = [(kind, name) for kind, delivery, name in COUNTRY_KINDS if delivery in (v.get("tuners") or ()) and v.get("sat_" + kind, True)]
	if used and not v.get("satellites", True):
		return " · ".join("%s: %s" % (name, countries_value(kind, v)) for kind, name in used)
	sat = lists.get("satellites", "default")
	parts = [_("Satellites") + ": " + (_(SAT_ALL) if sat == "all" or (sat == "default" and lists.get("strength") != "weak")
		else _(SAT_MINE) if sat in ("auto", "default") else sat)] + [countries_value(kind, v) for kind, _name in used]
	return " · ".join(p for p in parts if p)


def countries_value(kind, v):
	item = (v.get("lists") or {}).get(kind) or {}
	mode = item.get("mode", "default")
	if mode == "all":
		return _(MODE_ALL)
	codes = item.get("chosen") if mode == "chosen" else item.get("proposal")
	return ", ".join(c.upper() for c in codes or []) or _(MODE_ALL)


def keep_top(v, kind, top=None):
	"""Keeps the lines of "Countries in ..." where they are while the screen is open: a country that is ticked would else
	jump to the top, out of sight. top: what this returned before (None: just opened, or no chosen countries yet). -> the
	countries at the top, the chosen and the proposed ones of the moment the list was first shown."""
	item = (v.get("lists") or {}).get(kind) or {}
	if top is None and item.get("mode", "default") == "chosen":
		top = (item.get("chosen") or []) + (item.get("proposal") or [])
	if top is not None:
		item["top"] = top
	return top


def countries_rows(kind, v):
	"""The lines of "Countries in ...": the choice; with Chosen countries a line per country (the chosen and the
	proposed first, then the border area: the neighbours of those, then the other countries); with the proposal a
	note on the border area."""
	item = (v.get("lists") or {}).get(kind) or {}
	out = [("field", "mode:" + kind, _(COUNTRIES_IN) % {"file": network_file(kind)})]
	available = item.get("available") or []
	top = item["top"] if "top" in item else (item.get("chosen") or []) + (item.get("proposal") or [])  # see keep_top
	first = [c for c in top if c in available]
	first = [c for i, c in enumerate(first) if c not in first[:i]]
	near = [c for c in item.get("neighbours") or [] if c in available and c not in first]
	if item.get("mode", "default") != "chosen":
		if near and item.get("mode", "default") == "default":
			out.append(("info", "border", _(BORDER_HINT) % {"countries": ", ".join(c.upper() for c in near)}))
		return out
	names = item.get("names") or {}
	label = lambda c: names.get(c) or c.upper()
	out += [("field", "cc:%s:%s" % (kind, c), label(c)) for c in first]
	if near:
		out.append(("header", "border_head", _(BORDER)))
		out += [("field", "cc:%s:%s" % (kind, c), label(c)) for c in near]
	rest = sorted((c for c in available if c not in first and c not in near), key=lambda c: countries.sort_key(label(c)))
	if rest:
		out.append(("header", "other_head", _("Other")))
		out += [("field", "cc:%s:%s" % (kind, c), label(c)) for c in rest]
	return out
