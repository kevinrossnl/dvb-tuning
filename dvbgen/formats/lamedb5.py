"""lamedb5 with the services of one group (dvbgen/services.py), and how enigma2 reads it, to check before publishing
that a receiver gets exactly the transponders and services of services.json.

The reader is a port of eDVBDB::loadServicelist / loadServiceListV5 with parseChannelData, parseFrontendData,
parseServiceRefData and parseServiceData (lib/dvb/db.cpp) as found in:
  - OpenATV enigma2, branch master, commit fc4d2a45f113176644c1d444c03a610a9f7cf259 (2026-12-13)
  - OpenPLi enigma2, branch develop, commit 144715639b83c258b35b0f1ec0c52c819f9d95bd (2025-11-04)
(the same for what is read here; OpenATV also knows the a:/A: service fields, which this generator never writes).

Licence: enigma2 is distributed under the GNU General Public License version 2 (GPL-2.0; the LICENSE file of both
repositories); this port is derived from it and follows those terms.

What enigma2 does, and what this module repeats:
  - The first line must be "eDVB services /5/" (sscanf "eDVB services /%d/"); every other line is read with
    fgets(line, 1024): a line of more than 1023 bytes is cut, and its rest is read as the next line. Only the final
    "\\n" is removed. Lines that start with neither "t:" nor "s:" (comments) are skipped.
  - t:NS:TSID:ONID,FEPARMS: sscanf "%x:%x:%x"; skipped when ONID (or anything before it) is missing. FEPARMS: the
    letter s, t, c or a and sscanf "%d:%d:..." (missing values keep their default); optional ",MIS/PLS:" and ",T2MI:"
    parts for satellite. Another letter: the line is skipped. A second t: line with the same channel ID replaces the
    first.
  - s:SID:NS:TSID:ONID:TYPE:NUMBER:SOURCE,"name"[,p:provider][,c:..][,C:..][,f:..]: the name runs from the first
    comma plus two characters (the quote) up to the next '"', so a name can not contain '"'; the reference is read
    with sscanf "%x:%x:%x:%x:%d:%d:%x" and the line is skipped when the service number is missing. The fields after
    the name are split at every comma, so a provider name can not contain ','. A service does not need a t: line.
sscanf: leading white space and a sign are accepted, %x also takes a 0x prefix, reading stops at the first value that
does not match. Values wrap to 32-bit int like glibc's conversion into int (assumption, ARM/MIPS receivers).
"""
import re
from dataclasses import dataclass, field

from ..deliveries import unknown
from ..model import FEC, MODULATIONS, POLARIZATIONS, SYSTEMS

HEADER = "eDVB services /5/"
LINE_MAX = 1023  # fgets(line, 1024, f)
_NUM = {"d": re.compile(r"[ \t\n\v\f\r]*([+-]?)([0-9]+)"), "x": re.compile(r"[ \t\n\v\f\r]*([+-]?)(?:0[xX](?=[0-9a-fA-F]))?([0-9a-fA-F]+)")}


def _wrap(value):
	value &= 0xFFFFFFFF
	return value - (1 << 32) if value >= 1 << 31 else value


def sscanf(text, conversions):
	"""sscanf(text, "%c1:%c2:...") for conversions "dxd..." (each d or x, separated by ':'). -> list of the values
	read, as long as they matched (the rest keeps the caller's default)."""
	out, pos = [], 0
	for n, conv in enumerate(conversions):
		if n:
			if text[pos:pos + 1] != ":":
				break
			pos += 1
		m = _NUM[conv].match(text, pos)
		if not m:
			break
		out.append(_wrap(int(m.group(1) + m.group(2), 16 if conv == "x" else 10)))
		pos = m.end()
	return out


def fgets_lines(text):
	"""The lines as fgets(line, 1024) gives them, with the final newline removed."""
	for raw in text.split("\n"):
		while True:
			data = raw.encode("utf-8", "surrogateescape")
			if len(data) <= LINE_MAX:
				yield raw
				break
			cut = data[:LINE_MAX]
			yield cut.decode("utf-8", "surrogateescape")
			raw = data[LINE_MAX:].decode("utf-8", "surrogateescape")


# Defaults of parseFrontendData (enigma2 enums, lib/dvb/frontendparms.h).
SAT_KEYS = ("frequency", "symbol_rate", "polarization", "fec_inner", "orbital_position", "inversion", "flags", "system",
	"modulation", "rolloff", "pilot", "is_id", "pls_code", "pls_mode", "t2mi_plp_id", "t2mi_pid")
SAT_DEFAULTS = {"frequency": 0, "symbol_rate": 0, "polarization": 0, "fec_inner": 0, "orbital_position": 0,
	"inversion": 0, "flags": 0, "system": 0, "modulation": 1, "rolloff": 0, "pilot": 2, "is_id": -1, "pls_code": 0,
	"pls_mode": 1, "t2mi_plp_id": -1, "t2mi_pid": 4096}
TER_KEYS = ("frequency", "bandwidth", "code_rate_hp", "code_rate_lp", "constellation", "transmission_mode",
	"guard_interval", "hierarchy_information", "inversion", "flags", "system", "plp_id")
TER_DEFAULTS = dict.fromkeys(TER_KEYS, 0) | {"system": 0}  # System_DVB_T
CAB_KEYS = ("frequency", "symbol_rate", "inversion", "modulation", "fec_inner", "flags", "system")
CAB_DEFAULTS = {"frequency": 0, "symbol_rate": 0, "inversion": 2, "modulation": 0, "fec_inner": 0, "flags": 0, "system": 0}
FRONTENDS = {"s": (SAT_KEYS, SAT_DEFAULTS), "t": (TER_KEYS, TER_DEFAULTS), "c": (CAB_KEYS, CAB_DEFAULTS),
	"a": (("frequency", "inversion", "modulation", "flags", "system"), {"frequency": 0, "inversion": 2, "modulation": 0, "flags": 0, "system": 0})}
# eDVBFrontendParametersTerrestrial bandwidth enum of lamedb -> Hz, as parseFrontendData converts it (0 = auto).
BANDWIDTH_HZ = {0: 8000000, 1: 7000000, 2: 6000000, 4: 5000000, 5: 1712000, 6: 10000000}
HZ_BANDWIDTH = {v: k for k, v in BANDWIDTH_HZ.items()}
BANDWIDTH_AUTO = 3


def _root2gold(code):
	from .enigma2 import root2gold
	return root2gold(code)


def parse_frontend(text):
	"""parseFrontendData: -> (letter, values) or None (unknown letter: enigma2 skips the line)."""
	params, _, options = text.partition(",")
	letter = params[:1]
	if letter not in FRONTENDS:
		return None
	keys, defaults = FRONTENDS[letter]
	values = dict(defaults)
	for key, value in zip(keys, sscanf(params[2:], "d" * len(keys))):
		values[key] = value
	if letter == "s":
		values["orbital_position"] = values["orbital_position"] + 3600 if values["orbital_position"] < 0 else values["orbital_position"]
		for part in options.split(",") if options else []:
			if part.startswith("MIS/PLS:"):
				for key, value in zip(("is_id", "pls_code", "pls_mode"), sscanf(part[8:], "ddd")):
					values[key] = value
			if part.startswith("T2MI:"):
				for key, value in zip(("t2mi_plp_id", "t2mi_pid"), sscanf(part[5:], "dd")):
					values[key] = value
		values["pls_mode"] &= 3
		values["pls_code"] &= 0x3FFFF
		if values["pls_mode"] == 0:  # PLS_Root
			values["pls_mode"], values["pls_code"] = 1, _root2gold(values["pls_code"])
	elif letter == "t":
		values["bandwidth"] = BANDWIDTH_HZ.get(values["bandwidth"], 0)
	return letter, values


@dataclass
class Reading:
	"""What enigma2 makes of a lamedb5."""
	channels: dict = field(default_factory=dict)  # (namespace, tsid, onid) -> (letter, values); namespace as uint32
	services: dict = field(default_factory=dict)  # (sid, namespace, tsid, onid, type) -> {"name", "provider"}
	problems: list = field(default_factory=list)


def _u32(v):
	return v & 0xFFFFFFFF


def parse_service_data(text):
	"""parseServiceData: -> {"provider": ...} (cached PIDs, CA IDs and flags are read and dropped here)."""
	out = {"provider": ""}
	while len(text) > 1 and text[1] == ":":
		c = text.find(",")
		p = text[0]
		if c < 0:
			v, text = text[2:], ""
		else:
			v, text = text[2:c], text[c + 1:]
		if p == "p":
			out["provider"] = v
	return out


def read(text):
	"""text of a lamedb5. -> Reading. A file that is no lamedb5 raises ValueError (enigma2 reads nothing)."""
	lines = fgets_lines(text)
	first = next(lines, "")
	m = re.match(r"eDVB services /([+-]?\d+)/", first)
	if not m or int(m.group(1)) != 5:
		raise ValueError('not a lamedb5: the first line must be "eDVB services /5/"')
	out = Reading()
	for n, line in enumerate(lines, 2):
		if not line:
			continue
		if line.startswith("t:"):
			chan, sep, fe = line.partition(",")
			if not sep:
				out.problems.append(f"line {n}: t: line without frontend data, enigma2 skips it")
				continue
			ids = sscanf(chan[2:], "xxx")
			if len(ids) < 3 or -1 in ids:
				out.problems.append(f"line {n}: no valid namespace:tsid:onid, enigma2 skips it")
				continue
			parsed = parse_frontend(fe)
			if parsed is None:
				out.problems.append(f"line {n}: unknown frontend type {fe[:1]!r}, enigma2 skips it")
				continue
			key = (_u32(ids[0]), ids[1], ids[2])
			if key in out.channels:
				out.problems.append(f"line {n}: channel {ids[0] & 0xFFFFFFFF:08x}:{ids[1]:04x}:{ids[2]:04x} again, it replaces the earlier line")
			out.channels[key] = parsed
		if line.startswith("s:"):
			comma = line.find(",")
			if comma < 0:
				out.problems.append(f"line {n}: s: line without name, enigma2 skips it")
				continue
			rest = line[comma + 2:]
			quote = rest.find('"')
			if quote < 0:
				out.problems.append(f"line {n}: name without closing quote, enigma2 skips it")
				continue
			name, after = rest[:quote], rest[quote + 1:]
			ref = sscanf(line[2:comma], "xxxxddx")
			if len(ref) < 6 or ref[5] == -1:
				out.problems.append(f"line {n}: incomplete service reference, enigma2 skips it")
				continue
			data = parse_service_data(after[1:]) if after[:1] == "," else {"provider": ""}
			key = (ref[0], _u32(ref[1]), ref[2], ref[3], ref[4])
			if key in out.services:
				out.problems.append(f"line {n}: service {line[2:comma]} again, it replaces the earlier line")
			out.services[key] = {"name": name, "provider": data["provider"]}
	return out


# --- writing -------------------------------------------------------------------------------------------------------

def _num(table, value, default):
	return table.get(value, default) if isinstance(value, str) else (default if value is None else value)


def frontend_line(delivery, tp):
	"""The FEPARMS of a transponder of services.json (dvbgen/services.py), as enigma2's writeServicelist writes it."""
	if delivery == "satellite":
		system = _num(SYSTEMS, tp.get("system"), 0)
		pos = tp["position"]
		text = (f"s:{tp['frequency']}:{tp['symbol_rate']}:{POLARIZATIONS[tp['polarization']]}:{_num(FEC, tp.get('fec'), 0)}:"
			f"{pos - 3600 if pos > 1800 else pos}:2:0")
		if system == 1:
			text += f":1:{_num(MODULATIONS, tp.get('modulation'), 1)}:0:2"
			is_id = tp.get("is_id", -1)
			pls_code, pls_mode = tp.get("pls_code", 0), tp.get("pls_mode", 1)
			if pls_mode == 0:
				pls_mode, pls_code = 1, _root2gold(pls_code)
			if is_id != -1 or (pls_code & 0x3FFFF) != 0 or (pls_mode & 3) != 1:
				text += f",MIS/PLS:{is_id}:{pls_code & 0x3FFFF}:{pls_mode & 3}"
			if tp.get("t2mi_plp_id", -1) != -1:
				text += f",T2MI:{tp['t2mi_plp_id']}:{tp.get('t2mi_pid', 4096)}"
		return text
	if delivery == "cable":
		return (f"c:{tp['frequency']}:{tp['symbol_rate']}:{tp.get('inversion', 2)}:{tp.get('modulation', 3)}:"
			f"{tp.get('fec_inner', 0)}:0:{tp.get('system', 0)}")
	if delivery == "terrestrial":
		system = tp.get("system", 0)
		system = 0 if system == -1 else system  # System_DVB_T_T2 is stored as DVB-T (writeServicelist)
		return (f"t:{tp['centre_frequency']}:{tp.get('bandwidth', BANDWIDTH_AUTO)}:{tp.get('code_rate_hp', 5)}:"
			f"{tp.get('code_rate_lp', 5)}:{tp.get('constellation', 3)}:{tp.get('transmission_mode', 2)}:"
			f"{tp.get('guard_interval', 4)}:{tp.get('hierarchy_information', 4)}:{tp.get('inversion', 2)}:0:{system}:"
			f"{tp.get('plp_id', 0)}")
	raise unknown(delivery)


def service_line(tp, service):
	ns = int(tp["namespace"], 16)
	text = f's:{service["sid"]:04x}:{ns:08x}:{tp["tsid"]:04x}:{tp["onid"]:04x}:{service.get("type", 1)}:0:0,"{service.get("name", "")}"'
	if service.get("provider"):
		text += f",p:{service['provider']}"
	return text


def dumps(data):
	"""lamedb5 text from a services.json (dict): only the t: and s: lines of that group, sorted as in the JSON."""
	delivery = data["delivery"]
	summary = data.get("summary", {})
	lines = [HEADER,
		f"# {data.get('format', 'dvb-tuning-services')} v{data.get('version', 1)}: {delivery} {data.get('group', '')}, "
		f"generated {data.get('generated', '')}; {summary.get('transponders', 0)} transponders, "
		f"{summary.get('services', 0)} services ({summary.get('new', 0)} new, {summary.get('gone', 0)} gone since the "
		f"previous version), confirmed by {summary.get('receivers', 0)} receivers",
		"# made from services.json; names and IDs are facts, see docs/data/services.md"]
	for tp in data["transponders"]:
		lines.append(f"t:{int(tp['namespace'], 16):08x}:{tp['tsid']:04x}:{tp['onid']:04x},{frontend_line(delivery, tp)}")
	for tp in data["transponders"]:
		for service in tp["services"]:
			lines.append(service_line(tp, service))
	return "\n".join(lines) + "\n"


# --- check -------------------------------------------------------------------------------------------------------

def expected_frontend(delivery, tp):
	"""(letter, values) enigma2 should end up with for a transponder of services.json, from the JSON values (not from
	the written line, so a writing mistake shows)."""
	if delivery == "satellite":
		system = _num(SYSTEMS, tp.get("system"), 0)
		pos = tp["position"]
		v = dict(SAT_DEFAULTS)
		v.update(frequency=tp["frequency"], symbol_rate=tp["symbol_rate"], polarization=POLARIZATIONS[tp["polarization"]],
			fec_inner=_num(FEC, tp.get("fec"), 0), orbital_position=pos + 3600 if pos < 0 else pos, system=system)
		if system == 1:  # enigma2 writes modulation, MIS/PLS and T2MI only for DVB-S2
			v["modulation"] = _num(MODULATIONS, tp.get("modulation"), 1)
			for key in ("is_id", "pls_code", "pls_mode", "t2mi_plp_id", "t2mi_pid"):
				if tp.get(key) is not None:
					v[key] = tp[key]
			if v["pls_mode"] == 0:
				v["pls_mode"], v["pls_code"] = 1, _root2gold(v["pls_code"])
		return "s", v
	if delivery == "cable":
		return "c", {k: tp.get(k, CAB_DEFAULTS[k]) for k in CAB_KEYS if k != "flags"} | {"flags": 0, "inversion": tp.get("inversion", 2),
			"modulation": tp.get("modulation", 3)}
	if delivery == "terrestrial":
		v = {"frequency": tp["centre_frequency"], "bandwidth": BANDWIDTH_HZ.get(tp.get("bandwidth", BANDWIDTH_AUTO), 0),
			"code_rate_hp": tp.get("code_rate_hp", 5), "code_rate_lp": tp.get("code_rate_lp", 5),
			"constellation": tp.get("constellation", 3), "transmission_mode": tp.get("transmission_mode", 2),
			"guard_interval": tp.get("guard_interval", 4), "hierarchy_information": tp.get("hierarchy_information", 4),
			"inversion": tp.get("inversion", 2), "flags": 0, "system": 0 if tp.get("system", 0) == -1 else tp.get("system", 0),
			"plp_id": tp.get("plp_id", 0)}
		return "t", v
	raise unknown(delivery)


COMPARED = {"s": ("frequency", "symbol_rate", "polarization", "fec_inner", "orbital_position", "system", "modulation",
	"is_id", "pls_code", "pls_mode", "t2mi_plp_id", "t2mi_pid"), "c": CAB_KEYS, "t": TER_KEYS}


def compare(reading, data):
	"""Differences between what enigma2 read and services.json (dict). -> list of text."""
	problems = list(reading.problems)
	delivery = data["delivery"]
	wanted_channels, wanted_services = {}, {}
	for tp in data["transponders"]:
		key = (int(tp["namespace"], 16), tp["tsid"], tp["onid"])
		if key in wanted_channels:
			problems.append(f"services.json lists channel {tp['namespace']}:{tp['tsid']:04x}:{tp['onid']:04x} twice")
		letter, values = expected_frontend(delivery, tp)
		wanted_channels[key] = (letter, values)
		for s in tp["services"]:
			wanted_services[(s["sid"], key[0], key[1], key[2], s.get("type", 1))] = {"name": s.get("name", ""), "provider": s.get("provider", "")}
	for key, (letter, values) in wanted_channels.items():
		got = reading.channels.get(key)
		label = f"{key[0]:08x}:{key[1]:04x}:{key[2]:04x}"
		if got is None:
			problems.append(f"transponder {label}: enigma2 does not read it")
			continue
		if got[0] != letter:
			problems.append(f"transponder {label}: enigma2 reads type {got[0]!r}, meant {letter!r}")
			continue
		diff = [k for k in COMPARED[letter] if got[1].get(k) != values.get(k)]
		if diff:
			problems.append(f"transponder {label}: enigma2 reads {', '.join(f'{k}={got[1].get(k)!r}' for k in diff)}, meant "
				+ ", ".join(f"{k}={values.get(k)!r}" for k in diff))
	for key in reading.channels:
		if key not in wanted_channels:
			problems.append(f"enigma2 reads transponder {key[0]:08x}:{key[1]:04x}:{key[2]:04x} that services.json does not list")
	for key, want in wanted_services.items():
		got = reading.services.get(key)
		label = f"{key[0]:04x}:{key[1]:08x}:{key[2]:04x}:{key[3]:04x} type {key[4]}"
		if got is None:
			problems.append(f"service {label}: enigma2 does not read it")
		elif got != want:
			problems.append(f"service {label}: enigma2 reads {got!r}, meant {want!r}")
		elif (key[1], key[2], key[3]) not in reading.channels:
			problems.append(f"service {label}: its transponder is missing")
	for key in reading.services:
		if key not in wanted_services:
			problems.append(f"enigma2 reads service {key[0]:04x}:{key[1]:08x}:{key[2]:04x}:{key[3]:04x} that services.json does not list")
	return problems
