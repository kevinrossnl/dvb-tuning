"""The lists of a run as scanfile.dvb, the scan data of Kaffeine (the KDE media player). Format and sources:
docs/data/formats/kaffeine.md.

Kaffeine keeps every scan list in one file (DvbManager::readScanData in src/dvb/dvbmanager.cpp, the lines in
src/dvb/dvbtransponder.cpp):

	# a comment (only written before the date)
	[date]
	2026-12-18
	[dvb-c/nl-Example]                                    a section: <type>/<name>, no spaces
	C 156000000 6900000 AUTO QAM256                       Hz, symbols/s, FEC, modulation
	[dvb-s/Astra-1N-1P-19.2E]
	S 10743000 H 22000000 5/6                             kHz, polarization, symbols/s, FEC
	S2 10729000 V 23500000 3/4 AUTO 8PSK                  ... and rolloff, modulation
	[dvb-t/uk-ofcom-winterhill]
	T 474000000 8MHz 2/3 AUTO QAM64 8k 1/32 NONE          Hz, bandwidth, FEC high, FEC low, modulation, mode, guard, hierarchy
	T2 490000000 8MHz 2/3 AUTO QAM256 32k 1/128 AUTO 0    ... and the PLP

The sections have the names of the dvbv5 files (dvbgen/formats/dvbv5.py: a region after its stable ID). The name of a
satellite section ends with "-<position>E|W": Kaffeine reads the position of a USALS rotor from it
(src/dvb/dvbdevice.cpp). The date is the day of the run: at its start Kaffeine replaces a file of the user that is
older than the one it was installed with.

enigma2's "DVB-T or T2" becomes a T and a T2 line; with a DVB-T device Kaffeine drops the T2 lines, as it drops S2 for
a DVB-S device. A value DVB-T does not have (QAM256, 16k, 1/128, ...) is AUTO there. Left out and counted, because the
format has no field or value for them: multistream (the input stream), physical layer scrambling, DVB-C annex C, a
DVB-T line of 1.7 or 10 MHz. T2MI has no field either: the line tunes the outer stream.
"""
import datetime
import os
import re

from ..model import FEC, MODULATIONS, POL_LETTERS, SYSTEMS
from . import dvbv5
from .packing import pack
from .vdr import scrambled, terrestrial_systems

ARCHIVE = "kaffeine.tar.gz"
FILE = "scanfile.dvb"
COMMENT = "# made by dvb-tuning (GPL-2.0-or-later): formats/kaffeine/README.md of its results branch"
NO_DATE = "1970-01-01"
CREATED = re.compile(r"(\d{1,2})(?:st|nd|rd|th) of ([A-Z][a-z]+) (\d{4})")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
	"December")
SAT_FEC = {v: k.upper() for k, v in FEC.items()}
S2_MODULATION = {MODULATIONS[m]: m for m in ("QPSK", "8PSK", "16APSK", "32APSK")}
CABLE_MODULATION = {1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"}
T_BANDWIDTH = {0: "8MHz", 1: "7MHz", 2: "6MHz", 3: "AUTO", 4: "5MHz", 5: "1.7MHz", 6: "10MHz"}
T_MODULATION = {0: "QPSK", 1: "QAM16", 2: "QAM64", 4: "QAM256"}
T_MODE = {k: v.replace("K", "k") for k, v in dvbv5.T_MODE_NAMES.items()}

# The values of Kaffeine's enumToLinuxtv() per field, and the fields of every kind of line (fromString()).
RATES = frozenset("NONE 1/2 1/3 1/4 2/3 2/5 3/4 3/5 4/5 5/6 6/7 7/8 8/9 9/10 AUTO".split())
HIERARCHIES = frozenset("NONE 1 2 4 AUTO".split())
T_VALUES = {"bandwidth": frozenset("5MHz 6MHz 7MHz 8MHz AUTO".split()),
	"modulation": frozenset("QPSK QAM16 QAM64 AUTO".split()), "mode": frozenset("2k 4k 8k AUTO".split()),
	"guard": frozenset("1/4 1/8 1/16 1/32 AUTO".split())}
T2_VALUES = {"bandwidth": T_VALUES["bandwidth"] | {"1.7MHz", "10MHz"}, "modulation": T_VALUES["modulation"] | {"QAM256"},
	"mode": T_VALUES["mode"] | {"1k", "16k", "32k"}, "guard": T_VALUES["guard"] | {"19/128", "19/256", "1/128"}}


def _terrestrial_fields(values):
	return ("frequency", values["bandwidth"], RATES, RATES, values["modulation"], values["mode"], values["guard"],
		HIERARCHIES)


FIELDS = {
	"C": ("frequency", "symbol rate", RATES, frozenset("QAM16 QAM32 QAM64 QAM128 QAM256 AUTO".split())),
	"S": ("frequency", frozenset(POL_LETTERS), "symbol rate", RATES),
	"S2": ("frequency", frozenset(POL_LETTERS), "symbol rate", RATES, frozenset("20 25 35 AUTO".split()),
		frozenset("QPSK 8PSK 16APSK 32APSK AUTO".split())),
	"T": _terrestrial_fields(T_VALUES),
	"T2": _terrestrial_fields(T2_VALUES) + ("PLP",),
}
KINDS = {"dvb-c": ("C",), "dvb-s": ("S", "S2"), "dvb-t": ("T", "T2")}
RANGES = {"symbol rate": (1000, 100000000), "PLP": (0, 255)}  # the frequency: dvbv5.FREQUENCY_RANGE (the same units)
SECTION = re.compile(r"^\[(dvb-[cst])/([A-Za-z0-9][A-Za-z0-9._+&-]*)\]$")
POSITION = re.compile(r"-\d{1,3}\.\d[EW]$")


def day(header):
	"""'File created on Friday, 18th of December 2026 12:00:00 [UTC]' -> '2026-12-18'; NO_DATE without it."""
	m = CREATED.search(header or "")
	if not m or m.group(2) not in MONTHS:
		return NO_DATE
	return datetime.date(int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1))).isoformat()


# --- the lines: -> ([line], None) or ([], why the transponder is left out) ------------------------------------------------
def satellite_lines(tp):
	if scrambled(tp):
		return [], "scrambled"
	if tp.is_id is not None and tp.is_id >= 0:
		return [], "multistream"
	start = f"{tp.frequency} {POL_LETTERS[tp.polarization]} {tp.symbol_rate} {SAT_FEC.get(tp.fec_inner, 'AUTO')}"
	if tp.system == SYSTEMS["DVB-S2"]:
		return [f"S2 {start} AUTO {S2_MODULATION.get(tp.modulation, 'AUTO')}"], None
	if tp.modulation not in (MODULATIONS["auto"], MODULATIONS["QPSK"]):
		return [], "modulation"
	return [f"S {start}"], None


def cable_lines(tp):
	if tp.system == 1:
		return [], "annex C"
	return [f"C {tp.frequency * 1000} {tp.symbol_rate} {dvbv5.CABLE_FEC_NAMES.get(tp.fec_inner, 'AUTO')} "
		f"{CABLE_MODULATION.get(tp.modulation, 'AUTO')}"], None


def terrestrial_lines(tp):
	bandwidth = T_BANDWIDTH.get(tp.bandwidth, "AUTO")
	out = []
	for system in terrestrial_systems(tp):
		known = T2_VALUES if system == 1 else T_VALUES
		if bandwidth not in known["bandwidth"]:
			continue
		values = {"modulation": T_MODULATION.get(tp.constellation), "mode": T_MODE.get(tp.transmission_mode),
			"guard": dvbv5.T_GUARD_NAMES.get(tp.guard_interval)}
		modulation, mode, guard = (v if v in known[k] else "AUTO" for k, v in values.items())
		line = [str(tp.centre_frequency), bandwidth, dvbv5.T_FEC_NAMES.get(tp.code_rate_hp, "AUTO"),
			dvbv5.T_FEC_NAMES.get(tp.code_rate_lp, "AUTO"), modulation, mode, guard,
			dvbv5.T_HIERARCHY_NAMES.get(tp.hierarchy_information, "AUTO")]
		out.append(" ".join(["T2", *line, str(tp.plp_id or 0)] if system == 1 else ["T", *line]))
	return out, None if out else "bandwidth"


def _free(name, taken, position=""):
	"""name + position, with -2, -3, ... after the name when a section has it already (upper and lower case the same)."""
	full, n = name + position, 2
	while full.lower() in taken:
		full = f"{name}-{n}{position}"
		n += 1
	taken.add(full.lower())
	return full


def _satellite_section(sat, taken):
	name = dvbv5.file_name(sat)
	at = name.rindex("-")  # the position stays at the end: Kaffeine reads it from there
	return _free("dvb-s/" + name[:at], taken, name[at:])


def export(lists, header=None):
	"""lists: {delivery type: its list} (dvbgen/formats/registry.py). -> ({"scanfile.dvb": text, "README.md": text}, {reason: transponders left out}); without any transponder only
	the README."""
	out, left, taken = [], {}, set()

	def add(section, transponders, make):
		lines = []
		for tp in transponders:
			made, reason = make(tp)
			if not reason and all(line in lines for line in made):
				reason = "duplicate"
			if reason:
				left[reason] = left.get(reason, 0) + 1
			lines += [line for line in made if line not in lines]
		if lines:
			out.extend([f"[{section()}]", *lines])

	for net in lists.get("cable") or []:
		add(lambda net=net: _free("dvb-c/" + dvbv5.network_file_name(net), taken), net.transponders, cable_lines)
	for sat in lists.get("satellite") or []:
		add(lambda sat=sat: _satellite_section(sat, taken), sat.transponders, satellite_lines)
	for net in lists.get("terrestrial") or []:
		add(lambda net=net: _free("dvb-t/" + dvbv5.network_file_name(net), taken), net.transponders, terrestrial_lines)
	files = {"README.md": README}
	if out:
		files[FILE] = "\n".join([COMMENT, "[date]", day(header), *out]) + "\n"
	return files, left


README = """# Scan data for Kaffeine

The transponders of this run as `scanfile.dvb`, the one file in which [Kaffeine](https://apps.kde.org/kaffeine/) (2.0
and later) keeps its scan lists: a section per satellite (`dvb-s/<Name>-<position>E|W`), cable provider
(`dvb-c/<country>-<name>`) and terrestrial region (`dvb-t/<country>-<name>`), named as the files of `formats/dvbv5/`.

The file is in `kaffeine.tar.gz`.

Install: unpack the archive, close Kaffeine, keep a copy of your file, put this one at `~/.local/share/kaffeine/scanfile.dvb`, start Kaffeine
and choose your satellite, provider or region again in "Configure Television" (the names differ from those of Kaffeine's
own file).

- "Update Scan Data over Internet" in Kaffeine replaces the file with Kaffeine's own again; so does a newer version of
  Kaffeine whose own file has a later date.
- This file has no ATSC and ISDB-T sections (the Americas, Japan): keep Kaffeine's own file for those.

Not in Kaffeine's format, so left out: multistream and scrambled (PLS) satellite transponders, DVB-C annex C, DVB-T of
1.7 and 10 MHz (written as DVB-T2 only). T2MI has no field: the line tunes the outer stream. Also left out: satellite
transponders that only the channel list HansSettings knows (its licence, CC BY-NC 4.0, does not allow free reuse).
The format and every value: `docs/data/formats/kaffeine.md` of the main branch.
Licence of this file: GPL-2.0-or-later, the same terms as satellites.xml, cables.xml and terrestrial.xml (see the README
of the branch).
"""


# --- the check ----------------------------------------------------------------------------------------------------------
def _line_problems(folder, line):
	"""What Kaffeine (or a tuner) would not take in a line of a section of dvb-c/, dvb-s/ or dvb-t/."""
	kind, *values = line.split(" ")
	if kind not in KINDS[folder]:
		return [f"a {kind!r} line does not belong in {folder}/"]
	if len(values) != len(FIELDS[kind]):
		return [f"{len(values)} fields after {kind}, expected {len(FIELDS[kind])}"]
	out = []
	for value, known in zip(values, FIELDS[kind]):
		if isinstance(known, frozenset):
			if value not in known:
				out.append(f"{value!r}: not a value Kaffeine knows there")
			continue
		low, high = RANGES.get(known) or dvbv5.FREQUENCY_RANGE[folder]
		if not re.fullmatch(r"\d{1,10}", value) or not low <= int(value) <= high:
			out.append(f"{known} {value}: not a whole number in {low}-{high}")
	return out


def _date_problems(text):
	try:
		if datetime.date.fromisoformat(text).isoformat() != text:
			raise ValueError(text)
	except ValueError:
		return [f"{FILE} line 3: {text!r} is not a date (YYYY-MM-DD)"]
	return [f"{FILE} line 3: no date of the run"] if text == NO_DATE else []


def validate(text):
	"""Problems of a scanfile.dvb as Kaffeine reads it and as this module writes it: ASCII, the comment, [date] and an ISO
	date, then sections with a name of their own and at least one line, every value one of Kaffeine's. -> list."""
	problems = [] if text.isascii() else [f"{FILE}: not ASCII"]
	if not text.endswith("\n"):
		problems.append(f"{FILE}: no new line at the end")
	lines = text.splitlines()
	if len(lines) < 4 or lines[0] != COMMENT or lines[1] != "[date]":
		return problems + [f"{FILE} line 1: does not start with the comment, [date] and the date"]
	problems += _date_problems(lines[2])
	folder, seen, last = None, set(), ""
	for n, line in enumerate(lines[3:], 4):
		m = SECTION.match(line)
		if not m and (line.startswith("[") or folder is None):
			problems.append(f"{FILE} line {n}: not a section [dvb-c|s|t/<name>]: {line[:60]!r}")
		elif not m:
			problems += [f"{FILE} line {n}: {p}" for p in _line_problems(folder, line)]
		else:
			folder = m.group(1)
			if line.lower() in seen:
				problems.append(f"{FILE} line {n}: section {line} twice")
			seen.add(line.lower())
			if folder == "dvb-s" and not POSITION.search(m.group(2)):
				problems.append(f"{FILE} line {n}: {line} does not end with its position")
			if last.startswith("["):
				problems.append(f"{FILE} line {n - 1}: a section with no transponder")
		last = line
	if last.startswith("["):
		problems.append(f"{FILE} line {len(lines)}: a section with no transponder")
	return problems


def validate_folder(directory):
	"""validate() for scanfile.dvb; any other file (than README.md, SHA256SUMS and the archive) is a problem.
	-> (files checked, problems)."""
	problems, count = [], 0
	for name in sorted(os.listdir(directory)):
		if name == FILE:
			with open(os.path.join(directory, name), encoding="utf-8", errors="replace") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
				problems += validate(f.read())
			count += 1
		elif name not in ("README.md", "SHA256SUMS", ARCHIVE):
			problems.append(f"{name}: not a file of the Kaffeine folder")
	return count, problems


def archive(directory):
	"""directory/kaffeine.tar.gz with README.md and scanfile.dvb under kaffeine/. -> its path."""
	return pack(directory, "kaffeine", ARCHIVE)
