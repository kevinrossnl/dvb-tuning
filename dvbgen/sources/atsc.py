"""Sources of atsc.xml: the TV channels per country (curated/atsc/plan.json) and the folder atsc/ of dtv-scan-tables.

atsc.xml has lists of channels to scan, not lists of transmitters: which channels a box receives differs per place, and
the scan finds out. So a country gets one list with every channel television may use there ("United States: all channels,
scan list"), next to the cable channel rasters.

- plan.json: per country the channel numbers of terrestrial television (6 MHz channels, PLAN in this module gives their
  frequencies) with the reference. A country whose band shrank (channels 38-51 in the Americas) has the current one.
- dtv-scan-tables: FILES names the files that are read and their list. A file with a city ("us-CA-San-Jose") is no list of
  its own where the regulator's stations give a list for the state or province (dvbgen/official/stationlists.py): that one has
  its channels and is kept up to date (area_list()). Of another country it is a list when all its channels are in the plan of
  the country; an older file (channels television left years ago) is left out as a whole: its missing channels would be
  missed. In a list of all channels a line outside the plan is left out (channel 37, radio astronomy).

ATSC 3.0 stations are not in atsc.xml: enigma2 has no value for the system, and a tuner for ATSC 1.0 does not lock on
them. The report says so.
"""
import json
import os
import re
import sys

from ..model import ATSC, AtscTransponder, Observation

PLAN_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "curated", "atsc", "plan.json")
FORMAT = 1
CHANNEL_HZ = 6000000
# Lower edge (Hz) of the first channel of every run of channels: (first, last, edge). 47 CFR 73.603; the same raster in
# the Bahamas, Canada, the Dominican Republic, Mexico and South Korea.
PLAN = ((2, 4, 54000000), (5, 6, 76000000), (7, 13, 174000000), (14, 69, 470000000))
SYSTEM_ATSC, SYSTEM_ANNEX_B = 0, 1
MODULATION_8VSB = 6
TOLERANCE_HZ = 1000000

NORTH_AMERICA = "North America"
# file of dtv-scan-tables atsc/ -> (country or None, name of the list; None: every channel of the country)
FILES = {
	"us-ATSC-center-frequencies-8VSB": ("US", None),
	"us-Cable-Standard-center-frequencies-QAM256": (None, f"{NORTH_AMERICA}: cable Standard, scan list (QAM256)"),
	"us-Cable-EIA-542-HRC-center-frequencies-QAM256": (None, f"{NORTH_AMERICA}: cable HRC, scan list (QAM256)"),
	"us-Cable-EIA-542-IRC-center_frequencies-QAM256": (None, f"{NORTH_AMERICA}: cable IRC, scan list (QAM256)"),
	"kr-Cable-8VSB": ("KR", "South Korea: cable, scan list (8VSB)"),
}
CITY = re.compile(r"^(?P<country>us|ca|mx|kr)-(?P<state>[A-Z]{2})-(?P<city>[A-Za-z][A-Za-z-]*)$")
SYSTEMS = {"ATSC": SYSTEM_ATSC, "DVBC/ANNEX_B": SYSTEM_ANNEX_B}
MODULATIONS = {"QAM/AUTO": 0, "QAM/16": 1, "QAM/32": 2, "QAM/64": 3, "QAM/128": 4, "QAM/256": 5, "VSB/8": 6, "VSB/16": 7}
LEFT_OUT = {}  # source name -> {"files": [older files], "lines": [(file, "611 MHz")], "covered": [(file, list)]} of its last read


def centre(channel):
	"""The centre frequency (Hz) of a television channel; ValueError for a number that is none."""
	for first, last, edge in PLAN:
		if first <= channel <= last:
			return edge + (channel - first) * CHANNEL_HZ + CHANNEL_HZ // 2
	raise ValueError(f"no television channel {channel}")


def channel(tp):
	"""The television channel of a line of system ATSC, None for cable and a frequency beside the raster."""
	if tp.system != SYSTEM_ATSC:
		return None
	return next((n for first, last, _ in PLAN for n in range(first, last + 1) if abs(tp.frequency_hz - centre(n)) <= TOLERANCE_HZ), None)


def check(data, what="curated/atsc/plan.json"):
	"""-> {country: [channel, ...]} of a plan file; ValueError when it is not in the format."""
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("countries"), dict):
		raise ValueError(f"{what}: expected {{\"format\": {FORMAT}, \"countries\": {{...}}}}")
	from .. import countries  # reads the plugin's country list: only when atsc.xml is made
	out = {}
	for cc, entry in data["countries"].items():
		if cc not in countries.ALPHA3_OF:
			raise ValueError(f"{what}: {cc!r} is no ISO 3166-1 alpha-2 code")
		if not isinstance(entry, dict) or set(entry) - {"note"} != {"channels", "reference", "url", "checked"}:
			raise ValueError(f"{what}: {cc} needs channels, reference, url and checked (and may have a note)")
		if not str(entry["url"]).startswith("https://") or not str(entry["reference"]).strip():
			raise ValueError(f"{what}: {cc}: a reference with an https url")
		channels = []
		for run in entry["channels"]:
			if not (isinstance(run, list) and len(run) == 2 and all(type(n) is int for n in run) and run[0] <= run[1]):
				raise ValueError(f"{what}: {cc}: channels are [first, last] pairs")
			channels += range(run[0], run[1] + 1)
		if channels != sorted(set(channels)) or not channels:
			raise ValueError(f"{what}: {cc}: channels in order, each once")
		for n in channels:
			centre(n)
		out[cc] = channels
	return out


def read_plan(path=PLAN_FILE):
	with open(path, encoding="utf-8") as f:
		return check(json.load(f), path)


def _scan_list_name(country):
	"""The name of the list with every channel of a country. It keeps the suffix of before: a tuner keeps its choice by name, and an
	ATSC list has no ID and no old names (dvbgen/formats/networkxml.py annotate())."""
	from .. import countries
	return f"{countries.plugin.name(country)}: all channels, scan list"


def _observation(source, country, name, tp, index, url=None, scan_list=True):
	from ..networks import network_key
	return Observation(source=source, position=0, satellite=name, transponder=tp, delivery=ATSC,
		network=network_key(country, name), url=url, index=index, scan_list=scan_list)


def plan_observations(path, name):
	"""Every channel of every country of the plan, 8VSB."""
	out = []
	for country, channels in read_plan(path).items():
		for n in channels:
			out.append(_observation(name, country, _scan_list_name(country),
				AtscTransponder(centre(n), MODULATION_8VSB, 2, SYSTEM_ATSC), len(out)))
	return out


def dtv_transponder(v):
	"""A model.AtscTransponder of a [CHANNEL] block of dtv-scan-tables, None for another system or modulation."""
	system, modulation = SYSTEMS.get(v.get("DELIVERY_SYSTEM", "").upper()), MODULATIONS.get(v.get("MODULATION", "").upper())
	if system is None or modulation is None or not v.get("FREQUENCY", "").isdigit():
		return None
	return AtscTransponder(int(v["FREQUENCY"]), modulation, 2, system)


def list_of(filename):
	"""(country or None, name of the list, whether it is a city) of a file of dtv-scan-tables atsc/, or None when it is not
	read: older versions and duplicates of a file of FILES, and analogue channels (us-NTSC-center-frequencies)."""
	from .. import countries
	if filename in FILES:
		country, name = FILES[filename]
		return country, name or _scan_list_name(country), False
	m = CITY.match(filename)
	if not m:
		return None
	country = m.group("country").upper()
	return country, f"{countries.plugin.name(country)}: {m.group('city').replace('-', ' ')} ({m.group('state')})", True


def area_list(filename):
	"""The name of the list of the state or province of a file with a city, None for another file or an area without a list."""
	from ..official import stationlists  # uses this module
	m = CITY.match(filename)
	lists = stationlists.COUNTRIES.get(m.group("country").upper()) if m else None
	return lists.name_of(m.group("state")) if lists and m.group("state") in lists.areas else None


def in_plan(tp, channels):
	return any(abs(tp.frequency_hz - centre(n)) <= TOLERANCE_HZ for n in channels)


def dtv_observations(path, name):
	"""path: the dtv-scan-tables checkout (or its atsc directory; no such folder: nothing)."""
	from .dtv_scan_tables import _sections
	directory = os.path.join(path, "atsc") if os.path.isdir(os.path.join(path, "atsc")) else path
	plan = read_plan()
	out, left = [], {"files": [], "lines": [], "covered": []}
	for filename in sorted(os.listdir(directory)):
		found = list_of(filename)
		if not found or not os.path.isfile(os.path.join(directory, filename)):
			continue
		country, title, city = found
		with open(os.path.join(directory, filename), encoding="utf-8", errors="replace") as f:
			text = re.sub(r"(?m)^\s*#.*$", "", f.read())  # a commented-out block is no line of the list
		tps = [tp for tp in map(dtv_transponder, _sections(text)) if tp is not None]
		outside = [tp for tp in tps if tp.system == SYSTEM_ATSC and country in plan and not in_plan(tp, plan[country])]
		if city and outside:
			left["files"].append(filename)
			continue
		if city and area_list(filename):
			left["covered"].append((filename, area_list(filename)))
			continue
		left["lines"] += [(filename, tp.label()) for tp in outside]
		out += [_observation(name, country, title, tp, len(out) + i, scan_list=not city,
			url=f"https://github.com/tvheadend/dtv-scan-tables/blob/tvheadend/atsc/{filename}")
			for i, tp in enumerate(tp for tp in tps if tp not in outside)]
	LEFT_OUT[name] = left
	if left["files"]:
		print(f"{path}: older atsc lists left out: {', '.join(left['files'])}", file=sys.stderr)
	return out


def _per_state(channels):
	"""The text of {(network key of a state, Hz)}: "Ohio 6, 31; Utah 5"."""
	from ..official import usstates
	states, by = usstates.keys(), {}
	for network, hz in sorted(channels):
		by.setdefault(usstates.STATES[states[network]], []).append(str(channel(AtscTransponder(hz, MODULATION_8VSB))))
	return "; ".join(f"{state} {', '.join(found)}" for state, found in sorted(by.items()))


def markdown(nets, unsettled=None, atsc3=()):
	"""The part of the report that atsc.xml has next to the section of network_report.lists. unsettled: {country: [why its
	lists per state or province lose no line in this run]} (dvbgen/official/stationlists.py); atsc3: the channels left out of
	the lists per state, {(network key, Hz)} (dvbgen/official/usstates.py)."""
	cable = [n.name for n in nets if any(tp.system == SYSTEM_ANNEX_B for tp in n.transponders)]
	lines = ["### ATSC: what the lists are", "",
		"Channels to scan, no transmitters: a country's list has every channel television may use there "
		"(curated/atsc/plan.json, with the reference per country), so it confirms nothing. "
		"The lists per state of the US and per province of Canada have the channels with a licensed station (docs/how-it-works/atsc.md). "
		f"Cable (QAM-B, system Annex B): {len(cable)} lists" + (f" ({'; '.join(cable)})" if cable else "") + ".",
		"ATSC 3.0 stations are left out: enigma2 knows only ATSC (8VSB) and QAM-B. A "
		"channel of the list can carry an ATSC 3.0 station; a scan then finds nothing there.", ""]
	if unsettled:
		from ..official import stationlists  # uses this module
		for country, why in sorted(unsettled.items()):
			lists = stationlists.of(country)
			lines.append(f"- Lists per {lists.part} of {lists.short}: no line left in this run, because {'; '.join(why)}.")
		lines.append("")
	if atsc3:
		lines += [f"- United States: channels with only ATSC 3.0 stations, not in the lists per state: {_per_state(atsc3)}.", ""]
	for name, left in sorted(LEFT_OUT.items()):
		if left["files"]:
			lines.append(f"- {name}: lists of a city with channels television no longer uses, left out: {', '.join(left['files'])}.")
		if left["covered"]:
			lines.append(f"- {name}: cities that are in the list of their state or province, no list of their own: "
				+ ", ".join(f"{file} ({area})" for file, area in left["covered"]) + ".")
		if left["lines"]:
			lines.append(f"- {name}: channels outside the plan of the country, left out: "
				+ ", ".join(f"{label} ({file})" for file, label in left["lines"]) + ".")
	return lines + [""]
