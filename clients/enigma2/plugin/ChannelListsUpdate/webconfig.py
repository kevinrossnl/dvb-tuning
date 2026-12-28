"""Settings web page of the plugin, served by OpenWebif at /channellistsupdate, and "Sign in with GitHub" (OAuth device flow).

No enigma2 or twisted here, so it can be tested anywhere: plugin.py wraps WebConfig.handle in a twisted resource.

The page can always be opened from any browser on the network; GET never changes anything. Every change is a POST
with a form token bound to a session cookie (SameSite=Strict) and a matching Origin (or Referer), so another page in
the browser cannot change the settings (cross-site request). How a change is applied depends on the mode:

- "auth": OpenWebif's authentication is on (OpenWebif checks it before the request gets here): everything at once;
- "key": the QR code screen is open on the TV and the form carries its key (Keys): everything at once, the person is
  at the TV;
- "confirm": otherwise. Changes that decide where data goes or which file is installed (SENSITIVE_UPLOAD, the
  satellites.xml source, switching on "Contribute scans", an automatic scan, the channels, cable or terrestrial data or
  "Send right after the scan", forgetting the token) or that let
  a scan change more than a tuner (the full scan, which writes the channel list, and scanning behind a positioner,
  which moves the dish) wait in Pending for Yes on the TV; the rest at once.

The question on the TV protects against mistakes and cross-site posts, not against a device in the network while
OpenWebif has no password: OpenWebif itself lets such a device press Yes (CONFIRM_TRUTH, shown on the page). The page
answers only to an IP address or the box's own host name (host_allowed: no DNS rebinding), and the report and the
connection test run one at a time, without a login at most once a minute.
"""
import hmac
import html
import ipaddress
import os
import re
import secrets
import socket
import threading
import time
import urllib.parse

try:
	from . import changes, layout, scanlogic
	from . import channel_lists_update as uploader
	from .i18n import N_, _
	from . import i18n
except ImportError:  # loaded as plain modules (tests, or running from the repository)
	import changes
	import i18n
	import layout
	import scanlogic
	import channel_lists_update as uploader
	from i18n import N_, _

PATH = "channellistsupdate"
KEY_TTL = 600  # seconds
CONFIRM_TTL = 300  # seconds a change waits for Yes on the TV
COOKIE = "channellistsupdate_session"
# Settings of [upload] that decide where data (and the token) goes: in mode "confirm" only applied after Yes on the TV.
# Also sensitive: the satellites.xml source (which file is installed) and switching on "Contribute scans".
SENSITIVE_UPLOAD = ("token", "upstream", "fork_owner", "mode", "branch", "pr_base", "github_client_id", "json_draft")
TITLE = "Channel Lists Update"

# Text settings of the [upload] section on the page (the token is handled on its own: it is never shown).
FIELDS = (
	("mode", N_("Upload mode"), layout.MODE_HINT),
	("upstream", N_("Upstream repository"), "owner/repo"),
	("fork_owner", N_("Your user name (fork owner)"), layout.FORK_OWNER_HINT),
	("pr_base", N_("Pull request to branch"), layout.PR_BASE_HINT),
	("branch", N_("Branch"), layout.BRANCH_HINT),
	("name", N_("Receiver name"), layout.DESCRIPTIONS["name"]),
	("region", layout.COUNTRY_LABEL, layout.DESCRIPTIONS["region"]),
	("cable_provider", layout.GROUP_LABELS["cable_provider"], layout.GROUP_HINT),
	("terrestrial_region", layout.GROUP_LABELS["terrestrial_region"], layout.GROUP_HINT),
)
# The opt-in fields: shown only in the group "Cable and terrestrial" (and only for the tuners of the box).
SHARE_FIELDS = {"cable": ("share_cable", "cable_provider"), "terrestrial": ("share_terrestrial", "terrestrial_region")}
# Switching one of these on is sensitive (it tells roughly where the receiver is); switching off is not.
SENSITIVE_SWITCHES = ("share_cable", "share_terrestrial")
# The same words as on the TV (layout.schedule_choices, layout.source_choices)
SOURCES = (("scan", N_("Quick: known transponders")), ("full", N_("Thorough: full scan")), ("lamedb", N_("No scan: the box's channel list")))
SCHEDULES = (("off", N_("Not automatically")), ("weekly", N_("Weekly")), ("daily", N_("Daily")))
SAT_SCHEDULES = SCHEDULES
CONTROL = re.compile(r"[\x00-\x1f\x7f]")

HEADERS = [
	("Content-Type", "text/html; charset=utf-8"),
	("Cache-Control", "no-store"),
	("Referrer-Policy", "same-origin"),  # the key may be in the URL; same-origin keeps the Origin of a form post
	("X-Frame-Options", "DENY"),
	("X-Content-Type-Options", "nosniff"),
	("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"),
]


# Settings that decide where the token is sent (the server is always GitHub): changing one of them without a new token
# drops the saved token.
TARGET_KEYS = ("upstream",)

# What the page says in mode "confirm" (and the README): the question on the TV is no barrier for a device in the
# network while OpenWebif has no password, because OpenWebif itself lets that device control the receiver.
CONFIRM_TRUTH = N_("Without an OpenWebif password anyone on your network can control this receiver completely, also "
	"this page; the question on the TV prevents mistakes, not attacks.")
LOCAL_SUFFIXES = ("", ".local", ".lan", ".home", ".home.arpa", ".internal", ".fritz.box", ".localdomain")
USE_THE_IP = N_("This name is not known here: open the page with the IP address of the receiver.")
LINK_ONCE = N_("The link works for one phone and one save.")  # also next to the QR code on the TV
NOTHING_SAVED = N_("Nothing is saved yet: press Save to keep these settings.")
TESTED_SAVED = N_("Tested with the saved account and repository; changes to them are used only after Save and Yes on the TV.")
CHANGED_MEANWHILE = N_("the settings were changed meanwhile; this page shows them as they are now")
EXPENSIVE_PAUSE = 60  # seconds between two runs of the self-test report or the connection test from the page


def host_allowed(host, names=()):
	"""True for a Host header the box answers to: an IP address (v4 or v6, with or without a port), localhost, or one
	of names (the host name of the box) with one of LOCAL_SUFFIXES. Any other name (DNS rebinding: a website that points
	its own name at the box) is refused."""
	host = (host or "").strip().lower()
	if not host:
		return False
	if host.startswith("["):  # [v6] or [v6]:port
		addr = host[1:].split("]", 1)[0]
		rest = host[1:].split("]", 1)[1] if "]" in host else None
		if rest not in ("",) and not re.fullmatch(r":\d{1,5}", rest or "x"):
			return False
	else:
		addr = host.rsplit(":", 1)[0] if re.fullmatch(r"[^:]+:\d{1,5}", host) else host
	try:
		ipaddress.ip_address(addr)
		return True
	except ValueError:
		pass
	allowed = {"localhost"}
	for name in names:
		name = str(name or "").strip().lower().split(".")[0]
		if name:
			allowed.update(name + suffix for suffix in LOCAL_SUFFIXES)
	return addr in allowed


def box_hostnames():
	try:
		return [socket.gethostname()]
	except OSError:
		return []


# --- the key of the QR code -------------------------------------------------------------------------------------

class Keys:
	"""One random key at a time, valid until revoked and at most ttl seconds. The key works once: the first request
	with it (claim) binds its rights to the session cookie of that browser, and the key itself is no longer valid, so
	a copy of the URL (the enigma2 debug log has it) gives nothing."""

	def __init__(self, ttl=KEY_TTL, clock=time.monotonic):
		self.ttl = ttl
		self.clock = clock
		self.key = None
		self.session = None
		self.expires = 0

	def issue(self):
		self.key = secrets.token_urlsafe(16)
		self.session = None
		self.expires = self.clock() + self.ttl
		return self.key

	def revoke(self):
		self.key = None
		self.session = None

	def remaining(self):
		return max(0, int(self.expires - self.clock())) if (self.key or self.session) else 0

	def claim(self, key, session):
		"""-> True when key is valid: its rights go to session, the key stops working."""
		if not self.valid(key):
			return False
		self.used = self.key
		self.key, self.session = None, session
		return True

	def was_used(self, key):
		"""True when key is the last key that was claimed: its link was opened before."""
		used = getattr(self, "used", None)
		return bool(used and key) and hmac.compare_digest(used.encode(), str(key).encode())

	def valid_session(self, session):
		if not self.session or not session or self.clock() >= self.expires:
			return False
		return hmac.compare_digest(self.session.encode(), str(session).encode())

	def valid(self, key):
		if not self.key or not key or self.clock() >= self.expires:
			return False
		return hmac.compare_digest(self.key.encode(), str(key).encode())


def page_url(ip, port, key):
	"""The address of the page for the QR code: http://<ip>[:port]/channellistsupdate?key=<key>"""
	try:
		port = int(port)
	except (TypeError, ValueError):
		port = 80
	host = "[%s]" % ip if ":" in ip else ip
	return "http://%s%s/%s?key=%s" % (host, "" if port == 80 else ":%d" % port, PATH, key)  # NOSONAR - the box's own web page on the local network has no TLS


# --- settings (shared with the setup screen on the TV) ----------------------------------------------------------

# Held from reading the settings to writing them back: the sign-in does that in a thread, while enigma2's main thread
# saves a screen or the page. Taken before the lock of GitHubSignIn, never after it.
SETTINGS_LOCK = threading.RLock()


def load_settings(conf):
	"""-> (upload settings with the token read, sections); defaults when the file is missing or broken, with the token of
	the token file: a save without it would remove that file."""
	try:
		s, sections = uploader.load_config(conf)
	except Exception:
		s, sections = uploader.normalize({}), {}
	return uploader.read_token(s), sections


def save_settings(conf, s, sections):
	"""The settings go to the conf file, the token to its own file (both mode 600), as the setup screen does. The token
	file is only written when the token changed, so an unchanged token file stays exactly as it was. A settings file that
	can not be read is kept as <conf>.broken."""
	uploader.set_aside_broken(conf)
	if s["token_file"]:
		if not s["token"]:
			if os.path.exists(s["token_file"]):
				os.remove(s["token_file"])  # an empty token means: no token on this receiver
		elif uploader.read_token(dict(s, token=""))["token"] != s["token"]:
			uploader.write_private(s["token_file"], s["token"] + "\n")
		uploader.save_config(conf, dict(s, token=""), sections)
	else:
		uploader.save_config(conf, s, sections)


def settings_files(conf, s):
	"""The bytes of the conf file and the token file (None when missing): to know whether a save changed anything."""
	out = []
	for path in (conf, s.get("token_file")):
		try:
			with open(path, "rb") as f:
				out.append(f.read())
		except (OSError, TypeError):
			out.append(None)
	return out


# Warnings of apply_form (translated where they are shown).
TOKEN_DROPPED = N_("the saved access token was removed because the upstream repository changed; enter a token for the new one")
TOKEN_MISSING = N_("the access token is still missing")
TOKEN_AGAIN = N_("enter the access token again")


def page_problem(template, field=None, **values):
	"""A problem of the page: English (as tested and logged) with its template for the language of the box and the
	field it is about (that field is marked on the page)."""
	return uploader.Message(template, field, **values)


def window_error(field):
	return page_problem(N_("the window must be 0 to %(max)d minutes"), field, max=scanlogic.WINDOW_MAX)



def small_number(text, digits=5):
	"""The whole number of a form field of at most digits ASCII digits, else None. Not str.isdigit(): that also accepts
	superscripts and digits of other scripts, which int() refuses."""
	text = str(text or "").strip()
	return int(text) if re.fullmatch(r"[0-9]{1,%d}" % digits, text) else None


def window_value(text):
	"""The minutes of a window field (empty = 0), or None when it is not a whole number from 0 to WINDOW_MAX."""
	text = str(text or "").strip() or "0"
	if not re.fullmatch(r"[0-9]{1,4}", text) or int(text) > scanlogic.WINDOW_MAX:
		return None
	return int(text)


def shares(s, key):
	"""True when sharing (key: share_cable or share_terrestrial) is on and was agreed to on this box."""
	return bool(s.get(key)) and uploader.share_agreed(s, key[len("share_"):])


def share_problem():
	"""Sharing was switched on without the tick below the warning: the warning, and the tick to set."""
	return page_problem("%(warning)s \u2192 %(agree)s", "agree_share", warning=uploader.Message(layout.SHARE_WARNING),
		agree=uploader.Message(layout.SHARE_AGREE))


def keep_agreements(s, agreed=()):
	"""After a save: the Yes of the switches in agreed, and none for what is off."""
	for key in SENSITIVE_SWITCHES:
		if key in agreed or not s.get(key):
			uploader.agree_sharing(s, key[len("share_"):], key in agreed)


def apply_form(form, s, sections, satellites):
	"""The values of the page applied to the settings. form: name -> str (positions: list of str).
	-> (settings, sections, problem, warning). Nothing is saved here. catch_up ("Catch up a missed time") sets both
	windows; "own" keeps them as they are."""
	catch_up = str(form.get("catch_up") or "").strip()
	if catch_up and catch_up != "own":
		if window_value(catch_up) is None:
			return s, sections, window_error("catch_up"), ""
		form = dict(form, window=catch_up, sat_window=catch_up)
	out = dict(s)
	for key, _label, _hint in FIELDS:
		value = form.get(key)
		if value is None:
			continue
		if CONTROL.search(value):
			return s, sections, page_problem(N_("the values must not contain line breaks or control characters"), key), ""
		out[key] = value
	for key in uploader.GROUP_KEYS:
		value = (out.get(key) or "").strip()
		if value and not uploader.GROUP_NAME.match(value):
			return s, sections, page_problem(N_("%(label)s must be %(hint)s"), key, label=uploader.Message(layout.GROUP_LABELS[key]), hint=uploader.GROUP_NAME_HINT), ""
	if "schedule" in form:  # the whole form: unchecked boxes are off
		out["services"] = form.get("services") == "yes"
		if "has_sync_fork" in form:
			out["sync_fork"] = form.get("sync_fork") == "yes"
		for key in SENSITIVE_SWITCHES:
			if key in form or ("has_" + key) in form:
				out[key] = form.get(key) == "yes"
				if out[key] and not shares(s, key) and form.get("agree_share") != "yes":
					return s, sections, share_problem(), ""
		out.update(layout.only_satellite_for(out))
	keys = scanlogic.dish_keys(s.get("dishes", ""))
	saved = saved_dishes(s.get("dishes", ""))
	choice = scanlogic.choice_of(saved)
	if any(("pos:%d" % p) in form for p in choice):  # which dish each satellite is on: a new layout of the saved dishes
		for p in choice:
			value = small_number(form.get("pos:%d" % p, choice[p]))
			if value is None or not 1 <= value <= len(choice):
				return s, sections, page_problem(N_("unknown dish number"), "pos:%d" % p), ""
			choice[p] = value
		dishes = scanlogic.layout_from_choice(choice, saved)
		if not scanlogic.valid_layout(dishes, saved):
			return s, sections, page_problem(N_("unknown dish number"), "pos:%d" % min(choice)), ""
		keys = [scanlogic.dish_key(d) for d in dishes]
		sizes = scanlogic.parse_dishes(s.get("dishes", ""))
		out["dishes"] = scanlogic.format_dishes({k: v for k, v in sizes.items() if k in keys}, keys)
	if any(("dish:" + k) in form for k in keys):  # the size of every dish of the box (only the keys the TV saved)
		sizes = scanlogic.parse_dishes(out.get("dishes", s.get("dishes", "")))
		for k in keys:
			value = str(form.get("dish:" + k, sizes.get(k, ""))).strip()
			if value and value not in scanlogic.DISH_SIZES:
				return s, sections, page_problem(N_("unknown dish size"), "dish:" + k), ""
			if value:
				sizes[k] = value
			else:
				sizes.pop(k, None)
		out["dishes"] = scanlogic.format_dishes(sizes, keys)
	region = form.get("region")
	if region is not None and region.strip() and not uploader.countries.valid(region.strip()):
		return s, sections, page_problem(N_("the country must be %(hint)s"), "region", hint=uploader.COUNTRY_HINT), ""
	token = (form.get("token") or "").strip()
	if token:  # empty = keep the saved token
		if CONTROL.search(token) or re.search(r"\s", token) or len(token) > 255:
			return s, sections, page_problem(N_("the access token must be one line without spaces"), "token"), ""
		out["token"] = token
	if "name" in form:  # the page shows the box model when no name is saved: that stays the default
		out["name"] = layout.saved_name(form["name"], s.get("name"), uploader.box_model())
	out = uploader.normalize(out)
	if "upstream" in form:  # also without contributing: the lists are downloaded from this repository
		problem = uploader.upstream_problem(out)
		if problem:
			return s, sections, problem, ""
	# A token belongs to the repository it was made for: when that changes without a new token, the saved token is
	# dropped, so that it is never sent to a repository it was not meant for.
	dropped = ""
	if not token and s.get("token") and any(out[k] != uploader.normalize(s)[k] for k in TARGET_KEYS):
		out["token"] = ""
		dropped = TOKEN_DROPPED
	scan = scanlogic.scan_settings((sections or {}).get("scan"))
	schedule = form.get("schedule", layout.displayed_scan_schedule(sections))
	if schedule not in scanlogic.SCHEDULES:
		return s, sections, page_problem(N_("unknown schedule"), "schedule"), ""
	source = form.get("source", scan["source"])
	if source not in scanlogic.SOURCES:
		return s, sections, page_problem(N_("unknown scan type"), "source"), ""
	weekday = form.get("weekday", str(scan["weekday"]))
	if not re.fullmatch(r"[0-6]", weekday):
		return s, sections, page_problem(N_("unknown day"), "weekday"), ""
	when = form.get("time", "%02d:%02d" % scan["time"]).strip()
	m = re.fullmatch(r"([01]?[0-9]|2[0-3]):([0-5][0-9])", when)
	if not m:
		return s, sections, page_problem(N_("the time must be HH:MM"), "time"), ""
	window = window_value(form.get("window", str(scan["window"])))
	if window is None:
		return s, sections, window_error("window"), ""
	available = [pos for pos, _name in satellites]
	chosen = []
	for value in form.get("positions") or []:
		try:
			pos = int(value)
		except ValueError:
			continue
		if pos in available and pos not in chosen:
			chosen.append(pos)
	chosen = layout.saved_positions(chosen, available)  # all (or none) ticked: all of the tuner setup
	if "positions" not in form and "schedule" not in form:
		chosen = scan["positions"]  # a form without the scan part keeps it
	scan.update(schedule=schedule, source=source, weekday=int(weekday), time=(int(m.group(1)), int(m.group(2))),
		upload=form.get("upload") == "yes" if "schedule" in form else scan["upload"], positions=chosen,
		positioner=form.get("positioner") == "yes" if "schedule" in form else scan["positioner"], window=window)
	sat = layout.sat_settings(sections)
	sat_schedule = form.get("sat_schedule", sat["schedule"])
	if sat_schedule not in layout.SAT_SCHEDULES:
		return s, sections, page_problem(N_("unknown satellites.xml schedule"), "sat_schedule"), ""
	sat_weekday = form.get("sat_weekday", str(sat["weekday"]))
	if not re.fullmatch(r"[0-6]", sat_weekday):
		return s, sections, page_problem(N_("unknown day"), "sat_weekday"), ""
	sat_when = form.get("sat_time", "%02d:%02d" % sat["time"]).strip()
	m2 = re.fullmatch(r"([01]?[0-9]|2[0-3]):([0-5][0-9])", sat_when)
	if not m2:
		return s, sections, page_problem(N_("the time must be HH:MM"), "sat_time"), ""
	sat_window = window_value(form.get("sat_window", str(sat["window"])))
	if sat_window is None:
		return s, sections, window_error("sat_window"), ""
	sat_source = form.get("sat_source", sat["source"]).strip() or layout.SAT_DEFAULTS["source"]
	if not re.fullmatch(r"[A-Za-z0-9._/-]+:[A-Za-z0-9._/-]+", sat_source) or ".." in sat_source:
		return s, sections, page_problem(N_("the satellites.xml source must be branch:path"), "sat_source"), ""
	sat.update(schedule=sat_schedule, weekday=int(sat_weekday), time=(int(m2.group(1)), int(m2.group(2))), source=sat_source, window=sat_window,
		whats_new=(form.get("whats_new") == "yes") if "schedule" in form else sat["whats_new"],
		report_problems=(form.get("report_problems") == "yes") if "schedule" in form else sat["report_problems"])
	if "schedule" in form and "has_new_channels" in form:  # only on the page of a box with a satellite set in a tuner
		sat["new_channels"] = form.get("new_channels") == "yes"
	for kind, _delivery, _file in layout.NETWORK_KINDS:  # only on the page of a box with such a tuner (has_sat_<kind>)
		if "schedule" in form and ("has_sat_" + kind) in form:
			sat[kind] = form.get("sat_" + kind) == "yes"
	contribute = (form.get("contribute") == "yes") if "schedule" in form else layout.plugin_settings(sections)["contribute"]
	new_sections = dict(sections or {}, scan=scanlogic.scan_section(scan), satellites=layout.sat_section(sat))
	new_sections = layout.apply_contribute(new_sections, contribute, schedule)
	if not dropped and out.get("sync_fork") and not uploader.normalize(s).get("sync_fork") and out.get("token"):
		dropped = layout.SYNC_FORK_AGAIN  # switched on with a saved token: that token was made without "workflow"
	if not contribute:
		return out, new_sections, "", dropped  # the upload settings are only checked when contributing
	problem = uploader.settings_problem(out)
	if problem.startswith("the access token is missing"):
		return out, new_sections, "", dropped or TOKEN_MISSING
	if getattr(problem, "field", None) == "dishes":  # saved; the page asks for the size (layout.DISH_MISSING)
		return out, new_sections, "", dropped
	return out, new_sections, problem, dropped


# --- who may change what ----------------------------------------------------------------------------------------

def openwebif_auth(owif, secure=False):
	"""Whether OpenWebif asks for a login for this request: config.OpenWebif.auth for HTTP, https_auth for HTTPS (the
	same settings in the OpenWebif of OpenATV and OpenPLi). owif: config.OpenWebif or None (no OpenWebif)."""
	def value(name):
		try:
			return getattr(owif, name).value
		except AttributeError:
			return None
	if owif is None:
		return False
	if secure and value("https_auth") is not None:
		return bool(value("https_auth"))
	return bool(value("auth"))


def same_origin(headers):
	"""True when a POST comes from a page of this receiver: Origin (or, without it, Referer) names the host of the
	request. A request without both is refused."""
	host = (headers.get("host") or "").strip().lower()
	if not host:
		return False
	origin = (headers.get("origin") or "").strip().lower()
	if origin:
		return origin in ("http://" + host, "https://" + host)  # NOSONAR - the box's own web page on the local network has no TLS
	referer = (headers.get("referer") or "").strip()
	if referer:
		parts = urllib.parse.urlsplit(referer)
		return parts.scheme in ("http", "https") and parts.netloc.lower() == host
	return False


# What the question on the TV names when contributing is switched on (layout.consent_lines): kept in the waiting change,
# so that Yes switches on exactly that, also when other values were saved meanwhile (they do not wait while it is off).
AGREED_UPLOAD = ("name", "region", "dishes", "services", "share_cable", "share_terrestrial", "cable_provider", "terrestrial_region")
AGREED_SCAN = ("schedule", "weekday", "time", "source", "upload", "positioner")


def agreed(s, sections):
	scan = scanlogic.scan_settings((sections or {}).get("scan"))
	return {"upload": {k: s.get(k, "") for k in AGREED_UPLOAD}, "scan": {k: scan[k] for k in AGREED_SCAN}}


def sensitive_diff(old_s, old_sections, new_s, new_sections, agreeing=False):
	"""The sensitive part of a change: {"upload": {key: new value}, "sat_source": str or None, "contribute": agreed() or
	None, "full": True or None, "positioner": True or None}; empty dicts/None when nothing sensitive changes. Switching
	contributing off is not sensitive. agreeing: the tick below the warning about sharing was set, also for a switch that was
	on already without it (a settings file). "full": the scan type becomes the full scan (it writes the channel list and puts
	it back); "positioner": scanning positions behind a positioner is switched on (the dish moves); "new_channels": adding
	new channels to the channel list is switched on."""
	upload = {k: new_s.get(k, "") for k in SENSITIVE_UPLOAD if new_s.get(k, "") != old_s.get(k, "")}
	upload.update({k: True for k in SENSITIVE_SWITCHES if new_s.get(k) and (not old_s.get(k) or agreeing and not shares(old_s, k))})
	old_source, new_source = layout.sat_settings(old_sections)["source"], layout.sat_settings(new_sections)["source"]
	on = layout.plugin_settings(new_sections)["contribute"] and not layout.plugin_settings(old_sections)["contribute"]
	old_scan = scanlogic.scan_settings((old_sections or {}).get("scan"))
	new_scan = scanlogic.scan_settings((new_sections or {}).get("scan"))
	full = new_scan["source"] == "full" and old_scan["source"] != "full"
	positioner = new_scan["positioner"] and not old_scan["positioner"]
	new_channels = layout.sat_settings(new_sections)["new_channels"] and not layout.sat_settings(old_sections)["new_channels"]
	uploads = new_scan["upload"] and not old_scan["upload"]  # "Send right after the scan" switched on: data leaves the box
	# While contributing stays on, what makes data leave the box automatically (or sends more of it) is
	# sensitive too: an automatic scan switched on, the box's channel list as source, the channels switched on.
	# While contributing is off the schedule is only remembered, and switching contributing on asks anyway.
	stays_on = layout.plugin_settings(new_sections)["contribute"] and layout.plugin_settings(old_sections)["contribute"]
	schedule = new_scan["schedule"] if stays_on and old_scan["schedule"] == "off" and new_scan["schedule"] != "off" else None
	lamedb = stays_on and new_scan["source"] == "lamedb" and old_scan["source"] != "lamedb"
	services = stays_on and bool(new_s.get("services")) and not old_s.get("services")
	return {"upload": upload, "sat_source": new_source if new_source != old_source else None, "contribute": agreed(new_s, new_sections) if on else None,
		"full": True if full else None, "positioner": True if positioner else None, "uploads": True if uploads else None,
		"schedule": schedule, "lamedb": True if lamedb else None, "services": True if services else None,
		"new_channels": True if new_channels else None}


def has_changes(diff):
	return bool(diff["upload"] or diff["sat_source"] or diff["contribute"] or diff.get("full") or diff.get("positioner")
		or diff.get("uploads") or diff.get("schedule") or diff.get("lamedb") or diff.get("services") or diff.get("new_channels"))


def _scan_with(sections, **values):
	scan = scanlogic.scan_settings((sections or {}).get("scan"))
	scan.update(values)
	return dict(sections or {}, scan=scanlogic.scan_section(scan))


def without_sensitive(diff, old_s, old_sections, new_s, new_sections, scan_schedule):
	"""The change without its sensitive part (applied at once in mode "confirm"). -> (settings, sections)"""
	s = dict(new_s)
	for key in diff["upload"]:
		s[key] = old_s.get(key, "")
	if any(k in diff["upload"] for k in SENSITIVE_SWITCHES):
		s.update(layout.only_satellite_for(s))
	if diff.get("services"):
		s["services"] = False
	sections = {k: dict(v) for k, v in (new_sections or {}).items()}
	if diff["sat_source"]:
		sections["satellites"] = dict(sections.get("satellites") or {}, source=layout.sat_settings(old_sections)["source"])
	if diff.get("new_channels"):
		sections["satellites"] = dict(sections["satellites"], new_channels="no")
	old_scan = scanlogic.scan_settings((old_sections or {}).get("scan"))
	if diff.get("full") or diff.get("lamedb"):
		sections = _scan_with(sections, source=old_scan["source"])
	if diff.get("schedule"):
		sections = _scan_with(sections, schedule="off")
	if diff.get("positioner"):
		sections = _scan_with(sections, positioner=False)
	if diff.get("uploads"):
		sections = _scan_with(sections, upload=False)
	if diff["contribute"]:
		sections = layout.apply_contribute(sections, False, scan_schedule)
	return uploader.normalize(s), sections


def with_changes(diff, s, sections):
	"""diff applied to the current settings (after Yes on the TV). -> (settings, sections)"""
	s = dict(s, **diff["upload"])
	if any(k in diff["upload"] for k in SENSITIVE_SWITCHES):
		s.update(layout.only_satellite_for(s))
	if diff.get("services"):
		s["services"] = True
	s = uploader.normalize(s)
	sections = {k: dict(v) for k, v in (sections or {}).items()}
	if diff["sat_source"]:
		sections["satellites"] = dict(layout.sat_section(layout.sat_settings(sections)), source=diff["sat_source"])
	if diff.get("new_channels"):
		sections["satellites"] = dict(layout.sat_section(layout.sat_settings(sections)), new_channels="yes")
	if diff.get("full"):
		sections = _scan_with(sections, source="full")
	if diff.get("lamedb"):
		sections = _scan_with(sections, source="lamedb")
	if diff.get("schedule"):
		sections = _scan_with(sections, schedule=diff["schedule"])
	if diff.get("positioner"):
		sections = _scan_with(sections, positioner=True)
	if diff.get("uploads"):
		sections = _scan_with(sections, upload=True)
	if diff["contribute"]:
		s = dict(s, **diff["contribute"]["upload"])
		s = uploader.normalize(dict(s, **layout.only_satellite_for(s)))
		sections = _scan_with(sections, **diff["contribute"]["scan"])
		sections = layout.apply_contribute(sections, True, diff["contribute"]["scan"]["schedule"])
	return s, sections


def packed(lines, width=70):
	"""Neighbouring lines together on one line of a MessageBox (which can not scroll), as long as they fit."""
	out = lines[:1]
	for line in lines[1:]:
		if len(out[-1]) + 2 + len(line) <= width:
			out[-1] += ", " + line
		else:
			out.append(line)
	return out


LABELS = dict([(key, label) for key, label, _hint in FIELDS] + list(layout.SHARE_LABELS.items()))


def describe(diff, old_s, old_sections):
	"""One translated line per sensitive change, for the question on the TV. The token is never shown."""
	def shown(value):
		value = str(value)
		return (value[:57] + "...") if len(value) > 60 else (value or _("(empty)"))
	lines = []
	on = diff["contribute"]
	if on:  # with every value, so the lines below about a part of them are not needed
		lines.append("%s: %s" % (_("Contribute scans"), _("on")))
	for key in SENSITIVE_SWITCHES:
		if key in diff["upload"] and not on:
			lines.append("%s: %s" % (_(LABELS[key]), _("on")))
	for key in SENSITIVE_UPLOAD:
		if key not in diff["upload"]:
			continue
		if key == "token":
			lines.append("%s: %s" % (_("Access token"), _("new token") if diff["upload"][key] else _("will be removed")))
		else:
			lines.append("%s: %s -> %s" % (_(LABELS[key]), shown(old_s.get(key, "")), shown(diff["upload"][key])))
	if diff["sat_source"]:
		lines.append("%s: %s -> %s" % (_("Source (branch:path)"), shown(layout.sat_settings(old_sections)["source"]), shown(diff["sat_source"])))
	if diff.get("new_channels"):
		lines.append("%s: %s" % (_(layout.NEW_CHANNELS_LABEL), _("on")))
	warning = [_(layout.SHARE_WARNING)] if any(k in diff["upload"] for k in SENSITIVE_SWITCHES) else []
	if on:
		lines += layout.consent_lines(on["upload"], on["scan"], uploader.box_model())
		return packed(lines[:-2]) + lines[-2:] + warning if warning else lines  # with it, short lines share one: all of it has to fit
	if diff.get("schedule"):
		lines.append("%s: %s" % (_("Automatic scan"), _(dict(SCHEDULES)[diff["schedule"]])))
	if diff.get("lamedb"):
		lines.append("%s: %s" % (_("Scan type"), _(dict(SOURCES)["lamedb"])))
	if diff.get("services"):
		lines.append("%s: %s" % (_(layout.SERVICES_LABEL), _("on")))
	if diff.get("full"):
		lines.append("%s: %s" % (_("Scan type"), _("full scan, channel list restored afterwards")))
	if diff.get("positioner"):
		lines.append("%s: %s" % (_("Also scan behind a positioner"), _("on")))  # the names of the page
	if diff.get("uploads"):
		lines.append("%s: %s" % (_("Send right after the scan"), _("on")))
	return lines + warning


class Pending:
	"""At most one change that waits for Yes on the TV: a new one replaces the old one, it expires after ttl seconds.
	The outcome of the last one (applied, refused, expired, withdrawn) stays readable for the page until the next save, at
	most ttl seconds."""

	def __init__(self, ttl=CONFIRM_TTL, clock=time.monotonic):
		self.ttl = ttl
		self.clock = clock
		self.lock = threading.Lock()
		self.item = None
		self.count = 0

	def propose(self, diff, lines):
		with self.lock:
			self.count += 1
			self.item = {"id": self.count, "diff": diff, "lines": list(lines), "state": "waiting", "expires": self.clock() + self.ttl}
			return self.count

	def _end(self, state):
		self.item["state"], self.item["ended"] = state, self.clock()

	def _check(self):
		if self.item and self.item["state"] == "waiting" and self.clock() >= self.item["expires"]:
			self._end("expired")
		elif self.item and self.item["state"] != "waiting" and self.clock() >= self.item["ended"] + self.ttl:
			self.item = None

	def forget_outcome(self):
		"""Something else was saved: the page no longer tells how the change before it ended."""
		with self.lock:
			if self.item and self.item["state"] != "waiting":
				self.item = None

	def waiting(self):
		"""The change that waits now (a copy), or None."""
		with self.lock:
			self._check()
			return dict(self.item) if self.item and self.item["state"] == "waiting" else None

	def status(self):
		with self.lock:
			self._check()
			if not self.item:
				return {"state": "idle", "remaining": 0}
			return {"state": self.item["state"], "remaining": max(0, int(self.item["expires"] - self.clock())), "id": self.item["id"]}

	def answer(self, ident, yes):
		"""Yes or No on the TV for change ident. -> its diff when it is to be applied, else None (No, replaced, expired)."""
		with self.lock:
			self._check()
			if not self.item or self.item["id"] != ident or self.item["state"] != "waiting":
				return None
			self._end("applied" if yes else "refused")
			return self.item["diff"] if yes else None

	def withdraw(self):
		"""Withdrawn on the page before an answer on the TV (the question there closes). -> True when one waited."""
		with self.lock:
			self._check()
			if self.item and self.item["state"] == "waiting":
				self._end("withdrawn")
				return True
			return False

	def expire(self, ident):
		"""The question on the TV for change ident ended without an answer (its timeout): expired, not refused."""
		with self.lock:
			if self.item and self.item["id"] == ident and self.item["state"] == "waiting":
				self._end("expired")


def tv_answer(answer, deadline, now, margin=2.0):
	"""What the answer of the MessageBox on the TV means: "yes", "no", "timeout" or None (closed by the plugin because
	the change was replaced or expired). The MessageBox gives its default (No) when its timeout runs out, at most a
	second before the change expires: a No that close to the deadline is the timeout, not a person saying No."""
	if answer is None:
		return None
	if answer:
		return "yes"
	return "timeout" if now >= deadline - margin else "no"


# --- GitHub sign-in ---------------------------------------------------------------------------------------------

class GitHubSignIn:
	"""Runs the device flow once at a time (start() hands run() to spawn, a thread), and saves the token and the
	login as fork owner when it succeeds. The screen on the TV and the page read snapshot()."""

	def __init__(self, conf, transport=None, sleep=time.sleep, clock=time.monotonic):
		self.conf = conf
		self.transport = transport or uploader.urllib_transport
		self.sleep = sleep
		self.clock = clock
		self.lock = threading.Lock()
		self.state = "idle"  # idle, starting, waiting, done, error
		self.user_code = self.uri = self.message = self.login = ""
		self.expires = 0
		self.attempt = 0  # the number of the last sign-in; cancelling raises it too
		self.scope = uploader.GITHUB_SCOPE

	def snapshot(self):
		with self.lock:
			return {"state": self.state, "user_code": self.user_code, "uri": self.uri, "message": self.message,
				"login": self.login, "remaining": max(0, int(self.expires - self.clock())) if self.state == "waiting" else 0}

	def running(self):
		return self.state in ("starting", "waiting")

	def start(self, spawn, sync_fork=None):
		"""-> True when a sign-in runs (a new one or one that was running already). sync_fork: the value on the TV
		screen, when it is not saved yet (else the saved one): with it on, the sign-in also asks for "workflow"."""
		with self.lock:
			if self.state in ("starting", "waiting"):
				return True
			s, _unused = load_settings(self.conf)
			if sync_fork is not None:
				s = dict(s, sync_fork=bool(sync_fork))
			self.scope = uploader.github_scope(s)
			client_id = uploader.github_client_id(s)
			self.user_code = self.uri = self.login = ""
			if not client_id:
				self.state, self.message = "error", uploader.CLIENT_ID_MISSING
				return False
			self.state, self.message = "starting", "asking GitHub for a code"
			self.attempt += 1
			attempt = self.attempt
		spawn(self.run, client_id, attempt)
		return True

	def cancel(self):
		"""Ends the sign-in at once for the screens: a new one can start, and what the thread of this one still gets from
		GitHub is ignored."""
		with self.lock:
			self.attempt += 1
			if self.state in ("starting", "waiting"):
				self.state = "idle"
				self.user_code = self.uri = self.message = ""

	def run(self, client_id, attempt):
		"""In a thread. attempt: the number start() gave it; with another one in self.attempt it was cancelled."""
		def ended(message):
			with self.lock:
				if attempt == self.attempt:
					self.state, self.message = "error", message
		try:
			code = uploader.device_code(client_id, self.transport, scope=self.scope)
			with self.lock:
				if attempt != self.attempt:
					return
				self.state, self.user_code, self.uri = "waiting", code["user_code"], code["verification_uri"]
				self.expires = self.clock() + code["expires_in"]
				self.message = "enter the code at %s" % code["verification_uri"]
			token = uploader.poll_device_token(client_id, code, self.transport, self.sleep, self.clock, lambda: attempt != self.attempt)
			login = uploader.github_user(token, self.transport)
			with SETTINGS_LOCK, self.lock:
				if attempt != self.attempt:
					return
				s, sections = load_settings(self.conf)
				save_settings(self.conf, uploader.normalize(dict(s, token=token, fork_owner=login)), sections)
				self.state, self.login = "done", login
				self.message = uploader.Message(N_("signed in as %(login)s; the token is saved"), login=login)
		except uploader.UploadError as e:
			ended(uploader.message_of(e))
		except Exception as e:  # never let the thread die silently
			ended("%s: %s" % (type(e).__name__, e))


# --- the page ---------------------------------------------------------------------------------------------------

class Work:
	"""An answer that needs a blocking call first: plugin.py runs fn() in a thread and sends then(result)."""

	def __init__(self, fn, then):
		self.fn = fn
		self.then = then


def apply_headers(request, headers):
	"""Puts the response headers of handle() on a twisted request. A Set-Cookie goes into request.cookies (what
	request.addCookie does): when the response starts, twisted writes the cookies of that list as the Set-Cookie
	headers and replaces a Set-Cookie set with setHeader, so the session cookie of this page would be lost whenever
	OpenWebif adds its own (TWISTED_SESSION, on the first visit) and the first form would always be refused."""
	for name, value in headers:
		cookies = getattr(request, "cookies", None)
		if name.lower() == "set-cookie" and isinstance(cookies, list):
			cookies.append(value if isinstance(value, bytes) else value.encode("utf-8"))
		else:
			request.setHeader(name, value)


def first_of(args, name):
	"""The first value of a field of a request, or None."""
	return (args.get(name) or [None])[0]


def esc(text):
	return html.escape(str(text), quote=True)


STYLE = """body{font-family:system-ui,sans-serif;margin:0;padding:1em;max-width:40em;background:#f4f5f7;color:#222}
h1{font-size:1.3em;margin:.2em 0 .8em}h2{font-size:1.05em;margin:1.4em 0 .4em}
label{display:block;margin:.7em 0 .2em;font-weight:600}small{display:block;color:#666;font-weight:400}
input[type=text],input[type=password],select{width:100%;box-sizing:border-box;padding:.55em;font-size:1em;border:1px solid #bbb;border-radius:6px;background:#fff}
.sats label,.check{font-weight:400;display:flex;align-items:center;gap:.5em;margin:.35em 0}
button{font-size:1em;padding:.7em 1.1em;margin:.8em 0 0;margin-inline-end:.4em;border:0;border-radius:6px;background:#1f6feb;color:#fff}
fieldset{border:1px solid #ccc;border-radius:8px;margin:1em 0;padding:.4em .9em .9em}legend{font-weight:700;padding:0 .3em}
button.second{background:#57606a}.msg{padding:.7em;border-radius:6px;margin:.6em 0}.ok{background:#dafbe1}.err{background:#ffebe9}.warn{background:#fff8c5}
.code{font-size:2em;letter-spacing:.15em;font-family:monospace;font-weight:700}a{color:#0969da}pre{white-space:pre-wrap}
a.button{display:inline-block;font-size:1em;padding:.7em 1.1em;margin:.8em 0 0;margin-inline-end:.4em;border-radius:6px;background:#1f6feb;color:#fff;text-decoration:none}
details{margin:.8em 0}summary{font-weight:700;cursor:pointer}details.developers{border-top:1px dashed #cf222e;padding-top:.4em}
details.developers summary{color:#cf222e}.badge{font-weight:400;font-size:.85em;background:#e7ecf3;border-radius:1em;padding:.1em .6em;margin-inline-start:.4em}[aria-invalid=true]{border:2px solid #cf222e;background:#ffebe9}
button.default{position:absolute;inset-inline-start:0;top:0;width:1px;height:1px;margin:0;padding:0;border:0;overflow:hidden;clip-path:inset(50%)}
fieldset.contribute:has(input[name=contribute]:not(:checked)) .needs{display:none}
.consent{background:#fff;border:1px solid #d0d7de;border-radius:6px;padding:.2em .8em;margin:.6em 0}.consent p{margin:.4em 0}"""


def page(body, refresh=None):
	head = '<meta http-equiv="refresh" content="%s">' % esc(refresh) if refresh else ""
	lang = str(i18n._state["language"]).split(".")[0].replace("_", "-") if i18n._state["translation"] is not None else "en"
	direction = "rtl" if lang.split("-")[0] in ("ar", "fa", "he") else "ltr"
	return ('<!DOCTYPE html><html lang="%s" dir="%s"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
		'<meta name="robots" content="noindex">%s<title>%s</title><style>%s</style></head><body><h1>%s</h1>%s</body></html>'
		% (esc(lang), direction, head, TITLE, STYLE, TITLE, body))


def invalid(name, bad):
	"""The attributes of the field a problem is about: marked and focused, so it is in sight after the page reloads."""
	return ' aria-invalid="true" autofocus' if bad and name == bad else ""


def select(name, choices, value, bad=None):
	options = "".join('<option value="%s"%s>%s</option>' % (esc(v), " selected" if v == value else "", esc(_(t))) for v, t in choices)
	return '<select name="%s" id="%s"%s>%s</select>' % (esc(name), esc(name), invalid(name, bad), options)


def signin_note():
	return _("From this page, %(signin)s needs OpenWebif authentication; start it on the TV instead.") % {"signin": _("Sign in with GitHub")}


def hidden(key, csrf, stamp=""):
	"""The hidden fields of every form: the form token, in mode "key" the key of the QR code, and in the settings form
	which settings it shows (WebConfig.stamp)."""
	return '<input type="hidden" name="csrf" value="%s">' % esc(csrf) + ('<input type="hidden" name="stamp" value="%s">' % esc(stamp) if stamp else "") + ('<input type="hidden" name="key" value="%s">' % esc(key) if key else "")


def country_select(value, bad=None):
	"""The list of countries: "(choose a country)" and every country as "Name (CODE)", sorted by the shown name. The
	names are not translated again by select()."""
	options = "".join('<option value="%s"%s>%s</option>' % (esc(v), " selected" if v == value else "", esc(t)) for v, t in layout.country_choices())
	return '<select name="region" id="region"%s>%s</select>' % (invalid("region", bad), options)


def saved_dishes(text):
	"""The dishes the TV saved in "dishes" (positions west negative, motor)."""
	out = []
	for key in scanlogic.dish_keys(text):
		positions, motor = scanlogic.dish_positions(key)
		out.append({"positions": positions, "motor": motor})
	return out


def dishes_html(s, bad=None):
	"""A choice of the size per dish of the box (the dishes the TV saved in "dishes", layout.dish_choices), and with
	more than one satellite without a motor, which dish each one is on (layout.DISHLAYOUT_LABEL)."""
	sizes = scanlogic.parse_dishes(s.get("dishes", ""))
	parts = []
	keys = scanlogic.dish_keys(s.get("dishes", ""))
	choice = scanlogic.choice_of(saved_dishes(s.get("dishes", "")))
	if len(choice) > 1:
		parts.append("<h2>%s</h2><small>%s</small>" % (esc(_(layout.DISHLAYOUT_LABEL)), esc(_(layout.DISHLAYOUT_HINT))))
		numbers = layout.dish_number_choices(len(choice))
		for p in sorted(choice):
			name = "pos:%d" % p
			parts.append('<label for="%s">%s</label>' % (esc(name), esc(scanlogic.format_position(p % 3600)))
				+ select(name, numbers, str(choice[p]), bad))
	if keys and any(k not in sizes for k in keys):
		parts.append('<div class="msg warn">%s</div>' % esc(_(layout.DISH_MISSING)))
	for i, key in enumerate(keys):
		name = "dish:" + key
		hint = '<small>%s</small>' % esc(_(layout.DISH_HINT)) if i == 0 else ""
		parts.append('<label for="%s">%s%s</label>' % (esc(name), esc(layout.dish_label(key)), hint)
			+ select(name, layout.dish_choices(), sizes.get(key, ""), bad))
	return "".join(parts)


def field_html(name, label, hint, s, bad=None):
	html_ = '<label for="%s">%s%s</label>' % (esc(name), esc(_(label)), "<small>%s</small>" % esc(_(hint)) if hint else "")
	if name == "region":
		return html_ + country_select(s.get(name, ""), bad)
	return html_ + '<input type="text" name="%s" id="%s" value="%s" autocapitalize="none" spellcheck="false"%s>' % (
		esc(name), esc(name), esc(s.get(name, "")), invalid(name, bad))


# The fields of "Contribute scans" in sight (what contributing needs); under Advanced (folded) only what normally stays
# as it is, as on the TV. The token field and Sign in with GitHub are in sight too (form_html), the opt-in fields in
# their own group.
MAIN_FIELDS = ("name", "region")  # the dish is under Advanced
ADVANCED_FIELDS = ("upstream", "fork_owner", "pr_base")
TOKEN_HELP = "https://github.com/%s/blob/main/docs/users/tokens.md#which-token"


COUNTRIES_HINT = N_("The proposal, all, or country codes such as nl,de")
LISTS_INDEX = os.path.join(uploader.SAT_WORKDIR, uploader.INDEX_NAME)  # kept by the last update (channel_lists_update.py)


_proposals = {}  # kind -> (what the proposal was made from, the proposal)


def file_stamp(path):
	try:
		st = os.stat(path)
		return path, st.st_mtime_ns, st.st_size
	except OSError:
		return path, None, None


def network_proposal(kind, ctx, index, workdir):
	"""The countries proposed for cable or terrestrial (uploader.suggest_networks). The list on the box is only read to
	look up the regions or providers set in the tuners, and kept until it changes: parsing a megabyte takes long on a
	receiver, and this runs on the main thread of enigma2, for every view of the page and every opened screen.
	workdir: where the last update kept the table of old and new names, for a name the new list has under another one."""
	names = list(ctx["settings"].get(kind) or [])
	paths = [uploader.network_target(kind), uploader.network_image(kind)] if names else []
	table = [os.path.join(workdir, uploader.regionchoice.table_file(kind))] if names else []
	made_from = (names, [file_stamp(p) for p in paths + table], ctx.get("timezone"), ctx.get("zone_tab"), hash(repr(index)))
	if _proposals.get(kind, (None,))[0] != made_from:
		current = next((data for data in map(uploader._read, paths) if data), None)
		_proposals[kind] = (made_from, uploader.suggest_networks(kind, index, names, current, ctx.get("timezone"), ctx.get("zone_tab"),
			uploader.regionchoice.load_table(workdir, kind) if names else None))
	return dict(_proposals[kind][1])


def lists_proposal(tuners):
	"""{kind: proposal} of cable and terrestrial for the tuners of the box, from the index the last update kept; {} without
	one."""
	kinds = [kind for kind, delivery, _name in layout.COUNTRY_KINDS if delivery in (tuners or ())]
	if not kinds:
		return {}
	try:
		index = uploader.load_json(LISTS_INDEX)
		if not isinstance(index.get("parts"), list) or not index["parts"]:
			return {}
		ctx = uploader.lists_context()
		return dict((kind, network_proposal(kind, ctx, index, os.path.dirname(LISTS_INDEX))) for kind in kinds)
	except Exception:
		return {}


def lists_html(tuners, bad=None, raw=None):
	"""The choice of the lists per country and position (/etc/channel-lists-update.conf, shared with the TV, the lite
	plugin and channel-lists-update.sh): Satellites, the countries of cables.xml and terrestrial.xml, the search lists.
	raw: the form as it was sent, after a problem: shown as typed."""
	conf, raw = uploader.read_lists_conf(), raw or {}
	proposal = lists_proposal(tuners)
	sat = raw.get("lists_satellites") or uploader.selection_text("satellites", conf) or "default"
	parts = ["<h2>%s</h2><small>%s</small>" % (esc(layout.screen_title("lists")), esc(_(layout.DESCRIPTIONS["lists"])))]
	parts.append('<label for="lists_satellites">%s<small>%s</small></label>' % (esc(_("Satellites")), esc(_(layout.DESCRIPTIONS["lists_satellites"])))
		+ select("lists_satellites", layout.sat_list_choices(uploader.box_strength(), None, sat), sat, bad))
	for kind, delivery, name in layout.COUNTRY_KINDS:
		if delivery not in (tuners or ()):
			continue
		p = proposal.get(kind) or {}
		hint = _(COUNTRIES_HINT)
		if p.get("codes"):
			hint += ". " + _(layout.MODE_DEFAULT) % {"countries": ", ".join(c.upper() for c in p["codes"])}
		if p.get("neighbours"):  # the border area: add them to the codes
			hint += ". %s: %s" % (_(layout.BORDER), ", ".join(c.upper() for c in p["neighbours"]))
		field = "lists_" + kind
		parts.append('<label for="%s">%s<small>%s</small></label>' % (field, esc(_(layout.COUNTRIES_IN) % {"file": name}), esc(hint))
			+ '<input type="text" name="%s" id="%s" value="%s" placeholder="auto" autocapitalize="none" spellcheck="false"%s>' % (
				field, field, esc(raw.get(field, uploader.selection_text(kind, conf))), invalid(field, bad)))
	if "cable" in (tuners or ()):
		search = "extended" if (conf.get(uploader.SEARCH_KEY) or "").strip().lower() == "extended" else "short"
		search = raw.get("lists_search") or search
		parts.append('<label for="lists_search">%s<small>%s</small></label>' % (esc(_(layout.SEARCH_LABEL)), esc(_(layout.DESCRIPTIONS["lists_search"])))
			+ select("lists_search", layout.search_choices(), search, bad))
	return '<input type="hidden" name="has_lists" value="1">' + "".join(parts)


def apply_lists_form(form):
	"""-> ({key: value or None} for uploader.write_lists_conf, problem or ""); ({}, "") without the fields."""
	if "has_lists" not in form:
		return {}, ""
	conf = uploader.read_lists_conf()
	out = {}
	if "lists_satellites" in form:
		sat = (form.get("lists_satellites") or "default").strip()
		if sat != "default":
			try:
				uploader.parse_selection("satellites", sat)
			except uploader.UploadError:
				return {}, page_problem(N_("unknown choice of satellites"), "lists_satellites")
		out[uploader.LISTS_KEYS["satellites"]] = None if sat == "default" else sat
	for kind, _delivery, _name in layout.COUNTRY_KINDS:
		field = "lists_" + kind
		if field not in form:
			continue
		text = (form.get(field) or "").strip().lower().replace(" ", "")
		try:
			uploader.parse_selection(kind, text)
		except uploader.UploadError:
			return {}, page_problem(N_("use auto, all or country codes such as nl,de"), field)
		# The proposal ("" or "auto") is the default of every box: it removes the key, as Proposal on the TV does,
		# unless COUNTRIES= of the script would otherwise decide. Any other choice is kept as typed.
		if text in ("", "auto"):
			text = "auto" if (conf.get(uploader.COUNTRIES_KEY) or "").strip() else None
		out[uploader.LISTS_KEYS[kind]] = text
	if "lists_search" in form:
		out[uploader.SEARCH_KEY] = "extended" if form.get("lists_search") == "extended" else None
	if all((conf.get(k) or None) == (v or None) for k, v in out.items()):
		return {}, ""
	return out, ""


def check_html(name, label, on):
	return '<label class="check"><input type="checkbox" name="%s" value="yes"%s> %s</label>' % (esc(name), " checked" if on else "", esc(_(label)))


def share_html(s, tuners, source=None, bad=None):
	"""The opt-in for cable and terrestrial data, only for the tuners of the box; with the privacy text, and a warning
	when an opt-in is on while the scan type (source) is the transponder check or the full scan (satellites only)."""
	shown = [d for d in ("cable", "terrestrial") if d in (tuners or ())]
	if not shown:
		return ""
	labels = {name: (label, hint) for name, label, hint in FIELDS}
	parts = ["<fieldset><legend>%s</legend>" % esc(_(layout.SHARE_HEADER)), '<div class="msg warn">%s</div>' % esc(_(layout.SHARE_WARNING))]
	for delivery in shown:
		switch, group = SHARE_FIELDS[delivery]
		parts.append('<input type="hidden" name="has_%s" value="1">' % switch + check_html(switch, layout.SHARE_LABELS[switch], s.get(switch)))
		parts.append(field_html(group, labels[group][0], labels[group][1], s, bad))
	if any(not shares(s, SHARE_FIELDS[d][0]) for d in shown):
		parts.append(check_html("agree_share", layout.SHARE_AGREE, False))
	if source == "full" and any(s.get(SHARE_FIELDS[d][0]) for d in shown):
		parts.append('<div class="msg warn">%s</div>' % esc(_(layout.SHARE_SOURCE_NOTE)))
	parts.append("</fieldset>")
	return "".join(parts)


def typed_values(raw, s, sections, satellites):
	"""What the page shows: the saved values, and after a problem the values as they were sent (also a wrong one, so it
	can be corrected and nothing typed is lost). -> (s, values of the other fields by form name)."""
	scan = scanlogic.scan_settings((sections or {}).get("scan"))
	sat = layout.sat_settings(sections)
	v = {"sat_schedule": sat["schedule"], "sat_weekday": str(sat["weekday"]), "sat_time": "%02d:%02d" % tuple(sat["time"]),
		"sat_window": str(sat["window"]), "whats_new": sat["whats_new"], "report_problems": sat["report_problems"], "new_channels": sat["new_channels"], "sat_source": sat["source"],
		"contribute": layout.plugin_settings(sections)["contribute"], "schedule": layout.displayed_scan_schedule(sections),
		"weekday": str(scan["weekday"]), "time": "%02d:%02d" % tuple(scan["time"]), "window": str(scan["window"]),
		"source": scan["source"], "upload": scan["upload"], "positioner": scan["positioner"],
		"positions": layout.shown_positions(scan["positions"], [pos for pos, _name in satellites])}
	v["catch_up"] = layout.window_value(v)
	for kind, _delivery, _file in layout.NETWORK_KINDS:
		v["sat_" + kind] = sat[kind]
	if raw is None:
		return s, v
	s = dict(s, **{k: raw[k] for k, _l, _h in FIELDS if k in raw})
	for key in ("sat_schedule", "sat_weekday", "sat_time", "sat_window", "sat_source", "schedule", "weekday", "time", "window", "source", "catch_up"):
		if key in raw:
			v[key] = raw[key]
	if "schedule" in raw:  # the whole form: an unchecked box is off
		v["positions"] = [n for n in (small_number(p) for p in raw.get("positions") or []) if n is not None]
		for key in ("whats_new", "report_problems", "contribute", "upload", "positioner", "services"):
			v[key] = raw.get(key) == "yes"
		s["services"] = v.pop("services")
		if "has_new_channels" in raw:
			v["new_channels"] = raw.get("new_channels") == "yes"
		for key in ["sat_" + kind for kind, _d, _f in layout.NETWORK_KINDS]:
			if "has_" + key in raw:
				v[key] = raw.get(key) == "yes"
		for key in ("sync_fork",) + SENSITIVE_SWITCHES:
			if "has_" + key in raw:
				s[key] = raw.get(key) == "yes"
	return s, v


def form_html(s, sections, satellites, key, token_set, whats_new=None, csrf="", signin=True, login="", region_missing=False, tuners=(),
		raw=None, bad=None, fork_behind=None, stamp=""):
	"""The page has the parts of the main screen on the TV, in the same order, each as a card with its state in the
	heading and its own Save button: Update lists, Contribute scans, Test and report a problem, Advanced (with the
	fields for developers folded apart).
	signin: offer "Sign in with GitHub" (not in mode "confirm": its token would be saved without Yes on the TV).
	raw: the form as it was sent, after a problem (bad: the field it is about): shown as typed, the folded part open.
	fork_behind: the last upload was not sent because the fork is behind (uploader.fork_behind: its url).
	stamp: which saved settings the form shows (WebConfig.stamp)."""
	s, v = typed_values(raw, s, sections, satellites)
	contribute = v["contribute"]
	opened = " open" if raw is not None else ""  # after a problem every folded part is open: the marked field is in sight
	days = [(str(i), d) for i, d in enumerate(scanlogic.WEEKDAYS)]  # translated by select()
	labels = {name: (label, hint) for name, label, hint in FIELDS}
	state = {"sat_schedule": v["sat_schedule"], "contribute": contribute, "token_set": token_set, "login": login}

	def time_input(name, label):
		return '<label for="%s">%s</label><input type="time" name="%s" id="%s" value="%s"%s>' % (
			name, esc(label), name, name, esc(v[name]), invalid(name, bad))

	def check(name, label, on, hint=None):
		return '<label class="check"><input type="checkbox" name="%s" value="yes"%s> %s</label>%s' % (
			name, " checked" if on else "", esc(label), "<small>%s</small>" % esc(hint) if hint else "")

	def card(cls, title, badge=""):
		return '<fieldset class="%s"><legend>%s%s</legend>' % (cls, esc(title), ' <span class="badge">%s</span>' % esc(badge) if badge else "")

	save = '<button name="action" value="save">%s</button>' % esc(_("Save"))
	# Enter in a field saves: the first button of a form is its default, so a hidden Save comes first
	parts = ['<form method="post" action="" autocomplete="off">' + hidden(key, csrf, stamp)
		+ '<button name="action" value="save" class="default" tabindex="-1" aria-hidden="true">%s</button>' % esc(_("Save"))]
	# 1. Update lists
	parts.append(card("lists", layout.screen_title("satellites"), layout.main_values(state)["satellites"]))
	parts.append("<small>%s</small>" % esc(_(layout.DESCRIPTIONS["main:satellites"])))
	parts.append('<label for="sat_schedule">%s<small>%s</small></label>' % (esc(_("Automatic update")), esc(_(layout.DESCRIPTIONS["sat_schedule"])))
		+ select("sat_schedule", SAT_SCHEDULES, v["sat_schedule"], bad))
	parts.append('<label for="sat_weekday">%s</label>' % esc(_("Day (weekly)")) + select("sat_weekday", days, v["sat_weekday"], bad))
	parts.append(time_input("sat_time", _("Time")))
	for kind, delivery, name in layout.NETWORK_KINDS:
		if delivery in (tuners or ()):
			parts.append('<input type="hidden" name="has_sat_%s" value="1">' % kind + check("sat_" + kind, _(layout.ALSO_UPDATE) % {"file": name}, v["sat_" + kind]))
	parts.append(lists_html(tuners, bad, raw))
	if whats_new:
		parts.append('<label>%s</label><pre>%s</pre>' % (esc(_("What's new")), esc("\n".join(whats_new))))
	parts.append(save + "</fieldset>")
	# 2. Contribute scans
	parts.append(card("contribute", layout.screen_title("contribute"), layout.contribute_value(state)))
	parts.append(check("contribute", _("Contribute scans"), contribute, _(layout.DESCRIPTIONS["main:contribute"])))
	if fork_behind:
		parts.append(fork_behind_html(fork_behind["url"]))
		if token_set and not uploader.signed_in_token(s.get("token")):  # made by hand: a new one with "workflow"
			parts.append('<label for="token">%s</label><input type="password" name="token" id="token" value="" '
				'autocomplete="new-password"%s>' % (esc(_(layout.FORK_NEW_TOKEN)), invalid("token", bad)))
	# What contributing needs is in sight as soon as it is on (hidden while it is off, where the browser can):
	# the link to GitHub (sign in or a token: one of the two), the receiver name and the country.
	parts.append('<div class="needs">')
	# What becomes public and when, the text of the consent screen on the TV: in sight as soon as the
	# switch is ticked, before Save
	hm = scanlogic.parse_time(v["time"])
	parts.append('<div class="consent">%s</div>' % "".join("<p>%s</p>" % esc(line) for line in layout.consent_text(
		{"scan_schedule": v["schedule"], "source": v["source"], "satellites": satellites, "ticked": v["positions"]}, scanlogic.int_in(v["weekday"], 0, 6, 6), hm).split("\n")))
	parts.append("<h2>GitHub</h2>")
	if token_set:
		parts.append("<p><b>%s</b></p>" % esc(layout.linked_text(s.get("token"), login)))
	else:
		parts.append('<div class="msg warn">%s</div>' % esc(_(layout.LINK_MISSING)))
		if uploader.github_client_id(s) and signin:
			parts.append('<button name="action" value="github" class="second">%s</button>' % esc(_(layout.SIGNIN_LABEL)))
			parts.append("<small>%s</small>" % esc(_(layout.SIGNIN_HINT)))
		elif uploader.github_client_id(s):
			parts.append("<p><b>%s</b><small>%s %s</small></p>" % (esc(_(layout.SIGNIN_LABEL)), esc(signin_note()), esc(_(layout.SIGNIN_HINT))))
		else:
			parts.append('<p><small>%s</small></p>' % esc(_(layout.SIGNIN_UNAVAILABLE)))
		parts.append('<label for="token">%s<small>%s <a href="%s" target="_blank" rel="noopener noreferrer">%s</a></small></label>' % (
			esc(_(layout.TOKEN_LABEL)), esc(_(layout.TOKEN_HINT)), esc(TOKEN_HELP % uploader.UPSTREAM), esc(_("Which token?"))))
		parts.append('<input type="password" name="token" id="token" value="" autocomplete="new-password"%s>' % invalid("token", bad))
		parts.append('<small>%s</small>' % esc(_("The token is stored on the receiver; anyone with root access to the receiver can read it. "
			"Give it as few rights as possible and revoke it on GitHub when you stop.")))
	if contribute and (region_missing or not uploader.countries.valid(s.get("region"))):
		parts.append('<div class="msg warn">%s</div>' % esc(_(layout.COUNTRY_MISSING)))
	for name in MAIN_FIELDS:
		parts.append(field_html(name, labels[name][0], labels[name][1], s, bad))
	parts.append(dishes_html(s, bad))
	parts.append(check("services", _(layout.SERVICES_LABEL), s.get("services", True), _(layout.SERVICES_HINT)))
	parts.append("<h2>%s</h2>" % esc(layout.screen_title("scan")))
	parts.append('<label for="schedule">%s</label>' % esc(_("Automatic scan")) + select("schedule", SCHEDULES, v["schedule"], bad))
	parts.append('<label for="weekday">%s</label>' % esc(_("Day (weekly)")) + select("weekday", days, v["weekday"], bad))
	parts.append(time_input("time", _("Time")))
	parts.append('<label for="source">%s<small>%s</small></label>' % (esc(_("Scan type")), esc(layout.source_text({"satellites": satellites, "ticked": v["positions"]})))
		+ select("source", SOURCES, v["source"], bad))
	parts.append('<label>%s<small>%s</small></label><div class="sats">' % (esc(_("Satellites to scan")), esc(_("none chosen = all"))))
	for pos, name in satellites:
		parts.append('<label><input type="checkbox" name="positions" value="%d"%s> %s</label>' % (pos, " checked" if pos in v["positions"] else "", esc(name)))
	if not satellites:
		parts.append("<small>%s</small>" % esc(_("no satellites configured for the tuners")))
	parts.append("</div>")
	parts.append(share_html(s, tuners, v["source"], bad))
	parts.append("</div>")
	parts.append(save + '<button name="action" value="test" class="second">%s</button></fieldset>' % esc(_("Test connection")))
	# 3. Test and report a problem
	parts.append('%s<small>%s</small><button name="action" value="report" class="second">%s</button></fieldset>'
		% (card("test", layout.screen_title("test")), esc(_("Runs the self-test of the plugin and makes a report for a GitHub issue "
		"(no token, IP addresses, host names or serial numbers).")), esc(_("Self-test and report"))))
	# 4. Advanced: what hardly anyone needs, and apart from it what only developers change
	parts.append(card("advanced", layout.screen_title("advanced")))
	parts.append("<small>%s</small>" % esc(_(layout.DESCRIPTIONS["main:advanced"])))
	parts.append('<label for="catch_up">%s<small>%s</small></label>' % (esc(_(layout.WINDOW_LABEL)), esc(_(layout.DESCRIPTIONS["catch_up"])))
		+ select("catch_up", catch_up_choices(v), v["catch_up"], bad))
	parts.append(check("whats_new", _("Show what's new after an update"), v["whats_new"], _(layout.DESCRIPTIONS["sat_whats_new"])))
	parts.append(check("report_problems", _(layout.REPORT_PROBLEMS_LABEL), v["report_problems"], _(layout.DESCRIPTIONS["sat_report"])))
	if satellites:
		parts.append('<input type="hidden" name="has_new_channels" value="1">' + check("new_channels", _(layout.NEW_CHANNELS_LABEL), v["new_channels"],
			_(layout.NEW_CHANNELS_HINT)))
	parts.append(check("upload", _("Send right after the scan"), v["upload"], _(layout.DESCRIPTIONS["upload"])))
	parts.append(check("positioner", _("Also scan behind a positioner"), v["positioner"], _(layout.DESCRIPTIONS["positioner"])))
	parts.append('<input type="hidden" name="has_sync_fork" value="1">' + check("sync_fork", _(layout.SYNC_FORK_LABEL), s.get("sync_fork", False), _(layout.SYNC_FORK_HINT)))
	parts.append('<details class="developers"%s><summary>%s</summary>' % (opened, esc(_(layout.DEVELOPERS_HEADER))))
	for name in ADVANCED_FIELDS:
		parts.append(field_html(name, labels[name][0], labels[name][1], s, bad))
	parts.append('<label for="sat_source">%s<small>%s</small></label><input type="text" name="sat_source" id="sat_source" value="%s" autocapitalize="none" spellcheck="false"%s>' % (
		esc(_("Source (branch:path)")), esc(_("Where the file comes from in the repository; leave it as it is.")), esc(v["sat_source"]), invalid("sat_source", bad)))
	parts.append("</details>" + save + "</fieldset>")
	parts.append('<p><small>%s</small></p>' % esc(_("This page is not encrypted: use it only on your own network.")))
	if layout.translation_note():
		parts.append('<p><small>%s</small></p>' % esc(layout.translation_note()))
	if token_set:  # last, so that Enter in a field never presses it (the first button of a form is the default)
		parts.append('<button name="action" value="forget" class="second">%s</button>' % esc(_("Forget the token")))
	parts.append('</form>')
	return "".join(parts)


def catch_up_choices(v):
	"""The choices of "Catch up a missed time" on the page (as on the TV): the usual windows, the ones of the file, and
	"own setting" while the two windows of the file differ."""
	minutes = sorted(set(scanlogic.WINDOW_CHOICES) | {n for n in (small_number(x) for x in (v.get("window", 0), v.get("sat_window", 0))) if n is not None})
	out = [(str(m), layout.window_label(m)) for m in minutes]
	if v.get("catch_up") == "own":
		out.append(("own", layout.WINDOW_OWN))
	return out


def report_html(text, url, nonce=""):
	"""The report with "Open a GitHub issue with this report" (filled in as far as the link allows; when the report is
	too long for it, the page says to copy it first) and "Copy report" (a small script with the nonce of the page)."""
	shortened = "(shortened:" in urllib.parse.unquote_plus(url)
	out = ('<div class="msg ok"><b>%s</b><p>%s</p><p><a class="button" href="%s" target="_blank" rel="noopener noreferrer">%s</a>'
		'<button type="button" id="copy" class="second">%s</button> <span id="copied"></span></p>' % (esc(_("Report")),
		esc(_("Copy the report below into a new issue, or open the issue with the report filled in (a GitHub account is needed).")),
		esc(url), esc(_("Open a GitHub issue with this report")), esc(_("Copy report"))))
	if shortened:
		out += '<p class="msg warn">%s</p>' % esc(_("The report is too long for the link: copy it first and paste it into the issue."))
	out += '<textarea id="report" readonly rows="16" style="width:100%%;font-family:monospace">%s</textarea></div>' % esc(text)
	if nonce:
		out += ('<script nonce="%s">document.getElementById("copy").onclick=function(){var t=document.getElementById("report");'
			't.focus();t.select();var ok=false;try{ok=document.execCommand("copy");}catch(e){}'
			'if(!ok&&navigator.clipboard){navigator.clipboard.writeText(t.value);}'
			'document.getElementById("copied").textContent=%s;};</script>' % (esc(nonce), json_text(_("Copied."))))
	return out


def json_text(text):
	"""A JavaScript string literal of text that is safe inside a script element."""
	import json
	return json.dumps(text).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def github_html(state, key, csrf="", show_code=True):
	"""The sign-in on the page. show_code: False without a login or key (mode "confirm"): who enters the code first links
	the receiver to their own account, so any device on the network only sees that one runs."""
	st = state["state"]
	if st == "idle":
		return ""
	if st in ("starting", "waiting"):
		body = '<div class="msg warn"><b>%s</b>' % esc(_("Sign in with GitHub"))
		if not show_code:
			if st == "waiting":
				body += "<p>%s</p>" % esc(_("Waiting for GitHub (%(minutes)d min left) ...") % {"minutes": (state["remaining"] + 59) // 60})
			return body + "</div>"
		if st == "waiting":
			body += ('<p>%s <a href="%s" target="_blank" rel="noopener noreferrer">%s</a></p><p class="code">%s</p><p>%s</p>' % (
				esc(_("Open this page and enter the code below:")), esc(state["uri"]), esc(state["uri"]), esc(state["user_code"]),
				esc(_("Waiting for GitHub (%(minutes)d min left) ...") % {"minutes": (state["remaining"] + 59) // 60})))
		else:
			body += "<p>%s</p>" % esc(_("Asking GitHub for a code ..."))
		body += ('<form method="post" action="">%s<button name="action" value="github_cancel" class="second">%s</button></form></div>' % (hidden(key, csrf), esc(_("Cancel"))))
		return body
	cls = "ok" if st == "done" else "err"
	return '<div class="msg %s">GitHub: %s</div>' % (cls, esc(layout.translated(state["message"])))


def fork_behind_html(url):
	"""The message about an outdated fork on the page: what happened, the link to the fork and what to do there."""
	return '<div class="msg warn">%s<br><a href="%s" target="_blank" rel="noopener noreferrer">%s</a> (%s)<small>%s</small></div>' % (
		esc(_(layout.FORK_BEHIND)), esc(url), esc(_(layout.FORK_PHONE)), esc(url.replace("https://", "")), esc(_(layout.FORK_PHONE_HOW)))


class WebConfig:
	"""handle(method, args, headers, secure) -> (status, headers, body bytes) or Work. args: name -> [str] (query and
	form); headers: request headers with lower-case names (host, origin, referer, cookie)."""

	def __init__(self, conf, keys, satellites=lambda: [], github=None, spawn=None, transport=None,
			report=None, changes_file=None, auth=lambda secure: False, standby=lambda: False, on_pending=lambda: None,
			pending=None, login=lambda token: "", country=lambda: "", tuners=lambda: set(), facts=None, hostnames=box_hostnames,
			clock=time.monotonic, upload_state=lambda: {}, dishes=lambda: [], changes_state=lambda: {}):
		self.conf = conf
		self.dishes = dishes  # () -> the dishes of the tuner setup (scanlogic.derive_dishes), shown when none are saved
		self.upload_state = upload_state  # () -> the last upload of state.json ({} when none): the page says when the fork is behind
		self.changes_file = changes_file
		self.changes_state = changes_state  # () -> state.json, for what changed for this box
		self.report = report  # () or (facts) -> (report text, new-issue URL); runs in a thread
		self.facts = facts  # () -> what the report needs from enigma2, read here on the main thread (None: nothing)
		self.keys = keys
		self.satellites = satellites
		self.github = github
		self.spawn = spawn or (lambda fn, *a: threading.Thread(target=fn, args=a, daemon=True).start())
		self.transport = transport or uploader.urllib_transport
		self.auth = auth  # (secure) -> OpenWebif asks for a login (openwebif_auth)
		self.standby = standby  # () -> the receiver is in standby (the question waits until it is switched on)
		self.on_pending = on_pending  # a change waits for Yes on the TV
		self.pending = pending or Pending()
		self.login = login  # (token) -> the GitHub user of the token as last asked, or ""
		self.country = country  # () -> the country of the time zone or language of the box, or ""
		self.tuners = tuners  # () -> the delivery systems of the tuners (uploader.tuner_deliveries)
		self.secret = secrets.token_bytes(32)
		self.hostnames = hostnames  # () -> the host names of the box (the Host header must be one of them or an IP)
		self.clock = clock
		self.expensive = {}  # action -> when it last ran (report, test)
		self.expensive_lock = threading.Lock()
		self.expensive_running = False

	def whats_new(self):
		"""The lines of "What's new", the same as on the TV; [] when there is nothing."""
		known, state = changes.load(self.changes_file) if self.changes_file else None, self.changes_state()
		return changes.whats_new_networks(state, changes.whats_new_lines(state, known) if known or changes.own_entries(state) or changes.channel_details(state) else [])

	def with_dishes(self, s):
		"""s with the dishes of the tuner setup as not chosen when the TV saved none (scanlogic.fill_dishes)."""
		try:
			derived = self.dishes() or []
		except Exception:  # the tuner setup can not be read: the dishes as saved
			derived = []
		return dict(s, dishes=scanlogic.fill_dishes(s.get("dishes", ""), derived))

	# --- request context: session, form token, mode

	def form_token(self, session):
		return hmac.new(self.secret, session.encode(), "sha256").hexdigest()[:40]

	def context(self, args, headers, secure):
		one = lambda name: first_of(args, name)
		session = None
		for part in (headers.get("cookie") or "").split(";"):
			name, _sep, value = part.strip().partition("=")
			if name == COOKIE and re.fullmatch(r"[A-Za-z0-9_-]{20,64}", value):
				session = value
		cookie = None
		if session is None:
			session = secrets.token_urlsafe(24)
			cookie = "%s=%s; Path=/%s; HttpOnly; SameSite=Strict" % (COOKIE, session, PATH)
		claimed = self.keys.claim(one("key"), session)  # the key works once: its rights go to this session
		mode = "key" if self.keys.valid_session(session) else "auth" if self.auth(secure) else "confirm"
		used = not claimed and mode != "key" and self.keys.was_used(one("key"))
		return {"session": session, "cookie": cookie, "csrf": self.form_token(session), "key": "", "mode": mode, "claimed": claimed,
			"sent_csrf": one("csrf") or "", "used": used}

	def stamp(self):
		"""Which saved settings a form shows: a keyed hash of the settings, the token and the choice of the lists. A form
		with another one is of before a change on the TV or in another browser."""
		conf, token = settings_files(self.conf, load_settings(self.conf)[0])
		what = repr((conf, token, sorted(uploader.read_lists_conf().items())))
		return hmac.new(self.secret, what.encode(), "sha256").hexdigest()[:40]

	def outdated(self, form):
		"""True for a form of a page that was opened before the settings changed elsewhere."""
		sent = form.get("stamp")
		return bool(sent) and not hmac.compare_digest(sent.encode(), self.stamp().encode())

	def allowed(self, ctx, headers):
		"""A change needs the form token of this session and a request from a page of this receiver."""
		return bool(ctx["sent_csrf"]) and hmac.compare_digest(ctx["sent_csrf"], ctx["csrf"]) and same_origin(headers)

	def respond(self, status, body, refresh=None, cookie=None, nonce=""):
		headers = list(HEADERS)
		if nonce:  # the report page: its one small script (Copy report) may run
			headers = [(k, v + "; script-src 'nonce-%s'" % nonce if k == "Content-Security-Policy" else v) for k, v in headers]
		if cookie:
			headers.append(("Set-Cookie", cookie))
		return status, headers, page(body, refresh).encode("utf-8")

	def redirect(self, location, cookie=None):
		headers = list(HEADERS) + [("Location", location)]
		if cookie:
			headers.append(("Set-Cookie", cookie))
		return 303, headers, page('<p><a href="%s">%s</a></p>' % (esc(location), esc(TITLE))).encode("utf-8")

	def mode_html(self, ctx):
		if ctx["mode"] == "auth":
			return '<div class="msg ok">%s</div>' % esc(_("Mode: changes are applied at once (OpenWebif authentication is on)."))
		if ctx["mode"] == "key":
			return '<div class="msg ok">%s</div>' % esc(_("Mode: changes are applied at once (the QR code screen is open on the TV)."))
		return '<div class="msg warn">%s<br>%s<br><b>%s</b></div>' % (esc(_("Mode: confirm on the TV. Changes to the account, the "
			"repository or the satellites.xml source, and everything that makes the receiver scan or send more, are applied "
			"only after Yes on the TV; other changes at once.")), esc(_(CONFIRM_TRUTH)),
			esc(_("Turn on OpenWebif authentication to apply these changes without confirming on the TV.")))

	def pending_html(self):
		st = self.pending.status()
		if st["state"] == "waiting":
			text = esc(_("Waiting for Yes on the TV (%(minutes)d min left).") % {"minutes": (st["remaining"] + 59) // 60})
			if self.standby():
				text += "<br>" + esc(_("The receiver is in standby: the question appears when the TV is switched on."))
			return '<div class="msg warn">%s</div>' % text
		texts = {"applied": ("ok", _("Confirmed on the TV and applied.")), "refused": ("err", _("Refused on the TV; nothing was changed.")),
			"expired": ("err", _("Not confirmed in time; nothing was changed.")), "withdrawn": ("warn", _("Withdrawn; nothing was changed."))}
		if st["state"] in texts:
			cls, text = texts[st["state"]]
			return '<div class="msg %s">%s</div>' % (cls, esc(text))
		return ""

	def waiting_html(self, ctx):
		"""The page while a change waits for Yes on the TV: what to do now and a way to withdraw it; no settings form,
		so the refresh of the page loses nothing that was typed."""
		st = self.pending.status()
		text = "<b>%s</b><br>%s" % (esc(_("Look at the TV and choose Yes.")),
			esc(_("Waiting for Yes on the TV (%(minutes)d min left).") % {"minutes": (st["remaining"] + 59) // 60}))
		if self.standby():
			text += "<br>" + esc(_("The receiver is in standby: the question appears when the TV is switched on."))
		return ('<div class="msg warn">%s</div><p><small>%s</small></p><p><small>%s</small></p>'
			'<form method="post" action="">%s<button name="action" value="confirm_withdraw" class="second">%s</button></form>') % (
			text, esc(_("This page refreshes itself.")), esc(_(CONFIRM_TRUTH)), hidden(ctx["key"], ctx["csrf"]), esc(_("Cancel")))

	def show_report(self, ctx, text, url):
		"""The report page the QR code of "Report" on the TV opens (with its key): the report, open an issue, copy."""
		nonce = secrets.token_urlsafe(12)
		back = '<p><a href="?%s">%s</a></p>' % ("key=" + esc(ctx["key"]) if ctx["key"] else "", esc(_("Settings")))
		return self.respond(200, report_html(text, url, nonce) + back, cookie=ctx["cookie"], nonce=nonce)

	def show(self, ctx, message="", cls="ok", s=None, sections=None, status=200, raw=None, bad=None, stamp=None):
		"""The page; raw: after a problem the form as it was sent (shown as typed), bad: the field the problem is about.
		stamp: that of the form the shown values come from (None: the saved settings are shown)."""
		stamp = (raw or {}).get("stamp") or stamp or self.stamp()
		saved_s, saved_sections = load_settings(self.conf)
		saved_s = self.with_dishes(saved_s)
		token_set = bool(saved_s["token"])
		s = s if s is not None else saved_s
		sections = sections if sections is not None else saved_sections
		s = dict(s, name=layout.shown_name(s.get("name"), uploader.box_model()))  # without a name the upload uses the model
		if not uploader.countries.valid(s.get("region")):  # none saved: the country of the box, which counts as chosen
			guess = self.country() or ""
			s = dict(s, region=guess if uploader.countries.valid(guess) else "")
		region_missing = not uploader.countries.valid(s.get("region"))  # only when no country is shown
		gh = self.github.snapshot() if self.github else {"state": "idle"}
		waiting = gh["state"] in ("starting", "waiting") or self.pending.status()["state"] == "waiting"
		refresh = ("5;url=?key=%s" % ctx["key"] if ctx["key"] else "5;url=?") if waiting else None
		if waiting and raw is None:  # a page of its own without the form: the refresh loses nothing that was typed;
			# after a mistake in the form the form stays, with what was typed
			body = self.waiting_html(ctx) if self.pending.status()["state"] == "waiting" else ""
			body += github_html(gh, ctx["key"], ctx["csrf"], ctx["mode"] != "confirm")
			if message:
				body = '<div class="msg %s">%s</div>' % (cls, message) + body
			return self.respond(status, body, refresh, ctx["cookie"])
		body = self.mode_html(ctx) + self.pending_html() + github_html(gh, ctx["key"], ctx["csrf"])
		if message:
			body = '<div class="msg %s">%s</div>' % (cls, message) + body
		job = self.upload_state() or {}
		fork = uploader.fork_behind(job.get("message")) if not job.get("ok") else None
		body += form_html(s, sections, self.satellites(), ctx["key"], token_set, self.whats_new(), ctx["csrf"], ctx["mode"] != "confirm",
			login=self.login(saved_s["token"]) if token_set else "", region_missing=region_missing, tuners=self.tuners(), raw=raw, bad=bad, fork_behind=fork,
			stamp=stamp)
		return self.respond(status, body, None, ctx["cookie"])

	# --- the answer on the TV

	def confirm(self, ident, yes):
		"""Yes or No on the TV for the waiting change ident. -> True when it was applied."""
		diff = self.pending.answer(ident, yes)
		if diff is None:
			return False
		with SETTINGS_LOCK:
			s, sections = with_changes(diff, *load_settings(self.conf))
			save_settings(self.conf, s, sections)
			keep_agreements(s, [k for k in SENSITIVE_SWITCHES if k in diff["upload"]])
		return True

	# --- requests

	def expensive_start(self, action, limited=True):
		"""The self-test report and the connection test download 2 MB and call GitHub (with the token): one at a time,
		and without a login or key (limited: mode "confirm", any device on the network) at most one per minute each.
		-> True when action may run now (it then counts as running)."""
		with self.expensive_lock:
			now = self.clock()
			if self.expensive_running or (limited and now - self.expensive.get(action, -EXPENSIVE_PAUSE) < EXPENSIVE_PAUSE):
				return False
			self.expensive[action] = now
			self.expensive_running = True
			return True

	def expensive_end(self):
		with self.expensive_lock:
			self.expensive_running = False

	def expensive_work(self, fn, then):
		"""Work for the thread that frees the slot of expensive_start afterwards (also after an error)."""
		def run():
			try:
				return fn()
			finally:
				self.expensive_end()
		return Work(run, then)

	def busy_page(self, ctx):
		return self.show(ctx, esc(_("Wait a minute before running it again.")), "warn", status=429)

	def report_job(self):
		"""The function for the thread of the report: enigma2 is not thread-safe, so its part is read now (this runs on
		the main thread, in the request) and handed over."""
		if self.facts is None:
			return self.report
		try:
			facts = self.facts()
		except Exception as e:  # raised in the thread instead: expensive_work then frees the slot
			def failed(error=e):
				raise error
			return failed
		return lambda: self.report(facts)

	def handle(self, method, args, headers=None, secure=False):
		headers = {k.lower(): v for k, v in (headers or {}).items()}
		# DNS rebinding: nothing for a foreign name. Without a Host header (never from a browser) the same-origin check
		# of a change refuses it anyway.
		if headers.get("host") is not None and not host_allowed(headers.get("host"), self.hostnames()):
			return 403, [("Content-Type", "text/plain; charset=utf-8"), ("Cache-Control", "no-store")], (_(USE_THE_IP) + "\n").encode("utf-8")
		ctx = self.context(args, headers, secure)
		try:
			with SETTINGS_LOCK:
				return self.answer(method, args, headers, secure, ctx)
		except OSError as e:  # a full or read-only flash: an error on the page, nothing for the TV
			return self.show(ctx, esc(_("Not saved: %(reason)s") % {"reason": layout.write_error(e)}), "err", status=500)

	def answer(self, method, args, headers, secure, ctx):
		if method == "GET":  # never changes anything
			if ctx["claimed"]:  # the key leaves the address bar and the history: the session holds its rights now
				return self.redirect("/" + PATH + ("?report=1" if first_of(args, "report") else ""), ctx["cookie"])
			if first_of(args, "report") and ctx["mode"] == "key" and self.report:
				if not self.expensive_start("report", ctx["mode"] == "confirm"):
					return self.busy_page(ctx)
				return self.expensive_work(self.report_job(), lambda result: self.show_report(ctx, *result))
			if ctx["used"]:  # the link of the QR code was opened before
				return self.show(ctx, esc(_("This link was already used.") + " " + _(LINK_ONCE)), "warn")
			return self.show(ctx)
		if method != "POST":
			return self.respond(405, '<div class="msg err">Method not allowed</div>', cookie=ctx["cookie"])
		if not self.allowed(ctx, headers):
			return self.show(ctx, esc(_("This form has expired or comes from another page. Reload the page and try again.")), "err", status=403)
		one = lambda name: first_of(args, name)
		action = one("action") or "save"
		form = {name: values[0] for name, values in args.items() if values and name not in ("positions", "csrf", "key")}
		if "schedule" in args:
			form["positions"] = list(args.get("positions") or [])
		saved_s, saved_sections = load_settings(self.conf)
		saved_s = self.with_dishes(saved_s)
		if action == "confirm_withdraw":
			self.pending.withdraw()
			return self.show(ctx)
		if action == "github_cancel" and ctx["mode"] == "confirm":  # the TV cancels it
			return self.show(ctx, esc(signin_note()), "err", status=403)
		if action == "github_cancel":
			if self.github:
				self.github.cancel()
			return self.show(ctx, esc(_("Sign-in cancelled.")), "warn")
		if action in ("save", "github", "forget") and self.outdated(form):
			return self.show(ctx, esc(_("Not saved: %(reason)s") % {"reason": _(CHANGED_MEANWHILE)}), "err", status=409)
		if action == "forget" and ctx["mode"] == "confirm":  # removing the token stops the uploads: Yes on the TV first
			diff = {"upload": {"token": ""}, "sat_source": None, "contribute": None, "full": None, "positioner": None}
			lines = describe(diff, saved_s, saved_sections)
			self.pending.propose(diff, lines)
			self.on_pending()
			return self.show(ctx, esc(_("Saved. Waiting for confirmation on the TV: %(changes)s.") % {"changes": "; ".join(lines)}), "warn")
		if action == "forget":
			try:
				uploader.forget_token(self.conf, saved_s["token_file"] or uploader.TOKEN_FILE)
			except (OSError, ValueError) as e:
				return self.show(ctx, esc(_("Not removed: %(reason)s") % {"reason": e}), "err")
			self.pending.forget_outcome()
			return self.show(ctx, esc(_("The token was removed.")), "ok")
		if action == "report":
			if not self.report:
				return self.show(ctx, esc(_("The self-test is not available here.")), "err")

			def then(result):
				text, url = result
				return self.show_report(ctx, text, url)
			if not self.expensive_start("report", ctx["mode"] == "confirm"):
				return self.busy_page(ctx)
			return self.expensive_work(self.report_job(), then)
		if action == "github":
			if ctx["mode"] == "confirm":  # the token would be saved without Yes on the TV
				return self.show(ctx, esc(signin_note()), "err", status=403)
			if not self.github:
				return self.show(ctx, esc(_("Sign in with GitHub is not available.")), "err")
			if "schedule" in form:  # the whole form: what was entered is saved first, never dropped
				s, sections, problem, _warning = apply_form(form, saved_s, saved_sections, self.satellites())
				if problem:
					text = _("Not saved: %(reason)s") % {"reason": layout.translated(problem)}
					return self.show(ctx, esc(text), "err", s, sections, 400, raw=form, bad=getattr(problem, "field", None))
				save_settings(self.conf, s, sections)
				self.pending.forget_outcome()
			# the box on the page counts even when it is not saved yet (the sign-in then also asks for "workflow")
			self.github.start(self.spawn, sync_fork=(form.get("sync_fork") == "yes") if "has_sync_fork" in form else None)
			return self.show(ctx)
		s, sections, problem, warning = apply_form(form, saved_s, saved_sections, self.satellites())
		if problem:
			text = (_("Not tested: %(reason)s") if action == "test" else _("Not saved: %(reason)s")) % {"reason": layout.translated(problem)}
			if (form.get("token") or "").strip():  # never shown on the page again
				text += " " + _("Note: %(warning)s.") % {"warning": _(TOKEN_AGAIN)}
			return self.show(ctx, esc(text), "err", s, sections, 400, raw=form, bad=getattr(problem, "field", None))
		if action == "test":
			def then(result):
				ok, lines = result
				text = "<br>".join(esc(line) for line in layout.connection_lines(lines))
				# A test saves nothing; in mode "confirm" it used the saved account
				text += "<br>" + esc(_(TESTED_SAVED) if ctx["mode"] == "confirm" else _(NOTHING_SAVED))
				bad = next((getattr(t, "field", None) for state, t in lines if state is False), None)
				return self.show(ctx, text, "ok" if ok else "err", s, sections, raw=form if not ok else None, bad=bad, stamp=form.get("stamp"))
			# in mode "confirm" only with the saved account: a test must not send the token to a changed repository
			tested = s if ctx["mode"] != "confirm" else without_sensitive(sensitive_diff(saved_s, saved_sections, s, sections),
				saved_s, saved_sections, s, sections, form.get("schedule"))[0]
			if not self.expensive_start("test", ctx["mode"] == "confirm"):
				return self.busy_page(ctx)
			return self.expensive_work(lambda: uploader.test_connection(tested, self.transport), then)
		if action != "save":
			return self.respond(400, '<div class="msg err">Unknown action</div>', cookie=ctx["cookie"])
		lists, problem = apply_lists_form(form)  # not sensitive: saved at once, also in mode "confirm"
		if problem:
			return self.show(ctx, esc(_("Not saved: %(reason)s") % {"reason": layout.translated(problem)}), "err", s, sections, 400,
				raw=form, bad=getattr(problem, "field", None))
		if lists:
			try:
				uploader.write_lists_conf(lists)
			except OSError as e:
				return self.show(ctx, esc(_("Not saved: %(reason)s") % {"reason": str(e)}), "err", s, sections, 500, raw=form)
		diff = sensitive_diff(saved_s, saved_sections, s, sections, form.get("agree_share") == "yes")
		note = " " + _("Note: %(warning)s.") % {"warning": _(warning)} if warning else ""
		if ctx["mode"] == "confirm" and has_changes(diff):
			now_s, now_sections = without_sensitive(diff, saved_s, saved_sections, s, sections, form.get("schedule"))
			before = settings_files(self.conf, saved_s)
			save_settings(self.conf, now_s, now_sections)
			keep_agreements(now_s)
			nothing_now = settings_files(self.conf, saved_s) == before  # only changes that wait: nothing saved
			lines = describe(diff, saved_s, saved_sections)
			self.pending.propose(diff, lines)
			self.on_pending()
			if warning == TOKEN_DROPPED:  # nothing is removed yet: the list says it is removed after Yes on the TV
				note = ""
			text = _("Waiting for Yes on the TV: %(changes)s.") if nothing_now else _("Saved. Waiting for confirmation on the TV: %(changes)s.")
			return self.show(ctx, esc(text % {"changes": "; ".join(lines)} + note), "warn")
		save_settings(self.conf, s, sections)
		keep_agreements(s, [k for k in SENSITIVE_SWITCHES if k in diff["upload"] and form.get("agree_share") == "yes"])
		self.pending.forget_outcome()
		if ctx["mode"] == "key":
			# One save per key: the link stops giving its rights, so that a copied or overheard link can not change the
			# settings later without confirmation.
			self.keys.revoke()
			ctx = dict(ctx, key="", mode="auth" if self.auth(secure) else "confirm")
			return self.show(ctx, esc(_("Saved.") + note + " " + _("This link no longer works; open the QR code screen on the TV again to change more.")),
				"warn" if warning else "ok")
		return self.show(ctx, esc(_("Saved.") + note), "warn" if warning else "ok")
