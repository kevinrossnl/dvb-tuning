"""Maintainers' corrections: curated/satellites/corrections.json, curated/cables/corrections.json and
curated/terrestrial/corrections.json (docs/how-it-works/sources-and-weights.md, "Maintainers' corrections"). One correction per entry, each
with the reason and the evidence (a link or where it was seen), so a reader of the output can check it.

How they count (tests/generator/test_corrections.py):
- "add": the line as it should be (a missing transponder, or a line with wrong values). It is a vote of the source
  SOURCE with the fixed weight WEIGHT, more than all other sources together, so it wins every field of the transponder
  it joins and confirms the line on its own, also on a position the position gate would hold back. A line of several
  sources with the other polarization stays next to it (both can exist): a "remove" takes a wrong one out. It is a source like any other in the provenance ("sources", "fields") and
  the report ("Sources disagree" shows what it overruled).
- "remove": every line of the output on that position or network that matches the fields given (frequency within
  1 MHz, the other given fields equal) is left out ("removed by the maintainers' corrections: <reason>"). Like any line
  that leaves, it stays in the file for REMOVE_AFTER_DAYS days (the retention) and then goes.
A correction never changes the name of a position or network (that is curated/<type>/names.json).

Format (format 1, schemas/corrections.schema.json):
	{"about": "...", "format": 1, "corrections": [
		{"action": "add", "position": 192, "transponder": {"frequency": 11229000, "symbol_rate": 22000000, "polarization": 1,
			"fec_inner": 2, "system": 1, "modulation": 2}, "reason": "...", "evidence": "https://..."},
		{"action": "remove", "network": "DE-example", "transponder": {"frequency": 306000}, "reason": "...", "evidence": "..."}]}
Satellite entries have "position" (tenths of a degree, east positive, as satellites.xml), cable and terrestrial
entries "network" (the network key, dvbgen/networks.py) and optionally "name" (only used for a network no other source
has). Optional for all: "date" (YYYY-MM-DD, when it was added).
"""
import re
from dataclasses import fields

from . import deliveries
from .line_text import short_line
from .model import ATSC, CABLE, OPTIONAL, SATELLITE, TERRESTRIAL, AtscTransponder, CableTransponder, Observation, TerrestrialTransponder, Transponder

SOURCE = "maintainers' corrections"
KIND = "corrections"  # the source type (combine.Config.kinds)
# More than all other sources together in the vote on a value: receivers 3, LyngSat 1.5, HansSettings 1.5,
# KingOfSat 1, the text from the signal 1.5: together 8.5.
WEIGHT = 10.0
FORMAT = 1
ACTIONS = ("add", "remove")
REQUIRED = ("action", "transponder", "reason", "evidence")
OPTIONAL_KEYS = ("name", "date")
MAKE = {SATELLITE: Transponder, CABLE: CableTransponder, TERRESTRIAL: TerrestrialTransponder, ATSC: AtscTransponder}
WHERE = {d.key: "network" if d.networks else "position" for d in deliveries.DELIVERIES}
FREQUENCY = deliveries.values("frequency_field")
TOLERANCE = {d.key: 1000000 // d.frequency_unit for d in deliveries.DELIVERIES}  # 1 MHz in the unit of the file (kHz, kHz, Hz)
# what a "remove" needs at least
REMOVE_NEEDS = {SATELLITE: ("frequency", "polarization"), CABLE: ("frequency",), TERRESTRIAL: ("centre_frequency",),
	ATSC: ("frequency_hz",)}
KEY = re.compile(r"^[A-Z]{2}-[a-z0-9]+$")


def _fields(delivery):
	return [f.name for f in fields(MAKE[delivery])]


def _needed(delivery):
	"""The fields an "add" needs: the fields of the transponder without a default (satellite: all but the optional)."""
	if delivery == SATELLITE:
		return [f for f in _fields(SATELLITE) if f not in OPTIONAL]
	from dataclasses import MISSING
	return [f.name for f in fields(MAKE[delivery]) if f.default is MISSING]


def check(data, delivery, what="corrections.json"):
	"""The entries of a corrections file, checked; ValueError with the entry number when one is wrong."""
	if delivery not in MAKE:
		raise ValueError(f"no corrections for {delivery}")
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("corrections"), list):
		raise ValueError(f"{what}: expected {{\"format\": {FORMAT}, \"corrections\": [...]}}")
	where, known = WHERE[delivery], set(_fields(delivery))
	allowed = set(REQUIRED) | {where} | set(OPTIONAL_KEYS)
	out = []
	for n, e in enumerate(data["corrections"], 1):
		def bad(text):
			return ValueError(f"{what}: correction {n}: {text}")
		if not isinstance(e, dict):
			raise bad("must be an object")
		missing = [k for k in REQUIRED + (where,) if k not in e]
		if missing:
			raise bad(f"missing {', '.join(missing)}")
		if set(e) - allowed:
			raise bad(f"unknown fields {', '.join(sorted(set(e) - allowed))}")
		if e["action"] not in ACTIONS:
			raise bad(f"action must be one of {', '.join(ACTIONS)}")
		for k in ("reason", "evidence"):
			if not isinstance(e[k], str) or not e[k].strip():
				raise bad(f"{k} must say why (a text)")
		if delivery == SATELLITE and type(e[where]) is not int:
			raise bad("position must be a whole number (tenths of a degree, east positive)")
		if delivery != SATELLITE and (not isinstance(e[where], str) or not (KEY.match(e[where]) or e[where].startswith("XX-"))):
			raise bad("network must be a network key (<ISO country>-<letters and digits>)")
		for k in OPTIONAL_KEYS:
			if k in e and (not isinstance(e[k], str) or not e[k].strip()):
				raise bad(f"{k} must be a text")
		t = e["transponder"]
		if not isinstance(t, dict) or set(t) - known or any(type(v) is not int for v in t.values()):
			raise bad(f"transponder: whole numbers for the fields {', '.join(sorted(known))} only")
		needs = _needed(delivery) if e["action"] == "add" else REMOVE_NEEDS[delivery]
		if [k for k in needs if k not in t]:
			raise bad(f"transponder of an {e['action']} needs {', '.join(needs)}")
		out.append(dict(e))
	return out


def load(data, delivery, what="corrections.json"):
	"""(observations of SOURCE for the "add" entries, the checked entries for combine.Config.corrections). Every entry
	gets "delivery", "where" (its position or network) and "index" (the index of its observation); combine adds
	"effect" (what it did in this run)."""
	obs, entries = [], []
	for n, e in enumerate(check(data, delivery, what)):
		e.update(delivery=delivery, where=e[WHERE[delivery]], index=n)
		if e["action"] == "add":
			obs.append(Observation(SOURCE, e["where"] if delivery == SATELLITE else 0, e.get("name", ""),
				MAKE[delivery](**e["transponder"]), index=n, delivery=delivery, network=None if delivery == SATELLITE else e["where"]))
		entries.append(e)
	return obs, entries


def matches(removal, delivery, where, transponder, same):
	"""Whether a line (delivery, where, transponder) is one a removal means: the same position or network, the frequency
	within 1 MHz, the other given fields equal (same(field, a, b): the tolerance of the vote, e.g. for the symbol rate)."""
	if removal["action"] != "remove" or removal["delivery"] != delivery or removal["where"] != where:
		return False
	for k, v in removal["transponder"].items():
		if k == FREQUENCY[delivery]:
			if abs(getattr(transponder, k) - v) > TOLERANCE[delivery]:
				return False
		elif not same(k, getattr(transponder, k), v):
			return False
	return True


def describe(delivery, t):
	"""A transponder of a correction (all or some fields) for the report."""
	parts = [f"{k} {v}" for k, v in t.items()]
	if delivery == SATELLITE and {"frequency", "polarization"} <= set(t):
		if set(_needed(SATELLITE)) <= set(t):
			return short_line(Transponder(**t)) + "".join(f" {k} {v}" for k, v in t.items() if k in OPTIONAL)
	return ", ".join(parts)
