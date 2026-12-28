"""Signal values of receiver scans (description format 2): what they are, the margin above the SNR a carrier needs,
and the three things the generator does with them. Nothing here can give a receiver scan more weight than it has
without signal values: the values can only lower the weight of a lock, or keep a missing line from counting as gone.

The description of a receiver scan (inputs/receivers/<account>/<receiver>.json, scripts/checks/receiver_pr.py) has
from format 2 on:

	"dishes": [{"size": "75-80", "positions": [130, 192, 235, 282]}, {"size": "unknown", "positions": [-50], "motor": true}]
	"signal": [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, "snr": 13.4, "sig": 71, "ber": 0}, ...]

dishes: every dish of the receiver with its size as chosen in the plugin (DISH_SIZES; "unknown" = "Don't know") and the
positions it receives (tenths of a degree, west negative). signal: every transponder the transponder check tuned, locked
or not: position, frequency (kHz), polarisation (0 H, 1 V, 2 L, 3 R), symbol rate, the optional stream selection
("isid", "plp"), "lock" (1/0), and what the tuner reported (enigma2 getFrontendStatus), coarse because the file is
public: "snr" (dB in steps of 0.5; tuner_signal_quality_db / 100), "sig" (signal strength in steps of 5 %,
tuner_signal_power / 655.35) and "ber" (tuner_bit_error_rate as 0 or a power of ten). A value the tuner does not report is left out. A scan made another way (the channel list of the
box, the full scan) has dishes but no signal; format 1 has neither. Both are read as before.

The margin of a lock is its SNR minus the SNR its modulation and code rate need (REQUIRED_SNR). The generator uses it:
 1. absence (absence_counts): a line of a position that a scan with signal values did not lock only counts as "not
    seen" when the same scan locked another transponder on the same position, polarisation and LNB band with at least
    Config.absence_margin_db margin; otherwise the dish or the LNB band may simply not receive it.
 2. weight (factor): a lock with less than Config.signal_edge_db margin weighs Config.signal_edge_factor; a lock below
    the SNR the carrier needs (margin < 0) is no vote, only a proposal. A scan whose SNR readings do not fit at all
    (more than UNCALIBRATED_SHARE of its locks below 0 margin) is read as if it had no signal values.
 3. reception (reception()): per transponder, country and dish band the number of receivers and the median margin, only
    for cells with at least Config.reception_min_accounts accounts.
"""
import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from . import tuners
from .checks import position_label
from .model import POL_LETTERS, band

# The sizes the plugin offers (the value stored in the description) and the size in cm used to compare dishes.
DISH_SIZES = ("45", "60", "65-70", "75-80", "85-90", "100", "120", ">120", "unknown")
DISH_CM = {"45": 45, "60": 60, "65-70": 67.5, "75-80": 77.5, "85-90": 87.5, "100": 100, "120": 120, ">120": 135}
# Dish bands of the reception file: few and wide, so that a cell soon has enough accounts and says little about one box.
DISH_BANDS = (("up to 60 cm", ("45", "60")), ("65-80 cm", ("65-70", "75-80")), ("85-100 cm", ("85-90", "100")),
	("120 cm and more", ("120", ">120")))
BAND_OF = {size: name for name, sizes in DISH_BANDS for size in sizes}
REFERENCE_CM = 80  # margins normalised to this dish size (plausibility only)

# The SNR (Es/N0 in dB) a carrier needs, by (system, modulation, fec_inner) in enigma2's values (dvbgen/model.py).
# DVB-S2: ETSI EN 302 307-1 V1.4.1 (and V1.3.1), table 13, "Es/No performance at Quasi Error Free PER = 10-7 (AWGN
#   channel)", ideal values for normal FECFRAMEs (64 800 bits). EN 302 307-2 (DVB-S2X) keeps these modes with the same
#   values; the modes DVB-S2X adds (13/45, 9/20, 8PSK 23/36, 64APSK ...) have no value in enigma2's
#   eDVBFrontendParametersSatellite (fec_inner 1/2..9/10, modulation QPSK..32APSK), so a receiver can not report them
#   and they have no entry: their margin is unknown, which changes nothing.
# DVB-S: ETSI EN 300 421 V1.1.2, table 2 (Eb/N0 for BER 2e-4 after Viterbi, quasi error free after Reed-Solomon:
#   1/2 4.5, 2/3 5.0, 3/4 5.5, 5/6 6.0, 7/8 6.4 dB), as Es/N0 = Eb/N0 + 10 log10(2 R 188/204).
# Real demodulators need some tenths of a dB more than these ideal values; Config.signal_edge_db covers that.
QPSK, PSK8, APSK16, APSK32 = 1, 2, 4, 5
FEC_CODES = {1: (1, 2), 2: (2, 3), 3: (3, 4), 4: (5, 6), 5: (7, 8), 6: (8, 9), 7: (3, 5), 8: (4, 5), 9: (9, 10)}
DVB_S_EB_N0 = {1: 4.5, 2: 5.0, 3: 5.5, 4: 6.0, 5: 6.4}
DVB_S2 = {
	QPSK: {1: 1.00, 7: 2.23, 2: 3.10, 3: 4.03, 8: 4.68, 4: 5.18, 6: 6.20, 9: 6.42},
	PSK8: {7: 5.50, 2: 6.62, 3: 7.91, 4: 9.35, 6: 10.69, 9: 10.98},
	APSK16: {2: 8.97, 3: 10.21, 8: 11.03, 4: 11.61, 6: 12.89, 9: 13.13},
	APSK32: {3: 12.73, 8: 13.64, 4: 14.28, 6: 15.69, 9: 16.05},
}


def _dvb_s(fec):
	n, d = FEC_CODES[fec]
	return round(DVB_S_EB_N0[fec] + 10 * math.log10(2 * n / d * 188 / 204), 2)


REQUIRED_SNR = {(0, QPSK, fec): _dvb_s(fec) for fec in DVB_S_EB_N0}
REQUIRED_SNR.update({(1, mod, fec): value for mod, rates in DVB_S2.items() for fec, value in rates.items()})


def required_snr(tp):
	"""The SNR (dB) the carrier of a satellite transponder needs, or None when its modulation or code rate is not
	known (auto, or a combination that is not in the table). DVB-S is always QPSK (modulation auto counts as QPSK)."""
	modulation = (tp.modulation or QPSK) if tp.system == 0 else tp.modulation
	return REQUIRED_SNR.get((tp.system, modulation, tp.fec_inner))


def margin(tp, snr):
	"""SNR minus the SNR the carrier needs, rounded to 0.1 dB; None when one of them is not known."""
	need = required_snr(tp)
	if snr is None or need is None:
		return None
	return round(snr - need, 1)


def lnb_band(frequency):
	"""The band an LNB switches for the frequency (kHz): C, Ku low (below 11.7 GHz, no 22 kHz tone), Ku high, Ka."""
	b = band(frequency)
	if b == "Ku":
		return "Ku-low" if frequency < 11700000 else "Ku-high"
	return b


@dataclass
class Entry:
	"""One tuned transponder of a scan with signal values. position: as the scan stored it (west negative)."""
	position: int
	frequency: int
	polarization: int
	symbol_rate: int
	locked: bool
	is_id: int = None
	plp: int = None
	snr: float = None
	strength: int = None
	ber: int = None
	tuner: str = None  # the name of the tuner that made this lock, when the scan gives it (dvbgen/tuners.py)
	margin: float = None  # set by attach() from the modulation and code rate of the matching lamedb line


@dataclass
class Scan:
	"""The signal values and dishes of one receiver scan (description format 2)."""
	entries: list
	dishes: dict  # position -> size (DISH_SIZES)
	region: str = ""
	uncalibrated: bool = False  # set by attach(): its SNR readings do not fit, read as if it had no signal values

	def dish(self, position):
		return self.dishes.get(position, "unknown")


@dataclass
class Signal:
	"""The signal values of one observation (a locked line of a scan with signal values)."""
	scan: Scan
	entry: Entry

	@property
	def margin(self):
		return None if self.scan.uncalibrated else self.entry.margin


# Privacy: the scan files are public, so they hold coarse values only (the plugin rounds before the upload, the pull
# request check refuses finer ones, and the generator reads a finer one as rounded): the SNR in steps of 0.5 dB, the
# signal strength in steps of 5 % and the bit error rate as 0 or a power of ten.
SNR_STEP, STRENGTH_STEP = 0.5, 5


def coarse_snr(snr):
	return int(float(snr) / SNR_STEP + 0.5) * SNR_STEP


def coarse_strength(sig):
	return int(sig / STRENGTH_STEP + 0.5) * STRENGTH_STEP


def coarse_ber(ber):
	return 0 if ber <= 0 else 10 ** int(round(math.log10(ber)))


def _int(value, low, high):
	return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None


def read(meta):
	"""The Scan of a description (dict), or None for a description without signal values (format 1, or no "signal").
	Entries that can not be read are skipped (scripts/checks/receiver_pr.py refuses them before a merge)."""
	if not isinstance(meta, dict) or not isinstance(meta.get("format"), int) or meta["format"] < 2:
		return None
	values = meta.get("signal")
	if not isinstance(values, list) or not values:
		return None
	dishes = {}
	for dish in meta.get("dishes") or []:
		if isinstance(dish, dict) and dish.get("size") in DISH_SIZES and isinstance(dish.get("positions"), list):
			for p in dish["positions"]:
				if _int(p, -1800, 1800) is not None:
					dishes[p] = dish["size"]
	entries = []
	for v in values:
		if not isinstance(v, dict):
			continue
		pos, freq, pol, sr = _int(v.get("pos"), -1800, 1802), _int(v.get("freq"), 1, 10 ** 8), _int(v.get("pol"), 0, 3), _int(v.get("sr"), 0, 10 ** 9)
		if None in (pos, freq, pol, sr) or _int(v.get("lock"), 0, 1) is None:
			continue
		snr = v.get("snr")
		snr = coarse_snr(snr) if isinstance(snr, (int, float)) and not isinstance(snr, bool) and 0 <= snr <= 50 else None
		sig = _int(v.get("sig"), 0, 100)
		entries.append(Entry(pos, freq, pol, sr, v["lock"] == 1, _int(v.get("isid"), -1, 255), _int(v.get("plp"), -1, 255),
			snr, None if sig is None else coarse_strength(sig), _int(v.get("ber"), 0, 2 ** 32),
			v["tuner"] if tuners.valid(v.get("tuner")) else None))
	if not entries:
		return None
	region = meta.get("region") if isinstance(meta.get("region"), str) else ""
	return Scan(entries, dishes, region)


UNCALIBRATED_SHARE = 0.25  # more locks than this below the SNR they need: the tuner's SNR is no dB value


def _key(position, frequency, polarization, is_id, plp):
	return position, polarization, None if is_id in (None, -1, 255) else is_id, None if plp in (None, -1) else plp, round(frequency / 1000)


def attach(observations, scan, tuner=None):  # NOSONAR - returns its argument, changed in place, so calls can be chained
	"""Gives every observation of one receiver scan its Signal (the entry of the same line) and every locked entry its
	margin. Observations without an entry keep signal None. tuner: the tuner name of the whole scan ("tuner" in the
	description); the entry of a line goes first. A lock of a tuner that finds the modulation itself has no margin: the SNR
	the carrier needs is then not known. -> the observations."""
	for o in observations:
		o.searched = tuners.searched(tuner)
	if scan is None:
		return observations
	by_key = {}
	for e in scan.entries:
		by_key.setdefault(_key(e.position, e.frequency, e.polarization, e.is_id, e.plp), e)
	for o in observations:
		t = o.transponder
		e = by_key.get(_key(o.position, t.frequency, t.polarization, t.is_id, t.t2mi_plp_id))
		if e is None or not e.locked:
			continue
		if e.tuner is not None:
			o.searched = tuners.searched(e.tuner)
		e.margin = None if o.searched else margin(t, e.snr)
		o.signal = Signal(scan, e)
	known = [e.margin for e in scan.entries if e.locked and e.margin is not None]
	scan.uncalibrated = bool(known) and sum(m < 0 for m in known) > UNCALIBRATED_SHARE * len(known)
	return observations


def factor(observation, config):
	"""How much of its weight a receiver observation keeps for its signal values: 1 without them (or with an unknown
	margin), Config.signal_edge_factor for a lock with less than Config.signal_edge_db margin, 0 for a lock below the
	SNR the carrier needs (no vote: its values are only proposals). Never more than 1."""
	s = getattr(observation, "signal", None)
	m = s.margin if s is not None else None
	if m is None:
		return 1.0
	if m < 0:
		return 0.0
	if m < config.signal_edge_db:
		return min(1.0, config.signal_edge_factor)
	return 1.0


def scan_of(observations):
	"""The Scan of a receiver among its observations, or None."""
	for o in observations:
		s = getattr(o, "signal", None)
		if s is not None:
			return s.scan
	return None


def absence_counts(scan, position, line, config):
	"""Whether a scan that did not lock line (a model.Transponder) on position (as the scan stored it) is evidence that
	the line is not there: only when the scan has usable signal values and locked another transponder on the same
	position, polarisation and LNB band with at least Config.absence_margin_db margin. A scan without signal values is
	not asked (the caller keeps the behaviour of before)."""
	if scan is None or scan.uncalibrated:
		return False
	want = lnb_band(line.frequency)
	for e in scan.entries:
		if not e.locked or e.margin is None or e.margin < config.absence_margin_db:
			continue
		if e.position == position and e.polarization == line.polarization and lnb_band(e.frequency) == want \
				and abs(e.frequency - line.frequency) > 1000:
			return True
	return False


def normalised(margin_db, size):
	"""A margin as a dish of REFERENCE_CM would have it (gain grows with 20 log10 of the diameter); None for an unknown
	size."""
	cm = DISH_CM.get(size)
	if margin_db is None or cm is None:
		return None
	return margin_db - 20 * math.log10(cm / REFERENCE_CM)


# --- the report and the reception file -------------------------------------------------------------------------------

@dataclass
class Summary:
	scans: int = 0  # receiver scans (that count) with signal values
	uncalibrated: list = field(default_factory=list)  # their sources, whose SNR readings do not fit
	edge: int = 0  # locks with less than Config.signal_edge_db margin (weight Config.signal_edge_factor)
	below: list = field(default_factory=list)  # (source, position, line label, margin) of locks below the SNR needed
	unlikely: list = field(default_factory=list)  # (source, position, line label, normalised margin, median of others)


UNLIKELY_DB = 8.0  # a normalised margin this far from the median of the other accounts does not fit the dish size


def summary(clusters, config):
	"""What the signal values did in this run, for the report."""
	from .combine import account
	out = Summary()
	scans = {}
	for c in clusters:
		for o in c.observations:
			s = getattr(o, "signal", None)
			if s is None or not config.groups.get(o.source):
				continue
			scans[o.source] = s.scan
			m = s.margin
			if m is None:
				continue
			if m < 0:
				out.below.append((o.source, c.position, o.transponder.label(), m))
			elif m < config.signal_edge_db:
				out.edge += 1
		known = defaultdict(list)  # account -> normalised margins of this transponder
		for o in c.observations:
			s = getattr(o, "signal", None)
			if s is not None and config.groups.get(o.source):
				n = normalised(s.margin, s.scan.dish(s.entry.position))
				if n is not None:
					known[account(o.source, config)].append((n, o))
		if len(known) >= 3:
			for acc, values in known.items():
				others = [n for a, vs in known.items() if a != acc for n, _ in vs]
				mid = statistics.median(others)
				for n, o in values:
					if abs(n - mid) > UNLIKELY_DB:
						out.unlikely.append((o.source, c.position, o.transponder.label(), round(n, 1), round(mid, 1)))
	out.scans = len(scans)
	out.uncalibrated = sorted(source for source, scan in scans.items() if scan.uncalibrated)
	return out


def reception(clusters, config, generated):
	"""The reception file (satellites-reception.json): per transponder of the output, country and dish band, how many
	receivers tried it, how many locked it and the median margin of the locks, only for cells with receivers of at least
	Config.reception_min_accounts accounts. Nothing per receiver and no dates of receivers: the median is taken over the
	accounts (each account first gives the median of its own receivers). Scans with an unknown dish, without signal
	values or with SNR readings that do not fit are left out."""
	from .combine import account
	scans = {}
	for c in clusters:
		for o in c.observations:
			s = getattr(o, "signal", None)
			if s is not None and config.groups.get(o.source):
				scans[o.source] = (s.scan, o.position, s.entry.position)
	cells = []
	for c in sorted((c for c in clusters if c.included and c.transponder is not None),
			key=lambda c: (c.position, c.transponder.frequency, c.transponder.polarization)):
		t = c.transponder
		per = defaultdict(lambda: defaultdict(list))  # (country, band) -> account -> [(locked, margin)]
		for source, (scan, aligned, stored) in scans.items():
			if scan.uncalibrated or not scan.region or aligned != c.position:
				continue
			dish_band = BAND_OF.get(scan.dish(stored))
			if dish_band is None:
				continue
			for e in scan.entries:
				if e.position != stored or e.polarization != t.polarization or abs(e.frequency - t.frequency) > 2000:
					continue
				if _key(0, e.frequency, 0, e.is_id, e.plp)[2:4] != _key(0, t.frequency, 0, t.is_id, t.t2mi_plp_id)[2:4]:
					continue
				per[(scan.region, dish_band)][account(source, config)].append((e.locked, e.margin if e.locked else None))
				break
		for (country, dish_band), accounts in sorted(per.items()):
			if len(accounts) < config.reception_min_accounts:
				continue
			boxes = sum(len(v) for v in accounts.values())
			locked = sum(1 for v in accounts.values() for lk, _ in v if lk)
			medians = [statistics.median(m for lk, m in v if lk and m is not None) for v in accounts.values()
				if any(lk and m is not None for lk, m in v)]
			cells.append({"position": c.position, "frequency": t.frequency // 1000, "polarization": POL_LETTERS[t.polarization],
				"symbol_rate": t.symbol_rate // 1000, **({"is_id": t.is_id} if t.is_id is not None else {}),
				**({"t2mi_plp_id": t.t2mi_plp_id} if t.t2mi_plp_id is not None else {}),
				"country": country, "dish": dish_band, "accounts": len(accounts), "boxes": boxes, "locked": locked,
				"median_margin_db": round(statistics.median(medians) * 2) / 2 if medians else None})
	return {"format": 1, "generated": generated, "min_accounts": config.reception_min_accounts,
		"scan_max_age_days": config.receiver_max_age_days, "dish_bands": [name for name, _ in DISH_BANDS], "cells": cells}


def reception_markdown(data):
	"""The short satellites-reception.md next to the file."""
	cells = data["cells"]
	lines = ["# Reception per country and dish size", "",
		"Made from the signal values of receiver scans (docs/how-it-works/signal-values.md, \"Signal values\"): per transponder of "
		"satellites.xml, country and dish band, how many receivers tried it, how many locked it, and the median margin "
		"above the SNR its modulation and code rate need. A cell is only published with receivers of at least "
		f"{data['min_accounts']} different accounts; nothing is published per receiver. Scans count for "
		f"{data['scan_max_age_days']} days. The data is in `satellites-reception.json`.", ""]
	if not cells:
		lines.append(f"No cell has receivers of {data['min_accounts']} accounts yet.")
		return "\n".join(lines) + "\n"
	per = defaultdict(lambda: [0, set()])
	for cell in cells:
		key = (cell["country"], cell["dish"])
		per[key][0] += 1
		per[key][1].add((cell["position"], position_label(cell["position"], band(cell["frequency"] * 1000))))
	lines += ["| Country | Dish | Transponders | Positions |", "|---|---|---|---|"]
	for (country, dish_band), (count, positions) in sorted(per.items()):
		shown = ", ".join(name for _, name in sorted(positions))
		lines.append(f"| {country} | {dish_band} | {count} | {shown} |")
	return "\n".join(lines) + "\n"
