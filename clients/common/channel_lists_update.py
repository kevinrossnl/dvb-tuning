#!/usr/bin/env python3
"""Contribute the transponders a receiver found to the dvb-tuning repository.

Standalone (Python 3 standard library only), for cron and for the enigma2 plugin "Channel Lists Update".
Every upload writes at most two files, inputs/receivers/<account>/<name>.lamedb5 (the t: lines and, unless switched
off, the s: lines of those transponders without box-specific data, see "services" below) and
inputs/receivers/<account>/<name>.json (a short description). The first upload of an account also writes
inputs/receivers/<account>/account.json (the login and the numeric id of the GitHub account). Nothing is
written outside inputs/receivers/<account>/. <account> is the user of the token, so receiver names of different
contributors never clash.

Two modes:
- pr (default, for every participant): the participant's own token. The upstream repository is forked when the
  fork does not exist yet, the files are written to the branch receiver/<name> of the fork and a pull request to the
  upstream base branch (main) is opened when there is no open one from that branch; otherwise the new commit updates
  the open pull request (one open pull request per receiver). With a fine-grained personal access token limited to the
  fork (Contents and Pull requests read and write on that one repository) the fork must exist already, and GitHub
  does not let such a token open a pull request in the upstream repository: the files are still written to the
  branch of the fork, and the result gives the link to open the pull request once on github.com; later uploads update
  it (reading the upstream repository and its pull requests needs no rights).
- direct (only for the maintainer's own receivers): the files are written straight to a branch of the upstream
  repository (default: main), created from the default branch when missing.

To keep the repository small: the new list is normalized against the version in the repository (a transponder within
1 MHz and 0.5 % symbol rate with otherwise the same values keeps its old line), nothing is written when nothing
really changed, at most one upload per receiver per day, files of at most 640 KB.

GitHub contents API (the server is fixed: https://api.github.com). The token only goes into the Authorization header
("Bearer <t>"), never into a URL or the output, and never follows a redirect to another host.

Usage:
	channel_lists_update.py [--config /etc/enigma2/channellistsupdate.conf] [--file /etc/enigma2/lamedb5] [--dry-run]
	channel_lists_update.py --test
	channel_lists_update.py --update-satellites [--dry-run] [--satellites-source results:formats/enigma2/satellites.xml]
	channel_lists_update.py --restore-satellites previous|image
	channel_lists_update.py --update-cables --update-terrestrial [--dry-run]   (only with such a tuner)
	channel_lists_update.py --restore-cables|--restore-terrestrial previous|image
"""
import argparse
import base64
import collections
import configparser
import datetime
import hashlib
import importlib.util
import json
import os
import posixpath
import re
import stat
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from xml.etree import ElementTree
from xml.parsers import expat

VERSION = "1.1"
MINIMUM_PYTHON = (3, 9)  # the oldest Python the tool and the plugin support (argparse.BooleanOptionalAction, ...)


def N_(text):
	"""Marks a message that the plugin shows in the language of the box (clients/enigma2/po_tools.py finds it); the command
	line and the log print it in English."""
	return text


class Message(str):
	"""A message for the user: the English text (what the command line prints and the log keeps) that also carries its
	template (marked with N_), the values for it (a value can be a Message too) and the setting it is about (field,
	or None), so that the plugin can show it in the language of the box and point at that setting."""

	def __new__(cls, template, field=None, **values):
		self = super().__new__(cls, template % values if values else template)
		self.template, self.values, self.field = template, values, field
		return self


def message_of(e):
	"""The Message of an exception (UploadError(Message(...))), else its text."""
	first = e.args[0] if getattr(e, "args", None) else None
	return first if isinstance(first, Message) else str(e)


def _load_module(name):
	"""countries.py or regionchoice.py of the plugin: next to this file on the receiver (in the plugin package, or this
	file run as a script there), in plugin/ChannelListsUpdate/ in the repository."""
	try:
		return importlib.import_module("." + name, __package__) if __package__ else _load_file(name)
	except ImportError:
		return _load_file(name)


def _load_file(name):
	here = os.path.dirname(os.path.abspath(__file__))
	# on the box next to this file; in the repository in clients/enigma2/plugin/ChannelListsUpdate/
	for path in (os.path.join(here, name + ".py"), os.path.join(here, "..", "enigma2", "plugin", "ChannelListsUpdate", name + ".py")):
		if os.path.exists(path):
			spec = importlib.util.spec_from_file_location("channellistsupdate_" + name, path)
			module = importlib.util.module_from_spec(spec)
			spec.loader.exec_module(module)
			return module
	raise ImportError(name + ".py not found next to channel_lists_update.py")


countries = _load_module("countries")
regionchoice = _load_module("regionchoice")
COUNTRY_HINT = Message(N_("a two-letter ISO 3166-1 country code, for example NL"))
PACKAGE_VERSION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "package_version")  # written by build_ipk.py


def package_version(path=PACKAGE_VERSION_FILE):
	"""The version of the installed package (e.g. 1.0+gitce6e77c), VERSION when not installed from a package. VERSION
	stays the one compared with the minimum version."""
	try:
		with open(path) as f:
			text = f.read().strip()
	except OSError:
		return VERSION
	return text if re.fullmatch(r"[A-Za-z0-9.+~_-]{1,64}", text) else VERSION
# Format of the <name>.json description; the pull request check accepts only formats it knows. Format 2 (with the
# dish sizes set in the plugin, and the signal values of the transponder check) when the dishes are set; format 1
# without them (docs/how-it-works/signal-values.md, "Signal values of receiver scans").
FORMAT = 2
FORMAT_WITHOUT_DISHES = 1
SIGNAL_FILE = "scan-signal.json"  # next to the scan file: the signal values of that scan (scanlogic.format_signal)
DISH_SIZES = ("45", "60", "65-70", "75-80", "85-90", "100", "120", ">120", "unknown")  # as scanlogic.DISH_SIZES
MINIMUM_FILE = "clients/common/minimum-version.json"  # in the upstream repository: older plugin versions do not upload
CONFIG = "/etc/enigma2/channellistsupdate.conf"
TOKEN_FILE = "/etc/enigma2/channellistsupdate.token"
STATE_FILE = "/etc/enigma2/channellistsupdate/upload-state.json"
LAMEDB = "/etc/enigma2/lamedb5"
FOLDER = "inputs/receivers"  # the only folder this tool ever writes to
MAX_SIZE = 640 * 1024  # with services; an API answer with the file (base64) stays below API_MAX_BYTES
MODES = ("pr", "direct")
# Client ID of the GitHub OAuth App "Channel Lists Update" used for "Sign in with GitHub" (device flow, tokens that do not
# expire); github_client_id in the settings overrides it. An OAuth App's client ID is public, no client secret is needed.
GITHUB_CLIENT_ID = "Ov23lifFxq1WLk6HaOpr"
GITHUB_LOGIN = "https://github.com"
GITHUB_SCOPE = "public_repo"
# sync_fork (off by default): the plugin brings the fork up to date with upstream itself (merge-upstream). GitHub only
# allows that after upstream changed workflow files when the token also has the workflow permission, with which the
# token could change workflow files in all of the person's repositories. So the sign-in asks for it only while sync_fork
# is on; switching it on asks to link again. Off, the plugin asks once for Sync fork on
# github.com when the fork is behind, which also offers "automatically from now on".
WORKFLOW_SCOPE = "workflow"
SYNC_FORK_SCOPE_HINT = Message(N_("classic token: scope workflow; fine-grained token: Workflows read and write; Sign in with "
	"GitHub: sign in again after switching it on"))
NAME = re.compile(r"[a-z0-9][a-z0-9-]{1,31}")  # the form the pull request check of the repository expects

GITHUB_API = "https://api.github.com"  # the only server: not a setting
# The format of channellistsupdate.conf (an INI file); a file of a newer format is refused, not guessed at.
CONFIG_VERSION = 1

UPLOAD_KEYS = ("mode", "upstream", "fork_owner", "branch", "pr_base", "token", "token_file", "name", "region", "dish", "dishes")
# The name of the cable provider / terrestrial region for the description (empty: derived, see group_name).
GROUP_KEYS = ("cable_provider", "terrestrial_region")
TEXT_KEYS = UPLOAD_KEYS + ("file", "state_file", "github_client_id", "json_draft") + GROUP_KEYS
UPSTREAM = "kevinrossnl/dvb-tuning"  # the community repository on GitHub
DEFAULTS = {
	"mode": "pr", "upstream": UPSTREAM, "fork_owner": "", "branch": "main",
	"pr_base": "", "token": "", "token_file": TOKEN_FILE, "name": "", "region": "", "dish": "", "dishes": "", "file": LAMEDB,
	"state_file": STATE_FILE, "only_satellite": True, "timeout": 60, "github_client_id": "",
	"json_draft": "",  # a test: the JSON lists in a folder of the box or behind https (docs/plugin/json-test.md); "" = off
	# services: send the services (channels) of the uploaded satellite transponders too; share_cable and
	# share_terrestrial: the explicit opt-in for cable and terrestrial (they tell roughly where the receiver is)
	"services": True, "share_cable": False, "share_terrestrial": False, "cable_provider": "", "terrestrial_region": "",
	"sync_fork": False,
}
BOOLEANS = ("only_satellite", "services", "share_cable", "share_terrestrial", "sync_fork")
TRUE = ("1", "yes", "true", "on")


class UploadError(Exception):
	def __init__(self, message, status=0):
		super().__init__(message)
		self.status = status


class ForkBehind(UploadError):
	"""Not uploaded: the fork is behind upstream and could not be brought up to date (GitHub refused merge-upstream,
	often because the token lacks the workflow permission, or "Update my fork automatically" is off). fork: owner/name,
	url: its page on github.com, workflow: GitHub refused for lack of the workflow permission. The plugin asks the
	person what to do (press Sync fork on github.com, or sign in again with that permission); fork_behind() finds the
	same from the message alone."""

	def __init__(self, message, fork, workflow=False, status=0):
		super().__init__(message, status)
		self.fork = fork
		self.url = f"{GITHUB_LOGIN}/{fork}"
		self.workflow = bool(workflow)


# --- settings ---------------------------------------------------------------------------------------------------

def to_bool(value):
	if isinstance(value, bool):
		return value
	return str(value).strip().lower() in TRUE


def normalize(settings):
	"""Defaults filled in, fields trimmed. upstream = "owner/repo"; owner/repo of the result are the upstream
	repository (derived, never read from the settings)."""
	given = {k: v for k, v in (settings or {}).items() if v is not None and k not in ("owner", "repo")}
	out = dict(DEFAULTS)
	out.update(given)
	for k in TEXT_KEYS:
		out[k] = str(out[k]).strip()
	out["mode"] = out["mode"].lower()
	out["region"] = out["region"].upper()  # a code ("NL"); anything else is refused by settings_problem
	out["config_version"] = CONFIG_VERSION
	owner, _, repo = out["upstream"].strip("/").partition("/")
	out["owner"], out["repo"] = owner.strip(), repo.strip()
	for k in BOOLEANS:
		out[k] = to_bool(out[k])
	try:
		out["timeout"] = max(5, int(out["timeout"]))
	except (TypeError, ValueError):
		out["timeout"] = DEFAULTS["timeout"]
	return out


def read_token(s):
	"""The token of the settings, or else the first line of token_file. -> settings with token filled in."""
	if s["token"] or not s["token_file"]:
		return s
	try:
		with open(s["token_file"], encoding="utf-8") as f:
			token = f.readline().strip()
	except OSError:
		token = ""
	return dict(s, token=token)


def forget_token(conf=CONFIG, token_file=TOKEN_FILE):
	"""Removes the token from this receiver: the token file, and a token kept in the settings file. -> message."""
	removed = []
	if token_file and os.path.exists(token_file):
		os.remove(token_file)
		removed.append(token_file)
	if conf and os.path.exists(conf):
		upload, sections = load_config(conf)
		if upload.get("token"):
			save_config(conf, dict(upload, token=""), sections)
			removed.append("the token in " + conf)
	if conf and empty_token(conf + BROKEN):
		removed.append("the token in " + conf + BROKEN)
	if not removed:
		return "there was no token on this receiver"
	return "token removed (" + ", ".join(removed) + "); revoke it on GitHub too if it may have leaked"


BROKEN = ".broken"  # added to the name of a settings file that could not be read, when it is kept


def raw_config(path):
	with open(path, "rb") as file:  # NOSONAR - settings file of the box or --config of the user
		return file.read()


def empty_token(path):
	"""Empties the token in a settings file that can not be read as one, the rest stays as it is. -> was there one"""
	try:
		old, times = raw_config(path), os.stat(path)
	except OSError:
		return False
	new = re.sub(rb"(?mi)^([ \t]*token[ \t]*[=:])[^\r\n]*[^\s][^\r\n]*", rb"\1", old)
	if new == old:
		return False
	write_private(path, new)
	os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))  # NOSONAR - settings file of the box or --config of the user; still the same file for the plugin, which told about it
	return True


def set_aside_broken(conf):
	"""Before the settings are written: a settings file that is there but can not be read (damaged, or of a newer version)
	is kept under another name, byte for byte. Raises OSError when that fails, so that it is not overwritten."""
	try:
		load_config(conf)
	except FileNotFoundError:
		pass
	except (ValueError, configparser.Error):
		write_private(conf + BROKEN, raw_config(conf))


def parse_config(text):
	"""INI ([upload] section, or keys without a section), format config_version (CONFIG_VERSION when it is missing,
	e.g. a file written by hand). -> (upload settings, every section as a dict of strings). Raises ValueError for
	another format or a newer version."""
	text = text or ""
	if text.lstrip().startswith("{"):
		raise ValueError("the settings file must be INI ([upload] key = value), not JSON")
	parser = configparser.ConfigParser(interpolation=None)
	if not re.search(r"^\s*\[", text, re.M):
		text = "[upload]\n" + text
	parser.read_string(text)
	sections = {name: dict(parser[name]) for name in parser.sections()}
	version = str((sections.get("upload") or {}).get("config_version", CONFIG_VERSION)).strip()
	if not version.isdigit():
		raise ValueError(f"config_version must be a number, not {version!r}")
	if int(version) > CONFIG_VERSION:
		raise ValueError(f"the settings file was written by a newer version of the plugin (config_version {version}); update the plugin")
	return normalize(sections.get("upload", {})), sections


def load_config(path):
	with open(path, encoding="utf-8") as file:  # NOSONAR - settings file of the box or --config of the user
		return parse_config(file.read())


def format_config(upload, sections=None):
	"""INI text of the settings; other sections (e.g. [scan] of the plugin) are kept."""
	parser = configparser.ConfigParser(interpolation=None)
	parser["upload"] = {"config_version": str(CONFIG_VERSION)}
	for k in TEXT_KEYS + BOOLEANS + ("timeout",):
		v = upload.get(k, DEFAULTS[k])
		parser["upload"][k] = ("yes" if v else "no") if isinstance(v, bool) else str(v)
	for name, values in (sections or {}).items():
		if name != "upload":
			parser[name] = {k: str(v) for k, v in values.items()}
	from io import StringIO
	out = StringIO()
	out.write("# Channel Lists Update (dvb-tuning). Keep it readable for root only.\n")
	parser.write(out)
	return out.getvalue()


def write_private(path, text):
	"""Writes a file with mode 600 (settings and token): text, or bytes as they are."""
	folder = os.path.dirname(path) or "."
	os.makedirs(folder, exist_ok=True)  # NOSONAR - settings file of the box or --config of the user
	# A unique name (mkstemp: mode 600, never follows a link): two writers never cut each other's file.
	fd, tmp = tempfile.mkstemp(dir=folder, prefix="." + os.path.basename(path) + ".", suffix=".channellistsupdate-tmp")
	try:
		with os.fdopen(fd, "wb") as file:
			file.write(text if isinstance(text, bytes) else text.encode("utf-8"))
			file.flush()
			os.fsync(file.fileno())
		os.chmod(tmp, 0o600)
		os.replace(tmp, path)  # NOSONAR - settings file of the box or --config of the user
	except BaseException:
		try:
			os.remove(tmp)
		except OSError:
			pass
		raise


def save_config(path, upload, sections=None):
	write_private(path, format_config(upload, sections))


# A token is printable ASCII without spaces (GitHub's own hold only letters, digits and "_"); anything else (a line
# break from a hand-edited settings file, a space) is refused before it reaches a header.
TOKEN_CHARS = re.compile(r"[\x21-\x7e]{1,255}")
TOKEN_INVALID = Message(N_("the access token is not valid (it holds a space, a line break or another character a token "
	"never has): enter it again"), "token")


def token_invalid(s):
	return bool(s.get("token")) and not TOKEN_CHARS.fullmatch(s["token"])


UPSTREAM_OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}")  # a GitHub account or organisation
UPSTREAM_REPO = re.compile(r"(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}")


def upstream_problem(s):
	"""What is wrong with the upstream repository (a Message), or '' for a valid owner/repo. Also asked on its own when
	settings are saved: the lists are downloaded from it, so it counts without contributing too."""
	if not s["owner"] or not s["repo"]:
		return Message(N_("the upstream repository (owner/repo) is needed"), "upstream")
	if re.search(r"[/\s]", s["owner"]) or re.search(r"[/\s]", s["repo"]):
		return Message(N_("owner and repository must not contain slashes or spaces"), "upstream")
	if not UPSTREAM_OWNER.fullmatch(s["owner"]) or not UPSTREAM_REPO.fullmatch(s["repo"]):
		return Message(N_("the upstream repository (owner/repo) is needed"), "upstream")
	return ""


def settings_problem(s):
	"""What is missing or wrong (a Message), or '' when the settings are complete."""
	if token_invalid(s):
		return TOKEN_INVALID
	if s["mode"] not in MODES:
		return Message(N_("mode must be pr or direct"), "mode")
	problem = upstream_problem(s)
	if problem:
		return problem
	if re.search(r"[/\s]", s["fork_owner"]):
		return Message(N_("owner and repository must not contain slashes or spaces"), "fork_owner")
	for key in ("branch", "pr_base"):
		if not s[key]:
			if key == "pr_base":
				continue  # empty: the default branch of the project, asked from GitHub (with_pr_base)
			return Message(N_("the branch is missing"), key)
		if re.search(r"[\s~^:?*\[\\]|\.\.|^/|/$|\.lock$|@\{", s[key]):
			return Message(N_("the branch name is not valid"), key)
	if s["name"] and not NAME.fullmatch(s["name"]):  # empty: the box model is used (with_default_name)
		return Message(N_("the receiver name must be 2 to 32 lower-case letters, digits or '-', starting with a letter or digit"), "name")
	if not s["region"]:
		return Message(N_("the country of the receiver is not chosen: choose it (%(hint)s)"), "region", hint=COUNTRY_HINT)
	# Same check as scripts/checks/receiver_pr.py, so a pull request is not refused later.
	if not countries.valid(s["region"]):
		return Message(N_("the country must be %(hint)s"), "region", hint=COUNTRY_HINT)
	if s["dish"] and not re.fullmatch(r"[0-9][0-9.,]{0,4} ?(cm|m)", s["dish"]):
		return Message(N_("the dish must be a size such as 80cm or 1.2m"), "dish")
	if any(part.strip().endswith("=?") for part in s.get("dishes", "").split(";")):  # set by the plugin, not chosen yet
		return Message(N_("the size of a dish is not chosen: choose it in Contribute scans"), "dishes")
	if not s["token"]:
		if s["token_file"]:
			return Message(N_("the access token is missing (set token or put it in %(file)s)"), "token", file=s["token_file"])
		return Message(N_("the access token is missing"), "token")
	return ""


def masked(s):
	"""The settings for output: the token replaced."""
	out = dict(s)
	out["token"] = "***" if s.get("token") else "(none)"
	return out


ACCOUNT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,38}$")


def account_folder(contributor):
	"""inputs/receivers/<account>: the folder of the user of the token."""
	if not ACCOUNT.match(contributor or ""):
		raise UploadError(f"cannot use {contributor!r} as the account folder")
	return f"{FOLDER}/{contributor}"


ACCOUNT_FILE = "account.json"  # inputs/receivers/<account>/account.json: {"id": GitHub account id, "login": login}


def account_json(login, user_id):
	"""The account.json the pull request check expects in every account folder (written with the first upload)."""
	return (json.dumps({"id": user_id, "login": login}, indent="\t") + "\n").encode()


def upload_path(s, extension="lamedb5", contributor=None):
	"""inputs/receivers/<account>/<name>.<extension>; without contributor (dry run) a placeholder for the account."""
	folder = account_folder(contributor) if contributor else f"{FOLDER}/<your user>"
	return f"{folder}/{s['name']}.{extension}"


def receiver_branch(s):
	return f"receiver/{s['name']}"


# --- lamedb -----------------------------------------------------------------------------------------------------

HEADER = "eDVB services /5/\n# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS\n"
T5 = re.compile(r"^t:([0-9a-fA-F]{8}):([0-9a-fA-F]{4}):([0-9a-fA-F]{4}),([stca]):(.*)$")
S5 = re.compile(r"^s:[0-9a-fA-F]+:([0-9a-fA-F]{8}):([0-9a-fA-F]{4}):([0-9a-fA-F]{4}):")
T4 = re.compile(r"^([0-9a-fA-F]{8}):([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s*\n\s+([stca]) ([^\n]*)\n/", re.M)  # NOSONAR - polynomial at worst; one short line or text of the box itself


def lamedb4_to_5(text):
	"""The transponders section of a lamedb v4 as lamedb5 t: lines. The optional values of a v4 satellite line
	(is_id:pls_code:pls_mode[:t2mi_plp_id:t2mi_pid]) become ,MIS/PLS: and ,T2MI: parts, as enigma2 writes them."""
	head, sep, rest = text.partition("\ntransponders\n")
	section = (rest if sep else text).split("\nend\n", 1)[0] + "\n"
	first_line = head.count("\n") + 3 if sep else 1  # line number of the first line of the section
	lines = []
	for m in T4.finditer(section):
		kind, params = m.group(4), m.group(5).strip()
		if kind == "s":
			lineno = first_line + section.count("\n", 0, m.start(4))
			f = params.split(":")
			try:
				values = [int(x) for x in f]
			except ValueError:
				raise UploadError(f"line {lineno}: the satellite transponder values must be whole numbers ({params[:60]!r})")
			if len(values) < 7:
				raise UploadError(f"line {lineno}: a satellite transponder needs at least 7 values ({params[:60]!r})")
			params = ":".join(f[:11])
			if len(f) >= 14 and not (values[11] == -1 and values[12] == 0 and values[13] == 1):
				params += ",MIS/PLS:" + ":".join(f[11:14])
			if len(f) >= 16 and values[14] != -1:
				params += ",T2MI:" + ":".join(f[14:16])
		lines.append(f"t:{m.group(1)}:{m.group(2)}:{m.group(3)},{kind}:{params}")
	return lines


def sort_key(line):
	"""Stable order of t: lines: satellite before other systems, then position (west to east), frequency,
	polarisation and the whole line, so that a new upload only changes the lines that changed."""
	m = T5.match(line)
	f = m.group(5).split(",")[0].split(":")
	try:
		if m.group(4) == "s":
			pos = int(f[4])
			pos = pos - 3600 if pos > 1800 else pos
			return (0, pos, int(f[0]), int(f[2]), line)
		return (1, 0, int(f[0]), 0, line)
	except (IndexError, ValueError):
		return (2, 0, 0, 0, line)


def filter_lamedb(text, only_satellite=True, transponders_only=True):
	"""-> lamedb5 text. only_satellite drops cable/terrestrial/ATSC transponders and their services;
	transponders_only keeps only the t: lines (all the lamedb source reads). A lamedb v4 is converted to lamedb5."""
	if not text.startswith("eDVB services /5/"):
		if not text.startswith("eDVB services /4/"):
			raise UploadError("not a lamedb or lamedb5 file")
		lines = [line for line in lamedb4_to_5(text) if not only_satellite or T5.match(line).group(4) == "s"]
		return HEADER + "".join(line + "\n" for line in sorted(set(lines), key=sort_key))
	dropped = set()
	out = []
	for lineno, line in enumerate(text.splitlines(), 1):
		m = T5.match(line)
		if m:
			sat_values(line, lineno)  # a damaged satellite line: UploadError with its line number
			if only_satellite and m.group(4) != "s":
				dropped.add(tuple(x.lower() for x in m.groups()[:3]))
				continue
			out.append(line)
		elif line.startswith("s:"):
			if transponders_only:
				continue
			m = S5.match(line)
			if m and tuple(x.lower() for x in m.groups()) in dropped:
				continue
			out.append(line)
		elif not transponders_only or line.startswith("eDVB services") or line.startswith("# Transponders"):
			out.append(line)
	if transponders_only:
		# Only the t: lines, in a stable order, under the standard header.
		out = HEADER.rstrip("\n").split("\n") + sorted(set(x for x in out if x.startswith("t:")), key=sort_key)
	return "\n".join(out) + "\n"


def format_position(pos):
	if pos > 1800:
		pos -= 3600
	return f"{abs(pos) / 10:.1f}{'W' if pos < 0 else 'E'}"


def positions_of(text):
	"""-> (number of satellite transponders, sorted positions in tenths of a degree, west negative) of a lamedb5 text."""
	positions = set()
	count = 0
	for line in text.splitlines():
		m = T5.match(line)
		if m and m.group(4) == "s":
			f = m.group(5).split(",")[0].split(":")
			try:
				pos = int(f[4])
			except (IndexError, ValueError):
				continue
			count += 1
			positions.add(pos - 3600 if pos > 1800 else pos)
	return count, sorted(positions)


def summarize(text):
	"""-> (number of satellite transponders, sorted positions as '19.2E') of a lamedb5 text."""
	count, positions = positions_of(text)
	return count, [format_position(p % 3600) for p in positions]


def parse_dishes(text):
	"""The dishes of "dishes" in the settings ("130,192,235,282=75-80;m:-50=unknown", written by the plugin) ->
	[{"size", "positions" (west negative), "motor"}]; entries that can not be read are skipped."""
	out = []
	for part in (text or "").split(";"):
		key, _sep, size = part.strip().rpartition("=")
		motor = key.startswith("m:")
		key = key[2:] if motor else key
		if size not in DISH_SIZES or not re.fullmatch(r"-?\d{1,4}(,-?\d{1,4})*", key):
			continue
		positions = [int(p) for p in key.split(",")]
		if all(-1800 <= p <= 1800 for p in positions):
			out.append(dict({"size": size, "positions": positions}, **({"motor": True} if motor else {})))
	return out


def upload_dishes(s, positions):
	"""The "dishes" of the description: the dishes of the settings, every position on one dish only, and the positions
	of the upload that no dish has on one more dish of unknown size. None when no dish is set (format 1)."""
	dishes = parse_dishes(s.get("dishes", ""))
	if not dishes:
		return None
	seen, out = set(), []
	for dish in dishes:
		ps = [p for p in dish["positions"] if p not in seen]
		seen.update(ps)
		if ps:
			out.append(dict(dish, positions=ps))
	rest = [p for p in positions if p not in seen]
	if rest:
		out.append({"size": "unknown", "positions": rest})
	return out


def _signal_file(file, text):
	"""SIGNAL_FILE next to the scan file, only when it belongs to exactly this text (the SHA-256 the plugin saved with it),
	else {}."""
	try:
		with open(os.path.join(os.path.dirname(file), SIGNAL_FILE), encoding="utf-8") as f:
			data = json.load(f)
	except (OSError, ValueError):
		return {}
	if not isinstance(data, dict) or data.get("scan_sha256") != hashlib.sha256(text.encode("utf-8")).hexdigest():
		return {}
	return data


def read_signal(file, text):
	"""The signal values of the scan file. -> list of entries, or None."""
	entries = _signal_file(file, text).get("signal")
	return entries if isinstance(entries, list) else None


# The name of the tuner that made a scan or a lock, as the pull request check takes it (dvbgen/tuners.py).
TUNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ()./_+-]{0,39}")


def valid_tuner(name):
	return isinstance(name, str) and TUNER.fullmatch(name) is not None


def read_tuner(file, text):
	"""The tuner of the whole scan (a full scan on one type of tuner), or ''."""
	name = _signal_file(file, text).get("tuner")
	return name if valid_tuner(name) else ""


SI_KEYS = {"s": ("tsid", "onid", "nid", "pos", "freq", "pol", "sr", "fec", "sys", "mod", "isid", "pls"),
	"c": ("tsid", "onid", "nid", "freq", "sr", "fec", "mod"),
	"t": ("tsid", "onid", "nid", "sys", "freq", "bw", "con", "hp", "lp", "gi", "tm", "hi", "plp", "t2id")}
SI_REQUIRED = {"s": 10, "c": 7, "t": 4}  # how many of them, from the front, every row has
# The symbol rates the pull request check takes (dvbgen/receiver_si.py). A provider can broadcast anything here, also 0, and
# one row outside them would have the whole upload refused.
SI_SYMBOL_RATE = {"s": (100000, 100000000), "c": (900000, 7200000)}


def read_si(file, text):
	"""What the providers broadcast about the transponders of this scan (si.py). -> list of rows."""
	rows = _signal_file(file, text).get("si")
	return rows if isinstance(rows, list) else []


def _scan_line(line):
	"""("s", position, polarisation, kHz), ("c", kHz) or ("t", Hz) of a t: line, else None."""
	m = T5.match(line)
	if not m:
		return None
	if m.group(4) == "s":
		v = sat_values(line)
		return ("s", v["pos"], v["pol"], v["freq"]) if v else None
	try:
		return m.group(4), int(line.split(",", 1)[1].split(":")[1])
	except ValueError:  # a damaged line
		return None


def _si_on(row, line):
	"""Whether the row lies on this line of the scan (dvbgen/receiver_si.py checks the same, with 1 MHz more)."""
	if line[0] != row["type"]:
		return False
	if row["type"] == "s":
		return line[1:3] == (row["pos"], row["pol"]) and abs(line[3] - row["freq"]) <= max(3000, row["sr"] // 2000)
	return "freq" not in row or abs(line[1] - row["freq"]) <= (1000 if row["type"] == "c" else 1000000)


def upload_si(rows, content):
	"""The "si" of the description: the rows of a transponder that is in the upload, each once, only the known keys with
	whole numbers (what the pull request check accepts), sorted."""
	lines = [x for x in map(_scan_line, content.splitlines()) if x]
	out = {}
	for row in rows:
		keys = SI_KEYS.get(str(row.get("type"))) if isinstance(row, dict) else None
		if not keys or any(not isinstance(row.get(k), int) for k in keys[:SI_REQUIRED[row["type"]]]):
			continue
		if row["type"] in SI_SYMBOL_RATE and not SI_SYMBOL_RATE[row["type"]][0] <= row["sr"] <= SI_SYMBOL_RATE[row["type"]][1]:
			continue
		row = dict({"type": row["type"]}, **{k: row[k] for k in keys if isinstance(row.get(k), int)})
		if any(_si_on(row, line) for line in lines):
			out.setdefault(tuple(row.get(k) for k in ("type", "pos", "pol", "freq", "tsid", "onid", "isid", "plp")), row)
	return [out[k] for k in sorted(out, key=lambda k: (k[0],) + tuple(-9999 if x is None else x for x in k[1:]))]


def new_si(old, new):
	"""Whether new has a row that old does not have: a provider broadcasts something new. A row that is missing this time
	was only not heard."""
	known = old if isinstance(old, list) else []
	return any(x not in known for x in new or ())


def one_tuner(entries, tuner=""):
	"""The tuner of the description and the entries: one name for all locks goes once in the description and out of the
	entries; with several names they stay in the entries. tuner: the name of the whole scan. -> (tuner, entries)"""
	names = {e.get("tuner") for e in entries or () if e.get("lock") == 1}
	if len(names) != 1 or None in names:
		return tuner, entries
	return names.pop(), [{k: v for k, v in e.items() if k != "tuner"} for e in entries]


def _signal_key(pos, freq, pol, isid, plp):
	return pos, round(freq / 1000), pol & 3, None if isid in (None, -1, 255) else isid, None if plp in (None, -1) else plp


SIGNAL_KEYS = ("pos", "freq", "pol", "sr", "lock", "isid", "plp", "snr", "sig", "ber", "tuner")


# Privacy: the scan file is public, so the signal values go coarse (as dvbgen/signal.py and the pull request check
# expect): the SNR in steps of 0.5 dB, the signal strength in steps of 5 %, the bit error rate as 0 or a power of ten.
def coarse_snr(snr):
	return int(float(snr) * 2 + 0.5) / 2.0


def coarse_strength(sig):
	return int(sig / 5.0 + 0.5) * 5


def coarse_ber(ber):
	import math
	# at most 10^9: the largest power of ten in the range of the check (0 .. 2^32)
	return 0 if ber <= 0 else 10 ** min(9, int(round(math.log10(ber))))


def coarse(entry):
	out = dict(entry)
	if isinstance(out.get("snr"), (int, float)) and not isinstance(out["snr"], bool):
		out["snr"] = coarse_snr(out["snr"])
	if isinstance(out.get("sig"), int) and not isinstance(out["sig"], bool):
		out["sig"] = coarse_strength(out["sig"])
	if isinstance(out.get("ber"), int) and not isinstance(out["ber"], bool):
		out["ber"] = coarse_ber(out["ber"])
	return out


def upload_signal(entries, content, dishes):
	"""The "signal" of the description: the entries of the scan whose lock is a t: line of the upload, and the
	entries without a lock on a position of a dish (what the pull request check accepts). None when nothing is left."""
	if not entries or not dishes:
		return None
	on_dish = {p for d in dishes for p in d["positions"]}
	lines = set()
	for line in content.splitlines():
		v = sat_values(line)
		if v:
			lines.add(_signal_key(v["pos"], v["freq"], v["pol"], v["mis"][0], v["t2mi"][0]))
	out = []
	for e in entries:
		if not isinstance(e, dict) or not all(isinstance(e.get(k), int) for k in ("pos", "freq", "pol", "sr", "lock")):
			continue
		if e["lock"] == 1 and _signal_key(e["pos"], e["freq"], e["pol"], e.get("isid"), e.get("plp")) not in lines:
			continue
		if e["lock"] != 1 and e["pos"] not in on_dish:
			continue
		out.append(coarse({k: e[k] for k in SIGNAL_KEYS if k in e and (k != "tuner" or valid_tuner(e[k]))}))
	return out or None


def description(s, positions, scanned, tool, contributor, groups=None, dishes=None, signal=None, tuner="", si=None):
	"""The <name>.json next to the transponder file: exactly the keys name, contributor (the user of the token),
	region (the country as a two-letter ISO 3166-1 code, e.g. NL), dish (left out when empty), positions (tenths of a degree, west negative), scanned (ISO date), tool,
	format (of this description) and version (of the plugin). No address, IP or host name.
	groups: {"cable": provider, "terrestrial": region} of the delivery systems the user opted in to and that are in
	the upload: then also "opt_in" (the list of them, the marker the pull request check requires) and per delivery
	system {"country": ISO code, "provider" or "region": name}."""
	data = {"name": s["name"], "contributor": contributor, "region": s["region"]}
	if s["dish"] and not dishes:
		data["dish"] = s["dish"]
	data.update(positions=list(positions), scanned=scanned, tool=tool, format=FORMAT if dishes else FORMAT_WITHOUT_DISHES,
		version=VERSION)
	if groups:
		data["opt_in"] = sorted(groups)
		for delivery in sorted(groups):
			data[delivery] = {"country": s["region"], ("provider" if delivery == "cable" else "region"): groups[delivery]}
	if dishes:
		data["dishes"] = dishes
		tuner, signal = one_tuner(signal, tuner)
		if tuner:
			data["tuner"] = tuner
	text = json.dumps(data, indent=1, ensure_ascii=False)
	if dishes and signal:  # one line per tuned transponder: readable, and small enough (about 100 bytes each)
		rows = ",\n".join("  " + json.dumps(e, separators=(", ", ": ")) for e in signal)
		text = text[:-2] + ',\n "signal": [\n' + rows + "\n ]\n}"
	if si:
		text = text[:-2] + ',\n "si": [\n' + ",\n".join("  " + json.dumps(e, separators=(", ", ": ")) for e in si) + "\n ]\n}"
	return (text + "\n").encode("utf-8")


def same_description(old, new):
	"""True when two descriptions differ at most in the scan date, the plugin version or the format (a new plugin
	version alone is no reason to upload)."""
	try:
		a, b = json.loads(old.decode("utf-8")), json.loads(new.decode("utf-8"))
	except (ValueError, UnicodeDecodeError, AttributeError):
		return False
	if not isinstance(a, dict) or new_si(a.pop("si", None), b.pop("si", None)):
		return False
	for key in ("scanned", "version", "format", "signal", "tuner"):  # change with every scan (another free tuner): no reason alone
		a.pop(key, None)
		b.pop(key, None)
	return a == b


REFRESH_DAYS = 60  # a scan counts for 90 days (dvbgen/combine.py receiver_max_age_days); then there is a month left to send it again


def needs_refresh(old, new):
	"""True when the scan of description new is REFRESH_DAYS or more after that of old: it is sent again, also when it found the
	same, or the scan of a receiver that never sees a change would stop counting."""
	days = []
	for desc in (old, new):
		try:
			days.append(datetime.date(*(int(x) for x in json.loads(desc.decode("utf-8"))["scanned"][:10].split("-"))))
		except (ValueError, TypeError, KeyError, AttributeError):
			return False
	return (days[1] - days[0]).days >= REFRESH_DAYS


def version_tuple(text):
	"""'1.2.3' -> (1, 2, 3, 0): always four numbers, a missing part is 0, so 1.0 equals 1.0.0; None when it is
	not a version."""
	if not isinstance(text, str) or not re.fullmatch(r"\d{1,4}(\.\d{1,4}){0,3}", text):
		return None
	parts = [int(x) for x in text.split(".")]
	return tuple(parts + [0] * (4 - len(parts)))


class TooOld(UploadError):
	pass


def check_minimum_version(s, transport, out=print):
	"""Reads clients/common/minimum-version.json of the upstream main branch. When this plugin is older than the minimum,
	nothing is uploaded: raises TooOld with the message of the file. A missing or unreadable file is no obstacle."""
	raw = read_file(s, transport, upstream(s), s["pr_base"], MINIMUM_FILE)
	if raw is None or len(raw) > 4096:
		return None
	try:
		data = json.loads(raw.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return None
	minimum = version_tuple(data.get("minimum")) if isinstance(data, dict) else None
	if minimum is None or version_tuple(VERSION) is None:  # a version that is no plain number is never compared
		return None
	if version_tuple(VERSION) < minimum:
		extra = data.get("message") if isinstance(data.get("message"), str) else ""
		raise TooOld(f"this plugin version ({VERSION}) is too old; update it to {data['minimum']} or newer "
			f"(opkg update && opkg upgrade, or the latest release){': ' + extra[:200] if extra else ''}")
	return data["minimum"]


def commit_message(name, date, count, positions, limit=12, services=0, groups=None):
	"""'Receiver vusolo4k 2026-12-11: 235 transponders on 13.0E, 19.2E, 23.5E, 28.2E' (with services: '235 transponders
	and 4012 services on ...'; with cable/terrestrial: '...; cable NL Ziggo')"""
	shown = ", ".join(positions[:limit]) + (f" and {len(positions) - limit} more" if len(positions) > limit else "")
	text = f"{count} transponder{'s' if count != 1 else ''}" + (f" and {services} service{'s' if services != 1 else ''}" if services else "")
	extra = "".join(f"; {d} {groups[d]}" for d in sorted(groups or {}))
	return f"Receiver {name} {date}: {text} on {shown or 'no positions'}{extra}"


# --- normalization against the version in the repository --------------------------------------------------------

def sat_values(line, lineno=None):
	"""The values of a satellite t: line that count as a change, or None for other lines:
	position, frequency, symbol rate, polarisation, FEC, system, modulation, is_id, pls_code, pls_mode, t2mi.
	Raises UploadError (with the line number when given) for a satellite line whose values can not be read."""
	m = T5.match(line)
	if not m or m.group(4) != "s":
		return None
	where = f"line {lineno}: " if lineno else ""
	parts = m.group(5).split(",")
	try:
		f = [int(x) for x in parts[0].split(":")]
		mis, t2mi = (-1, 0, 1), (-1, 4096)
		for part in parts[1:]:
			if part.startswith("MIS/PLS:"):
				mis = tuple(int(x) for x in part[8:].split(":"))
				if len(mis) != 3:
					raise ValueError(part)
			elif part.startswith("T2MI:"):
				t2mi = tuple(int(x) for x in part[5:].split(":"))
				if len(t2mi) != 2:
					raise ValueError(part)
	except ValueError:
		raise UploadError(f"{where}a satellite transponder line with values that are not whole numbers ({line[:80]!r})")
	if len(f) < 7:
		raise UploadError(f"{where}a satellite transponder line needs at least 7 values ({line[:80]!r})")
	pos = f[4] - 3600 if f[4] > 1800 else f[4]
	system, modulation = (f[7], f[8]) if len(f) >= 11 else (0, 1)
	return {"pos": pos, "freq": f[0], "sr": f[1], "pol": f[2] & 3, "fec": f[3], "system": system, "modulation": modulation,
		"mis": mis, "t2mi": t2mi}


def same_transponder(a, b):
	"""Within 1 MHz and 0.5 % symbol rate, all other counted values equal."""
	if abs(a["freq"] - b["freq"]) > 1000:
		return False
	if abs(a["sr"] - b["sr"]) > 0.005 * max(a["sr"], b["sr"]):
		return False
	return all(a[k] == b[k] for k in ("pos", "pol", "fec", "system", "modulation", "mis", "t2mi"))


def line_replacements(new_text, old_text):
	"""{t: line of new_text: the line that is uploaded for it}: the old line of the same transponder (same_transponder)
	in old_text, else the line itself. The one place that decides the frequency of an uploaded transponder: the
	.lamedb5 (normalize_against) and its signal entries (signal_against) both follow it. A line that services refer to
	(s: lines of new_text) is only replaced by an old line with the same namespace, TSID and ONID whose namespace still
	fits it."""
	referenced = set()
	for line in new_text.splitlines():
		if line.startswith("s:"):
			sv = parse_service(line)
			if sv:
				referenced.add((sv["ns"], sv["tsid"], sv["onid"]))
	old = [(line, _values_or_none(line)) for line in (old_text or "").splitlines() if T5.match(line)]
	# Index: an old line can only match a new one with the same key and a frequency within 1 MHz, so only the buckets
	# of the frequency in MHz and its neighbours are looked at; the first unused match in the old file's order wins,
	# exactly as when every old line is compared in turn.
	exact, buckets = {}, {}
	for i, (old_line, old_values) in enumerate(old):
		exact.setdefault(old_line, []).append(i)
		if old_values:
			buckets.setdefault(_match_key(old_values), []).append(i)
	used = set()
	out = {}
	for lineno, line in enumerate(new_text.splitlines(), 1):
		if not line.startswith("t:") or line in out:
			continue
		values = sat_values(line, lineno) if T5.match(line) else None
		candidates = list(exact.get(line, ()))
		if values:
			pos, pol, mis, t2mi, mhz = _match_key(values)
			for d in (-1, 0, 1):
				candidates.extend(buckets.get((pos, pol, mis, t2mi, mhz + d), ()))
		replacement = line
		for i in sorted(set(candidates)):
			if i in used:
				continue
			old_line, old_values = old[i]
			if old_line == line or (values and old_values and same_transponder(values, old_values)):
				if old_line != line and channel_key(line) in referenced and (channel_key(old_line) != channel_key(line)
						or not namespace_fits(old_line)):
					continue
				used.add(i)
				replacement = old_line
				break
		out[line] = replacement
	return out


def normalize_against(new_text, old_text, replacements=None):
	"""The t: lines of new_text with every transponder that is in old_text as well replaced by its old line
	(line_replacements), so that rounding, LNB drift, tsid/onid, rolloff, pilot or inversion do not count as a change.
	The s: and l: lines of new_text follow the t: lines unchanged. replacements: line_replacements(new_text, old_text)
	when the caller has it already. -> lamedb5 text (sorted)."""
	if replacements is None:
		replacements = line_replacements(new_text, old_text)
	extra = [line for line in new_text.splitlines() if line.startswith(("s:", "l:"))]
	return HEADER + "".join(x + "\n" for x in sorted(set(replacements.values()), key=sort_key)) + "".join(x + "\n" for x in extra)


def signal_against(entries, replacements):
	"""The signal entries with the frequency of the line that is uploaded for their transponder (line_replacements):
	a lock on 10911000 whose line became the repository's 10910000 says 10910000 as well, so the pull request check
	finds it in the .lamedb5. Entries without a lock, or without an uploaded line, keep their frequency. -> new list."""
	if not entries:
		return entries
	freq_of = {}
	for line, uploaded in replacements.items():
		new, kept = _values_or_none(line), _values_or_none(uploaded)
		if new and kept:
			freq_of[_signal_key(new["pos"], new["freq"], new["pol"], new["mis"][0], new["t2mi"][0])] = kept["freq"]
	out = []
	for e in entries:
		if isinstance(e, dict) and e.get("lock") == 1 and all(isinstance(e.get(k), int) for k in ("pos", "freq", "pol")):
			freq = freq_of.get(_signal_key(e["pos"], e["freq"], e["pol"], e.get("isid"), e.get("plp")))
			if freq is not None and freq != e["freq"]:
				e = dict(e, freq=freq)
		out.append(e)
	return out


def normalize_upload(prepared, old_text):
	"""(lamedb5 bytes, description bytes) to upload for a prepare_upload result, against the file in the repository
	(old_text, None for a new receiver): the t: lines normalized and the signal entries with the same frequencies."""
	replacements = line_replacements(prepared["content"], old_text)
	text = normalize_against(prepared["content"], old_text, replacements)
	values = signal_against(prepared.get("signal"), replacements)
	desc = prepared["description"] if values == prepared.get("signal") else prepared["describe"](values)
	return text.encode("utf-8"), desc


def _match_key(v):
	return (v["pos"], v["pol"], v["mis"], v["t2mi"], v["freq"] // 1000)


def _values_or_none(line):
	"""sat_values of a line of a file that was checked before (the repository's): None when it can not be read."""
	try:
		return sat_values(line)
	except UploadError:
		return None


def changes(old_text, new_text):
	"""-> (added, removed) t: lines between two normalized texts."""
	old = set(x for x in (old_text or "").splitlines() if x.startswith("t:"))
	new = set(x for x in new_text.splitlines() if x.startswith("t:"))
	return sorted(new - old, key=sort_key), sorted(old - new, key=sort_key)


# --- services (channels) ----------------------------------------------------------------------------------------
#
# Next to the t: lines the upload can carry the s: lines of the uploaded transponders (the services, or channels), so
# the project can publish working service references (SID, TSID, ONID and the namespace enigma2 stores). Only what the
# network broadcasts is sent: service ID, type, name and provider, and the logical channel number the network gives
# (lcndb). Box-specific data stays on the box: cached PIDs (c:), CA IDs (C:), flags (f:), the service number and the
# source ID, and the signal and the user's own numbers of lcndb. Services without a name (placeholders enigma2 makes
# without SDT data) are left out. The checks are the same as in scripts/checks/receiver_pr.py, so that a pull request
# is not refused later: a service that does not pass is left out here, with a note.
#
# Cable and terrestrial: their transponders and services tell roughly where a receiver is (the provider, the region,
# the frequencies). They are only sent with a separate, explicit opt-in per delivery system (share_cable,
# share_terrestrial, default off), only when only_satellite is off, and only when the box has a tuner for that
# delivery system (a channel list copied from another box is not a scan of this one). The description then names the
# country (ISO code) and the provider (cable) or region (terrestrial): set by the user, or the most common provider of
# those services (more than half); never a town.
#
# The settings only say what the user wants. Nothing of cable or terrestrial is sent before somebody read SHARE_WARNING and
# said Yes on this box: on the TV, on the phone page, or on a terminal. That is kept outside the settings file, with the ID of
# the box (SHARE_AGREED next to the upload state), so a copied or imported settings file switches nothing on.

SHARE_QUESTION = N_("Share cable or terrestrial data?")
SHARE_WARNING = N_("This becomes public on GitHub: your account, your country and your cable provider or transmitter region. "
	"From that, others can see roughly where you live. It stays in the history, also when you stop later.")
SHARE_VERSION = 1  # a warning that says something else needs a new Yes: a higher number
SHARE_AGREED = "share-agreed.json"

S_HEAD = re.compile(r"^s:([0-9a-fA-F]{1,8}):([0-9a-fA-F]{1,8}):([0-9a-fA-F]{1,8}):([0-9a-fA-F]{1,8}):(-?\d+)(?::[^,]*)?$")
L_LINE = re.compile(r"^l:([0-9a-f]{4}):([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}):(\d+)$")
MAX_SERVICES = 20000  # per upload
MAX_SERVICES_PER_TRANSPONDER = 500
MAX_TEXT = 255  # characters of a service name or provider
LINE_MAX = 1023  # bytes of a line enigma2 reads whole (fgets(line, 1024, f)); the check of the repository refuses more
LCNDB = "lcndb"  # next to lamedb5
DELIVERY_LETTERS = {"satellite": "s", "cable": "c", "terrestrial": "t"}
NIM_SOCKETS = "/proc/bus/nim_sockets"
# The name of a cable provider or terrestrial region in the description: a short name, no markup or links.
GROUP_NAME = re.compile(r"^[^\W_][\w .&+'()-]{0,39}$")
GROUP_NAME_HINT = Message(N_("1-40 letters, digits, spaces and . & + ' ( ) -, starting with a letter or digit"))
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def channel_key(line):
	"""(namespace, tsid, onid) of a t: line as numbers, or None."""
	m = T5.match(line)
	return (int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16)) if m else None


def frontend_values(line):
	"""(letter, [numbers of the frontend part]) of a t: line, or (letter, None) when they are not whole numbers."""
	m = T5.match(line)
	try:
		return m.group(4), [int(x) for x in m.group(5).split(",")[0].split(":")]
	except ValueError:
		return m.group(4), None


def valid_onid_tsid(onid, tsid):
	"""eDVBScan::isValidONIDTSID of enigma2 (lib/dvb/scan.cpp)."""
	return not (onid == 0 or (onid == 1 and tsid < 2) or onid >= 0xFF00)


def namespace_fits(line):
	"""True when the namespace of a t: line is one enigma2 computes for that transponder (eDVBFrontendParameters::
	getHash and eDVBScan::buildNamespace, see dvbgen/namespace.py): satellite the orbital position in the upper 16 bits
	and either nothing (only with a valid ONID/TSID) or the frequency in MHz and the polarisation bit in the lower 16;
	cable ffff0000 and terrestrial eeee0000, with or without the frequency in MHz."""
	key = channel_key(line)
	if key is None:
		return False
	ns, tsid, onid = key
	letter, f = frontend_values(line)
	if not f:
		return False
	if letter == "s":
		if len(f) < 5:
			return False
		pos = f[4] + 3600 if f[4] < 0 else f[4]
		full = ((pos << 16) | ((f[0] // 1000) & 0xFFFF) | ((f[2] & 1) << 15)) & 0xFFFFFFFF
		return ns == full or (ns == (pos << 16) and valid_onid_tsid(onid, tsid))
	if letter == "c":
		return ns in (0xFFFF0000, 0xFFFF0000 | ((f[0] // 1000) & 0xFFFF))
	if letter == "t":
		return ns in (0xEEEE0000, 0xEEEE0000 | ((f[0] // 1000000) & 0xFFFF))
	return False


def parse_service(line):
	"""An s: line of a lamedb5 -> dict(sid, ns, tsid, onid, type, name, provider), or None when it can not be read.
	Read like enigma2 does (the name up to the next '"', the fields after it split at every comma); everything but the
	provider (p:) is dropped."""
	head, sep, rest = line.partition(",")
	m = S_HEAD.match(head)
	if not m or not sep or not rest.startswith('"'):
		return None
	name, quote_, fields = rest[1:].partition('"')
	if not quote_:
		return None
	provider = ""
	for part in fields.split(","):
		if part.startswith("p:"):
			provider = part[2:]
	sid, ns, tsid, onid = (int(m.group(i), 16) for i in range(1, 5))
	return {"sid": sid, "ns": ns, "tsid": tsid, "onid": onid, "type": int(m.group(5)), "name": name, "provider": provider}


def service_problem(sv):
	"""Why a service can not be sent (the same rules as the pull request check), or ''."""
	if not 1 <= sv["sid"] <= 0xFFFF:
		return "service ID out of range"
	if not (0 <= sv["tsid"] <= 0xFFFF and 0 <= sv["onid"] <= 0xFFFF and 0 <= sv["ns"] <= 0xFFFFFFFF):
		return "TSID, ONID or namespace out of range"
	if not 0 <= sv["type"] <= 255:
		return "service type out of range"
	if not sv["name"].strip():
		return "no name"
	for key in ("name", "provider"):
		if CONTROL_CHARS.search(sv[key]) or len(sv[key]) > MAX_TEXT or "," in sv[key] and key == "provider":
			return f"{key} not usable"
	return ""


def service_line(sv):
	"""The s: line that is sent: reference, type and name, the provider when there is one; no PIDs, CA IDs, flags,
	service number or source."""
	line = 's:%04x:%08x:%04x:%04x:%d:0:0,"%s"' % (sv["sid"], sv["ns"], sv["tsid"], sv["onid"], sv["type"], sv["name"])
	return line + (",p:" + sv["provider"] if sv["provider"] else "")


def lcn_line(sv, lcn):
	return "l:%04x:%08x:%04x:%04x:%d" % (sv["sid"], sv["ns"], sv["tsid"], sv["onid"], lcn)


def read_lcndb(text):
	"""{(sid, ns, tsid, onid): lcn} from an enigma2 lcndb (OpenATV, lib/dvb/db.h LCNData::parse): version 2
	"sid:tsid:onid:ns:signal:lcn_broadcast:lcn_scanned:lcn_gui:..." or version 1 "ns:onid:tsid:sid:lcn:signal". Only the
	number the network broadcasts is taken (not the signal, not a number the user chose); 0 means none."""
	out = {}
	version = 0
	for line in (text or "").splitlines():
		if version == 0:
			m = re.match(r"#VERSION (\d+)", line)
			version = int(m.group(1)) if m else 1
			if m:
				continue
		parts = line.strip().split(":")
		try:
			if version == 1 and len(parts) >= 6:
				ns, onid, tsid, sid = (int(x, 16) for x in parts[:4])
				lcn = int(parts[4])
			elif version >= 2 and len(parts) >= 9:
				sid, tsid, onid, ns = (int(x, 16) for x in parts[:4])
				lcn = int(parts[5])
			else:
				continue
		except ValueError:
			continue
		if 1 <= lcn <= 0xFFFF:
			out[(sid, ns, tsid, onid)] = lcn
	return out


# Cable in North America (QAM-B, J.83 annex B): enigma2 reads its channels from atsc.xml, not from cables.xml.
_ANNEX_B = re.compile(r"(?:J\.?83[-_ .]*(?:ANNEX[-_ .]*)?B|DVB-?C[-_ .]*ANNEX[-_ .]*B|QAM[-_ ]?B)(?![A-Z0-9])")
# A DVB-C tuner whose driver can do QAM-B too says only DVB-C in nim_sockets; enigma2 offers it ATSC in the tuner setup,
# off until the user switches it on (OpenATV; OpenPLi and OpenViX).
_ATSC_ON = re.compile(r"^config\.Nims\.(\d+)\.(?:atsc\.configMode=enabled|configModeATSC=[Tt]rue)\s*$", re.M)


def atsc_switched_on(sockets, settings_path=None):
	"""True when a tuner that is there (sockets: the text of nim_sockets) is set to ATSC in enigma2's settings."""
	try:
		with open(settings_path or ENIGMA2_SETTINGS, encoding="utf-8", errors="replace") as f:
			slots = set(_ATSC_ON.findall(f.read()))
	except OSError:
		return False
	return bool(slots & set(re.findall(r"^\s*NIM Socket (\d+):", sockets, re.M)))


def tuner_deliveries(path=NIM_SOCKETS, settings_path=None):
	"""The delivery systems the tuners of this box receive ({"satellite", "cable", "terrestrial", "atsc"}), from
	/proc/bus/nim_sockets ("Type: DVB-C" and the "Mode n: DVB-T2" lines of multi-standard tuners). atsc: a tuner for
	ATSC (8VSB) or for QAM-B cable, or one that enigma2 is set to use for them (atsc_switched_on). Empty when the file
	can not be read (not a receiver)."""
	try:
		with open(path, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except OSError:
		return set()
	out = set()
	for m in re.finditer(r"^[ \t]*(?:Type|Mode \d+)[ \t]*:[ \t]*(\S.*)$", text, re.M):
		kind = m.group(1).upper()
		if kind.startswith("ATSC") or _ANNEX_B.match(kind):
			out.add("atsc")
		elif kind.startswith("DVB-S"):
			out.add("satellite")
		elif kind.startswith("DVB-C") or kind.startswith("J83"):
			out.add("cable")
		elif kind.startswith("DVB-T"):
			out.add("terrestrial")
	if out and "atsc" not in out and atsc_switched_on(text, settings_path):
		out.add("atsc")
	return out


def tuner_names(path=NIM_SOCKETS):
	"""[(name, type)] of the tuners of this box from /proc/bus/nim_sockets, for the self-test of the command line."""
	try:
		with open(path, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except OSError:
		return []
	out = []
	for part in re.split(r"^\s*NIM Socket \d+:", text, flags=re.M)[1:]:
		name = re.search(r"^[ \t]*Name[ \t]*:[ \t]*(\S.*)", part, re.M)
		kind = re.search(r"^[ \t]*Type[ \t]*:[ \t]*(\S.*)", part, re.M)
		if name:
			out.append((name.group(1).rstrip(), kind.group(1).rstrip() if kind else ""))
	return out


def _agreed_file(s):
	return os.path.join(os.path.dirname(s.get("state_file") or "") or ".", SHARE_AGREED) if s.get("state_file") else ""


def _agreements(s):
	"""{delivery: day} of what was agreed to on this box, for the warning of now."""
	path = _agreed_file(s)
	try:
		with open(path, encoding="utf-8") as f:
			data = json.load(f)
		if data["version"] == SHARE_VERSION and isinstance(data["agreed"], dict) and data["box"] == box_id(s["state_file"]):
			return dict(data["agreed"])
	except (OSError, ValueError, KeyError, TypeError):
		pass
	return {}


def share_agreed(s, delivery):
	"""True when somebody said Yes to SHARE_WARNING on this box for this delivery system."""
	return delivery in _agreements(s)


def agree_sharing(s, delivery, yes=True):
	"""Keep a Yes to SHARE_WARNING, or take it back (sharing was switched off: switching it on asks again)."""
	agreed = _agreements(s)
	if not s.get("state_file") or (delivery in agreed) == bool(yes):
		return
	if yes:
		agreed[delivery] = time.strftime("%Y-%m-%d")
	else:
		agreed.pop(delivery)
	os.makedirs(os.path.dirname(_agreed_file(s)) or ".", exist_ok=True)
	write_atomic(_agreed_file(s), json.dumps({"box": box_id(s["state_file"]), "version": SHARE_VERSION, "agreed": agreed}, sort_keys=True).encode())


def terminal_answer(text):
	"""What is typed after text; None without a terminal (cron)."""
	if sys.stdin is None or not sys.stdin.isatty():
		return None
	try:
		return input(text)
	except EOFError:
		return None


def ask_sharing(s, out=print):
	"""The command line: sharing that is wanted (the settings, --share-cable) and was never agreed to is asked on the terminal, after
	the warning. Without a Yes it is not sent (shared_deliveries)."""
	tuners = tuner_deliveries()
	for delivery in ("cable", "terrestrial"):
		if not s.get("share_" + delivery) or s.get("only_satellite", True) or delivery not in tuners or share_agreed(s, delivery):
			continue
		out(SHARE_WARNING)
		if (terminal_answer(f'Share {delivery} data? Type "yes" to agree: ') or "").strip().lower() == "yes":
			agree_sharing(s, delivery)


def shared_deliveries(s, tuners=None):
	"""-> (delivery systems whose transponders and services may be sent besides satellite, notes). Cable and terrestrial
	need their opt-in, only_satellite off, a tuner for them, and a Yes to the warning on this box."""
	out, notes = [], []
	for delivery in ("cable", "terrestrial"):
		if not s.get("share_" + delivery):
			continue
		if s.get("only_satellite", True):
			notes.append(f"{delivery}: not sent, only_satellite is on")
			continue
		if tuners is None:
			tuners = tuner_deliveries()
		if delivery not in tuners:
			notes.append(f"{delivery}: not sent, this box has no {delivery} tuner")
			continue
		if not share_agreed(s, delivery):
			notes.append(f"{delivery}: not sent, not agreed to on this box (open Contribute scans on the TV, or run this command by hand)")
			continue
		out.append(delivery)
	return out, notes


def group_name(s, delivery, services):
	"""The provider (cable) or region (terrestrial) for the description: the setting, else the provider most of the
	services name (more than half of them). -> (name, problem)."""
	key = "cable_provider" if delivery == "cable" else "terrestrial_region"
	given = str(s.get(key) or "").strip()
	if given:
		return (given, "") if GROUP_NAME.match(given) else ("", f"{key} must be {GROUP_NAME_HINT}")
	counts = {}
	for sv in services:
		if sv["provider"].strip():
			counts[sv["provider"].strip()] = counts.get(sv["provider"].strip(), 0) + 1
	if counts:
		best = max(sorted(counts), key=lambda k: counts[k])
		if counts[best] * 2 > len(services) and GROUP_NAME.match(best[:40].strip()):
			return best[:40].strip(), ""
	return "", f"set {key}: the services do not name one provider"


def with_services(t_lines, channel_text, lcn_text="", satellite=True, deliveries=()):
	"""The services of the uploaded transponders from a channel list (lamedb5 text).
	t_lines: the t: lines that are uploaded; satellite: send the services of satellite transponders; deliveries: the
	other delivery systems whose services are sent. A t: line that is not in the channel list itself (the transponder
	check writes its own namespace) is matched to a channel list line of the same transponder with the same TSID and
	ONID and takes that line's namespace, so that the services refer to it.
	-> (t lines, s lines, l lines, {"services": n, "skipped": {reason: n}})"""
	letters = ({"s"} if satellite else set()) | {DELIVERY_LETTERS[d] for d in deliveries}
	channels, services = {}, {}
	for line in (channel_text or "").splitlines():
		if line.startswith("t:"):
			key = channel_key(line)
			if key:
				channels.setdefault(key, line)
		elif line.startswith("s:"):
			sv = parse_service(line)
			if sv:
				services.setdefault((sv["ns"], sv["tsid"], sv["onid"]), []).append(sv)
	by_ids = {}
	for key, line in channels.items():
		if key in services and T5.match(line).group(4) == "s":
			by_ids.setdefault(key[1:], []).append((key, _values_or_none(line)))
	lcns = read_lcndb(lcn_text)
	skipped = {}

	def skip(reason, n=1):
		skipped[reason] = skipped.get(reason, 0) + n

	out_t, chosen = [], {}
	for line in t_lines:
		key = channel_key(line)
		letter = T5.match(line).group(4) if key else ""
		if letter not in letters:
			out_t.append(line)
			continue
		found = key if key in services else None
		if found is None and letter == "s" and key[2] and (key[1], key[2]) in by_ids:
			values = _values_or_none(line)
			for other, other_values in by_ids[(key[1], key[2])]:
				if values and other_values and same_transponder(values, other_values):
					found = other
					line = "t:%08x" % other[0] + line[10:]
					break
		if found is None:
			out_t.append(line)
			continue
		if not namespace_fits(line):
			skip("namespace does not fit the transponder", len(services[found]))
			out_t.append(line)
			continue
		good = []
		for sv in services[found]:
			problem = service_problem(sv)
			if not problem and len(service_line(sv).encode("utf-8")) > LINE_MAX:
				# a name and a provider of 255 characters with multi-byte letters: enigma2 would cut the line
				problem = "line longer than %d bytes" % LINE_MAX
			if problem:
				skip(problem)
			else:
				good.append(sv)
		seen, unique = set(), []
		for sv in good:
			if sv["sid"] not in seen:
				seen.add(sv["sid"])
				unique.append(sv)
		if len(unique) > MAX_SERVICES_PER_TRANSPONDER:
			skip(f"more than {MAX_SERVICES_PER_TRANSPONDER} services on one transponder", len(unique))
			unique = []
		out_t.append(line)
		if unique:
			chosen[channel_key(line)] = unique
	# Two uploaded transponders with one namespace, TSID and ONID (the transponder check can lock a carrier with and
	# without T2MI): enigma2 keeps one of them, so their services would point at either; they go without.
	keys = collections.Counter(channel_key(line) for line in set(out_t))
	for key in {k for k, n in keys.items() if n > 1} & set(chosen):
		skip("two transponders with the same namespace, TSID and ONID", len(chosen.pop(key)))
	total = sum(len(v) for v in chosen.values())
	if total > MAX_SERVICES:
		skip(f"more than {MAX_SERVICES} services", total)
		chosen = {}
	s_lines, l_lines = [], []
	for key in sorted(chosen):
		for sv in sorted(chosen[key], key=lambda x: x["sid"]):
			s_lines.append(service_line(sv))
			lcn = lcns.get((sv["sid"], sv["ns"], sv["tsid"], sv["onid"]))
			if lcn:
				l_lines.append(lcn_line(sv, lcn))
	return out_t, s_lines, l_lines, {"services": len(s_lines), "skipped": skipped, "chosen": chosen}


def upload_problems(text):
	"""The checks of scripts/checks/receiver_pr.py for the services of an upload (lamedb5 text): every s: line refers to a
	t: line of the upload whose namespace fits, valid IDs, a name, no box-specific fields, reasonable numbers; l: lines
	refer to a service. -> list of problems ('' when none). Used before uploading, so a pull request is not refused."""
	problems = []
	channels, twice = {}, set()
	for line in text.splitlines():
		if line.startswith("t:"):
			key = channel_key(line)
			if key:
				if key in channels and channels[key] != line:
					twice.add(key)
				channels[key] = line
	refs, per = set(), {}
	for n, line in enumerate(text.split("\n"), 1):  # split as the readers of the repository do
		if len(line.encode("utf-8")) > LINE_MAX:
			problems.append(f"line {n}: longer than {LINE_MAX} bytes")
	for n, line in enumerate(text.splitlines(), 1):
		if line.startswith("s:"):
			sv = parse_service(line)
			if sv is None or service_line(sv) != line:
				problems.append(f"line {n}: not a service line of this tool")
				continue
			problem = service_problem(sv)
			if problem:
				problems.append(f"line {n}: {problem}")
			key = (sv["ns"], sv["tsid"], sv["onid"])
			if key not in channels:
				problems.append(f"line {n}: the service refers to no transponder of the upload")
			elif not namespace_fits(channels[key]):
				problems.append(f"line {n}: the namespace does not fit its transponder")
			elif key in twice:
				problems.append(f"line {n}: two transponders have the namespace, TSID and ONID of the service")
			if (sv["sid"],) + key in refs:
				problems.append(f"line {n}: the service is listed twice")
			refs.add((sv["sid"],) + key)
			per[key] = per.get(key, 0) + 1
		elif line.startswith("l:"):
			m = L_LINE.match(line)
			if not m or not 1 <= int(m.group(5)) <= 0xFFFF:
				problems.append(f"line {n}: not a channel number line")
			elif tuple(int(m.group(i), 16) for i in range(1, 5)) not in refs:
				problems.append(f"line {n}: the channel number refers to no service of the upload")
	if len(refs) > MAX_SERVICES:
		problems.append(f"more than {MAX_SERVICES} services")
	if any(v > MAX_SERVICES_PER_TRANSPONDER for v in per.values()):
		problems.append(f"more than {MAX_SERVICES_PER_TRANSPONDER} services on one transponder")
	return problems


# --- HTTP -------------------------------------------------------------------------------------------------------

API_MAX_BYTES = 1024 * 1024  # an API answer larger than this is refused
READ_LIMIT = 2 * 1024 * 1024 + 1  # nothing larger is ever read from the network (satellites.xml: at most 2 MB)
WRITE_METHODS = ("PUT", "POST", "PATCH", "DELETE")
# Seconds per file: the timeout of the settings holds for each socket operation only, so a server that sends a
# byte now and then would hold the job lock for hours; past this the download ends with a TemporaryError.
DOWNLOAD_DEADLINE = 120
READ_BLOCK = 65536


class ResponseTooLarge(UploadError):
	pass


class SafeRedirect(urllib.request.HTTPRedirectHandler):
	"""Redirects: a write (PUT/POST/PATCH/DELETE) is never redirected (the answer is returned as it is; follow_move
	reads the new name with a GET); a read keeps the Authorization header only on the same host and never on a
	downgrade from https to http, so a redirect can not carry the token to another server."""

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if req.get_method().upper() in WRITE_METHODS:
			return None
		new = super().redirect_request(req, fp, code, msg, headers, newurl)
		if new is None:
			return None
		old_url, new_url = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(new.full_url)
		same_host = (old_url.hostname or "").lower() == (new_url.hostname or "").lower() and old_url.port == new_url.port
		downgrade = old_url.scheme == "https" and new_url.scheme != "https"
		if not same_host or downgrade:
			for name in list(new.headers):
				if name.lower() == "authorization":
					del new.headers[name]
			new.unredirected_hdrs.pop("Authorization", None)
		return new


_opener = urllib.request.build_opener(SafeRedirect)


def read_limited(response, limit=READ_LIMIT, deadline=None):
	"""The body, read in blocks (read1: whatever arrived, at most READ_BLOCK bytes): more than limit bytes raises
	ResponseTooLarge, still reading at deadline (a time.monotonic() value) raises TemporaryError."""
	read = getattr(response, "read1", None) or response.read
	parts, size = [], 0
	while True:
		if deadline is not None and time.monotonic() > deadline:
			raise NoAnswer(f"the download took longer than {DOWNLOAD_DEADLINE} seconds (a slow or stalled "
				"connection); it is tried again later")
		block = read(min(READ_BLOCK, limit + 1 - size))
		if not block:
			break
		parts.append(block)
		size += len(block)
		if size > limit:
			raise ResponseTooLarge(f"the server sent more than {limit // 1024} KB; refused")
	return b"".join(parts)


def whole_body(response, body):
	"""The body when it has the size the server named. read1() gives the plain end when the connection goes halfway: half a
	file would then only be noticed as one with a wrong checksum, as if the project had published it wrong."""
	size = response.headers.get("Content-Length") or ""
	if size.isdigit() and len(body) < int(size):
		raise ConnectionError(f"the connection was lost after {len(body) // 1024} of {int(size) // 1024} KB")
	return body


def urllib_transport(method, url, headers, body, timeout, response_headers=None):
	"""-> (status, body bytes). HTTP errors (and redirects that are not followed) are returned, not raised. At most
	READ_LIMIT bytes are read; more raises ResponseTooLarge. The answer must be read within DOWNLOAD_DEADLINE seconds,
	else TemporaryError (timeout: per socket operation). response_headers: a dict that gets the response headers
	(names in lower case); only transports with the attribute gives_headers take it."""
	deadline = time.monotonic() + DOWNLOAD_DEADLINE
	request = urllib.request.Request(url, data=body, headers=headers, method=method)
	try:
		with _opener.open(request, timeout=timeout) as response:
			if response_headers is not None:
				response_headers.update((k.lower(), v) for k, v in response.headers.items())
			return response.status, whole_body(response, read_limited(response, deadline=deadline))
	except urllib.error.HTTPError as e:
		try:
			if response_headers is not None and e.headers is not None:
				response_headers.update((k.lower(), v) for k, v in e.headers.items())
			return e.code, read_limited(e, deadline=deadline) if e.fp else b""
		finally:
			e.close()


urllib_transport.gives_headers = True


def api_base(s=None):
	return GITHUB_API


def quote(part):
	return urllib.parse.quote(part, safe="")


def encode_path(path):
	return "/".join(quote(p) for p in path.split("/"))


def repo_path(full, rest=""):
	owner, _, repo = full.partition("/")
	return f"/repos/{quote(owner)}/{quote(repo)}{rest}"


def upstream(s):
	return f"{s['owner']}/{s['repo']}"


def follow_move(s, transport, out=print):
	"""When the upstream repository was renamed or transferred (for example to an organisation), GitHub
	redirects the old name, but only for reads: a write (PUT/POST) to the old name fails. The repository read follows
	the redirect and reports the new full name; use it for this run and say so, so the setting can be updated."""
	_, repo = api_call(s, transport, "GET", repo_path(upstream(s)))
	full = (repo or {}).get("full_name")
	if isinstance(full, str) and "/" in full and full.lower() != upstream(s).lower():
		out(f"the repository {upstream(s)} moved to {full}; using {full} (update the upstream setting)")
		s["owner"], _, s["repo"] = full.partition("/")
		return full
	return None


def build_request(s, method, path, body=None):
	"""-> (url, headers, body bytes). The URL never contains the token. A token that is not valid is refused here, so
	it never reaches a header (and an error about that header)."""
	if token_invalid(s):
		raise UploadError(TOKEN_INVALID)
	headers = {"Authorization": f"Bearer {s['token']}", "Accept": "application/vnd.github+json",
		"X-GitHub-Api-Version": "2022-11-28", "User-Agent": f"channel-lists-update/{VERSION}"}
	if not s.get("token"):  # without a token: no empty Authorization header
		del headers["Authorization"]
	data = None
	if body is not None:
		headers["Content-Type"] = "application/json"
		data = json.dumps(body).encode()
	return api_base(s) + path, headers, data


def error_text(s, status, detail="", repo=None):
	repo = repo or upstream(s)
	more = f" ({detail})" if detail else ""
	if status == 401:
		return Message(N_("the server did not accept the access token (401)%(more)s. Check the token in the settings."), "token", more=more)
	if status == 403:
		return Message(N_("access denied (403)%(more)s: the token needs write access to %(repo)s (a fine-grained token with "
			"Contents (and Pull requests) read and write)."), "token", more=more, repo=repo)
	if status == 404:
		return Message(N_("not found (404)%(more)s: check the owner and repository, and that the token can see %(repo)s."), more=more, repo=repo)
	if status == 409:
		return Message(N_("conflict (409)%(more)s: the file or branch changed during the upload, try again."), more=more)
	if status == 413:
		return f"the file is too large for the server (413){more}: raise the request size limit of the server or of its reverse proxy."
	if status == 422:
		return Message(N_("the server refused the request (422)%(more)s."), more=more)
	return f"HTTP {status}{more}"


def scrub(text, s):
	"""text without the token, also in the escaped forms an error message can hold (repr of str and bytes)."""
	token = s.get("token")
	if not token:
		return text
	for form in sorted({token, repr(token)[1:-1], repr(token.encode("utf-8", "replace"))[2:-1]}, key=len, reverse=True):
		text = text.replace(form, "***")
	return text


def api_call(s, transport, method, path, body=None, ok=(200, 201)):
	"""One request of the API. -> (status, JSON). Raises UploadError for a status that is not in ok; TemporaryError when
	it is about GitHub or the network (no answer, the rate limit, a server error), not about the token or the settings."""
	url, headers, data = build_request(s, method, path, body)
	status, raw, got = _request(s, transport, method, url, headers, data)
	if raw and len(raw) > API_MAX_BYTES:
		raise ResponseTooLarge(f"the answer of {api_base(s)} is larger than {API_MAX_BYTES // 1024} KB; refused")
	try:
		parsed = json.loads(raw.decode("utf-8")) if raw else None
	except (ValueError, UnicodeDecodeError):
		parsed = None
	if status not in ok:
		detail = parsed.get("message", "") if isinstance(parsed, dict) and isinstance(parsed.get("message"), str) else ""
		limited = rate_limit_text(status, got, detail, signed_in=bool(s.get("token")))
		if limited:
			raise TemporaryError(limited, status)
		if status >= 500:
			raise TemporaryError(error_text(s, status, scrub(detail[:200], s)) + " (a server error); it is tried again later", status)
		m = re.match(r"/repos/([^/]+)/([^/?]+)", path)
		repo = f"{urllib.parse.unquote(m.group(1))}/{urllib.parse.unquote(m.group(2))}" if m else None
		raise UploadError(error_text(s, status, scrub(detail[:200], s), repo), status)
	return status, parsed


def sha1_checksum(data=b""):
	"""SHA-1 as a checksum, not for security: git's blob ids and the change detection of installed files. Marked so,
	which also makes it work where SHA-1 is blocked for security (FIPS)."""
	return hashlib.sha1(data, usedforsecurity=False)


def blob_sha(content):
	"""The git blob sha1 of content, as the contents API reports it for a file."""
	return sha1_checksum(b"blob %d\0" % len(content) + content).hexdigest()


def branch_exists(s, transport, full, branch):
	status, _ = api_call(s, transport, "GET", repo_path(full, "/branches/" + encode_path(branch)), ok=(200, 404))
	return status == 200


def listing(s, transport, full, branch, folder=FOLDER):
	"""-> {path: (type, sha)} of the folder in a branch ({} when the folder does not exist)."""
	status, data = api_call(s, transport, "GET", repo_path(full, "/contents/" + encode_path(folder) + "?ref=" + quote(branch)), ok=(200, 404))
	if status != 200:
		return {}
	if not isinstance(data, list):
		raise UploadError(f"{folder} is a file in {full}, not a folder")
	return {e.get("path"): (e.get("type"), e.get("sha")) for e in data if isinstance(e, dict)}


def existing_sha(entries, path):
	hit = entries.get(path)
	if hit and hit[0] != "file":
		raise UploadError(f"{path} exists in the repository but is not a file")
	return hit[1] if hit else None


def read_file(s, transport, full, branch, path):
	"""The content of a file in a branch (bytes), or None."""
	status, data = api_call(s, transport, "GET", repo_path(full, "/contents/" + encode_path(path) + "?ref=" + quote(branch)), ok=(200, 404))
	if status != 200 or not isinstance(data, dict) or not isinstance(data.get("content"), str):
		return None
	try:
		return base64.b64decode(data["content"])
	except ValueError:
		return None


def check_path(path):
	"""This tool never writes outside inputs/receivers/<account>/."""
	folder, _, name = path.rpartition("/")
	parent, _, account = folder.rpartition("/")
	if (parent != FOLDER or not ACCOUNT.match(account) or ".." in account
			or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*\.(lamedb5|json)", name) or ".." in name):
		raise UploadError(f"refusing to write {path}: only {FOLDER}/<account>/<name>.lamedb5 and .json are written")


def head_sha(s, transport, full, branch):
	"""The commit sha at the head of branch in repository full."""
	_, head = api_call(s, transport, "GET", repo_path(full, "/git/ref/heads/" + encode_path(branch)))
	sha = ((head or {}).get("object") or {}).get("sha")
	if not sha:
		raise UploadError(f"could not read the head of {branch} in {full}")
	return sha


def create_branch(s, transport, full, branch, base, step=lambda text: None):
	"""Creates branch from the head of base."""
	step(f"creating branch {branch} from {base}")
	api_call(s, transport, "POST", repo_path(full, "/git/refs"), {"ref": "refs/heads/" + branch,
		"sha": head_sha(s, transport, full, base)}, ok=(201,))


def create_fork_branch(s, transport, full, branch, fork_default, step=lambda text: None, synced=None):
	"""GitHub, mode pr: creates branch in the fork at the head of upstream's base branch, so the pull request starts
	from what upstream has now and not from an old fork. A fork shares its objects with upstream, so the upstream sha
	can be used directly; when GitHub refuses it, the fork's default branch is synchronised with upstream first
	(merge-upstream, only with sync_fork on; synced: the result of a synchronisation tried just before) and the branch
	is made from that. -> (the branch the reference was taken from, why the fork could not be synchronised or "")."""
	try:
		sha = head_sha(s, transport, upstream(s), s["pr_base"])
		step(f"creating branch {branch} in {full} from {upstream(s)} {s['pr_base']}")
		api_call(s, transport, "POST", repo_path(full, "/git/refs"), {"ref": "refs/heads/" + branch, "sha": sha}, ok=(201,))
		return f"{upstream(s)} {s['pr_base']}", ""
	except UploadError as first:
		step(f"could not branch from {upstream(s)} directly ({first})")
	synced, reason = synced if synced is not None and synced[0] is not True else sync_fork(s, transport, full, fork_default, step)
	if not synced:
		step(f"the fork was not brought up to date ({reason}); the branch starts from {fork_default} of the fork")
	create_branch(s, transport, full, branch, fork_default, step)
	return f"{full} {fork_default}", reason


SYNC_FORK = ("your fork {fork} is behind {upstream} and a pull request from it could not be merged ({reason}). Open "
	"{web}/{fork} on github.com, press \"Sync fork\" and upload again (or switch on \"Update my fork automatically\", "
	"sync_fork; the token then also needs the workflow permission)")
SYNC_FORK_SCOPE = ("your fork {fork} is behind {upstream} and GitHub refused to bring it up to date ({reason}): "
	"\"Update my fork automatically\" (sync_fork) needs a token with the workflow permission (" + SYNC_FORK_SCOPE_HINT
	+ "). Give the token that permission, or open {web}/{fork} on github.com, press \"Sync fork\" and upload again")
SYNC_OFF = "Update my fork automatically (sync_fork) is off"


# GitHub's refusal to change a workflow file without the permission for it: "refusing to allow an OAuth App / a
# Personal Access Token to create or update workflow `...` without `workflow` scope", "... a GitHub App ... without
# `workflows` permission" (403 or 422).
WORKFLOW_REFUSAL = re.compile(r"\bworkflows?\b.*\b(scope|permission)|\brefusing to allow\b.*\bworkflow", re.I | re.S)


def workflow_refusal(reason):
	"""Whether GitHub refused merge-upstream because the token lacks the workflow scope."""
	return bool(WORKFLOW_REFUSAL.search(str(reason or "")))


def sync_fork_message(s, fork, reason):
	"""The error when a fork that is behind blocks the upload (ForkBehind): names the missing workflow permission when
	sync_fork is on and GitHub refused for that, otherwise asks for Sync fork on github.com."""
	workflow = bool(s.get("sync_fork")) and workflow_refusal(reason)
	text = SYNC_FORK_SCOPE if workflow else SYNC_FORK
	return ForkBehind(text.format(fork=fork, upstream=upstream(s), reason=(reason or "").rstrip("."), web=GITHUB_LOGIN), fork, workflow)


FORK_BEHIND_TEXT = re.compile(r"\byour fork ([A-Za-z0-9-]+/[A-Za-z0-9._-]+) is behind\b")


def fork_behind(value):
	"""Whether a failed upload failed because the fork is behind, from the error or only its message (what
	the plugin keeps in state.json): {"fork": owner/name, "url": its page on github.com, "workflow": GitHub refused for
	lack of the workflow permission}, or None."""
	if isinstance(value, ForkBehind):
		return {"fork": value.fork, "url": value.url, "workflow": value.workflow}
	text = str(message_of(value) if isinstance(value, BaseException) else value or "")
	m = FORK_BEHIND_TEXT.search(text)
	if not m:
		return None
	return {"fork": m.group(1), "url": f"{GITHUB_LOGIN}/{m.group(1)}", "workflow": "needs a token with the workflow permission" in text}


SIGNED_IN_PREFIX = "gho_"  # GitHub's prefix of a token of an OAuth App (Sign in with GitHub)


def signed_in_token(token):
	"""Whether token came from Sign in with GitHub (then signing in again gives the permissions the plugin asks for);
	else it was made by hand on github.com."""
	return bool(token) and str(token).startswith(SIGNED_IN_PREFIX)


def sync_fork(s, transport, full, fork_default, step=lambda text: None):
	"""Brings the fork's default branch up to date with upstream (merge-upstream), only when sync_fork is on.
	-> (True, "") when it is (also when it already was), (False, reason) when it is off or GitHub refused it (a token
	without the workflow scope may not take over changed workflow files), (None, reason) when the server does not
	offer it."""
	if not s.get("sync_fork"):
		return False, SYNC_OFF
	step(f"synchronising {full} with {upstream(s)}")
	try:
		api_call(s, transport, "POST", repo_path(full, "/merge-upstream"), {"branch": fork_default}, ok=(200,))
	except UploadError as e:
		return (None if e.status == 404 else False), str(e)
	return True, ""


def delete_branch(s, transport, full, branch, step=lambda text: None):
	"""Removes branch from repository full (GitHub closes an open pull request from it)."""
	step(f"removing branch {branch} of {full}")
	api_call(s, transport, "DELETE", repo_path(full, "/git/refs/heads/" + encode_path(branch)), ok=(200, 204))


def pull_request_mergeable(s, transport, pr, sleep=time.sleep, tries=4):
	"""GitHub's answer whether the pull request can be merged: True, False (a merge conflict) or None (not known).
	GitHub computes it in the background after a change of either branch and answers null until then: asked again a
	few times, 2 seconds apart."""
	number = (pr or {}).get("number")
	if not isinstance(number, int):
		return None
	for attempt in range(tries):
		if attempt:
			sleep(2)
		try:
			_, data = api_call(s, transport, "GET", repo_path(upstream(s), f"/pulls/{number}"))
		except UploadError:
			return None
		value = (data or {}).get("mergeable") if isinstance(data, dict) else None
		if isinstance(value, bool):
			return value
	return None


def stale_branch(s, transport, owner, branch, upstream_entries, paths, sleep=time.sleep):
	"""Why an existing receiver branch of the fork no longer fits upstream, or "" when it can take the upload. A pull
	request from it would have a merge conflict when GitHub says so for its open pull request, or when it has no open
	pull request while upstream already has files of this receiver (an earlier pull request was squash-merged: the
	branch does not contain that merge, so changing the files again conflicts with it)."""
	pr = open_pull_request(s, transport, owner, branch)
	if pr is not None:
		return "its pull request has a merge conflict" if pull_request_mergeable(s, transport, pr, sleep) is False else ""
	if any(existing_sha(upstream_entries, p) for p in paths):
		return "it has no open pull request and upstream already has files of this receiver"
	return ""


def noreply_identity(user, user_id):
	"""Author and committer of the commits: the account's noreply address (<id>+<login>@users.noreply.github.com, or the
	older <login>@... when the id is unknown) and the login as name. Without them GitHub takes the token owner's
	profile, whose e-mail address can be the real one, and it would show in the fork and the public pull request."""
	return {"name": user, "email": f"{user_id}+{user}@users.noreply.github.com" if user_id else f"{user}@users.noreply.github.com"}


def put_file(s, transport, full, branch, path, content, message, sha, step=lambda text: None, identity=None):
	"""Creates (sha None) or updates one file in branch. identity: author and committer (noreply_identity). -> commit URL"""
	check_path(path)
	step(f"uploading {path} ({len(content)} bytes)")
	body = {"message": message, "content": base64.b64encode(content).decode("ascii"), "branch": branch}
	if sha:
		body["sha"] = sha
	if identity:
		body["author"] = body["committer"] = dict(identity)
	_, result = api_call(s, transport, "PUT", repo_path(full, "/contents/" + encode_path(path)), body)
	return ((result or {}).get("commit") or {}).get("html_url", "")


# --- fork and pull request (mode pr) ----------------------------------------------------------------------------

def account(s, transport):
	"""-> (login, numeric id or None) of the user of the token."""
	try:
		_, user = api_call(s, transport, "GET", "/user")
	except UploadError as e:
		# A token without the read:user scope cannot read its own user. In mode pr the fork owner is that user (the
		# pull request check compares the contributor with the author of the pull request anyway).
		if e.status == 403 and not isinstance(e, TemporaryError) and s.get("mode") == "pr" and s.get("fork_owner"):
			return s["fork_owner"], None
		raise
	name = (user or {}).get("login") or (user or {}).get("username")
	if not name:
		raise UploadError(Message(N_("could not read the user name of the token; set fork_owner"), "fork_owner"))
	user_id = (user or {}).get("id")
	return name, user_id if isinstance(user_id, int) and not isinstance(user_id, bool) and user_id > 0 else None


def login(s, transport):
	return account(s, transport)[0]


FINE_GRAINED_PREFIX = "github_pat_"  # GitHub's prefix of a fine-grained personal access token


def with_pr_base(s, transport, repo=None):
	"""The settings (changed in place) with pr_base filled in: an empty pr_base is the default branch of the upstream repository (repo:
	its API answer when the caller has it already). A pr_base in the settings file stays as it is."""
	if s["pr_base"]:
		return s
	if repo is None:
		_, repo = api_call(s, transport, "GET", repo_path(upstream(s)))
	s["pr_base"] = (repo or {}).get("default_branch") or "main"  # in place, like follow_move
	return s


def fine_grained(s):
	"""Whether the token is a fine-grained personal access token (by its prefix)."""
	return str(s.get("token") or "").startswith(FINE_GRAINED_PREFIX)


def pull_request_link(s, owner, branch):
	"""The github.com page that opens a pull request from owner:branch to upstream's base branch."""
	return (f"{GITHUB_LOGIN}/{quote(s['owner'])}/{quote(s['repo'])}/compare/"
		f"{urllib.parse.quote(s['pr_base'], safe='/')}...{quote(owner)}:{urllib.parse.quote(branch, safe='/')}?expand=1")


FORK_FIRST = ("fork {upstream} on github.com first (the Fork button), give the token access to that fork "
	"(fine-grained token: Contents and Pull requests read and write on that repository only) and try again")
FORK_FIRST_MESSAGE = N_("fork %(upstream)s on github.com first (the Fork button), give the token access to that fork "
	"(fine-grained token: Contents and Pull requests read and write on that repository only) and try again")


def fork_name(repo, full):
	"""The name GitHub gives the fork that was read as full. After a rename GitHub redirects the old name, but only for
	reads: a write to it fails."""
	name = (repo or {}).get("full_name")
	return name if isinstance(name, str) and "/" in name else full


def ensure_fork(s, transport, owner, step=lambda text: None, sleep=time.sleep, tries=10):
	"""-> (full name, default branch) of the fork of upstream owned by owner (the user of the token; fork_owner only
	saves the /user request); forks upstream when it does not exist."""
	full = f"{owner}/{s['repo']}"
	if owner.lower() == s["owner"].lower():
		raise UploadError(f"the token belongs to the owner of {upstream(s)}, who has no fork of it: use mode direct")
	status, repo = api_call(s, transport, "GET", repo_path(full), ok=(200, 404))
	if status == 200:
		parent = ((repo or {}).get("parent") or {}).get("full_name")
		if not (repo or {}).get("fork") or (parent and parent.lower() != upstream(s).lower()):
			raise UploadError(f"{full} exists but is not a fork of {upstream(s)}")
		return fork_name(repo, full), repo.get("default_branch") or s["pr_base"]
	if fine_grained(s):
		# A fine-grained token only reaches the repositories chosen when it was made: it cannot create the fork.
		raise UploadError(f"there is no fork {full}: " + FORK_FIRST.format(upstream=upstream(s)), 404)
	step(f"forking {upstream(s)} to {owner}")
	try:
		_, created = api_call(s, transport, "POST", repo_path(upstream(s), "/forks"), {}, ok=(200, 201, 202))
	except UploadError as e:
		if e.status in (403, 404) and not isinstance(e, TemporaryError):
			raise UploadError(f"could not create the fork {full} ({e}): " + FORK_FIRST.format(upstream=upstream(s)), e.status)
		raise
	full = (created or {}).get("full_name") or full
	for _ in range(tries):  # GitHub creates forks in the background
		status, repo = api_call(s, transport, "GET", repo_path(full), ok=(200, 404))
		if status == 200:
			return full, (repo or {}).get("default_branch") or s["pr_base"]
		sleep(3)
	raise UploadError(f"the fork {full} was requested but is not ready yet; try again in a few minutes")


def pull_requests(s, transport, fork_owner, branch, state):
	"""The pull requests from fork_owner:branch to upstream with this state (open or closed), the newest first."""
	q = f"?state={state}&per_page=100&head=" + quote(f"{fork_owner}:{branch}")
	for page in range(1, 6):
		_, pulls = api_call(s, transport, "GET", repo_path(upstream(s), f"/pulls{q}&page={page}"))
		if not isinstance(pulls, list) or not pulls:
			return
		for pr in pulls:
			head = (pr or {}).get("head") or {}
			owner = ((head.get("repo") or {}).get("owner") or {}).get("login") or (head.get("label") or "").partition(":")[0]
			if head.get("ref") == branch and owner.lower() == fork_owner.lower():
				yield pr


def open_pull_request(s, transport, fork_owner, branch):
	"""The open pull request from fork_owner:branch to upstream, or None."""
	return next(pull_requests(s, transport, fork_owner, branch, "open"), None)


def refused_pull_request(s, transport, fork_owner, branch, sha):
	"""The pull request from fork_owner:branch that was closed without merging while the branch was at commit sha, or
	None: these very files were refused, so they are not offered again."""
	return next((pr for pr in pull_requests(s, transport, fork_owner, branch, "closed")
		if not pr.get("merged_at") and (pr.get("head") or {}).get("sha") == sha), None)


def create_pull_request(s, transport, fork_owner, branch, title, body):
	_, pr = api_call(s, transport, "POST", repo_path(upstream(s), "/pulls"),
		{"title": title, "head": f"{fork_owner}:{branch}", "base": s["pr_base"], "body": body}, ok=(200, 201))
	return pr or {}


# --- GitHub sign-in (OAuth device flow) ------------------------------------------------------------------------

def github_client_id(s):
	return (s.get("github_client_id") or GITHUB_CLIENT_ID or "").strip()


def github_scope(s=None):
	"""The scopes the sign-in asks for: public_repo, and workflow only with "Update my fork automatically" (sync_fork)
	on."""
	return GITHUB_SCOPE + " " + WORKFLOW_SCOPE if (s or {}).get("sync_fork") in (True, "yes", "1", "true", "on") else GITHUB_SCOPE


def token_scopes(s, transport=urllib_transport):
	"""The scopes of the token as GitHub reports them (X-OAuth-Scopes of a classic token or a token of Sign in with
	GitHub): a set, or None when they can not be read (a fine-grained token has permissions instead of scopes and
	GitHub does not report them; a transport without response headers)."""
	if fine_grained(s) or not s.get("token") or not getattr(transport, "gives_headers", False):
		return None
	url, headers, data = build_request(s, "GET", "/user")
	found = {}
	try:
		status, _raw = transport("GET", url, headers, data, s["timeout"], response_headers=found)
	except Exception:
		return None
	value = found.get("x-oauth-scopes")
	if status != 200 or value is None:
		return None
	return {part.strip() for part in value.split(",") if part.strip()}


WARN = "warn"  # a state of test_connection: works, but not as the settings want it (shown as a warning)


def sync_fork_lines(s, transport=urllib_transport):
	"""What test_connection says about "Update my fork automatically" (sync_fork) and the token: [(state, text)]."""
	scopes = token_scopes(s, transport)
	on = s.get("sync_fork")
	if scopes is None:
		kind = Message(N_("fine-grained token")) if fine_grained(s) else Message(N_("token"))
		if on:
			return [(None, Message(N_("%(kind)s: whether it may change workflow files is unknown (GitHub does not report it); "
				"Update my fork automatically is on: the plugin tries it, and asks for Sync fork on github.com when GitHub refuses"), kind=kind))]
		return [(None, Message(N_("%(kind)s: whether it may change workflow files is unknown (GitHub does not report it); "
			"Update my fork automatically is off: when your fork is behind, the plugin asks you once to press Sync fork on github.com"), kind=kind))]
	if WORKFLOW_SCOPE in scopes:
		if on:
			return [(True, Message(N_("the token has the workflow permission: the plugin can bring your fork up to date itself")))]
		return [(None, Message(N_("the token has the workflow permission: the plugin can bring your fork up to date itself "
			"(Update my fork automatically is off, so it does not)")))]
	if on:
		return [(WARN, Message(N_("Update my fork automatically is on, but the token has no workflow permission: GitHub refuses to "
			"bring your fork up to date after workflow files changed upstream. Give the token that permission (%(hint)s), "
			"or switch the setting off and press Sync fork on github.com when asked"), "sync_fork", hint=SYNC_FORK_SCOPE_HINT))]
	return [(None, Message(N_("the token has no workflow permission: updating your fork automatically is not possible; when your "
		"fork is behind, the plugin asks you once to press Sync fork on github.com")))]


CLIENT_ID_MISSING = Message(N_("no GitHub client_id is set: the OAuth App for the device flow has not been registered yet "
	"(set github_client_id in the settings, see the README)"), "github_client_id")


def _form_post(transport, url, fields, timeout):
	"""POST a form to github.com, JSON answer. -> (status, dict)"""
	headers = {"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded",
		"User-Agent": f"channel-lists-update/{VERSION}"}
	try:
		status, raw = transport("POST", url, headers, urllib.parse.urlencode(fields).encode(), timeout)
	except Exception as e:
		raise network_error(GITHUB_LOGIN, e, {})
	try:
		data = json.loads(raw.decode("utf-8")) if raw else {}
	except (ValueError, UnicodeDecodeError):
		data = {}
	return status, data if isinstance(data, dict) else {}


def device_code(client_id, transport=urllib_transport, scope=None, timeout=30):
	"""Step 1 of the device flow. -> {device_code, user_code, verification_uri, expires_in, interval}"""
	if not client_id:
		raise UploadError(CLIENT_ID_MISSING)
	scope = scope or github_scope()
	status, data = _form_post(transport, GITHUB_LOGIN + "/login/device/code", {"client_id": client_id, "scope": scope}, timeout)
	if data.get("error"):
		if data["error"] == "device_flow_disabled":
			raise UploadError(Message(N_("the device flow is not enabled for the GitHub OAuth App (tick \"Enable Device Flow\" in its settings)")))
		raise UploadError(Message(N_("GitHub refused the sign-in: %(reason)s"), reason=data.get('error_description') or data['error']))
	if status != 200 or not all(isinstance(data.get(k), str) and data.get(k) for k in ("device_code", "user_code", "verification_uri")):
		if status in (401, 404, 422):
			raise UploadError(Message(N_("GitHub did not start the sign-in (HTTP %(status)s) - check github_client_id"), "github_client_id", status=status))
		raise UploadError(Message(N_("GitHub did not start the sign-in (HTTP %(status)s)"), status=status))
	return {"device_code": data["device_code"], "user_code": data["user_code"], "verification_uri": data["verification_uri"],
		"expires_in": int(data.get("expires_in") or 900), "interval": max(1, int(data.get("interval") or 5))}


def poll_device_token(client_id, code, transport=urllib_transport, sleep=time.sleep, clock=time.monotonic,
		cancelled=lambda: False, timeout=30):
	"""Step 3 of the device flow: polls for the access token at the interval GitHub asks for (slow_down adds 5 s) until
	the user has entered the code, denied it, or the code expired; a fault of the network or of GitHub in between is
	waited out, as the code stays valid. -> access token. Raises UploadError."""
	interval = code["interval"]
	deadline = clock() + code["expires_in"]
	fields = {"client_id": client_id, "device_code": code["device_code"], "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}
	fault = None  # of the last request: the reason when it is still there at the end
	while True:
		sleep(interval)
		if cancelled():
			raise UploadError(Message(N_("sign-in cancelled")))
		if clock() > deadline:
			raise fault or UploadError(Message(N_("the code has expired; start the sign-in again")))
		try:
			status, data = _form_post(transport, GITHUB_LOGIN + "/login/oauth/access_token", fields, timeout)
		except NoAnswer as e:
			fault = e
			continue
		fault = None
		if not data.get("error") and (status == 429 or status >= 500):
			continue
		if isinstance(data.get("access_token"), str) and data["access_token"]:
			return data["access_token"]
		error = data.get("error")
		if error == "authorization_pending":
			continue
		if error == "slow_down":
			interval = max(interval + 5, int(data.get("interval") or 0))
			continue
		if error == "expired_token":
			raise UploadError(Message(N_("the code has expired; start the sign-in again")))
		if error == "access_denied":
			raise UploadError(Message(N_("the sign-in was denied on GitHub")))
		if error == "device_flow_disabled":
			raise UploadError(Message(N_("the device flow is not enabled for the GitHub OAuth App")))
		if error:
			raise UploadError(Message(N_("GitHub refused the sign-in: %(reason)s"), reason=data.get('error_description') or error))
		raise UploadError(Message(N_("unexpected answer from GitHub (HTTP %(status)s)"), status=status))


def github_user(token, transport=urllib_transport, timeout=30):
	"""The login of a GitHub token (GET /user)."""
	s = normalize({"token": token, "timeout": timeout})
	return login(s, transport)


# --- local limit: one upload per receiver per day ---------------------------------------------------------------

# The upload state is {"box": <box ID>, "names": {receiver name: date of its last upload}}. The box ID is a hash of the
# MAC address and a random salt that stays on the box (box-salt next to the state file): it is never uploaded, and a
# copy of /etc/enigma2 on another box (a settings backup) gets another ID there, so that box does not take the names
# and the daily limit of this one. Without a state (the image was installed again) the transponder overlap with the
# repository decides once whether a name in the folder is of this box.
NET_DIR = "/sys/class/net"


def mac_address(net_dir=None):
	"""The MAC address of the first wired adapter (eth0 first), or '' when none can be read."""
	net_dir = net_dir or NET_DIR
	try:
		names = sorted(os.listdir(net_dir), key=lambda n: (n != "eth0", not n.startswith("eth"), n))
	except OSError:
		return ""
	for name in names:
		if name == "lo":
			continue
		try:
			with open(os.path.join(net_dir, name, "address"), encoding="ascii", errors="replace") as f:
				mac = f.read().strip().lower()
		except OSError:
			continue
		if re.fullmatch(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}", mac) and mac != "00:00:00:00:00:00":
			return mac
	return ""


def box_salt(folder):
	"""The random salt of this box (32 hex characters in <folder>/box-salt, made once, never uploaded)."""
	salt_file = os.path.join(folder or ".", "box-salt")
	try:
		with open(salt_file, encoding="ascii") as f:
			salt = f.read().strip()
	except OSError:
		salt = ""
	if not re.fullmatch(r"[0-9a-f]{32}", salt):
		salt = os.urandom(16).hex()
		os.makedirs(folder or ".", exist_ok=True)
		write_private(salt_file, salt + "\n")
	return salt


def box_id(state_file, mac=None):
	"""The local box ID (16 hex characters) for the upload state; the salt is made once and kept next to the state file."""
	salt = box_salt(os.path.dirname(state_file) or ".")
	mac = mac_address() if mac is None else mac
	return hashlib.sha256((salt + "|" + (mac or "no-mac")).encode()).hexdigest()[:16]


def load_upload_state(path):
	"""-> {"box": ID or None (no state yet), "names": {name: date}}"""
	try:
		with open(path, encoding="utf-8") as f:
			data = json.load(f)
	except (OSError, ValueError):
		data = {}
	if not isinstance(data, dict) or not isinstance(data.get("box"), str) or not isinstance(data.get("names"), dict):
		return {"box": None, "names": {}}
	return {"box": data["box"], "names": {str(k): str(v) for k, v in data["names"].items()}}


def names_of_this_box(state, this_box):
	"""-> (names this box uploaded as, whether there is no state yet). A state of another box (a copied settings backup)
	gives no names."""
	return dict(state["names"]) if state["box"] == this_box else {}, state["box"] is None


def uploaded_today(s, date, this_box=None):
	"""At most one upload per box per day, whatever name the receiver had: the state keeps the date per name, and a
	renamed receiver must not get a second upload on the same day."""
	if not s["state_file"]:
		return False
	names, _new = names_of_this_box(load_upload_state(s["state_file"]), this_box or box_id(s["state_file"]))
	return any(value == date for value in names.values())


def remember_upload(s, date, this_box=None):
	if not s["state_file"]:
		return
	this_box = this_box or box_id(s["state_file"])
	names, _new = names_of_this_box(load_upload_state(s["state_file"]), this_box)
	names[s["name"]] = date
	os.makedirs(os.path.dirname(s["state_file"]) or ".", exist_ok=True)
	write_atomic(s["state_file"], json.dumps({"box": this_box, "names": names}, sort_keys=True).encode())


# --- the job ----------------------------------------------------------------------------------------------------

def test_connection(s, transport=urllib_transport):
	"""Checks the settings without writing: token, upstream repository, and for mode pr the fork, for mode direct
	write access and the branch. -> (ok, [(True|False|None, text)]) (None = information, not a problem)."""
	lines = []
	problem = settings_problem(s)
	if problem:
		return False, [(False, Message(N_("settings not complete: %(problem)s"), problem.field, problem=problem))]
	try:
		user = login(s, transport)
		lines.append((True, Message(N_("token accepted (user %(user)s, written as contributor)"), user=user)))
	except UploadError as e:
		return False, lines + [(False, Message(N_("%(error)s (the user of the token is needed as contributor)"), "token", error=message_of(e)))]
	try:
		_, repo = api_call(s, transport, "GET", repo_path(upstream(s)))
	except UploadError as e:
		return False, lines + [(False, message_of(e))]
	repo = repo or {}
	default = repo.get('default_branch')
	s = with_pr_base(dict(s), transport, repo)  # a copy: the caller's settings keep an empty pr_base
	lines.append((True, Message(N_("upstream %(repo)s found (default branch %(branch)s)"), repo=upstream(s), branch=default)
		if default else Message(N_("upstream %(repo)s found (default branch unknown)"), repo=upstream(s))))
	try:
		if s["mode"] == "pr":
			owner = s["fork_owner"] or user
			full = f"{owner}/{s['repo']}"
			if owner.lower() == s["owner"].lower():
				return False, lines + [(False, Message(N_("the token belongs to the owner of %(repo)s: use mode direct"), "token", repo=upstream(s)))]
			status, fork = api_call(s, transport, "GET", repo_path(full), ok=(200, 404))
			if status == 404 and fine_grained(s):
				return False, lines + [(False, Message(N_("no fork %(fork)s (or the token has no access to it): %(advice)s"), "token", fork=full,
					advice=Message(FORK_FIRST_MESSAGE, upstream=upstream(s))))]
			if status == 404:
				lines.append((None, Message(N_("no fork %(fork)s yet; the first upload creates it"), fork=full)))
			elif not (fork or {}).get("fork"):
				return False, lines + [(False, Message(N_("%(fork)s exists but is not a fork of %(repo)s"), "fork_owner", fork=full, repo=upstream(s)))]
			elif ((fork or {}).get("permissions") or {}).get("push") is False:
				return False, lines + [(False, Message(N_("the token cannot write to the fork %(fork)s (it needs Contents read and write on it)"), "token", fork=full))]
			else:
				full = fork_name(fork, full)
				lines.append((True, Message(N_("fork %(fork)s found"), fork=full)))
				exists = branch_exists(s, transport, full, receiver_branch(s))
				lines.append((None, Message(N_("branch %(branch)s exists in the fork"), branch=receiver_branch(s)) if exists else
					Message(N_("branch %(branch)s does not exist yet in the fork"), branch=receiver_branch(s))))
			lines.append((None, Message(N_("uploads go to %(branch)s of the fork, with a pull request to %(repo)s %(base)s"),
				branch=receiver_branch(s), repo=upstream(s), base=s['pr_base'])))
			lines += sync_fork_lines(s, transport)
			if fine_grained(s):
				lines.append((None, Message(N_("fine-grained token: GitHub does not let it open the pull request in the upstream repository; "
					"after the first upload the result gives the link to open it once on GitHub, later uploads update it"))))
		else:
			perms = repo.get("permissions") or {}
			if perms.get("push") is False and perms.get("admin") is not True:
				return False, lines + [(False, Message(N_("the token can read %(repo)s but not write to it (mode direct is for the maintainer; use mode pr)"), "token", repo=upstream(s)))]
			lines.append((True, Message(N_("write access"))) if perms.get("push") else (None, Message(N_("write access could not be checked; the first upload will tell"))))
			exists = branch_exists(s, transport, upstream(s), s["branch"])
			lines.append((None, Message(N_("branch %(branch)s exists"), branch=s['branch']) if exists else
				Message(N_("branch %(branch)s does not exist yet; the first upload creates it from %(base)s"), branch=s['branch'],
					base=default or Message(N_("the default branch")))))
	except UploadError as e:
		return False, lines + [(False, message_of(e))]
	return all(ok is not False for ok, _ in lines), lines


def has_services(text):
	return any(line.startswith("s:") for line in (text or "").splitlines())


def prepare_upload(s, text, date=None, tool="cron", contributor="", channel_text=None, lcn_text="", tuners=None, signal=None,
		satellite=True, tuner="", si=()):
	"""What is uploaded from a lamedb/lamedb5 text (a scan result or the channel list of the box):
	the satellite t: lines; with s["services"] the services of those transponders; with the opt-in (shared_deliveries)
	the cable/terrestrial t: lines and their services. channel_text: the channel list the services come from when text
	has none (the transponder check writes only t: lines); lcn_text: the lcndb next to it.
	-> dict(content, description, message, count (satellite transponders), positions, transponders (all t: lines),
	services, groups, notes). signal: the signal values of the scan (read_signal), sent with format 2 when the dishes are
	set. satellite=False: without the satellite transponders and services (a box on which no tuner has a satellite,
	channel_list_problem: only its shared cable/terrestrial part is its own). tuner: the tuner of the whole scan
	(read_tuner). si: what the providers broadcast about the transponders of the scan (read_si)."""
	shared, notes = shared_deliveries(s, tuners)
	letters = ({"s"} if satellite else set()) | {DELIVERY_LETTERS[d] for d in shared}
	base = filter_lamedb(text, only_satellite=False, transponders_only=True)
	t_lines = [line for line in base.splitlines() if T5.match(line) and T5.match(line).group(4) in letters]
	source = text if has_services(text) else (channel_text or "")
	groups = {}
	while True:
		s_lines, l_lines, info = [], [], {"services": 0, "skipped": {}, "chosen": {}}
		lines = t_lines
		if s["services"] or shared:
			lines, s_lines, l_lines, info = with_services(t_lines, source, lcn_text, satellite=s["services"] and satellite, deliveries=shared)
		letter_of = {channel_key(line): T5.match(line).group(4) for line in lines}
		failed = None
		for delivery in shared:
			letter = DELIVERY_LETTERS[delivery]
			if not any(T5.match(line).group(4) == letter for line in lines):
				notes.append(f"{delivery}: no {delivery} transponders in {'the scan' if not has_services(text) else 'the channel list'}")
				failed = delivery
				break
			services = [sv for key, svs in info["chosen"].items() if letter_of.get(key) == letter for sv in svs]
			name, problem = group_name(s, delivery, services)
			if problem:
				notes.append(f"{delivery}: not sent, {problem}")
				failed = delivery
				break
			groups[delivery] = name
		if failed is None:
			break
		shared = [d for d in shared if d != failed]
		letters.discard(DELIVERY_LETTERS[failed])
		t_lines = [line for line in t_lines if T5.match(line).group(4) in letters]
		groups = {}
	for reason, n in sorted(info["skipped"].items()):
		notes.append(f"{n} service{'s' if n != 1 else ''} left out: {reason}")
	content = HEADER + "".join(x + "\n" for x in sorted(set(lines), key=sort_key)) + "".join(x + "\n" for x in s_lines + l_lines)
	problems = upload_problems(content)
	if problems:  # not expected: with_services leaves out what does not pass
		raise UploadError("the services do not pass the check of the repository: " + "; ".join(problems[:3]))
	count, tenths = positions_of(content)
	date = date or time.strftime("%Y-%m-%d")
	message = commit_message(s["name"], date, count, [format_position(p % 3600) for p in tenths], services=len(s_lines), groups=groups)
	dishes = upload_dishes(s, tenths)
	values = upload_signal(signal, content, dishes)
	texts = upload_si(si, content)

	def describe(entries):
		return description(s, tenths, date, tool, contributor, groups, dishes, entries, tuner, texts)
	return {"content": content, "description": describe(values), "message": message,
		"count": count, "positions": tenths, "transponders": len(set(lines)), "services": len(s_lines), "lcn": len(l_lines),
		"groups": groups, "notes": notes, "signal": values, "describe": describe}


def channel_list_for(file, text):
	"""(channel list text, lcndb text) the services come from: the file itself when it has services, else the box's
	lamedb5 (LAMEDB); the lcndb next to that file. Missing files give ''."""
	path = file if has_services(text) else LAMEDB
	def read(p):
		try:
			with open(p, encoding="utf-8", errors="replace") as f:
				return f.read()
		except OSError:
			return ""
	return (text if path == file else read(path)), read(os.path.join(os.path.dirname(path) or ".", LCNDB))


# --- receiver name ----------------------------------------------------------------------------------------------
# The default receiver name is the box model (vusolo4k, gbquad4k, ...): no room or personal name ends up in a public
# repository unless the user types one.
BOXINFO_FILES = ("/usr/lib/enigma.info", "/etc/enigma.info")
BOXINFO_KEYS = ("machinebuild", "model")
PROC_MODEL_FILES = ("/proc/stb/info/vumodel", "/proc/stb/info/boxtype", "/proc/stb/info/model")


def sanitize_name(text):
	"""text -> a receiver name of 2-32 characters a-z, 0-9 and '-' (or '' when nothing usable is left)."""
	name = re.sub(r"[^a-z0-9-]+", "-", str(text or "").strip().lower())
	name = re.sub(r"-{2,}", "-", name).strip("-")[:32].rstrip("-")
	return name if NAME.fullmatch(name) else ""


def box_model(info_files=BOXINFO_FILES, proc_files=PROC_MODEL_FILES):
	"""The model of this box from enigma.info (machinebuild, else model), else /proc/stb/info, as a receiver name;
	"receiver" when nothing is found."""
	for path in info_files:
		try:
			with open(path, encoding="utf-8", errors="replace") as f:
				values = dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)
		except OSError:
			continue
		for key in BOXINFO_KEYS:
			name = sanitize_name(values.get(key, "").strip().strip("'\""))
			if name:
				return name
	for path in proc_files:
		try:
			with open(path, encoding="utf-8", errors="replace") as f:
				name = sanitize_name(f.read())
		except OSError:
			continue
		if name:
			return name
	return "receiver"


def with_default_name(s, model=None):
	"""Settings with the box model as receiver name when none is set; name_is_default tells it was filled in."""
	if s.get("name"):
		return s
	return dict(s, name=model or box_model(), name_is_default=True)


NAME_OVERLAP = 0.8  # transponders in common with an existing receiver file of the account: it is this box


def transponder_overlap(a_text, b_text):
	"""Share of the transponders two receiver files have in common (by position, polarisation and frequency within
	1 MHz), relative to the smaller one; 0.0 when one has none."""
	def keys(text):
		out = set()
		for line in (text or "").splitlines():
			v = _values_or_none(line) if T5.match(line) else None
			if v:
				out.add((v["pos"], v["pol"], round(v["freq"] / 1000)))
		return out
	a, b = keys(a_text), keys(b_text)
	if not a or not b:
		return 0.0
	near = sum(1 for (pos, pol, mhz) in a if any((pos, pol, mhz + d) in b for d in (-1, 0, 1)))
	return near / min(len(a), len(b))


def unique_default_name(name, taken, known, mine=lambda candidate: False):
	"""name, or name-2, name-3, ... when the account already has a receiver of that name that is not this box.
	taken: names in the account's folder; known: names in this box's upload state. An existing name is this box's when
	(a) the upload state knows it, (b) the upload state knows a name that is no longer in the folder (a maintainer
	renamed this box's files, e.g. a room name to the model name) and it is the model name itself, or (c) mine(name)
	says so (its transponders overlap the new scan)."""
	renamed = bool(known) and not (set(known) & set(taken))
	for n in range(1, 100):
		candidate = name if n == 1 else (name[:32 - len(str(n)) - 1] + "-" + str(n))
		if candidate not in taken or candidate in known:
			return candidate
		if (n == 1 and renamed) or mine(candidate):
			return candidate
	raise UploadError(f"no free receiver name for {name} in your folder")


def remember_name(conf, name):
	"""Saves a receiver name that was filled in automatically, so the next upload uses the same one."""
	if not conf or not os.path.exists(conf):
		return
	upload, sections = load_config(conf)
	if not upload.get("name"):
		save_config(conf, dict(upload, name=name), sections)


def pull_request_step(s, transport, owner, branch, plan, prepared, count, tenths, folder, tool, out):
	"""Mode pr, after the files are in the fork branch: the open pull request is updated by the push; without one it
	is opened. A token that may not open it (403) gives the link to open it once on github.com; a rate limit is a
	TemporaryError (the next run opens it). -> plan"""
	pr = open_pull_request(s, transport, owner, branch)
	if pr:
		plan["pr_url"], plan["pr_created"] = pr.get("html_url", ""), False
	else:
		body = (f"Transponders received by {s['name']}" + (f" ({s['region']}" + (f", {s['dish']}" if s["dish"] else "") + ")" if s["region"] else "")
			+ f": {count} transponders" + (f" and {prepared['services']} services" if prepared["services"] else "")
			+ f" on {', '.join(format_position(p % 3600) for p in tenths)}"
			+ "".join(f"; {d} ({s['region']}, {prepared['groups'][d]}, shared by explicit opt-in)" for d in sorted(prepared["groups"])) + ".\n\n"
			+ f"Written by channel-lists-update {VERSION} ({tool}); only {folder}/{s['name']}.lamedb5 and .json are changed.")
		try:
			pr = create_pull_request(s, transport, owner, branch, f"Receiver {s['name']}: transponders"
				+ (" and services" if prepared["services"] else ""), body)
		except UploadError as e:
			# A fine-grained token limited to the fork may not open a pull request in the upstream repository
			# (403). The files are in the branch of the fork: the person opens the pull request once on github.com.
			if e.status != 403 or isinstance(e, TemporaryError):  # the rate limit is not a missing permission
				raise
			plan["pr_open_url"], plan["pr_created"] = pull_request_link(s, owner, branch), False
			out(f"the token may not open the pull request in {upstream(s)} ({e}); open it once on GitHub: {plan['pr_open_url']}")
		else:
			plan["pr_url"], plan["pr_created"] = pr.get("html_url", ""), True
	return plan


def remember_tuners(positions, state_path=None, now=None):
	"""The orbital positions set for the satellite tuners (the plugin asks enigma2) in state.json, for the command
	line, which can not ask enigma2. Written only when they changed (no flash write at every check)."""
	state_path = state_path or SAT_STATE
	positions = sorted({int(p) for p in positions})
	old = load_json(state_path).get("tuners")
	if isinstance(old, dict) and old.get("positions") == positions:
		return
	stamp = int(now if now is not None else time.time())
	update_json(state_path, lambda state: state.__setitem__("tuners", {"positions": positions, "time": stamp}))


def channel_list_problem(file, state):
	"""Why file must not be uploaded, or "". The box's channel list (lamedb5) of a box on which no tuner has a
	satellite set was not scanned on that box (copied from another box or a settings package): it would add foreign
	transponders with today's date as the scan date. The plugin's own scan file is always allowed (its scan made it);
	while the tuners are unknown (the plugin has not saved them yet) the channel list is allowed as before."""
	if os.path.abspath(file) == os.path.abspath(SCAN_OUTPUT):
		return ""
	tuners = (state or {}).get("tuners")
	if isinstance(tuners, dict) and not tuners.get("positions"):
		return (f"no tuner of this box has a satellite set, so the channel list {file} was not scanned on this box (copied "
			"from another box or a settings package?): nothing uploaded. Set up the tuners in Menu > Setup > Service "
			"searching > Tuner configuration and scan first")
	return ""


def run(s, file, dry_run=False, transport=urllib_transport, out=print, date=None, tool="cron", sleep=time.sleep, conf=None,
		channels=None, tuners=None):
	"""Contributes the transponders of file and the description with the settings s (mode pr or direct).
	Nothing is written when nothing really changed. -> result dict (or the plan with dry_run). Raises UploadError.
	Without a receiver name the box model is used (made unique in the account's folder) and saved to conf.
	channels: (channel list text, lcndb text) for the services, default channel_list_for(file); tuners: the delivery
	systems of the tuners, default tuner_deliveries()."""
	s = with_default_name(s)
	problem = settings_problem(s)
	if problem and not (dry_run and problem.startswith("the access token is missing")):
		raise UploadError(Message(N_("settings not complete: %(problem)s"), problem.field, problem=problem))
	try:
		with open(file, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except OSError as e:
		raise UploadError(f"cannot read {file}: {e.strerror or e}")
	# Also with dry_run (it shows the refusal): a box without satellites on its tuners sends at most the cable and
	# terrestrial part it shares (opt-in, a tuner for it); without such a part nothing.
	satellite = True
	problem = channel_list_problem(file, load_json(SAT_STATE))
	if problem:
		if not shared_deliveries(s, tuners)[0]:
			raise UploadError(problem)
		satellite = False
		out("note: no tuner of this box has a satellite set: only the cable/terrestrial part of the channel list is sent")
	date = date or time.strftime("%Y-%m-%d")
	this_box = box_id(s["state_file"]) if s["state_file"] and not dry_run else ""
	known, no_state = names_of_this_box(load_upload_state(s["state_file"]), this_box) if this_box else ({}, True)
	# The contributor in the description is the user of the token (the pull request check compares it with the author).
	user, user_id = ("(the user of the token)", None) if dry_run else account(s, transport)
	if not dry_run:  # also mode direct: the minimum version is read from the project's base branch
		s = with_pr_base(s, transport)
	identity = noreply_identity(user, user_id)
	if s.get("name_is_default") and not dry_run:
		folder_entries = listing(s, transport, upstream(s), s["pr_base"] if s["mode"] == "pr" else s["branch"], f"{FOLDER}/{user}")
		taken = {p.rpartition("/")[2][:-5] for p in folder_entries if p.endswith(".json")}
		main_repo = upstream(s)
		main_branch = s["pr_base"] if s["mode"] == "pr" else s["branch"]

		def mine(candidate):
			if not no_state:  # the state knows the names of this box; the overlap is only for a box without one
				return False
			try:
				old = read_file(s, transport, main_repo, main_branch, f"{FOLDER}/{user}/{candidate}.lamedb5")
			except UploadError:
				return False
			return old is not None and transponder_overlap(old.decode("utf-8", "replace"), text) >= NAME_OVERLAP

		chosen = unique_default_name(s["name"], taken, set(known), mine)
		if chosen != s["name"]:
			out(f"the receiver name {s['name']} is already used in your folder by another box; using {chosen}")
		s = dict(s, name=chosen)
		remember_name(conf, chosen)
	if s["services"] or s["share_cable"] or s["share_terrestrial"]:
		channel_text, lcn_text = channel_list_for(file, text) if channels is None else channels
	else:
		channel_text, lcn_text = "", ""
	prepared = prepare_upload(s, text, date, tool, user, channel_text, lcn_text, tuners, read_signal(file, text), satellite, read_tuner(file, text), read_si(file, text))
	content, desc, message, count, tenths = (prepared[k] for k in ("content", "description", "message", "count", "positions"))
	for note in prepared["notes"]:
		out(note)
	if not prepared["transponders"]:
		raise UploadError(f"{file} has no satellite transponders, nothing to upload")
	contributor = None if dry_run else user
	target, desc_target = upload_path(s, "lamedb5", contributor), upload_path(s, "json", contributor)
	folder = target.rpartition("/")[0]
	plan = {"file": file, "path": target, "description": desc_target, "mode": s["mode"], "message": message,
		"count": count, "positions": tenths, "uploaded": [], "unchanged": False, "pr_url": "", "commit_url": "",
		"services": prepared["services"], "transponders": prepared["transponders"], "groups": prepared["groups"]}
	if dry_run:
		where = f"{receiver_branch(s)} of your fork, pull request to {upstream(s)} {s['pr_base'] or '(its default branch)'}" if s["mode"] == "pr" else f"{upstream(s)} branch {s['branch']}"
		size = len(content.encode())
		out(f"would upload {size} bytes from {file} ({count} transponders"
			+ (f", {prepared['transponders'] - count} cable/terrestrial transponders" if prepared["transponders"] != count else "")
			+ (f", {prepared['services']} services" if prepared["services"] else ", no services")
			+ (f", {prepared['lcn']} channel numbers" if prepared["lcn"] else "")
			+ f") to {target} in {where} ({api_base(s)})")
		if size > MAX_SIZE:
			out(f"too large: more than the limit of {MAX_SIZE // 1024} KB")
		out(f"and the description {desc_target}: {desc.decode('utf-8').strip()}")
		out(f"commit message: {message}")
		if s["mode"] == "pr":
			out("fork: brought up to date with upstream before a new branch (sync_fork on; needs the workflow permission)"
				if s["sync_fork"] else "fork: left alone (sync_fork off); when it is behind, you are asked to press Sync fork on github.com")
		out(f"token: {masked(s)['token']}")
		return dict(plan, dry_run=True, size=len(content.encode()))

	# Where to write and what to compare with.
	out("checking the repository")
	follow_move(s, transport, out)
	check_minimum_version(s, transport, out)
	if s["mode"] == "pr":
		owner = s["fork_owner"] or user
		full, fork_default = ensure_fork(s, transport, owner, out, sleep)
		branch = receiver_branch(s)
		exists = branch_exists(s, transport, full, branch)
		# An existing branch that would give a pull request with a merge conflict is made again (below, only when
		# something is written); until then it counts as new.
		upstream_entries = listing(s, transport, upstream(s), s["pr_base"], folder) if exists else {}
		stale = stale_branch(s, transport, owner, branch, upstream_entries, (target, desc_target), sleep) if exists else ""
		exists = exists and not stale
		# A new branch starts at upstream's base branch and is compared with it; an existing branch is compared
		# with itself.
		ref_repo, ref_branch = (full, branch) if exists else (upstream(s), s["pr_base"])
		base = None if exists else fork_default
	else:
		full, branch = upstream(s), s["branch"]
		exists = branch_exists(s, transport, full, branch)
		base = None
		if not exists:
			_, repo = api_call(s, transport, "GET", repo_path(full))
			base = (repo or {}).get("default_branch")
			if not base:
				raise UploadError(f"{full} has no default branch to create {branch} from")
		ref_repo, ref_branch = full, branch if exists else base
	ref_entries = listing(s, transport, ref_repo, ref_branch, folder)
	old = read_file(s, transport, ref_repo, ref_branch, target) if existing_sha(ref_entries, target) else None
	old_text = old.decode("utf-8", "replace") if old is not None else None
	# The signal entries follow the frequencies of the normalized lines (one mapping for both).
	normalized, desc = normalize_upload(prepared, old_text)
	if len(normalized) > MAX_SIZE:
		raise UploadError(f"the transponder file has {len(normalized) // 1024} KB, more than the limit of {MAX_SIZE // 1024} KB; upload fewer positions"
			+ (" or switch off sending the services" if prepared["services"] else ""))
	unchanged = old is not None and normalized == old
	old_desc = read_file(s, transport, ref_repo, ref_branch, desc_target) if existing_sha(ref_entries, desc_target) else None
	desc_unchanged = old_desc is not None and (old_desc == desc or (unchanged and same_description(old_desc, desc) and not needs_refresh(old_desc, desc)))
	added, removed = changes(old_text, normalized.decode("utf-8"))
	plan.update(added=len(added), removed=len(removed), size=len(normalized), branch=branch, repo=full)
	# account.json is written last: when only that failed in an earlier run, this run still has to write it
	account_target = f"{folder}/{ACCOUNT_FILE}"
	account_failed = exists and user_id and not existing_sha(ref_entries, account_target) and not uploaded_today(s, date, this_box or None)
	if unchanged and desc_unchanged and not account_failed:
		# The files are in the fork branch, but opening the pull request failed in an earlier run (a timeout,
		# a rate limit): open it now, without a new upload, when upstream does not have these files yet
		if (s["mode"] == "pr" and exists and any(existing_sha(upstream_entries, p) != existing_sha(ref_entries, p) for p in (target, desc_target))
				and not open_pull_request(s, transport, owner, branch)):
			refused = refused_pull_request(s, transport, owner, branch, head_sha(s, transport, full, branch))
			if refused:
				plan["pr_closed"] = refused.get("html_url", "")
				out(f"the pull request with these files was closed without merging, so it is not opened again: {plan['pr_closed']}")
				return dict(plan, unchanged=True)
			out(f"the branch {branch} of {full} has these files, but no pull request is open: opening it")
			return pull_request_step(s, transport, owner, branch, plan, prepared, count, tenths, folder, tool, out)
		return dict(plan, unchanged=True)
	if uploaded_today(s, date, this_box or None):
		raise UploadError(f"{s['name']} was already uploaded today ({date}); at most one upload per receiver per day")

	# The branch that is written can differ from the reference: a new fork branch is made at upstream's head (so it
	# equals the reference, unless the fork had to be synchronised first), and an existing branch can be behind. So both files are compared with the branch itself, and every file that is missing there or
	# differs is written: the pull request then always holds both files of the receiver.
	if exists:
		entries = ref_entries if (ref_repo, ref_branch) == (full, branch) else listing(s, transport, full, branch, folder)
	elif s["mode"] == "pr":
		# sync_fork on: the fork is brought up to date before every new branch. When GitHub refuses, the branch still
		# starts at upstream's head; only a branch that must be made again keeps its pull request then (a new branch
		# could start at the old fork main). Off: the fork is left alone.
		synced = None
		if s["sync_fork"]:
			synced = sync_fork(s, transport, full, base, out)
			if synced[0] is False:
				if stale:
					raise sync_fork_message(s, full, synced[1])
				out(f"could not bring your fork {full} up to date ({synced[1]})"
					+ (f"; the token needs the workflow permission ({SYNC_FORK_SCOPE_HINT})" if workflow_refusal(synced[1]) else ""))
		if stale:
			out(f"the branch {branch} of {full} is made again from {upstream(s)} {s['pr_base']}: {stale}")
			delete_branch(s, transport, full, branch, out)
		source, sync_problem = create_fork_branch(s, transport, full, branch, base, out, synced)
		entries = listing(s, transport, full, branch, folder)
		# A branch that had to start at the fork's own (old) default branch conflicts with upstream as soon as upstream
		# has another version of a file that is written (the fork misses that commit): no pull request then.
		if source != f"{upstream(s)} {s['pr_base']}":
			conflicts = [p for p in (target, desc_target) if existing_sha(ref_entries, p) and existing_sha(entries, p) != existing_sha(ref_entries, p)]
			if conflicts:
				delete_branch(s, transport, full, branch, out)
				raise sync_fork_message(s, full,
					(sync_problem + "; " if sync_problem else "") + f"the branch could only start at {source}, which misses the current {conflicts[0].rpartition('/')[2]}")
	else:
		entries = ref_entries if (ref_repo, ref_branch) == (full, base) else listing(s, transport, full, base, folder)
		create_branch(s, transport, full, branch, base, out)
	target_sha, desc_sha = existing_sha(entries, target), existing_sha(entries, desc_target)
	write_target = target_sha != blob_sha(normalized)
	write_desc = desc_sha != blob_sha(desc) and not (desc_unchanged and desc_sha)
	if write_target:
		plan["commit_url"] = put_file(s, transport, full, branch, target, normalized, message, target_sha, out, identity)
		plan["uploaded"].append(target)
	if write_desc:
		put_file(s, transport, full, branch, desc_target, desc, f"Receiver {s['name']} {date}: description", desc_sha, out,
			identity)
		plan["uploaded"].append(desc_target)
	# The first upload of an account also writes account.json with the numeric GitHub id of the user (GET /user);
	# a folder that has it already (in this branch) is left alone. Without the id (a token that cannot read /user)
	# nothing is guessed: the pull request check then says what is missing.
	if account_target not in (target, desc_target) and not existing_sha(entries, account_target):
		if user_id:
			put_file(s, transport, full, branch, account_target, account_json(user, user_id),
				f"Account {user}: GitHub account id", None, out, identity)
			plan["account"] = account_target
		else:
			out(f"{account_target} is missing and the GitHub account id could not be read (the token cannot read its user)")
	remember_upload(s, date, this_box or None)
	if s["mode"] == "pr":
		pull_request_step(s, transport, owner, branch, plan, prepared, count, tenths, folder, tool, out)
	return plan



# --- satellites.xml from the results branch ---------------------------------------------------------------------
#
# Optional: the box takes the satellites.xml the community repository builds (branch "results") instead of the one of
# its image. enigma2 reads /etc/enigma2/satellites.xml when it exists and otherwise the image's
# /etc/tuxbox/satellites.xml (package tuxbox-common). The downloaded file is installed as /etc/enigma2/satellites.xml,
# so the image's file is never changed and an image update does not undo it; removing ours brings the image's back.
# Before a file is replaced it is checked and the current one is kept as satellites.xml.previous. The file is written
# next to the target and moved into place (atomic). enigma2 only reads it when the GUI starts; the plugin restarts the
# GUI in standby, the command line tool leaves that to the next restart.

SATELLITES = "/etc/enigma2/satellites.xml"
SAT_IMAGE = "/etc/tuxbox/satellites.xml"  # the image's file: never written
SAT_WORKDIR = "/etc/enigma2/channellistsupdate"
SAT_STATE = SAT_WORKDIR + "/state.json"
SCAN_OUTPUT = SAT_WORKDIR + "/scan.lamedb5"  # the transponders of the plugin's last scan (scanlogic: SCAN_FILE)
SAT_SOURCE = "results:formats/enigma2/satellites.xml"  # branch:path in the upstream repository (formats/enigma2/)
SAT_MAX_BYTES = 2 * 1024 * 1024
SAT_MIN_SATELLITES = 50
SAT_PREVIOUS = "satellites.xml.previous"
OWN = ".own"  # added to the name of a list: the first own file of the user that was there, never overwritten
OWN_LATER = ".own-later"  # the last one that the user put there after that
SAT_OWN = "satellites.xml" + OWN
SAT_RESTORE = ("previous", "image", "own")
MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
	"september", "october", "november", "december"), 1)}


def satellites_source(text):
	"""'branch:path' (default results:formats/enigma2/satellites.xml) -> (branch, path). Refuses anything odd."""
	branch, _, path = (text or SAT_SOURCE).strip().partition(":")
	branch, path = branch.strip() or "results", path.strip() or SAT_SOURCE.partition(":")[2]
	if not re.fullmatch(r"[A-Za-z0-9._/-]{1,100}", branch) or not re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", path) \
			or ".." in branch + path or path.startswith("/"):
		raise UploadError(f"invalid satellites.xml source {text!r}: use branch:path, for example {SAT_SOURCE}")
	return branch, path


def download_satellites(s, transport=urllib_transport, source=None):
	"""The satellites.xml of the results branch of the upstream repository (bytes). A token is sent only when one is
	set; a public repository needs none. Raises UploadError."""
	branch, path = satellites_source(source)
	return download_file(s, transport, branch, path, SAT_MAX_BYTES)


RAW_HOST = "https://raw.githubusercontent.com"  # files of a public repository: no token, not the API rate limit


class TemporaryError(UploadError):
	"""A failure that may be gone in a while (network, GitHub's rate limit, a server error): worth another try."""


class NoAnswer(TemporaryError):
	"""The server could not be reached or did not answer in time: the run does not ask it again for the next file."""


def rate_limit_text(status, headers, detail="", now=None, signed_in=False):
	"""The message for a refused request when GitHub's rate limit is the reason (403/429 with x-ratelimit-remaining 0
	or retry-after, or a text that says so: detail), else ''. signed_in: the request had a token."""
	if status not in (403, 429):
		return ""
	headers = {k.lower(): v for k, v in (headers or {}).items()}
	wait = None
	try:
		if headers.get("retry-after"):
			wait = int(float(headers["retry-after"]))
		elif str(headers.get("x-ratelimit-remaining", "")).strip() == "0" and headers.get("x-ratelimit-reset"):
			wait = int(float(headers["x-ratelimit-reset"]) - (time.time() if now is None else now))
	except ValueError:
		wait = None
	if wait is None and not (status == 429 or str(headers.get("x-ratelimit-remaining", "")).strip() == "0" or "rate limit" in detail.lower()):
		return ""
	when = " in about %d minutes" % max(1, (wait + 59) // 60) if wait is not None and wait > 0 else " later"
	if signed_in:
		return f"GitHub's rate limit was reached ({status}): too many requests with this account; it is tried again{when}"
	return (f"GitHub's rate limit was reached ({status}): too many requests from this internet connection (without an "
		f"account at most 60 per hour, shared by every device behind the same address); it is tried again{when}")


CLOCK_MIN = 1735689600  # 2025-01-01, as scanlogic.CLOCK_MIN


def clock_text(now=None):
	"""The message for a receiver whose clock is clearly wrong (before 2025), '' when it looks right. Certificates
	are checked against the clock, so every https connection fails then."""
	now = time.time() if now is None else now
	if now >= CLOCK_MIN:
		return ""
	return ("the clock of the receiver is wrong (%s): set the time (time server/NTP in the image's time settings, "
		"or a network that gives the time); secure connections fail until then" % time.strftime("%Y-%m-%d", time.gmtime(now)))


def network_error(host, e, s):
	"""The UploadError for a failed connection: a wrong clock (certificates fail) is named as such."""
	text = scrub(str(e) or type(e).__name__, s)
	if "CERTIFICATE_VERIFY_FAILED" in text or "certificate" in text.lower():
		clock = clock_text()
		if clock:
			return UploadError(clock)
	return NoAnswer(Message(N_("could not reach %(host)s: %(error)s"), host=host, error=text))


def _request(s, transport, method, url, headers, body=None):
	"""-> (status, body, response headers) of a request; network errors raise TemporaryError."""
	got = {}
	try:
		if getattr(transport, "gives_headers", False):
			status, raw = transport(method, url, headers, body, s["timeout"], response_headers=got)
		else:
			status, raw = transport(method, url, headers, body, s["timeout"])
	except UploadError:
		raise
	except Exception as e:
		raise network_error("https://" + urllib.parse.urlsplit(url).netloc, e, s)
	return status, raw, got


def download_file(s, transport, branch, path, limit):
	"""A file of a branch of the upstream repository (bytes). First from raw.githubusercontent.com without a token: a
	public repository needs none, and the token of a contributor is not sent with every download. Only when that gives
	404 (a private repository) and a token is set, the contents API is asked with the token. Raises UploadError
	(TemporaryError for the network, GitHub's rate limit and server errors)."""
	full = upstream(s)
	name = posixpath.basename(path)
	plain = {"User-Agent": f"channel-lists-update/{VERSION}"}
	url = RAW_HOST + "/" + encode_path(full) + "/refs/heads/" + encode_path(branch) + "/" + encode_path(path)
	status, raw, got = _request(s, transport, "GET", url, plain)
	if status == 404 and s.get("token") and not token_invalid(s):
		headers = dict(plain, Authorization=f"Bearer {s['token']}", Accept="application/vnd.github.raw")
		headers["X-GitHub-Api-Version"] = "2022-11-28"
		url = api_base(s) + repo_path(full, "/contents/" + encode_path(path) + "?ref=" + quote(branch))
		status, raw, got = _request(s, transport, "GET", url, headers)
	if status != 200:
		limited = rate_limit_text(status, got)
		if limited:
			raise TemporaryError(f"{name}: {limited}", status)
		if status >= 500:
			raise TemporaryError(f"{name}: GitHub answered {status} (a server error); it is tried again later", status)
		if status == 404:
			raise UploadError(f"{name}: not found (404): check the repository {full} and the source, and that it is public"
				+ (" or that the token can read it" if s.get("token") else " (without a token only a public repository can be read)"), status)
		raise UploadError(f"{name}: " + error_text(s, status, "", full).replace("write access", "read access"), status)
	if len(raw) > limit:
		raise UploadError(f"{name} is {len(raw) // 1024} KB, more than {limit // 1024} KB")
	return raw


SAT_CHANGES = SAT_WORKDIR + "/changes.json"  # what changed in the installed satellites.xml ("what's new")
CHANGES_MAX_BYTES = 256 * 1024
# What changed: metadata/<type>-changes.json of the repository, the folder metadata/ at the top of the branch, while
# the lists are in formats/enigma2/ (the layout of the results branch, dvbgen/layout.py of the repository).
REPO_CHANGES = {kind: kind + "-changes.json" for kind in ("satellites", "cables", "terrestrial", "atsc")}
LISTS_FOLDER = "formats/enigma2"
CHANGES_FOLDER = "metadata"


def changes_path(path, kind):
	"""The changes file of kind for a list at path: 'formats/enigma2/satellites.xml' -> 'metadata/satellites-changes.json';
	a list elsewhere (a source of its own): metadata/ next to it."""
	folder = posixpath.dirname(path)
	if folder == LISTS_FOLDER or folder.endswith("/" + LISTS_FOLDER):
		folder = folder[:-len(LISTS_FOLDER)].rstrip("/")
	return posixpath.join(folder, CHANGES_FOLDER, REPO_CHANGES[kind])


def download_changes(s, transport, branch, path, kind):
	"""The changes file of kind for the list at path in the repository (parsed dict), or None. Never raises."""
	try:
		raw = download_file(s, transport, branch, changes_path(path, kind), CHANGES_MAX_BYTES)
		parsed = json.loads(raw.decode("utf-8"))
	except (UploadError, ValueError, UnicodeDecodeError):
		return None
	return this_run(parsed) if isinstance(parsed, dict) else None


def this_run(data):
	"""What changed in the run that wrote the file just installed. The results branch keeps the last run that changed
	something: a run without changes keeps that file and only sets "checked" (the run that compared last). When
	"checked" is not "generated", the installed file changed nothing: the same as a file of that run without changes
	(no counts, no lines, generated = checked), so "what's new" does not show a change of before again."""
	checked = data.get("checked")
	if not isinstance(checked, str) or checked == data.get("generated"):
		return data
	out = dict(data, generated=checked, summary="No changes.")
	if isinstance(data.get("counts"), dict):
		out["counts"] = {k: 0 for k in data["counts"]}
	for k in ("satellites", "networks"):
		if k in data:
			out[k] = []
	if "not_listed" in data:
		out["not_listed"] = 0
	return out


def save_changes(s, transport, source, result, path=SAT_CHANGES, positions=None):
	"""After an installation: metadata/satellites-changes.json of the repository (what
	changed since the previous version), or, when the box had no satellites.xml of this project yet, a note that it replaces the image's file.
	positions: only the satellites of these positions (a list of the chosen positions). A missing or unusable
	satellites-changes.json removes the saved one. Never raises. -> the saved data or None."""
	data = None
	if result.get("first"):
		# the numbers let the plugin show the line in the language of the box; the summary is for the command line
		data = {"generated": result.get("created", ""), "satellites": [], "replaces_image": True,
			"total_satellites": result["satellites"], "total_transponders": result["transponders"],
			"summary": f"replaces your image's satellites.xml ({result['satellites']} satellites, {result['transponders']} transponders)"}
	else:
		branch, sat_path = satellites_source(source)
		data = download_changes(s, transport, branch, sat_path, "satellites")
		if data is not None and positions is not None:
			data = changes_of_positions(data, positions)
	try:
		if data is None:
			if os.path.exists(path):
				os.remove(path)
		else:
			os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
			write_atomic(path, json.dumps(data).encode("utf-8"))
	except OSError:
		return None
	return data


def changes_of_positions(data, positions):
	"""The changes of a satellites-changes.json for the chosen positions only; None when none of them changed."""
	keep = [x for x in data.get("satellites") or [] if isinstance(x, dict) and x.get("position") in set(positions)]
	if not keep:
		return None
	names = [str(x.get("name", ""))[:60] for x in keep]
	summary = "%d of your satellites changed: %s" % (len(keep), ", ".join(names[:3]) + (", ..." if len(names) > 3 else ""))
	return dict(data, satellites=keep, summary=summary, not_listed=0, counts={})


def created_on(data):
	"""The date of the 'File created on ...' comment (date or None): "Friday, 27th of October 2026 20:01:21",
	"27 October 2026" or "2026-12-11T08:33:33"."""
	head = data[:4096]
	m = re.search(rb"File created on\s+(?:[A-Za-z]+,?\s+)?(\d{1,2})(?:st|nd|rd|th)?(?:\s+of)?\s+([A-Za-z]+),?\s+(\d{4})", head)
	try:
		if m and m.group(2).decode().lower() in MONTHS:
			return datetime.date(int(m.group(3)), MONTHS[m.group(2).decode().lower()], int(m.group(1)))
		m = re.search(rb"File created on\s+(\d{4})-(\d{2})-(\d{2})", head)
		if m:
			return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
	except ValueError:
		pass
	return None


_CREATED_LINE = re.compile(rb"[^\n]*File created on[^\n]*(?:\n|$)")  # NOSONAR - polynomial at worst; one short line or text of the box itself
CREATED_HEAD = 4096  # the time stamp of the results is in the comment at the top


def _without_created(data):
	"""data without the first "File created on ..." line of its head (the time stamp of the results)."""
	m = _CREATED_LINE.search(data, 0, CREATED_HEAD)
	return data if m is None else data[:m.start()] + data[m.end():]


def same_list(a, b):
	"""a and b (bytes of satellites.xml, cables.xml or terrestrial.xml) are the same list: byte for byte, or apart
	from the "File created on" line in their head. A list that was only written again at another moment is "unchanged":
	installing it would overwrite <file>.previous with the same content and lose the list of before the last change."""
	if a is None or b is None:
		return False
	return a == b or _without_created(a) == _without_created(b)


SAT_BANDS = ((2500000, 4900000), (10000000, 14500000), (17300000, 31000000))  # kHz: S/C (with extended C), Ku (from the 10.4 GHz amateur band), Ka
# Allowed values of the transponder attributes. Wide enough for the real files (oe-alliance and OpenPLi have symbol
# rates down to 80 kS/s, extended C band up to 4.8 GHz and Ka band up to 21.6 GHz).
SAT_RANGES = {"symbol_rate": (50000, 100000000), "polarization": (0, 3), "fec_inner": (0, 15), "system": (0, 1),
	"modulation": (0, 5), "is_id": (-1, 255), "pls_code": (0, 262143), "pls_mode": (0, 3), "t2mi_plp_id": (-1, 255),
	"t2mi_pid": (0, 8191)}
SAT_MAX_LOST_POSITIONS = 0.10  # more of the current positions missing in the download: refused
SAT_MAX_DROP = 0.25  # the number of transponders falls by more than this: refused
SAT_MAX_GROWTH = 2.0  # the number of transponders more than doubles: refused


_XML_ENCODING = re.compile(r"""<\?xml[^>]*?\sencoding\s*=\s*["']([^"']*)["']""")
_XML_ENCODING_BYTES = re.compile(_XML_ENCODING.pattern.encode("ascii"))


def _has_doctype_text(text):
	low = text.lower()
	return "<!doctype" in low or "<!entity" in low


def _refuse_declaration(*args):
	raise UploadError("a DOCTYPE or entity declaration")


def parse_xml(data, name):
	"""-> the root element of an XML file from the network (satellites.xml, cables.xml, terrestrial.xml), read strictly
	as UTF-8: no byte order mark, no declared encoding other than UTF-8, no DOCTYPE or entities anywhere. A search on the
	raw bytes would not see a DOCTYPE in UTF-16 or UTF-32, and enigma2 (libxml2) would read such a file as declared.
	The parser refuses DOCTYPE and entity declarations itself as well. Raises UploadError."""
	if b"\0" in data:  # UTF-16 without a byte order mark is valid UTF-8 with NULs, and expat finds out by itself what it is
		raise UploadError(f"{name} is not UTF-8 text (it has NUL bytes)")
	try:
		text = data.decode("utf-8")
	except UnicodeDecodeError:
		raise UploadError(f"{name} is not UTF-8 text")
	if text.startswith("\ufeff"):
		raise UploadError(f"{name} starts with a byte order mark; only plain UTF-8 is accepted")
	m = _XML_ENCODING.match(text)
	if m and m.group(1).strip().lower() != "utf-8":
		raise UploadError(f"{name} declares the encoding {m.group(1)[:20]!r}; only UTF-8 is accepted")
	if _has_doctype_text(text):
		raise UploadError(f"{name} must not contain a DOCTYPE or entities")
	check = expat.ParserCreate("UTF-8")  # the encoding given here wins over the declaration
	check.StartDoctypeDeclHandler = check.EntityDeclHandler = _refuse_declaration
	try:
		check.Parse(data, True)
	except UploadError:
		raise UploadError(f"{name} must not contain a DOCTYPE or entities")
	except expat.ExpatError as e:
		raise UploadError(f"{name} is not well-formed XML: {e}")
	try:
		return ElementTree.fromstring(data)
	except ElementTree.ParseError as e:
		raise UploadError(f"{name} is not well-formed XML: {e}")


def parse_box_xml(data, name):
	"""parse_xml for a list that is on the box (of the image, or the user's own): in the encoding it declares, as enigma2
	(libxml2) reads it; the cables.xml of OpenATV declares iso-8859-1. Without a declaration: UTF-8. The text is checked
	after the conversion, so a DOCTYPE does not hide behind the encoding. A file above MERGED_MAX_BYTES, the limit of
	putting a list back, is not parsed (the memory of the box). Raises UploadError."""
	if len(data) > MERGED_MAX_BYTES:
		raise UploadError(f"{name} is {len(data) // 1024} KB, more than {MERGED_MAX_BYTES // 1024} KB")
	m = _XML_ENCODING_BYTES.match(data)
	codec = m.group(1).decode("ascii", "replace").strip() if m else "utf-8"
	if codec.lower() != "utf-8":
		try:
			data = (data[:m.start(1)] + b"UTF-8" + data[m.end(1):]).decode(codec).encode("utf-8")
		except (LookupError, ValueError) as e:
			raise UploadError(f"{name} can not be read as {codec[:20]!r}: {type(e).__name__}")
	return parse_xml(data, name)


class SatellitesDeviation(UploadError):
	"""The download differs too much from the satellites.xml on the box; it is only installed with force."""


def validate_satellites(data, min_satellites=None):
	"""-> info dict (satellites, transponders, positions, created, sha) when data is a usable satellites.xml: well-formed,
	no DOCTYPE or entities anywhere, and every value within its range. min_satellites: another minimum than
	SAT_MIN_SATELLITES (the exact count of the positions a list was put together from). Raises UploadError."""
	min_satellites = SAT_MIN_SATELLITES if min_satellites is None else min_satellites
	if len(data) > SAT_MAX_BYTES:
		raise UploadError(f"satellites.xml is {len(data) // 1024} KB, more than {SAT_MAX_BYTES // 1024} KB")
	root = parse_xml(data, "satellites.xml")
	if root.tag != "satellites":
		raise UploadError(f"satellites.xml must have the root element <satellites>, not <{root.tag}>")
	sats = root.findall("sat")
	if len(sats) < min_satellites:
		raise UploadError(f"satellites.xml has {len(sats)} satellites, at least {min_satellites} expected: the file is probably not complete")
	count = 0
	positions = set()
	for sat in sats:
		name = sat.get("name")
		if not name or not re.fullmatch(r"-?\d{1,4}", sat.get("position", "")) or not -1802 <= int(sat.get("position")) <= 1802:
			raise UploadError(f"satellites.xml: a <sat> without a valid name or position ({name!r})")
		if sat.get("flags") is not None and not re.fullmatch(r"\d{1,5}", sat.get("flags")):
			raise UploadError(f"satellites.xml: {name} has invalid flags")
		positions.add(int(sat.get("position")))
		for tp in sat.findall("transponder"):
			for key in ("frequency", "symbol_rate", "polarization"):
				if tp.get(key) is None:
					raise UploadError(f"satellites.xml: a transponder of {name} has no {key}")
			for key, value in tp.attrib.items():
				if key not in SAT_RANGES and key != "frequency":
					continue
				if not re.fullmatch(r"-?\d{1,9}", value):
					raise UploadError(f"satellites.xml: a transponder of {name} has an invalid {key} ({value[:20]!r})")
				number = int(value)
				if key == "frequency":
					if not any(lo <= number <= hi for lo, hi in SAT_BANDS):
						raise UploadError(f"satellites.xml: a transponder of {name} has frequency {number} kHz, outside the C, Ku and Ka bands")
				elif not SAT_RANGES[key][0] <= number <= SAT_RANGES[key][1]:
					raise UploadError(f"satellites.xml: a transponder of {name} has {key} {number}, outside {SAT_RANGES[key][0]}..{SAT_RANGES[key][1]}")
			count += 1
	if not count:
		raise UploadError("satellites.xml has no transponders")
	created = created_on(data)
	return {"satellites": len(sats), "transponders": count, "positions": sorted(positions),
		"created": created.isoformat() if created else "", "sha": sha1_checksum(data).hexdigest()}


def summary_of(data):
	"""positions and number of transponders of a satellites.xml without checking its values (the file on the box can be
	anything). -> (set of positions, transponders) or None when it can not be read."""
	if data is None:
		return None
	try:
		root = parse_box_xml(data, "satellites.xml")
	except UploadError:
		return None
	positions = set()
	count = 0
	for sat in root.findall("sat"):
		try:
			positions.add(int(sat.get("position", "")))
		except ValueError:
			continue
		count += len(sat.findall("transponder"))
	return (positions, count) if positions else None


def deviation_details(info, current):
	"""The numbers behind deviation(): {"lost": positions of the current file missing in the download, "positions":
	positions of the current file, "transponders": of the download, "current_transponders"} or None when the current
	file can not be read."""
	old = summary_of(current)
	if old is None:
		return None
	positions, count = old
	return {"lost": len(positions - set(info["positions"])), "positions": len(positions),
		"transponders": info["transponders"], "current_transponders": count}


def deviation(info, current):
	"""Why the download (info of validate_satellites) differs too much from the current file, or '' when it does not."""
	old = summary_of(current)
	if old is None:
		return ""
	positions, count = old
	lost = positions - set(info["positions"])
	reasons = []
	if len(lost) > SAT_MAX_LOST_POSITIONS * len(positions):
		reasons.append(f"{len(lost)} of the {len(positions)} positions on the box are missing in the download")
	if count and info["transponders"] < (1 - SAT_MAX_DROP) * count:
		reasons.append(f"the download has {info['transponders']} transponders, the box {count} (more than {int(SAT_MAX_DROP * 100)}% fewer)")
	if count and info["transponders"] > SAT_MAX_GROWTH * count:
		reasons.append(f"the download has {info['transponders']} transponders, more than twice the {count} on the box")
	return "; ".join(reasons)


# The marks of the shell script (clients/shell/channel-lists-update.sh) next to a list it installed: <file>.channel-lists-update
# when there was no file, <file>.channel-lists-update.bak after it replaced one.
SCRIPT_MARKS = (".channel-lists-update", ".channel-lists-update.bak")
SCRIPT_ORIGINALS = (".orig", ".orig-later")  # the user's own file (or the image's) of before the first update of the script, and the last one the user put there after that
SCRIPT_SUM = ".channel-lists-update.sha1"  # the sha1 of the list the script installed (not on an image without a tool for it)
SCRIPT_SELECTION = ".channel-lists-update.selection"  # the choice of the lists of a list the script installed (none: all)
SCRIPT_WHOLE = ".channel-lists-update.whole"  # with a list of chosen countries or positions: the numbers of the whole list then (whole_counts)


def installed_by_us(current, entry, target):
	"""True when current (the bytes of target) is a list that this project installed: the plugin or this tool (the
	state entry has its sha) or the shell script (its mark next to target). Only against such a list do the deviation
	rules apply: they catch a broken list of the project, not the difference between the image's own list (often years
	old, with other names) and ours. Against the image's list only the checks of the download itself apply."""
	if current is None:
		return False
	sha = (entry or {}).get("installed_sha")
	if sha and sha == sha1_checksum(current).hexdigest():
		return True
	return installed_by_script(current, target)


def installed_by_script(current, target):
	"""True when current (the bytes of target) is a list that the shell script installed: it has the sha1 the script kept
	next to it, or, without one, the mark or the backup of the script is there."""
	if current is None:
		return False
	kept = _read(target + SCRIPT_SUM)
	if kept is not None:
		return kept.decode("ascii", "replace").strip() == sha1_checksum(current).hexdigest()
	return any(os.path.exists(target + mark) for mark in SCRIPT_MARKS)


def own_lists_before_script(target):
	"""The user's own lists that the shell script kept (SCRIPT_ORIGINALS); one that is not whole is left out (an older
	version of the script on a full flash)."""
	name = os.path.basename(target)
	root = next((f["root"] for f in NETWORK_FILES.values() if f["file"] == name), "satellites")
	found = [_read(target + suffix) for suffix in SCRIPT_ORIGINALS]
	return [data for data in found if data and ("</%s>" % root).encode() in data]


def forget_script(target):
	"""The list of the shell script at target was removed: without its mark, backup, sha1 and choice a later file of the
	user there is no list of the script. The lists it kept (SCRIPT_ORIGINALS) stay, they are the user's."""
	for suffix in SCRIPT_MARKS + (SCRIPT_SUM, SCRIPT_SELECTION, SCRIPT_SELECTION + ".bak", SCRIPT_WHOLE):
		try:
			os.remove(target + suffix)
		except OSError:
			pass


def with_choice(entry, current, target):
	"""The state entry of a list with the choice that current (the bytes of target) stands for: when the shell script
	installed it after the plugin (another sha, its mark next to target), the choice the script kept, none: all; and the
	numbers of the whole list it kept."""
	if current is None or (entry or {}).get("installed_sha") == sha1_checksum(current).hexdigest() or not installed_by_script(current, target):
		return entry
	choice, whole = ((_read(target + suffix) or b"").decode("utf-8", "replace").strip() for suffix in (SCRIPT_SELECTION, SCRIPT_WHOLE))
	return dict(entry or {}, selection=choice or "all", whole=whole)


def _read(path):
	try:
		with open(path, "rb") as f:
			return f.read()
	except OSError:
		return None


def write_atomic(path, data):
	"""Writes data to a temporary file next to path, flushes it to disk and moves it into place."""
	folder = os.path.dirname(path) or "."
	mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644
	# A unique name: two writers (the plugin and the command line) never share a temporary file.
	fd, tmp = tempfile.mkstemp(dir=folder, prefix="." + os.path.basename(path) + ".", suffix=".channellistsupdate-tmp")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(data)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(tmp, mode)
		os.replace(tmp, path)
	except BaseException:
		try:
			os.remove(tmp)
		except OSError:
			pass
		raise
	try:
		fd = os.open(folder, os.O_RDONLY)
		try:
			os.fsync(fd)
		finally:
			os.close(fd)
	except OSError:
		pass


LOCK_FILE = SAT_WORKDIR + "/lock"
SCRIPT_LOCK = "/tmp/channel-lists-update.lock"  # the lock folder of the shell script, with its process ID in the file pid  # NOSONAR - only looked at


def script_runs():
	"""Whether the shell script is writing the lists now. It holds LOCK_FILE as well, but only on an image with flock."""
	pid = (_read(os.path.join(SCRIPT_LOCK, "pid")) or b"").strip()
	return pid.isdigit() and os.path.exists("/proc/" + pid.decode("ascii"))


class Busy(UploadError):
	"""Another run (the plugin, the command line or the shell script) holds the lock."""


LEFTOVER_AGE = 3600  # seconds: an own temporary file older than this belongs to a run that was cut off


def clean_leftovers(workdir, now=None):
	"""What a run that was cut off (power cut) leaves behind, cleaned up by the next run that takes the job lock:
	own temporary files (".<name>.<random>.channellistsupdate-tmp", write_atomic and write_private) older than
	LEFTOVER_AGE in workdir and in the folder of the lists above it (a younger one may belong to a writer outside the
	lock), and the swap file of an interrupted restore ("<list>.previous.tmpswap", made only under the lock): when the
	list in use is already the restored one (equal to .previous), the swap is finished, so .previous is the list of
	before; else the restore did not get that far and the swap file is removed. Never raises."""
	now = time.time() if now is None else now
	parent = os.path.dirname(os.path.abspath(workdir))
	for folder in (workdir, parent):
		try:
			names = os.listdir(folder)
		except OSError:
			continue
		for name in names:
			if not (name.startswith(".") and name.endswith(".channellistsupdate-tmp")):
				continue
			path = os.path.join(folder, name)
			try:
				if os.path.isfile(path) and not os.path.islink(path) and now - os.lstat(path).st_mtime > LEFTOVER_AGE:
					os.remove(path)
			except OSError:
				pass
	try:
		names = os.listdir(workdir)
	except OSError:
		return
	for name in names:
		if not name.endswith(".previous.tmpswap"):
			continue
		swap = os.path.join(workdir, name)
		backup = swap[:-len(".tmpswap")]
		target = os.path.join(parent, name[:-len(".previous.tmpswap")])
		try:
			current = _read(target)
			if current is not None and current == _read(backup):
				os.replace(swap, backup)
			else:
				os.remove(swap)
		except OSError:
			pass


class JobLock:
	"""fcntl.flock on channellistsupdate/lock: one update, upload or restore at a time, by the plugin or the command line.
	Usable as a context manager, or with acquire()/release() for a job that runs over a longer time."""

	def __init__(self, path=None):
		self.path = path or os.environ.get("CHANNELLISTSUPDATE_LOCK") or LOCK_FILE  # the variable: tests only
		self.fd = None

	def acquire(self):
		import fcntl
		os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
		fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
		try:
			fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
			if script_runs():
				raise OSError("the shell script runs")
		except OSError:
			os.close(fd)
			raise Busy("busy: another channel-lists-update run is active (plugin, command line or script); try again later")
		self.fd = fd
		clean_leftovers(os.path.dirname(self.path) or ".")
		return self

	def release(self):
		if self.fd is not None:
			import fcntl
			try:
				fcntl.flock(self.fd, fcntl.LOCK_UN)
			finally:
				os.close(self.fd)
				self.fd = None

	def __enter__(self):
		return self.acquire()

	def __exit__(self, *exc):
		self.release()
		return False


def load_json(path):
	try:
		with open(path, encoding="utf-8") as f:
			data = json.load(f)
		return data if isinstance(data, dict) else {}
	except (OSError, ValueError):
		return {}


def save_json(path, data):
	os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
	write_atomic(path, (json.dumps(data, indent=1, sort_keys=True) + "\n").encode())


RUN_DIR = "/tmp/channellistsupdate"  # own temporary files (report, QR code): a folder of root, mode 700  # NOSONAR - mode 700, owner and link checked, else mkdtemp
_run_fallback = []


def private_dir(path=None):
	"""The folder for the own temporary files (self-test report, QR code), on tmpfs: created with mode 700, used only
	when it is a real folder of this user (not a link, not someone else's); otherwise a fresh mkdtemp folder."""
	path = path or os.environ.get("CHANNELLISTSUPDATE_RUN") or RUN_DIR  # the variable: tests only
	try:
		os.mkdir(path, 0o700)
	except FileExistsError:
		pass
	except OSError:
		path = None
	if path is not None:
		try:
			st = os.lstat(path)
			if stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid():
				os.chmod(path, 0o700)
				return path
		except OSError:
			pass
	if not _run_fallback or not os.path.isdir(_run_fallback[0]):
		_run_fallback[:] = [tempfile.mkdtemp(prefix="channellistsupdate-")]
	return _run_fallback[0]


def write_file(path, data, mode=0o600):
	"""Writes bytes or text through a unique temporary file next to path (never through a link on a fixed name) and
	moves it into place with the given mode."""
	write_atomic(path, data.encode("utf-8") if isinstance(data, str) else data)
	os.chmod(path, mode)


_state_lock = threading.Lock()  # flock is per open file: this keeps the threads of one process in order as well


def update_json(path, fn):
	"""Read-modify-write of a JSON state file (state.json) under one lock: flock on <path>.lock, so the plugin (main
	thread and worker threads) and the command line never lose each other's changes. fn(state) changes the dict in
	place (or returns a new dict); it is written with a unique temporary file and fsync. -> the state as written."""
	os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
	with _state_lock:
		fd = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
		try:
			try:
				import fcntl
				fcntl.flock(fd, fcntl.LOCK_EX)
			except (ImportError, OSError):  # no flock (not on a receiver): the thread lock still applies
				pass
			state = load_json(path)
			result = fn(state)
			state = result if isinstance(result, dict) else state
			save_json(path, state)
			return state
		finally:
			os.close(fd)


INSTALLS = "installs"
MAX_INSTALLS = 10


def remember_install(path, kind, entry):
	"""Keeps the newest MAX_INSTALLS installed lists in the state file, the newest first: the self-test shows which list the box had when."""
	def add(state):
		before = state.get(INSTALLS)
		state[INSTALLS] = [{"kind": kind, "time": entry["time"], "message": entry["message"]},
			*(before if isinstance(before, list) else [])][:MAX_INSTALLS]
	update_json(path, add)


def save_keys(path, state, *keys):
	"""Writes only the entries keys of state into the state file (under the lock of update_json): a function that read
	the state earlier does not throw away what another writer saved meanwhile."""
	def merge(current):
		for key in keys:
			if key in state:
				current[key] = state[key]
			else:
				current.pop(key, None)
	return update_json(path, merge)


def image_newer(data, image=SAT_IMAGE):
	"""A note when the image's satellites.xml is newer ("File created on") than data, else ''. Nothing is changed."""
	mine, theirs = created_on(data) if data else None, created_on(_read(image) or b"")
	if mine and theirs and theirs > mine:
		return f"the image's satellites.xml ({theirs.isoformat()}) is newer than the installed one ({mine.isoformat()})"
	return ""


def in_use_entry(state, target_existed):
	"""Which file enigma2 uses before an installation or restore, for the status line "In use now" while the new one
	waits for a GUI restart: {"kind": "community"|"image"|"own", "satellites", "time"}."""
	old = state.get("satellites") or {}
	if old and old.get("active") is False:
		return old.get("before") or {"kind": "image"}  # still waiting: the file loaded at the start is still in use
	if not target_existed:
		return {"kind": "image"}
	if old.get("installed_sha"):
		return {"kind": "community", "satellites": old.get("satellites"), "time": old.get("installed_time", old.get("time")),
			"created": old.get("created", "")}
	return {"kind": "own"}


def keep_own(current, entry, target, workdir):
	"""Keeps current (the bytes of target), before it is replaced, when it is a file of the user (for example of a
	settings package): not a list that the plugin installed (entry, its state) or the shell script, whose copies of the
	user's lists are kept then. .previous only goes back one update. -> True when something was kept now."""
	sha = sha1_checksum(current).hexdigest() if current is not None else ""
	if not sha or sha == (entry or {}).get("installed_sha"):
		return False
	if installed_by_script(current, target):
		return keep_own_of_script(target, workdir)
	backup = _read(os.path.join(workdir, os.path.basename(target) + ".previous"))
	if backup is not None and (entry or {}).get("installed_sha") == sha1_checksum(backup).hexdigest():
		return False  # a run put its list in place, with the one of the state as the backup, but could not save the state
	return _keep_own_file(current, target, workdir)


def keep_own_of_script(target, workdir):
	"""Keeps the user's lists that the shell script kept. -> True when something was kept now."""
	return any([_keep_own_file(data, target, workdir) for data in own_lists_before_script(target)])


def _keep_own_file(data, target, workdir):
	"""The first own file is <file>.own and stays for good, a later one is <file>.own-later (the last one counts)."""
	path = os.path.join(workdir, os.path.basename(target))
	first = _read(path + OWN)
	if data in (first, _read(path + OWN_LATER)):
		return False
	os.makedirs(workdir, exist_ok=True)
	write_atomic(path + (OWN if first is None else OWN_LATER), data)
	return True


def own_file(target, workdir):
	"""The own file of the user to put back: the last one, or when that is in use already the first one.
	-> (its suffix, its bytes or None)"""
	path = os.path.join(workdir, os.path.basename(target))
	later = _read(path + OWN_LATER)
	if later is not None and later != _read(target):
		return OWN_LATER, later
	return OWN, _read(path + OWN)


def install_satellites(data, target=SATELLITES, workdir=SAT_WORKDIR, state_path=SAT_STATE, dry_run=False, now=None,
		force=False, image=SAT_IMAGE, selection=None):
	"""Installs a downloaded satellites.xml as target (enigma2 reads it before the image's file). -> result dict with
	"action": "unchanged", "installed" or "would install" (dry_run), and "note" when the image's file is newer.
	selection: the choice of the lists (list_from_index): the exact counts replace the minimum, the deviation rules
	apply only against a list of the same choice. Raises UploadError when the data is not usable, and
	SatellitesDeviation when it differs too much from the file enigma2 reads now (unless force)."""
	exact = selection.get("networks") if selection else None
	info = validate_satellites(data, min_satellites=exact)
	check_selection("satellites", dict(info, names=[]), selection)
	current = _read(target)
	result = dict(info, target=target, action="unchanged", note=image_newer(data, image), first=current is None)
	entry = load_json(state_path).get("satellites")
	placed = same_list(current, data) and placed_without_state(current, entry)
	if same_list(current, data) and not placed:
		if selection:
			_remember_selection(state_path, "satellites", selection)
		return result
	if placed:  # Only the state is missing; the file, its backup and the own copy are already right
		if dry_run:
			return dict(result, action="would install")
		result["own_kept"] = installed_by_script(current, target) and keep_own_of_script(target, workdir)
		return _record_satellites(state_path, info, result, selection, now, current,
			previous_existed=os.path.exists(os.path.join(workdir, SAT_PREVIOUS)))
	reference = current if current is not None else _read(image)
	ours = installed_by_us(current, entry, target)
	entry = with_choice(entry, current, target)
	same = selection is None or same_selection(entry, selection)
	numbers = whole_numbers(entry, selection)
	reason = "" if not ours else whole_deviation(*numbers, "satellites") if numbers else deviation(info, reference) if same else ""
	if not ours:
		result["unchecked"] = "the image's file" if current is None else "a file not installed by this project"
	elif not same and not numbers:
		result["unchecked"] = "a list of another choice of positions"
	if reason and not force:
		e = SatellitesDeviation(f"not installed, the download differs too much from the satellites.xml enigma2 reads now: "
			f"{reason}. Check the results of the repository; install it anyway with --force (or answer yes in the plugin)")
		e.details = whole_deviation_details(*numbers) if numbers else deviation_details(info, reference)
		raise e
	if reason:
		result["forced"] = reason
	if dry_run:
		return dict(result, action="would install")
	os.makedirs(workdir, exist_ok=True)
	result["own_kept"] = keep_own(current, load_json(state_path).get("satellites"), target, workdir)
	if current is not None:
		write_atomic(os.path.join(workdir, SAT_PREVIOUS), current)
	write_atomic(target, data)
	return _record_satellites(state_path, info, result, selection, now, data, previous_existed=current is not None, replaced=entry)


def placed_without_state(current, entry):
	"""True when the list enigma2 reads (current) is not the one the state recorded: a run moved it into place but could
	not save the state (flash full, power cut). The next run with the same download records it then."""
	return current is not None and (entry or {}).get("installed_sha") != sha1_checksum(current).hexdigest()


def _record_satellites(state_path, info, result, selection, now, data, previous_existed, replaced=None):
	"""Saves the state of an installed satellites.xml (data: the file as placed; replaced: the entry of the list before,
	with_choice). -> the result, action installed."""
	state = load_json(state_path)
	stamp = int(now if now is not None else time.time())
	kept = previous_choice(replaced or state.get("satellites"), previous_existed)
	state["satellites"] = {"time": stamp, "installed_time": stamp, "installed_sha": sha1_checksum(data).hexdigest(),
		"created": info["created"], "satellites": info["satellites"], "transponders": info["transponders"],
		"active": False, "ok": True, "note": result["note"], "before": in_use_entry(state, previous_existed),
		"message": f"installed ({info['satellites']} satellites, {info['transponders']} transponders"
		+ (f", created {info['created']}" if info["created"] else "") + ")"}
	if selection:
		state["satellites"]["selection"] = selection.get("key", "all")
		if selection.get("filtered") and selection.get("whole"):
			state["satellites"]["whole"] = selection["whole"]
	state["satellites"].update(kept)
	save_keys(state_path, state, "satellites")
	remember_install(state_path, "satellites", state["satellites"])
	return dict(result, action="installed")


def restore_satellites(which, target=SATELLITES, workdir=SAT_WORKDIR, state_path=SAT_STATE, now=None):
	"""restore_list for satellites.xml."""
	return restore_list("satellites", which, target, workdir, state_path, now)


def restore_list(kind, which, target, workdir, state_path, now=None):
	"""previous: puts <file>.previous back (twice goes back again); image: removes target, so enigma2 reads the image's
	file again; own: puts the user's own file back (own_file; .previous is then the file it replaces). What goes back
	was on this box before, so it does not have to pass the checks of a download. An own file of the user that is
	replaced is kept (keep_own). -> message. Raises UploadError."""
	name = file_name(kind)
	if which not in SAT_RESTORE:
		raise UploadError(f"restore what? previous, image or own, not {which!r}")
	state = load_json(state_path)
	current, backup = _read(target), os.path.join(workdir, name + ".previous")
	if which == "image" and current is None:
		return f"{target} does not exist: enigma2 already reads the image's {name}"
	replaced = with_choice(state.get(kind), current, target)
	before = (in_use_entry(state, current is not None) if kind == "satellites" else in_use_network(state, kind, current is not None))
	keep_own(current, state.get(kind), target, workdir)
	suffix, data = own_file(target, workdir) if which == "own" else (".previous", _read(backup) if which == "previous" else None)
	if data is None and which != "image":
		raise UploadError(f"there is no {name}{suffix} in {workdir}")
	kept = current is not None and current != data
	os.makedirs(workdir, exist_ok=True)
	if which == "previous":
		if kept:
			write_atomic(backup + ".tmpswap", current)
		write_atomic(target, data)
		if os.path.exists(backup + ".tmpswap"):
			os.replace(backup + ".tmpswap", backup)
	else:
		if kept:
			write_atomic(backup, current)
		if which == "own":
			write_atomic(target, data)
		else:
			os.remove(target)
			forget_script(target)
	stamp = int(now if now is not None else time.time())
	entry = dict(state.get(kind) or {}, **swapped_choice(replaced, kept, None if which == "previous" else "all"))
	entry.update(time=stamp, installed_time=stamp, active=False, ok=True, before=before)
	if kind != "satellites":
		entry["changes"] = {}
	readable = True
	if which == "image":
		entry.update(installed_sha="", message=f"the image's {name} is used again")
		if kind == "satellites":
			entry["note"] = ""
	else:
		summary = summary_of(data) if kind == "satellites" else network_summary(data, kind)
		readable = summary is not None
		created = created_on(data)
		entry.update(installed_sha=sha1_checksum(data).hexdigest(), message=f"{name}.{which} restored",
			created=created.isoformat() if created else "")
		entry["satellites" if kind == "satellites" else "networks"] = len(summary[0]) if summary else 0
		entry["transponders"] = 0 if not summary else summary[1] if kind == "satellites" else len(summary[1])
	state[kind] = entry
	save_keys(state_path, state, kind)
	forget_own_changes(kind, state_path)
	if which == "image":
		return f"removed {target}: the image's {name} is used after the next restart of the GUI"
	return (f"{name}{suffix} restored to {target}; active after the next restart of the GUI"
		+ ("" if readable else f"; note: it could not be read as a {name}, enigma2 may not read it either"))


def update_satellites(s, transport=urllib_transport, source=None, target=SATELLITES, workdir=SAT_WORKDIR,
		state_path=SAT_STATE, dry_run=False, out=print, now=None, force=False, image=SAT_IMAGE, changes_path=SAT_CHANGES,
		lists=None, *, queue_new=False):
	"""Download, check and install; after an installation also changes.json ("what's new", see save_changes).
	lists: lists_context() to take the positions of the choice of the lists (index.json of the results), None for the
	full list as before. queue_new: keep the new transponders of this box for a search (queue_new_transponders). -> result dict (see install_satellites). Raises UploadError (SatellitesDeviation when the
	download differs too much from the file on the box and force is not set)."""
	branch, path = satellites_source(source)
	data = selection = None
	if lists is not None:
		data, selection = list_from_index(s, transport, branch, posixpath.dirname(path), "satellites", lists, _read(target), out,
			cache=os.path.join(workdir, INDEX_NAME))
	if data is None:
		out(f"downloading {path} from {upstream(s)} branch {branch}")
		# Checked against the SHA256SUMS of the results branch. The default source always publishes it: a missing or
		# unreadable SHA256SUMS there is an error, as for cables.xml and terrestrial.xml. A source of its own may have none.
		required = (branch, path) == satellites_source(SAT_SOURCE)
		data, checked = download_verified(s, transport, branch, path, SAT_MAX_BYTES, required=required)
		if not checked:
			out(f"note: {SHA256SUMS} does not list {path}: only the content was checked")
	before, entry = _read(target), load_json(state_path).get("satellites")
	before = before if installed_by_us(before, entry, target) else None
	other_choice = selection is not None and not same_selection(entry, selection)
	r = install_satellites(data, target, workdir, state_path, dry_run, now, force, image, selection=selection)
	if r["action"] == "installed":
		note_own_changes("satellites", before, data, lists, state_path, other_choice)
		if queue_new:
			queue_new_transponders(before, data, lists, state_path, now)
	if selection and selection.get("index"):
		r["selection"] = selection["key"]
	if r.get("forced"):
		out("installed although it differs a lot from the file on the box (forced): " + r["forced"])
	if r.get("unchecked"):
		out(f"note: the current file is {r['unchecked']}: the deviation rules apply only against a list of this project")
	if r["action"] == "unchanged":
		out(f"unchanged: {target} is already this version")
	elif r["action"] == "would install":
		out(f"would install {r['satellites']} satellites, {r['transponders']} transponders to {target}")
	else:
		out(f"installed {r['satellites']} satellites, {r['transponders']} transponders to {target}; active after the next restart of the GUI")
		if changes_path:
			c = save_changes(s, transport, source, r, changes_path,
				positions=(selection or {}).get("positions") if (selection or {}).get("filtered") else None)
			if c and c.get("summary"):
				out("what's new: " + str(c["summary"])[:200])
	if r.get("note"):
		out("note: " + r["note"])
	return r


def note_update(state, kind, ok, message, now=None):
	"""The outcome of an update that installed nothing (unchanged, or failed) in the state of a file: the plugin and the
	command line write the same, so the status lines and the self-test show the last try of either."""
	entry = dict(state.get(kind) or {}, time=int(time.time() if now is None else now), ok=bool(ok), message=str(message))
	if ok:
		entry.setdefault("active", True)
	state[kind] = entry


def note_cli_update(kind, ok, message, out=print):
	"""note_update for the command line, only on a box with the folder of the plugin's state; never raises."""
	if not os.path.isdir(os.path.dirname(SAT_STATE)):
		return
	try:
		update_json(SAT_STATE, lambda state: note_update(state, kind, ok, message))
	except OSError as e:
		out(f"note: cannot save the state: {e}")


def mark_satellites_active(state_path=SAT_STATE):
	"""The GUI restarts now: every installed or restored file (FILE_KINDS) is loaded."""
	def mark(state):
		for kind in FILE_KINDS:
			if state.get(kind):
				state[kind]["active"] = True
	if any(load_json(state_path).get(kind) for kind in FILE_KINDS):
		update_json(state_path, mark)


def _process_start(pid, proc="/proc"):
	"""The start time (seconds since the epoch) of process pid from /proc/<pid>/stat and the boot time, or None."""
	try:
		with open(os.path.join(proc, str(pid), "stat")) as f:
			fields = f.read().rsplit(")", 1)[1].split()
		ticks = int(fields[19])  # field 22 (starttime), counted after the ")" of the command name
		with open(os.path.join(proc, "stat")) as f:
			btime = next(int(line.split()[1]) for line in f if line.startswith("btime "))
		try:
			hz = os.sysconf("SC_CLK_TCK")
		except (ValueError, OSError, AttributeError):
			hz = 100
		return btime + ticks / float(hz or 100)
	except (OSError, IndexError, ValueError, StopIteration):
		return None


def enigma2_started(proc="/proc", own_pid=None):
	"""When the running enigma2 (the GUI) started, seconds since the epoch, or None when it is not found. The plugin
	runs inside enigma2, so its own process comes first; the command line tool looks for a process named enigma2."""
	def comm(pid):
		try:
			with open(os.path.join(proc, str(pid), "comm")) as f:
				return f.read().strip()
		except OSError:
			return ""
	own = own_pid if own_pid is not None else os.getpid()
	pids = [own] if comm(own) == "enigma2" else []
	if not pids:
		try:
			pids = sorted(int(p) for p in os.listdir(proc) if p.isdigit() and comm(p) == "enigma2")
		except OSError:
			pids = []
	for pid in pids:
		started = _process_start(pid, proc)
		if started is not None:
			return started
	return None


def satellites_loaded(sat, started=None):
	"""True when enigma2 runs with the satellites.xml of the last installation or restore: the plugin restarted the
	GUI itself ("active"), or the running enigma2 started after the file was put in place (a restart from the menu,
	a reboot). started: start time of enigma2, None when unknown."""
	if not sat or sat.get("active"):
		return True
	put = sat.get("installed_time", sat.get("time"))
	if put is not None and started is not None and float(put) < CLOCK_MIN <= started:
		return False  # put in place while the clock was wrong (1970), enigma2's start time is real: says nothing
	return started is not None and put is not None and float(put) < started


def refresh_satellites_active(state_path=SAT_STATE, started=None):
	"""Saves "active" when enigma2 restarted since the last installation or restore (see satellites_loaded), so the
	status lines and the scheduler stop waiting for a restart that already happened; for satellites.xml, cables.xml
	and terrestrial.xml. -> the state."""
	def waiting(state):
		return [kind for kind in FILE_KINDS if (state.get(kind) or {}).get("active") is False]
	state = load_json(state_path)
	if not waiting(state):
		return state
	if started is None:
		started = enigma2_started()
	if not any(satellites_loaded(state[kind], started) for kind in waiting(state)):
		return state

	def mark(state):
		for kind in waiting(state):
			if satellites_loaded(state[kind], started):
				state[kind]["active"] = True
	return update_json(state_path, mark)


def pending_files(state_path=SAT_STATE, started=None):
	"""The files (kinds of FILE_KINDS) that were installed or restored and wait for a restart of the GUI; also when a
	later download failed ("ok" is about the last try, "active" about the installed file)."""
	state = refresh_satellites_active(state_path, started)
	return [kind for kind in FILE_KINDS if (state.get(kind) or {}).get("active") is False]


def satellites_pending(state_path=SAT_STATE, started=None):
	"""True when an installed or restored satellites.xml, cables.xml or terrestrial.xml waits for a restart of the GUI
	(one restart loads them all)."""
	return bool(pending_files(state_path, started))


# --- cables.xml, terrestrial.xml and atsc.xml from the results branch -------------------------------------------------------
#
# The same as satellites.xml, for a box with a cable (DVB-C) or terrestrial (DVB-T/T2) tuner: the results branch has
# cables.xml and terrestrial.xml next to satellites.xml (all three in its SHA256SUMS). enigma2 reads
# /etc/enigma2/<file> when it exists and otherwise the image's /etc/tuxbox/<file> (eDVBDB::readCables /
# readTerrestrials, lib/dvb/db.cpp, called by Components/NimManager.py when the GUI starts). Each file is only offered
# and installed on a box that has a tuner for it (/proc/bus/nim_sockets, tuner_deliveries()); the checks, the backup
# (<file>.previous), the way back to the image's file and the state ("cables", "terrestrial" in state.json, like
# "satellites") are those of satellites.xml. One GUI restart loads every file that waits for it. atsc.xml is the same for a
# tuner for ATSC (8VSB) or QAM-B cable (eDVBDB::readATSC); it is small and has no lists per country (PART_KINDS).

NETWORK_FILES = {
	# kind: file, delivery system of the tuner, root element, network element, what a network is (for the messages)
	"cables": {"file": "cables.xml", "delivery": "cable", "root": "cables", "element": "cable", "networks": "providers"},
	"terrestrial": {"file": "terrestrial.xml", "delivery": "terrestrial", "root": "locations", "element": "terrestrial",
		"networks": "regions"},
	"atsc": {"file": "atsc.xml", "delivery": "atsc", "root": "locations", "element": "atsc", "networks": "lists",
		"tuner": "ATSC or QAM-B cable", "min": 3},  # the image's file has three lists, the results about 16
}
FILE_KINDS = ("satellites",) + tuple(NETWORK_FILES)  # every file this tool installs, in this order
NET_MAX_BYTES = SAT_MAX_BYTES
NET_MIN_NETWORKS = 10  # the results have about 190 providers and 1400 regions; the image's files about as many
NET_MAX_LOST = 0.10  # more of the current networks (by name) missing in the download: refused
# What enigma2 reads per transponder (lib/dvb/frontendparms.h, eDVBFrontendParametersCable / ...Terrestrial) and the
# values accepted. Wide on purpose: enigma2 itself takes any number, and the open sources have odd values that the
# results keep (modulation 6 in a brute-force list, a few terrestrial frequencies outside the UHF band); a file is
# refused for its form, not for one strange line.
NET_FIELDS = {
	"cables": {"frequency": (1, 2 ** 31 - 1), "symbol_rate": (1, 100000000), "modulation": (0, 15), "fec_inner": (0, 15),
		"inversion": (0, 2), "system": (0, 1)},
	"terrestrial": {"centre_frequency": (1, 2 ** 31 - 1), "bandwidth": (0, 15), "constellation": (0, 15),
		"code_rate_hp": (0, 15), "code_rate_lp": (0, 15), "guard_interval": (0, 15), "transmission_mode": (0, 15),
		"hierarchy_information": (0, 15), "inversion": (0, 2), "system": (-1, 2), "plp_id": (0, 255)},
	"atsc": {"frequency": (1, 2 ** 31 - 1), "modulation": (0, 7), "inversion": (0, 2), "system": (0, 1)},
}
NET_REQUIRED = {"cables": ("frequency", "symbol_rate"), "terrestrial": ("centre_frequency",), "atsc": ("frequency",)}  # else enigma2 drops it
SHA256SUMS = "SHA256SUMS"


def network_target(kind):
	return "/etc/enigma2/" + NETWORK_FILES[kind]["file"]


def network_image(kind):
	return "/etc/tuxbox/" + NETWORK_FILES[kind]["file"]


def file_name(kind):
	return "satellites.xml" if kind == "satellites" else NETWORK_FILES[kind]["file"]


def network_source(kind, sat_source=None):
	"""(branch, path) of cables.xml or terrestrial.xml: next to satellites.xml of the satellites.xml source."""
	branch, sat_path = satellites_source(sat_source)
	return branch, posixpath.join(posixpath.dirname(sat_path), NETWORK_FILES[kind]["file"])


def network_kinds(tuners=None):
	"""The network files this box can use: cables with a cable tuner, terrestrial with a terrestrial tuner, atsc with a
	tuner for ATSC or QAM-B cable."""
	tuners = tuner_deliveries() if tuners is None else tuners
	return [kind for kind, f in NETWORK_FILES.items() if f["delivery"] in tuners]


def parse_sha256sums(data):
	"""{name: sha256} of a SHA256SUMS file ("<64 hex>  <name>" or "<64 hex> *<name>" per line)."""
	out = {}
	for line in (data or b"").decode("utf-8", "replace").splitlines():
		m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(\S.*?)\s*$", line)  # NOSONAR - polynomial at worst; one short line or text of the box itself
		if m:
			out[m.group(2)] = m.group(1).lower()
	return out


def download_verified(s, transport, branch, path, limit, required=True):
	"""A file of the results branch, checked against the SHA256SUMS next to it. The branch can change between the two
	downloads, so a mismatch is tried once more. -> (data, checked). Raises TemporaryError when the sum does not match
	on both tries or SHA256SUMS can not be read for a reason that may pass (also without required: it may well be
	there), UploadError when (with required) it can not be read otherwise or does not list the file."""
	name = posixpath.basename(path)
	sums_path = posixpath.join(posixpath.dirname(path), SHA256SUMS)
	for attempt in (1, 2):
		data = download_file(s, transport, branch, path, limit)
		try:
			sums = parse_sha256sums(download_file(s, transport, branch, sums_path, 64 * 1024))
		except UploadError as e:
			if required or isinstance(e, TemporaryError):
				# The same class: a network error, the rate limit or a server error stays worth another try.
				raise (type(e) if isinstance(e, TemporaryError) else UploadError)(
					f"{name}: {SHA256SUMS} of the results could not be read ({e}); not installed", e.status)
			return data, False
		expected = sums.get(posixpath.relpath(path, posixpath.dirname(path)) if posixpath.dirname(path) else path) or sums.get(name)
		if expected is None:
			if required:
				raise UploadError(f"{name} is not listed in {SHA256SUMS} of the results; not installed")
			return data, False
		if hashlib.sha256(data).hexdigest() == expected:
			return data, True
	# Twice another sum: most likely the branch is being published right now: worth another try later.
	raise TemporaryError(f"{name} does not match {SHA256SUMS} of the results (also on a second try); not installed")


def strtol_whole(text):
	"""The number of an attribute as enigma2 keeps it (strtol, base 10, only when nothing follows), else None."""
	m = re.fullmatch(r"\s*([+-]?\d{1,12})", text or "")
	return int(m.group(1)) if m else None


def read_network_file(data, kind, parse=parse_xml):
	"""cables.xml or terrestrial.xml read the way enigma2's eDVBDB::readCables / readTerrestrials read it:
	-> {"networks": [(name, [transponder dicts])], "problems": [text], "old_names": [names of before of the networks, which
	a list of this project has in "oldnames"]}. A network without a name and a transponder
	without its frequency (and symbol rate) are skipped by enigma2: they count as problems here, like an attribute that
	is no whole number or outside NET_FIELDS. parse: parse_box_xml for a file that was on the box. Raises UploadError when
	the file is no XML of that kind."""
	f = NETWORK_FILES[kind]
	root = parse(data, f["file"])
	if root.tag != f["root"]:
		raise UploadError(f"{f['file']} must have the root element <{f['root']}>, not <{root.tag}>")
	fields = NET_FIELDS[kind]
	networks, problems, old_names = [], [], []
	for n, net in enumerate(root, 1):
		name = net.get("name")
		if net.tag == "channelplan" and name is None:
			continue  # the channel plans of terrestrial.xml: enigma2 skips an element without a name
		if net.tag != f["element"] or not name:
			problems.append(f"element {n} (<{net.tag}>) is no <{f['element']}> with a name")
			continue
		if net.get("flags") is not None and strtol_whole(net.get("flags")) is None:
			problems.append(f"{name}: flags is not a whole number")
		tps = []
		for m, tp in enumerate(net, 1):
			values = {}
			for key, text in tp.attrib.items():
				if key not in fields:
					continue  # enigma2 ignores it
				number = strtol_whole(text)
				lo, hi = fields[key]
				if number is None or not lo <= number <= hi:
					problems.append(f"{name}, transponder {m}: {key}={text[:20]!r}")
					continue
				values[key] = number
			if tp.tag != "transponder" or not all(values.get(k) for k in NET_REQUIRED[kind]):
				problems.append(f"{name}, transponder {m}: no {' and '.join(NET_REQUIRED[kind])} (enigma2 skips it)")
				continue
			tps.append(values)
		networks.append((name, tps))
		old_names += [old for old in (net.get("oldnames") or "").split("|") if old]
	return {"networks": networks, "problems": problems, "old_names": old_names}


def validate_network(data, kind, max_bytes=None, min_networks=None):
	"""-> info dict (networks, transponders, names, created, sha) when data is a usable cables.xml or terrestrial.xml:
	well-formed, the right root, no DOCTYPE or entities, every network with a unique name, every transponder read by
	enigma2 as written (read_network_file) and at least NET_MIN_NETWORKS networks (min_networks: another minimum, the
	exact count of the parts a list was put together from). max_bytes: another size limit (default NET_MAX_BYTES).
	Raises UploadError."""
	f = NETWORK_FILES[kind]
	max_bytes = NET_MAX_BYTES if max_bytes is None else max_bytes
	min_networks = f.get("min", NET_MIN_NETWORKS) if min_networks is None else min_networks
	if len(data) > max_bytes:
		raise UploadError(f"{f['file']} is {len(data) // 1024} KB, more than {max_bytes // 1024} KB")
	reading = read_network_file(data, kind)
	if reading["problems"]:
		more = len(reading["problems"]) - 3
		raise UploadError(f"{f['file']}: enigma2 would not read it as written: " + "; ".join(reading["problems"][:3])
			+ (f" (and {more} more)" if more > 0 else ""))
	names = [name for name, _tps in reading["networks"]]
	if len(set(names)) != len(names):
		twice = sorted({n for n in names if names.count(n) > 1})
		raise UploadError(f"{f['file']}: a name used twice ({', '.join(twice[:3])}); enigma2 would keep only one list")
	if len(names) < min_networks:
		raise UploadError(f"{f['file']} has {len(names)} {f['networks']}, at least {min_networks} expected: the file is probably not complete")
	count = sum(len(tps) for _name, tps in reading["networks"])
	if not count:
		raise UploadError(f"{f['file']} has no transponders")
	created = created_on(data)
	return {"networks": len(names), "transponders": count, "names": sorted(names), "old_names": sorted(set(reading["old_names"])),
		"created": created.isoformat() if created else "", "sha": sha1_checksum(data).hexdigest()}


def network_summary(data, kind):
	"""Names and transponders of the file on the box without checking its values. -> (set of names, set of transponder
	keys) or None when it can not be read."""
	if data is None:
		return None
	try:
		reading = read_network_file(data, kind, parse_box_xml)
	except UploadError:
		return None
	names, tps = set(), set()
	for name, lines in reading["networks"]:
		names.add(name)
		tps.update((name,) + tuple(sorted(t.items())) for t in lines)
	return (names, tps) if names else None


def network_deviation_details(info, current, kind):
	"""{"lost", "networks", "transponders", "current_transponders"} (as deviation_details) or None. A name of before that
	the download gives to one of its networks ("old_names") is not lost: it is only another name."""
	old = network_summary(current, kind)
	if old is None:
		return None
	names, tps = old
	return {"lost": len(names - set(info["names"]) - set(info.get("old_names") or ())), "networks": len(names), "transponders": info["transponders"],
		"current_transponders": len(tps)}


def network_deviation(info, current, kind):
	"""Why the download differs too much from the current file, or ''."""
	d = network_deviation_details(info, current, kind)
	if d is None:
		return ""
	what = NETWORK_FILES[kind]["networks"]
	reasons = []
	if d["lost"] > NET_MAX_LOST * d["networks"]:
		reasons.append(f"{d['lost']} of the {d['networks']} {what} on the box are missing in the download")
	count = d["current_transponders"]
	if count and info["transponders"] < (1 - SAT_MAX_DROP) * count:
		reasons.append(f"the download has {info['transponders']} transponders, the box {count} (more than {int(SAT_MAX_DROP * 100)}% fewer)")
	if count and info["transponders"] > SAT_MAX_GROWTH * count:
		reasons.append(f"the download has {info['transponders']} transponders, more than twice the {count} on the box")
	return "; ".join(reasons)


# A list of chosen countries or positions is so small that one less is soon more than NET_MAX_LOST. So there the numbers of the
# whole list count, as index.json has them, against those of the last update: "networks transponders", kept as "whole" in
# the state of the list, or by the shell script in SCRIPT_WHOLE. That still holds back a run that failed. Only the numbers
# of a list that was installed, or that did not differ too much, are kept: a refused one is refused again.

def whole_counts(index, kind):
	"""The numbers of the whole list of kind in the index, "networks transponders", or None."""
	lists = index.get("lists")
	entry = lists.get(kind) if isinstance(lists, dict) else None
	entry = entry if isinstance(entry, dict) else {}
	# of a frozen list "networks" is about the frozen file, "current_networks" about its parts
	text = " ".join(str(entry.get("current_" + key, entry.get(key))) for key in ("networks", "transponders"))
	return text if re.fullmatch(WHOLE, text) else None


WHOLE = r"[1-9]\d{0,8} [1-9]\d{0,8}"


def whole_numbers(entry, selection):
	"""(whole_counts now, those of the last update, None when not known) when they decide about a new list, else None: it is one
	of chosen countries or positions, or the one before was (entry: its state). The choice itself may differ: a country or
	position that a failed run lost is gone from the choice as well."""
	new, old = (selection or {}).get("whole"), (entry or {}).get("whole")
	return (new, old) if new and (old or selection.get("filtered") and same_selection(entry, selection)) else None


def whole_deviation_details(new, old):
	"""As deviation_details and network_deviation_details, of the whole list: new and old are whole_counts; None when one of
	them is not known."""
	if not all(isinstance(x, str) and re.fullmatch(WHOLE, x) for x in (new, old)):
		return None
	(networks, transponders), (old_networks, old_transponders) = (map(int, x.split()) for x in (new, old))
	return {"lost": max(0, old_networks - networks), "networks": old_networks, "positions": old_networks, "transponders": transponders,
		"current_transponders": old_transponders}


def whole_deviation(new, old, kind):
	"""Why the whole list differs too much from that of the last update, or ''."""
	d = whole_deviation_details(new, old)
	if d is None:
		return ""
	what, count, reasons = NETWORK_FILES[kind]["networks"] if kind in NETWORK_FILES else kind, d["current_transponders"], []
	if d["lost"] > NET_MAX_LOST * d["networks"]:
		reasons.append(f"the whole list has {d['networks'] - d['lost']} {what}, {d['networks']} at the last update (more than {int(NET_MAX_LOST * 100)}% fewer)")
	if d["transponders"] < (1 - SAT_MAX_DROP) * count:
		reasons.append(f"the whole list has {d['transponders']} transponders, {count} at the last update (more than {int(SAT_MAX_DROP * 100)}% fewer)")
	if d["transponders"] > SAT_MAX_GROWTH * count:
		reasons.append(f"the whole list has {d['transponders']} transponders, more than twice the {count} at the last update")
	return "; ".join(reasons)


def n_listed(data, listed):
	"""How many networks of a changes file are not listed: its "not_listed" (the file the receivers read lists at most
	200 networks, dvbgen/changes.py for_receivers) plus those past the 200 kept here."""
	value = data.get("not_listed")
	value = value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0
	return value + max(0, listed - 200)


def repository_changes(data):
	"""The part of cables-changes.json / terrestrial-changes.json of the repository that "what's new" shows, in the keys
	of network_changes (plus the changed transponders, the lines per network and how many networks the file does not
	list), or None when it has no counts."""
	counts = data.get("counts") if isinstance(data.get("counts"), dict) else None
	if counts is None:
		return None
	n = lambda k: counts.get(k) if isinstance(counts.get(k), int) and not isinstance(counts.get(k), bool) and counts.get(k) >= 0 else 0
	nets = []
	for item in data.get("networks") if isinstance(data.get("networks"), list) else []:
		if isinstance(item, dict) and isinstance(item.get("name"), str):
			lines = [str(x)[:200] for x in item.get("lines") or [] if isinstance(x, str)][:20]
			nets.append({"name": item["name"][:100], "lines": lines})
	return {"replaces_image": False, "from_repository": True, "generated": str(data.get("generated") or "")[:40],
		"networks_added": n("new_networks"), "networks_removed": n("removed_networks"),
		"transponders_added": n("new_transponders"), "transponders_removed": n("removed_transponders"),
		"transponders_changed": n("changed_transponders"), "networks": nets[:200],
		"not_listed": n_listed(data, len(nets))}


def apply_repository_changes(kind, data, state_path=SAT_STATE):
	"""Put the changes of the repository in state.json (kind, "changes") instead of the numbers the box counted."""
	c = repository_changes(data)
	if c is None:
		return
	state = load_json(state_path)
	if isinstance(state.get(kind), dict):
		if (state[kind].get("changes") or {}).get("own_choice"):
			c["own_choice"] = True
		state[kind]["changes"] = c
		save_keys(state_path, state, kind)


def network_changes(new_data, old_data, kind, first, other_choice=False):
	"""What changed, for "what's new": the numbers of networks and transponders added and removed (old_data: the file
	enigma2 read before, the image's on a first installation). other_choice: the two lists are of another choice of
	countries ("own_choice" in the result). Then only what both choices cover is counted: the countries that are in both
	files, and the networks without a country that are in both. The rest came or went because the user chose so."""
	new, old = network_summary(new_data, kind), network_summary(old_data, kind)
	out = {"replaces_image": bool(first)}
	if other_choice:
		out["own_choice"] = True
	if new and old:
		if other_choice:
			new, old = _in_both_choices(new, network_countries(new_data), old, network_countries(old_data))
		out.update(networks_added=len(new[0] - old[0]), networks_removed=len(old[0] - new[0]),
			transponders_added=len(new[1] - old[1]), transponders_removed=len(old[1] - new[1]))
	return out


def _in_both_choices(new, new_countries, old, old_countries):
	"""The two network_summary() results without the networks that only one of two choices of countries covers."""
	stayed = set(new_countries.values()) & set(old_countries.values()) - {""}
	both = new[0] & old[0]

	def part(summary, of):
		names = {n for n in summary[0] if n in both or of.get(n) in stayed}
		return names, {t for t in summary[1] if t[0] in names}
	return part(new, new_countries), part(old, old_countries)


def in_use_network(state, kind, target_existed):
	"""As in_use_entry, for cables.xml / terrestrial.xml."""
	old = state.get(kind) or {}
	if old and old.get("active") is False:
		return old.get("before") or {"kind": "image"}
	if not target_existed:
		return {"kind": "image"}
	if old.get("installed_sha"):
		return {"kind": "community", "networks": old.get("networks"), "time": old.get("installed_time", old.get("time"))}
	return {"kind": "own"}


class NetworkDeviation(SatellitesDeviation):
	"""cables.xml or terrestrial.xml differs too much from the file on the box; only installed with force."""


def install_network(kind, data, target=None, workdir=SAT_WORKDIR, state_path=SAT_STATE, dry_run=False, now=None,
		force=False, image=None, selection=None):
	"""Installs a downloaded cables.xml or terrestrial.xml as target (default /etc/enigma2/<file>). -> result dict
	("action": unchanged, installed or would install) as install_satellites. Raises UploadError, and NetworkDeviation
	(with .details) when it differs too much from the file enigma2 reads now (unless force)."""
	f = NETWORK_FILES[kind]
	target, image = target or network_target(kind), image or network_image(kind)
	exact = selection.get("networks") if selection else None
	info = validate_network(data, kind, max_bytes=MERGED_MAX_BYTES if exact is not None else None, min_networks=exact)
	check_selection(kind, info, selection)
	current = _read(target)
	result = dict(info, kind=kind, target=target, action="unchanged", first=current is None)
	result.pop("names")
	result.pop("old_names", None)
	entry = load_json(state_path).get(kind)
	placed = same_list(current, data) and placed_without_state(current, entry)
	if same_list(current, data) and not placed:
		if selection:
			_remember_selection(state_path, kind, selection)
		return result
	if placed:  # Only the state is missing; the reference of the changes is the backup that run made
		if dry_run:
			return dict(result, action="would install")
		result["own_kept"] = installed_by_script(current, target) and keep_own_of_script(target, workdir)
		previous = _read(os.path.join(workdir, f["file"] + ".previous"))
		return _record_network(kind, state_path, info, result, selection, now, current, previous if previous is not None else _read(image),
			previous_existed=previous is not None)
	reference = current if current is not None else _read(image)
	ours = installed_by_us(current, entry, target)
	entry = with_choice(entry, current, target)
	same = selection is None or same_selection(entry, selection)
	numbers = whole_numbers(entry, selection)
	reason = "" if not ours else whole_deviation(*numbers, kind) if numbers else network_deviation(info, reference, kind) if same else ""
	if not ours:
		result["unchecked"] = "the image's file" if current is None else "a file not installed by this project"
	elif not same and not numbers:
		result["unchecked"] = "a list of another choice of countries"
	if reason and not force:
		e = NetworkDeviation(f"not installed, the download differs too much from the {f['file']} enigma2 reads now: "
			f"{reason}. Check the results of the repository; install it anyway with --force (or answer yes in the plugin)")
		e.details = dict((whole_deviation_details(*numbers) if numbers else network_deviation_details(info, reference, kind)) or {}, file=kind)
		raise e
	if reason:
		result["forced"] = reason
	if dry_run:
		return dict(result, action="would install")
	os.makedirs(workdir, exist_ok=True)
	result["own_kept"] = keep_own(current, load_json(state_path).get(kind), target, workdir)
	if current is not None:
		write_atomic(os.path.join(workdir, f["file"] + ".previous"), current)
	write_atomic(target, data)
	return _record_network(kind, state_path, info, result, selection, now, data, reference, previous_existed=current is not None,
		other_choice=ours and not same, replaced=entry)


def _record_network(kind, state_path, info, result, selection, now, data, reference, previous_existed, other_choice=False,
		replaced=None):
	"""Saves the state of an installed cables.xml or terrestrial.xml (data: the file as placed, reference: the file
	before; other_choice: that one was of another choice of countries; replaced: its entry, with_choice). -> the result,
	action installed."""
	f = NETWORK_FILES[kind]
	state = load_json(state_path)
	stamp = int(now if now is not None else time.time())
	kept = previous_choice(replaced or state.get(kind), previous_existed)
	state[kind] = {"time": stamp, "installed_time": stamp, "installed_sha": sha1_checksum(data).hexdigest(), "created": info["created"],
		"networks": info["networks"], "transponders": info["transponders"], "active": False, "ok": True,
		"before": in_use_network(state, kind, previous_existed),
		"changes": network_changes(data, reference, kind, not previous_existed, other_choice),
		"message": f"installed ({info['networks']} {f['networks']}, {info['transponders']} transponders"
		+ (f", created {info['created']}" if info["created"] else "") + ")"}
	if selection:
		state[kind]["selection"] = selection.get("key", "all")
		if selection.get("filtered") and selection.get("whole"):
			state[kind]["whole"] = selection["whole"]
	state[kind].update(kept)
	save_keys(state_path, state, kind)
	remember_install(state_path, kind, state[kind])
	return dict(result, action="installed")


def previous_choice(entry, kept):
	"""The choice of the lists the backup (.previous) stands for, kept next to the choice of the list itself, so that
	previous puts both back: {"previous_selection": ...} when the file enigma2 reads now became the backup."""
	return {"previous_selection": (entry or {}).get("selection", "all")} if kept else {}


def swapped_choice(entry, kept, selection=None):
	"""The choices after a restore: the list put back takes the choice of the backup (or selection: "all" for the
	image's or the user's own file), and the file it replaces, when it became the backup, gives it its choice."""
	entry = entry or {}
	out = {"selection": entry.get("previous_selection", "all") if selection is None else selection}
	if kept:
		out["previous_selection"] = entry.get("selection", "all")
	return out


def _remember_selection(state_path, kind, selection):
	"""An unchanged list keeps the choice it stands for, and the numbers of the whole list now unless those differ too much
	(written only when something differs)."""
	entry = load_json(state_path).get(kind)
	if not isinstance(entry, dict) or not entry.get("installed_sha"):
		return
	new = {"selection": selection.get("key", "all")}
	if selection.get("filtered") and selection.get("whole") and not whole_deviation(selection["whole"], entry.get("whole"), kind):
		new["whole"] = selection["whole"]
	if any(entry.get(key, "all") != value for key, value in new.items()):
		update_json(state_path, lambda state: state[kind].update(new))


def restore_network(kind, which, target=None, workdir=SAT_WORKDIR, state_path=SAT_STATE, now=None):
	"""restore_list for cables.xml, terrestrial.xml or atsc.xml."""
	return restore_list(kind, which, target or network_target(kind), workdir, state_path, now)


class NoTuner(UploadError):
	"""The box has no tuner for this file: nothing is downloaded or installed."""


def tuner_word(kind):
	"""The tuner a file is for, in the messages: "cable", "terrestrial", "ATSC or QAM-B cable"."""
	return NETWORK_FILES[kind].get("tuner", NETWORK_FILES[kind]["delivery"])


def check_atsc_names(data, current, names):
	"""The list set in a tuner (names) stays in atsc.xml: enigma2 keeps it by name and would silently take the first list
	of the file when it is gone. A name that is not in the file on the box (current) either has nothing to lose."""
	old, new = network_summary(current, "atsc"), network_summary(data, "atsc")
	missing = [n for n in names or [] if old and n in old[0] and not (new and n in new[0])]
	if missing:
		raise UploadError(f"atsc.xml: set in a tuner but not in the list: {', '.join(missing[:3])}; not installed. Choose another list in the "
			"tuner setup, then update again")


REGION_TABLE_MAX_BYTES = 1024 * 1024


def update_region_table(kind, s, transport, branch, path, workdir=SAT_WORKDIR, dry_run=False, out=print):
	"""The table of old and new region names that belongs to the list at path (metadata/<kind>-region-map.json and
	metadata/<kind>-regions.json of the results), each checked against the SHA256SUMS of the branch, saved in workdir
	(regionchoice.py). Only downloaded when a checksum changed; results without it, or a download that fails, leave the
	saved table as it is and never stop the update of the list. -> the table (empty: nothing is known)."""
	saved = regionchoice.load_table(workdir, kind)
	folder = posixpath.dirname(changes_path(path, kind))
	files = [f"{folder}/{kind}-region-map.json", f"{folder}/{kind}-regions.json"]
	root = posixpath.dirname(folder)
	try:
		for attempt in (1, 2):  # the branch can change between the downloads
			listed = parse_sha256sums(download_file(s, transport, branch, posixpath.join(root, SHA256SUMS), 256 * 1024))
			sums = {posixpath.basename(f): listed.get(posixpath.relpath(f, root) if root else f) for f in files}
			if not all(sums.values()) or sums == saved.sums:
				return saved
			data = [download_file(s, transport, branch, f, REGION_TABLE_MAX_BYTES) for f in files]
			if [hashlib.sha256(d).hexdigest() for d in data] == list(sums.values()):
				break
		else:
			raise UploadError(f"it does not match {SHA256SUMS}")
		table = regionchoice.build(json.loads(data[0].decode("utf-8")), json.loads(data[1].decode("utf-8")), saved, sums)
		if not dry_run:
			os.makedirs(workdir, exist_ok=True)
			write_atomic(os.path.join(workdir, regionchoice.table_file(kind)), json.dumps(table.to_json(), ensure_ascii=False).encode("utf-8"))
		return table
	except NoAnswer:  # the server does not answer: the run ends after this one timeout
		raise
	except (UploadError, ValueError, OSError) as e:
		out(f"note: the table of region names of {file_name(kind)} is not updated: {e}")
		return saved


def update_network(kind, s, transport=urllib_transport, source=None, target=None, workdir=SAT_WORKDIR,
		state_path=SAT_STATE, dry_run=False, out=print, now=None, force=False, image=None, tuners=None, lists=None):
	"""Download (checked against SHA256SUMS), check and install cables.xml or terrestrial.xml, only on a box with a
	tuner for it. source: the satellites.xml source; the file is taken from next to it. tuners: the delivery systems
	of the box (default: tuner_deliveries()). lists: lists_context() for the countries of the choice of the lists,
	None for the full list as before. -> result dict. Raises NoTuner, UploadError, NetworkDeviation."""
	f = NETWORK_FILES[kind]
	tuners = tuner_deliveries() if tuners is None else tuners
	if f["delivery"] not in tuners:
		raise NoTuner(f"{f['file']}: this box has no {tuner_word(kind)} tuner, nothing to do")
	target = target or network_target(kind)
	branch, path = network_source(kind, source)
	data = selection = None
	_checked = True
	own = lists
	if kind not in PART_KINDS:  # no lists per country: always the whole file
		lists = None
	else:
		region_table = update_region_table(kind, s, transport, branch, path, workdir, dry_run, out)
	if lists is not None:
		lists.setdefault("region_tables", {})[kind] = region_table
		current = _read(target)
		data, selection = list_from_index(s, transport, branch, posixpath.dirname(path), kind, lists,
			current if current is not None else _read(image or network_image(kind)), out, cache=os.path.join(workdir, INDEX_NAME))
	if data is None:
		out(f"downloading {path} from {upstream(s)} branch {branch}")
		data, _checked = download_verified(s, transport, branch, path, NET_MAX_BYTES, required=True)
	if kind == "atsc":
		current = _read(target)
		check_atsc_names(data, current if current is not None else _read(image or network_image(kind)),
			tuner_settings((_read(ENIGMA2_SETTINGS) or b"").decode("utf-8", "replace"))["atsc"])
	before = _read(target)
	before = before if installed_by_us(before, load_json(state_path).get(kind), target) else None
	r = install_network(kind, data, target, workdir, state_path, dry_run, now, force, image, selection=selection)
	if r["action"] == "installed":
		note_own_changes(kind, before, data, own, state_path)
	if selection and selection.get("index"):
		r["selection"] = selection["key"]
	# a list of chosen countries: what changed is counted on the box (the changes of the repository cover every country)
	if r["action"] == "installed" and not r["first"] and not (selection or {}).get("filtered"):
		repo = download_changes(s, transport, branch, path, kind)
		if repo is not None:
			apply_repository_changes(kind, repo, state_path)
	if r.get("forced"):
		out("installed although it differs a lot from the file on the box (forced): " + r["forced"])
	if r.get("unchecked"):
		out(f"note: the current file is {r['unchecked']}: the deviation rules apply only against a list of this project")
	if r["action"] == "unchanged":
		out(f"unchanged: {target} is already this version")
	elif r["action"] == "would install":
		out(f"would install {r['networks']} {f['networks']}, {r['transponders']} transponders to {target}"
			+ (" (checked against SHA256SUMS)" if _checked else ""))
	else:
		out(f"installed {r['networks']} {f['networks']}, {r['transponders']} transponders to {target}; active after the next restart of the GUI")
	return r


# --- Lists per country and per position (docs/how-it-works/lists-per-country.md) -------------------------------------
# The results branch publishes every list also in parts (formats/enigma2/index.json, <kind>/<code>.xml): a box can
# take only the countries (cable, terrestrial) and orbital positions (satellite) it uses. The choice is shared with
# channel-lists-update.sh and the lite plugin (LISTS_CONF). What a tuner is set to (a region, a provider, a position)
# always goes into the list, also outside the choice: enigma2 keeps those settings by name and would silently jump to
# the first line of the list if the name were missing.

LISTS_CONF = "/etc/channel-lists-update.conf"  # the settings of the script; for these keys also of the plugin
LISTS_KEYS = {"satellites": "POSITIONS", "cables": "CABLE_COUNTRIES", "terrestrial": "TERRESTRIAL_COUNTRIES"}
COUNTRIES_KEY = "COUNTRIES"  # cable and terrestrial at once; CABLE_COUNTRIES / TERRESTRIAL_COUNTRIES win
SEARCH_KEY = "SEARCH_LISTS"  # short (CableBruteforce Kurz only, the default) or extended (every search list)
SEARCH_CHOICES = ("short", "extended")
LISTS_CONF_KEYS = tuple(LISTS_KEYS.values()) + (COUNTRIES_KEY, SEARCH_KEY)
TUNERS_FILE = SAT_WORKDIR + "/tuners"  # written by the plugin and the lite plugin: one position per line, "rotor", "site LON LAT"
ENIGMA2_SETTINGS = "/etc/enigma2/settings"
INDEX_NAME = "index.json"
INDEX_MAX_BYTES = 256 * 1024
MERGED_MAX_BYTES = 4 * 1024 * 1024  # a list this box puts together itself (all countries of a frozen full list)
MIN_ELEVATION = 10.0  # degrees: the visible arc of a positioner (the plugin's proposal)
# The default of the satellite list depends on the box (provisional limits, to be set after the
# performance measurements): a weak box (MIPS, or less than BOX_WEAK_MEMORY_MB) takes the positions of
# its tuners, every other box all satellites. Memory is MemTotal rounded up to a power of two (a box with 1 GB shows
# about 700 MB, the rest is kept for video). Cable and terrestrial: the countries of the proposal everywhere.
BOX_WEAK_ARCHS = ("mips",)
BOX_WEAK_MEMORY_MB = 512
BOX_STRONG_MEMORY_MB = 1024
MEMINFO = "/proc/meminfo"
_POSITION = re.compile(r"^(\d{1,3}(?:\.\d)?)([ew])$")


def read_lists_conf(path=None):
	"""{key: value} of the keys of the lists in the settings file of the script (the last line of a key wins, as there);
	missing keys are left out. Nothing else of the file is read."""
	out = {}
	try:
		with open(path or LISTS_CONF, encoding="utf-8", errors="replace") as f:
			for line in f:
				key, sep, value = line.rstrip("\r\n").partition("=")
				if sep and key in LISTS_CONF_KEYS:
					out[key] = value.strip()
	except OSError:
		pass
	return out


def write_lists_conf(values, path=None):
	"""Set (value) or remove (None or "") keys of the lists in the settings file of the script; every other line stays.
	A file with nothing left in it is removed, and none is made for the defaults only."""
	path = path or LISTS_CONF
	try:
		with open(path, encoding="utf-8", errors="surrogateescape") as f:  # bytes that are not UTF-8 stay as they are
			lines = f.read().splitlines()
	except FileNotFoundError:
		lines = None
	for key in values:
		if key not in LISTS_CONF_KEYS:
			raise ValueError("not a key of the lists: %s" % key)
	keep = [line for line in lines or [] if line.partition("=")[0] not in values]
	keep += ["%s=%s" % (k, v) for k, v in values.items() if v]
	if not any(line.strip() for line in keep):
		if lines is not None:
			os.remove(path)
		return
	data = ("\n".join(keep) + "\n").encode("utf-8", "surrogateescape")
	write_atomic(path, data)
	try:
		os.chmod(path, 0o644)  # NOSONAR - the lists settings, shared with the shell script, hold no secret
	except OSError:
		pass


def selection_text(kind, conf):
	"""The raw choice of kind in the settings ("" when none is set): POSITIONS, or CABLE_COUNTRIES /
	TERRESTRIAL_COUNTRIES, else COUNTRIES."""
	text = (conf.get(LISTS_KEYS[kind]) or "").strip()
	if not text and kind != "satellites":
		text = (conf.get(COUNTRIES_KEY) or "").strip()
	return text


def parse_position(text):
	"""'19.2E', '19.2e', '192' (tenths, west negative) -> tenths; None when it is no position."""
	text = str(text).strip().lower()
	if re.fullmatch(r"-?\d{1,4}", text):
		pos = int(text)
		return pos if -1800 <= pos <= 1800 else None
	m = _POSITION.match(text)
	if not m:
		return None
	pos = int(round(float(m.group(1)) * 10))
	return None if pos > 1800 else (-pos if m.group(2) == "w" else pos)


def parse_selection(kind, text):
	"""-> (mode, value): ("all", None), ("auto", None), ("list", [codes or positions]) or, for satellites,
	("range", (west, east)) for '30W-45E'; None for "" (not set). Raises UploadError for anything else."""
	text = str(text or "").strip().lower().replace(" ", "")
	if not text:
		return None
	if text in ("all", "auto"):
		return text, None
	if kind == "satellites":
		m = re.fullmatch(r"(\d{1,3}(?:\.\d)?[ew])-(\d{1,3}(?:\.\d)?[ew])", text)
		if m:
			a, b = parse_position(m.group(1)), parse_position(m.group(2))
			if a is not None and b is not None:
				return "range", (min(a, b), max(a, b))
		out = []
		for item in text.split(","):
			pos = parse_position(item)
			if pos is None:
				raise UploadError(f"invalid position {item!r}: use 19.2E,13.0E, auto, all or a range such as 30W-45E")
			if pos not in out:
				out.append(pos)
		return "list", out
	out = []
	for item in text.split(","):
		if not re.fullmatch(r"[a-z]{2}", item) or not countries.valid(item.upper()):
			raise UploadError(f"invalid country {item!r}: use two-letter codes such as nl,de, auto or all")
		if item not in out:
			out.append(item)
	return "list", out


def format_selection(kind, mode, value=None):
	"""The text of a choice for the settings file (the inverse of parse_selection)."""
	if mode in ("all", "auto"):
		return mode
	if mode == "range":
		return "%s-%s" % (format_position(value[0]), format_position(value[1]))
	if kind == "satellites":
		return ",".join(format_position(p) for p in value)
	return ",".join(value)


def box_strength(machine=None, meminfo=MEMINFO):
	"""weak (MIPS, or less than BOX_WEAK_MEMORY_MB), strong (ARM with at least BOX_STRONG_MEMORY_MB) or middle."""
	if machine is None:
		try:
			machine = os.uname().machine
		except (AttributeError, OSError):
			machine = ""
	arch = str(machine or "").lower()
	memory = 0
	try:
		with open(meminfo, encoding="utf-8", errors="replace") as f:
			for line in f:
				if line.startswith("MemTotal:"):
					memory = int(line.split()[1]) // 1024
					break
	except (OSError, ValueError, IndexError):
		memory = 0
	nominal = 1
	while memory and nominal < memory:
		nominal *= 2
	if arch.startswith(BOX_WEAK_ARCHS) or (memory and nominal < BOX_WEAK_MEMORY_MB):
		return "weak"
	if arch.startswith(("arm", "aarch")) and memory and nominal >= BOX_STRONG_MEMORY_MB:
		return "strong"
	return "middle"


def default_selection(kind, strength):
	"""What a box takes without a choice: the countries of the proposal for cable and terrestrial; for satellites the
	positions of the tuners on a weak box, else all."""
	if kind == "satellites":
		return "auto" if strength == "weak" else "all"
	return "auto"


def read_tuners(path=TUNERS_FILE):
	"""The tuners as the plugin or the lite plugin saw them (TUNERS_FILE): {"positions": [...], "rotor": bool,
	"site": (longitude, latitude) or None}; None when the file is missing."""
	try:
		with open(path, encoding="utf-8", errors="replace") as f:
			text = f.read()
	except OSError:
		return None
	return parse_tuners(text)


def parse_tuners(text):
	out = {"positions": [], "rotor": False, "site": None}
	for line in str(text).splitlines():
		bits = line.split()
		if not bits:
			continue
		if re.fullmatch(r"-?\d{1,4}", bits[0]):
			pos = int(bits[0])
			if pos >= 3600 or pos < -1800:  # 3600/3601 (automatic, nothing connected) is no position
				continue
			pos = pos - 3600 if pos > 1800 else pos
			if pos not in out["positions"]:
				out["positions"].append(pos)
		elif bits[0] == "rotor":
			out["rotor"] = True
		elif bits[0] == "site" and len(bits) == 3:
			try:
				out["site"] = (float(bits[1]), float(bits[2]))
			except ValueError:
				pass
	out["positions"].sort()
	return out


def format_tuners(positions, rotor=False, site=None):
	"""The text of TUNERS_FILE (the lite plugin writes the same)."""
	tenths = {int(p) - 3600 if int(p) > 1800 else int(p) for p in positions if -1800 <= int(p) < 3600}  # not 3600/3601
	lines = ["%d" % p for p in sorted(tenths)]
	if rotor:
		lines.append("rotor")
	if site:
		lines.append("site %.2f %.2f" % (site[0], site[1]))
	return "\n".join(lines) + "\n"


def remember_tuners_file(positions, rotor=False, site=None, path=TUNERS_FILE):
	"""Write TUNERS_FILE only when it changes (no flash write at every start)."""
	text = format_tuners(positions, rotor, site).encode()
	if _read(path) == text:
		return False
	os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
	write_atomic(path, text)
	return True


_SETTING = re.compile(r"^config\.Nims\.(\d+)\.(.+?)=(.*)$")  # NOSONAR - polynomial at worst; one short line or text of the box itself
# The configMode of a satellite tuner without a dish of its own.
TUNER_IDLE_MODES = ("nothing", "equal", "loopthrough", "satposdepends")


def tuner_settings(text):
	"""What /etc/enigma2/settings says about the tuners (only values that differ from enigma2's defaults are written
	there): {"terrestrial": [region names], "cables": [provider names], "atsc": [list names], "positions": [...], "rotor": bool,
	"site": (longitude, latitude) or None}. Both forms of the keys: OpenATV (dvbt., dvbc., dvbs.) and OpenPLi and
	older images (none, cable.); atsc.atsc or atsc for the list of atsc.xml."""
	out = {"terrestrial": [], "cables": [], "atsc": [], "positions": [], "rotor": False, "site": None}
	lon = lat = None
	east = north = True
	settings = []
	for line in str(text or "").splitlines():
		m = _SETTING.match(line.strip())
		if not m:
			continue
		key, value = m.group(2), m.group(3).strip()
		for prefix in ("dvbt.", "dvbc.", "dvbs.", "cable."):
			if key.startswith(prefix) and not (prefix == "cable." and not key.startswith("cable.scan_provider")):
				key = key[len(prefix):]
				break
		settings.append((m.group(1), key, value))
	# A satellite tuner that follows another one (equal, loopthrough, satposdepends) or is not used (nothing) has no
	# dish of its own: what is left of its earlier setting in the file does not count.
	idle = set(slot for slot, key, value in settings if key == "configMode" and value in TUNER_IDLE_MODES)
	for slot, key, value in settings:
		if key == "terrestrial" and value and value not in out["terrestrial"]:
			out["terrestrial"].append(value)
		elif key == "scan_provider" and value and value not in out["cables"]:
			out["cables"].append(value)
		elif key in ("atsc", "atsc.atsc") and value and value not in out["atsc"]:
			out["atsc"].append(value)
		elif slot in idle:
			continue
		elif re.fullmatch(r"diseqc[ABCD]", key) and re.fullmatch(r"-?\d{1,4}", value):
			pos = int(value)
			if pos < 3600:  # 3600: automatic, 3601: nothing connected (the simple mode of enigma2)
				out["positions"].append(pos - 3600 if pos > 1800 else pos)
		elif re.fullmatch(r"advanced\.sat\.(\d{1,4})\.lnb", key) and value not in ("", "0"):
			pos = int(key.split(".")[2])
			if pos > 3600:  # 3601-3604: every satellite on one LNB
				out["rotor"] = True
			else:
				out["positions"].append(pos - 3600 if pos > 1800 else pos)
		elif key in ("diseqcMode",) and value.startswith("positioner"):
			out["rotor"] = True
		elif re.fullmatch(r"advanced\.lnb\.\d+\.diseqcMode", key) and value == "1_2":
			out["rotor"] = True
		elif key == "longitude":
			lon = _degrees(value)
		elif key == "latitude":
			lat = _degrees(value)
		elif key == "longitudeOrientation":
			east = value != "west"
		elif key == "latitudeOrientation":
			north = value != "south"
	out["positions"] = sorted(set(out["positions"]))
	if lon is not None and lat is not None:
		out["site"] = (lon if east else -lon, lat if north else -lat)
	return out


def _degrees(text):
	try:
		return float(str(text).strip().strip("[]").replace(", ", "."))
	except ValueError:
		return None


def tuner_fingerprint(settings_text, tuners_text=b""):
	"""Changes when the tuner setup changes: the sorted config.Nims. lines of the settings and TUNERS_FILE."""
	lines = sorted(line for line in str(settings_text or "").splitlines() if line.startswith("config.Nims."))
	h = sha1_checksum("\n".join(lines).encode("utf-8", "replace"))
	h.update(tuners_text or b"")
	return h.hexdigest()


def network_countries(data):
	"""{name: alpha-3 code ("" without one)} of the networks of a cables.xml or terrestrial.xml (the file on the box);
	{} when it can not be read."""
	if not data:
		return {}
	try:
		root = parse_box_xml(data, "list")
	except UploadError:
		return {}
	out = {}
	for net in root:
		name = net.get("name")
		if name:
			out.setdefault(name, str(net.get("countrycode", "")).strip().upper())
	return out


def alpha3_table(index):
	"""alpha-3 -> code of the part, from the index (the script reads the same; no table of its own on the box)."""
	return {p.get("alpha3"): p.get("code") for p in index.get("parts", []) if p.get("group") == "country" and p.get("alpha3")}


def visible_arc(longitude, latitude, min_elevation=MIN_ELEVATION):
	"""(west, east) in tenths: the orbital positions seen at least min_elevation degrees above the horizon from a site
	(longitude east positive, latitude north positive); None when no position is."""
	import math
	phi = math.radians(latitude)
	best = None
	for tenth in range(0, 901):
		delta = math.radians(tenth / 10.0)
		cos_beta = math.cos(phi) * math.cos(delta)
		beta = math.acos(max(-1.0, min(1.0, cos_beta)))
		if beta == 0:
			best = tenth
			continue
		elevation = math.degrees(math.atan2(cos_beta - 0.15127, math.sin(beta)))
		if elevation >= min_elevation:
			best = tenth
		else:
			break
	if best is None:
		return None
	centre = int(round(longitude * 10))
	return max(-1800, centre - best), min(1800, centre + best)


# --- what changed for this box ------------------------------------------------------------------------------------
#
# After an update: what changed for the satellites, regions and providers set in the tuners. The changes files of the
# results say what the newest run changed, for everyone; a box that updates once a week missed the runs in between. So
# the box compares the list it had with the new one, and only its own part of them. It is kept in state.json
# ("own_changes") until the plugin told it (changes.own_note).
#
# Only what matters for reception counts: a transponder that came or went, or that has another symbol rate, system,
# modulation or stream. A frequency within the tolerance, another FEC and a value that was not known before change
# nothing for the user: the tuner finds them out itself.

OWN_CHANGES = "own_changes"
OWN_ENTRIES = 20  # satellites, regions or providers kept per list
OWN_LINES = 20  # lines kept per satellite, region or provider
OWN_LIST = {
	# kind: frequency, its tolerance, what tells two transponders on one frequency apart, what counts as changed
	"satellites": ("frequency", 2000, ("polarization", "is_id", "t2mi_plp_id"), ("symbol_rate", "system", "modulation", "pls_mode", "pls_code")),
	"cables": ("frequency", 1000, (), ("symbol_rate", "modulation")),
	"terrestrial": ("centre_frequency", 1000000, ("plp_id",), ("system",)),
	"atsc": ("frequency", 1000000, (), ("modulation", "system")),
}
OWN_UNKNOWN = {"modulation": 0, "system": -1}  # enigma2's "auto"


def own_positions(ctx):
	"""The orbital positions (tenths, west negative) this box receives: those set in the tuners; with a positioner, which
	reaches all of them, also those in its channel list."""
	tuners = (ctx or {}).get("tuners") or {}
	out = {int(p) - 3600 if int(p) > 1800 else int(p) for p in tuners.get("positions") or ()}
	if tuners.get("rotor"):
		for line in (_read(LAMEDB) or b"").decode("utf-8", "replace").splitlines():
			try:
				value = sat_values(line)
			except UploadError:
				continue
			if value:
				out.add(value["pos"])
	return out


def _own_satellites(data, positions):
	"""{position: (name, [transponders])} of the satellites of positions."""
	out = {}
	for sat in parse_box_xml(data, "satellites.xml").findall("sat"):
		pos = strtol_whole(sat.get("position"))
		if pos is None:
			continue
		pos = pos - 3600 if pos > 1800 else pos
		if pos in positions:
			tps = out.setdefault(pos, (sat.get("name") or "", []))[1]
			for tp in sat.findall("transponder"):
				tps.append({k: strtol_whole(v) for k, v in tp.attrib.items()})
	return out


def _own_label(kind, tp):
	freq = (tp.get(OWN_LIST[kind][0]) or 0) / (1000.0 if kind in ("satellites", "cables") else 1000000.0)
	text = ("%.3f" % freq).rstrip("0").rstrip(".")
	if kind == "satellites":
		return "%.0f %s %d" % (freq, "HVLR"[(tp.get("polarization") or 0) & 3], (tp.get("symbol_rate") or 0) // 1000)
	return "%s MHz" % text


def _own_changed(kind, a, b):
	for key in OWN_LIST[kind][3]:
		x, y = a.get(key), b.get(key)
		if x is None or y is None or x == y or OWN_UNKNOWN.get(key) in (x, y):
			continue
		if key != "symbol_rate" or abs(x - y) > 0.005 * max(x, y):
			return True
	return False


def _own_differences(kind, old, new):
	"""(added, removed, changed) between two lists of transponders. The nearest pair first, each once. A line without a pair
	is not removed when its frequency is still there: several lines of it became one."""
	freq, tolerance, same, _changed = OWN_LIST[kind]
	pairs = sorted((abs((a.get(freq) or 0) - (b.get(freq) or 0)), _own_changed(kind, a, b), i, n) for i, a in enumerate(old) for n, b in enumerate(new)
		if abs((a.get(freq) or 0) - (b.get(freq) or 0)) <= tolerance and all(_stream(a, k) == _stream(b, k) for k in same))
	left, right, changed = set(range(len(old))), set(range(len(new))), []
	for _distance, _differs, i, n in pairs:
		if i in left and n in right:
			left.remove(i)
			right.remove(n)
			if _own_changed(kind, old[i], new[n]):
				changed.append(new[n])
	left -= {i for distance, _differs, i, _n in pairs if not distance}
	return [new[n] for n in right], [old[i] for i in left], changed


def own_difference(kind, old, new):
	"""{"added", "removed", "changed", "lines"} between two lists of transponders."""
	freq = OWN_LIST[kind][0]
	added, removed, changed = _own_differences(kind, old, new)
	lines = [sign + " " + _own_label(kind, tp) for sign, tps in (("+", added), ("-", removed), ("~", changed))
		for tp in sorted(tps, key=lambda t: t.get(freq) or 0)]
	return {"added": len(added), "removed": len(removed), "changed": len(changed), "lines": lines[:OWN_LINES]}


def _stream(tp, key):
	"""-1 is "no stream", as a missing attribute."""
	value = tp.get(key)
	return -1 if value is None else value


def _own_name(name, loaded, table):
	"""The region or provider set in a tuner in a list where it may have another name; None when it is not sure which one
	(a region that was split: the plugin asks)."""
	if name in loaded or not table:
		return name if name in loaded else None
	found, how, _options = table.find(name, loaded)
	return found if how == regionchoice.SAME else None


def own_changes(kind, old, new, ctx, other_choice=False):
	"""What changed from the list old to new (bytes) for this box -> [{"kind", "name", "short", "added", "removed", "changed",
	"lines"}], only where something changed. ctx: lists_context(). What was not in old has nothing to compare with. other_choice:
	old was of another choice of the lists, so a satellite that is not in new left by the choice and did not disappear."""
	pairs = []
	try:
		if kind == "satellites":
			positions = own_positions(ctx)
			if not positions or not old:
				return []
			a, b = _own_satellites(old, positions), _own_satellites(new, positions)
			for pos in sorted(a):
				if other_choice and pos not in b:
					continue
				name, tps = b.get(pos) or (a[pos][0], [])
				pairs.append((name or a[pos][0], "%.1f%s" % (abs(pos) / 10.0, "W" if pos < 0 else "E"), a[pos][1], tps))
		else:
			names = ((ctx or {}).get("settings") or {}).get(kind) or []
			if not names or not old:
				return []
			a = dict(read_network_file(old, kind, parse_box_xml)["networks"])
			b = dict(read_network_file(new, kind, parse_box_xml)["networks"])
			table = ((ctx or {}).get("region_tables") or {}).get(kind)
			for name in names:
				before, now = _own_name(name, a, table), _own_name(name, b, table)
				if before is not None and now is not None:
					pairs.append((now, now, a[before], b[now]))
	except UploadError:
		return []
	out = [dict(own_difference(kind, x, y), kind=kind, name=name, short=short) for name, short, x, y in pairs]
	return [e for e in out if e["added"] or e["removed"] or e["changed"]]


def keep_own_changes(kind, entries, state_path=None):
	"""Saves the entries of an installed list. What the user was not told yet stays and is added up."""
	def merge(state):
		mine = state.get(OWN_CHANGES) if isinstance(state.get(OWN_CHANGES), dict) else {}
		kept = [e for e in mine.get(kind) or [] if not e.get("told")]
		for e in entries:
			old = next((x for x in kept if x.get("name") == e["name"] or x.get("short") == e["short"]), None)
			if old is None:
				kept.append(dict(e, lines=e["lines"][:OWN_LINES], told=False))
			else:
				old.update(name=e["name"], lines=(old["lines"] + e["lines"])[:OWN_LINES],
					**{k: old[k] + e[k] for k in ("added", "removed", "changed")})
		mine[kind] = kept[:OWN_ENTRIES]
		if entries or OWN_CHANGES in state:
			state[OWN_CHANGES] = mine
	update_json(state_path or SAT_STATE, merge)


def own_changes_told(state_path=None):
	"""The plugin showed them (the note after switching on, or "What's new")."""
	def told(state):
		for entries in (state.get(OWN_CHANGES) or {}).values():
			for e in entries:
				e["told"] = True
		news = state[NEW_CHANNELS].get("news") if isinstance(state.get(NEW_CHANNELS), dict) else None
		if news:
			news["told"] = True
	update_json(state_path or SAT_STATE, told)


def forget_own_changes(kind, state_path=None):
	"""Another list was put back: what the update changed no longer holds."""
	def forget(state):
		if isinstance(state.get(OWN_CHANGES), dict):
			state[OWN_CHANGES].pop(kind, None)
	update_json(state_path or SAT_STATE, forget)


def note_own_changes(kind, before, data, ctx, state_path=None, other_choice=False):
	"""After an installation. before: the list of this project that was replaced, None for any other list (the first
	installation: everything is different, and the user just asked for it). Never raises."""
	try:
		keep_own_changes(kind, own_changes(kind, before, data, ctx, other_choice) if before else [], state_path)
	except Exception as e:  # never let the news stop the update of a list
		print(f"what changed for this receiver: {type(e).__name__}: {e}")


# --- the transponders to search for new channels ("Add new channels automatically") --------------------------------
#
# Off by default. With it on, the plugin asks an update to keep the new and changed transponders of this box in state.json
# ("new_channels", "queue"). It searches them in standby (plugin.NewChannelsJob), each once.

NEW_CHANNELS = "new_channels"
NEW_QUEUE = 200  # transponders that wait at most
NEW_SEARCHED_KEEP = 60 * 86400  # seconds: a line that leaves the list and comes back is not searched again within this time


def new_transponders(old, new, ctx):
	"""The new and changed satellite transponders from the list old to new (bytes) for the satellites of this box, as
	[position (west negative), frequency, polarization, symbol rate, stream, T2MI PLP, system, modulation, PLS code]. What is not in both lists as a
	satellite has nothing to compare with: a new dish does not mean that everything on it is new."""
	positions = own_positions(ctx)
	if not positions or not old:
		return []
	a, b = _own_satellites(old, positions), _own_satellites(new, positions)
	out = []
	for pos in sorted(set(a) & set(b)):
		added, _removed, changed = _own_differences("satellites", a[pos][1], b[pos][1])
		for row in sorted([pos, tp.get("frequency") or 0, tp.get("polarization") or 0, tp.get("symbol_rate") or 0, _stream(tp, "is_id"),
				_stream(tp, "t2mi_plp_id")] + [_stream(tp, key) for key in ("system", "modulation", "pls_code")] for tp in added + changed):
			if row not in out:
				out.append(row)
	return out


def new_transponder_key(row):
	return ":".join(str(x) for x in row)


def queue_new_transponders(before, data, ctx, state_path=None, now=None):
	"""After an installation (as note_own_changes): what the plugin still has to search. Never raises."""
	try:
		rows = new_transponders(before, data, ctx) if before else []
		if not rows:
			return
		now = int(time.time() if now is None else now)

		def merge(state):
			entry = state.get(NEW_CHANNELS) if isinstance(state.get(NEW_CHANNELS), dict) else {}
			searched = {k: t for k, t in (entry.get("searched") or {}).items() if now - t < NEW_SEARCHED_KEEP}
			queue = list(entry.get("queue") or [])
			queue += [row for row in rows if row not in queue and new_transponder_key(row) not in searched]
			state[NEW_CHANNELS] = dict(entry, queue=queue[:NEW_QUEUE], searched=searched)
		update_json(state_path or SAT_STATE, merge)
	except Exception as e:  # never let the search for channels stop the update of a list
		print(f"new transponders for this receiver: {type(e).__name__}: {e}")


def suggest_networks(kind, index, names, current, timezone, zone_tab=None, region_table=None):
	"""The proposal of countries for cable or terrestrial: the countries of the regions or providers set in the tuners
	(found by name in the list on the box, else in region_table, the table of old and new names), else the country of the time zone, never the language.
	-> {"codes": [...], "required": [...], "why": "tuner"|"timezone"|"", "names": [found names], "unknown": [names not
	found], "neighbours": [...], "note": text}."""
	have = [p["code"] for p in index.get("parts", []) if p.get("kind") == kind and p.get("group") == "country"]
	found = network_countries(current)
	table = alpha3_table(index)
	required, known, unknown = [], [], []
	for name in names:
		alpha3 = found.get(name)
		code = region_table.country(name) if alpha3 is None and region_table else table.get(alpha3, "")
		if alpha3 is None and not code:
			unknown.append(name)
			continue
		known.append(name)  # without a country: in the common part
		if code in have and code not in required:
			required.append(code)
	out = {"codes": [], "required": required, "why": "", "names": known, "unknown": unknown, "neighbours": [], "note": ""}
	if required:
		out.update(codes=list(required), why="tuner")
	else:
		tab = zone_tab if zone_tab is not None else countries.ZONE_TAB
		code = (countries.from_timezone(timezone, tab) or index.get("zones", {}).get(timezone or "", "") or "").lower()
		if code and code in have:
			out.update(codes=[code], why="timezone")
		elif code:
			out["note"] = f"no {NETWORK_FILES[kind]['file']} of {code.upper()} in the lists of the project"
		else:
			out["note"] = "no country found (no tuner setting, no time zone): choose the countries"
	near = index.get("neighbours", {})
	out["neighbours"] = sorted({c for code in out["codes"] for c in near.get(code, []) if c in have} - set(out["codes"]))
	return out


def suggest_positions(index, tuners):
	"""The proposal of positions: those of the tuners (only positions the project has); for a positioner, or a tuner
	that takes every satellite, the visible arc when the site is known, else all.
	-> {"mode": "list"|"range"|"all", "value", "required": [...], "why": "tuner"|"arc"|"", "note": text}."""
	have = [p["position"] for p in index.get("parts", []) if p.get("kind") == "satellites" and p.get("group") == "position"]
	if not tuners or not (tuners.get("positions") or tuners.get("rotor")):
		return {"mode": "all", "value": None, "required": [], "why": "", "note": "the satellites of the tuners are unknown: all satellites"}
	mine = [p for p in tuners.get("positions") or [] if p in have]
	every = tuners.get("rotor") or (have and len(set(mine)) >= len(set(have)))
	if every:
		site = tuners.get("site")
		arc = visible_arc(site[0], site[1]) if site else None
		if arc:
			return {"mode": "range", "value": arc, "required": [], "why": "arc",
				"note": "the positions seen from the site of the positioner (%s-%s)" % (format_position(arc[0]), format_position(arc[1]))}
		return {"mode": "all", "value": None, "required": [], "why": "", "note": "a positioner without a known site: all satellites"}
	if not mine:
		return {"mode": "all", "value": None, "required": [], "why": "", "note": "the positions of the tuners are not in the lists of the project: all satellites"}
	return {"mode": "list", "value": mine, "required": mine, "why": "tuner", "note": ""}


def plan_parts(kind, index, choice, required, search="short"):
	"""The parts of kind to download, in the order of the index: the common part (cable: the short one unless search is
	extended) and the chosen countries, or the chosen positions, plus every required code or position (the tuner
	settings). choice: (mode, value) of parse_selection with mode list or range. -> (parts, missing codes)."""
	mode, value = choice
	entries = [p for p in index.get("parts", []) if p.get("kind") == kind]
	if kind == "satellites":
		want = set(required or ())
		if mode == "range":
			want |= {p["position"] for p in entries if value[0] <= p["position"] <= value[1]}
		else:
			want |= set(value)
		chosen = [p for p in entries if p.get("group") == "position" and p.get("position") in want]
		missing = sorted(want - {p["position"] for p in chosen})
		return chosen, [format_position(p) for p in missing]
	want = list(value) + [c for c in required or () if c not in value]
	short = [p for p in entries if p.get("group") == "common-short"]
	common = short if short and search != "extended" else [p for p in entries if p.get("group") == "common"]
	chosen = common + [p for p in entries if p.get("group") == "country" and p.get("code") in want]
	missing = [c for c in want if c not in {p["code"] for p in chosen}]
	return chosen, missing


def merge_parts(parts_data):
	"""One list from parts (bytes, in the order of the index): the head and the root of the first, the elements of every
	part, the closing root (the same as dvbgen/parts.py merge and the awk of channel-lists-update.sh)."""
	head = tail = None
	body = []
	for data in parts_data:
		lines = data.decode("utf-8").splitlines(True)
		at = next((i for i, line in enumerate(lines) if line.startswith("<") and not line.startswith(("<?", "<!--"))), None)
		if at is None or len(lines) < at + 2:
			raise UploadError("a part of the lists is not complete")
		if head is None:
			head, tail = "".join(lines[:at + 1]), lines[-1]
		body.append("".join(lines[at + 1:-1]))
	if head is None:
		raise UploadError("no parts to put together")
	return (head + "".join(body) + tail).encode("utf-8")


PART_KINDS = ("satellites", "cables", "terrestrial")  # the lists with parts; atsc.xml is always taken whole
PART_PATH = re.compile(r"(?:%s)/[A-Za-z0-9_][A-Za-z0-9._-]*\.xml" % "|".join(PART_KINDS))  # as dvbgen/parts.py


def download_index(s, transport, branch, folder, cache=None):
	"""index.json of the lists folder, checked against SHA256SUMS; None when the source has none (an older results
	branch, a source of its own). An index that is there but can not be read now (no answer, a server error, the rate
	limit, a checksum that does not match) raises TemporaryError: "no index" would mean the lists of every country, for a
	box that has those of one. cache: where a good index is kept for the screens of the plugin
	and for channel-lists-update.sh: the bytes of the results, which the script reads line by line (written only when it
	changed)."""
	try:
		data, checked = download_verified(s, transport, branch, posixpath.join(folder, INDEX_NAME), INDEX_MAX_BYTES, required=False)
		index = json.loads(data.decode("utf-8"))
	except TemporaryError:
		raise
	except (UploadError, ValueError, UnicodeDecodeError):
		return None
	if not checked or not isinstance(index, dict) or index.get("format") != 1 or not isinstance(index.get("parts"), list):
		return None
	if not all(isinstance(p, dict) for p in index["parts"]):
		return None
	# a kind of list this version does not know (a newer results branch) is left out; its paths are never used
	index["parts"] = [p for p in index["parts"] if p.get("kind") in PART_KINDS]
	if not all(isinstance(p.get("path"), str) and PART_PATH.fullmatch(p["path"]) for p in index["parts"]):
		return None  # a part outside <kind>/<name>.xml of the lists folder: the whole index is not used
	if cache:
		try:
			if _read(cache) != data:
				write_atomic(cache, data)
		except OSError:
			pass
	return index


def json_source(s, transport=urllib_transport):
	"""The JSON lists of the setting json_draft (a test, off by default), None when it is not set. ValueError or UploadError when
	they can not be read."""
	base = (s.get("json_draft") or "").strip()
	if not base:
		return None
	if not base.startswith(("https://", "/")) or ".." in base:
		raise ValueError("json_draft is not a folder (/...) or an https address: %.80s" % base)

	def read(address):
		if address.startswith("/"):
			data = _read(address)
			if data is None:
				raise ValueError("%s is not there" % address)
			return data
		status, raw, _headers = _request(s, transport, "GET", address, {"User-Agent": f"channel-lists-update/{VERSION}"})
		if status != 200:
			raise ValueError("%s: answer %s" % (address, status))
		return raw
	return _load_module("tuninglists").Source(base, read)  # only now: without the setting nothing depends on it


def json_parts(s, transport, entries, say):
	"""{path of a part: its xml, made from the JSON lists}: only with the setting json_draft. What the JSON can not give is
	said, and comes from the xml as always."""
	out = {}
	wanted = [p for p in entries if p.get("group") in ("country", "position")]
	try:
		source = json_source(s, transport) if wanted else None
		for p in wanted if source else ():
			out[p["path"]] = source.part(p["kind"], p)
	except (UploadError, ValueError, KeyError, TypeError, AttributeError, ImportError) as e:
		say(f"note: test with the JSON lists: {str(e)[:200]}; the xml is used for the rest")
	if out:
		say(f"test: {len(out)} of the {len(wanted)} parts were made from the JSON lists")
	return out


def download_parts(s, transport, branch, folder, entries, say=print):
	"""The parts (bytes), each checked against the checksum of the index. Raises UploadError on a mismatch."""
	out = []
	made = json_parts(s, transport, entries, say)
	for p in entries:
		if p["path"] in made:
			out.append(made[p["path"]])
			continue
		path = posixpath.join(folder, p["path"])
		data = download_file(s, transport, branch, path, MERGED_MAX_BYTES)
		if hashlib.sha256(data).hexdigest() != p.get("sha256"):
			raise UploadError(f"{p['path']} does not match index.json of the results")
		out.append(data)
	return out


def lists_context(conf_path=None, settings_path=ENIGMA2_SETTINGS, tuners=None, timezone=None, strength=None,
		temporary_all=False, zone_tab=None):
	"""What the choice of the lists depends on, read once per run: the settings of the lists, the tuner settings of
	enigma2, the tuners the plugin saw (TUNERS_FILE; else the satellite settings of enigma2), the time zone and the
	strength of the box. temporary_all: take the full lists once (to set up a new tuner), whatever the choice."""
	settings_data = _read(settings_path) or b""
	settings = tuner_settings(settings_data.decode("utf-8", "replace"))
	tuners_text = _read(TUNERS_FILE) or b""
	if tuners is None:
		tuners = read_tuners()
	if tuners is None and (settings["positions"] or settings["rotor"]):
		tuners = {"positions": settings["positions"], "rotor": settings["rotor"], "site": settings["site"]}
	return {"conf": read_lists_conf(conf_path), "settings": settings, "tuners": tuners,
		"timezone": timezone if timezone is not None else countries.system_timezone(),
		"strength": strength or box_strength(), "temporary_all": temporary_all, "zone_tab": zone_tab,
		"fingerprint": tuner_fingerprint(settings_data.decode("utf-8", "replace"), tuners_text)}


def choose_lists(kind, ctx, index, current):
	"""The decision for kind: {"mode": "all"|"parts", "parts": [...], "key": the choice in the state, "why", "notes",
	"names": tuner names that must be in the list, "networks"/"transponders": the exact counts}."""
	notes = []
	raw = selection_text(kind, ctx["conf"])
	try:
		choice = parse_selection(kind, raw)
	except UploadError as e:
		notes.append(f"{e}; the default is used")
		choice = None
	if choice is None:
		choice = (default_selection(kind, ctx["strength"]), None)
	if ctx.get("temporary_all"):
		return {"mode": "all", "parts": [], "key": "all", "why": "temporary", "notes": ["all lists, for now"], "names": []}
	mode, value = choice
	if mode == "all":
		return {"mode": "all", "parts": [], "key": "all", "why": "chosen", "notes": notes, "names": []}
	search = (ctx["conf"].get(SEARCH_KEY) or "short").strip().lower()
	if kind == "satellites":
		proposal = suggest_positions(index, ctx.get("tuners"))
		required = proposal["required"]
		if mode == "auto":
			if proposal["mode"] == "all":
				return {"mode": "all", "parts": [], "key": "all", "why": "", "notes": notes + [proposal["note"]], "names": []}
			choice, why = (proposal["mode"], proposal["value"]), proposal["why"]
		else:
			why = "chosen"
		names = []
	else:
		names = ctx["settings"].get(kind) or []
		proposal = suggest_networks(kind, index, names, current, ctx.get("timezone"), ctx.get("zone_tab"),
			(ctx.get("region_tables") or {}).get(kind))
		required = proposal["required"]
		if proposal["unknown"]:
			notes.append("not in the list on the box, so the country is unknown: " + ", ".join(proposal["unknown"]))
		if mode == "auto":
			if not proposal["codes"]:
				return {"mode": "all", "parts": [], "key": "all", "why": "", "notes": notes + [proposal["note"]], "names": []}
			choice, why = ("list", proposal["codes"]), proposal["why"]
		else:
			why = "chosen"
		names = proposal["names"]
	parts, missing = plan_parts(kind, index, choice, required, search)
	if missing:
		notes.append("not in the lists of the project: " + ", ".join(missing))
	if not [p for p in parts if p.get("group") in ("country", "position")]:
		return {"mode": "all", "parts": [], "key": "all", "why": "", "notes": notes + ["nothing of the choice in the lists: all"], "names": []}
	codes = [p["code"] for p in parts]
	extra = [c for c in required if choice[0] == "list" and c not in choice[1]] if kind != "satellites" else []
	if extra:
		notes.append("also %s: set in a tuner" % ", ".join(x.upper() for x in extra))
	return {"mode": "parts", "parts": parts, "key": ",".join(codes), "why": why, "notes": notes, "names": names,
		"networks": sum(p["networks"] for p in parts), "transponders": sum(p["transponders"] for p in parts)}


def list_from_index(s, transport, branch, folder, kind, ctx, current, out=print, cache=None):
	"""(data, selection) of kind by the choice of the lists, or (None, None) when the full list is to be downloaded as
	before (no index, or all of a list that is not frozen). selection: for install_satellites / install_network.
	cache: where the index is kept (download_index)."""
	index = ctx.get("index_of_run", {}).get((branch, folder)) if isinstance(ctx.get("index_of_run"), dict) else None
	if index is None:
		try:
			index = download_index(s, transport, branch, folder, cache)
		except NoAnswer:
			raise
		except TemporaryError:
			if not ctx.get("temporary_all") and (selection_text(kind, ctx["conf"]) or default_selection(kind, ctx["strength"])) != "all":
				raise  # the full list is not what this box takes: another try later, the list on the box stays
			return None, None
		if index is not None:
			ctx.setdefault("index_of_run", {})[(branch, folder)] = index  # one download for the three lists of a run
	if index is None:
		if selection_text(kind, ctx["conf"]) not in ("", "all") or default_selection(kind, ctx["strength"]) != "all":
			out("note: the results have no lists per country and position yet: the full list")
		return None, None
	plan = choose_lists(kind, ctx, index, current)
	for note in plan["notes"]:
		out("note: " + note)
	entry = (index.get("lists") or {}).get(kind) or {}
	if plan["mode"] == "all":
		if not entry.get("frozen"):
			return None, {"key": "all", "whole": whole_counts(index, kind), "index": True}
		parts = [p for p in index["parts"] if p.get("kind") == kind and p.get("group") in ("common", "country", "position")]
		plan = dict(plan, parts=parts, networks=entry.get("current_networks"), transponders=entry.get("current_transponders"))
		out(f"the full {file_name(kind)} is frozen: put together from its {len(parts)} parts")
	else:
		shown = ", ".join(p["code"] for p in plan["parts"] if p.get("group") in ("country", "position"))
		out(f"{file_name(kind)}: {shown}" + {"tuner": " (set in the tuners)", "timezone": " (the time zone of the box)",
			"arc": " (the visible arc of the positioner)"}.get(plan["why"], ""))
	for attempt in (1, 2):
		try:
			data = merge_parts(download_parts(s, transport, branch, folder, plan["parts"], out))
			if kind == "cables" and any(p.get("group") == "common-short" for p in plan["parts"]) and names_not_in(data, plan["names"], ctx, kind):
				# a tuner is set to a search list that is not in the short part: this box needs all of them
				out(f"{file_name(kind)}: with every search list: one of them is set in a tuner")
				plan = choose_lists(kind, dict(ctx, conf=dict(ctx["conf"], **{SEARCH_KEY: "extended"})), index, current)
				data = merge_parts(download_parts(s, transport, branch, folder, plan["parts"], out))
			break
		except UploadError:
			if attempt == 2:
				raise
			index = download_index(s, transport, branch, folder, cache) or index  # the branch changed between the downloads
			ctx.setdefault("index_of_run", {})[(branch, folder)] = index
			plan = choose_lists(kind, ctx, index, current) if plan["mode"] == "parts" else plan
	if plan["mode"] == "all" and hashlib.sha256(data).hexdigest() != entry.get("current_sha256"):
		raise UploadError(f"{file_name(kind)}: the parts do not give the current list of the index; not installed")
	return data, {"key": plan["key"], "networks": plan.get("networks"), "transponders": plan.get("transponders"),
		"names": plan.get("names") or [], "region_table": (ctx.get("region_tables") or {}).get(kind), "positions": [p.get("position") for p in plan["parts"] if p.get("group") == "position"],
		"filtered": plan["mode"] == "parts", "whole": whole_counts(index, kind), "index": True}


def names_not_in(data, names, ctx, kind):
	"""The names set in a tuner that a list does not have, not under another name either (the table of regions)."""
	table, have = (ctx.get("region_tables") or {}).get(kind), set(network_countries(data))
	return [n for n in names if not have.intersection(table.names_for(n) if table else [n])]


def remember_lists(ctx, result=None, state_path=None):
	"""After an update by the choice of the lists (result: of update_satellites / update_network; only when the index of
	the results was used): the fingerprint of the tuner setup it was made for (the plugin updates again after a GUI
	start when the tuners changed since). Never raises."""
	if result is not None and not result.get("selection"):
		return
	state_path = state_path or SAT_STATE
	try:
		old = load_json(state_path).get("lists")
		if isinstance(old, dict) and old.get("fingerprint") == ctx.get("fingerprint"):
			return
		update_json(state_path, lambda state: state.__setitem__("lists", {"fingerprint": ctx.get("fingerprint"), "time": int(time.time())}))
	except (OSError, ValueError):
		pass


def tuners_changed(ctx, state_path=SAT_STATE):
	"""True when the tuner setup changed since the last update by the choice of the lists."""
	old = load_json(state_path).get("lists")
	return isinstance(old, dict) and old.get("fingerprint") not in (None, ctx.get("fingerprint"))


def lists_proposal(ctx, index, kinds=PART_KINDS):
	"""{kind: {"choice": text, "default": bool, "proposal": suggest_positions / suggest_networks}} for the screens."""
	out = {}
	for kind in kinds:
		raw = selection_text(kind, ctx["conf"])
		if kind == "satellites":
			proposal = suggest_positions(index, ctx.get("tuners"))
		else:
			proposal = suggest_networks(kind, index, ctx["settings"].get(kind) or [], _read(network_target(kind))
				or _read(network_image(kind)), ctx.get("timezone"), ctx.get("zone_tab"), regionchoice.load_table(SAT_WORKDIR, kind))
		out[kind] = {"choice": raw or default_selection(kind, ctx["strength"]), "default": not raw, "proposal": proposal}
	return out


def suggest_cli(ctx, transport=urllib_transport, source=None, out=print):
	try:
		s0, _ = load_config(CONFIG)
	except (OSError, ValueError, configparser.Error):
		s0 = normalize({})
	s0 = read_token(s0)  # a private upstream (a test repository) is read with the token, as by the update
	branch, path = satellites_source(source)
	try:
		index = download_index(s0, transport, branch, posixpath.dirname(path))
	except UploadError as e:
		out(f"error: {e}")
		return 1
	if index is None:
		out("the results have no lists per country and position (index.json) yet: every box takes the full lists")
		return 1
	out(f"box: {ctx['strength']} (satellites by default: {default_selection('satellites', ctx['strength'])}); "
		f"time zone: {ctx.get('timezone') or 'unknown'}")
	for kind, item in lists_proposal(ctx, index).items():
		p = item["proposal"]
		if kind == "satellites":
			shown = {"all": "all", "list": ",".join(format_position(x) for x in p["value"] or []),
				"range": format_selection(kind, "range", p["value"]) if p["value"] else ""}[p["mode"]]
		else:
			shown = ",".join(p["codes"]) or "all"
			if p["neighbours"]:
				shown += " (border area: %s)" % ",".join(p["neighbours"])
		why = {"tuner": "set in the tuners", "timezone": "the time zone", "arc": "the visible arc"}.get(p["why"], p.get("note") or "")
		out(f"{file_name(kind)}: choice {item['choice']}{' (default)' if item['default'] else ''}; proposal {shown} ({why})")
	return 0


def check_selection(kind, info, selection):
	"""The exact counts of the parts instead of the fixed minimum, and every name set in a tuner in the list."""
	if not selection or selection.get("networks") is None:
		return
	got = info["satellites"] if kind == "satellites" else info["networks"]
	if (got, info["transponders"]) != (selection["networks"], selection["transponders"]):
		raise UploadError(f"{file_name(kind)}: put together it has {got} entries and {info['transponders']} transponders, the "
			f"index says {selection['networks']} and {selection['transponders']}; not installed. The download is probably not complete: try again in a few minutes")
	table, have = selection.get("region_table"), set(info.get("names", []))
	# a region the list names differently counts too: the plugin converts the setting at the next start (regionchoice.py)
	missing = [n for n in selection.get("names") or [] if not have.intersection(table.names_for(n) if table else [n])]
	if missing:
		raise UploadError(f"{file_name(kind)}: set in a tuner but not in the list: {', '.join(missing[:3])}; not installed. Choose another "
			"region or provider in the tuner setup, then update again")


def same_selection(entry, selection):
	"""The deviation rules apply only to the same choice (a new choice changes the list on purpose)."""
	return (entry or {}).get("selection", "all") == (selection or {}).get("key", "all")


def main(argv=None, transport=urllib_transport, out=print):
	if sys.version_info < MINIMUM_PYTHON:
		out("channel_lists_update.py needs Python %d.%d or newer; this is Python %d.%d.%d" % (MINIMUM_PYTHON + tuple(sys.version_info[:3])))
		return 2
	p = argparse.ArgumentParser(description="Contribute the transponders of this receiver to the dvb-tuning repository.")
	p.add_argument("--config", default=CONFIG, help=f"settings file, INI (default {CONFIG})")
	p.add_argument("--file", help="lamedb5 or lamedb to upload (default: file= of the settings, else /etc/enigma2/lamedb5)")
	p.add_argument("--name", help="receiver name (overrides name= of the settings)")
	p.add_argument("--mode", choices=MODES, help="pr (pull request from your fork, default) or direct (maintainer only)")
	p.add_argument("--only-satellite", action=argparse.BooleanOptionalAction, default=None,
		help="drop cable/terrestrial transponders (default: yes)")
	p.add_argument("--services", action=argparse.BooleanOptionalAction, default=None,
		help="send the services (channels) of the uploaded satellite transponders too (default: yes)")
	p.add_argument("--share-cable", action=argparse.BooleanOptionalAction, default=None,
		help="opt-in: also send cable transponders and services (needs --no-only-satellite and a cable tuner; asks first, as it tells roughly where you live)")
	p.add_argument("--share-terrestrial", action=argparse.BooleanOptionalAction, default=None,
		help="opt-in: also send terrestrial transponders and services (needs --no-only-satellite and a terrestrial tuner; asks first, as it tells roughly where you live)")
	p.add_argument("--sync-fork", action=argparse.BooleanOptionalAction, default=None,
		help="mode pr: bring your fork up to date with upstream before a new branch (default: no; the token then also needs the workflow permission)")
	p.add_argument("--tool", default="cron", choices=("cron", "plugin"), help="who uploads, for the description file (default cron)")
	p.add_argument("--dry-run", action="store_true", help="show what would be uploaded, send nothing")
	p.add_argument("--test", action="store_true", help="check the settings without writing anything")
	p.add_argument("--update-satellites", action="store_true",
		help=f"install the satellites.xml of the results branch as {SATELLITES} (with --dry-run: only check it)")
	p.add_argument("--satellites-source", help=f"branch:path of that file (default {SAT_SOURCE})")
	p.add_argument("--restore-satellites", choices=SAT_RESTORE,
		help="previous: put the previous satellites.xml back; image: remove ours, so enigma2 reads the image's file again; "
		"own: put your own satellites.xml of before the first update back")
	p.add_argument("--update-cables", action="store_true",
		help="install the cables.xml of the results branch as /etc/enigma2/cables.xml (only with a cable tuner; with --dry-run: only check it)")
	p.add_argument("--update-terrestrial", action="store_true",
		help="the same for terrestrial.xml (only with a terrestrial tuner)")
	p.add_argument("--update-atsc", action="store_true",
		help="the same for atsc.xml (only with a tuner for ATSC or QAM-B cable)")
	p.add_argument("--restore-cables", choices=SAT_RESTORE, help="previous: put the previous cables.xml back; image: remove ours; "
		"own: put your own cables.xml of before the first update back")
	p.add_argument("--restore-terrestrial", choices=SAT_RESTORE, help="previous: put the previous terrestrial.xml back; image: remove "
		"ours; own: put your own terrestrial.xml of before the first update back")
	p.add_argument("--restore-atsc", choices=SAT_RESTORE, help="previous: put the previous atsc.xml back; image: remove ours; "
		"own: put your own atsc.xml of before the first update back")
	p.add_argument("--positions", help="for this run: the satellites to take (19.2E,13.0E, auto = the positions of the "
		f"tuners, all, or a range such as 30W-45E); default: POSITIONS= of {LISTS_CONF}, else all (auto on a weak box)")
	p.add_argument("--countries", help="for this run: the countries of cables.xml and terrestrial.xml (nl,de, auto = the "
		f"country of the tuner settings or the time zone, all); default: COUNTRIES= of {LISTS_CONF}, else auto")
	p.add_argument("--cable-countries", help="the same for cables.xml only (CABLE_COUNTRIES=)")
	p.add_argument("--terrestrial-countries", help="the same for terrestrial.xml only (TERRESTRIAL_COUNTRIES=)")
	p.add_argument("--search-lists", choices=SEARCH_CHOICES, help="cables.xml of chosen countries: short = only "
		"CableBruteforce Kurz (default), extended = every search list (SEARCH_LISTS=)")
	p.add_argument("--all-lists", action="store_true", help="take the full lists this once, whatever the choice (to set "
		"up a new tuner, region or provider; the next update takes the choice again)")
	p.add_argument("--save-lists", action="store_true", help=f"write --positions, --countries, ... to {LISTS_CONF} "
		"(shared with channel-lists-update.sh and the lite plugin) instead of updating")
	p.add_argument("--suggest-lists", action="store_true", help="show the proposal for the lists and why; changes nothing")
	p.add_argument("--pretend-tuner", action="append", choices=("cable", "terrestrial", "atsc"), default=[],
		help="only with --dry-run (tests): act as if the box had this tuner")
	p.add_argument("--force", action="store_true", help="with --update-satellites, --update-cables, --update-terrestrial or --update-atsc: install even when the download differs a lot from the file on the box")
	p.add_argument("--forget-token", action="store_true", help=f"remove the access token from this receiver ({TOKEN_FILE} and the settings)")
	p.add_argument("--self-test", "--selftest", dest="self_test", action="store_true",
		help="check the box, the repository and the settings (OK/WARN/FAIL per line); exit code 1 with a FAIL")
	p.add_argument("--json", action="store_true", help="with --self-test: the result as JSON (format "
		"channel-lists-update-selftest, docs/plugin/self-test-json.md), scrubbed like the report, also saved in "
		"/tmp/channellistsupdate/selftest-cli.json; exit code 1 with a FAIL")  # NOSONAR - mode 700, owner and link checked, else mkdtemp
	p.add_argument("--report", action="store_true", help="the self-test as a report for a GitHub issue (no token, IP addresses, serial numbers or GitHub user names), saved in /tmp/channellistsupdate/report.txt")
	a = p.parse_args(argv)
	if a.self_test or a.report or a.json:
		return self_test_cli(a, transport, out)
	overrides = {LISTS_KEYS["satellites"]: a.positions, COUNTRIES_KEY: a.countries, LISTS_KEYS["cables"]: a.cable_countries,
		LISTS_KEYS["terrestrial"]: a.terrestrial_countries, SEARCH_KEY: a.search_lists}
	overrides = {k: v for k, v in overrides.items() if v is not None}
	for key, value in overrides.items():
		kind = next((k for k, v in LISTS_KEYS.items() if v == key), "cables")
		if key != SEARCH_KEY:
			try:
				parse_selection(kind, value)
			except UploadError as e:
				out(f"error: {e}")
				return 2
	if a.save_lists:
		if not overrides:
			out("error: --save-lists needs --positions, --countries, --cable-countries, --terrestrial-countries or --search-lists")
			return 2
		try:
			write_lists_conf(overrides)
		except OSError as e:
			out(f"error: {e}")
			return 1
		out("saved in %s: %s" % (LISTS_CONF, ", ".join("%s=%s" % kv for kv in overrides.items())))
		return 0
	lists = lists_context(temporary_all=a.all_lists)
	lists["conf"].update(overrides)
	if a.suggest_lists:
		return suggest_cli(lists, transport, a.satellites_source, out)
	if a.forget_token:
		try:
			s0, _ = load_config(a.config)
			token_file = s0["token_file"] or TOKEN_FILE
		except (OSError, ValueError, configparser.Error):
			token_file = TOKEN_FILE
		try:
			out(forget_token(a.config, token_file))
		except (OSError, ValueError, configparser.Error) as e:
			out(f"error: {e}")
			return 1
		return 0
	try:
		s, _ = load_config(a.config)
	except FileNotFoundError:
		out(f"error: settings file {a.config} not found (see channellistsupdate.conf.example)")
		return 2
	except (ValueError, configparser.Error) as e:
		out(f"error: cannot read {a.config}: {e}")
		return 2
	for key in ("name", "file", "mode", "only_satellite", "services", "share_cable", "share_terrestrial", "sync_fork"):
		if getattr(a, key) is not None:
			s[key] = getattr(a, key)
	s = read_token(s)
	if a.restore_satellites:
		try:
			with JobLock():
				out(restore_satellites(a.restore_satellites))
		except (UploadError, OSError) as e:
			out(f"error: {e}")
			return 1
		return 0
	if a.pretend_tuner and not a.dry_run:
		out("error: --pretend-tuner only works with --dry-run")
		return 2
	for kind, which in (("cables", a.restore_cables), ("terrestrial", a.restore_terrestrial), ("atsc", a.restore_atsc)):
		if which:
			try:
				with JobLock():
					out(restore_network(kind, which))
			except (UploadError, OSError) as e:
				out(f"error: {e}")
				return 1
			return 0
	kinds = [k for k, wanted in (("cables", a.update_cables), ("terrestrial", a.update_terrestrial), ("atsc", a.update_atsc)) if wanted]
	failed, no_answer = False, None
	if kinds:
		tuners = tuner_deliveries() | set(a.pretend_tuner)
		for kind in kinds:
			if NETWORK_FILES[kind]["delivery"] not in tuners:  # before the lock: such a box gets nothing at all
				out(f"{file_name(kind)}: this box has no {tuner_word(kind)} tuner, nothing to do")
				continue
			try:
				if no_answer:
					raise no_answer
				if a.dry_run:
					update_network(kind, s, transport, a.satellites_source, dry_run=True, out=out, force=a.force, tuners=tuners,
						lists=lists)
				else:
					with JobLock():
						r = update_network(kind, s, transport, a.satellites_source, out=out, force=a.force, tuners=tuners, lists=lists)
						remember_lists(lists, r)
						if r["action"] == "unchanged":
							note_cli_update(kind, True, f"unchanged: {network_target(kind)} is already this version", out)
			except NoTuner as e:
				out(str(e))
			except (UploadError, OSError) as e:
				if no_answer is None:
					out(f"error: {e}")
				failed = True
				no_answer = e if isinstance(e, NoAnswer) else None
				if not a.dry_run and not isinstance(e, Busy):
					note_cli_update(kind, False, e, out)
		if not a.update_satellites:
			return 1 if failed else 0
	if a.update_satellites:
		try:
			if no_answer:
				raise no_answer
			if a.dry_run:
				update_satellites(s, transport, a.satellites_source, dry_run=True, out=out, force=a.force, lists=lists)
			else:
				with JobLock():
					r = update_satellites(s, transport, a.satellites_source, out=out, force=a.force, lists=lists)
					remember_lists(lists, r)
					if r["action"] == "unchanged":
						note_cli_update("satellites", True, f"unchanged: {SATELLITES} is already this version", out)
		except (UploadError, OSError) as e:
			if no_answer is None:
				out(f"error: {e}")
			if not a.dry_run and not isinstance(e, Busy):
				note_cli_update("satellites", False, e, out)
			return 1
		return 1 if failed else 0
	if a.test:
		ok, lines = test_connection(s, transport)
		for state, text in lines:
			out(("warn  " if state == WARN else "ok    " if state else "error " if state is False else "info  ") + text)
		return 0 if ok else 1
	try:
		if a.dry_run:
			r = run(s, s["file"] or LAMEDB, True, transport, out, tool=a.tool, conf=a.config)
		else:
			ask_sharing(s, out)
			with JobLock():
				r = run(s, s["file"] or LAMEDB, False, transport, out, tool=a.tool, conf=a.config)
	except (UploadError, OSError) as e:
		out(f"error: {e}")
		return 1
	if not a.dry_run:
		out(result_text(r))
	return 0


def self_test_cli(a, transport=urllib_transport, out=print):
	"""--self-test, --json and --report; works without a settings file (the defaults then read the public repository)."""
	try:
		import selftest
	except ImportError:  # running from the repository: clients/enigma2/plugin/ChannelListsUpdate/selftest.py
		sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "enigma2", "plugin", "ChannelListsUpdate"))
		import selftest
	try:
		s, sections = load_config(a.config)
	except (OSError, ValueError, configparser.Error):
		s, sections = normalize({}), {}
	s = read_token(s)
	contribute = str((sections.get("plugin") or {}).get("contribute", "")).strip().lower() in TRUE  # only when switched on
	source = (sections.get("satellites") or {}).get("source") or None
	try:
		with open(SAT_STATE, encoding="utf-8") as f:
			state = json.load(f)
	except (OSError, ValueError):
		state = {}
	# the lines of the TV that need only the settings files (schedules, clock, OpenWebif); not the ones of enigma2
	extra = selftest.cli_settings_checks(s, sections, state) if hasattr(selftest, "cli_settings_checks") else []
	results = selftest.run(s, sections, state, transport, extra=extra, contribute=contribute, source=source)
	if getattr(a, "json", False):
		data = selftest.to_json(results, s, trigger="cli")
		try:
			# a file of its own: selftest.json is the plugin's (after an update, by hand), read by a waiting notice
			selftest.write_json(data, os.path.join(private_dir(), selftest.CLI_JSON_NAME))
		except OSError as e:  # the output still counts
			print(f"cannot save the JSON: {e}", file=sys.stderr)
		out(json.dumps(data, indent=1, sort_keys=True))
	elif a.report:
		text = selftest.report_markdown(results, s)
		path = selftest.write_report(text)
		out(text)
		out(f"saved in {path}")
		out("open a new issue: " + selftest.issue_url(upstream(s), "Receiver problem", selftest.report_fields(results, s)))
	else:
		out(selftest.format_results(results))
		out(selftest.summary(results))
		if getattr(selftest, "TV_ONLY_NOTE", ""):
			out(selftest.TV_ONLY_NOTE)
	return 1 if any(r[0] == selftest.FAIL for r in results) else 0


def result_text(r):
	if r["unchanged"] and "pr_closed" in r:
		return (f"unchanged: the pull request with these {r['count']} transponders was closed without merging, nothing "
			f"uploaded until a scan finds something else: {r['pr_closed']}")
	if r["unchanged"]:
		return f"unchanged: the repository already has these {r['count']} transponders, nothing uploaded"
	files = r["uploaded"] or ([r["account"]] if r.get("account") else [])
	text = (f"uploaded {', '.join(files)} to {r['repo']} {r['branch']}" if files else
		f"nothing new uploaded to {r['repo']} {r['branch']}")
	if r["path"] in r["uploaded"]:
		text += f" ({r['added']} added, {r['removed']} removed): {r['message']}"
	else:
		text += f"; the {r['count']} transponders are unchanged"
	if r.get("pr_url"):
		text += f"; pull request {'opened' if r.get('pr_created') else 'updated'}: {r['pr_url']}"
	elif r.get("pr_open_url"):
		text += ("; open the pull request on GitHub once (a token limited to your fork cannot open it; later uploads "
			f"update it): {r['pr_open_url']}")
	return text


if __name__ == "__main__":
	sys.exit(main())
