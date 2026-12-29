#!/usr/bin/env python3
"""Check a pull request that adds or updates a receiver scan.

	checks/receiver_pr.py --base REF --head REF --author LOGIN --author-created ISO-DATE [--summary FILE] [--what FILE]
		[--name-out FILE] [--earlier-open N]

--earlier-open: the number of the author's other pull requests that are older and still open; a scan that would, with
them, go above MAX_MERGES_PER_DAY, or a new receiver above MAX_RECEIVERS, is left for a maintainer.

Reads the changed files straight from git (git show), so nothing from the pull request is executed. A pull request
passes when it only adds or changes inputs/receivers/<account>/<name>.lamedb5 and .json for one receiver, <account>
is the author of the pull request (spelled exactly as the account's existing folder, or as the login for a first
scan: a letter case variant would be a second folder of one account), the files are small and well-formed, the values are plausible
and "contributor" in the json is the author.

The .lamedb5 holds t: lines (transponders) and, from plugin versions that send them, s: lines (services) and l: lines
(the logical channel number the network gives a service). A service must refer to a t: line of the same file, have a
valid service ID, a name, nothing box-specific (no cached PIDs, CA IDs or flags) and a namespace that enigma2 computes
for that transponder (dvbgen/namespace.py: the short form or the full hash). Cable and terrestrial transponders are
only accepted with the explicit opt-in of the description ("opt_in": ["cable"] and "cable": {"country", "provider"};
"terrestrial": {"country", "region"}), because they tell roughly where the receiver is; a new or changed provider or
region name is held for a maintainer (no town names). Everything else (other folders, inputs/feeds/, inputs/fleets/,
inputs/denylist.json, other accounts) is refused, and so are accounts younger than MIN_ACCOUNT_DAYS, accounts or receivers in
inputs/denylist.json of the base branch and more than MAX_RECEIVERS receivers per account.
Exit code 0 = pass (merged automatically), 1 = fail, 3 = valid but a maintainer reviews it first (a scan that
drops more than half or adds more than twice the transponders of its previous version, changes more than half of
them, or comes more often than MAX_MERGES_PER_DAY times a day per account; transponders on a position without an
active geostationary object or ITU filing nearby; a new cable provider or terrestrial region name; a channel name with a
link or markup). The first scan of
an account is merged without a review: one account that is not trusted only makes proposals (dvbgen/combine.py). The reasons are printed (and written to --summary as Markdown).

	--positions FILE: positions/positions-reference.json of the cache branch (the derived CelesTrak and ITU lists of the
	position check, dvbgen/gate.py), or a zip with the downloaded files. Positions approved in curated/satellites/positions-allowlist.json of the base branch always pass. Without the
	file (or without CelesTrak data in it) the position check is skipped and nothing is held back.

	--what FILE: gets "transponders and services" when the scan of a valid pull request has s: lines, else
	"transponders": the end of the commit subject of the merge (docs/maintainers/commit-subjects.md, "Commit subjects").

	--networks DIR: cables.xml and terrestrial.xml of the results branch: a frequency of a new cable or terrestrial line
	that no list of the opt-in country has is a reason for review (without it the frequencies are not compared).

	--print-filter: prints the --filter for the fetch of the pull request (blobs up to MAX_BYTES), so the workflow
	and the check use one size limit.

	--generator-stops FILE --run URL --summary FILE: writes the comment for a scan that stops the generator, with the
	line of FILE (the last error line, scripts/checks/receiver_generate.sh) as code and the link to the run.

	--merged FILE --author-id ID --docs URL --summary FILE: writes the comment for a merged scan (FILE: the paths the
	pull request changed, one per line); an empty file when there is nothing to tell (merged_text()).

	--name-out FILE: gets "<account>/<receiver>" of a valid pull request (checked: own folder, one receiver, a valid
	name), also when only the .json changed; empty when the pull request is refused. The merge uses it in the subject.
"""
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dvbgen import deliveries, gate, namespace, receiver_si, signal, tuners  # noqa: E402
from dvbgen.formats import lamedb5 as lamedb5_reader  # noqa: E402
from dvbgen.positions import degrees_label  # noqa: E402
from dvbgen.sources import lamedb  # noqa: E402  (code of the base branch, not of the pull request)
from denylist import Denylist  # noqa: E402


def _countries():
	"""The list of country codes the plugin uses (clients/enigma2/plugin/ChannelListsUpdate/countries.py of the base branch)."""
	path = Path(__file__).resolve().parents[2] / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "countries.py"
	spec = importlib.util.spec_from_file_location("channellistsupdate_countries", path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


countries = _countries()

DIR = "inputs/receivers/"
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,31}$")
MAX_BYTES = 640 * 1024
# Delivery systems a receiver scan may contain; cable and terrestrial only with the opt-in of the description.
ALLOWED_DELIVERY = {"satellite", "cable", "terrestrial"}
OPT_IN = {"cable": "provider", "terrestrial": "region"}  # opt-in delivery system -> its name key in the description
MAX_TRANSPONDERS = 5000
MAX_SERVICES = 20000
MAX_SERVICES_PER_TRANSPONDER = 500
# A service as the plugin sends it: reference, type, service number and source 0, the name, optionally the provider.
SERVICE = re.compile(r'^s:([0-9a-f]{4}):([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}):(\d{1,3}):0:0,"([^"\x00-\x1f\x7f]*)"(?:,p:([^,\x00-\x1f\x7f]+))?$')
LCN = re.compile(r"^l:([0-9a-f]{4}):([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}):(\d{1,5})$")
OTHER5 = re.compile(r"^t:([0-9a-f]{8}):([0-9a-f]{4}):([0-9a-f]{4}),([ct]):(-?\d+(?::-?\d+)*)$")
MAX_TEXT = 255
# The only comment line of a scan (clients/common/channel_lists_update.py HEADER): any other would be free text.
COMMENT = "# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS"
FREE_TEXT = re.compile(r"://|[<>]")  # in the name or provider of a service: a maintainer reads it first
GROUP_NAME = re.compile(r"^[^\W_][\w .&+'()-]{0,39}$")
# Plausible values of cable (kHz, symbol rate) and terrestrial (Hz) transponders, as in enigma2's lamedb5.
CABLE_FREQUENCY = (47000, 1218000)
CABLE_SYMBOL_RATE = (900000, 7200000)
TERRESTRIAL_FREQUENCY = (47000000, 1000000000)
KEYS_REQUIRED = {"name", "contributor", "region", "positions", "scanned", "tool", "format", "version"}
FORMATS = {1, 2}  # formats of the .json description this check knows; see docs/maintainers/ for a new format
# Format 2 adds "dishes" (required: the size of every dish, dvbgen/signal.py DISH_SIZES) and "signal" (optional: the
# signal values of every tuned transponder of the transponder check). Format 1 has neither and stays valid.
# "tuner" (optional, format 2): the name the driver gives the tuner that made the scan (dvbgen/tuners.py); in an entry of
# "signal" the tuner of that lock.
FORMAT_2_KEYS = {"dishes", "signal", "tuner"}
MAX_DISHES = 16
MAX_SIGNAL = 2 * MAX_TRANSPONDERS
SIGNAL_KEYS = {"pos", "freq", "pol", "sr", "lock", "isid", "plp", "snr", "sig", "ber", "tuner"}
MINIMUM_FILE = "clients/common/minimum-version.json"
UPDATE = "update the plugin (opkg update && opkg upgrade, or the latest release)"
VERSION = re.compile(r"^(\d{1,4}(?:\.\d{1,4}){0,3})(?:[-~]?rc\d{1,4})?$")  # 1.0, 1.0.2, 1.1rc1
# "si" (optional): what the provider broadcasts about the transponders of the scan (dvbgen/receiver_si.py); a scan without it stays
# valid. Also without dishes: a cable or terrestrial receiver has none.
KEYS_OPTIONAL = {"dish", "opt_in", "si"} | set(OPT_IN) | FORMAT_2_KEYS
TOOLS = {"plugin", "cron", "script"} | lamedb.PRESENCE_TOOLS
# What only a receiver of its own can measure: not in the scan of a program that repeats the values it was given.
MEASURED_KEYS = ("signal", "si", "tuner")
BANDS = ((2500000, 4900000), (10000000, 14500000), (17300000, 31000000))  # kHz: S/C, Ku, Ka (as wide as real satellites.xml files)
DISH = re.compile(r"^([0-9][0-9.,]{0,4} ?(cm|m))?$")
SCANNED = re.compile(r"^\d{4}-\d{2}-\d{2}(T[\d:.]+(Z|[+-]\d{2}:?\d{2})?)?$")
MAX_RECEIVERS = 5  # per account
# Review of large or frequent changes: more than MAX_CHANGED_SHARE of the t: lines new or changed (at least
# MIN_CHANGED_LINES of them), more than twice the transponders of the previous version (and MIN_CHANGED_LINES more),
# or MAX_MERGES_PER_DAY merged scans of the account in the last 24 hours (a box uploads at most once a day).
MAX_CHANGED_SHARE = 0.5
MIN_CHANGED_LINES = 20
MAX_MERGES_PER_DAY = MAX_RECEIVERS
MIN_ACCOUNT_DAYS = 30
MAX_PROBLEMS = 20  # in the comment on the pull request
# Ranges of the stream selection: (low, high), as enigma2 writes them in lamedb5.
RANGES = {"is_id": (-1, 255), "pls_code": (0, 262143), "pls_mode": (0, 3), "t2mi_plp_id": (-1, 255), "t2mi_pid": (0, 8191)}
DENYLIST = "inputs/denylist.json"
ACCOUNT_FILE = "account.json"  # inputs/receivers/<folder>/account.json: {"id": GitHub account id, "login": login}


def code(text, limit=80):
	"""Text from the pull request, shown as code: no backticks or line breaks that could end it."""
	return "`" + str(text).replace("`", "'").replace("\n", " ").replace("\r", " ")[:limit] + "`"


# The last sentence of a refusal: what the contributor does next. "Update your files" only when a file is the cause.
UPDATE_FILES = ("Update your files (upload the scan again from the receiver, or change them in your fork) and the check "
	"runs again.")
CHECK_AGAIN = "close and reopen this pull request and the check runs again."


class Refusal(str):
	"""A problem that is not in the files of the pull request; then: the last sentence of the comment ("" when the
	problem itself says what to do). Every other problem (a plain str) is in the files."""
	def __new__(cls, text, then=""):
		self = super().__new__(cls, text)
		self.then = then
		return self


def ending(problems):
	"""The last sentence of the comment for these problems, or ""."""
	if any(not isinstance(p, Refusal) for p in problems):
		return UPDATE_FILES
	return " ".join(dict.fromkeys(p.then for p in problems if p.then))


def git(*args):
	return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def show(ref, path):
	try:
		return git("show", f"{ref}:{path}")
	except subprocess.CalledProcessError:
		return None


UNREADABLE = -1  # blob_size: the file is in the tree, but git can not tell its size (its blob was left out)


def blob_size(ref, path):
	"""Size in bytes of a file in a commit, read from the tree (git ls-tree -l: the blob itself is not needed); None
	when it is not there. UNREADABLE when the path is in the tree but git can not give the size: git needs the blob for
	it, and the workflow's fetch left out exactly the blobs larger than MAX_BYTES (fetch_filter()) and fetches nothing
	later (GIT_NO_LAZY_FETCH: a newer git then fails, an older one prints no number)."""
	try:
		out = git("ls-tree", "-l", ref, "--", path).decode().split()
	except subprocess.CalledProcessError:
		out = []
	if len(out) >= 4 and out[3].isdigit():
		return int(out[3])
	return UNREADABLE if git("ls-tree", ref, "--", path).strip() else None


def fetch_filter():
	"""The --filter of the workflow's fetch of the pull request: every blob up to MAX_BYTES (blob:limit=N leaves out
	blobs of N bytes or more), so the fetch and the check use one limit."""
	return f"blob:limit={MAX_BYTES + 1}"


class CheckError(Exception):
	"""Something in the check itself went wrong (not in the pull request): reported as an internal error."""


class HistoryRefused(Exception):
	"""The history of the pull request is refused (a problem of the pull request, reported to the contributor)."""


def changed(base, head):
	"""The files the pull request changes, compared with the point where it left base (git diff base...head).
	Exactly one merge base is required: with two or more (a head on both parents of a merge commit of base),
	git diff base...head compares with only one of them, while the squash merge of GitHub applies what the head
	changes against a virtual merge base and can undo the other parent's changes on base. With one merge base the diff
	is exactly what the squash applies. Every root commit of head must be in base as well."""
	try:
		bases = git("merge-base", "--all", base, head).split()
	except subprocess.CalledProcessError:
		raise CheckError("the pull request has no history in common with the base branch (was it fetched with --depth?)")
	if len(bases) > 1:
		raise HistoryRefused("the pull request has more than one merge base with the base branch (it was made on a merge "
			"commit's parents); update your fork from the main branch (Sync fork) and upload the scan again")
	# Every root commit of the head must be in base. A head that also descends from another history (a data
	# branch such as results or history) could otherwise be squashed into that branch after a change of the base.
	for root in git("rev-list", "--max-parents=0", head).split():
		if subprocess.run(["git", "merge-base", "--is-ancestor", root, base], capture_output=True).returncode != 0:
			raise HistoryRefused("the pull request contains history that main does not have (another root commit); "
				"make the pull request from a fork of main (Sync fork) and upload the scan again")
	out = git("diff", "--name-status", "--no-renames", f"{base}...{head}").decode()
	return [line.split("\t", 1) for line in out.splitlines() if line]


def _ids(m):
	return int(m.group(1), 16), int(m.group(2), 16), int(m.group(3), 16)


def sat_namespaces(position, tp, tsid, onid):
	"""The namespaces enigma2 can store for a satellite transponder: the full hash and the one buildNamespace keeps."""
	full = namespace.satellite_hash(position, tp.frequency, tp.polarization)
	return {full, namespace.build(onid, tsid, full)}


# The fields of a cable or terrestrial line checked against the enums of enigma2 (lib/dvb/frontendparms.h), as named
# in dvbgen/networks.py VALUE_NAMES. system: DVB-C annex A/C, DVB-T or T2; never -1 (DVB-T/T2) for terrestrial:
# enigma2 stores such a transponder as DVB-T in lamedb5 (lib/dvb/db.cpp, saveServicelist).
OTHER_FIELDS = {"cable": ("inversion", "modulation", "fec_inner", "system"),
	"terrestrial": ("bandwidth", "code_rate_hp", "code_rate_lp", "constellation", "transmission_mode", "guard_interval",
		"hierarchy_information", "inversion", "system")}
OTHER_LABELS = {"constellation": "modulation", "fec_inner": "FEC"}


def _fields_ok(delivery, values, where, problems):
	from dvbgen.networks import VALUE_NAMES, field_name
	ok = True
	for name in OTHER_FIELDS[delivery]:
		allowed = set(VALUE_NAMES[delivery][name]) - ({-1} if name == "system" else set())
		if values[name] not in allowed:
			label = OTHER_LABELS.get(name) or field_name(name)
			problems.append(f"{where}: {delivery} {label} {values[name]} is not a value enigma2 knows "
				f"({', '.join(str(v) for v in sorted(allowed))})")
			ok = False
	return ok


def check_other(line, letter, n, problems):
	"""A cable or terrestrial t: line. -> the namespaces enigma2 can store for it, or None when it is not usable."""
	values = lamedb5_reader.parse_frontend(line.split(",", 1)[1])[1]
	# the values as written (parse_frontend turns the terrestrial bandwidth into Hz, an unknown one into auto)
	keys = lamedb5_reader.FRONTENDS[letter][0]
	raw = dict(values, **dict(zip(keys, lamedb5_reader.sscanf(line.split(",", 1)[1][2:], "d" * len(keys)))))
	where = f"line {n}"
	if letter == "c":
		lo, hi = CABLE_FREQUENCY
		if not lo <= values["frequency"] <= hi:
			problems.append(f"{where}: cable frequency {values['frequency']} kHz out of range")
			return None
		if not CABLE_SYMBOL_RATE[0] <= values["symbol_rate"] <= CABLE_SYMBOL_RATE[1]:
			problems.append(f"{where}: cable symbol rate {values['symbol_rate']} out of range")
			return None
		if not _fields_ok("cable", raw, where, problems):
			return None
		full = namespace.cable_hash(values["frequency"])
	elif letter == "t":
		lo, hi = TERRESTRIAL_FREQUENCY
		if not lo <= values["frequency"] <= hi:
			problems.append(f"{where}: terrestrial frequency {values['frequency']} Hz out of range")
			return None
		if not -1 <= values["plp_id"] <= 255:
			problems.append(f"{where}: terrestrial PLP {values['plp_id']} out of range")
			return None
		if not _fields_ok("terrestrial", raw, where, problems):
			return None
		full = namespace.terrestrial_hash(values["frequency"])
	else:
		raise deliveries.unknown(letter)
	return {full, full & 0xFFFF0000}


def check_lamedb(data, problems, allowed=frozenset({"satellite"}), found=None):
	"""Return the set of positions (tenths of a degree, without band step) in a receiver file. allowed: the delivery
	systems accepted (cable/terrestrial only with the opt-in); found (a dict) gets the delivery systems present
	("deliveries"), the number of services ("services") and of transponders ("transponders")."""
	text = data.decode("utf-8", errors="strict")
	# The lines as the readers see them (dvbgen/formats/lamedb5.py fgets_lines, dvbgen/sources/lamedb.py): split at "\n" only,
	# not at the other line breaks str.splitlines() knows (U+2028, U+0085, \x0b, ...), with a final "\r" removed.
	raw = text.split("\n")
	for n, line in enumerate(raw, 1):
		if len(line.encode("utf-8")) > lamedb5_reader.LINE_MAX:  # the rule of fgets_lines()
			problems.append(f"line {n}: longer than {lamedb5_reader.LINE_MAX} bytes; enigma2 cuts it and reads the rest as "
				"another line")
	lines = [line[:-1] if line.endswith("\r") else line for line in raw if line.strip()]
	if not lines or lines[0].strip() != "eDVB services /5/":
		problems.append('the .lamedb5 file must start with the line "eDVB services /5/"')
	count = 0
	positions = set()
	channels = {}  # (namespace, tsid, onid) -> namespaces enigma2 can store for that transponder (None: not usable)
	twice = set()  # channel IDs on more than one t: line: enigma2 keeps one of them
	deliveries = set()
	services, per, lcn_lines = set(), {}, []
	for n, line in enumerate(lines[1:], 2):
		if line == COMMENT:
			continue
		if line.startswith("#"):
			problems.append(f"line {n}: the only comment line of a scan is the one the plugin writes: {code(line[:60])}")
			continue
		if line.startswith("s:"):
			m = SERVICE.match(line)
			if not m:
				problems.append(f"line {n}: a service line must be s:SID:NAMESPACE:TSID:ONID:TYPE:0:0,\"name\"[,p:provider] "
					f"(no cached PIDs, CA IDs or flags): {code(line[:60])}")
				continue
			sid, ns, tsid, onid = (int(m.group(i), 16) for i in range(1, 5))
			key = (ns, tsid, onid)
			if sid == 0:
				problems.append(f"line {n}: service ID 0 is not valid")
			if int(m.group(5)) > 255:
				problems.append(f"line {n}: service type {m.group(5)} out of range")
			if not m.group(6).strip() or len(m.group(6)) > MAX_TEXT or len(m.group(7) or "") > MAX_TEXT:
				problems.append(f"line {n}: the service needs a name (at most {MAX_TEXT} characters)")
			if key not in channels:
				problems.append(f"line {n}: the service refers to no transponder (t: line before it) of this file")
			elif channels[key] is not None and ns not in channels[key]:
				problems.append(f"line {n}: namespace {ns:08x} does not fit its transponder (enigma2 stores one of "
					f"{', '.join(f'{x:08x}' for x in sorted(channels[key]))})")
			elif key in twice:
				problems.append(f"line {n}: two transponders have the namespace, TSID and ONID of the service")
			if (sid,) + key in services:
				problems.append(f"line {n}: the service is listed twice")
			services.add((sid,) + key)
			per[key] = per.get(key, 0) + 1
			continue
		if line.startswith("l:"):
			lcn_lines.append((n, line))
			continue
		other = OTHER5.match(line)
		if other:
			kind = lamedb.DELIVERY_OF[other.group(4)]
			if kind not in allowed:
				problems.append(f"line {n}: {kind} transponders are only accepted with the explicit opt-in in the .json file "
					f'("opt_in": ["{kind}"]); this one has none')
				continue
			ns, tsid, onid = _ids(other)
			if (ns, tsid, onid) in channels:
				twice.add((ns, tsid, onid))
			channels[(ns, tsid, onid)] = check_other(line, other.group(4), n, problems)
			deliveries.add(kind)
			count += 1
			continue
		m = lamedb.LAMEDB5.match(line + "\n")
		if not m:
			other = lamedb.ANY5.match(line)
			kind = lamedb.DELIVERY_OF.get(other.group(1), "unknown") if other else None
			if kind and kind not in ALLOWED_DELIVERY:
				problems.append(f"line {n}: {kind} transponders are not accepted (only {', '.join(sorted(ALLOWED_DELIVERY))})")
			else:
				problems.append(f"line {n}: only transponder (t:), service (s:) and channel number (l:) lines are allowed: {code(line[:60])}")
			continue
		fields = lamedb.lamedb5_fields(m) if hasattr(lamedb, "lamedb5_fields") else m.group(1)
		position, tp = lamedb.transponder(fields)
		if tp is None:
			problems.append(f"line {n}: too few fields")
			continue
		count += 1
		deliveries.add("satellite")
		where = f"line {n}"
		if not -1802 <= position <= 1802:
			problems.append(f"{where}: orbital position {position} out of range")
		if not any(lo <= tp.frequency <= hi for lo, hi in BANDS):
			problems.append(f"{where}: frequency {tp.frequency} kHz is not in the C, Ku or Ka band")
		if not 50000 <= tp.symbol_rate <= 100000000:
			problems.append(f"{where}: symbol rate {tp.symbol_rate} out of range")
		if not 0 <= tp.fec_inner <= 15 or tp.system not in (0, 1) or not 0 <= tp.modulation <= 5:
			problems.append(f"{where}: fec, system or modulation out of range")
		raw = {}
		if m.group(2):
			raw.update(zip(("is_id", "pls_code", "pls_mode"), (int(x) for x in m.group(2).split(":"))))
		if m.group(3):
			raw.update(zip(("t2mi_plp_id", "t2mi_pid"), (int(x) for x in m.group(3).split(":"))))
		for key in RANGES:
			value = getattr(tp, key)
			for v in (raw.get(key), value):
				if v is not None and not RANGES[key][0] <= v <= RANGES[key][1]:
					problems.append(f"{where}: {key} {v} out of range")
					break
		positions.add(position)
		ids = lamedb.IDS5.match(line)
		ns, tsid, onid = (int(ids.group(i), 16) for i in range(1, 4))
		if (ns, tsid, onid) in channels:
			twice.add((ns, tsid, onid))
		channels[(ns, tsid, onid)] = sat_namespaces(position, tp, tsid, onid)
	for n, line in lcn_lines:
		m = LCN.match(line)
		if not m or not 1 <= int(m.group(5)) <= 0xFFFF:
			problems.append(f"line {n}: a channel number line must be l:SID:NAMESPACE:TSID:ONID:NUMBER (1-65535)")
		elif tuple(int(m.group(i), 16) for i in range(1, 5)) not in services:
			problems.append(f"line {n}: the channel number refers to no service of this file")
	if count == 0:
		problems.append("the .lamedb5 file has no transponders")
	if count > MAX_TRANSPONDERS:
		problems.append(f"{count} transponders, more than {MAX_TRANSPONDERS}")
	if len(services) > MAX_SERVICES:
		problems.append(f"{len(services)} services, more than {MAX_SERVICES}")
	if any(v > MAX_SERVICES_PER_TRANSPONDER for v in per.values()):
		problems.append(f"more than {MAX_SERVICES_PER_TRANSPONDER} services on one transponder")
	if found is not None:
		found.update(deliveries=deliveries, services=len(services), transponders=count)
	return positions


def version_tuple(text):
	"""'1.2.3' -> (1, 2, 3, 0): always four numbers, a missing part is 0, so 1.0 equals 1.0.0, as in the plugin.
	A release candidate (1.1rc1, 1.1-rc1, 1.1~rc1) counts as its number. None when it is not a version."""
	m = VERSION.match(text) if isinstance(text, str) else None
	if not m:
		return None
	parts = [int(x) for x in m.group(1).split(".")]
	return tuple(parts + [0] * (4 - len(parts)))


def minimum_version(base):
	"""The minimum plugin version from clients/common/minimum-version.json of the base branch, or None."""
	raw = show(base, MINIMUM_FILE)
	try:
		data = json.loads(raw) if raw else None
	except ValueError:
		return None
	return data.get("minimum") if isinstance(data, dict) and version_tuple(data.get("minimum")) else None


def _once(pairs):
	"""json object_pairs_hook: a key that is there twice is refused, as the reader sees only the last one."""
	found = dict(pairs)
	if len(found) < len(pairs):
		keys = [k for k, _ in pairs]
		raise ValueError(f"the key {code(next(k for k in keys if keys.count(k) > 1))} is there twice")
	return found


def check_json(data, name, author, problems, minimum=None, today=None):
	try:
		meta = json.loads(data, object_pairs_hook=_once)
	except ValueError as e:
		problems.append(f"the .json file is not valid JSON: {e}")
		return None
	if not isinstance(meta, dict):
		problems.append("the .json file must contain an object")
		return None
	keys = set(meta)
	if meta.get("format") not in FORMATS or isinstance(meta.get("format"), bool):
		# Checked first: an old plugin writes an older description, and the fix is always the same.
		problems.append(f'the .json file has no known "format" (this check knows {sorted(FORMATS)}): {UPDATE}')
		return meta
	if not version_tuple(meta.get("version")):
		problems.append(f'"version" in the .json file must be the plugin version, such as "1.0": {UPDATE}')
	elif minimum and version_tuple(meta["version"]) < version_tuple(minimum):
		problems.append(f'the plugin version {meta["version"]} is older than the minimum {minimum}: {UPDATE}')
	if KEYS_REQUIRED - keys:
		problems.append(f"missing in the .json file: {', '.join(sorted(KEYS_REQUIRED - keys))}")
	if keys - KEYS_REQUIRED - KEYS_OPTIONAL:
		problems.append(f"not allowed in the .json file: {', '.join(code(k) for k in sorted(keys - KEYS_REQUIRED - KEYS_OPTIONAL))}")
	if meta.get("name") != name:
		problems.append(f'"name" in the .json file must be "{name}"')
	if str(meta.get("contributor", "")).lower() != author.lower():
		problems.append(f'"contributor" in the .json file must be the author of the pull request ({author})')
	# Strict patterns: these values end up in the report, so no markup, links or other text can be smuggled in.
	if not countries.valid(meta.get("region")):
		problems.append('"region" must be a two-letter ISO 3166-1 country code, for example NL')
	if "dish" in meta and not (isinstance(meta["dish"], str) and DISH.match(meta["dish"])):
		problems.append('"dish" must be a size such as "80cm" or "1.2m"')
	if meta.get("tool") not in TOOLS:
		problems.append(f'"tool" must be one of {", ".join(sorted(TOOLS))}')
	elif lamedb.only_presence(meta):
		for key in MEASURED_KEYS:
			if key in meta:
				problems.append(f'"{key}" is not allowed with "tool": "{meta["tool"]}": that program does not measure it')
	if not isinstance(meta.get("scanned"), str) or not SCANNED.match(meta["scanned"]):
		problems.append('"scanned" must be an ISO date')
	elif scanned_in_future(meta["scanned"], today):
		problems.append('"scanned" lies in the future (more than a day ahead): set the date of the scan')
	check_opt_in(meta, problems)
	check_dishes(meta, problems)
	positions = meta.get("positions")
	if not (isinstance(positions, list) and all(isinstance(p, int) for p in positions)):
		problems.append('"positions" must be a list of whole numbers (tenths of a degree, west negative)')
		return meta
	return meta


def _whole(value, low, high):
	return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def scanned_in_future(text, today=None):
	"""Whether the date of "scanned" is more than a day after today (UTC): such a date would escape the 90-day limit of
	the generator. One day of margin for time zones."""
	try:
		when = datetime.strptime(text[:10], "%Y-%m-%d").date()
	except ValueError:
		return False
	return (when - (today or datetime.now(timezone.utc).date())).days > 1


def check_dishes(meta, problems):
	"""Format 2: "dishes" (required) is a list of {"size": one of signal.DISH_SIZES, "positions": [tenths of a degree],
	optionally "motor": true/false}, every position on one dish only; "signal" (optional) is a list of objects with the
	keys of SIGNAL_KEYS in their ranges. Format 1: neither is allowed. Whether the signal values fit the scan is
	checked with the .lamedb5 (check_signal)."""
	if meta.get("format") != 2:
		for key in sorted(FORMAT_2_KEYS & set(meta)):
			problems.append(f'"{key}" is only allowed with "format": 2')
		return
	dishes = meta.get("dishes")
	seen = set()
	if not (isinstance(dishes, list) and 1 <= len(dishes) <= MAX_DISHES):
		problems.append(f'"dishes" must be a list of 1 to {MAX_DISHES} dishes, each with "size" and "positions"')
	else:
		for dish in dishes:
			if not (isinstance(dish, dict) and {"size", "positions"} <= set(dish) <= {"size", "positions", "motor"}):
				problems.append('every dish in "dishes" must be an object with "size", "positions" and optionally "motor"')
				break
			if dish["size"] not in signal.DISH_SIZES:
				problems.append(f'"size" of a dish must be one of {", ".join(signal.DISH_SIZES)}')
				break
			if "motor" in dish and not isinstance(dish["motor"], bool):
				problems.append('"motor" of a dish must be true or false')
				break
			ps = dish["positions"]
			if not (isinstance(ps, list) and ps and all(_whole(p, -1800, 1800) for p in ps)) or seen & set(ps) or len(set(ps)) != len(ps):
				problems.append('"positions" of a dish must be whole numbers (tenths of a degree), each position on one dish')
				break
			seen |= set(ps)
	if "tuner" in meta and not tuners.valid(meta["tuner"]):
		problems.append('"tuner" must be the name of a tuner: at most 40 letters, digits, spaces and ( ) . / _ + -')
	values = meta.get("signal")
	if values is None:
		return
	if not (isinstance(values, list) and 1 <= len(values) <= MAX_SIGNAL):
		problems.append(f'"signal" must be a list of 1 to {MAX_SIGNAL} tuned transponders')
		return
	for n, v in enumerate(values, 1):
		ok = (isinstance(v, dict) and {"pos", "freq", "pol", "sr", "lock"} <= set(v) <= SIGNAL_KEYS
			and _whole(v["pos"], -1800, 1802) and _whole(v["freq"], BANDS[0][0], BANDS[-1][1]) and _whole(v["pol"], 0, 3)
			and _whole(v["sr"], 0, 100000000) and _whole(v["lock"], 0, 1)
			and ("isid" not in v or _whole(v["isid"], -1, 255)) and ("plp" not in v or _whole(v["plp"], -1, 255))
			and ("snr" not in v or (isinstance(v["snr"], (int, float)) and not isinstance(v["snr"], bool) and 0 <= v["snr"] <= 50
				and v["snr"] == signal.coarse_snr(v["snr"])))
			and ("sig" not in v or (_whole(v["sig"], 0, 100) and v["sig"] % signal.STRENGTH_STEP == 0))
			and ("ber" not in v or (_whole(v["ber"], 0, 2 ** 32) and v["ber"] == signal.coarse_ber(v["ber"])))
			and ("tuner" not in v or tuners.valid(v["tuner"])))
		if not ok:
			problems.append(f'entry {n} of "signal" is not a tuned transponder with pos, freq (kHz), pol (0-3), sr, lock (0/1) '
				"and optionally isid, plp, snr (0-50 dB in steps of 0.5), sig (0-100 % in steps of 5), ber (0 or a power of ten) and tuner (a name)")
			return
		if seen and v["pos"] not in seen:
			problems.append(f'entry {n} of "signal": position {degrees_label(v["pos"] / 10)} is on no dish of "dishes"')
			return


SIGNAL_FREQUENCY_TOLERANCE = 1000  # kHz: what the upload counts as the same transponder (same_transponder)


def check_signal(meta, text, problems):
	"""Format 2 with "signal": every locked entry is a t: line of the .lamedb5 (same position, frequency, polarisation
	and stream), and every position of the scan is on a dish of "dishes"."""
	if not isinstance(meta, dict) or meta.get("format") != 2:
		return
	found = lamedb.parse(text, "check")
	dishes = {p for d in meta.get("dishes") or [] if isinstance(d, dict) and isinstance(d.get("positions"), list) for p in d["positions"]}
	missing = sorted({o.position for o in found} - dishes)
	if missing and isinstance(meta.get("dishes"), list):
		problems.append(f'positions of the scan without a dish in "dishes": {", ".join(degrees_label(p / 10) for p in missing)}')
	scan = signal.read(meta)
	if scan is None:
		return
	# Same transponder: position, polarisation and stream equal, frequency within SIGNAL_FREQUENCY_TOLERANCE (as the
	# upload keeps the repository's line for a transponder within 1 MHz; a scan uploaded before the plugin gave its
	# signal entries the frequencies of those lines has the tuned frequency there).
	lines = {}
	for o in found:
		key = signal._key(o.position, o.transponder.frequency, o.transponder.polarization, o.transponder.is_id,
			o.transponder.t2mi_plp_id)
		lines.setdefault(key[:-1], []).append(o.transponder.frequency)
	extra = [e for e in scan.entries if e.locked and not any(abs(f - e.frequency) <= SIGNAL_FREQUENCY_TOLERANCE
		for f in lines.get(signal._key(e.position, e.frequency, e.polarization, e.is_id, e.plp)[:-1], ()))]
	if extra:
		e = extra[0]
		problems.append(f'"signal" has {len(extra)} locked transponder(s) that are not in the .lamedb5, the first '
			f"{e.frequency // 1000} on {degrees_label(e.position / 10)}")


def scan_lines(text):
	"""The transponders of a .lamedb5 for receiver_si.problems: ("s", position, polarization, kHz), ("c", kHz), ("t", Hz)."""
	out = [("s", o.position, o.transponder.polarization, o.transponder.frequency) for o in lamedb.parse(text, "check")]
	for m in lamedb.OTHER5.finditer(text):
		out.append((m.group(4), int(m.group(5).split(":", 1)[0])))
	return out


def check_si(meta, text, problems):
	""""si": every row is of a transponder of this scan; cable and terrestrial only with their opt-in."""
	if isinstance(meta, dict) and "si" in meta:
		problems += receiver_si.problems(meta["si"], scan_lines(text), opted_in(meta))


def opted_in(meta):
	"""The delivery systems the description opts in to (only the valid entries of "opt_in")."""
	value = meta.get("opt_in") if isinstance(meta, dict) else None
	return {x for x in value if x in OPT_IN} if isinstance(value, list) else set()


def check_opt_in(meta, problems):
	""""opt_in": a list of "cable"/"terrestrial", each with its block {"country": the same ISO code as "region",
	"provider" (cable) or "region" (terrestrial): a short name}; no block without its opt-in."""
	value = meta.get("opt_in")
	if "opt_in" in meta and not (isinstance(value, list) and value and len(set(map(str, value))) == len(value)
			and all(x in OPT_IN for x in value)):
		problems.append(f'"opt_in" must be a list of {" and ".join(sorted(OPT_IN))}')
	chosen = opted_in(meta)
	for delivery, key in sorted(OPT_IN.items()):
		if delivery not in meta:
			if delivery in chosen:
				problems.append(f'"opt_in" names {delivery}, but the .json file has no "{delivery}" with country and {key}')
			continue
		if delivery not in chosen:
			problems.append(f'"{delivery}" is only allowed with "opt_in": ["{delivery}"]')
			continue
		block = meta[delivery]
		if not (isinstance(block, dict) and set(block) == {"country", key}):
			problems.append(f'"{delivery}" must be an object with exactly "country" and "{key}"')
			continue
		if block["country"] != meta.get("region") or not countries.valid(block["country"]):
			problems.append(f'"country" of "{delivery}" must be the two-letter country code of "region"')
		if not (isinstance(block[key], str) and GROUP_NAME.match(block[key])):
			problems.append(f'"{key}" of "{delivery}" must be a short name (1-40 letters, digits, spaces and . & + \' ( ) -); '
				"region level at most, no town")


def account_age_days(created, now=None):
	try:
		when = datetime.fromisoformat(created.strip().replace("Z", "+00:00"))
	except (AttributeError, ValueError):
		return None
	if when.tzinfo is None:
		when = when.replace(tzinfo=timezone.utc)
	return ((now or datetime.now(timezone.utc)) - when).days


def accepted_from(created):
	"""The first whole day (UTC) on which an account made at created (ISO date) is MIN_ACCOUNT_DAYS old."""
	when = datetime.fromisoformat(created.strip().replace("Z", "+00:00"))
	when = when.astimezone(timezone.utc) if when.tzinfo else when
	return (when + timedelta(days=MIN_ACCOUNT_DAYS + 1, microseconds=-1)).date().isoformat()


def base_receivers(base, author):
	"""Names of the receivers the author already has in the base branch (folder name, letter case ignored)."""
	out = git("ls-tree", "-r", "--name-only", base, DIR).decode().splitlines()
	names = set()
	for path in out:
		rest = path[len(DIR):]
		account, _, filename = rest.partition("/")
		if account.lower() == author.lower() and filename.endswith(".lamedb5") and "/" not in filename:
			names.add(filename[:-len(".lamedb5")])
	return names


def account_folders(base, author):
	"""The spellings of the author's folder in the base branch (letter case ignored), e.g. {"SatBox"}."""
	out = git("ls-tree", "--name-only", base, DIR).decode().splitlines()
	return {path[len(DIR):] for path in out if path[len(DIR):].lower() == author.lower()}


def read_account(raw):
	"""The {"id", "login"} of an account.json, or None when it is not exactly that."""
	try:
		data = json.loads(raw, object_pairs_hook=_once)
	except (TypeError, ValueError):
		return None
	if not isinstance(data, dict) or set(data) != {"id", "login"} or not _whole(data["id"], 1, 2 ** 53):
		return None
	return data if isinstance(data["login"], str) else None


def account_problems(base, head, folder, author, author_id):
	"""The folder belongs to one GitHub account id. Its account.json (written by the plugin with the first scan
	of the account) must hold the id and login of the author of the pull request; a folder whose account.json has
	another id (a login that was renamed or given up and then taken by another account) is refused."""
	path = f"{folder}{ACCOUNT_FILE}"
	before = read_account(show(base, path)) if show(base, path) is not None else None
	if before is not None and before["id"] != author_id:
		return [Refusal(f"{code(folder)} belongs to another GitHub account (id {before['id']}, {before['login']}); a maintainer "
			"looks into it")]
	mode = git("ls-tree", head, path).decode().split(" ", 1)[0]
	raw = show(head, path)
	if raw is None:
		return [f"{code(path)} is missing: it holds your GitHub account id ({author_id}) and login; {UPDATE}"]
	found = read_account(raw) if mode == "100644" and len(raw) <= 1024 else None
	if found is None or found["id"] != author_id or found["login"].lower() != author.lower():
		return [f'{code(path)} must be {{"id": {author_id}, "login": "{author}"}}: your GitHub account id and login']
	return []


def renamed_reasons(base, folder, author_id):
	"""Other folders on the base branch whose account.json has the author's id: the same account under another
	login (renamed). A maintainer moves the scans into one folder, so the account counts once."""
	out = []
	for path in git("ls-tree", "-r", "--name-only", base, DIR).decode().splitlines():
		other, _, filename = path[len(DIR):].partition("/")
		if filename != ACCOUNT_FILE or other.lower() == folder.lower():
			continue
		data = read_account(show(base, path))
		if data is not None and data["id"] == author_id:
			out.append(f"the same GitHub account (id {author_id}) already has the folder {code(DIR + other + '/')}: a "
				"renamed account? A maintainer moves its scans into one folder")
	return out


def changed_on_base(base, head, folder, name):
	"""Whether the files of this receiver on base are others than where the pull request left it: the squash merge would
	then join two changes into a file that was never checked. (account.json: checked word for word, so not here.)"""
	since = git("merge-base", base, head).decode().strip()
	paths = [f"{folder}{name}.{ext}" for ext in ("lamedb5", "json")]
	return git("ls-tree", since, "--", *paths) != git("ls-tree", base, "--", *paths)


BLOCKED = "Uploading again does not help. Is this a mistake? Then open an issue."


def check(base, head, author, created=None, now=None, author_id=None):
	"""-> (problems, "account/receiver"). created: ISO date the author's account was made; None skips that check.
	author_id: the GitHub account id of the author (github.event.pull_request.user.id); None (only in tests) skips the
	checks of account.json and the denylist, which go by id."""
	problems = []
	deny = Denylist.parse((show(base, DENYLIST) or b"").decode("utf-8", "replace"))
	if deny.blocked(author, account_id=author_id):
		return [Refusal("scans of this account are blocked by a maintainer", BLOCKED)], None
	files, history = [], None
	try:
		files = changed(base, head)
	except HistoryRefused as e:
		history = e
	# Before the age of the account: that is of no interest for a change that is no scan
	if files and not any(path.startswith(DIR) for _status, path in files):
		return [Refusal(f"only files in {DIR}{author}/ may be changed by a receiver scan, and this pull request changes none "
			"there", "Is it no receiver scan? Then ignore this comment: a maintainer reviews the pull request by hand.")], None
	if created is not None:
		age = account_age_days(created, now)
		if age is None:
			return [Refusal("the age of your account could not be read", f"Your files are not the cause: {CHECK_AGAIN}")], None
		if age < MIN_ACCOUNT_DAYS:
			start = accepted_from(created)
			return [Refusal(f"your account is {age} day{'' if age == 1 else 's'} old; scans are accepted from {start} (an account "
				f"must be at least {MIN_ACCOUNT_DAYS} days old)", f"Your files are not the cause. From {start} on, {CHECK_AGAIN}")], None
	if history:
		return [Refusal(history)], None
	names = set()
	folders = set()
	if not files:
		problems.append("the pull request changes nothing")
	for status, path in files:
		rest = path[len(DIR):] if path.startswith(DIR) else ""
		account, _, filename = rest.partition("/")
		if not rest or not filename or "/" in filename:
			problems.append(f"{code(path)}: only files in {DIR}{author}/ may be changed")
			continue
		if account.lower() != author.lower():
			problems.append(f"{code(path)}: only your own folder {DIR}{author}/ may be changed")
			continue
		stem, _, ext = filename.rpartition(".")
		if filename == ACCOUNT_FILE:
			folders.add(account)
			if status not in ("A", "M"):
				problems.append(f"{code(path)}: deleting files is not allowed in a receiver pull request")
			continue
		if ext not in ("lamedb5", "json") or not NAME.match(stem) or stem == ACCOUNT_FILE.split(".")[0]:
			problems.append(f"{code(path)}: allowed are {DIR}{author}/<name>.lamedb5 and <name>.json, <name> in lowercase letters, digits and - (not \"account\"), and {ACCOUNT_FILE}")
			continue
		folders.add(account)
		if status not in ("A", "M"):
			problems.append(f"{code(path)}: deleting files is not allowed in a receiver pull request")
			continue
		names.add(stem)
	if len(names) > 1:
		problems.append(f"one receiver per pull request, this one has {', '.join(sorted(names))}")
	if len(folders) > 1:
		problems.append(f"one folder per pull request, this one has {', '.join(sorted(folders))}")
	if not problems and not names:
		problems.append(f"no receiver in this pull request: it needs {DIR}{author}/<name>.lamedb5 and <name>.json")
	if problems:
		return problems, None
	name = names.pop()
	account = folders.pop()
	# One folder per account: exactly the spelling the account already has, else exactly the login. Another
	# letter case would be a second folder, read by the generator as a second source of the same account.
	spelled = sorted(account_folders(base, author)) or [author]
	if account not in spelled:
		return [f"{code(DIR + account + '/')}: the folder must be spelled exactly {code(DIR + spelled[0] + '/')} "
			"(the existing folder of your account, or your login as GitHub gives it)"], None
	folder = f"{DIR}{account}/"
	if author_id is not None:
		found = account_problems(base, head, folder, author, author_id)
		if found:
			return found, None
	if deny.blocked(author, name, author_id):
		return [Refusal("scans of this receiver are blocked by a maintainer", BLOCKED)], None
	if changed_on_base(base, head, folder, name):
		return [Refusal("the files of this receiver changed on main since this pull request was made: close it, update your fork "
			"(Sync fork) and upload the scan again from the receiver")], None
	existing = base_receivers(base, author)
	if name not in existing and len(existing) >= MAX_RECEIVERS:
		return [Refusal(f"at most {MAX_RECEIVERS} receivers per account; you already have {len(existing)}",
			"Your files are not the cause. Open an issue to have one of your other receivers removed.")], None
	data = {}
	for ext in ("lamedb5", "json"):
		# Only regular files: no symbolic links (which could point anywhere) and no submodules.
		mode = git("ls-tree", head, f"{folder}{name}.{ext}").decode().split(" ", 1)[0]
		if mode and mode != "100644":
			problems.append(f"{folder}{name}.{ext} must be a regular file (mode {mode} is not allowed)")
			continue
		# The size from the tree first: the workflow fetched only blobs up to MAX_BYTES (fetch_filter()), so a larger
		# file is refused for its size and never read.
		size = blob_size(head, f"{folder}{name}.{ext}")
		if size == UNREADABLE:
			problems.append(f"{folder}{name}.{ext} is larger than {MAX_BYTES // 1024} KB, at most {MAX_BYTES // 1024} KB is allowed")
			continue
		if size is not None and size > MAX_BYTES:
			problems.append(f"{folder}{name}.{ext} is {size // 1024} KB, at most {MAX_BYTES // 1024} KB is allowed")
			continue
		data[ext] = show(head, f"{folder}{name}.{ext}")
		if data[ext] is None:
			problems.append(f"{folder}{name}.{ext} is missing")
		elif len(data[ext]) > MAX_BYTES:
			problems.append(f"{folder}{name}.{ext} is {len(data[ext]) // 1024} KB, at most {MAX_BYTES // 1024} KB is allowed")
	if problems:
		return problems, name
	meta_problems = []
	meta = check_json(data["json"], name, author, meta_problems, minimum_version(base))
	found = {}
	try:
		positions = check_lamedb(data["lamedb5"], problems, {"satellite"} | opted_in(meta), found)
	except UnicodeDecodeError:
		problems.append("the .lamedb5 file is not UTF-8 text")
		positions = set()
	problems += meta_problems
	if not meta_problems and not problems:
		text = data["lamedb5"].decode("utf-8", "replace") if isinstance(data["lamedb5"], bytes) else data["lamedb5"]
		check_signal(meta, text, problems)
		check_si(meta, text, problems)
	for delivery in sorted(opted_in(meta) - found.get("deliveries", set())):
		if found:
			problems.append(f'"opt_in" names {delivery}, but the .lamedb5 file has no {delivery} transponders')
	if meta and isinstance(meta.get("positions"), list) and positions and set(meta["positions"]) != positions:
		problems.append(f'"positions" in the .json file ({sorted(meta["positions"])}) differ from the positions in the scan ({sorted(positions)})')
	return problems, f"{folder[len(DIR):]}{name}"


ALLOWLIST = "curated/satellites/positions-allowlist.json"


def position_reference(base, path):
	"""gate.Reference from the reference of the cache branch, with the approved positions of the base
	branch; None when not usable."""
	if not path:
		return None
	approved = show(base, ALLOWLIST)
	ref = gate.load_file(path)
	if approved:
		try:
			ref.approved = gate.approved_from_text(approved.decode("utf-8"))
		except (ValueError, KeyError, TypeError, UnicodeDecodeError):
			pass
	return ref if ref.active else None


def position_reasons(scan, ref):
	"""Review reasons for the positions (tenths, no band step) of a scan without an active object or ITU filing."""
	if ref is None or not scan:
		return []
	positions = check_lamedb(scan, [])
	unbacked = [p for p in sorted(positions) if not ref.backed(p / 10.0)[0]]
	if not unbacked:
		return []
	return [f"transponders on {', '.join(degrees_label(p / 10.0) for p in unbacked)}: no active geostationary object "
		"(CelesTrak) or ITU filing near this position. A maintainer checks whether a satellite is really there (for "
		"example one in an inclined orbit) and approves the position in curated/satellites/positions-allowlist.json"]


def transponder_lines(data):
	"""The t: lines of a scan (bytes or None) as a list of str."""
	return [line for line in (data or b"").decode("utf-8", "replace").split("\n") if line.startswith("t:")]


def merges_today(base, account, now=None):
	"""How many scans of account were merged into base in the 24 hours before now (commit subjects
	"receiver: <account>/...", letter case ignored; docs/maintainers/commit-subjects.md, "Commit subjects")."""
	now = now if now is not None else datetime.now(timezone.utc).timestamp()
	out = git("log", "--since", str(int(now - 86400)), "--format=%ct %s", base).decode("utf-8", "replace")
	prefix = f"receiver: {account.lower()}/"
	count = 0
	for line in out.splitlines():
		when, _, subject = line.partition(" ")
		if when.isdigit() and int(when) <= now and subject.lower().startswith(prefix):
			count += 1
	return count


KIND = {d.letter: d.key for d in deliveries.DELIVERIES}


def kind_of(line):
	"""satellite, cable or terrestrial for a t: line (the letter after the comma)."""
	return deliveries.pick(line.split(",", 1)[1][:1] if "," in line else "s", KIND)


def count_reasons(old_lines, new_lines):
	"""Less than half, more than twice or most of the lines changed, counted per delivery system (satellite, cable,
	terrestrial): a big change of one is not hidden by the others. A delivery system that is new in the scan (an opt-in
	switched on: its own reason) or gone from it (an opt-in switched off) is no reason."""
	reasons = []
	for kind in deliveries.KEYS:
		old = [line for line in old_lines if kind_of(line) == kind]
		new = [line for line in new_lines if kind_of(line) == kind]
		if not old or (not new and kind != "satellite"):
			continue
		label = f"{kind}: " if any(kind_of(line) != "satellite" for line in old_lines + new_lines) or kind != "satellite" else ""
		if len(new) * 2 < len(old):
			reasons.append(f"{label}the scan has {len(new)} transponders, less than half of the {len(old)} in its previous version")
		elif len(new) > 2 * len(old) and len(new) - len(old) >= MIN_CHANGED_LINES:
			reasons.append(f"{label}the scan has {len(new)} transponders, more than twice the {len(old)} in its previous version")
		else:
			before = set(old)
			changed = sum(1 for line in new if line not in before)
			if changed >= MIN_CHANGED_LINES and changed > len(new) * MAX_CHANGED_SHARE:
				reasons.append(f"{label}{changed} of its {len(new)} transponders are new or changed since its previous version")
	return reasons


def service_text_reasons(old, new):
	"""Names and providers of services with a link or markup that the previous version of the scan does not have: channels
	have no such names, so a maintainer reads them before they are public."""
	def texts(data):
		found = (SERVICE.match(line) for line in (data or b"").decode("utf-8", "replace").split("\n"))
		return {t for m in found if m for t in m.group(6, 7) if t and FREE_TEXT.search(t)}
	odd = sorted(texts(new) - texts(old))
	if not odd:
		return []
	return [f"{len(odd)} channel or provider names with a link or markup, the first {code(odd[0])}: a maintainer reads them"]


NETWORK_XML = deliveries.values("filename", networks=True)
FREQUENCY_TOLERANCE = 2000  # kHz: a frequency this close to one of the lists counts as known


def _list_frequencies(networks_dir, delivery, country):
	"""{kHz} of the networks of country in cables.xml / terrestrial.xml of networks_dir, or None when the file is not
	there (an empty set: the file has no list for that country)."""
	from dvbgen import countries
	from dvbgen.formats import networkxml
	path = Path(networks_dir) / NETWORK_XML[delivery]
	if not path.is_file():
		return None
	found = set()
	for net in networkxml.read(str(path), delivery):
		if net.countrycode and countries.alpha2(net.countrycode) == country:
			found.update(t.frequency for t in net.transponders)
	return found


def _operators_text(delivery, country):
	"""' (curated/cables/operators.json names A, B: their pages give the frequencies)' for the operator list of the country
	in this repository (the base branch), or ''."""
	from dvbgen.model import FOLDERS
	path = Path(__file__).resolve().parents[2] / "curated" / FOLDERS[delivery] / "operators.json"
	try:
		entries = json.loads(path.read_text(encoding="utf-8"))["countries"].get(country, [])
	except (OSError, ValueError, KeyError, AttributeError):
		return ""
	names = [str(e.get("name")) for e in entries if isinstance(e, dict) and e.get("name")][:3]
	return f" (curated/{FOLDERS[delivery]}/operators.json names {', '.join(names)}: their pages give the frequencies)" if names else ""


def frequency_reasons(old_lines, new_lines, meta, networks_dir):
	"""A frequency of a new cable or terrestrial line (not in the previous version of the scan) that no list of the
	opt-in country in cables.xml / terrestrial.xml (the results branch, in networks_dir) has, within
	FREQUENCY_TOLERANCE: a maintainer reads it (a typing error, a wrong country, or a network the open lists lack), with
	the operators of that country in curated/cables|terrestrial/operators.json, whose pages give the frequencies.
	Without networks_dir nothing is checked; without the file or a list for the country the reason says so."""
	if not networks_dir:
		return []
	before = set(old_lines)
	reasons = []
	for delivery in deliveries.NETWORK_KEYS:
		lines = [line for line in new_lines if kind_of(line) == delivery and line not in before]
		if not lines:
			continue
		block = meta.get(delivery) if isinstance(meta.get(delivery), dict) else {}
		country = str(block.get("country") or meta.get("region") or "").upper()
		known = _list_frequencies(networks_dir, delivery, country)
		if known is None:
			reasons.append(f"{delivery} transponders: {NETWORK_XML[delivery]} of the results could not be read to compare "
				"their frequencies; a maintainer checks them")
			continue
		if not known:
			reasons.append(f"{delivery} transponders of {code(country)}: there is no {NETWORK_XML[delivery]} list for "
				f"{country} to compare their frequencies with; a maintainer checks them{_operators_text(delivery, country)}")
			continue
		unknown = []
		for line in lines:
			values = lamedb5_reader.parse_frontend(line.split(",", 1)[1])[1]
			khz = values["frequency"] * deliveries.get(delivery).frequency_unit // 1000
			if not any(abs(khz - k) <= FREQUENCY_TOLERANCE for k in known) and khz not in unknown:
				unknown.append(khz)
		if unknown:
			shown = ", ".join(f"{k / 1000:g} MHz" for k in sorted(unknown)[:5])
			reasons.append(f"{len(unknown)} {delivery} frequencies of the scan are in no {NETWORK_XML[delivery]} list of "
				f"{country} ({shown}{', ...' if len(unknown) > 5 else ''}); a maintainer checks them"
				f"{_operators_text(delivery, country)}")
	return reasons


def review_reasons(base, head, author, receiver, ref=None, now=None, networks_dir=None, author_id=None, earlier_open=0):
	"""Why a valid pull request is not merged automatically but left for a maintainer. The first scan of an account is
	no reason (one account that is not trusted only makes proposals in the report, dvbgen/combine.py); a
	scan that drops more than half or adds more than twice its transponders, changes most of them, comes more often
	than MAX_MERGES_PER_DAY times a day per account, has positions without an active object, or a new opt-in
	name, or a channel name with a link or markup is. earlier_open: the account's pull requests opened before this one and
	still open: they count for MAX_MERGES_PER_DAY, and a new receiver that would, with them, go above MAX_RECEIVERS waits
	for a maintainer (the check itself counts only main)."""
	reasons = []
	account, name = receiver.split("/", 1)
	existing = base_receivers(base, account)
	if earlier_open and name not in existing and len(existing) + earlier_open >= MAX_RECEIVERS:
		reasons.append(f"{earlier_open} earlier pull requests of this account are still open: with them this new receiver "
			f"would be more than {MAX_RECEIVERS} receivers of one account")
	if author_id is not None:
		reasons += renamed_reasons(base, account, author_id)
	old = show(base, f"{DIR}{account}/{name}.lamedb5")
	new = show(head, f"{DIR}{account}/{name}.lamedb5")
	if old and new:
		reasons += count_reasons(transponder_lines(old), transponder_lines(new))
	if new and networks_dir:
		try:
			meta = json.loads(show(head, f"{DIR}{account}/{name}.json") or b"{}")
		except ValueError:
			meta = {}
		reasons += frequency_reasons(transponder_lines(old), transponder_lines(new), meta if isinstance(meta, dict) else {},
			networks_dir)
	reasons += service_text_reasons(old, new)
	merged = merges_today(base, account, now)
	if merged + earlier_open >= MAX_MERGES_PER_DAY:
		waiting = f" and {earlier_open} earlier pull requests of it are still open" if earlier_open else ""
		reasons.append(f"{merged} scans of this account were merged in the last 24 hours{waiting} (at most "
			f"{MAX_MERGES_PER_DAY} a day are merged automatically)")
	reasons += position_reasons(new, ref)
	reasons += opt_in_reasons(show(base, f"{DIR}{account}/{name}.json"), show(head, f"{DIR}{account}/{name}.json"))
	return reasons


def opt_in_reasons(old_raw, new_raw):
	"""A cable provider or terrestrial region name that is new or changed is read by a maintainer before it is public:
	it must be a provider or a region, never a town."""
	def groups(raw):
		try:
			meta = json.loads(raw) if raw else {}
		except ValueError:
			return {}
		return {d: meta[d].get(key) for d, key in OPT_IN.items() if d in opted_in(meta) and isinstance(meta.get(d), dict)}
	old, new = groups(old_raw), groups(new_raw)
	return [f"{d} data shared by opt-in with the {OPT_IN[d]} name {code(new[d])}: a maintainer checks that it is a "
		f"provider or region and no town" for d in sorted(new) if old.get(d) != new[d]]


MAX_LINE = 300  # characters per problem or reason in the comment


def safe(text):
	"""One problem or reason for the comment: no mentions of other users, and outside code spans (code(), which keeps
	backticks out of its text) no Markdown or HTML that could make a link, an image or a tag. Limited in length."""
	text = str(text).replace("@", "@\u200b").replace("\r", " ").replace("\n", " ")
	if len(text) > MAX_LINE:
		text = text[:MAX_LINE] + " ..."
	parts = text.split("`")
	if len(parts) % 2 == 0:  # an odd number of backticks (cut off above): the last one is text, not code
		parts[-2:] = [parts[-2] + "'" + parts[-1]]
	for i in range(0, len(parts), 2):
		parts[i] = re.sub(r"([\\\[\]<>!])", r"\\\1", parts[i])
	return "`".join(parts)


def summary_text(problems, name, reasons):
	if problems:
		shown = problems[:MAX_PROBLEMS]
		text = "Receiver check failed:\n\n" + "\n".join(f"- {safe(p)}" for p in shown) + "\n"
		if len(problems) > MAX_PROBLEMS:
			text += f"- ... and {len(problems) - MAX_PROBLEMS} more\n"
		then = ending(problems)
		return f"{text}\n{then}\n" if then else text
	if reasons:
		return (f"Receiver check passed for `{name}`, but a maintainer reviews it before it is merged:\n\n"
			+ "\n".join(f"- {safe(r)}" for r in reasons) + "\n")
	return f"Receiver check passed for `{name}`.\n"


MAX_ERROR = 200  # characters of the error line of the generator
COLOUR = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def generator_text(line, run):
	"""The comment for a scan that stops the generator. line: its last error line, which can hold text of the scan: shown
	as code, without control characters, cut off. run: the URL of the workflow run (of the workflow, not of the scan)."""
	line = re.sub(r"^\s*(?:::)?error(?:::|: )", "", COLOUR.sub("", line)).replace("\t", " ")
	line = "".join(c for c in line if c.isprintable()).strip()  # also no characters that turn the reading direction
	if len(line) > MAX_ERROR:
		line = line[:MAX_ERROR] + " ..."
	last = f" The last error: {safe(code(line, MAX_ERROR + 4))}." if line else ""
	return ("Receiver check failed:\n\n- the generator stops with this scan, so the lists could not be published with it."
		f"{last} [The whole log]({run})\n\nA maintainer looks into it; you do not have to do anything now.\n")


def merged_text(paths, author_id, docs):
	"""The comment after the merge of a scan, or "" when there is nothing to tell its author: the pull request is no scan
	of one receiver, or the account or receiver is blocked (its scans do not count). paths: the files it changed; docs: the
	URL of the explanation. The code and data are those of main; nothing of the pull request is in the text."""
	from dvbgen.__main__ import trusted_accounts
	root = Path(__file__).resolve().parents[2]
	receivers = set()
	for path in paths:
		parts = path[len(DIR):].split("/") if path.startswith(DIR) else []
		if len(parts) != 2:
			return ""
		if parts[1] != ACCOUNT_FILE:
			stem, _, ext = parts[1].rpartition(".")
			if ext not in ("lamedb5", "json") or not NAME.match(stem):
				return ""
			receivers.add(stem)
	if len(receivers) != 1 or Denylist.load(root / DENYLIST).blocked("", receivers.pop(), author_id):
		return ""
	text = "Merged, thank you. The next run of the lists uses this scan. It counts for 90 days from the date of the scan.\n"
	if f"id:{author_id}" not in trusted_accounts(root / "curated" / "trusted-receivers.json"):
		text += ("\nYour account alone only makes proposals: what your receivers report counts as a vote once a second account "
			f"reports the same. Nothing is wrong with your scan. [How scans count]({docs})\n")
	return text


def what_text(head, name):
	"""'transponders and services' when the scan of receiver name ('account/receiver') has s: lines, else
	'transponders' (also when it can not be read)."""
	data = show(head, f"{DIR}{name}.lamedb5") if name else None
	lines = data.decode("utf-8", "replace").splitlines() if data else []
	return "transponders and services" if any(line.startswith("s:") for line in lines) else "transponders"


def main(argv):
	def option(flag, default=None):
		return argv[argv.index(flag) + 1] if flag in argv else default

	if "--print-filter" in argv:
		print(fetch_filter())
		return 0
	if "--generator-stops" in argv:
		error = Path(option("--generator-stops"))
		line = error.read_text(encoding="utf-8", errors="replace") if error.exists() else ""
		Path(option("--summary")).write_text(generator_text(line, option("--run", "")), encoding="utf-8")
		return 0
	if "--merged" in argv:
		paths = Path(option("--merged")).read_text(encoding="utf-8").splitlines()
		Path(option("--summary")).write_text(merged_text(paths, int(option("--author-id")), option("--docs")), encoding="utf-8")
		return 0
	base, head, author = option("--base"), option("--head"), option("--author")
	if not (base and head and author):
		print(__doc__)
		return 2
	created = option("--author-created", "")
	author_id = option("--author-id")
	if author_id is not None and not author_id.isdigit():
		print("--author-id must be the numeric GitHub account id")
		return 2
	author_id = int(author_id) if author_id else None
	earlier_open = option("--earlier-open", "0")
	if not earlier_open.isdigit():
		print("--earlier-open must be a number")
		return 2
	try:
		problems, name = check(base, head, author, created, author_id=author_id)
		reasons = [] if problems else review_reasons(base, head, author, name, position_reference(base, option("--positions")),
			networks_dir=option("--networks"), author_id=author_id, earlier_open=int(earlier_open))
	except Exception as e:  # an error of the check itself: explained, never a bare traceback in the comment
		reason = str(e) or type(e).__name__
		if isinstance(e, subprocess.CalledProcessError):
			reason = f"git {' '.join(e.cmd[1:3])} failed: " + (e.stderr or b"").decode("utf-8", "replace").strip()[:200]
		problems, name, reasons = [Refusal(f"internal error in the check: {reason}; a maintainer looks into it")], None, []
	text = summary_text(problems, name, reasons)
	print(text)
	if option("--summary"):
		Path(option("--summary")).write_text(text)
	if option("--what"):
		try:
			what = what_text(head, name) if not problems else "transponders"
		except Exception:
			what = "transponders"
		Path(option("--what")).write_text(what + "\n")
	if option("--name-out"):
		Path(option("--name-out")).write_text(f"{name}\n" if name and not problems else "")
	return 1 if problems else 3 if reasons else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
