"""The cable/terrestrial feed: the satellite feed format (dvbgen/feed.py) with a network per line instead of an
orbital position. dvbgen/official/feeds.py writes one per source of dvbgen/official/registry.py; the generator reads
them with read() (feeds.read_folder, used by run_network_feeds in dvbgen/__main__.py and by dvbgen/official/vote.py).

	{"format": "dvb-tuning-network-feed", "version": 1, "source": "cz-ctu", "generated": "2026-12-14", "weight_hint": 2.0,
	 "schema_version": 2, "source_fetched": "2026-12-14T03:21:07Z", "delivery": "terrestrial",
	 "attribution": "Source: ČTÚ (Český telekomunikační úřad)", "terms": "...",
	 "observations": [
	  {"delivery": "terrestrial", "network": "CZ-praha", "name": "Praha", "centre_frequency": 514000000, ...},
	  ...]}

Header: as the satellite feeds, plus "delivery" ("cable", "terrestrial" or "atsc", the same for every line), "attribution" and
"terms" of the source. schema_version 2 is the agreement of these feeds: version 1 plus delivery cable/terrestrial
lines as below; the satellite feed reader (dvbgen/feed.py) does not take them. schema_version 3 (what is written now)
is version 2 plus the optional "area" of a line; feeds of version 2 are still read.

One line per transponder, sorted (network, frequency, PLP), one object per line from line 3 on:
- "delivery": as the header; "network": the key of dvbgen/networks.py network_key ("<ISO country>-<compact name>",
  what CableRules/TerrestrialRules group by); "name": the name of the provider or region as the source writes it (what
  enigma2 would show);
- the transponder with the attributes of cables.xml / terrestrial.xml (CableTransponder and TerrestrialTransponder of
  dvbgen/model.py, enums of enigma2's lib/dvb/frontendparms.h): cable frequency (kHz) and symbol_rate (symbols/s)
  always, terrestrial centre_frequency (Hz) always; every other attribute only when the source states it (otherwise
  enigma2's default, auto);
- optional "tsid" and "nid" (transport stream and network ID, 0..65535) where the source publishes them;
- optional "area" (schema_version 3): the administrative area of the site as the source gives it (Swedish county,
  German Bundesland, Dutch province), text of 1 to 100 characters; dvbgen/regions.py groups the sites by it.
- optional "status", "note" and the fields that no list uses yet (schema_version 4, dvbgen/status.py; 5 for the status "planned"): a line the source
  gives that is not for the lists (a stopped transmitter, a test licence, another broadcaster's multiplex). A feed without
  such a line is written as version 3, one without a planned line as version 4 at most, so a reader of before takes it. loads() and read() return only the normal lines unless statuses asks for more.
Header, optional (schema_version 6): "changed", {network key: "2026-11-03" or "2019-04"}, the day the content of that network last changed
at the source, by the date of its document (dvbgen/official/dated.py). Never the day it was read; a network without a day is not in it.
No URLs and no other text of the source.
"""
import json
import re
from dataclasses import dataclass, field, fields

from .. import deliveries
from .. import status as line_status
from .common import ATSC, CABLE, TERRESTRIAL

FORMAT = "dvb-tuning-network-feed"
VERSION = 1
SCHEMA_VERSION = 3
STATUS_VERSION = 4  # with a line that has a field of dvbgen/status.py
PLANNED_VERSION = 5  # with a line that has a status of status.NEWER: a reader of version 4 refuses it in its own version, not in a newer one
CHANGED_VERSION = 6  # with "changed" in the header
READ_VERSIONS = (2, 3, STATUS_VERSION, PLANNED_VERSION, CHANGED_VERSION)  # version 2: without "area"
DELIVERIES = (CABLE, TERRESTRIAL, ATSC)
KEY = re.compile(r"^[A-Z]{2}-[a-z0-9]{1,40}$")
MAX_LINES = 50000
NAME_MAX = 100
HEADER = ("format", "version", "source", "generated", "weight_hint", "schema_version", "source_fetched", "delivery",
	"attribution", "terms", "changed")
DAY = re.compile(r"\d{4}-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?")


class FeedError(ValueError):
	pass


def transponder_class(delivery):
	from ..model import AtscTransponder, CableTransponder, TerrestrialTransponder
	return deliveries.pick(delivery, {CABLE: CableTransponder, TERRESTRIAL: TerrestrialTransponder, ATSC: AtscTransponder})


def attributes(delivery):
	"""(required, optional) attribute names of a transponder of this delivery system, in the order of the model."""
	from dataclasses import MISSING
	fs = fields(transponder_class(delivery))
	return [f.name for f in fs if f.default is MISSING], [f.name for f in fs if f.default is not MISSING]


def defaults(delivery):
	return {f.name: f.default for f in fields(transponder_class(delivery)) if f.name in attributes(delivery)[1]}


@dataclass
class Line:
	"""One transponder of a source: network key, the name the source gives the network, the transponder values the
	source states (others are enigma2's default), and the IDs where the source has them."""
	delivery: str
	network: str
	name: str
	values: dict
	tsid: int = None
	nid: int = None
	extra: dict = field(default_factory=dict)  # parser notes, never written
	area: str = None  # the administrative area of the site, where the source gives it (schema_version 3)
	status: str = None  # dvbgen/status.py (None: normal), with note and more (schema_version 4)
	note: str = None
	more: dict = field(default_factory=dict)

	@property
	def frequency(self):
		"""kHz (cable frequency, terrestrial centre_frequency / 1000)."""
		kind = deliveries.get(self.delivery)
		return self.values[kind.frequency_field] * kind.frequency_unit // 1000

	def transponder(self):
		"""The public model's transponder (CableTransponder or TerrestrialTransponder)."""
		return transponder_class(self.delivery)(**self.values)

	def key(self):
		return (self.network, self.frequency, self.values.get("plp_id", 0))


def make_line(delivery, country, name, values, tsid=None, nid=None, area=None):
	"""A line with the network key of the public generator (network_key(country, name)); area: the administrative
	area of the site where the source gives it."""
	from ..networks import network_key
	return Line(delivery, network_key(country, name), clean_name(name), dict(values), tsid, nid,
		area=clean_name(area) or None if area else None)


def clean_name(text):
	text = "".join(ch for ch in str(text) if ch >= " " and ch != "\x7f")
	return re.sub(r"\s+", " ", text).strip()[:NAME_MAX]


def record(line):
	required, optional = attributes(line.delivery)
	r = {"delivery": line.delivery, "network": line.network, "name": line.name}
	for k in required + optional:
		if k in line.values:
			r[k] = line.values[k]
	if line.tsid is not None:
		r["tsid"] = line.tsid
	if line.nid is not None:
		r["nid"] = line.nid
	if line.area:
		r["area"] = line.area
	return line_status.write(r, line.status, line.note, line.more)


def unique(lines):
	"""The lines sorted, a line that is the same as an earlier one (same network, values and IDs; another site of the
	same region on the same channel) once."""
	seen, out = set(), []
	for line in sorted(lines, key=lambda l: (l.key(), json.dumps(record(l), sort_keys=True))):
		text = json.dumps(record(line), ensure_ascii=False)
		if text not in seen:
			seen.add(text)
			out.append(line)
	return out


def dumps(lines, source, delivery, generated, source_fetched=None, weight_hint=1.0, attribution=None, terms=None, changed=None):
	"""The feed text: header first, one line per transponder, sorted; a line that is the same as an earlier one of the
	same network is written once."""
	version = CHANGED_VERSION if changed else PLANNED_VERSION if any(line.status in line_status.NEWER for line in lines) else \
		STATUS_VERSION if any(set(record(line)) & set(line_status.FIELDS) for line in lines) else SCHEMA_VERSION
	head = {"format": FORMAT, "version": VERSION, "source": source, "generated": generated, "weight_hint": weight_hint,
		"schema_version": version}
	if source_fetched:
		head["source_fetched"] = source_fetched
	head["delivery"] = delivery
	if attribution:
		head["attribution"] = attribution
	if terms:
		head["terms"] = terms
	if changed:
		head["changed"] = dict(sorted(changed.items()))
	rows = []
	for line in unique(lines):
		if line.delivery != delivery:
			raise FeedError(f"a {line.delivery} line in a {delivery} feed")
		rows.append(json.dumps(record(line), ensure_ascii=False))
	out = json.dumps(head, ensure_ascii=False)[:-1] + ',\n "observations": [\n'
	out += ",\n".join("  " + r for r in rows)
	return out + ("\n" if rows else "") + " ]}\n"


def write(path, lines, source, delivery, generated, **kw):
	text = dumps(lines, source, delivery, generated, **kw)
	loads(text)  # never write what the reader refuses
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		f.write(text)
	return text


def _int(r, key, n, low, high):
	v = r[key]
	if not isinstance(v, int) or isinstance(v, bool) or v < low or v > high:
		raise FeedError(f"line {n}: {key} {v!r} is not a valid whole number")
	return v


# Ranges of the values (enigma2 enums of frontendparms.h; wider than used, never negative except system -1).
RANGES = {"frequency": (40000, 1100000), "symbol_rate": (1000000, 8000000), "centre_frequency": (40000000, 1100000000),
	"frequency_hz": (40000000, 1100000000), 	"system": (-1, 15), "plp_id": (0, 255)}


def _check_changed(changed):
	if not isinstance(changed, dict):
		raise FeedError("changed must be an object")
	for key, day in changed.items():
		if not KEY.match(key) or not isinstance(day, str) or not DAY.fullmatch(day):
			raise FeedError(f"changed: {str(key)[:60]!r}: {str(day)[:20]!r} is not a network key with a day")


def loads(text, statuses=line_status.LISTS):
	"""-> (header dict, [Line]); FeedError on anything unexpected (the guard reads the previous feeds from the sources
	branch with this, so nothing in it is trusted), also in the lines that are not returned. statuses: which lines
	(dvbgen/status.py): the normal ones, None for every line."""
	from ..networks import current_name
	try:
		data = json.loads(text)
	except ValueError as e:
		raise FeedError(f"not valid JSON: {e}") from None
	if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("version") != VERSION:
		raise FeedError(f'not a feed (format "{FORMAT}", version {VERSION})')
	version = data.get("schema_version")
	newer = isinstance(version, int) and version > max(READ_VERSIONS)  # its unknown fields are ignored (dvbgen/status.py)
	if isinstance(version, bool) or (version not in READ_VERSIONS and not newer):
		raise FeedError(f"schema_version {version!r}, not one of {', '.join(map(str, READ_VERSIONS))}")
	delivery = data.get("delivery")
	if delivery not in DELIVERIES:
		raise FeedError(f"delivery {delivery!r} is not one of {', '.join(DELIVERIES)}")
	unknown = set(data) - set(HEADER) - {"observations"}
	if unknown and not newer:
		raise FeedError(f"unknown header keys {', '.join(sorted(unknown))}")
	if "changed" in data and version >= CHANGED_VERSION:
		_check_changed(data["changed"])
	items = data.get("observations")
	if not isinstance(items, list) or len(items) > MAX_LINES:
		raise FeedError(f"observations must be a list of at most {MAX_LINES}")
	required, optional = attributes(delivery)
	allowed = {"delivery", "network", "name", "tsid", "nid"} | set(required) | set(optional) | ({"area"} if version >= 3 else set()) \
		| (set(line_status.FIELDS) if version >= STATUS_VERSION else set())
	out = []
	for n, r in enumerate(items, 1):
		if not isinstance(r, dict):
			raise FeedError(f"line {n} is not an object")
		extra = set(r) - allowed
		if extra and not newer:
			raise FeedError(f"line {n}: unknown {', '.join(sorted(extra))}")
		wrong = line_status.problem(r, newer) if version >= STATUS_VERSION else None
		if not wrong and version == STATUS_VERSION and r.get("status") in line_status.NEWER:
			wrong = f"status {r['status']!r} needs schema_version {PLANNED_VERSION}"
		if wrong:
			raise FeedError(f"line {n}: {wrong}")
		missing = [k for k in ["delivery", "network", "name"] + required if k not in r]
		if missing:
			raise FeedError(f"line {n}: missing {', '.join(missing)}")
		if r["delivery"] != delivery:
			raise FeedError(f"line {n}: delivery {r['delivery']!r} in a {delivery} feed")
		if not isinstance(r["network"], str) or not KEY.match(r["network"]):
			raise FeedError(f"line {n}: network {str(r['network'])[:60]!r} is not a network key")
		if not isinstance(r["name"], str) or not r["name"] or len(r["name"]) > NAME_MAX:
			raise FeedError(f"line {n}: name must be text of 1 to {NAME_MAX} characters")
		values = {}
		for k in required + optional:
			if k in r:
				low, high = RANGES.get(k, (0, 63))
				values[k] = _int(r, k, n, low, high)
		tsid = _int(r, "tsid", n, 0, 0xFFFF) if "tsid" in r else None
		nid = _int(r, "nid", n, 0, 0xFFFF) if "nid" in r else None
		area = None
		if "area" in r:
			if not isinstance(r["area"], str) or not clean_name(r["area"]) or len(r["area"]) > NAME_MAX:
				raise FeedError(f"line {n}: area must be text of 1 to {NAME_MAX} characters")
			area = clean_name(r["area"])
		line = Line(delivery, r["network"], clean_name(r["name"]) if delivery == ATSC else current_name(clean_name(r["name"])), values, tsid, nid, area=area)
		line.transponder()  # the public model takes the values
		line.status, line.note, line.more = line_status.fields_of(r)
		if line_status.wanted(line.status, statuses):
			out.append(line)
	return {k: v for k, v in data.items() if k != "observations"}, out


def read(path, statuses=line_status.LISTS):
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		return loads(f.read(), statuses)


def counts(lines):
	"""{"transponders": n, "networks": n} of the lines of a feed."""
	return {"transponders": len(lines), "networks": len({l.network for l in lines})}
