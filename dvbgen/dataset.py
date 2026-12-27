"""The published lists of one run as plain records, for the exports that read the results branch: the JSON lists of the
website (dvbgen/tuning_site.py), the searchable data set (dvbgen/search_data.py) and the quality report per source
(dvbgen/source_quality.py).

	data = dataset.load(RESULTS_DIR)     a copy of the results branch (or out/ after scripts/results/layout.py)

Only what is published is read: formats/enigma2/ (a list frozen above the limit of the receivers as its parts put
together, dvbgen/parts.py), provenance/ and metadata/*-changes-full.json. Values are names a person can
read ("3/4", "8PSK", "DVB-S2"), frequencies in Hz and symbol rates in symbols per second for every delivery system, a
value enigma2 finds out itself is None. Receiver scans are only a number, "receiver scans (n)", as on the website;
services are not in it.
"""
import json
import os
from collections import defaultdict
from dataclasses import dataclass, field

from . import layout, parts, provenance
from .checks import degrees
from .countries import NO_COUNTRY, plugin as _countries
from .formats import dvbv5, networkxml, satxml
from .gate import real_tenths
from .model import ATSC, CABLE, DELIVERY_SYSTEMS, FEC, FOLDERS, MODULATIONS, POL_LETTERS, SATELLITE, SYSTEMS, TERRESTRIAL, band
from .sources import atsc

LICENCE = "GPL-2.0-or-later"
_SAT_FEC = {v: k for k, v in FEC.items()}
_SAT_SYSTEM = {v: k for k, v in SYSTEMS.items()}
_SAT_MODULATION = {v: k for k, v in MODULATIONS.items()}
_CABLE_SYSTEM = {0: "DVB-C", 1: "DVB-C annex C"}
_CABLE_MODULATION = {1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256"}
_T_SYSTEM = {0: "DVB-T", 1: "DVB-T2"}  # -1, enigma2's "DVB-T or T2": None
_ATSC_SYSTEM = {0: "ATSC", 1: "DVB-C annex B"}
UHF_FIRST, UHF_LAST = 21, 69


def _name(names, value):
	"""The name of an enum value; None for auto, none given and an unknown value."""
	text = str(names.get(value, "auto")).replace("QAM/", "QAM")
	return None if text.lower().endswith("auto") else text


def uhf_channel(hz, bandwidth_hz):
	"""The UHF channel (21-69) of a centre frequency in the 8 MHz raster of Europe, Africa, most of Asia and New Zealand
	(474 MHz is channel 21), offsets up to 0.5 MHz included; None outside it or with another bandwidth. VHF channels
	and the rasters of 6 and 7 MHz are numbered differently per country and are not given."""
	if bandwidth_hz != 8000000:
		return None
	n = round((hz - 306000000) / 8000000)
	return n if UHF_FIRST <= n <= UHF_LAST and abs(hz - 306000000 - n * 8000000) <= 500000 else None


def satellite_values(t):
	return {"frequency": t.frequency * 1000, "polarization": POL_LETTERS[t.polarization], "symbol_rate": t.symbol_rate,
		"system": _name(_SAT_SYSTEM, t.system), "modulation": _name(_SAT_MODULATION, t.modulation),
		"fec": _name(_SAT_FEC, t.fec_inner), "band": band(t.frequency), "is_id": t.is_id, "pls_mode": t.pls_mode,
		"pls_code": t.pls_code, "t2mi_plp_id": t.t2mi_plp_id, "t2mi_pid": t.t2mi_pid}


def cable_values(t):
	return {"frequency": t.frequency * 1000, "symbol_rate": t.symbol_rate, "system": _name(_CABLE_SYSTEM, t.system),
		"modulation": _name(_CABLE_MODULATION, t.modulation), "fec": _name(dvbv5.CABLE_FEC_NAMES, t.fec_inner)}


def terrestrial_values(t):
	bandwidth = dvbv5.TERRESTRIAL_BANDWIDTH.get(t.bandwidth)
	return {"frequency": t.centre_frequency, "channel": uhf_channel(t.centre_frequency, bandwidth), "bandwidth": bandwidth,
		"system": _name(_T_SYSTEM, t.system), "modulation": _name(dvbv5.T_MODULATION_NAMES, t.constellation),
		"fec": _name(dvbv5.T_FEC_NAMES, t.code_rate_hp), "guard_interval": _name(dvbv5.T_GUARD_NAMES, t.guard_interval),
		"transmission_mode": _name(dvbv5.T_MODE_NAMES, t.transmission_mode), "plp_id": t.plp_id or None}


def atsc_values(t):
	from .networks import VALUE_NAMES
	names = VALUE_NAMES[ATSC]
	return {"frequency": t.frequency_hz, "channel": atsc.channel(t), "system": _name(_ATSC_SYSTEM, t.system),
		"modulation": _name(names["modulation"], t.modulation)}


VALUES = {SATELLITE: satellite_values, CABLE: cable_values, TERRESTRIAL: terrestrial_values, ATSC: atsc_values}


@dataclass
class Line:
	label: str  # as in the provenance and the changes: "10744 H", "346 MHz 6900 kS/s", "482 MHz"
	values: dict
	sources: list = field(default_factory=list)
	disputed: list = field(default_factory=list)  # fields the sources disagree on
	kept_days: int = None  # no source lists it any more; kept for now (docs/how-it-works/retention.md)
	text: str = ""  # the label and every value, as in the provenance and the reports: "10744 H 22000 DVB-S QPSK 5/6"
	votes: dict = field(default_factory=dict)  # {disputed field: [{"value", "weight", "sources"}]}, the winner first


@dataclass
class Place:
	"""One entry of a list: a satellite of satellites.xml, a cable provider or a terrestrial region."""
	delivery: str
	key: object  # the position as in satellites.xml, or the network key
	name: str
	group: str  # the file of the JSON lists: the orbital position ("19.2e") or the country ("nl", "xx": none)
	country: str = None
	degrees_east: float = None  # the real orbital position, west negative
	lines: list = field(default_factory=list)
	changed: dict = field(default_factory=dict)  # {source: {"date"[, "or_earlier"]}}: when it last changed there (dvbgen/list_ages.py)
	sites: dict = field(default_factory=dict)  # {network key: name} of the places a country or area list is made of


@dataclass
class Dataset:
	generated: str  # "2026-12-22 00:37 UTC"
	places: dict  # delivery -> list of Place, in the order of the list
	changes: dict  # delivery -> the newest changes file
	not_listed: list = field(default_factory=list)  # metadata/not-listed.json: {"kind", "code", "name", "line", "why", "sources"}
	regions: dict = field(default_factory=dict)  # {ID: name} of the providers and regions of now


# Sources that read the same thing (--joint in scripts/results/compare.sh): the text in the signal, from the maintainers or a box
JOINT = {"sat-si": "signal-text", "receiver-si": "signal-text"}


def independent(sources):
	"""How many sources of a line (as grouped() names them) do not rest on each other. All receiver scans count as one."""
	return len({JOINT.get(s, "receiver scans" if s.startswith("receiver scans") else s) for s in sources})


def country_name(code):
	return "No country (generic lists)" if code == NO_COUNTRY else _countries.COUNTRIES.get(code, code)


# Every file the exports read or write goes through these two. The folders come from the command line; the names below
# them are fixed, or a position, a country code or the name of a source file of the results branch.

def read_file(path):
	with open(path, "rb") as f:  # NOSONAR - folder from the caller, names fixed or checked (see above)
		return f.read()


def write_file(path, content):
	"""Write text (UTF-8) or bytes, and the folder when it is not there. -> the bytes."""
	raw = content.encode("utf-8") if isinstance(content, str) else content
	os.makedirs(os.path.dirname(path), exist_ok=True)  # NOSONAR - folder from the caller, names fixed or checked (see above)
	with open(path, "wb") as f:  # NOSONAR - folder from the caller, names fixed or checked (see above)
		f.write(raw)
	return raw


def load_json(path, default=None):
	try:
		return json.loads(read_file(path))
	except (OSError, ValueError):
		return default


def published_text(results, kind):
	"""The current list of a type ("satellites", ...) as bytes, None when the run did not write it."""
	data = parts.current_list(results, kind)
	if data is None:
		path = layout.find(results, kind + ".xml")
		if os.path.exists(path):
			data = read_file(path)
	return data


class _Matcher:
	"""The provenance entries of the lines, by place and label. Several lines of one place can have the same label (two
	lines on one frequency that differ in the modulation); the file does not say which entry is whose, so when their
	entries differ each of them gets the sources and the disputed fields of all."""

	def __init__(self, entries, key):
		self.by = defaultdict(list)
		for e in entries:
			self.by[(e.get(key), e.get("transponder"))].append(e)

	def line(self, where, label, values, text=""):
		from .site import grouped
		entries = self.by.get((where, label), [])
		mine = [e for e in entries if e.get("line") == text] or entries
		votes = {f: [{**v, "sources": grouped(v["sources"])} for v in found] for e in mine for f, found in (e.get("votes") or {}).items()}
		kept = [e.get("kept_days") for e in entries]
		return Line(label, values, grouped({s for e in entries for s in e.get("sources") or []}),
			sorted({f for e in entries for f in e.get("disputed") or []}),
			max(kept) if kept and all(kept) else None, text, votes)


def load(results):
	places, changed = {}, {}
	for delivery in DELIVERY_SYSTEMS:
		kind = FOLDERS[delivery]
		text = published_text(results, kind)
		entries = provenance.of_results(results, FOLDERS[delivery])
		places[delivery] = []
		if text is not None and delivery == SATELLITE:
			match, changed_at = _Matcher(entries, "position"), {e.get("position"): e["changed"] for e in entries if e.get("changed")}
			for s in satxml.parse(text.decode("utf-8", "replace")):
				if not s.transponders:
					continue
				real = real_tenths(s.position, s.transponders[0].frequency)
				places[delivery].append(Place(delivery, s.position, s.name, degrees(real).lower(), degrees_east=real / 10,
					lines=[match.line(s.position, t.label(), satellite_values(t), provenance.line_text(SATELLITE, t)) for t in s.transponders],
					changed=changed_at.get(s.position, {})))
		elif text is not None:
			match = _Matcher(entries, "network")
			key_of, changed_at = {}, {e.get("network"): e.get("changed") or {} for e in entries}
			sites = defaultdict(dict)
			for e in entries:
				key_of.setdefault(e.get("name"), e.get("network"))
				sites[e.get("network")].update((s["network"], s["name"]) for s in e.get("sites") or [])
			for n in networkxml.parser(delivery)(text):
				key = key_of.get(n.name) or n.key
				country = key.split("-", 1)[0]
				places[delivery].append(Place(delivery, key, n.name, country.lower(), country,
					lines=[match.line(key, t.label(), VALUES[delivery](t), provenance.line_text(delivery, t)) for t in n.transponders],
					changed=changed_at.get(key, {}), sites=sites.get(key, {})))
		data = load_json(layout.find(results, f"{kind}-changes-full.json"))
		if isinstance(data, dict):
			changed[delivery] = data
	stamps = [str(c.get("checked") or c.get("generated") or "") for c in changed.values()]
	left = load_json(layout.find(results, "not-listed.json"))
	regions = {r["id"]: r["name"] for d in DELIVERY_SYSTEMS
		for r in (load_json(layout.find(results, f"{FOLDERS[d]}-regions.json"), {}) or {}).get("regions") or []}
	return Dataset(max(stamps, default=""), places, changed, left.get("lines") or [] if isinstance(left, dict) else [], regions)
