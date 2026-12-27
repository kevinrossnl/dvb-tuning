"""The lists of a run as channels.conf files for VDR (the Video Disk Recorder, www.tvdr.de), and the services of a group
as a VDR channel list. Format and sources: docs/data/formats/vdr.md.

VDR keeps its channels in channels.conf (vdr(5), "CHANNELS"): one line per channel, 13 fields separated by ':'

	Name;Provider:Frequency:Parameters:Source:Srate:VPID:APID:TPID:CAID:SID:NID:TID:RID

or a group line that starts with ':'. VDR reads the file without comments (cChannels::Load with AllowComments false):
a line VDR can not parse is an error in its log and the channel is lost, so nothing else is written. The channel ID is
Source-NID-TID-SID-RID; with NID and TID both 0 VDR uses the frequency (plus 100000-400000 for the polarization of a
satellite channel) instead of the TID, an ID with SID 0 is invalid (tChannelID::Valid) and of two channels with one ID
VDR keeps the first (cChannels::DeleteDuplicateChannels).

VDR has no scan list of its own: it learns new channels and transponders from the SDT and NIT of every transponder it
tunes (setup "Update channels" 4: add new channels, 5: also new transponders, the default), also during its EPG scan
of the transponders of its channels. What this module writes:

	formats/vdr/dvb-s/<Name>-<position>E|W.conf, dvb-c/<country>-<name>.conf, dvb-t/<country>-<name>.conf
	    one file per satellite entry, cable provider and terrestrial region (the names of the dvbv5 export), with a
	    group line (the name of the satellite, provider or region) and one "transponder line" per transponder: a
	    channel with the tuning values of the transponder, NID 0, TID 0 and a SID made from the stream (seed_sid: 1,
	    1 + the input stream of a DVB-S2 multistream transponder, 257 + the PLP of DVB-T2), no PIDs. VDR tunes such
	    a line, reads the SDT and adds the real channels of the transponder. With NID and TID 0 the channel ID is the
	    source, the frequency in MHz (with the polarization) and that SID: the same transponder in two files has one
	    ID (VDR keeps one line when files are put together), two signals on one frequency have two.
	services/<type>/<group>/channels.conf (dvbgen/services.py)
	    the services of a group as real channels: name and provider, SID, NID (original network ID) and TID of the
	    services.json, no PIDs (VDR takes them from the PAT and PMT when it tunes the channel, "Update channels" 2 or
	    more), CAID 0 (VDR replaces it with the CA systems it finds). Only the service types VDR adds itself
	    (sdt.c: 0x01, 0x02, 0x04, 0x05, 0x0A, 0x16, 0x19, 0x1F, 0x20).

The parameters are written as VDR writes them back (cDvbTransponderParameters::ToString), so a channels.conf VDR saves
again has the same lines: polarization letter, then B C D G M N O P Q S T X Y in this order; a value VDR keeps as
"auto" (999) is left out, as VDR does; rolloff "auto" is O0, P (stream ID) and S are always there where VDR writes
them. Two exceptions: DVB-S with enigma2's modulation auto is M2 (DVB-S has only QPSK), and a cable line with FEC and
modulation both auto is M999 (VDR would write an empty field, which it can not read back). Frequencies: DVB-S in MHz (VDR has no finer unit there), DVB-C and DVB-T in kHz, or in Hz from 1 GHz on (VDR
multiplies a value below 1000000 by 1000 until it is above, so 1002000 kHz would become 1.002 MHz). Symbol rates in
kS/s; DVB-T has 0.

Not in VDR's format, and therefore left out (and counted): satellite transponders with physical layer scrambling (VDR
2.6 has no PLS parameter), DVB-C annex C (S1 is DVB-C2 for VDR's SAT>IP plugin) and transponders whose only sources
are channel lists with a restricted licence (as in the dvbv5 export). enigma2's "DVB-T or T2" becomes two lines, S0 and
S1: VDR does not try both. Inversion is left out (VDR: "if in doubt, omit"). The T2MI values of a satellite
transponder have no field: the line tunes its outer stream.
"""
import os
import re
import unicodedata

from ..model import (CABLE, FEC, FREQUENCY_LIMITS, MODULATIONS, POL_LETTERS, SATELLITE, SYMBOL_RATE_LIMITS, SYSTEMS,
	CableTransponder, TerrestrialTransponder, Transponder)
from . import dvbv5
from .. import deliveries
from .packing import pack

ARCHIVE = "vdr.tar.gz"
FOLDERS = deliveries.values("dvbv5_folder")
SOURCE_LETTER = {d.dvbv5_folder: d.letter.upper() for d in deliveries.DELIVERIES}
NAME_MAX = 100
HZ_FROM_KHZ = 1000000  # from 1 GHz on a cable or terrestrial frequency is written in Hz (see above)

# enigma2 values (dvbgen/model.py, lib/dvb/frontendparms.h) -> VDR's values (dvbdevice.c, *Values maps; 999 = auto)
SAT_FEC = {FEC["auto"]: 999, FEC["1/2"]: 12, FEC["2/3"]: 23, FEC["3/4"]: 34, FEC["5/6"]: 56, FEC["7/8"]: 78,
	FEC["8/9"]: 89, FEC["3/5"]: 35, FEC["4/5"]: 45, FEC["9/10"]: 910, FEC["6/7"]: 67, 15: 0}
SAT_MODULATION = {MODULATIONS["auto"]: 999, MODULATIONS["QPSK"]: 2, MODULATIONS["8PSK"]: 5, MODULATIONS["QAM16"]: 16,
	MODULATIONS["16APSK"]: 6, MODULATIONS["32APSK"]: 7}
CABLE_FEC = {0: 999, 1: 12, 2: 23, 3: 34, 4: 56, 5: 78, 6: 89, 7: 35, 8: 45, 9: 910, 10: 67, 15: 0}
CABLE_MODULATION = {0: 999, 1: 16, 2: 32, 3: 64, 4: 128, 5: 256}
T_BANDWIDTH = {0: 8, 1: 7, 2: 6, 3: 999, 4: 5, 5: 1712, 6: 10}
T_FEC = {0: 12, 1: 23, 2: 34, 3: 56, 4: 78, 5: 999, 6: 67, 7: 89}
T_CONSTELLATION = {0: 2, 1: 16, 2: 64, 3: 999, 4: 256}
T_MODE = {0: 2, 1: 8, 2: 999, 3: 4, 4: 1, 5: 16, 6: 32}
T_GUARD = {0: 32, 1: 16, 2: 8, 3: 4, 4: 999, 5: 128, 6: 19128, 7: 19256}
T_HIERARCHY = {0: 0, 1: 1, 2: 2, 3: 4, 4: 999}
# The service types VDR adds from the SDT itself (sdt.c, cSdtFilter::Process)
SERVICE_TYPES = frozenset({0x01, 0x02, 0x04, 0x05, 0x0A, 0x16, 0x19, 0x1F, 0x20})


def _param(key, value):
	"""VDR's PrintParameter: nothing for "auto" (999)."""
	return "" if value == 999 else f"{key}{value}"


def name_text(text, fallback):
	"""A name or provider as VDR reads it back: no control characters, ':' as '|' (VDR's own replacement), ',' and ';'
	as '.' (',' starts the short name, ';' the provider), white space collapsed, at most NAME_MAX characters."""
	text = "".join(ch if unicodedata.category(ch)[0] != "C" else " " for ch in str(text or ""))
	text = text.replace(":", "|").replace(",", ".").replace(";", ".")
	text = re.sub(r"\s+", " ", text).strip()[:NAME_MAX].strip()
	return text or fallback


def channel_line(name, provider, frequency, parameters, source, srate, sid, nid=0, tid=0):
	"""One channels.conf line without PIDs (VPID, APID, TPID 0, CAID 0) and RID 0. RID stays 0: VDR's SAT>IP plugin
	reads RID % 100 as the frontend to use."""
	full = name_text(name, f"Service {sid}") + (f";{name_text(provider, '')}" if name_text(provider, "") else "")
	return f"{full}:{frequency}:{parameters}:{source}:{srate}:0:0:0:0:{sid}:{nid}:{tid}:0"


# --- the parameters ------------------------------------------------------------------------------------------------------
def scrambled(tp):
	"""A satellite transponder with physical layer scrambling (gold code other than 0): VDR can not tune it."""
	return bool(dvbv5.pls_lines(tp.pls_mode, tp.pls_code))


def sat_parameters(tp):
	"""'VC23M5O0P0S1' for a model.Transponder: polarization, C (FEC), M (modulation), for DVB-S2 O0 (rolloff auto),
	P (the input stream, 0 without multistream) and S1; for DVB-S S0, and M2 when enigma2 has auto (DVB-S has only
	QPSK)."""
	s2 = tp.system == SYSTEMS["DVB-S2"]
	modulation = SAT_MODULATION.get(tp.modulation, 999)
	if not s2 and modulation == 999:
		modulation = 2
	out = POL_LETTERS[tp.polarization] + _param("C", SAT_FEC.get(tp.fec_inner, 999)) + _param("M", modulation)
	if s2:
		out += f"O0P{tp.is_id if tp.is_id and tp.is_id > 0 else 0}"
	return out + ("S1" if s2 else "S0")


def cable_parameters(tp):
	"""'C34M256' for a model.CableTransponder (no S: VDR writes none for cable). FEC and modulation both auto: M999,
	because VDR can not read an empty parameter field (sscanf "%m[^:]" needs a character)."""
	out = _param("C", CABLE_FEC.get(tp.fec_inner, 999)) + _param("M", CABLE_MODULATION.get(tp.modulation, 999))
	return out or "M999"


def terrestrial_parameters(tp, system):
	"""'B8C23G8M64S0T8Y0' (DVB-T, system 0) or 'B8C23M256P1Q0S1T32X0' (DVB-T2, system 1: P = the PLP, Q0 and X0 as VDR
	writes them) for a model.TerrestrialTransponder."""
	out = _param("B", T_BANDWIDTH.get(tp.bandwidth, 999)) + _param("C", T_FEC.get(tp.code_rate_hp, 999)) + \
		_param("D", T_FEC.get(tp.code_rate_lp, 999)) + _param("G", T_GUARD.get(tp.guard_interval, 999)) + \
		_param("M", T_CONSTELLATION.get(tp.constellation, 999))
	if system == 1:
		out += f"P{tp.plp_id or 0}Q0"
	out += f"S{system}" + _param("T", T_MODE.get(tp.transmission_mode, 999))
	if system == 1:
		out += "X0"
	return out + _param("Y", T_HIERARCHY.get(tp.hierarchy_information, 999))


def terrestrial_systems(tp):
	"""The delivery systems of a line: 0, 1, or both for enigma2's "DVB-T or T2" (-1)."""
	return (tp.system,) if tp.system in (0, 1) else (0, 1)


def network_frequency(khz):
	"""A cable or terrestrial frequency in kHz as written: kHz below 1 GHz, Hz from 1 GHz on."""
	return khz if khz < HZ_FROM_KHZ else khz * 1000


def ksym(symbol_rate):
	return (symbol_rate + 500) // 1000


def mhz_text(khz):
	return f"{khz / 1000:g}"


# --- transponder lines (formats/vdr/) -------------------------------------------------------------------------------------
def sat_line(tp, source, provider, sid):
	mhz = (tp.frequency + 500) // 1000
	name = f"{mhz} {POL_LETTERS[tp.polarization]} {ksym(tp.symbol_rate)}"
	if tp.system == SYSTEMS["DVB-S2"] and tp.is_id and tp.is_id > 0:
		name += f" stream {tp.is_id}"
	return channel_line(name, provider, mhz, sat_parameters(tp), source, ksym(tp.symbol_rate), sid)


def seed_sid(stream=0, second=False):
	"""The SID of a transponder line: 1; 1 + the input stream (DVB-S2 multistream); 257 + the PLP (DVB-T2)."""
	return 257 + (stream or 0) if second else 1 + (stream or 0)


def _unique(used, key, sid):
	"""sid, or sid + 1000, + 2000, ... when (key, sid) is used in the file (two transponders of one MHz after
	rounding); the result is added to used."""
	while (key, sid) in used:
		sid += 1000
	used.add((key, sid))
	return sid


def satellite_file(sat):
	"""-> (text or None, {reason: transponders left out}) for one model.Satellite."""
	from ..checks import degrees, real_position
	title = name_text(sat.name, "Satellite")
	source = "S" + degrees(real_position(sat))
	lines, left, used = [], {}, set()
	for tp in sat.transponders:
		if scrambled(tp):
			left["scrambled"] = left.get("scrambled", 0) + 1
		else:
			stream = tp.is_id if tp.system == SYSTEMS["DVB-S2"] and tp.is_id and tp.is_id > 0 else 0
			key = transponder_key((tp.frequency + 500) // 1000, POL_LETTERS[tp.polarization], source)
			lines.append(sat_line(tp, source, title, _unique(used, key, seed_sid(stream))))
	return (f":{title}\n" + "\n".join(lines) + "\n" if lines else None), left


def network_lines(net, delivery):
	"""-> (lines, annex C transponders left out) of a model.Network."""
	title = name_text(net.name, "Network")
	lines, left, used = [], 0, set()
	for tp in net.transponders:
		if delivery == "cable":
			if tp.system == 1:
				left += 1
				continue
			frequency = network_frequency(tp.frequency)
			sid = _unique(used, transponder_key(frequency, "", "C"), seed_sid())
			lines.append(channel_line(f"{mhz_text(tp.frequency)} MHz", title, frequency, cable_parameters(tp), "C",
				ksym(tp.symbol_rate), sid))
		elif delivery == "terrestrial":
			khz = (tp.centre_frequency + 500) // 1000
			frequency = network_frequency(khz)
			for system in terrestrial_systems(tp):
				label = f"{mhz_text(khz)} MHz " + (f"T2 PLP {tp.plp_id or 0}" if system == 1 else "T")
				sid = _unique(used, transponder_key(frequency, "", "T"), seed_sid(tp.plp_id if system == 1 else 0, system == 1))
				lines.append(channel_line(label, title, frequency, terrestrial_parameters(tp, system), "T", 0, sid))
		else:
			raise deliveries.unknown(delivery)
	return lines, left


def export(lists):
	"""lists: {delivery type: its list} (dvbgen/formats/registry.py). -> ({relative path: text}, {reason: transponders left out}). Paths dvb-s/<file>.conf, dvb-c/..., dvb-t/... with
	the file names of the dvbv5 export (dvbgen/formats/dvbv5.py) and README.md."""
	files, left, taken = {}, {}, set()

	def add(folder, base, text):
		name, n = base, 2
		while f"{folder}/{name}".lower() in taken:
			name = f"{base}-{n}"
			n += 1
		taken.add(f"{folder}/{name}".lower())
		files[f"{folder}/{name}.conf"] = text

	for sat in lists.get("satellite") or []:
		text, out = satellite_file(sat)
		for k, v in out.items():
			left[k] = left.get(k, 0) + v
		if text:
			add("dvb-s", dvbv5.file_name(sat), text)
	for d in deliveries.NETWORKS:
		for net in lists.get(d.key) or []:
			lines, annex_c = network_lines(net, d.key)
			if annex_c:
				left["annex C"] = left.get("annex C", 0) + annex_c
			if lines:
				add(d.dvbv5_folder, dvbv5.network_file_name(net),
					f":{name_text(net.name, 'Network')}\n" + "\n".join(lines) + "\n")
	files["README.md"] = README
	return files, left


README = """# VDR channels.conf files

The transponders of this run as `channels.conf` lines for [VDR](https://www.tvdr.de) (2.4 and later), for a local
DVB card or a SAT>IP server (vdr-plugin-satip):

- `dvb-s/<Name>-<position>E|W.conf`: one file per satellite entry (DVB-S frequency in MHz, source `S19.2E`).
- `dvb-c/<country>-<name>.conf`: one file per cable provider (source `C`, frequency in kHz).
- `dvb-t/<country>-<name>.conf`: one file per terrestrial region (source `T`, frequency in kHz; "DVB-T or T2" as two
  lines, `S0` and `S1`).
- `vdr.tar.gz`: all of them in one download; `SHA256SUMS`: the checksum of every file of this folder.

Every file starts with a group line (`:<name>`) followed by one *transponder line* per transponder: a channel named
after its frequency, with the tuning values and NID 0, TID 0, a SID made from the stream (1; 1 + the input stream of
a DVB-S2 multistream transponder; 257 + the PLP of DVB-T2), no PIDs: the same transponder has the same channel ID in
every file, so VDR keeps one line when you put several files together. VDR tunes
these lines (also in its EPG scan), reads the SDT and NIT and adds the real channels and new transponders itself with
the setup "Update channels" on 4 or 5 (5 is VDR's default). Real channels with names and service IDs, where a source
reports them: `services/<type>/<group>/channels.conf` of this branch.

Stop VDR before you change `channels.conf` (VDR writes its own copy back when it ends), append the file(s) you want
or replace the file, start VDR. `clients/vdr/` of the main branch has a script that does this with a backup.
Not in VDR's format and left out: satellite transponders with physical layer scrambling (VDR has no PLS parameter),
DVB-C annex C and the T2MI values; satellite transponders that only the channel list HansSettings knows (its licence,
CC BY-NC 4.0, does not allow free reuse).
The format and every value: `docs/data/formats/vdr.md` of the main branch.
Licence of these files: the same terms as the enigma2 lists (see the README of the main branch).
"""


# --- services (dvbgen/services.py): channels.conf per group ----------------------------------------------------------------
def _sat_transponder(tp):
	return Transponder(frequency=tp["frequency"], polarization=POL_LETTERS.index(tp["polarization"]),
		symbol_rate=tp["symbol_rate"], fec_inner=FEC.get(tp.get("fec", "auto"), 0),
		system=SYSTEMS.get(tp.get("system"), 0), modulation=MODULATIONS.get(tp.get("modulation"), 0),
		is_id=tp.get("is_id"), pls_mode=tp.get("pls_mode"), pls_code=tp.get("pls_code"))


def _dataclass(cls, values):
	from dataclasses import fields
	return cls(**{f.name: values[f.name] for f in fields(cls) if f.name in values})


def service_channels(data):
	"""channels.conf text from a services.json (dict): a group line with the group, then one channel per service of a
	type VDR adds itself, in the order of the services.json. Services without a SID, of a transponder VDR can not tune
	(PLS, annex C) and a second service with the channel ID of an earlier one are left out."""
	delivery, group = data["delivery"], str(data.get("group", ""))
	out, seen = [f":{name_text(group, 'Services')}"], set()
	for tp in data["transponders"]:
		if delivery == "satellite":
			t = _sat_transponder(tp)
			if scrambled(t):
				continue
			mhz = (t.frequency + 500) // 1000
			tunings = [(mhz, sat_parameters(t), "S" + group, ksym(t.symbol_rate))]
		elif delivery == "cable":
			t = _dataclass(CableTransponder, tp)
			if t.system == 1:
				continue
			tunings = [(network_frequency(t.frequency), cable_parameters(t), "C", ksym(t.symbol_rate))]
		elif delivery == "terrestrial":
			t = _dataclass(TerrestrialTransponder, tp)
			khz = (t.centre_frequency + 500) // 1000
			# "DVB-T or T2": both lines have the same channel ID, so only the first (S0) stays (VDR would keep it too)
			tunings = [(network_frequency(khz), terrestrial_parameters(t, s), "T", 0) for s in terrestrial_systems(t)]
		else:
			raise deliveries.unknown(delivery)
		nid, tid = tp.get("onid") or 0, tp.get("tsid") or 0
		for frequency, parameters, source, srate in tunings:
			where = transponder_key(frequency, parameters, source)
			for s in tp["services"]:
				sid = s.get("sid") or 0
				if not 0 < sid <= 0xFFFF or s.get("type", 1) not in SERVICE_TYPES:
					continue
				key = (source, nid, tid if (nid or tid) else where, sid)
				if key in seen:
					continue
				seen.add(key)
				out.append(channel_line(s.get("name"), s.get("provider"), frequency, parameters, source, srate, sid,
					nid, tid))
	return "\n".join(out) + "\n"


# --- the check (validate) and the archive ------------------------------------------------------------------------------
# VDR's value maps (dvbdevice.c) per key; P, Q and X are plain numbers there.
VALUES = {
	"B": {5, 6, 7, 8, 10, 1712, 999}, "C": {0, 12, 23, 34, 35, 45, 56, 67, 78, 89, 910, 999},
	"D": {0, 12, 23, 34, 35, 45, 56, 67, 78, 89, 910, 999}, "G": {4, 8, 16, 32, 128, 19128, 19256, 999},
	"I": {0, 1, 999}, "M": {2, 5, 6, 7, 10, 11, 12, 16, 32, 64, 128, 256, 999}, "N": {0, 1, 999},
	"O": {0, 20, 25, 35}, "S": {0, 1}, "T": {1, 2, 4, 8, 16, 32, 999}, "Y": {0, 1, 2, 4, 999},
	"P": range(0, 256), "Q": range(0, 65536), "X": {0, 1},
}
POLARIZATION_KEYS = "HVLR"
# The order of cDvbTransponderParameters::ToString and the keys it writes per source (S, C, T)
ORDER = "BCDGIMNOPQSTXY"
KEYS = {"S": set("CIMNOPS"), "C": set("CIM"), "T": set("BCDGIMPQSTXY")}
SOURCE = re.compile(r"^(S(\d{1,3}(\.\d)?)[EW]|C|T)$")
FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+&-]*\.conf$")
FREQUENCY_RANGE = {"S": tuple(f // 1000 for f in FREQUENCY_LIMITS[SATELLITE])}  # MHz; cable and terrestrial: see _hz
HZ_RANGE = (40000000, 1300000000)
SRATE_RANGE = {"S": tuple(r // 1000 for r in SYMBOL_RATE_LIMITS[SATELLITE]),
	"C": tuple(r // 1000 for r in SYMBOL_RATE_LIMITS[CABLE]), "T": (0, 0)}
PID = re.compile(r"^\d+(\+\d+)?(=\d+)?$")
PID_LIST = re.compile(r"^[^:]*$")
CAID = re.compile(r"^[0-9A-Fa-f]{1,4}(,[0-9A-Fa-f]{1,4})*$")


def parse_parameters(text):
	"""{key: value} of a parameter field as VDR parses it (cDvbTransponderParameters::Parse), polarization as key with
	value None; raises ValueError where VDR stops ("unknown parameter key", "invalid value for parameter")."""
	out, i, order = {}, 0, []
	while i < len(text):
		key = text[i].upper()
		if key in POLARIZATION_KEYS:
			out[key], i = None, i + 1
		elif key in VALUES:
			m = re.match(r"-?\d+", text[i + 1:])
			if not m:
				raise ValueError(f"invalid value for parameter '{key}'")
			value = int(m.group(0))
			if value not in VALUES[key]:
				raise ValueError(f"invalid value {value} for parameter '{key}'")
			out[key], i = value, i + 1 + len(m.group(0))
		else:
			raise ValueError(f"unknown parameter key '{text[i]}'")
		if key in order:
			raise ValueError(f"parameter '{key}' twice")
		order.append(key)
	return out, order


def _hz(frequency):
	"""Hz of a cable or terrestrial frequency as VDR reads it (FrequencyToHz: times 1000 until at least 1000000)."""
	while frequency and frequency < 1000000:
		frequency *= 1000
	return frequency


def transponder_key(frequency, parameters, source):
	"""What VDR puts in place of the TID when NID and TID are 0 (cChannel::Transponder)."""
	tf = frequency
	while tf > 20000:
		tf //= 1000
	if source.startswith("S"):
		pol = next((c for c in parameters.upper() if c in POLARIZATION_KEYS), "")
		tf += {"H": 100000, "V": 200000, "L": 300000, "R": 400000}.get(pol, 0)
	return tf


def validate(text, kind=None, name="file"):
	"""Problems of one channels.conf as VDR reads it and as this project writes it: every line a group line or a
	channel of 13 fields (name, frequency, parameters VDR parses in the order and with the keys VDR writes for the
	source, a source VDR knows, symbol rate, PIDs, CAID, SID 1-65535, NID, TID, RID 0), a valid and unique channel ID,
	frequencies and symbol rates in their range, UTF-8 without control characters, a new line at the end. kind: the
	source letter every channel must have (S, C or T), None for any. -> list of problems ("<name> line <n>: ...")."""
	problems, ids, channels = [], {}, 0

	def bad(n, what):
		problems.append(f"{name} line {n}: {what}")

	if not text.endswith("\n"):
		problems.append(f"{name}: no new line at the end")
	for n, line in enumerate(text.split("\n")[:-1] if text.endswith("\n") else text.split("\n"), 1):
		if any(unicodedata.category(ch) == "Cc" for ch in line):
			bad(n, "a control character")
			continue
		if line.strip() == "":
			bad(n, "an empty line")
			continue
		if line.startswith(":"):
			continue
		fields = line.split(":")
		if len(fields) == 13 and not fields[2]:
			bad(n, "an empty parameter field (VDR can not read it)")
			continue
		if len(fields) != 13:
			bad(n, f"{len(fields)} fields, VDR's channels have 13: {line[:60]!r}")
			continue
		full, frequency, parameters, source, srate, vpid, apid, tpid, caid, sid, nid, tid, rid = fields
		channels += 1
		if not full.split(";", 1)[0].strip():
			bad(n, "no name")
		m = SOURCE.match(source)
		if not m:
			bad(n, f"source {source!r}: not S<position>E|W, C or T")
			continue
		letter = source[0]
		if kind and letter != kind:
			bad(n, f"source {source} in a file of source {kind}")
		if m.group(2) and float(m.group(2)) > 180:
			bad(n, f"source {source}: position above 180")
		numbers = {}
		for label, value in (("frequency", frequency), ("symbol rate", srate), ("SID", sid), ("NID", nid), ("TID", tid),
				("RID", rid)):
			if not value.isdigit():
				bad(n, f"{label} {value!r}: not a whole number")
			else:
				numbers[label] = int(value)
		if len(numbers) < 6:
			continue
		try:
			params, order = parse_parameters(parameters)
		except ValueError as e:
			bad(n, f"parameters {parameters!r}: {e}")
			continue
		pols = [k for k in order if k in POLARIZATION_KEYS]
		keys = [k for k in order if k not in POLARIZATION_KEYS]
		if letter == "S" and (len(pols) != 1 or order[0] not in POLARIZATION_KEYS):
			bad(n, f"parameters {parameters!r}: a satellite channel starts with one polarization (H, V, L, R)")
		if letter != "S" and pols:
			bad(n, f"parameters {parameters!r}: a polarization for source {letter}")
		if any(k not in KEYS[letter] for k in keys):
			bad(n, f"parameters {parameters!r}: {''.join(k for k in keys if k not in KEYS[letter])} not written by VDR "
				f"for source {letter}")
		if keys != sorted(keys, key=ORDER.index):
			bad(n, f"parameters {parameters!r}: not in VDR's order ({ORDER})")
		if letter in "ST" and "S" not in params:
			bad(n, f"parameters {parameters!r}: no delivery system (S)")
		if letter == "S" and params.get("S") == 1 and ("P" not in params or "O" not in params):
			bad(n, f"parameters {parameters!r}: DVB-S2 without O and P, as VDR writes them")
		if letter == "T" and params.get("S") == 1 and not {"P", "Q", "X"} <= set(params):
			bad(n, f"parameters {parameters!r}: DVB-T2 without P, Q and X, as VDR writes them")
		if letter in "ST" and params.get("S") == 0 and set(params) & {"N", "O", "P", "Q", "X"}:
			bad(n, f"parameters {parameters!r}: a parameter of the second generation with S0")
		f = numbers["frequency"]
		if letter == "S":
			low, high = FREQUENCY_RANGE["S"]
			if not low <= f <= high:
				bad(n, f"frequency {f}: outside {low}-{high} MHz")
		elif not HZ_RANGE[0] <= _hz(f) <= HZ_RANGE[1]:
			bad(n, f"frequency {f}: {_hz(f)} Hz for VDR, outside {HZ_RANGE[0]}-{HZ_RANGE[1]}")
		low, high = SRATE_RANGE[letter]
		if not low <= numbers["symbol rate"] <= high:
			bad(n, f"symbol rate {srate}: outside {low}-{high}")
		if not PID.match(vpid) or not apid or not PID_LIST.match(apid) or not tpid or not CAID.match(caid):
			bad(n, "VPID, APID, TPID or CAID not in VDR's form")
		if not 0 < numbers["SID"] <= 0xFFFF:
			bad(n, f"SID {sid}: VDR needs 1-65535 (an ID with SID 0 is invalid)")
		if numbers["NID"] > 0xFFFF or numbers["TID"] > 0xFFFF:
			bad(n, "NID or TID above 65535")
		if numbers["RID"] != 0:
			bad(n, f"RID {rid}: not 0 (the SAT>IP plugin reads it as the frontend)")
		t = numbers["TID"] if numbers["NID"] or numbers["TID"] else transponder_key(f, parameters, source)
		key = (source, numbers["NID"], t, numbers["SID"], numbers["RID"])
		if key in ids:
			bad(n, f"the channel ID of line {ids[key]} (VDR keeps only the first)")
		else:
			ids[key] = n
	if not channels:
		problems.append(f"{name}: no channel")
	return problems


def validate_folder(directory):
	"""validate() for every file of directory/dvb-s, dvb-c and dvb-t (source S, C, T); any other file (than README.md,
	SHA256SUMS and the archive) is a problem. -> (files checked, problems)."""
	problems, count = [], 0
	for entry in sorted(os.listdir(directory)):
		path = os.path.join(directory, entry)
		if entry in SOURCE_LETTER and os.path.isdir(path):
			for n in sorted(os.listdir(path)):
				rel = f"{entry}/{n}"
				if not FILE_NAME.match(n):
					problems.append(f"{rel}: not a <name>.conf of plain ASCII letters, digits and . _ + & -")
					continue
				with open(os.path.join(path, n), encoding="utf-8", errors="replace") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
					problems += validate(f.read(), SOURCE_LETTER[entry], rel)
				count += 1
		elif entry not in ("README.md", "SHA256SUMS", ARCHIVE):
			problems.append(f"{entry}: not a file of the VDR folder")
	return count, problems


def archive(directory):
	"""directory/vdr.tar.gz with README.md and dvb-s/, dvb-c/, dvb-t/ under vdr/. -> its path."""
	return pack(directory, "vdr", ARCHIVE)
