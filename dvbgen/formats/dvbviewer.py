"""satellites.xml of a run as .ini transponder lists for the Windows program DVBViewer and its tool TransEdit.
Format, sources and what is not certain: docs/data/formats/dvbviewer.md. Not for ProgDVB: it does not read .ini files,
but satellites.xml itself.

One file per orbital position, <number>.ini, with the number of the position as the file name:

	[SATTYPE]
	1=0192                              the position: 0-1800 = degrees east x 10, 1801-3599 = (360 - degrees west) x 10
	2=19.2E Astra 1N/1P                 the name DVBViewer shows
	[DVB]
	0=2                                 the number of transponders
	1=10729,V,23500,34,S2,8PSK          MHz, polarization, kS/s, the digits of the FEC, system, modulation
	2=10744,H,22000,56,DVB-S,QPSK

This is the form of the downloadable lists the manual of TransEdit points to. TransEdit itself writes another form (one
number for modulation, system, rolloff and pilots; kHz since version 4).

The entries of one position (its C, Ku and Ka band) share its file, in the order of the frequency. Windows line ends,
ASCII only. No field in the format, so left out and counted: the input stream of a multistream transponder and
physical layer scrambling. T2MI has no field either: the line tunes the outer stream, as in the dvbv5 and VDR files.
"""
import os
import re

from ..checks import degrees, real_position, split_name
from ..model import FEC, FREQUENCY_LIMITS, MODULATIONS, POL_LETTERS, SATELLITE, SYMBOL_RATE_LIMITS, SYSTEMS
from ..official.common import ascii_text
from .packing import pack
from .vdr import ksym, scrambled

ARCHIVE = "dvbviewer.tar.gz"
FEC_CODES = {v: "Auto" if k == "auto" else k.replace("/", "") for k, v in FEC.items()}
FEC_CODES[FEC["9/10"]] = "91"  # two digits in the downloadable lists
SYSTEM_NAMES = {SYSTEMS["DVB-S"]: "DVB-S", SYSTEMS["DVB-S2"]: "S2"}
MODULATION = {SYSTEMS["DVB-S"]: {MODULATIONS["auto"]: "QPSK", MODULATIONS["QPSK"]: "QPSK"},
	SYSTEMS["DVB-S2"]: {MODULATIONS[m]: m for m in ("QPSK", "8PSK", "16APSK", "32APSK")}}
S2_ONLY = frozenset({"8PSK", "16APSK", "32APSK", "AUTO"})
FREQUENCY_RANGE = tuple(f // 1000 for f in FREQUENCY_LIMITS[SATELLITE])  # MHz
SYMBOL_RATE_RANGE = tuple(r // 1000 for r in SYMBOL_RATE_LIMITS[SATELLITE])  # kS/s
NAME_MAX = 100
FILE_NAME = re.compile(r"^\d{4}\.ini$")


def position_number(tenths):
	"""192 (19.2E) -> '0192'; -8 (0.8W) -> '3592'."""
	return f"{tenths if tenths >= 0 else 3600 + tenths:04d}"


def transponder(tp):
	"""-> (the fields of a line, None) or (None, why it is left out) for a model.Transponder."""
	if scrambled(tp):
		return None, "scrambled"
	if tp.is_id is not None and tp.is_id >= 0:
		return None, "multistream"
	modulation = MODULATION[tp.system].get(tp.modulation, "AUTO" if tp.system == SYSTEMS["DVB-S2"] else None)
	if modulation is None:
		return None, "modulation"
	return ((tp.frequency + 500) // 1000, POL_LETTERS[tp.polarization], ksym(tp.symbol_rate),
		FEC_CODES.get(tp.fec_inner, "Auto"), SYSTEM_NAMES[tp.system], modulation), None


def list_name(tenths, satellites):
	"""'19.2E Astra 1N/1P': the position and the names of its entries, without the band."""
	names = list(dict.fromkeys(split_name(s.name)[2] for s in satellites))
	text = " ".join([degrees(tenths), ", ".join(n for n in names if n)])
	return re.sub(r"\s+", " ", re.sub(r"[^ -~]", " ", ascii_text(text)))[:NAME_MAX].strip()


def export(satellites):
	"""-> ({file name: text}, {reason: transponders left out})."""
	positions, left, files = {}, {}, {}
	for sat in satellites:
		positions.setdefault(real_position(sat), []).append(sat)
	for tenths, sats in positions.items():
		lines = set()
		for tp in (tp for sat in sats for tp in sat.transponders):
			fields, reason = transponder(tp)
			if fields in lines:
				reason = "duplicate"  # the same line after rounding to MHz
			if reason:
				left[reason] = left.get(reason, 0) + 1
			else:
				lines.add(fields)
		if lines:
			number = position_number(tenths)
			out = ["[SATTYPE]", f"1={number}", f"2={list_name(tenths, sats)}", "[DVB]", f"0={len(lines)}"]
			out += [f"{n}=" + ",".join(str(v) for v in fields) for n, fields in enumerate(sorted(lines), 1)]
			files[f"{number}.ini"] = "\r\n".join(out) + "\r\n"
	files["README.md"] = README
	return files, left


README = """# Transponder lists for DVBViewer and TransEdit

The satellite transponders of this run as `.ini` transponder lists for the Windows program
[DVBViewer](https://www.dvbviewer.com) and its tool TransEdit, all in `dvbviewer.tar.gz` (Windows 11 opens it, or 7-Zip):

- `<number>.ini`: one file per orbital position, all bands together. The number is the position in tenths of a degree
  east; west counts on from 180 (`0192.ini` is 19.2E, `3592.ini` is 0.8W, `3300.ini` is 30.0W).

**DVBViewer:** copy the files you want to the `Transponders` folder in the configuration folder of DVBViewer (menu Info
or Help, "Configuration Folder") and start DVBViewer again; the list has the position and the satellites as its name in
the channel scan. A list has no LNB or DiSEqC values: DVBViewer then takes its defaults.

**ProgDVB:** not these files, use `satellites.xml`: copy `formats/enigma2/satellites.xml` of this branch to
`C:\\ProgramData\\ProgDVB\\Transponders` and start ProgDVB again. Tested with ProgDVB 7.80.2 (without a tuner): it reads the
list of satellites from it, and it does not read `.ini` files in that folder.

Each line: frequency in MHz, polarization, symbol rate in kS/s, FEC, system, modulation. The format has no field for an
input stream or for physical layer scrambling, so multistream and scrambled transponders are left out. T2MI has no
field either: the line tunes the outer stream. Also left out: transponders that only the channel list HansSettings
knows (its licence, CC BY-NC 4.0, does not allow free reuse).
The format, its sources and what is not certain: `docs/data/formats/dvbviewer.md` of the main branch.
Licence of these files: GPL-2.0-or-later, the same terms as satellites.xml (see the README of the branch).
"""


def _line_problems(fields):
	"""What is wrong with the values of a [DVB] line (a list of its fields)."""
	if len(fields) != 6:
		return [f"{len(fields)} fields, expected 6"]
	frequency, polarization, symbol_rate, fec, system, modulation = fields
	out = []
	for label, value, (low, high) in (("frequency", frequency, FREQUENCY_RANGE),
			("symbol rate", symbol_rate, SYMBOL_RATE_RANGE)):
		if not re.fullmatch(r"\d{1,9}", value) or not low <= int(value) <= high:
			out.append(f"{label} {value}: not a whole number in {low}-{high}")
	for label, value, known in (("polarization", polarization, tuple(POL_LETTERS)), ("FEC", fec, FEC_CODES.values()),
			("system", system, SYSTEM_NAMES.values()), ("modulation", modulation, S2_ONLY | {"QPSK"})):
		if value not in known:
			out.append(f"{label} {value!r}: not a value of the format")
	if system == "DVB-S" and modulation in S2_ONLY:
		out.append(f"{modulation} does not exist in DVB-S")
	return out


def validate(text, name):
	"""Problems of one .ini file: the sections and keys in their order, the position as the file name has it, the number
	of transponders, every value of a line, ASCII, Windows line ends. -> list of problems."""
	problems = []
	if not text.isascii():
		problems.append(f"{name}: not ASCII")
	if not text.endswith("\r\n") or "\n" in text.replace("\r\n", ""):
		problems.append(f"{name}: not Windows line ends")
	lines = text.splitlines()
	head = "\n".join(lines[:5])
	m = re.fullmatch(r"\[SATTYPE\]\n1=(\d{4})\n2=(\S[^\n]*)\n\[DVB\]\n0=(\d+)", head)
	if not m:
		return problems + [f"{name}: does not start with [SATTYPE], 1=, 2=, [DVB], 0="]
	if f"{m.group(1)}.ini" != name or int(m.group(1)) >= 3600:
		problems.append(f"{name}: position {m.group(1)} in a file named {name}")
	if int(m.group(3)) != len(lines) - 5 or len(lines) == 5:
		problems.append(f"{name}: 0={m.group(3)}, but the file has {len(lines) - 5} transponders")
	for n, line in enumerate(lines[5:], 6):
		number, _, values = line.partition("=")
		if number != str(n - 5):
			problems.append(f"{name} line {n}: number {number}, expected {n - 5}")
		problems += [f"{name} line {n}: {p}" for p in _line_problems(values.split(","))]
	return problems


def validate_folder(directory):
	"""validate() for every <number>.ini; any other file (than README.md, SHA256SUMS and the archive) is a problem.
	-> (files checked, problems)."""
	problems, count = [], 0
	for name in sorted(os.listdir(directory)):
		if FILE_NAME.match(name):
			with open(os.path.join(directory, name), encoding="utf-8", errors="replace", newline="") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
				problems += validate(f.read(), name)
			count += 1
		elif name not in ("README.md", "SHA256SUMS", ARCHIVE):
			problems.append(f"{name}: not a file of the DVBViewer folder")
	return count, problems


def archive(directory):
	"""directory/dvbviewer.tar.gz with README.md and the .ini files under dvbviewer/. -> its path."""
	return pack(directory, "dvbviewer", ARCHIVE)
