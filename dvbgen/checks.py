"""Checks of the output before it is published, next to the enigma2 reading check (dvbgen/formats/enigma2.py, which already
refuses a position listed twice, a satellite without a name or position and transponders enigma2 would drop) and the
position check against ITU, CelesTrak and the operators (information only). These checks look at the file itself:

- error: a satellite without transponders (enigma2 shows it in every satellite list, but a scan finds nothing);
- warning: two different satellite names on the same real position (the band step of satellites.xml undone: the C
  band of a position is listed one step further out, the Ka band two steps; names are compared without the position
  and band in front), for example after a source renamed a satellite and the previous name was kept on another band;
- warning: the position at the start of a name ("19.2E Astra ...") is not the position of the entry.

An error stops the publication (scripts/satellites/check_output.py exits 1); warnings are listed in the report and shown in the
workflow, but publish.

cables.xml and terrestrial.xml (check_networks, scripts/cables-terrestrial/check_output.py):

- error: a line whose frequency is outside FREQUENCY_LIMITS (cable 47-999 MHz, terrestrial 47-862 MHz; dvbgen/model.py), a value no
  tuner can receive (such as the 6.18 MHz and 1645 MHz lines that came from a unit error in a source). The limits are
  the outer edges of the television bands, not the bands of one country: VHF band I (DTMB in China), the mid and super
  bands of DVB-T on a cable network and the 6 MHz channels of other band plans are real lines and stay.
"""
import re
from collections import defaultdict
from dataclasses import dataclass

from . import deliveries, model
from .markdown_text import escape as esc
from .model import ATSC, CABLE, TERRESTRIAL, main_band, within, without_band_step

LABEL = re.compile(r"^\s*(\d{1,3}(?:\.\d)?)\s?([EW])\b\s*")
BAND = re.compile(r"^(C|Ku|Ka)-band\s+", re.I)
FREQUENCY_LIMITS = {d: model.FREQUENCY_LIMITS[d] for d in (CABLE, TERRESTRIAL, ATSC)}  # kHz, of the lines of check_networks()


@dataclass
class Finding:
	level: str  # "error" or "warning"
	position: int
	text: str
	check: str = ""  # what was checked, in a few words, for the page of the position or country (page_rows())
	place: str = ""  # the position or network, as every page names it
	code: str = ""  # the code of that page


def degrees(tenths):
	return f"{abs(tenths) / 10:.1f}{'W' if tenths < 0 else 'E'}"


def position_label(position, band_name):
	"""0.8W Ku (-8): the real position, the band and the position enigma2 knows; the name of a position in every report
	(report_pages.position_name() gives the same for a frequency)."""
	return f"{degrees(without_band_step(position, band_name))} {band_name} ({position})"


def split_name(name):
	"""'19.2E Ku-band Astra 1KR' -> (192, 'Ku', 'Astra 1KR'); parts that are absent are None."""
	label, b = None, None
	m = LABEL.match(name or "")
	rest = name or ""
	if m:
		label = round(float(m.group(1)) * 10) * (-1 if m.group(2) == "W" else 1)
		rest = rest[m.end():]
	bm = BAND.match(rest)
	if bm:
		b = {"c": "C", "ku": "Ku", "ka": "Ka"}[bm.group(1).lower()]
		rest = rest[bm.end():]
	return label, b, rest.strip()


def band_of(sat):
	"""The band in the name of a satellite, else the band most of its transponders are in."""
	return split_name(sat.name)[1] or main_band(sat.transponders)


def real_position(sat):
	"""Tenths of a degree (west negative) with the band step undone (band_of())."""
	return without_band_step(sat.position, band_of(sat))


def check(satellites):
	"""-> list of Finding, errors first, then by position."""
	findings = []
	by_real = defaultdict(list)
	for sat in satellites:
		real = real_position(sat)
		label, _, name = split_name(sat.name)
		where = {"place": position_label(sat.position, band_of(sat)), "code": degrees(real).lower()}
		if not sat.transponders:
			findings.append(Finding("error", sat.position, f"{where['place']} {name}: no transponders",
				"a satellite without transponders", **where))
		by_real[real].append(sat)
		if label is not None and label != real:
			findings.append(Finding("warning", sat.position, f"{where['place']}: the name says {degrees(label)}, the entry is at "
				f"{degrees(real)} ({sat.name})", "the position in the name is not that of the entry", **where))
	for real, sats in sorted(by_real.items()):
		names = {split_name(s.name)[2].lower() for s in sats}
		if len(names) > 1:
			places = [position_label(s.position, band_of(s)) for s in sats]
			listed = "; ".join(f"{split_name(s.name)[2]} at {place}" for s, place in zip(sats, places))
			findings.append(Finding("warning", sats[0].position, f"{degrees(real)}: {len(names)} different satellite names: {listed}",
				"different satellite names on one position", ", ".join(places), degrees(real).lower()))
	findings.sort(key=lambda f: (f.level != "error", f.position))
	return findings


def in_band(delivery, frequency):
	"""True when a cable or terrestrial frequency (kHz) is within FREQUENCY_LIMITS."""
	return within(frequency, FREQUENCY_LIMITS[delivery])


def limits_text(delivery):
	low, high = FREQUENCY_LIMITS[delivery]
	return f"{low // 1000}-{high // 1000} MHz"


def mhz(frequency):
	"""kHz as MHz without trailing zeros: 6180 -> '6.18 MHz'."""
	return f"{frequency / 1000:.3f}".rstrip("0").rstrip(".") + " MHz"


def check_networks(networks, delivery):
	"""cables.xml or terrestrial.xml (lists of model.Network) -> list of Finding: an error for every line outside
	FREQUENCY_LIMITS."""
	findings = []
	for net in networks:
		for tp in net.transponders:
			if not in_band(delivery, tp.frequency):
				findings.append(Finding("error", 0, f"{net.name}: {mhz(tp.frequency)} is outside {limits_text(delivery)}, "
					"no tuner receives it (a unit error in a source?)", "outside the television bands",
					f"{net.name} ({net.key})", net.key.split("-", 1)[0].lower()))
	return findings


def add_pages(kind, findings):
	"""The findings of a list (kind: its folder) in "Check these lines" of the page of their position or country. One
	without a page (a line the reader skipped) is only in the output check."""
	from . import report_pages
	unit = deliveries.by_folder(kind).unit.capitalize()
	for f in findings:
		if f.code:
			report_pages.add(kind, f.code, "check", (unit, *PAGE_COLUMNS),
				[(f.place, "-", f"{f.level}: {f.check}", f.text)])


PAGE_COLUMNS = ("Line", "Check", "Why")  # of "Check these lines", after the position or network
NETWORK_INTRO = {CABLE: "Errors stop the publication: a line outside {limits}.",
	TERRESTRIAL: "Errors stop the publication: a line outside {limits} (VHF band I to UHF band V).",
	ATSC: "Errors stop the publication: a line outside {limits} (channel 2 to the last cable channel)."}


def markdown(findings, file=None, delivery=None):
	"""Section of the report. file and delivery: the section of cables.xml or terrestrial.xml (check_networks)."""
	errors = [f for f in findings if f.level == "error"]
	warnings = [f for f in findings if f.level == "warning"]
	if file:
		lines = [f"## Output check: {file} ({len(findings)})", "", NETWORK_INTRO[delivery].format(limits=limits_text(delivery)), ""]
	else:
		lines = [f"## Output check ({len(findings)})", "",
			"Errors stop the publication; warnings are published. Positions are also checked against enigma2's reader "
			"(a position listed twice) and, for information, against ITU, CelesTrak and the operators.", ""]
	if not findings:
		return lines + ["None.", ""]
	rows = [f"| {f.level} | {esc(f.text)} |" for f in errors + warnings]
	table = ["| Level | Finding |", "|---|---|"] + rows
	if len(rows) > 10:
		return lines + ["<details>", f"<summary>Show the {len(rows)} rows</summary>", ""] + table + ["", "</details>", ""]
	return lines + table + [""]
