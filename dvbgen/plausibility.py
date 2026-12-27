"""Physical plausibility of the lines of the output: whether the values of a line can exist together, from the
standards, without a second source. The doubtful cases below are warnings: every line is on the page of its position or
country ("Check these lines", add_pages()), their number in the report ("Plausibility"). Values that can not exist at
all (impossible_satellites, impossible_networks) are errors that stop the publication (the output checks exit 1).

Satellite (satellites.xml):
- dvb-s: DVB-S (EN 300 421) has QPSK only and the code rates 1/2, 2/3, 3/4, 5/6 and 7/8, and no input streams or
  physical layer scrambling;
- dvb-s2: the code rate must exist for the modulation (EN 302 307: QPSK 1/2 ... 9/10 without 6/7, 8PSK 3/5, 2/3, 3/4,
  5/6, 8/9, 9/10, 16APSK 2/3 ... 9/10, 32APSK 3/4 ... 9/10; enigma2 has no 1/4, 1/3 and 2/5); "auto" is no finding;
- bandwidth: symbol rate x (1 + roll-off) (0.35 DVB-S, 0.20 DVB-S2) above 72 MHz, wider than any transponder;
- overlap: two lines of one position and polarization whose carriers overlap by more than 40 % of the narrower one
  (frequency reuse on another beam, or an old and a new version of one transponder);
- band: a downlink outside C (3.4-4.8 GHz), Ku (10.7-12.75 GHz) and Ka (17.3-22.2 GHz).
Cable (cables.xml): a symbol rate x 1.15 (roll-off of EN 300 429) wider than an 8 MHz channel; carriers of one network
less than 6 MHz apart. Terrestrial (terrestrial.xml): in the countries of the European 8 MHz plan, a UHF centre
frequency off its raster (474 + 8 n MHz) by more than 167 kHz (the offsets of the plans).
"""
from collections import defaultdict
from dataclasses import dataclass

from . import report_pages
from .checks import PAGE_COLUMNS
from .deliveries import by_file, unknown
from .markdown_text import escape as esc
from .model import (ATSC, CABLE, FEC, FREQUENCY_LIMITS, MODULATIONS, POL_LETTERS, POLARIZATIONS, SATELLITE, SYMBOL_RATE_LIMITS,
	SYSTEMS, TERRESTRIAL, stream_out_of_range, within)


@dataclass
class Finding:
	check: str  # a key of CHECKS or IMPOSSIBLE
	where: int  # the position of satellites.xml, 0 for a network
	line: str
	why: str
	place: str  # the position or network, as every report page names it
	code: str  # the code of that page

	@property
	def text(self):
		return f"{self.place}: {self.line}"


F = FEC
DVB_S_FEC = {F["auto"], F["1/2"], F["2/3"], F["3/4"], F["5/6"], F["7/8"]}
DVB_S2_FEC = {
	MODULATIONS["QPSK"]: {F["1/2"], F["3/5"], F["2/3"], F["3/4"], F["4/5"], F["5/6"], F["8/9"], F["9/10"]},
	MODULATIONS["8PSK"]: {F["3/5"], F["2/3"], F["3/4"], F["5/6"], F["8/9"], F["9/10"]},
	MODULATIONS["16APSK"]: {F["2/3"], F["3/4"], F["4/5"], F["5/6"], F["8/9"], F["9/10"]},
	MODULATIONS["32APSK"]: {F["3/4"], F["4/5"], F["5/6"], F["8/9"], F["9/10"]},
}
ROLL_OFF = {0: 0.35, 1: 0.20}  # DVB-S, DVB-S2 (enigma2's system)
MAX_BANDWIDTH_KHZ = 72000
OVERLAP_SHARE = 0.40
SAT_BANDS = (("C", 3400000, 4800000), ("Ku", 10700000, 12750000), ("Ka", 17300000, 22200000))  # kHz
CABLE_CHANNEL_KHZ = 8000
CABLE_ROLL_OFF = 0.15
CABLE_SPACING_KHZ = 6000
RASTER_TOLERANCE_KHZ = 167
UHF_RASTER = (470000, 862000, 474000, 8000)  # kHz: band, first channel, step
# The countries of the 8 MHz UHF raster (the European plan of GE06), by the ISO code in front of the network key. Other
# countries use other rasters (Australia 7 MHz, the Americas and Taiwan 6 MHz), and the lists of VHF band III use 177.5
# and 178 MHz alike: they are not checked.
UHF_8MHZ = set("AD AL AM AT AX AZ BA BE BG BL BY CH CY CZ DE DK EE EH ES FI FO FR GB GE GF GI GP GR HR HU ID IE IS IT LI LS "
	"LT LU LV MA MC MD ME MF MK MQ MT NC NL NO PF PL PM PT RE RO RS RU SE SI SK SM TN TR UA UZ VA VN WF XK YT ZA ZW".split())

CHECKS = {
	"dvb-s": "DVB-S with a modulation, code rate or stream DVB-S does not have",
	"dvb-s2": "DVB-S2 with a code rate its modulation does not have",
	"bandwidth": "occupied bandwidth above 72 MHz",
	"overlap": "carriers of one position and polarization overlap (possible duplicate: old and new version)",
	"band": "downlink outside the C, Ku and Ka bands",
	"cable-width": "symbol rate too wide for an 8 MHz cable channel",
	"cable-spacing": "carriers of one cable network less than 6 MHz apart",
	"raster": "off the 8 MHz channel raster of UHF (European plan)",
}
# Impossible values (errors): outside the limits of dvbgen/model.py (FREQUENCY_LIMITS, SYMBOL_RATE_LIMITS, STREAM_LIMITS) or
# not in the enums of enigma2. Satellite: also a polarization, system, modulation or code rate enigma2 does not have.
# Cable: 6.96-8 MS/s stays the warning cable-width; a modulation, code
# rate, inversion or system outside enigma2's enums (modulation 6 is QAM_AUTO of the Linux DVB API, written by the
# brute-force search lists and tuned as auto). Terrestrial: an enum value enigma2 does not have, a PLP outside 0-255.
# The frequency limits of cable and terrestrial are errors of dvbgen/checks.py already.
IMPOSSIBLE = {
	"sat-frequency": "satellite downlink below 2 GHz or above 22.2 GHz",
	"symbol-rate": "symbol rate of 0 or out of every range a tuner has",
	"value": "a value enigma2 does not have (polarization, system, modulation, code rate, stream, bandwidth ...)",
}
CABLE_QAM_AUTO = 6
NAMES = {v: k for k, v in FEC.items()}
MOD_NAMES = {v: k for k, v in MODULATIONS.items()}


def _on_position(check, sat, tp, line, why):
	return Finding(check, sat.position, line, why, report_pages.position_name(sat.position, tp.frequency),
		report_pages.satellite_code(sat.position, tp.frequency))


def _of_network(check, net, line, why):
	return Finding(check, 0, line, why, report_pages.network_name(net.name, net.key), report_pages.code_of(net.key))


def bandwidth_khz(tp):
	return tp.symbol_rate * (1 + ROLL_OFF.get(tp.system, 0.35)) / 1000


def satellites(sats):
	"""[Finding] of satellites.xml (a list of model.Satellite)."""
	from .report import full_line  # dvbgen.report reads combine; only needed here
	out = []
	for sat in sats:
		groups = defaultdict(list)
		for tp in sat.transponders:
			line = full_line(tp)
			if tp.system == 0:
				if tp.modulation not in (MODULATIONS["auto"], MODULATIONS["QPSK"]) or tp.fec_inner not in DVB_S_FEC:
					out.append(_on_position("dvb-s", sat, tp, line,
						f"{MOD_NAMES.get(tp.modulation, tp.modulation)} {NAMES.get(tp.fec_inner, tp.fec_inner)}"))
				if (tp.is_id is not None and tp.is_id >= 0) or tp.pls_code:
					out.append(_on_position("dvb-s", sat, tp, line, f"input stream {tp.is_id}, PLS code {tp.pls_code}"))
			elif tp.system == 1 and tp.modulation in DVB_S2_FEC and tp.fec_inner != F["auto"]:
				if tp.fec_inner not in DVB_S2_FEC[tp.modulation]:
					out.append(_on_position("dvb-s2", sat, tp, line,
						f"{MOD_NAMES[tp.modulation]} {NAMES.get(tp.fec_inner, tp.fec_inner)}"))
			width = bandwidth_khz(tp)
			if width > MAX_BANDWIDTH_KHZ:
				out.append(_on_position("bandwidth", sat, tp, line, f"{width / 1000:.1f} MHz"))
			if not any(low <= tp.frequency <= high for _, low, high in SAT_BANDS):
				out.append(_on_position("band", sat, tp, line, f"{tp.frequency / 1000:.0f} MHz"))
			groups[tp.polarization].append(tp)
		for tps in groups.values():
			tps = sorted(tps, key=lambda t: t.frequency)
			widest = max((bandwidth_khz(t) for t in tps), default=0)
			for i, a in enumerate(tps):
				for b in tps[i + 1:]:
					if b.frequency - a.frequency > widest:
						break
					if (a.is_id, a.t2mi_plp_id) != (b.is_id, b.t2mi_plp_id):
						continue  # streams of one multistream or T2MI carrier: no duplicate
					wa, wb = bandwidth_khz(a), bandwidth_khz(b)
					overlap = min(a.frequency + wa / 2, b.frequency + wb / 2) - max(a.frequency - wa / 2, b.frequency - wb / 2)
					if overlap > OVERLAP_SHARE * min(wa, wb):
						out.append(_on_position("overlap", sat, a, f"{full_line(a)} and {full_line(b)}",
							f"{100 * overlap / min(wa, wb):.0f} % of the narrower carrier"))
	return out


def networks(nets, delivery):
	"""[Finding] of cables.xml or terrestrial.xml (lists of model.Network)."""
	out = []
	for net in nets:
		if delivery == CABLE:
			freqs = sorted({tp.frequency for tp in net.transponders})
			for tp in net.transponders:
				width = tp.symbol_rate * (1 + CABLE_ROLL_OFF) / 1000
				if width > CABLE_CHANNEL_KHZ:
					out.append(_of_network("cable-width", net, tp.label(), f"{width / 1000:.2f} MHz"))
			for a, b in zip(freqs, freqs[1:]):
				if b - a < CABLE_SPACING_KHZ:
					out.append(_of_network("cable-spacing", net, f"{a // 1000} and {b // 1000} MHz", f"{(b - a) / 1000:g} MHz apart"))
		elif delivery == TERRESTRIAL and net.key.split("-", 1)[0].upper() in UHF_8MHZ:
			low, high, first, step = UHF_RASTER
			for tp in net.transponders:
				khz = (tp.centre_frequency + 500) // 1000
				if low <= khz <= high:
					off = (khz - first) % step
					off = min(off, step - off)
					if off > RASTER_TOLERANCE_KHZ:
						out.append(_of_network("raster", net, tp.label(), f"{off} kHz off the 8 MHz raster of UHF"))
		elif delivery not in (TERRESTRIAL, ATSC):  # atsc.xml has channel plans only: nothing doubtful to find
			raise unknown(delivery)
	return out


def _sat_text(tp):
	pol = POL_LETTERS[tp.polarization] if tp.polarization in POLARIZATIONS.values() else f"pol {tp.polarization}"
	return f"{tp.frequency // 1000} {pol} {tp.symbol_rate // 1000}"


def impossible_satellites(sats):
	"""[Finding] of values of satellites.xml that can not exist (errors: they stop the publication)."""
	out = []
	for sat in sats:
		for tp in sat.transponders:
			line = _sat_text(tp)
			if not within(tp.frequency, FREQUENCY_LIMITS[SATELLITE]):
				out.append(_on_position("sat-frequency", sat, tp, line, f"{tp.frequency / 1000:.0f} MHz"))
			if not within(tp.symbol_rate, SYMBOL_RATE_LIMITS[SATELLITE]):
				out.append(_on_position("symbol-rate", sat, tp, line, f"symbol rate {tp.symbol_rate // 1000} kS/s"
					if tp.symbol_rate else "symbol rate 0"))
			for name, value, known in (("polarization", tp.polarization, POLARIZATIONS.values()),
					("system", tp.system, SYSTEMS.values()), ("modulation", tp.modulation, MODULATIONS.values()),
					("fec_inner", tp.fec_inner, FEC.values())):
				if value not in known:
					out.append(_on_position("value", sat, tp, line, f"{name} {value}"))
			out += [_on_position("value", sat, tp, line, f"{name} {value}") for name, value in stream_out_of_range(tp)]
	return out


def impossible_networks(nets, delivery):
	"""[Finding] of values of cables.xml or terrestrial.xml that can not exist (errors: they stop the publication)."""
	from .networks import VALUE_NAMES  # dvbgen.networks imports a lot; only needed here
	out = []
	known = VALUE_NAMES[delivery]
	for net in nets:
		for tp in net.transponders:
			line = tp.label()
			if delivery == CABLE and not within(tp.symbol_rate, SYMBOL_RATE_LIMITS[CABLE]):
				out.append(_of_network("symbol-rate", net, line, f"symbol rate {tp.symbol_rate // 1000} kS/s"
					if tp.symbol_rate else "symbol rate 0"))
			for name, values in known.items():
				value = getattr(tp, name)
				if value not in values and not (delivery == CABLE and name == "modulation" and value == CABLE_QAM_AUTO):
					out.append(_of_network("value", net, line, f"{name} {value}"))
			if delivery == TERRESTRIAL and not 0 <= tp.plp_id <= 255:
				out.append(_of_network("value", net, line, f"plp_id {tp.plp_id}"))
	return out


def add_pages(kind, findings, impossible=()):
	"""Every finding of a list (kind: its folder) in "Check these lines" of the page of its position or country."""
	columns = (by_file(kind + ".xml").unit.capitalize(), *PAGE_COLUMNS)
	for f, check in [(f, "error: " + IMPOSSIBLE[f.check]) for f in impossible] + [(f, CHECKS[f.check]) for f in findings]:
		report_pages.add(kind, f.code, "check", columns, [(f.place, f.line, check, f.why)])


def markdown(findings, file, impossible=()):
	"""The section "Plausibility: <file> (n)" of the report: the impossible values (errors) and the number of warnings per
	check. The lines of the warnings are on the pages (add_pages())."""
	kind = by_file(file)
	lines = [f"## Plausibility: {file} ({len(findings) + len(impossible)})", "",
		"Values of a line that can not exist together by the standards (dvbgen/plausibility.py). Impossible values "
		"are errors that stop the publication; the other checks are warnings only. Every line: \"Check these lines\" on the "
		f"page of its {'country' if kind.networks else 'position'} in reports/{kind.folder}/.", ""]
	if impossible:
		lines += ["### Impossible values (errors, they stop the publication)", "", "| Check | Line | Why |", "|---|---|---|"]
		lines += [f"| {esc(IMPOSSIBLE[f.check])} | {esc(f.text)} | {esc(f.why)} |" for f in impossible] + [""]
	if not findings:
		return lines + ["No warnings." if impossible else "None.", ""]
	if impossible:
		lines += ["### Warnings", ""]
	counts = defaultdict(int)
	for f in findings:
		counts[f.check] += 1
	return lines + ["| Check | Lines |", "|---|---|"] + [f"| {esc(CHECKS[c])} | {n} |" for c, n in sorted(counts.items())] + [""]
