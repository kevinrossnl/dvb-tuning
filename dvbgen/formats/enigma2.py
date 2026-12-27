"""How enigma2 reads satellites.xml, in Python, to check that the generator's output means to a receiver exactly what
the generator meant.

A faithful port of eDVBDB::readSatellites (lib/dvb/db.cpp) as found in:
  - OpenATV enigma2, branch master, commit fc4d2a45f113 (2026-12-13)
  - OpenPLi enigma2, branch develop, commit 144715639b83 (2025-11-04)
The function is the same in both; only its error messages differ. Enum values from lib/dvb/frontendparms.h of the same
commits; root2gold from db.cpp (identical in both). NO_STREAM_ID_FILTER is not defined in those files but in the
kernel's linux/dvb/frontend.h as (~0U), which is -1 as an int (assumption, standard Linux DVB API).

Licence: enigma2 is distributed under the GNU General Public License version 2 (GPL-2.0; the LICENSE file of both
repositories); this port is derived from it and follows those terms.

What enigma2 does, and what this module repeats:
  - It opens /etc/enigma2/satellites.xml, and /etc/tuxbox/satellites.xml when that does not exist (confirmed on a box
    with OpenATV 8.0.1). The file is parsed with libxml2 without a schema; the name of the root element is not checked.
  - Every child element of the root with a name and a position attribute is a satellite; any other child is skipped
    with its transponders. A negative position becomes 3600 + position; flags default to 0.
  - Every child element of a satellite is read as a transponder, whatever its tag. Known attributes: modulation, system,
    frequency, symbol_rate, polarization, fec_inner, inversion, rolloff, pilot, is_id, pls_code, pls_mode, t2mi_plp_id,
    t2mi_pid, tsid, onid. Any other attribute is ignored without a message.
  - Numbers are read with strtol(value, &end, 10) and kept only when nothing follows the number; otherwise the
    default stays, without a message. Leading white space and a sign are accepted, so " 3" is 3 but "3 " and "12.5"
    keep the default. An empty value gives 0 (strtol reads no digits and points at the terminating NUL).
  - A transponder is kept only when frequency and symbol_rate are not 0 and polarization was given.
  - pls_mode Root is converted to Gold with root2gold(pls_code); pls_mode is stored & 3 and pls_code & 0x3FFFF.
  - Satellites with the same position: the transponder list of the later one replaces the earlier one.
Assumption: a long is 32 bits on the receivers (ARM/MIPS), so strtol clamps to -2147483648..2147483647.

Cable and terrestrial: read_cables() and read_terrestrials() port eDVBDB::readCables and readTerrestrials of the same
files (identical in OpenATV and OpenPLi apart from their error messages):
  - /etc/enigma2/cables.xml (terrestrial.xml), else /etc/tuxbox/...; libxml2 without a schema, the root name is not
    checked. Every child of the root with a name attribute is a network (flags default 0, countrycode default "");
    any other child is skipped with its transponders. Known network attributes: name, flags, countrycode.
  - Every child of a network is a transponder, whatever its tag. Numbers as in readSatellites (strtol, only kept when
    nothing follows), into an int.
  - Cable: frequency, symbol_rate, modulation (default QAM64 = 3), fec_inner (auto 0), inversion (unknown 2), system
    (DVB-C annex A 0). Kept only when frequency and symbol_rate are not 0; the frequency is divided by 10 while it is
    above 999999 (kHz with at most 6 digits).
  - Terrestrial: centre_frequency, bandwidth (default auto 3), constellation (auto 3), code_rate_hp and code_rate_lp
    (auto 5), guard_interval (auto 4), transmission_mode (auto 2), hierarchy_information (auto 4), inversion (unknown
    2), system (DVB-T/T2 -1), plp_id (0). Kept only when centre_frequency is not 0. The bandwidth enum becomes Hz (8, 7,
    6, 5, 1.712 or 10 MHz; auto and any unknown value 0); a code rate above FEC_8_9 (7) becomes auto.
  - The name is the key of enigma2's transponder dictionary: a network with a name that was used before is listed
    twice, but only the later transponder list is kept.
  - An attribute with an empty value has no text node in libxml2 and enigma2 reads attr->children->content without a
    check: reported as a problem (avoid).
"""
import re
from dataclasses import dataclass, field
from xml.etree import ElementTree

# lib/dvb/frontendparms.h (eDVBFrontendParametersSatellite)
MODULATION_QPSK = 1
SYSTEM_DVB_S = 0
FEC_AUTO = 0
INVERSION_UNKNOWN = 2
PILOT_UNKNOWN = 2
ROLLOFF_ALPHA_0_35 = 0
PLS_ROOT, PLS_GOLD = 0, 1
PLS_DEFAULT_GOLD_CODE = 0
NO_STREAM_ID_FILTER = -1  # (~0U) as int, linux/dvb/frontend.h
NO_T2MI_PLP_ID = NO_STREAM_ID_FILTER
T2MI_DEFAULT_PID = 4096

KNOWN = ("modulation", "system", "frequency", "symbol_rate", "polarization", "fec_inner", "inversion", "rolloff",
	"pilot", "is_id", "pls_code", "pls_mode", "t2mi_plp_id", "t2mi_pid", "tsid", "onid")
SAT_KNOWN = ("name", "flags", "position")
DEFAULTS = {"modulation": MODULATION_QPSK, "system": SYSTEM_DVB_S, "frequency": 0, "symbol_rate": 0,
	"polarization": -1, "fec_inner": FEC_AUTO, "inversion": INVERSION_UNKNOWN, "rolloff": ROLLOFF_ALPHA_0_35,
	"pilot": PILOT_UNKNOWN, "is_id": NO_STREAM_ID_FILTER, "pls_code": PLS_DEFAULT_GOLD_CODE, "pls_mode": PLS_GOLD,
	"t2mi_plp_id": NO_T2MI_PLP_ID, "t2mi_pid": T2MI_DEFAULT_PID, "tsid": -1, "onid": -1}
LONG_MIN, LONG_MAX = -2 ** 31, 2 ** 31 - 1
STRTOL = re.compile(r"[ \t\n\v\f\r]*([+-]?)([0-9]+)")


def strtol(text):
	"""C strtol(text, &end, 10) followed by enigma2's `if (!*end)`: -> the number, or None when enigma2 keeps the
	default."""
	if text == "":
		return 0  # no digits: end points at the start, which is the terminating NUL
	m = STRTOL.match(text)
	if not m or m.end() != len(text):
		return None
	value = int(m.group(1) + m.group(2))
	return max(LONG_MIN, min(LONG_MAX, value))


def root2gold(root):
	"""lib/dvb/db.cpp (from DigitalDevices dddvb apps/pls.c)."""
	if root < 0 or root > 0x3FFFF:
		return 0
	x = 1
	for g in range(0x3FFFF):
		if root == x:
			return g
		x = (((x ^ (x >> 7)) & 1) << 17) | (x >> 1)
	return 0


@dataclass
class Reading:
	"""What enigma2 makes of a satellites.xml."""
	satellites: list = field(default_factory=list)  # (position as enigma2 keeps it, name, flags), in file order
	transponders: dict = field(default_factory=dict)  # position -> list of dicts with every KNOWN key
	problems: list = field(default_factory=list)  # what is lost or changed without a message


def read(data):
	"""data: bytes or str of a satellites.xml. -> Reading. A file libxml2 can not parse raises ValueError."""
	if isinstance(data, str):
		data = data.encode("utf-8")
	try:
		root = ElementTree.fromstring(data)
	except (ElementTree.ParseError, LookupError) as e:  # LookupError: an encoding in the XML declaration nobody knows
		raise ValueError(f"enigma2 can not read this file: {e}")
	out = Reading()
	gold_cache = {}
	for n, sat in enumerate(root, 1):
		where = f"satellite {n} ({sat.get('name')!r})"
		for key in sat.attrib:
			if key not in SAT_KNOWN:
				out.problems.append(f"{where}: attribute {key!r} is ignored by enigma2")
		name = sat.get("name")
		position = flags = None
		if "position" in sat.attrib:
			position = strtol(sat.get("position"))
			if position is None:
				out.problems.append(f"{where}: position {sat.get('position')!r} is not a whole number")
			elif position < 0:
				position = 3600 + position
		if "flags" in sat.attrib:
			flags = strtol(sat.get("flags"))
			if flags is None:
				out.problems.append(f"{where}: flags {sat.get('flags')!r} is not a whole number, enigma2 uses 0")
		for key in SAT_KNOWN:
			if sat.get(key) == "":
				out.problems.append(f"{where}: empty {key} (avoid: enigma2 reads attribute text without a check)")
		if position is None or name is None:
			count = len(list(sat))
			out.problems.append(f"{where}: no {'name' if name is None else 'valid position'}, enigma2 skips it"
				+ (f" and its {count} transponders" if count else ""))
			continue
		out.satellites.append((position, name, flags if flags is not None else 0))
		if position in out.transponders:
			out.problems.append(f"{where}: position {position} again, enigma2 drops the {len(out.transponders[position])} transponders listed before")
		tps = []
		for m, tp in enumerate(sat, 1):
			values = dict(DEFAULTS)
			twhere = f"{where}, transponder {m} ({tp.get('frequency')} {tp.get('polarization')})"
			for key, text in tp.attrib.items():
				if key not in KNOWN:
					out.problems.append(f"{twhere}: attribute {key!r} is ignored by enigma2")
					continue
				if text == "":
					out.problems.append(f"{twhere}: empty {key} (avoid: enigma2 reads attribute text without a check)")
				number = strtol(text)
				if number is None:
					out.problems.append(f"{twhere}: {key}={text!r} is not a whole number, enigma2 keeps the default {DEFAULTS[key]}")
					continue
				values[key] = number
			if not (values["frequency"] and values["symbol_rate"] and values["polarization"] != -1):
				out.problems.append(f"{twhere}: enigma2 drops it (frequency, symbol_rate or polarization missing or 0)")
				continue
			if values["pls_mode"] == PLS_ROOT:
				code = values["pls_code"]
				if code not in gold_cache:
					gold_cache[code] = root2gold(code)
				values["pls_mode"], values["pls_code"] = PLS_GOLD, gold_cache[code]
			values["pls_mode"] &= 3
			values["pls_code"] &= 0x3FFFF
			tps.append(values)
		out.transponders[position] = tps
	return out


def expected(tp):
	"""The values enigma2 should end up with for a dvbgen Transponder (model.Transponder)."""
	values = dict(DEFAULTS)
	for key in ("frequency", "symbol_rate", "polarization", "fec_inner", "system", "modulation", "is_id",
			"pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid"):
		value = getattr(tp, key)
		if value is not None:
			values[key] = value
	if values["pls_mode"] == PLS_ROOT:
		values["pls_mode"], values["pls_code"] = PLS_GOLD, root2gold(values["pls_code"])
	return values


COMPARED = ("frequency", "symbol_rate", "polarization", "fec_inner", "system", "modulation", "is_id", "pls_mode",
	"pls_code", "t2mi_plp_id", "t2mi_pid")


def compare(reading, satellites):
	"""Differences between what enigma2 read and the generator's model (list of model.Satellite). -> list of text."""
	problems = []
	model = {}
	for sat in satellites:
		position = 3600 + sat.position if sat.position < 0 else sat.position
		model.setdefault(position, (sat, []))[1].extend(expected(tp) for tp in sat.transponders)
	names = {pos: (name, flags) for pos, name, flags in reading.satellites}
	for position, (sat, wanted) in model.items():
		if position not in names:
			problems.append(f"{sat.name}: enigma2 does not know position {sat.position}")
			continue
		if names[position] != (sat.name, sat.flags):
			problems.append(f"{sat.name}: enigma2 reads name/flags {names[position]!r}, the generator meant {(sat.name, sat.flags)!r}")
		got = [{k: v[k] for k in COMPARED} for v in reading.transponders.get(position, [])]
		want = [{k: v[k] for k in COMPARED} for v in wanted]
		if got != want:
			missing = [w for w in want if w not in got]
			extra = [g for g in got if g not in want]
			detail = []
			if missing:
				detail.append(f"{len(missing)} as meant not read, e.g. {missing[0]}")
			if extra:
				detail.append(f"{len(extra)} read differently, e.g. {extra[0]}")
			if not detail:
				detail.append("same transponders in another order")
			problems.append(f"{sat.name}: " + "; ".join(detail))
	for position in names:
		if position not in model:
			problems.append(f"enigma2 reads a satellite at {position} ({names[position][0]}) that the generator did not write")
	return problems


# lib/dvb/frontendparms.h: eDVBFrontendParametersCable / eDVBFrontendParametersTerrestrial
CABLE_DEFAULTS = {"frequency": 0, "symbol_rate": 0, "modulation": 3, "fec_inner": 0, "inversion": 2, "system": 0}
TERRESTRIAL_DEFAULTS = {"centre_frequency": 0, "bandwidth": 3, "constellation": 3, "code_rate_hp": 5, "code_rate_lp": 5,
	"guard_interval": 4, "transmission_mode": 2, "hierarchy_information": 4, "inversion": 2, "system": -1, "plp_id": 0}
# eDVBFrontendParametersATSC; atsc.xml has no countrycode attribute (eDVBDB::readATSC, the same in OpenATV and OpenPLi)
ATSC_DEFAULTS = {"frequency": 0, "modulation": 0, "inversion": 2, "system": 0}
ATSC_NETWORK_KNOWN = ("name", "flags")
BANDWIDTH_HZ = {0: 8000000, 1: 7000000, 2: 6000000, 3: 0, 4: 5000000, 5: 1712000, 6: 10000000}
TERRESTRIAL_FEC_AUTO, TERRESTRIAL_FEC_8_9 = 5, 7
NETWORK_KNOWN = ("name", "flags", "countrycode")
OURS = ("id", "channelplan", "oldnames")  # attributes this project adds, which enigma2 skips (networkxml.annotate())
PLAN = "channelplan"  # a block of this project: without a name, so enigma2 skips it
INT_MIN, INT_MAX = -2 ** 31, 2 ** 31 - 1


@dataclass
class NetworkReading:
	"""What enigma2 makes of a cables.xml or terrestrial.xml."""
	networks: list = field(default_factory=list)  # (name, flags, countrycode) in file order, a repeated name twice
	transponders: dict = field(default_factory=dict)  # name -> list of dicts as enigma2 keeps them (the later list)
	problems: list = field(default_factory=list)


def _to_int(value):
	"""enigma2 stores the long of strtol in an int (32 bits)."""
	value &= 0xFFFFFFFF
	return value - 2 ** 32 if value > INT_MAX else value


def _read_networks(data, defaults, keep, finish, network_known=NETWORK_KNOWN):
	try:
		if isinstance(data, str):
			data = data.encode("utf-8") if not data.lstrip().startswith("<?xml") else data.encode(_declared(data))
		root = ElementTree.fromstring(data)
	except (ElementTree.ParseError, LookupError) as e:  # LookupError: an encoding in the XML declaration nobody knows
		raise ValueError(f"enigma2 can not read this file: {e}")
	out = NetworkReading()
	for n, net in enumerate(root, 1):
		name = net.get("name")
		if net.tag == PLAN and name is None:
			continue
		where = f"network {n} ({name!r})"
		for key, text in net.attrib.items():
			if key in OURS:
				continue
			if key not in network_known:
				out.problems.append(f"{where}: attribute {key!r} is ignored by enigma2")
			elif text == "":
				out.problems.append(f"{where}: empty {key} (avoid: enigma2 reads attribute text without a check)")
		flags = 0
		if "flags" in net.attrib:
			number = strtol(net.get("flags"))
			if number is None:
				out.problems.append(f"{where}: flags {net.get('flags')!r} is not a whole number, enigma2 uses 0")
			else:
				flags = _to_int(number)
		if name is None:
			count = len(list(net))
			out.problems.append(f"{where}: no name, enigma2 skips it" + (f" and its {count} transponders" if count else ""))
			continue
		out.networks.append((name, flags, net.get("countrycode", "") if "countrycode" in network_known else ""))
		if name in out.transponders:
			out.problems.append(f"{where}: name used before, enigma2 lists it twice and keeps only this transponder list")
		tps = []
		for m, tp in enumerate(net, 1):
			values = dict(defaults)
			twhere = f"{where}, transponder {m} ({tp.get('frequency') or tp.get('centre_frequency')})"
			for key, text in tp.attrib.items():
				if key not in defaults:
					out.problems.append(f"{twhere}: attribute {key!r} is ignored by enigma2")
					continue
				if text == "":
					out.problems.append(f"{twhere}: empty {key} (avoid: enigma2 reads attribute text without a check)")
				number = strtol(text)
				if number is None:
					out.problems.append(f"{twhere}: {key}={text!r} is not a whole number, enigma2 keeps the default {defaults[key]}")
					continue
				values[key] = _to_int(number)
			if not keep(values):
				out.problems.append(f"{twhere}: enigma2 drops it ({' and '.join(k for k in ('frequency', 'symbol_rate', 'centre_frequency') if k in values and not values[k])} missing or 0)")
				continue
			tps.append(finish(values))
		out.transponders[name] = tps
	return out


def _declared(text):
	m = re.match(r'<\?xml[^>]*encoding="([^"]+)"', text.lstrip())
	return m.group(1) if m else "utf-8"


def _finish_cable(values):
	while values["frequency"] > 999999:
		values["frequency"] //= 10
	return values


def _finish_terrestrial(values):
	values["bandwidth"] = BANDWIDTH_HZ.get(values["bandwidth"], 0)
	for key in ("code_rate_hp", "code_rate_lp"):
		if values[key] > TERRESTRIAL_FEC_8_9:
			values[key] = TERRESTRIAL_FEC_AUTO
	return values


def read_cables(data):
	"""data: bytes or str of a cables.xml. -> NetworkReading (port of eDVBDB::readCables)."""
	return _read_networks(data, CABLE_DEFAULTS, lambda v: v["frequency"] and v["symbol_rate"], _finish_cable)


def read_terrestrials(data):
	"""data: bytes or str of a terrestrial.xml. -> NetworkReading (port of eDVBDB::readTerrestrials)."""
	return _read_networks(data, TERRESTRIAL_DEFAULTS, lambda v: v["centre_frequency"], _finish_terrestrial)


def read_atsc(data):
	"""data: bytes or str of an atsc.xml. -> NetworkReading (port of eDVBDB::readATSC)."""
	return _read_networks(data, ATSC_DEFAULTS, lambda v: v["frequency"], lambda v: v, ATSC_NETWORK_KNOWN)


def expected_network_transponder(tp):
	"""The values enigma2 should end up with for a model.CableTransponder, TerrestrialTransponder or AtscTransponder: the
	ones that are meant, so a cable frequency enigma2 would divide by 10 (_finish_cable) is a difference."""
	from ..model import AtscTransponder, CableTransponder, TerrestrialTransponder
	if isinstance(tp, AtscTransponder):
		return {**{k: getattr(tp, k) for k in ATSC_DEFAULTS}, "frequency": tp.frequency_hz}
	if isinstance(tp, TerrestrialTransponder):
		return _finish_terrestrial({k: getattr(tp, k) for k in TERRESTRIAL_DEFAULTS})
	if isinstance(tp, CableTransponder):
		return {k: getattr(tp, k) for k in CABLE_DEFAULTS}
	raise TypeError(f"{type(tp).__name__}: no transponder of cables.xml, terrestrial.xml or atsc.xml")


def compare_networks(reading, networks):
	"""Differences between what enigma2 read and the generator's model (list of model.Network). -> list of text."""
	problems = []
	read_names = [name for name, _, _ in reading.networks]
	meta = {name: (flags, cc) for name, flags, cc in reading.networks}
	for net in networks:
		if net.name not in meta:
			problems.append(f"{net.name}: enigma2 does not find this network")
			continue
		if read_names.count(net.name) > 1:
			problems.append(f"{net.name}: the name is used {read_names.count(net.name)} times, enigma2 keeps one list")
		if meta[net.name] != (net.flags, net.countrycode):
			problems.append(f"{net.name}: enigma2 reads flags/countrycode {meta[net.name]!r}, the generator meant {(net.flags, net.countrycode)!r}")
		got = reading.transponders.get(net.name, [])
		want = [expected_network_transponder(tp) for tp in net.transponders]
		if got != want:
			missing = [w for w in want if w not in got]
			extra = [g for g in got if g not in want]
			detail = []
			if missing:
				detail.append(f"{len(missing)} as meant not read, e.g. {missing[0]}")
			if extra:
				detail.append(f"{len(extra)} read differently, e.g. {extra[0]}")
			problems.append(f"{net.name}: " + ("; ".join(detail) or "same transponders in another order"))
	names = {net.name for net in networks}
	for name in read_names:
		if name not in names:
			problems.append(f"enigma2 reads a network {name!r} that the generator did not write")
	return problems


# Ports of enigma2's readers per delivery system (see the module docstring).
READERS = {"satellite": read, "cable": read_cables, "terrestrial": read_terrestrials, "atsc": read_atsc}
