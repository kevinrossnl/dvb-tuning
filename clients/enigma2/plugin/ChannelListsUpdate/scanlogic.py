"""The logic of the "Channel Lists Update" plugin that does not need enigma2, so it can be tested on a PC.

The default scan is a transponder check: every transponder that satellites.xml lists for a chosen position is tuned on a
raw channel (the way Satfinder and Components/TuneTest.py tune), and the ones that lock are written to a separate file in
lamedb5 form. The channel list (lamedb, lamedb5, bouquets) is never touched. The opt-in full scan uses enigma2's service
scan (eComponentScan), which always writes the channel list; the backup and restore of the channel files for it are at
the end of this file. See clients/README.md.
"""
import json
import os
import re
import time

# Values of eDVBFrontendParametersSatellite (lib/dvb/frontendparms.h).
NO_STREAM_ID = -1
PLS_GOLD = 1
NO_T2MI_PLP = -1
T2MI_DEFAULT_PID = 4096
SYSTEM_DVB_S2 = 1
FEC_AUTO = 0
FEC_NONE = 15

SCHEDULES = ("off", "daily", "weekly")
def N_(text):  # marks texts for translation (shown with the plugin's _(), see i18n.py)
	return text


class Message(str):
	"""As channel_lists_update.Message: the English text (the log, the report) with its template and values, so that
	the plugin can show it in the language of the box (layout.translated)."""

	def __new__(cls, template, **values):
		self = super().__new__(cls, template % values if values else template)
		self.template, self.values, self.field = template, values, None
		return self


# Short day names of the self-test and the log (English there; Message: translated on the TV)
DAY_ABBREVIATIONS = (N_("Mon"), N_("Tue"), N_("Wed"), N_("Thu"), N_("Fri"), N_("Sat"), N_("Sun"))


# How times and dates are shown on the screens and the phone page: the notation of the box (24-hour or am/pm, day
# before month or after it), set by the plugin from the settings of enigma2 (set_clock); stored settings and the input
# of times stay "HH:MM". The defaults are the 24-hour clock and day-month. year: where it stands in a date with one.
CLOCK = {"time": "%H:%M", "date": "%d-%m", "year": "last"}

# The date format of the languages of the plugin, as in the locales of glibc: for an image without the locale of its
# language (clock_from_formats takes the order and the separator).
DATE_FORMATS = {
	"%d.%m.%Y": "bg cs de et fi hr is mk nb nn no pl ro ru sk sl sq sr uk",
	"%d-%m-%Y": "ar da fy nl tr",
	"%d/%m/%Y": "ca el en_AU en_GB en_IE en_NZ en_ZA es fr gl he id it ku pt ta th vi",
	"%m/%d/%Y": "en",
	"%Y-%m-%d": "hu lt sv",
	"%Y.%m.%d": "lv",
	"%Y/%m/%d": "fa zh",
}


def language_date_format(language):
	"""The date format of a language such as "nl_NL" (DATE_FORMATS); day-month for an unknown one."""
	code = str(language or "").split(".")[0].replace("-", "_")
	for name in (code, code.split("_")[0]):
		for date_format, languages in DATE_FORMATS.items():
			if name in languages.split():
				return date_format
	return "%d-%m-%Y"


def set_clock(time_format=None, date_format=None, year=None):
	"""Sets the notation of the screens: time_format e.g. "%H:%M" or "%-I:%M %p", date_format e.g. "%d-%m" or
	"%m/%d", year "first" or "last". None or an empty value keeps the current one."""
	for key, value in (("time", time_format), ("date", date_format), ("year", year)):
		if value:
			CLOCK[key] = value


def clock_time(stamp):
	"""A time of day in the notation of the box."""
	return time.strftime(CLOCK["time"], time.localtime(stamp or 0)).strip()


def clock_hm(hm):
	"""(hour, minute) in the notation of the box."""
	h, m = hm
	return time.strftime(CLOCK["time"], (2000, 1, 1, int(h), int(m), 0, 5, 1, -1)).strip()


def clock_date(stamp, year=False):
	"""A day and month in the notation of the box, with the year when asked. Every date of the TV and the phone page comes
	from here."""
	date, sep = CLOCK["date"], CLOCK["date"][2]
	if year:
		date = "%Y" + sep + date if CLOCK["year"] == "first" else date + sep + "%Y"
	return time.strftime(date, time.localtime(stamp or 0))


def clock_day(text, year=False):
	"""clock_date of a day as the files write it ("2026-12-23", also with more behind it); "" when it is none."""
	try:
		return clock_date(time.mktime(time.strptime(str(text or "")[:10], "%Y-%m-%d")[:3] + (12, 0, 0, 0, 0, -1)), year)
	except (ValueError, OverflowError):
		return ""


def clock_from_formats(time_format="", date_format=""):
	"""The notation of the screens from the formats of enigma2 (config.usage.time.short, config.usage.date.short or
	one like it, which may hold the year or names of days and months) or of a locale: (time, day-month, place of the
	year) with the hour, minute and meridiem of the time format and the order and separator of the date format."""
	tf = str(time_format or "").strip()
	twelve = any(x in tf for x in ("%I", "%l", "%-I", "%p", "%P", "%r"))
	out_time = ("%-I:%M %p" if twelve else "%H:%M") if tf else ""
	# without the flags of a field ("%-d", "%Od"), and one code per field ("%e" is a day too)
	df = re.sub(r"%[-_0^#EO]?([A-Za-z])", lambda m: "%" + {"e": "d", "b": "m", "B": "m", "h": "m", "y": "Y"}.get(m.group(1), m.group(1)),
		str(date_format or ""))
	day, month, year = df.find("%d"), df.find("%m"), df.find("%Y")
	if day < 0 or month < 0:
		return out_time, "", ""
	between = df[min(day, month) + 2:max(day, month)].strip()
	sep = between[0] if between and between[0] in ".-/" else "/" if month < day else "-"
	return out_time, "%d" + sep + "%m" if day < month else "%m" + sep + "%d", "first" if 0 <= year < min(day, month) else "last"


WEEKDAYS = (N_("Monday"), N_("Tuesday"), N_("Wednesday"), N_("Thursday"), N_("Friday"), N_("Saturday"), N_("Sunday"))
# What the scheduled job uploads: the transponder check, a full service scan whose changes are undone afterwards, or
# the box's own lamedb5.
SOURCES = ("scan", "full", "lamedb")

SCAN_DEFAULTS = {
	"positions": "", "schedule": "weekly", "weekday": "6", "time": "03:30", "upload": "yes", "source": "scan",
	"lock_timeout": "6", "tsid_timeout": "4", "positioner": "no", "window": "0",
}

# A job starts only within this many minutes after its scheduled time (0: a missed time is caught up whenever the
# receiver allows it, as before). At most half a day.
WINDOW_MAX = 720
WINDOW_CHOICES = (0, 10, 15, 20, 30, 45, 50, 55, 60, 90, 120, 180, 240, 360, 480, 720)

# A position that a tuner only reaches through a positioner (rotor, USALS, DiSEqC 1.2) moves the dish: skipped unless
# the setting allows it, and then the first transponder of such a position waits this long for a lock.
POSITIONER_LOCK_TIMEOUT = 60
SKIPPED_POSITIONER = "skipped (positioner)"

WORKDIR = "/etc/enigma2/channellistsupdate"


# --- settings of the [scan] section ----------------------------------------------------------------------------

def scan_settings(section):
	"""-> dict with typed values of the [scan] section (strings from the INI file)."""
	s = dict(SCAN_DEFAULTS)
	s.update({k: str(v) for k, v in (section or {}).items()})
	out = {}
	out["positions"] = parse_positions(s["positions"])
	out["schedule"] = s["schedule"].strip().lower() if s["schedule"].strip().lower() in SCHEDULES else "weekly"
	out["weekday"] = int_in(s["weekday"], 0, 6, 6)
	out["time"] = parse_time(s["time"])
	out["upload"] = s["upload"].strip().lower() in ("1", "yes", "true", "on")
	out["source"] = s["source"].strip().lower() if s["source"].strip().lower() in SOURCES else "scan"
	out["lock_timeout"] = int_in(s["lock_timeout"], 2, 30, 6)
	out["tsid_timeout"] = int_in(s["tsid_timeout"], 0, 30, 4)
	out["positioner"] = s["positioner"].strip().lower() in ("1", "yes", "true", "on")
	out["window"] = int_in(s["window"], 0, WINDOW_MAX, 0)
	return out


def scan_section(s):
	"""The typed scan settings back as strings for the INI file."""
	return {
		"positions": ",".join(str(p) for p in s["positions"]), "schedule": s["schedule"], "weekday": str(s["weekday"]),
		"time": "%02d:%02d" % s["time"], "upload": "yes" if s["upload"] else "no", "source": s["source"],
		"lock_timeout": str(s["lock_timeout"]), "tsid_timeout": str(s["tsid_timeout"]),
		"positioner": "yes" if s.get("positioner") else "no", "window": str(s.get("window", 0)),
	}


def int_in(value, low, high, default):
	try:
		v = int(str(value).strip())
	except ValueError:
		return default
	return v if low <= v <= high else default


def parse_time(text):
	try:
		h, m = (int(x) for x in str(text).strip().split(":"))
	except ValueError:
		return (3, 30)
	return (h, m) if 0 <= h < 24 and 0 <= m < 60 else (3, 30)


def parse_position(text):
	"""'192', '19.2E', '30.0W', '-300' -> orbital position as enigma2 keeps it (0..3599, west = 3600 - x)."""
	t = str(text).strip().upper()
	if not t:
		raise ValueError("empty position")
	if t[-1] in "EW":
		value = round(float(t[:-1]) * 10)
		if t[-1] == "W":
			value = -value
	else:
		value = int(t)
	if not -1800 <= value <= 3599:
		raise ValueError(f"position out of range: {text}")
	return value % 3600


def parse_positions(text):
	out = []
	for part in str(text).replace(";", ",").split(","):
		if part.strip():
			try:
				p = parse_position(part)
			except (ValueError, OverflowError):  # OverflowError: "infE"
				continue
			if p not in out:
				out.append(p)
	return out


def format_position(pos):
	if pos > 1800:
		pos -= 3600
	return f"{abs(pos) / 10:.1f}{'W' if pos < 0 else 'E'}"


# --- scheduling ------------------------------------------------------------------------------------------------

def last_slot(now, schedule):
	"""The most recent scheduled time at or before now (local time), or None when the schedule is off."""
	if schedule["schedule"] == "off":
		return None
	t = time.localtime(now)
	h, m = schedule["time"]
	slot = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, m, 0, 0, 0, -1))
	if schedule["schedule"] == "daily":
		days_back = 0 if slot <= now else 1
	else:
		days_back = (t.tm_wday - schedule["weekday"]) % 7
		if days_back == 0 and slot > now:
			days_back = 7
	if days_back:
		# by calendar day (mktime normalises the day of the month): safe across a DST change and for late times; adding
		# 2 hours to a day earlier at 22:00 or later gave the same day again
		slot = time.mktime((t.tm_year, t.tm_mon, t.tm_mday - days_back, h, m, 0, 0, 0, -1))
	return slot


def next_slot(now, schedule):
	"""The next scheduled time after now, or None."""
	slot = last_slot(now, schedule)
	if slot is None:
		return None
	days = 1 if schedule["schedule"] == "daily" else 7
	d = time.localtime(slot)
	h, m = schedule["time"]
	return time.mktime((d.tm_year, d.tm_mon, d.tm_mday + days, h, m, 0, 0, 0, -1))


NIGHT_START, NIGHT_HOURS = 1, 5  # the moment of a box: between 01:00 and 06:00


def box_moment(salt, label):
	"""The fixed random moment of this box for a job (label "scan" or "satellites"): (weekday 0-6, (hour, minute))
	between 01:00 and 06:00, derived from the salt of the box (box-salt, never uploaded). Every box asks GitHub at its
	own moment instead of all at Sunday 04:15; the same box always gets the same moment."""
	import hashlib
	h = hashlib.sha256(("%s|%s" % (salt, label)).encode("utf-8")).digest()
	minutes = int.from_bytes(h[1:3], "big") % (NIGHT_HOURS * 60)
	return h[0] % 7, (NIGHT_START + minutes // 60, minutes % 60)


CHECK_INTERVAL = 300  # seconds between checks of the schedule
STANDBY_DELAY = 150  # seconds after going to standby before the schedule is checked
# seconds after the start of enigma2 before the first check of the schedule: someone who just restarted the GUI (and
# put the box in standby) checks the box first, before a catch-up update installs a list and restarts the GUI again
START_DELAY = 600


def first_check_delay(in_standby, since_start=0):
	"""Seconds until the first check after enigma2 started (since_start: seconds since the start). Already in standby
	(enigma2 started in standby, or the box was put in standby before the scheduler existed): no standby change will
	wake the scheduler, so check as soon as after going to standby; never before START_DELAY after the start."""
	return max(STANDBY_DELAY if in_standby else CHECK_INTERVAL, START_DELAY - since_start)


def standby_check_delay(since_start):
	"""Seconds until the check after going to standby: STANDBY_DELAY, but never before START_DELAY after the start of
	enigma2 (a box put in standby right after a GUI restart)."""
	return max(STANDBY_DELAY, START_DELAY - since_start)


def window_seconds(schedule):
	"""The window of a schedule in seconds; 0 when it has none (or the schedule is off)."""
	if not schedule or schedule.get("schedule") == "off":
		return 0
	return int(schedule.get("window", 0) or 0) * 60


def in_window(now, schedule):
	"""True when a job of this schedule may start now: always without a window, otherwise only from the scheduled time
	until the end of its window (a window that runs past midnight or the end of the week counts from its own start)."""
	w = window_seconds(schedule)
	if not w:
		return True
	slot = last_slot(now, schedule)
	return slot is not None and slot <= now < slot + w


def is_due(now, schedule, last_run):
	"""True when a scheduled time has passed since the last run. Without a window a missed time is caught up later;
	with a window only until the window ends, then the job waits for the next scheduled time."""
	slot = last_slot(now, schedule)
	if last_run and last_run > now + 86400:  # saved while the clock stood in the future: not a real last run
		last_run = 0
	return slot is not None and (not last_run or last_run < slot) and in_window(now, schedule)


CLOCK_MIN = 1735689600  # 2025-01-01: an earlier time means the receiver has no time yet (no NTP, no RTC)


def clock_wrong(now):
	return now < CLOCK_MIN


MAX_TRIES_PER_SLOT = 3  # an aborted scheduled job (recording, box switched on) is tried this often per scheduled time


def job_started(state, now, schedule, key="scheduled"):
	"""Marks the start of a scheduled job in state (key = now; "scheduled" for the scan, "satellites_scheduled" for the
	satellites.xml update) and counts the tries of this scheduled time."""
	slot = last_slot(now, schedule)
	if state.get(key + "_slot") != slot:
		state[key + "_slot"], state[key + "_tries"] = slot, 0
		state.pop(key + "_retry_at", None)
	state[key + "_tries"] = int(state.get(key + "_tries") or 0) + 1
	state[key + "_before"] = state.get(key, 0)
	state[key] = int(now)


def job_aborted(state, key="scheduled", retry_at=None, max_tries=MAX_TRIES_PER_SLOT):
	"""After a scheduled job was aborted (or failed for a reason that may pass): makes it due again in the same slot
	(is_due, within its window), not before retry_at, unless it was tried max_tries times.
	-> True when it will be tried again."""
	if int(state.get(key + "_tries") or 0) >= max_tries:
		state.pop(key + "_retry_at", None)
		return False
	state[key] = state.get(key + "_before", 0)
	if retry_at is not None:
		state[key + "_retry_at"] = int(retry_at)
	return True


RETRY_WAITS = (15 * 60, 30 * 60, 60 * 60)  # after the 1st, 2nd and 3rd failed download of a slot (a 4th is final)
SAT_MAX_TRIES = len(RETRY_WAITS) + 1  # tries of the satellites.xml update per scheduled time: every wait is used


def retry_wait(tries):
	"""Seconds to wait before the next try after try number tries failed for a reason that may pass."""
	return RETRY_WAITS[min(max(int(tries or 1), 1), len(RETRY_WAITS)) - 1]


def waits_for_retry(state, now, key="scheduled"):
	"""True while a job that failed for a reason that may pass waits before its next try. A retry time further away
	than the longest wait was saved while the clock stood in the future: it does not count."""
	return now < int(state.get(key + "_retry_at") or 0) <= now + max(RETRY_WAITS)


def next_chance(now, schedule, last_run=None):
	"""(start, end) of the next time the job may start; end is None without a window. With a window and the job still
	due (waiting for standby, a recording or a timer), that is the current window. None when the schedule is off."""
	w = window_seconds(schedule)
	if w and last_run is not None and is_due(now, schedule, last_run):
		slot = last_slot(now, schedule)
		return slot, slot + w
	nxt = next_slot(now, schedule)
	if nxt is None:
		return None
	return nxt, (nxt + w if w else None)


def restart_chance(now, schedule):
	"""(start, end) of the window in which a waiting GUI restart may happen: the current one or the next. None without a
	window (the restart happens as soon as the receiver allows it)."""
	w = window_seconds(schedule)
	if not w:
		return None
	slot = last_slot(now, schedule)
	if slot is not None and slot <= now < slot + w:
		return slot, slot + w
	nxt = next_slot(now, schedule)
	return (nxt, nxt + w) if nxt is not None else None


def chance_text(chance, day=False):
	"""'18-12 11:05' or '18-12 11:05\u201312:00' (day: 'Thu 11:05\u201312:00', English day names for the log and the
	self-test)."""
	if not chance:
		return ""
	start, end = chance
	if day:  # the log and the self-test
		local = time.localtime(start)
		return Message("%(day)s %(time)s", day=Message(DAY_ABBREVIATIONS[local.tm_wday]), time=time.strftime("%H:%M", local)
			+ ("\u2013" + time.strftime("%H:%M", time.localtime(end)) if end else ""))
	text = clock_date(start) + " " + clock_time(start)
	if end:
		text += "\u2013" + clock_time(end)
	return text


def schedule_report(now, title, schedule, last_run=None):
	"""One line for the self-test: the schedule, its window and the next chance (a Message: English in the report,
	translated on the TV). title: N_("satellites.xml update") or N_("scan")."""
	title = Message(title)
	if not schedule or schedule.get("schedule", "off") == "off":
		return Message(N_("%(title)s: off"), title=title)
	h, m = schedule["time"]
	at = "%02d:%02d" % (h, m)
	when = Message(N_("daily at %(time)s"), time=at) if schedule["schedule"] == "daily" else Message(
		N_("weekly on %(day)s at %(time)s"), day=Message(WEEKDAYS[schedule["weekday"]]), time=at)
	w = schedule.get("window", 0)
	limit = Message(N_("only within %(minutes)d minutes after the time"), minutes=w) if w else Message(
		N_("a missed time is caught up whenever possible"))
	return Message(N_("%(title)s: %(when)s, %(limit)s; next chance: %(chance)s"), title=title, when=when, limit=limit,
		chance=chance_text(next_chance(now, schedule, last_run), day=True))


SI_TIMEOUT = 21  # seconds after the lock: the most the text of the provider may take (si.Reader.given_up ends it before)
SI_EXPECTED = 10.5  # seconds: what a scan takes for it at most on average, for its expected duration
PROOF_TIMEOUT = 4  # seconds after the lock: how long a cable or terrestrial lock waits for an ID or a signal value
NEW_MAX = 20  # frequencies a provider names that are not in the list: at most this many are tried in one scan


def scan_duration(transponders, lock_timeout, tsid_timeout, margin=300, full=False, si_timeout=0, second_tries=0):
	"""Upper bound of the scan time in seconds: every transponder waits for the full timeouts, plus a margin. A full
	scan reads PAT/SDT/NIT/PMT of every transponder and finds more transponders through the NIT: 20 s per listed
	transponder, twice the list. second_tries: how many of them can be tuned twice, the first time without a lock."""
	if full:
		return transponders * 2 * 20 + margin
	if si_timeout:
		transponders += NEW_MAX
	return transponders * (lock_timeout + max(tsid_timeout, si_timeout) + 1) + second_tries * (lock_timeout + 1) + margin


def may_run(now, in_standby, recording, timers, duration, manual=False):
	"""Whether a scan may start now. timers: begin times of the record, zap and power timers (-1/None = none).
	-> (ok, reason)"""
	if recording:
		return False, "a recording is running"
	if not manual and not in_standby:
		return False, "the receiver is not in standby"
	for begin in timers:
		if begin and begin > 0 and begin - 60 <= now + duration:
			if begin < now:
				continue  # a timer of the past that is not running
			return False, "a timer starts at %s, within the scan window" % time.strftime("%Y-%m-%d %H:%M", time.localtime(begin))
	return True, ""


# --- transponders ----------------------------------------------------------------------------------------------

def from_satxml(pos, tp):
	"""A transponder tuple of NimManager.getTransponders(pos) (eDVBDB.readSatellites: 0 type, 1 frequency,
	2 symbol_rate, 3 polarisation, 4 fec, 5 system, 6 modulation, 7 inversion, 8 rolloff, 9 pilot, 10 is_id,
	11 pls_mode, 12 pls_code, 13 t2mi_plp_id, 14 t2mi_pid, 15 tsid, 16 onid) -> dict."""
	keys = ("type", "frequency", "symbol_rate", "polarisation", "fec", "system", "modulation", "inversion", "rolloff",
		"pilot", "is_id", "pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid")
	d = dict(zip(keys, tp))
	d.setdefault("is_id", NO_STREAM_ID)
	d.setdefault("pls_mode", PLS_GOLD)
	d.setdefault("pls_code", 0)
	d.setdefault("t2mi_plp_id", NO_T2MI_PLP)
	d.setdefault("t2mi_pid", T2MI_DEFAULT_PID)
	d["orbital_position"] = pos
	return d


SATELLITE_TYPE, CABLE_TYPE, TERRESTRIAL_TYPE = 0, 1, 2  # the first value of a transponder of nimmanager
CABLE_KEYS = ("type", "frequency", "symbol_rate", "modulation", "fec", "inversion", "system")
TERRESTRIAL_KEYS = ("type", "frequency", "bandwidth", "constellation", "code_rate_hp", "code_rate_lp", "guard_interval",
	"transmission_mode", "hierarchy", "inversion", "system", "plp_id")
BANDWIDTH_ENUM = {8000000: 0, 7000000: 1, 6000000: 2, 5000000: 4, 1712000: 5, 10000000: 6}  # Hz -> as lamedb has it; else 3, auto
SYSTEM_DVB_T_T2, SYSTEM_DVB_T2 = -1, 1  # of a terrestrial transponder: DVB-T or T2, DVB-T2; 0 is DVB-T
NETWORK_TOLERANCE = {CABLE_TYPE: 1000, TERRESTRIAL_TYPE: 1000000}  # kHz and Hz: 1 MHz


def network_list(transponders):
	"""The cable or terrestrial transponders of a provider or region (nimmanager.getTranspondersCable, ...Terrestrial) as
	dicts, by frequency, each with its system and PLP once. A line "DVB-T or T2" stands for the DVB-T and the DVB-T2 line of the
	same frequency, channel width and PLP, and goes after the lines of its frequency that name a system: when one of those
	locks as DVB-T2 it saves the try with DVB-T (TransponderCheck)."""
	out = {}
	for tp in transponders:
		keys = {CABLE_TYPE: CABLE_KEYS, TERRESTRIAL_TYPE: TERRESTRIAL_KEYS}.get(tp[0])
		if keys:
			d = dict(zip(keys, tp))
			out.setdefault((d["frequency"], d.get("plp_id", 0), d["system"]), d)

	def is_open(d):
		return d["type"] == TERRESTRIAL_TYPE and d["system"] == SYSTEM_DVB_T_T2

	both = {(d["frequency"], d.get("bandwidth"), d.get("plp_id")) for d in out.values() if is_open(d)}
	left = [d for d in out.values() if is_open(d) or (d["frequency"], d.get("bandwidth"), d.get("plp_id")) not in both]
	return sorted(left, key=lambda d: (d["frequency"], is_open(d), d.get("plp_id", 0), d["system"]))


def tune_list(pos, transponders):
	"""The satellite transponders of one position to check, without duplicates, sorted by polarisation and frequency
	(fewer voltage/band changes)."""
	seen = set()
	out = []
	for tp in transponders:
		d = from_satxml(pos, tp)
		if d.get("type", 0) != 0:
			continue
		key = tuple(d[k] for k in ("frequency", "polarisation", "symbol_rate", "is_id", "pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid"))
		if key in seen:
			continue
		seen.add(key)
		out.append(d)
	out.sort(key=lambda d: (d["polarisation"], d["frequency"], d["is_id"], d["t2mi_plp_id"]))
	return out


TUNE_TEST_COUNT = 3


def locked_before(pos, scan_text):
	"""(frequency in MHz, polarisation) of the transponders of a position that locked in the last scan (scan.lamedb5)."""
	out = set()
	for line in (scan_text or "").splitlines():
		m = re.match(r"^t:[0-9a-fA-F]{8}:[0-9a-fA-F]{4}:[0-9a-fA-F]{4},s:(\d+):(\d+):(\d+):(\d+):(-?\d+)", line)
		if not m:
			continue
		if int(m.group(5)) % 3600 == pos % 3600:  # the file has west as a negative number
			out.add((round(int(m.group(1)) / 1000), int(m.group(3)) & 3))
	return out


def tune_test_transponders(pos, transponders, scan_text="", count=TUNE_TEST_COUNT, live=None):
	"""The transponders for the tune test of one position: those that locked in the last scan first (they are known to
	be receivable here), then the rest of satellites.xml. transponders: dicts of tune_list.

	With live TV (live: frontend data of the live service) the transponders a tuner on the live cable can receive at
	the same time (same position, band and polarisation, see same_cable_signal) are chosen apart from the others, the
	one nearest to the live frequency first (the live transponder itself is locked right now): cutting the list to
	count before that left only transponders of another band or polarisation, so a shared tuner got nothing to try."""
	before = locked_before(pos, scan_text)
	known = [tp for tp in transponders if (round(tp["frequency"] / 1000), tp["polarisation"]) in before]
	ordered = known + [tp for tp in transponders if tp not in known]
	if not live:
		return ordered[:count]
	ok = [tp for tp in ordered if same_cable_signal(tp, live)]
	ok.sort(key=lambda tp: abs(tp["frequency"] - live.get("frequency", 0)))
	return ok[:count] + [tp for tp in ordered if tp not in ok][:count]


BAND_EDGE = 11700000  # kHz: the Ku band LNB switches from the low to the high band here
SHARED_MODES = ("equal", "loopthrough", "satposdepends")  # tuner setups that depend on another tuner's cable


def band_name(frequency):
	"""low or high: the band the universal LNB uses for frequency (kHz); C band counts as low."""
	return "high" if frequency >= BAND_EDGE else "low"


def same_cable_signal(tp, live):
	"""Whether a tuner on the cable that live TV uses can receive tp at the same time: the same position, LNB band
	and polarisation as the live service (the LNB voltage and 22 kHz tone are set by the live tuner)."""
	if not live:
		return True
	return (tp.get("orbital_position") == live.get("orbital_position") and tp["polarisation"] % 2 == live.get("polarization", 0) % 2
		and band_name(tp["frequency"]) == band_name(live.get("frequency", 0)))


def shares_cable(config_mode, fbc_link=False, fbc_with_live=False):
	"""A tuner that can not set its own LNB voltage/tone while live TV runs: equal/loop-through/position-dependent setups,
	a linked FBC tuner, or an FBC tuner of the same group as the live tuner."""
	return str(config_mode or "") in SHARED_MODES or bool(fbc_link) or bool(fbc_with_live)


def tune_test_plan(slots, transponders, live=None, shared=()):
	"""Which transponders to try on which tuner. With live TV, a tuner that shares its cable with the live tuner only
	gets the transponders it can receive at the same time (same position, band and polarisation); other tuners get those
	first. -> [(slot, transponders)] and the slots that got none because of the cable."""
	plan, blocked = [], []
	ok = [tp for tp in transponders if same_cable_signal(tp, live)]
	for slot in slots:
		if live and slot in shared:
			if ok:
				plan.append((slot, ok))
			else:
				blocked.append(slot)
		else:
			plan.append((slot, ok + [tp for tp in transponders if tp not in ok]))
	return plan, blocked


def _same(text):
	return text


def live_text(live, tr=_same):
	return "%s, %s, %s" % (format_position(live.get("orbital_position", 0)),
		tr(N_("high band")) if band_name(live.get("frequency", 0)) == "high" else tr(N_("low band")), "HVLR"[live.get("polarization", 0) % 4])


def tune_test_message(pos_text, attempts, live=None, cable_blocked=False, tr=_same):
	"""The result line of a tune test. attempts: [(slot, frequency kHz or None, polarisation, outcome)] with outcome
	"locked", "failed" (the tuner reported FAILED), "timeout" or "busy" (no free tuner). live: frontend data of the
	live service ("locked": True when its tuner is locked); cable_blocked: a tuner got nothing to try because live TV
	uses the cable. tr: the translation function of the plugin (_), English without it (log)."""
	pol = lambda p: "HVLR"[p % 4]
	for slot, freq, p, outcome in attempts:
		if outcome == "locked":
			return True, tr(N_("tuner %(tuner)s locked on %(frequency)d %(polarisation)s (%(position)s)")) % {
				"tuner": chr(65 + slot), "frequency": freq // 1000, "polarisation": pol(p), "position": pos_text}
	if live and live.get("locked") and format_position(live.get("orbital_position", 0)) == pos_text and live.get("frequency"):
		# the other tuners could not tune (the cable or the tuners are taken), but the live tuner receives this position
		slot = live.get("tuner_number")
		return True, tr(N_("tuner %(tuner)s (live TV) is locked on %(frequency)d %(polarisation)s (%(position)s)")) % {
			"tuner": chr(65 + slot) if isinstance(slot, int) and slot >= 0 else "?", "frequency": live["frequency"] // 1000,
			"polarisation": pol(live.get("polarization", 0)), "position": pos_text}
	tried = [(s, f, p, o) for s, f, p, o in attempts if f and o != "busy"]
	if not tried:
		if live and cable_blocked:
			return False, tr(N_("the cable is in use by live TV (%(live)s); try again in standby")) % {"live": live_text(live, tr)}
		return False, tr(N_("no free tuner for %(position)s; live TV is not interrupted, try again in standby or on another channel")) % {
			"position": pos_text}
	words = {"failed": tr(N_("failed")), "timeout": tr(N_("timeout"))}
	text = ", ".join("%s %d %s %s" % (chr(65 + s), f // 1000, pol(p), words.get(o, o)) for s, f, p, o in tried)
	return False, tr(N_("no lock on %(position)s (tried: %(tried)s); a scan in standby may still work")) % {
		"position": pos_text, "tried": text}


def result_entry(requested, reported, tsid=-1, onid=-1):
	"""The transponder to record for a locked tune, or None when the tuner locked on another carrier.

	Frequency, symbol rate, polarisation, position and the stream selection (MIS/PLS/T2MI) are the requested values
	(the tuner's frequency includes the LNB drift); FEC, system, modulation, rolloff and pilot are what the
	demodulator reports when it reports a definite value, because a DVB-S2 demodulator also locks with a wrong or
	automatic FEC in the request."""
	out = dict(requested)
	rep = reported or {}
	if requested.get("type", 0) != SATELLITE_TYPE:
		return _network_entry(out, rep, tsid, onid)
	freq = rep.get("frequency")
	if freq:
		allowed = max(3000, requested["symbol_rate"] // 2000)  # kHz: half the symbol rate, at least 3 MHz
		if abs(freq - requested["frequency"]) > allowed:
			return None
	for key, rkey in (("fec", "fec_inner"), ("system", "system"), ("modulation", "modulation"), ("rolloff", "rolloff"), ("pilot", "pilot")):
		v = rep.get(rkey)
		if v is None or v < 0:
			continue
		if key == "fec" and v in (FEC_AUTO, FEC_NONE):
			continue
		if key in ("rolloff", "pilot") and v > 2:
			continue
		out[key] = v
	out["tsid"], out["onid"] = (tsid, onid) if tsid is not None and tsid >= 0 and onid is not None and onid >= 0 else (-1, -1)
	return out


def _network_entry(out, rep, tsid, onid):
	"""result_entry of a cable or terrestrial transponder: the frequency of the list, what the tuner reports for the rest."""
	freq = rep.get("frequency")
	if isinstance(freq, int) and freq > 0 and abs(freq - out["frequency"]) > 4 * NETWORK_TOLERANCE[out["type"]]:
		return None
	if out["type"] == CABLE_TYPE:
		names = {"modulation": "modulation", "fec": "fec_inner"}
	else:
		names = {k: k for k in ("bandwidth", "constellation", "code_rate_hp", "code_rate_lp", "guard_interval", "transmission_mode", "system", "plp_id")}
		names["hierarchy"] = "hierarchy_information"
	for key, name in names.items():
		v = rep.get(name)
		if isinstance(v, int) and v >= 0 and not (key == "fec" and v in (FEC_AUTO, FEC_NONE)):
			out[key] = v
	out["tsid"], out["onid"] = (tsid, onid) if tsid is not None and tsid >= 0 and onid is not None and onid >= 0 else (-1, -1)
	return out


MEASURED_KEYS = ("constellation", "code_rate_hp", "code_rate_lp", "guard_interval", "transmission_mode")  # of a terrestrial signal


def with_provider_system(entry, requested, reported, row):
	"""A terrestrial result with the system (and the PLP) the provider broadcasts in it (row: its own row, or None), when the tuner
	measured nothing: some drivers lock a DVB-T2 signal also when DVB-T is asked, and repeat what they were asked."""
	rep = reported or {}
	if entry["type"] != TERRESTRIAL_TYPE or not row or row.get("sys") not in (0, SYSTEM_DVB_T2):
		return entry
	if any(isinstance(rep.get(k), int) and rep[k] >= 0 and rep[k] != requested[k] for k in MEASURED_KEYS):
		return entry
	return dict(entry, system=row["sys"], plp_id=row.get("plp", entry["plp_id"]) if row["sys"] == SYSTEM_DVB_T2 else 0)


def network_line(tp):
	"""The lamedb5 line of a cable or terrestrial transponder (lib/dvb/db.cpp)."""
	ids = "%04x:%04x" % (max(tp.get("tsid", -1), 0) & 0xFFFF, max(tp.get("onid", -1), 0) & 0xFFFF)
	if tp["type"] == CABLE_TYPE:
		return "t:ffff0000:%s,c:%d:%d:2:%d:%d:0:%d" % (ids, tp["frequency"], tp["symbol_rate"], tp["modulation"], tp["fec"], tp["system"])
	return "t:eeee0000:%s,t:%d:%d:%d:%d:%d:%d:%d:%d:2:0:%d:%d" % (ids, tp["frequency"], BANDWIDTH_ENUM.get(tp["bandwidth"], 3),
		tp["code_rate_hp"], tp["code_rate_lp"], tp["constellation"], tp["transmission_mode"], tp["guard_interval"], tp["hierarchy"],
		max(tp["system"], 0), max(tp["plp_id"], 0))


def namespace(tp):
	"""A dvb namespace in the style of enigma2 (position << 16 plus a frequency/polarisation hash); always with the
	hash, so that transponders without a valid tsid/onid stay apart. The file is not meant to be loaded by enigma2."""
	return ((tp["orbital_position"] & 0xFFFF) << 16) | ((tp["frequency"] // 1000) & 0x7FFF) | ((tp["polarisation"] & 1) << 15)


def lamedb5_line(tp):
	"""A lamedb5 transponder line exactly as enigma2 writes it (lib/dvb/db.cpp)."""
	if tp.get("type", 0) != SATELLITE_TYPE:
		return network_line(tp)
	pos = tp["orbital_position"]
	pos = pos - 3600 if pos > 1800 else pos
	tsid, onid = tp.get("tsid", -1), tp.get("onid", -1)
	line = "t:%08x:%04x:%04x,s:%d:%d:%d:%d:%d:%d:%d" % (namespace(tp), max(tsid, 0) & 0xFFFF, max(onid, 0) & 0xFFFF,
		tp["frequency"], tp["symbol_rate"], tp["polarisation"], tp["fec"], pos, tp.get("inversion", 2), 0)
	if tp["system"] == SYSTEM_DVB_S2:
		line += ":%d:%d:%d:%d" % (tp["system"], tp["modulation"], tp.get("rolloff", 0), tp.get("pilot", 2))
		if tp["is_id"] != NO_STREAM_ID or (tp["pls_code"] & 0x3FFFF) != 0 or (tp["pls_mode"] & 3) != PLS_GOLD:
			line += ",MIS/PLS:%d:%d:%d" % (tp["is_id"], tp["pls_code"] & 0x3FFFF, tp["pls_mode"] & 3)
		if tp["t2mi_plp_id"] != NO_T2MI_PLP:
			line += ",T2MI:%d:%d" % (tp["t2mi_plp_id"], tp["t2mi_pid"])
	return line


def format_scan(results):
	"""The scan result as a lamedb5-style file: the standard header and one t: line per locked transponder (no
	services), sorted, without a date, so the same result gives the same bytes."""
	lines = ["eDVB services /5/", "# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS"]
	seen = set()
	for tp in sorted(results, key=lambda t: (t.get("type", 0), t.get("orbital_position", 0), t["frequency"],
			t.get("polarisation", 0), t.get("is_id", 0), t.get("t2mi_plp_id", 0), t.get("plp_id", 0))):
		line = lamedb5_line(tp)
		if line not in seen:
			seen.add(line)
			lines.append(line)
	return "\n".join(lines) + "\n"


def received_at(scan_text):
	"""Where the transponders of a scan file are: the positions ("19.2E"), "cable" and "terrestrial"."""
	out = set()
	for line in scan_text.splitlines():
		m = re.match(r"t:[^,]*,([sct]):(.*)", line)
		if not m:
			continue
		if m.group(1) != "s":
			out.add("cable" if m.group(1) == "c" else "terrestrial")
			continue
		try:
			out.add(format_position(int(m.group(2).split(",")[0].split(":")[4]) % 3600))
		except (IndexError, ValueError):
			continue
	return out


def silent_positions(checked, scan_text, last_text):
	"""The checked positions where this scan (scan_text) received nothing and the last good one (last_text) did; all of them
	when it received nothing at all. A loose cable, snow or a broken LNB: the scan does not count, so that it does not take
	the place of the last good one. A position that was never received is a normal result (no LNB for it)."""
	now, before = received_at(scan_text), received_at(last_text)
	return [p for p in checked if p not in now and (not now or p in before)]


# --- the transponder check as a state machine -------------------------------------------------------------------

# --- signal values and dishes -------------------------------------------------------------------------------------
#
# The transponder check keeps what the tuner reports for every transponder it tunes (enigma2 getFrontendStatus), and the
# description of an upload (format 2) gives the size of every dish (docs/how-it-works/signal-values.md, "Signal values of receiver
# scans"). The generator reads them in dvbgen/signal.py; REQUIRED_SNR is the same table (a test keeps them equal).

SIGNAL_FILE_FORMAT = 1
NO_VALUE = 0x12345678  # what enigma2 reports for a value the tuner does not give (iFrontendInformation)
# The dish sizes of the dropdown (the value stored) and their labels; "unknown" is "Don't know", a valid choice.
DISH_SIZES = ("45", "60", "65-70", "75-80", "85-90", "100", "120", ">120", "unknown")
MULTIFEED_SPAN = 160  # tenths of a degree: positions of one tuner this close together are one (multifeed) dish

# The SNR (Es/N0, dB) a carrier needs by (system, modulation, fec) in enigma2's values: DVB-S2 ETSI EN 302 307-1 table
# 13 (ideal, normal frames); DVB-S ETSI EN 300 421 table 2 (Eb/N0 1/2 4.5, 2/3 5.0, 3/4 5.5, 5/6 6.0, 7/8 6.4 dB,
# as Es/N0 = Eb/N0 + 10 log10(2 R 188/204)). See dvbgen/signal.py.
REQUIRED_SNR = {
	(0, 1, 1): 4.15, (0, 1, 2): 5.89, (0, 1, 3): 6.91, (0, 1, 4): 7.86, (0, 1, 5): 8.48,
	(1, 1, 1): 1.0, (1, 1, 7): 2.23, (1, 1, 2): 3.1, (1, 1, 3): 4.03, (1, 1, 8): 4.68, (1, 1, 4): 5.18, (1, 1, 6): 6.2, (1, 1, 9): 6.42,
	(1, 2, 7): 5.5, (1, 2, 2): 6.62, (1, 2, 3): 7.91, (1, 2, 4): 9.35, (1, 2, 6): 10.69, (1, 2, 9): 10.98,
	(1, 4, 2): 8.97, (1, 4, 3): 10.21, (1, 4, 8): 11.03, (1, 4, 4): 11.61, (1, 4, 6): 12.89, (1, 4, 9): 13.13,
	(1, 5, 3): 12.73, (1, 5, 8): 13.64, (1, 5, 4): 14.28, (1, 5, 6): 15.69, (1, 5, 9): 16.05,
}
WEAK_MARGIN = 3.0  # dB: transponders with less margin are listed after a scan (help to point the dish)
WEAK_SHOWN = 10


def required_snr(tp):
	"""The SNR (dB) the carrier of tp (a dict with system, modulation, fec) needs, or None when not known."""
	system = tp.get("system", 0)
	modulation = (tp.get("modulation") or 1) if system == 0 else tp.get("modulation")
	return REQUIRED_SNR.get((system, modulation, tp.get("fec")))


def signal_sample(status):
	"""{snr (dB), sig (%), ber} of a getFrontendStatus dict; a value the tuner does not report is left out."""
	out = {}
	snr = status.get("tuner_signal_quality_db")
	if isinstance(snr, int) and not isinstance(snr, bool) and snr != NO_VALUE and 0 < snr <= 5000:
		out["snr"] = round(snr / 100.0, 1)
	power = status.get("tuner_signal_power")
	if isinstance(power, int) and not isinstance(power, bool) and power != NO_VALUE and 0 <= power <= 65535:
		out["sig"] = int(round(power * 100 / 65535.0))
	ber = status.get("tuner_bit_error_rate")
	if isinstance(ber, int) and not isinstance(ber, bool) and ber != NO_VALUE and 0 <= ber < 2 ** 32:
		out["ber"] = ber
	return out


def has_signal(status):
	"""Whether the tuner measures anything: SNR (dB or relative) or strength above 0. No bit errors say nothing."""
	values = [status.get("tuner_signal_" + key) for key in ("quality_db", "quality", "power")]
	return any(isinstance(v, int) and not isinstance(v, bool) and v > 0 and v != NO_VALUE for v in values)


def _median(values):
	values = sorted(values)
	if not values:
		return None
	mid = len(values) // 2
	return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2.0


def signal_entry(tp, samples, locked):
	"""One entry of "signal" in the description: the tuned transponder (requested values, position as lamedb5 stores
	it: west negative) and the median of what the tuner reported while it was locked (not locked: the last report).
	None for a transponder without position, frequency, polarisation or symbol rate."""
	if any(k not in tp for k in ("orbital_position", "frequency", "polarisation", "symbol_rate")):
		return None
	pos = tp["orbital_position"]
	entry = {"pos": pos - 3600 if pos > 1800 else pos, "freq": tp["frequency"], "pol": tp["polarisation"],
		"sr": tp["symbol_rate"], "lock": 1 if locked else 0}
	if tp.get("is_id", NO_STREAM_ID) != NO_STREAM_ID:
		entry["isid"] = tp["is_id"]
	if tp.get("t2mi_plp_id", NO_T2MI_PLP) != NO_T2MI_PLP:
		entry["plp"] = tp["t2mi_plp_id"]
	used = samples if locked else samples[-1:]
	for key in ("snr", "sig", "ber"):
		values = [x[key] for x in used if key in x]
		if values:
			value = _median(values)
			entry[key] = round(value, 1) if key == "snr" else int(round(value))
	return entry


def margin(entry, tp):
	"""SNR of a locked entry minus the SNR its carrier needs (tp: the locked result with fec, system, modulation)."""
	need = required_snr(tp)
	if not entry.get("lock") or "snr" not in entry or need is None:
		return None
	return round(entry["snr"] - need, 1)


def weak_transponders(check_signal, limit=WEAK_MARGIN):
	"""[(position text, frequency MHz, polarisation letter, margin)] of the locked transponders with less than limit dB
	margin, weakest first: the lines to look at when pointing the dish. check_signal: [(entry, result)]."""
	out = []
	for entry, result in check_signal:
		m = margin(entry, result or {})
		if m is not None and m < limit:
			out.append((format_position(entry["pos"] % 3600), entry["freq"] // 1000, "HVLR"[entry["pol"] & 3], m))
	return sorted(out, key=lambda w: (w[3], w[0], w[1]))


def tuner_name(description):
	"""The name the driver gives a tuner ("Vuplus DVB-S NIM(AVL6222)") as an upload may hold it: other characters left
	out, at most 40; '' when nothing is left."""
	text = re.sub(r"[^A-Za-z0-9 ()./_+-]+", " ", str(description or ""))
	return re.sub(r"^[^A-Za-z0-9]+", "", re.sub(r" {2,}", " ", text))[:40].strip()


def format_signal(entries, scan_text, tuner="", si=()):
	"""The signal file next to scan.lamedb5: the entries and the SHA-256 of the scan they belong to (an upload only
	sends them with that same scan). tuner: the tuner of the whole scan (a full scan has no entries). si: what
	the providers broadcast about the transponders of the scan (si.py)."""
	import hashlib
	return json.dumps({**({"tuner": tuner} if tuner else {}), **({"si": list(si)} if si else {}), "format": SIGNAL_FILE_FORMAT, "scan_sha256": hashlib.sha256(scan_text.encode("utf-8")).hexdigest(),
		"signal": sorted(entries, key=lambda e: (e["pos"], e["freq"], e["pol"], e.get("isid", -1), e.get("plp", -1)))},
		separators=(",", ":")) + "\n"


def derive_dishes(tuners):
	"""The dishes of the box from its tuner configuration. tuners: [{"slot", "positions" (fixed), "rotor" (positions
	through a positioner)}]. A positioner is one dish; the fixed positions of one tuner within MULTIFEED_SPAN of each
	other are one (multifeed) dish; dishes that share a position (loop-through, "equal to", unicable, several tuners on
	one LNB) are one dish. -> [{"positions": sorted, "motor": bool}], in order of the first position."""
	groups = []  # [set of positions, motor]
	for tuner in tuners:
		rotor = sorted(set(tuner.get("rotor") or ()))
		if rotor:
			groups.append([set(rotor), True])
		fixed = sorted(set(tuner.get("positions") or ()) - set(rotor), key=lambda p: (p - 3600 if p > 1800 else p))
		current = []
		for p in fixed:
			signed = p - 3600 if p > 1800 else p
			if current and signed - (current[0] - 3600 if current[0] > 1800 else current[0]) > MULTIFEED_SPAN:
				groups.append([set(current), False])
				current = []
			current.append(p)
		if current:
			groups.append([set(current), False])
	merged = True
	while merged:
		merged = False
		for i in range(len(groups)):
			for j in range(i + 1, len(groups)):
				if groups[i][1] == groups[j][1] and groups[i][0] & groups[j][0]:
					groups[i][0] |= groups[j][0]
					del groups[j]
					merged = True
					break
			if merged:
				break
	out = [{"positions": sorted(g[0], key=lambda p: (p - 3600 if p > 1800 else p)), "motor": g[1]} for g in groups]
	return sorted(out, key=lambda d: (d["motor"], d["positions"][0] - 3600 if d["positions"][0] > 1800 else d["positions"][0]))


def dish_key(dish):
	"""A stable key of a dish: its positions (and m for a motor), e.g. "130,192,235,282" or "m:-50,130"."""
	signed = [p - 3600 if p > 1800 else p for p in dish["positions"]]
	return ("m:" if dish.get("motor") else "") + ",".join(str(p) for p in signed)


def parse_dishes(text):
	"""The saved dish sizes ("dishes" in [upload]: "130,192,235,282=75-80;m:-50=unknown") -> {key: size}."""
	out = {}
	for part in (text or "").split(";"):
		key, _sep, size = part.strip().rpartition("=")
		if key and size in DISH_SIZES and re.fullmatch(r"(m:)?-?\d{1,4}(,-?\d{1,4})*", key):
			out[key] = size
	return out


DISH_UNCHOSEN = "?"  # a dish of the box whose size is not chosen yet: the upload waits (channel_lists_update.py)


def format_dishes(sizes, keys=()):
	"""{key: size} -> the text of "dishes"; keys: every dish of the box, a dish without a size is saved as "key=?"."""
	chosen = {k: v for k, v in sizes.items() if v in DISH_SIZES}
	chosen.update({k: DISH_UNCHOSEN for k in keys if k not in chosen})
	return ";".join("%s=%s" % (k, v) for k, v in sorted(chosen.items()))


def fill_dishes(text, derived):
	"""The saved "dishes", or when none are saved (the settings were made on the phone page or the command line only)
	every dish of the tuner setup (derived: derive_dishes) as not chosen ("key=?"), so that an upload waits for a choice
	per dish ("Don't know" is one) instead of going without dishes. No dishes derived: text as it is."""
	if dish_keys(text) or not derived:
		return text or ""
	return format_dishes({}, [dish_key(d) for d in saved_layout("", derived)])


def dish_keys(text):
	"""Every dish key of the saved "dishes", chosen or not ("key=?"), in the saved order."""
	out = []
	for part in (text or "").split(";"):
		key, _sep, _size = part.strip().rpartition("=")
		if key and re.fullmatch(r"(m:)?-?\d{1,4}(,-?\d{1,4})*", key) and key not in out:
			out.append(key)
	return out


def dish_positions(key):
	"""(positions west negative, motor) of a dish key."""
	motor = key.startswith("m:")
	return [int(p) for p in (key[2:] if motor else key).split(",")], motor


def _signed(p):
	return p - 3600 if p > 1800 else p


def _signed_dish(d):
	return {"positions": sorted(_signed(p) for p in d["positions"]), "motor": bool(d.get("motor"))}


def valid_layout(dishes, derived):
	"""Whether dishes put every position of the tuner setup (derived: derive_dishes) on exactly one dish, the motor
	positions on the motor dishes as derived, and nothing else."""
	fixed = sorted(_signed(p) for d in derived if not d.get("motor") for p in d["positions"])
	mine = sorted(p for d in dishes if not d.get("motor") for p in (_signed(x) for x in d["positions"]))
	motors = sorted(dish_key(d) for d in derived if d.get("motor"))
	return mine == fixed and sorted(dish_key(d) for d in dishes if d.get("motor")) == motors and all(d["positions"] for d in dishes)


def saved_layout(text, derived):
	"""The dishes as saved ("dishes" in [upload]: the layout chosen by hand, or the one derived before) while they fit
	the tuner setup; else the derived dishes (the tuner setup changed). Positions west negative."""
	saved = []
	for key in dish_keys(text):
		positions, motor = dish_positions(key)
		saved.append({"positions": sorted(positions), "motor": motor})
	if saved and valid_layout(saved, derived):
		return _ordered(saved)
	return _ordered([_signed_dish(d) for d in derived])


def _ordered(dishes):
	return sorted(dishes, key=lambda d: (d["motor"], d["positions"][0]))


def choice_of(dishes):
	"""{position: dish number (1, 2, ...)} of the dishes without a motor, in their order."""
	out = {}
	for n, d in enumerate([d for d in _ordered([_signed_dish(x) for x in dishes]) if not d["motor"]], 1):
		for p in d["positions"]:
			out[p] = n
	return out


def layout_from_choice(choice, derived):
	"""The dishes when every position without a motor is on the dish with the number chosen for it (choice:
	{position: number}), plus the motor dishes as derived. Numbers that are not used leave no empty dish."""
	groups = {}
	for p, n in choice.items():
		groups.setdefault(n, []).append(_signed(p))
	dishes = [{"positions": sorted(ps), "motor": False} for _n, ps in sorted(groups.items())]
	return _ordered(dishes + [_signed_dish(d) for d in derived if d.get("motor")])


# --- tuners and positioners -------------------------------------------------------------------------------------

def choose_slots(slots, rotor_slots, allow_positioner):
	"""Which tuners to try for a position, in order. slots: the tuners that can receive the position; rotor_slots:
	those that only reach it through a positioner. Without allow_positioner a positioner is never used.
	-> (slots, reason): reason is SKIPPED_POSITIONER when only positioner tuners can receive it, else ''."""
	slots = list(slots)
	rotor = set(rotor_slots or ())
	direct = [s for s in slots if s not in rotor]
	if allow_positioner:
		return direct + [s for s in slots if s in rotor], ""
	if direct:
		return direct, ""
	return [], SKIPPED_POSITIONER if slots else ""


def lock_timeouts(settings, on_positioner):
	"""-> (lock timeout, lock timeout of the first transponder): the dish may need a minute to turn."""
	lock = settings["lock_timeout"]
	return lock, max(lock, POSITIONER_LOCK_TIMEOUT) if on_positioner else lock


# --- what the image offers ----------------------------------------------------------------------------------------

# The enigma2 functions each part needs. The plugin probes them at start (True, False or None = could not tell);
# only a clearly missing function switches a part off, so an image that hides a name does not lose the scan.
FEATURES = {
	"raw_channel": "eDVBResourceManager.allocateRawChannel",
	"tsid_onid": "requestTsidOnid / receivedTsidOnid of a raw channel",
	"fe_params": "eDVBFrontendParametersSatellite with is_id, pls_mode, pls_code, t2mi_plp_id and t2mi_pid",
	"component_scan": "eComponentScan with scanNetworkSearch",
	"nimmanager": "nimmanager.getTransponders and getNimListForSat",
	"restart": "quitMainloop",
	"provider_text": "reserveDemux of a raw channel (what the provider broadcasts about a transponder)",
}
OPTIONAL_FEATURES = ("provider_text",)  # a scan is complete without them
NEEDS = {
	"scan": ("raw_channel", "fe_params", "nimmanager"),  # without tsid/onid the check still works (no tsid/onid)
	"full": ("component_scan", "fe_params", "nimmanager"),
	"restart": ("restart",),
}


def missing_for(part, available):
	"""The enigma2 functions part ("scan", "full", "restart") needs that are clearly missing. -> list of texts."""
	return [FEATURES[f] for f in NEEDS[part] if available.get(f) is False]


def unavailable_text(part, available):
	"""A short message for the status and the setup screen, or '' when part can run."""
	missing = missing_for(part, available)
	if not missing:
		return ""
	what = {"scan": N_("the quick scan"), "full": N_("the full scan"), "restart": N_("restarting the GUI")}[part]
	return Message(N_("%(what)s is not available on this image (missing: %(missing)s)"), what=Message(what), missing="; ".join(missing))


class TransponderCheck:
	"""Tunes the transponders of one position one after another. The plugin tunes and polls; this decides.

		check = TransponderCheck(transponders, lock_timeout, tsid_timeout)
		tp = check.start(now)                         # tune tp
		action = check.poll(tuner_state, now, reported)   # every ~200 ms
			"wait"           keep polling
			"request_tsid"   ask the raw channel for tsid/onid, then call got_tsid() (which gives the next action); keep polling
			"tune"           tune check.current
			"done"           all transponders checked; results in check.results

	t2: the tuner can receive DVB-T2. enigma2 tunes a terrestrial transponder with the system "DVB-T or T2" as DVB-T; when that
	is not received it is tuned once more, as DVB-T2 (check.current has that system), before it counts as failed. Not twice
	when another line of that frequency has locked as DVB-T2: then only as DVB-T2.

	A driver can say "locked" where there is nothing, for example right after the tuner was switched to another reception. So a
	cable or terrestrial lock counts only with a TSID (from the SDT or the provider's row), or with a signal the tuner measures.
	A driver that never gives signal values keeps every transponder with a TSID. A lock that is gone when the waiting ends
	counts only when it gave an ID.
	"""

	def __init__(self, transponders, lock_timeout=6, tsid_timeout=4, first_lock_timeout=None, si_timeout=0, t2=False):
		self.transponders = list(transponders)
		self.lock_timeout = lock_timeout
		self.first_lock_timeout = lock_timeout if first_lock_timeout is None else first_lock_timeout
		self.tsid_timeout = tsid_timeout
		self.index = -1
		self.results = []
		self.failed = []
		self.other_carrier = []
		self.unproven = []  # tuned with a lock that does not count; also in failed, unless the second try succeeded
		self.current = None
		self.phase = "idle"
		self.since = 0
		self.reported = None
		self.locked = False  # what the tuner said in the last poll
		self.tsid = self.onid = -1
		# Signal values (signal_entry): per tuned transponder (entry, locked result or None); the samples of the tune.
		self.signal = []
		self.samples = []
		self.last_sample = {}
		# What the provider broadcasts (si.py): with a reader running (si_wait, set by the plugin after the lock) a locked
		# transponder waits for its own row (got_si), at most si_timeout seconds after the lock.
		self.si_timeout = si_timeout
		self.si_wait = False
		self.si_row = None
		self.si = []
		self.locked_at = 0
		self.t2 = t2
		self.as_t2 = False  # the system of the current transponder is open and it is tuned as DVB-T2
		self.t2_frequencies = set()  # on which DVB-T2 was received

	def start(self, now):
		return self._next(now)

	def _next(self, now):
		self.index += 1
		self.as_t2 = False
		if self.index >= len(self.transponders):
			self.current = None
			self.phase = "done"
			return None
		tp = self.transponders[self.index]
		return self._tune_t2(now) if self._system_open(tp) and tp["frequency"] in self.t2_frequencies else self._tune(tp, now)

	def _system_open(self, tp):
		return self.t2 and tp.get("type") == TERRESTRIAL_TYPE and tp["system"] == SYSTEM_DVB_T_T2

	def second_tries_left(self):
		"""How many times at most a transponder still to come, or the current one, is tuned a second time."""
		return sum(self._system_open(tp) for tp in self.transponders[max(self.index, 0) + self.as_t2:])

	def _tune_t2(self, now):
		self.as_t2 = True
		return self._tune(dict(self.transponders[self.index], system=SYSTEM_DVB_T2), now)

	def _tune(self, tp, now):
		self.reported = None
		self.tsid = self.onid = -1
		self.samples = []
		self.last_sample = {}
		self.signal_seen = False
		self.si_wait = False
		self.si_row = None
		self.current = tp
		self.phase = "tuning"
		self.since = now
		return self.current

	def _not_received(self, now, listed):
		"""The current transponder is not received: once more as DVB-T2 when its system is open, else it goes on the list."""
		tp = self.transponders[self.index]
		if self._system_open(tp) and not self.as_t2:
			self._tune_t2(now)
			return "tune"
		listed.append(tp)
		self._keep_signal(signal_entry(tp, self.samples or [self.last_sample], False), None)
		return "tune" if self._next(now) is not None else "done"

	def _proven(self):
		return self.current.get("type", SATELLITE_TYPE) == SATELLITE_TYPE or self.tsid >= 0 or self.signal_seen or self.si_row is not None

	def _finish_locked(self, now):
		wait = self.si_timeout if self.si_wait else 0 if self._proven() else PROOF_TIMEOUT
		if now - self.locked_at < wait:
			self.phase = "si"
			return "wait"
		if self.tsid < 0 and self.si_row is not None:
			self.tsid, self.onid = self.si_row["tsid"], self.si_row["onid"]
		if self.tsid < 0 and not self.locked:
			return self._not_received(now, self.failed)
		if not self._proven():
			self.unproven.append(self.current)
			return self._not_received(now, self.failed)
		entry = result_entry(self.current, self.reported, self.tsid, self.onid)
		if entry is None:
			return self._not_received(now, self.other_carrier)
		row = self.si_row
		if row is not None and self.tsid in (-1, row["tsid"]) and self.onid in (-1, row["onid"]):
			self.si.append(row)
			entry = with_provider_system(entry, self.current, self.reported, row)
		self.results.append(entry)
		if entry.get("type") == TERRESTRIAL_TYPE and entry["system"] == SYSTEM_DVB_T2:
			self.t2_frequencies.add(entry["frequency"])
		self._keep_signal(signal_entry(self.current, self.samples or [self.last_sample], True), entry)
		return "tune" if self._next(now) is not None else "done"

	def _keep_signal(self, entry, result):
		if entry is not None:
			self.signal.append((entry, result))

	def poll(self, tuner_state, now, reported=None, status=None):
		"""status: the getFrontendStatus dict of this poll (signal values; optional)."""
		if self.phase == "done":
			return "done"
		self.locked = tuner_state == "LOCKED"
		if status is not None and self.phase in ("tuning", "tsid", "si"):
			sample = signal_sample(status)
			self.last_sample = sample
			self.signal_seen = self.signal_seen or tuner_state == "LOCKED" and has_signal(status)
			if tuner_state == "LOCKED" and sample:
				self.samples.append(sample)
		if self.phase == "tuning":
			if tuner_state == "LOCKED":
				self.reported = reported
				self.locked_at = now
				if self.tsid_timeout > 0:
					self.phase = "tsid"
					self.since = now
					return "request_tsid"
				return self._finish_locked(now)
			timeout = self.first_lock_timeout if self.index == 0 else self.lock_timeout
			if tuner_state in ("FAILED", "LOSTLOCK") or now - self.since >= timeout:
				return self._not_received(now, self.failed)
			return "wait"
		if self.phase == "tsid":
			if now - self.since >= self.tsid_timeout:
				return self._finish_locked(now)  # locked without tsid/onid (e.g. no SDT): still received
			return "wait"
		if self.phase == "si":
			return self._finish_locked(now)
		return "wait"

	def got_tsid(self, tsid, onid, now):
		"""The answer of the raw channel (-1: none). It can also come after tsid_timeout, while the check still waits for the
		text of the provider. -> the next action ("wait", "tune" or "done"), or None when no tsid/onid was awaited."""
		if self.phase not in ("tsid", "si"):
			return None
		if tsid >= 0:
			self.tsid, self.onid = tsid, onid
		return self._finish_locked(now)

	def got_si(self, row):
		"""The provider's row of this transponder (None: the reading ended without one): no more waiting for it."""
		self.si_row, self.si_wait = row, False

	def progress(self):
		return max(self.index, 0), len(self.transponders)


# --- frequencies a provider names that are not in the list --------------------------------------------------------

BANDS = (4900000, 14500000)  # kHz: the ends of C and Ku band; a dish only gets what its LNB is for


def _band(frequency):
	return sum(frequency > end for end in BANDS)


def tried_key(row):
	return "%d:%d:%d" % (row["pos"], round(row["freq"] / 1000), row["pol"])


def new_frequencies(pos, listed, rows, tried, limit):
	"""The transponders to try on position pos that providers name (rows: si.Reader.announced) and that are on no carrier of
	the list (listed: tune_list): on this position, in a band and polarisation the list has there. Tried before (tried:
	{tried_key: time}): the longest ago first, never tried first of all. -> at most limit dicts to tune, as in tune_list."""
	position = pos - 3600 if pos > 1800 else pos
	known = {(_band(tp["frequency"]), tp["polarisation"]) for tp in listed}
	found = {}
	for row in rows:
		if row.get("type") != "s" or abs(row["pos"] - position) > 5 or not 1000000 <= row["sr"] <= 60000000 \
				or (_band(row["freq"]), row["pol"]) not in known or "isid" in row:
			continue
		if any(tp["polarisation"] == row["pol"] and abs(tp["frequency"] - row["freq"]) <= max(3000, tp["symbol_rate"] // 2000, row["sr"] // 2000)
				for tp in listed):
			continue
		row = dict(row, pos=position)
		found.setdefault(tried_key(row), row)
	order = sorted(found, key=lambda k: (tried.get(k, 0), found[k]["pol"], found[k]["freq"]))
	return [{"type": 0, "frequency": r["freq"], "symbol_rate": r["sr"], "polarisation": r["pol"], "fec": r["fec"], "system": r["sys"],
		"modulation": r["mod"] or 1, "inversion": 2, "rolloff": 0, "pilot": 2, "is_id": NO_STREAM_ID, "pls_mode": PLS_GOLD, "pls_code": 0,
		"t2mi_plp_id": NO_T2MI_PLP, "t2mi_pid": T2MI_DEFAULT_PID, "orbital_position": pos} for r in (found[k] for k in order[:max(0, limit)])]


def network_key(kind, frequency):
	return "%s:%d" % ("c" if kind == CABLE_TYPE else "t", round(frequency / NETWORK_TOLERANCE[kind]))


def _possible(row):
	"""Whether a cable or terrestrial row names a frequency (and symbol rate) that can exist: a network can broadcast
	nonsense, and enigma2 ends the scan with an error on a value it has no room for."""
	if row.get("type") == "c":
		return 40000 <= row.get("freq", 0) <= 1100000 and 1000000 <= row.get("sr", 0) <= 7500000  # kHz
	return row.get("type") == "t" and 40000000 <= row.get("freq", 0) <= 900000000  # Hz


def new_t2(listed, rows):
	"""How many frequencies the network names as DVB-T2 that are not in the list (listed: also what was left out of it)."""
	return len({network_key(TERRESTRIAL_TYPE, row["freq"]) for row in rows
		if row.get("type") == "t" and _possible(row) and row["sys"] == SYSTEM_DVB_T2 and not _in_list(listed, row["freq"])})


def _in_list(listed, frequency):
	return any(abs(tp["frequency"] - frequency) <= NETWORK_TOLERANCE[tp["type"]] for tp in listed)


def new_networks(listed, rows, tried, limit, t2=True):
	"""new_frequencies for cable and terrestrial: the frequencies the network names that are not in the list of the
	provider or region set in the tuner. t2: the tuner can receive DVB-T2, else what is named as DVB-T2 is left out."""
	if not listed:
		return []
	kind = listed[0]["type"]
	found = {}
	for row in rows:
		if row.get("type") != ("c" if kind == CABLE_TYPE else "t") or not _possible(row) or _in_list(listed, row["freq"]):
			continue
		if kind == TERRESTRIAL_TYPE and not t2 and row["sys"] == SYSTEM_DVB_T2:
			continue
		found.setdefault(network_key(kind, row["freq"]), row)
	out = []
	hertz = {v: k for k, v in BANDWIDTH_ENUM.items()}
	for k in sorted(found, key=lambda k: (tried.get(k, 0), found[k]["freq"]))[:max(0, limit)]:
		r = found[k]
		if kind == CABLE_TYPE:
			values = (kind, r["freq"], r["sr"], r["mod"], r["fec"], 2, listed[0]["system"])
		else:
			values = (kind, r["freq"], hertz.get(r.get("bw"), listed[0]["bandwidth"]), r.get("con", 3), r.get("hp", 5), r.get("lp", 5),
				r.get("gi", 4), r.get("tm", 2), r.get("hi", 4), 2, r["sys"], r.get("plp", 0))
		out.append(dict(zip(CABLE_KEYS if kind == CABLE_TYPE else TERRESTRIAL_KEYS, values)))
	return out


def tried_now(tried, transponders, now, keep=400 * 86400):
	"""tried with these transponders tried now, without what was tried more than keep seconds ago."""
	out = {k: t for k, t in tried.items() if isinstance(t, (int, float)) and now - t < keep}
	for tp in transponders:
		if tp["type"] != SATELLITE_TYPE:
			out[network_key(tp["type"], tp["frequency"])] = int(now)
			continue
		pos = tp["orbital_position"]
		out[tried_key({"pos": pos - 3600 if pos > 1800 else pos, "freq": tp["frequency"], "pol": tp["polarisation"]})] = int(now)
	return out


# --- state of the last runs -------------------------------------------------------------------------------------

def load_state(path):
	try:
		with open(path, encoding="utf-8") as file:
			data = json.load(file)
		return data if isinstance(data, dict) else {}
	except (OSError, ValueError):
		return {}


# --- full scan: backup and restore of the channel list ----------------------------------------------------------
#
# A full scan uses enigma2's own service scan (eComponentScan with the network search), which always writes its result
# into lamedb/lamedb5, lcndb and the LastScanned bouquets. Before it starts, those files are copied to RESTORE_DIR with
# their md5 sums and a marker file is written; afterwards (or after an abort, or on the next start after a crash) the
# copies are put back, files the scan created are removed and the md5 sums are checked before the marker goes.

ETC = "/etc/enigma2"
RESTORE_DIR = os.path.join(WORKDIR, "restore")
MARKER = "restore-pending"
MD5_LIST = "md5sums.json"
FIXED_FILES = ("lamedb", "lamedb5", "lcndb", "bouquets.tv", "bouquets.radio")


def channel_files(etc):
	"""The files of the channel list that a service scan can change: lamedb, lamedb5, lcndb, bouquets.tv/.radio and
	every userbouquet.*."""
	names = []
	for name in sorted(os.listdir(etc)):
		if (name in FIXED_FILES or name.startswith("userbouquet.")) and os.path.isfile(os.path.join(etc, name)) \
				and not os.path.islink(os.path.join(etc, name)):
			names.append(name)
	return names


def md5_of(path):
	import hashlib
	h = hashlib.md5(usedforsecurity=False)  # a checksum of the backup, not for security
	with open(path, "rb") as f:  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		for block in iter(lambda: f.read(65536), b""):
			h.update(block)
	return h.hexdigest()


def restore_pending(restore_dir=RESTORE_DIR):
	return os.path.exists(os.path.join(restore_dir, MARKER))


def fsync_dir(path):
	"""Makes a rename or a new file in path survive a power cut (UBIFS/JFFS2 and ext4 alike)."""
	try:
		fd = os.open(path, os.O_RDONLY)  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except OSError:
		pass


def _replace(path, blocks, like):
	"""Writes blocks to path through a temporary file (path is replaced in one step), with the mode of the file like. When
	that fails (a full flash) nothing of the temporary file stays."""
	tmp = path + ".channellistsupdate-tmp"
	try:
		with open(tmp, "wb") as f:  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
			for block in blocks:
				f.write(block)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(tmp, os.stat(like).st_mode & 0o777)  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		os.replace(tmp, path)  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
	except BaseException:
		try:
			os.remove(tmp)  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		except OSError:
			pass
		raise


def copy_file(src, dst):
	with open(src, "rb") as f:  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		_replace(dst, iter(lambda: f.read(65536), b""), src)


def write_synced(path, text):
	with open(path, "w") as f:
		f.write(text)
		f.flush()
		os.fsync(f.fileno())


BACKUP_MARGIN = 512 * 1024  # bytes on top of twice the copies: the scan itself writes a new lamedb, lamedb5 and lcndb


def backed_up(name):
	"""The files the restore puts back whole (or edits): copied. Of every other channel file only the md5 is kept, to
	report a change made during the scan."""
	return name in SCAN_FILES or name in BOUQUET_LISTS or scan_bouquet(name)


def backup_space(etc=ETC):
	"""The free space a full scan needs before it starts: twice the files that are copied, plus a margin."""
	return 2 * sum(os.path.getsize(os.path.join(etc, n)) for n in channel_files(etc) if backed_up(n)) + BACKUP_MARGIN


def free_space(path):
	import shutil
	return shutil.disk_usage(path).free


def clean_backup(restore_dir=RESTORE_DIR):
	"""Removes a backup that is no longer needed (no restore pending; a power cut can leave one).
	-> the number of files removed. A pending restore is never touched."""
	if restore_pending(restore_dir) or not os.path.isdir(restore_dir):
		return 0
	count = 0
	for name in os.listdir(restore_dir):
		path = os.path.join(restore_dir, name)
		if os.path.isfile(path) or os.path.islink(path):
			os.remove(path)  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
			count += 1
	try:
		os.rmdir(restore_dir)  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
	except OSError:
		pass
	return count


def backup_channel_files(etc=ETC, restore_dir=RESTORE_DIR, positions=(), free=free_space):
	"""Copies the channel files the restore puts back (lamedb, lamedb5, lcndb, the bouquet lists and LastScanned
	bouquets) to restore_dir, writes the md5 list of every channel file (with the positions to scan) and then the
	marker, all synced to the flash. Refuses when a marker is already there (that backup still has to be restored: a
	new one would save the scanned list) and when the flash has not enough free space (backup_space), before anything
	is written. -> names of every channel file (copied or only summed)"""
	if restore_pending(restore_dir):
		raise RuntimeError("a previous full scan has not been restored yet")
	names = channel_files(etc)
	if "lamedb" not in names:
		raise RuntimeError("%s/lamedb not found" % etc)
	clean_backup(restore_dir)
	need = backup_space(etc)
	parent = restore_dir if os.path.isdir(restore_dir) else os.path.dirname(restore_dir.rstrip("/")) or "."
	have = free(parent if os.path.isdir(parent) else etc)
	if have < need:
		raise RuntimeError("not enough free space on the flash for the backup of the channel list (%d KB free, %d KB needed)"
			% (have // 1024, (need + 1023) // 1024))
	os.makedirs(restore_dir, exist_ok=True)
	sums, copied = {}, []
	for name in names:
		sums[name] = md5_of(os.path.join(etc, name))
		if not backed_up(name):
			continue
		copy_file(os.path.join(etc, name), os.path.join(restore_dir, name))
		copied.append(name)
		if md5_of(os.path.join(restore_dir, name)) != sums[name]:
			raise RuntimeError("the copy of %s differs" % name)
	write_synced(os.path.join(restore_dir, MD5_LIST), json.dumps({"files": sums, "copied": copied,
		"positions": sorted(p % 3600 for p in positions), "time": int(time.time())}, indent=1, sort_keys=True))
	write_synced(os.path.join(restore_dir, MARKER), "%d\n" % int(time.time()))
	fsync_dir(restore_dir)
	return names


# What enigma2's service scan writes: these files are put back whole. The bouquet lists only get the LastScanned entry
# from the scan (taken out again, so that another change made meanwhile stays), and the LastScanned bouquets are the
# scan's own. Every other change (a bouquet edited or added through OpenWebif during the scan) is kept and reported.
SCAN_FILES = ("lamedb", "lamedb5", "lcndb")
BOUQUET_LISTS = ("bouquets.tv", "bouquets.radio")
LAST_SCANNED = "LastScanned"


def scan_bouquet(name):
	return name.startswith("userbouquet.") and LAST_SCANNED in name


def without_last_scanned(data):
	"""A bouquet list without the lines of the scan's LastScanned bouquet."""
	return b"".join(line for line in data.splitlines(True) if LAST_SCANNED.encode() not in line)


def _bytes(path):
	with open(path, "rb") as f:  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		return f.read()


def restore_channel_files(etc=ETC, restore_dir=RESTORE_DIR):
	"""Undoes what the scan changed: lamedb, lamedb5 and lcndb come back from the backup, the LastScanned entry leaves
	the bouquet lists, and the files the scan made (a LastScanned bouquet, a lamedb5 or lcndb that was not there before) are
	removed; then every restored file is checked against its md5. Changes of others after the backup (other bouquets
	edited, added or removed, another change in a bouquet list) are kept and reported in notes. The marker is removed only
	when there is no problem. Else the next try does only the files with a problem: the user can have changed the others
	meanwhile. -> (ok, problems, notes)"""
	listed = os.path.join(restore_dir, MD5_LIST)
	try:
		with open(listed) as f:  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
			data = json.load(f)
		sums, copied = data["files"], set(data["copied"])
	except (OSError, ValueError, KeyError, TypeError) as e:
		return False, ["no usable md5 list in %s: %s" % (restore_dir, e)], []
	problems, notes, left = {}, [], set()
	for name, md5 in sorted(sums.items()):
		try:
			problem = _restore_file(name, md5, name in copied, etc, restore_dir, notes)
		except OSError as e:  # a full flash: the other files still come back
			problem = "%s can not be put back: %s" % (name, e)
		if problem:
			problems[name] = problem
	for name in channel_files(etc):
		if name in sums:
			continue
		if data.get("scan_files_removed") or not (name in SCAN_FILES or scan_bouquet(name)):
			notes.append("%s was added after the backup (not by the scan): kept" % name)
			continue
		try:
			os.remove(os.path.join(etc, name))  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		except OSError as e:
			problems[name] = "%s can not be removed: %s" % (name, e)
			left.add(name)
	if problems:
		data.update(copied=sorted(copied & set(problems)), scan_files_removed=not left)
		try:
			_replace(listed, [json.dumps(data, indent=1, sort_keys=True).encode()], listed)
		except OSError:  # the next try does every file again
			pass
	else:
		os.remove(os.path.join(restore_dir, MARKER))  # NOSONAR - fixed paths of the box (/etc/enigma2, the plugin's restore folder)
		fsync_dir(restore_dir)
		clean_backup(restore_dir)  # 7 MB and more on the flash, and in every settings backup: not needed any more
	return not problems, list(problems.values()), notes


def _restore_file(name, md5, copied, etc, restore_dir, notes):
	"""One file of the backup (restore_channel_files). copied: it is in the backup and not put back yet, else only its md5
	is known. -> the problem, or ''."""
	src, dst = os.path.join(restore_dir, name), os.path.join(etc, name)
	exists = os.path.exists(dst)
	if exists and md5_of(dst) == md5:
		return ""
	if not copied:  # a change of someone else, never one of the scan
		notes.append("%s was changed after the backup (not by the scan): kept" % name if exists else
			"%s was removed after the backup (not by the scan): not put back" % name)
		return ""
	if not os.path.exists(src) or md5_of(src) != md5:
		return "the backup of %s is missing or damaged" % name
	if exists and name in BOUQUET_LISTS:
		current, backup = _bytes(dst), _bytes(src)
		if without_last_scanned(current) != without_last_scanned(backup):
			# The list had a LastScanned entry before (the user's own scan): it stays; otherwise the scan's goes.
			kept = current if LAST_SCANNED.encode() in backup else without_last_scanned(current)
			if kept != current:
				_replace(dst, [kept], src)
			notes.append("%s was changed during the scan by something else: kept, only the LastScanned entry taken out" % name)
			return ""
	copy_file(src, dst)
	return "" if md5_of(dst) == md5 else "%s differs from the backup after the restore" % name


# --- new channels after an update ----------------------------------------------------------------------------------
#
# "Add new channels automatically" (off by default) searches the new and changed transponders of an update with enigma2's
# own service scan. That scan writes the channel list, and it also renames channels, changes transponders and empties the
# LastScanned bouquet. So the channel list is put back first, as after a full scan, and then only the channels that were
# not in it are added to its files (add_channels). Nothing else in them changes, byte for byte.

NEW_CHANNELS_MAX = 40  # transponders in one search; the rest waits for the next night
NEW_CHANNELS_WAIT = 20 * 3600  # seconds until the next search when transponders are left
NEW_CHANNELS_TRIES = 6  # a search that is stopped this often is given up
NEW_CHANNELS_SECONDS = 20  # expected, per transponder
NEW_CHANNELS_NAMES = 40  # names kept for "What's new"
NEW_CHANNELS_FILE = os.path.join(WORKDIR, "new-channels.json")  # the channels the plugin added, to take them back
SERVICE_FILES = ("lamedb", "lamedb5")
SHOWN_TYPES = (1, 17, 22, 25, 31, 134, 195, 2, 10)  # what enigma2 lists as TV and as radio; the rest is data


def _signed_position(pos):
	return pos - 3600 if pos > 1800 else pos


def new_channels_batch(queue, listed, limit=NEW_CHANNELS_MAX):
	"""What to search now. queue: the rows of channel_lists_update.new_transponders; listed(position 0..3599): the
	transponders enigma2 has there (tune_list), None when no tuner may be used for the position.
	-> ({position: [transponder]}, the rows of it, the rows that are dropped: no tuner, or not in the list any more)."""
	batch, rows, dropped, known = {}, [], [], {}
	for row in queue:
		pos, frequency, polarisation, symbol_rate, is_id, plp = row[:6]
		pos %= 3600
		if pos not in known:
			known[pos] = listed(pos)
		found = [tp for tp in known[pos] or () if tp["polarisation"] == polarisation and abs(tp["frequency"] - frequency) <= 1000
			and abs(tp["symbol_rate"] - symbol_rate) <= 0.005 * symbol_rate and tp["is_id"] == is_id and tp["t2mi_plp_id"] == plp]
		if not found:
			dropped.append(row)
		elif len(rows) < limit:
			rows.append(row)
			tps = batch.setdefault(pos, [])
			tps += [tp for tp in found[:1] if tp not in tps]
	return batch, rows, dropped


def new_channels_wait(tries):
	"""Seconds until the next try after try number tries was stopped."""
	return retry_wait(tries) if tries <= len(RETRY_WAITS) else NEW_CHANNELS_WAIT


class ServiceFile:
	"""A lamedb (version 4) or lamedb5 file as blocks of bytes: transponders {(namespace, tsid, onid): block} and services
	{(sid, namespace, tsid, onid): [block]}. Raises ValueError for a file of another form."""

	def __init__(self, data):
		self.lines = data.split(b"\n")
		self.transponders, self.services = {}, {}
		self.version = 5 if self.lines[0].startswith(b"eDVB services /5/") else 4 if self.lines[0].startswith(b"eDVB services /4/") else 0
		if self.version == 4:
			self._read4()
		elif self.version == 5:
			self._read5()
		else:
			raise ValueError("not a lamedb file of version 4 or 5")

	@staticmethod
	def _ids(text, count):
		return tuple(int(x, 16) for x in text.strip().split(b":")[:count])

	def _read4(self):
		"""Both parts have three lines per entry and end with "end"."""
		at = 1
		for name, count, blocks in ((b"transponders", 3, self.transponders), (b"services", 4, self.services)):
			if self.lines[at:at + 1] != [name]:
				raise ValueError("no %s in the lamedb file" % name.decode())
			at += 1
			while self.lines[at:at + 1] != [b"end"]:
				block = self.lines[at:at + 3]
				if len(block) < 3 or count == 3 and block[2] != b"/":
					raise ValueError("the lamedb file is damaged at line %d" % (at + 1))
				self._add(blocks, self._ids(block[0], count), block)
				at += 3
			if name == b"transponders":
				self.transponders_end = at
			else:
				self.services_end = at
			at += 1

	def _read5(self):
		end = len(self.lines)
		while end > 1 and (not self.lines[end - 1].strip() or self.lines[end - 1].startswith(b"# done")):
			end -= 1
		self.transponders_end = self.services_end = end
		for at, line in enumerate(self.lines):
			if line.startswith(b"t:"):
				self._add(self.transponders, self._ids(line[2:].split(b",")[0], 3), [line])
				self.transponders_end = at + 1
			elif line.startswith(b"s:"):
				self._add(self.services, self._ids(line[2:].split(b",")[0], 4), [line])
		self.services_end = max(self.transponders_end, end)

	def _add(self, blocks, ids, block):
		if len(ids) != (3 if blocks is self.transponders else 4):
			raise ValueError("a line of the lamedb file has no IDs")
		blocks.setdefault(ids, []).append(block)

	def carrier(self, ids):
		"""(position 0..3599, frequency, polarisation, symbol rate) of a satellite transponder, else None."""
		block = self.transponders[ids][0]
		text = block[1].strip() if self.version == 4 else block[0].split(b",", 1)[1]
		if text[:1] != b"s":
			return None
		values = [int(x) for x in text[2:].split(b",")[0].split(b":")[:5]]
		return values[4] % 3600, values[0], values[2], values[1]

	def shown(self, ids):
		"""The name of a service that enigma2 lists as TV or radio, else None."""
		block = self.services[ids][0]
		if self.version == 4:
			head, name = block[0], block[1]
		else:
			head, name = block[0][2:].split(b",", 1)
			name = name[1:].split(b'"')[0]
		if int(head.split(b":")[4]) not in SHOWN_TYPES:
			return None
		return "".join(c for c in name.decode("utf-8", "replace") if c.isprintable()).strip() or "?"

	def with_blocks(self, transponders, services):
		"""The file with these blocks added at the end of their part."""
		flat = lambda blocks: [line for block in blocks for line in block]
		a, b = self.transponders_end, self.services_end
		return b"\n".join(self.lines[:a] + flat(transponders) + self.lines[a:b] + flat(services) + self.lines[b:])

	def without_services(self, wanted):
		"""The file without the services of wanted (a set of IDs)."""
		out, at = [], 0
		while at < len(self.lines):
			line = self.lines[at]
			if self.version == 4 and self.transponders_end + 2 <= at < self.services_end:
				if self._ids(line, 4) not in wanted:
					out += self.lines[at:at + 3]
				at += 3
				continue
			if not (self.version == 5 and line.startswith(b"s:") and self._ids(line[2:].split(b",")[0], 4) in wanted):
				out.append(line)
			at += 1
		return b"\n".join(out)


def _same_carrier(a, b):
	return a is not None and b is not None and a[0] == b[0] and a[2] == b[2] and abs(a[1] - b[1]) <= max(3000, a[3] // 2000)


def only_added(old, new):
	"""True when new holds every line of old in the same order."""
	left = iter(new.split(b"\n"))
	return all(line in left for line in old.split(b"\n"))


def new_services(before, scanned, searched):
	"""Which channels the scan found that the list does not have. before, scanned: ServiceFile; searched: the transponders of
	the scan (dicts). Only channels on a searched transponder count, so nothing that something else changed meanwhile. When the
	list has the transponder on another carrier, its channels are left alone and it is counted as moved.
	-> (transponder IDs to add, service IDs to add, moved transponders)."""
	wanted = [(tp["orbital_position"] % 3600, tp["frequency"], tp["polarisation"], tp["symbol_rate"]) for tp in searched]
	mine, moved = set(), 0
	for ids in scanned.transponders:
		carrier = scanned.carrier(ids)
		if carrier is None or not any(_same_carrier(tp, carrier) for tp in wanted):
			continue
		if ids in before.transponders and not _same_carrier(carrier, before.carrier(ids)):
			moved += 1
		else:
			mine.add(ids)
	services = [ids for ids in scanned.services if ids[1:] in mine and ids not in before.services]
	used = {ids[1:] for ids in services}
	return [ids for ids in scanned.transponders if ids in used and ids not in before.transponders], services, moved


def add_channels(found, searched, etc=None, added_file=None, now=None):
	"""Adds the new channels of a scan to the channel list. found: {file name: bytes} as the scan left the files; the files in
	etc are those of before the scan (restore_channel_files). What is added is written to added_file first, so that it can
	always be taken back. When a file can not be written, all of them get their old content again.
	-> (names of the TV and radio channels, moved transponders, whether the files changed). Raises OSError, ValueError."""
	etc, added_file = etc or ETC, added_file or NEW_CHANNELS_FILE
	old = {name: _bytes(os.path.join(etc, name)) for name in SERVICE_FILES if os.path.isfile(os.path.join(etc, name))}
	before, scanned = ServiceFile(old["lamedb"]), ServiceFile(found["lamedb"])
	transponders, services, moved = new_services(before, scanned, searched)
	if not services:
		return [], moved, False
	new = {}
	for name, data in old.items():
		if name not in found:
			continue
		mine, theirs = ServiceFile(data), ServiceFile(found[name])
		if mine.version != theirs.version:
			raise ValueError("%s has another version after the scan" % name)
		new[name] = mine.with_blocks([b for ids in transponders if ids not in mine.transponders for b in theirs.transponders.get(ids, [])[:1]],
			[b for ids in services if ids not in mine.services for b in theirs.services.get(ids, [])[:1]])
		if not only_added(data, new[name]):  # can not happen; the channels of the user count more than new ones
			raise ValueError("%s would change" % name)
		ServiceFile(new[name])
	stamp = int(time.time() if now is None else now)
	added = dict(load_state(added_file).get("services") or {}, **{service_key(ids): stamp for ids in services})
	os.makedirs(os.path.dirname(added_file), exist_ok=True)
	_replace(added_file, [json.dumps({"services": added}, sort_keys=True).encode()], os.path.join(etc, "lamedb"))
	write_channel_files(new, old, etc)
	return [n for n in (scanned.shown(ids) for ids in services) if n], moved, True


def write_channel_files(new, old, etc):
	"""Writes the files of new ({name: bytes}); when one fails, those already written get their old content back."""
	done = []
	try:
		for name, data in new.items():
			done.append(name)
			_replace(os.path.join(etc, name), [data], os.path.join(etc, name))
	except BaseException:
		for name in done:
			if _bytes(os.path.join(etc, name)) != old[name]:
				_replace(os.path.join(etc, name), [old[name]], os.path.join(etc, name))
		raise
	fsync_dir(etc)


def service_key(ids):
	return "%x:%x:%x:%x" % ids


def added_channels(added_file=None):
	"""The IDs of the channels the plugin added and did not take back yet."""
	out = set()
	services = load_state(added_file or NEW_CHANNELS_FILE).get("services")
	for key in services if isinstance(services, dict) else ():
		try:
			ids = tuple(int(x, 16) for x in key.split(":"))
		except ValueError:
			continue
		if len(ids) == 4:
			out.add(ids)
	return out


REFERENCE = re.compile(rb"(?<![0-9A-Fa-f:])1:\d+:[0-9A-Fa-f]+:([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):")
REFERENCE_FILES = ("userbouquet.", "subbouquet.", "alternatives.", "bouquets.", "timers.xml", "autotimer.xml")


def channels_in_use(etc=None):
	"""The IDs of the channels that a bouquet or a timer names."""
	etc, out = etc or ETC, set()
	for folder in ("", "bouquets", "alternatives"):
		path = os.path.join(etc, folder)
		for name in sorted(os.listdir(path)) if os.path.isdir(path) else ():
			if os.path.isfile(os.path.join(path, name)) and (folder or name.startswith(REFERENCE_FILES)):
				for m in REFERENCE.finditer(_bytes(os.path.join(path, name))):
					sid, tsid, onid, space = (int(x, 16) for x in m.groups())
					out.add((sid, space, tsid, onid))
	return out


def take_channels_back(etc=None, added_file=None):
	"""Removes the channels the plugin added from the channel list, except those the user has put in a bouquet or a timer: from
	then on they are his. A transponder without channels stays, it does no harm. -> how many TV and radio channels went."""
	etc, added_file = etc or ETC, added_file or NEW_CHANNELS_FILE
	wanted = added_channels(added_file) - channels_in_use(etc)
	old = {name: _bytes(os.path.join(etc, name)) for name in SERVICE_FILES if os.path.isfile(os.path.join(etc, name))}
	files = {name: ServiceFile(data) for name, data in old.items()}
	new = {name: f.without_services(wanted) for name, f in files.items() if wanted & set(f.services)}
	count = sum(1 for ids in wanted if ids in files["lamedb"].services and files["lamedb"].shown(ids))
	write_channel_files(new, old, etc)
	if os.path.exists(added_file):
		os.remove(added_file)
	return count


def main(argv=None):
	"""python3 scanlogic.py restore [--etc DIR] [--restore-dir DIR]: puts the channel list of an interrupted full scan
	back (used by the package's prerm when the plugin is removed with a restore pending). Exit 0 when nothing was
	pending or the restore worked."""
	import argparse
	p = argparse.ArgumentParser(description="restore the channel list of an interrupted full scan")
	p.add_argument("command", choices=["restore"])
	p.add_argument("--etc", default=ETC)
	p.add_argument("--restore-dir", default=RESTORE_DIR)
	a = p.parse_args(argv)
	if not restore_pending(a.restore_dir):
		print("no full scan to restore")
		return 0
	ok, problems, notes = restore_channel_files(a.etc, a.restore_dir)
	for line in notes:
		print("note: " + line)
	for line in problems:
		print("problem: " + line)
	print("channel list restored; restart the GUI" if ok else "restore FAILED: copy the files in %s back by hand" % a.restore_dir)
	return 0 if ok else 1


if __name__ == "__main__":
	import sys
	sys.exit(main())


def transponder_positions(lamedb5_text):
	"""{(namespace, tsid, onid): orbital position (0..3599)} of the satellite t: lines of a lamedb5 text."""
	out = {}
	for line in lamedb5_text.splitlines():
		if not line.startswith("t:") or ",s:" not in line:
			continue
		chid = line[2:].split(",", 1)[0]
		try:
			out[chid] = int(line.split(",s:", 1)[1].split(",")[0].split(":")[4]) % 3600
		except (IndexError, ValueError):
			continue
	return out


def positions_to_reload(etc=ETC, restore_dir=RESTORE_DIR):
	"""The satellite positions whose transponders enigma2 has to drop from memory before it loads the restored list
	again: eDVBDB.reloadServicelist() clears the services but keeps every transponder, so a transponder that only the
	scan found would be written back into lamedb by the next save. These are the scanned positions (from the md5 list)
	and the position of every transponder in the current lamedb5 that is not in the backup. Call before the restore."""
	positions = set()
	try:
		with open(os.path.join(restore_dir, MD5_LIST)) as f:
			positions.update(int(p) % 3600 for p in json.load(f).get("positions", []))
	except (OSError, ValueError, TypeError):
		pass
	texts = []
	for path in (os.path.join(etc, "lamedb5"), os.path.join(restore_dir, "lamedb5")):
		try:
			with open(path, errors="replace") as f:
				texts.append(f.read())
		except OSError:
			texts.append("")
	current, backup = (transponder_positions(t) for t in texts)
	positions.update(pos for chid, pos in current.items() if chid not in backup)
	return sorted(positions)


def extract_transponders(lamedb5_text, positions, services=False):
	"""The satellite t: lines of the given positions (enigma2 values, 0..3599) from a lamedb5 text, as a scan file.
	services: also the s: lines of those transponders (the full scan keeps the services it found, so that the upload
	sends them and not those of the channel list that is put back afterwards)."""
	wanted = set(p % 3600 for p in positions)
	found = []
	for line in lamedb5_text.splitlines():
		if not line.startswith("t:") or ",s:" not in line:
			continue
		fields = line.split(",s:", 1)[1].split(",")[0].split(":")
		try:
			pos = int(fields[4]) % 3600
		except (IndexError, ValueError):
			continue
		if pos in wanted:
			found.append(line)

	def key(line):
		f = line.split(",s:", 1)[1].split(",")[0].split(":")
		pos = int(f[4])
		return (pos - 3600 if pos > 1800 else pos, int(f[0]), int(f[2]), line)

	lines = ["eDVB services /5/", "# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS"]
	out = lines + sorted(set(found), key=key)
	if services:
		keys = set(line[2:].split(",", 1)[0].lower() for line in found)  # "namespace:tsid:onid"
		seen = set()
		for line in lamedb5_text.splitlines():
			f = line.split(",", 1)[0].split(":")
			if line.startswith("s:") and len(f) > 4 and ":".join(f[2:5]).lower() in keys and line not in seen:
				seen.add(line)
				out.append(line)
	return "\n".join(out) + "\n"
