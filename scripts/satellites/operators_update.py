#!/usr/bin/env python3
"""Proposals for curated/satellites/operators.json from the CelesTrak data of the position check (the weekly satellites-operators workflow).

Usage: satellites/operators_update.py --celestrak FILE [--index FILE] [--operators curated/satellites/operators.json]
	[--ignore curated/satellites/operators-ignore.json] [--state FILE] [--new-state FILE] [--tv FILE_OR_FOLDER]... [--fleet FILE]
	[--fleets FOLDER] [--sec FILE] [--itu FILE] [--body FILE] [--today YYYY-MM-DD]

Compares every satellite of curated/satellites/operators.json with the CelesTrak GP data of the active geosynchronous objects (the
copy of the position check in the cache branch, scripts/satellites/positions_sources_cached.py: no download of its own) and
rewrites curated/satellites/operators.json with the proposals. It never sets "checked" (that date means: compared by hand) and keeps
the schema of the file. A satellite is linked to an object by its name and its "aliases" (the other names of the same
satellite, as CelesTrak, the ITU or a fleet page write them), normalised: "Astra 1KR" = "ASTRA 1KR", "Intelsat 10-02" =
"INTELSAT 10-02"; every part of an object name split at / ( ) & counts, so the object "GALAXY 33 (G-33)" is both
"GALAXY33" and "G33".

- out of service: no object of that name stays in place (eccentricity and drift of satellites.positions.GEO_LIMITS) ->
  marked uncertain. A satellite that was already uncertain is removed only when it was missing in an earlier run at
  least REMOVE_AFTER_DAYS before (two weekly runs in a row). That state is the file --state / --new-state
  (operators/missing.json in the cache branch): {"missing": {"<operator>|<satellite>": "<first run it was missing>"}}.
- probably renamed: a satellite that would be out of service (or already uncertain and missing) while an active
  geostationary object of the same operator (object_prefixes) that no listed satellite names is within TOLERANCE degree
  of its position -> one proposal: the object name added to its "aliases" (no out of service, no new object for the
  pair). A satellite that CelesTrak renamed (Astra 3C -> "ASTRA 5B") so keeps its place in the list.
- moved: the object is more than TOLERANCE degree from the listed position -> the new position, rounded to 0.1 degree.
  Within TOLERANCE nothing changes (the daily swing of a satellite).
- inclined orbit: inclination above INCLINED degree -> "inclination" (degrees, 0.01) and "inclination_date" (the date
  of the elements) are set, for information only: never a reason for uncertain (the longitude of a satellite in an
  inclined orbit holds; operators often let a satellite drift north-south on purpose, inclined-orbit operation, to save
  fuel). Updated only when the inclination changed by more than INCLINATION_STEP degree, removed when it is INCLINED
  degree or less.
- new: an active geostationary object (dvbgen.positions.is_geostationary) whose name starts with an object_prefix of an
  operator and that no listed satellite names, anywhere in the world (no region). Only when one of our sources knows TV
  transponders at or near its position (within TV_TOLERANCE degree, band step of satellites.xml undone) it is added to
  that operator as uncertain, with the CelesTrak name and the measured position. Without known TV it is only listed in
  the pull request ("No TV known at this position") and not added; once a source shows TV there, a later run proposes
  it. The TV positions come from --tv: satellites.xml files (the last satellites.xml of the results branch and the
  per-source files of its sources/ folder) and feeds (inputs/feeds/*.json), files or folders; nothing is downloaded.
  Without readable TV data no object is added (all are listed as not checked).

Every satellite that a proposal marks uncertain gets an "uncertain_reason" (a short English text, required with
"uncertain": true): "possibly out of service: missing from CelesTrak's active objects (<date of the run>)" or "possibly
out of service: not in place at CelesTrak (...)", and for a new object "added from CelesTrak (<elements date>); not yet
compared with the operator's fleet page" (with a readable fleet page the "not yet compared" part is what the page
says). "Probably renamed" sets no reason. A reason that is already set and still
holds is never overwritten: a missing satellite whose reason mentions that it is missing or out of service (or not in
place), and any reason of a satellite that is in place (the script cannot judge "not yet compared with the fleet page"
or a remark of the maintainers). A reason that
no longer holds (or an uncertain satellite without one) is replaced, and that is a proposal of its own ("Reason
changed").

The fleet pages count too (--fleet with the page text that scripts/satellites/check_operators.py read, for fleet_access "script"
the visible text of a headless browser; for a page without names or that cannot be read, the maintainers' fleet list
in --fleets): an uncertain satellite that is on its operator's page (name or alias, same normalisation) and whose
CelesTrak object stays in place within TOLERANCE of the listed position (whatever its inclination) is proposed as
confirmed (section "Confirmed": "uncertain" and "uncertain_reason" removed). On the page while something else holds,
the reason becomes more precise: "on the fleet page at 19.6E, listed at 19.2E (<date>)", "on the fleet page (<date>); CelesTrak measures ...". Not on a
page that shows names: "not on the operator's fleet page (<date>)" (never a removal for that alone). A page without
names: "fleet page shows no satellite names (<date>)". A reason of the form "added from CelesTrak (<date>)" keeps that
first part. A reason that says the same apart from dates and numbers is not rewritten. A satellite in "keep" (below) keeps
its reason (set by hand). "checked" is never set: that
stays a comparison of the whole list by hand (docs/maintainers/).

curated/satellites/operators-ignore.json holds the exceptions, so the same proposal does not come back every week: "keep" (listed satellites that other sources show in service: never marked uncertain or removed for missing at
CelesTrak) and "objects" (CelesTrak objects that are never proposed as new: no TV for enigma2 although TV of another
satellite is known at the position, such as a Ka-band broadband satellite, or a satellite out of service that CelesTrak
still lists as active). Every entry has a "name" and a "reason" (why), optionally a "note" (date and context).

--fleet is the JSON of scripts/satellites/check_operators.py (the fleet pages; their access is only reported, their text is used
for the reasons and confirmations above). For the operators whose page is blocked by a bot protection or by robots.txt
(fleet_access cloudflare, waf or robots) the maintainers' fleet lists (--fleets, default inputs/fleets/, format
dvb-tuning-fleet-list of docs/sources/satellites.md) take the place of the page, and so do the fleet lists that scripts/satellites/sec_fleets.py reads
from the reports at the SEC (fleet_access sec): names compared both ways, positions more than TOLERANCE
apart, the date "fetched" (older than FLEET_LIST_MAX_AGE_DAYS, for sec FLEET_LIST_MAX_AGE_DAYS_SEC: outdated); a name
only in the fleet list is proposed only
when an active CelesTrak object or an ITU filing (--itu, the workbook of the position check) has that name, else listed
as "without a known object". Only reported, never applied. --sec is the --status JSON of scripts/satellites/sec_fleets.py (shown
in the pull request). --body gets the pull request description.
Prints "changed" or "unchanged" as the last line; exit 0 either way (exit 2: the CelesTrak data is missing).
"""
import html
import json
import os
import re
import sys
import unicodedata
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from dvbgen import positions as p  # noqa: E402

TOLERANCE = p.OBJECT_TOLERANCE  # 0.3 degree
TV_TOLERANCE = 0.5  # degrees: TV transponders within this distance of a new object count as TV at its position
INCLINED = 1.0  # degrees: above this the inclination is recorded ("inclination"), for information only
INCLINATION_STEP = 0.1  # degrees: "inclination" is updated only when CelesTrak differs from it by more than this
REMOVE_AFTER_DAYS = 6  # an uncertain satellite missing in a run at least this many days earlier is proposed for removal
# Words in an uncertain_reason that show which situation it describes (lower case): a reason with one of them still
# holds for that situation and is not overwritten.
REASON_WORDS = {"missing": ("missing", "out of service", "not in place", "not among celestrak's active objects")}
# Words that CelesTrak writes differently.
WORD_ALIASES = {"VANTAGE": "V", "IS": "INTELSAT"}


def _ascii_upper(text):
	return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()


def words(text):
	"""Upper case ASCII words (letters and digits) of a text, with the words that CelesTrak writes differently replaced."""
	return [WORD_ALIASES.get(w, w) for w in re.split(r"[^A-Z0-9]+", _ascii_upper(text)) if w]


def name_parts(text):
	"""The word lists of a satellite or object name: every part split at / ( ) &. "Al Yah 1 (Yahsat 1A)" ->
	[("AL", "YAH", "1"), ("YAHSAT", "1A")]."""
	return [tuple(w) for part in re.split(r"[/()&]", text) for w in [words(part)] if w]


def names(text):
	"""The normalised names of a satellite or object: every part split at / ( ) &, upper case ASCII, letters and
	digits only. "Telstar 12 Vantage" -> {"TELSTAR12V"}, "HELLAS-SAT 4 & SGS-1" -> {"HELLASSAT4", "SGS1"}."""
	return {"".join(part) for part in name_parts(text)}


def read_objects(path):
	"""[{name, norad, epoch, longitude, inclination, in_place, geostationary}] of all objects in a CelesTrak GP JSON
	file; the longitude at the epoch of the elements."""
	with open(path, encoding="utf-8") as file:
		data = json.load(file)
	if not isinstance(data, list):
		raise ValueError("not a list of GP elements")
	out = []
	for gp in data:
		try:
			limits = p.GEO_LIMITS
			in_place = (float(gp["ECCENTRICITY"]) <= limits["eccentricity"]
				and abs(p.drift_per_day(gp)) <= limits["drift"])
			out.append({"name": gp.get("OBJECT_NAME", ""), "norad": gp.get("NORAD_CAT_ID"),
				"epoch": str(gp["EPOCH"])[:10], "longitude": round(p.sublongitude(gp), 2),
				"inclination": round(float(gp["INCLINATION"]), 2), "in_place": in_place,
				"geostationary": p.is_geostationary(gp)})
		except (KeyError, TypeError, ValueError):
			continue
	return out


def tv_positions(paths):
	"""{tenths of a degree (real position, band step undone): {source}} of the TV transponders in satellites.xml files
	(*.xml) and feeds (*.json); paths are files or folders. None when no file could be read."""
	from dvbgen import feed
	from dvbgen.formats import satxml
	from dvbgen.gate import real_tenths
	files = []
	for path in map(str, paths or []):
		if os.path.isdir(path):
			files += sorted(os.path.join(path, f) for f in os.listdir(path) if f.endswith((".xml", ".json")))
		elif os.path.isfile(path):
			files.append(path)
	out = {}
	found = False
	for path in files:
		source = os.path.splitext(os.path.basename(path))[0]
		try:
			if path.endswith(".xml"):
				items = [(s.position, t.frequency) for s in satxml.read(path) for t in s.transponders]
			else:
				items = [(o.position, o.transponder.frequency) for o in feed.read(path)]
		except (OSError, ValueError, KeyError, TypeError):
			continue
		found = True
		for position, frequency in items:
			out.setdefault(real_tenths(position, frequency), set()).add(source)
	return out if found else None


def tv_near(tv, longitude):
	"""(nearest position in degrees, its sorted sources) of the TV transponders within TV_TOLERANCE of a longitude, or
	None."""
	near = [t for t in tv or {} if p.difference(t / 10.0, longitude) <= TV_TOLERANCE + 1e-9]
	if not near:
		return None
	best = min(near, key=lambda t: (p.difference(t / 10.0, longitude), t))
	return best / 10.0, sorted(tv[best])


def inclination_change(sat, obj):
	"""Sets "inclination" and "inclination_date" of a satellite from its CelesTrak object (information only): set when
	above INCLINED, updated when it changed by more than INCLINATION_STEP, removed at INCLINED or less. -> None or
	{change: set | updated | removed, old_inclination, inclination}."""
	old = sat.get("inclination")
	new = obj["inclination"]
	if new > INCLINED:
		if old is not None and abs(new - old) <= INCLINATION_STEP + 1e-9:
			return None
		sat["inclination"] = round(new, 2)
		sat["inclination_date"] = obj["epoch"]
		return {"change": "set" if old is None else "updated", "old_inclination": old, "inclination": round(new, 2)}
	if old is None:
		return None
	sat.pop("inclination", None)
	sat.pop("inclination_date", None)
	return {"change": "removed", "old_inclination": old, "inclination": new}



def missing_reason(obj, today):
	"""The uncertain_reason of a satellite without an object in place: missing from the active objects, or an object of
	its name that drifts or is in an eccentric orbit."""
	if not obj:
		return f"possibly out of service: missing from CelesTrak's active objects ({today.isoformat()})"
	return (f"possibly out of service: not in place at CelesTrak, drifting or in an eccentric orbit ({obj['name']}, "
		f"elements {obj['epoch']})")


def new_reason(obj, fleet_part=None):
	"""The uncertain_reason of a new object added from CelesTrak (its inclination is no reason: see "inclination").
	fleet_part: what the operator's fleet page says about it (fleet_outcome()), else "not yet compared"."""
	return f"added from CelesTrak ({obj['epoch']}); {fleet_part or NOT_COMPARED}"


NOT_COMPARED = "not yet compared with the operator's fleet page"
ADDED = re.compile(r"^added from CelesTrak \([^)]*\)")


def moved_reason(obj, listed):
	"""The CelesTrak part of a reason for a satellite whose object is more than TOLERANCE from the listed position."""
	return f"CelesTrak measures {label(obj['longitude'])}, listed at {label(listed)} (CelesTrak {obj['epoch']})"


def same_kind(old, new):
	"""True when two reasons say the same apart from dates and numbers (the weekly run does not rewrite a reason only
	because the date of the fleet page or the inclination changed a little)."""
	strip = lambda text: re.sub(r"\d+(?:[.,]\d+)?", "#", (text or "").strip().lower())
	return bool(old) and strip(old) == strip(new)


def reason_holds(reason, situation):
	"""True when an uncertain_reason describes the situation ("missing") already."""
	text = (reason or "").lower()
	return any(word in text for word in REASON_WORDS[situation])


def key(op, sat):
	return f"{op['name']}|{sat['name']}"


def sat_names(sat):
	"""The normalised names of a listed satellite: its name and its aliases."""
	out = set(names(sat["name"]))
	for alias in sat.get("aliases") or []:
		out |= names(alias)
	return out


def ignore_entries(entries):
	"""The entries of a list of curated/satellites/operators-ignore.json: [{name, reason, note}]."""
	return [{"name": e["name"], "reason": e["reason"], "note": e.get("note") or ""} for e in entries or []]


def _ignored(entries):
	return {n for e in ignore_entries(entries) for n in names(e["name"])}


def _reasons(entries):
	return {n: e["reason"] for e in ignore_entries(entries) for n in names(e["name"])}


# --- the operator's fleet page and the maintainers' fleet lists (what they say about a satellite) -------------------

TOKEN = re.compile(r"[A-Za-z0-9]+")
# A position right after a name on a fleet page: "Astra 1KR 19.2°E", "Badr-8: 26.0 East" (the degree sign is gone in
# page_text()). Only directly after the name, so the position of the next satellite is never taken.
PAGE_POSITION = re.compile(r"^[\s:,()\-]{0,4}(?:at\s+|@\s*)?(\d{1,3}(?:\.\d{1,2})?)\s*(?:deg\w*\s*)?(E|W|East|West)\b",
	re.IGNORECASE)


def page_text(text):
	"""The visible text and the scripts of a page, without tags, in ASCII."""
	text = html.unescape(re.sub(r"<[^>]+>", " ", text))
	return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def page_tokens(text):
	"""[(word as on the page, normalised word, separator before it, start, end)] of page_text()."""
	out = []
	last = 0
	for m in TOKEN.finditer(text):
		word = m.group(0)
		out.append((word, WORD_ALIASES.get(word.upper(), word.upper()), text[last:m.start()], m.start(), m.end()))
		last = m.end()
	return out


class Page:
	"""The text of a fleet page (page_text()), to look up satellites by their names (same normalisation as the
	proposals) and the position written right after a name."""

	def __init__(self, text):
		self.text = page_text(text or "")
		self.tokens = page_tokens(self.text)
		self.at = {}
		for i, token in enumerate(self.tokens):
			self.at.setdefault(token[1], []).append(i)

	def find(self, sat):
		"""(seen, position): is the satellite (name or alias) on the page, and the position (degrees, east positive)
		written right after one of its names, or None."""
		seen, position = False, None
		for other in [sat["name"]] + list(sat.get("aliases") or []):
			for part in name_parts(other):
				for i in self.at.get(part[0], []):
					if tuple(t[1] for t in self.tokens[i:i + len(part)]) != part:
						continue
					seen = True
					end = self.tokens[i + len(part) - 1][4]
					m = PAGE_POSITION.match(self.text[end:end + 40])
					if m and position is None and float(m.group(1)) <= 180:
						position = float(m.group(1)) * (-1 if m.group(2)[0].upper() == "W" else 1)
		return seen, position


def fleet_evidence(operators, fleet=None, fleet_lists=None, today=None):
	"""{operator name: evidence} of what the fleet pages say: the text of a page that scripts/satellites/check_operators.py read
	(--fleet; for fleet_access "script" the text of the headless browser) and, for a page that shows no names or could
	not be read (blocked, built by scripts), the maintainers' fleet list in inputs/fleets/. evidence: {kind: "page" |
	"list", source, date, has_names, page | names}. An operator without a readable page or list has none."""
	today = today or date.today()
	rows = {r.get("name"): r for r in (fleet or {}).get("operators", [])}
	day = (fleet or {}).get("date") or today.isoformat()
	out = {}
	for op in operators:
		row = rows.get(op["name"]) or {}
		page = None
		if row.get("text") is not None:
			page = {"kind": "page", "source": op["fleet_url"], "date": day, "page": Page(row["text"]),
				"has_names": bool((row.get("names") or {}).get("page_has_names"))}
		listed = (fleet_lists or {}).get(op["name"])
		if listed and (not page or not page["has_names"]):
			sats = [s for s in listed.get("satellites", []) if isinstance(s, dict) and isinstance(s.get("name"), str)]
			by_name = {}
			for s in sats:
				for n in names(s["name"]):
					by_name.setdefault(n, _number(s.get("position")))
			out[op["name"]] = {"kind": "list", "source": listed.get("file"), "date": str(listed.get("fetched")),
				"has_names": bool(sats), "names": by_name}
		elif page:
			out[op["name"]] = page
	return out


def on_fleet(evidence, sat):
	"""(seen, position) of a satellite in its operator's evidence (fleet_evidence())."""
	if evidence["kind"] == "page":
		return evidence["page"].find(sat)
	hits = [n for n in sorted(sat_names(sat)) if n in evidence["names"]]
	return bool(hits), next((evidence["names"][n] for n in hits if evidence["names"][n] is not None), None)


def fleet_part(evidence, sat):
	"""(text, position agrees) of what the evidence says about a satellite, for its uncertain_reason:
	"on the fleet page (date)", "on the fleet page at 19.6E, listed at 19.2E (date)", "not on the operator's fleet page
	(date)" or "fleet page shows no satellite names (date)"; a fleet list adds "fleet list, " before its date."""
	when = ("fleet list, " if evidence["kind"] == "list" else "") + evidence["date"]
	if not evidence["has_names"]:
		return f"fleet page shows no satellite names ({when})", False
	seen, position = on_fleet(evidence, sat)
	if not seen:
		return f"not on the operator's fleet page ({when})", False
	if position is not None and p.difference(position, sat["position"]) > TOLERANCE + 1e-9:
		return f"on the fleet page at {label(position)}, listed at {label(sat['position'])} ({when})", False
	return f"on the fleet page ({when})", True


def propose(operators, objects, state=None, today=None, ignore=None, tv=None, fleet=None):
	"""(new operators, proposals, new state). operators: the "operators" list of curated/satellites/operators.json (not changed).
	proposals: {kind: [row]} with kind in renamed, out_of_service, remove, moved, inclined, new, reason, confirmed,
	no_tv, waiting, kept (reason: the uncertain_reason of a satellite that was uncertain already no longer holds and is
	replaced; confirmed: an uncertain satellite on its operator's fleet page whose CelesTrak object is in place within
	TOLERANCE of the listed position: uncertain and uncertain_reason removed; inclined: "inclination" set, updated or removed, for
	information only).
	ignore: the contents of curated/satellites/operators-ignore.json. tv: tv_positions() (None: not available, no object is added).
	fleet: fleet_evidence() (None: the fleet pages are not used for the reasons)."""
	today = today or date.today()
	keep = _ignored((ignore or {}).get("keep"))
	keep_reasons = _reasons((ignore or {}).get("keep"))
	skip = _ignored((ignore or {}).get("objects"))
	previous = dict((state or {}).get("missing", {}))
	by_name = {}
	for obj in objects:
		for n in names(obj["name"]):
			by_name.setdefault(n, []).append(obj)
	proposals = {k: [] for k in ("renamed", "out_of_service", "remove", "moved", "inclined", "new", "reason",
		"confirmed", "no_tv", "waiting", "kept")}

	def check_reason(sat, row, situation, reason):
		"""An uncertain satellite: keep its reason when it still holds, else propose the new one."""
		old = sat.get("uncertain_reason")
		if situation and reason_holds(old, situation):
			return None
		if not situation and old:
			return None
		sat["uncertain_reason"] = reason
		proposals["reason"].append(dict(row, old_reason=old, reason=reason))
		return proposals["reason"][-1]

	def check_fleet(op, original, sat, row, celestrak, confirmable, fresh, reason_row):
		"""What the operator's fleet page (or fleet list) says about an uncertain satellite: confirmed (with an object
		in place, within TOLERANCE: uncertain and uncertain_reason removed) or a more precise reason ("on the fleet
		page at 19.6E, listed at 19.2E (date)", "not on the operator's fleet page (date)", ...). fresh: the
		row of a proposal of this run that set the reason; reason_row: the "Reason changed" row of this run."""
		evidence = (fleet or {}).get(op["name"])
		if not evidence or not sat.get("uncertain"):
			return
		part, agrees = fleet_part(evidence, sat)
		if agrees and confirmable and not celestrak:
			proposals["confirmed"].append(dict(row, old_reason=original.get("uncertain_reason"),
				source=evidence["source"], kind=evidence["kind"], date=evidence["date"]))
			sat.pop("uncertain", None)
			sat.pop("uncertain_reason", None)
			return
		current = sat.get("uncertain_reason") or ""
		added = ADDED.match(original.get("uncertain_reason") or "")
		reason = "; ".join(x for x in (added.group(0) if added else None, part, celestrak) if x)
		if fresh is not None:
			fresh["reason"] = reason
			sat["uncertain_reason"] = reason
		elif reason_row is not None:
			reason_row["reason"] = reason
			sat["uncertain_reason"] = reason
		elif not same_kind(current, reason):
			sat["uncertain_reason"] = reason
			proposals["reason"].append(dict(row, old_reason=current or None, reason=reason))

	missing = {}
	matched = set()
	found_of = {}
	for op in operators:
		for sat in op["satellites"]:
			found = [o for n in sorted(sat_names(sat)) for o in by_name.get(n, [])]
			found = list({id(o): o for o in found}.values())
			found_of[id(sat)] = found
			matched.update(id(o) for o in found)
	# Probably renamed: a satellite without an object in place and an unnamed object of the same operator at its
	# position (within TOLERANCE) are one satellite under another name.
	renamed = {}
	for op in operators:
		for sat in op["satellites"]:
			if any(o["in_place"] for o in found_of[id(sat)]) or sat_names(sat) & keep:
				continue
			candidates = [o for o in objects if id(o) not in matched and o["geostationary"]
				and not names(o["name"]) & skip and p.operator_of(o["name"], operators) == op["name"]
				and p.difference(o["longitude"], sat["position"]) <= TOLERANCE + 1e-9]
			if candidates:
				obj = min(candidates, key=lambda o: (p.difference(o["longitude"], sat["position"]), o["name"]))
				renamed[id(sat)] = obj
				matched.add(id(obj))
	result = []
	for op in operators:
		new_op = dict(op, satellites=[])
		for original in op["satellites"]:
			sat = dict(original)
			found = found_of[id(original)]
			placed = sorted((o for o in found if o["in_place"]),
				key=lambda o: p.difference(o["longitude"], sat["position"]))
			row = {"operator": op["name"], "name": sat["name"], "position": sat["position"],
				"uncertain": bool(sat.get("uncertain"))}
			celestrak, confirmable, fresh, reason_row = None, False, None, None
			skip_fleet = id(original) in renamed
			if id(original) in renamed:
				obj = renamed[id(original)]
				sat["aliases"] = list(sat.get("aliases") or []) + [obj["name"]]
				proposals["renamed"].append(dict(row, object=obj, alias=obj["name"]))
			elif not placed and sat_names(sat) & keep:
				reason = next((keep_reasons[n] for n in sorted(sat_names(sat) & keep) if keep_reasons.get(n)), "")
				proposals["kept"].append(dict(row, object=found[0] if found else None, reason=reason))
				skip_fleet = True  # set by hand: the reason stays, whatever the fleet page shows
			elif not placed:
				k = key(op, sat)
				missing[k] = previous.get(k, today.isoformat())
				seen = date.fromisoformat(missing[k])
				row["object"] = found[0] if found else None
				reason = missing_reason(row["object"], today)
				celestrak = reason
				if not sat.get("uncertain"):
					sat["uncertain"] = True
					sat["uncertain_reason"] = reason
					proposals["out_of_service"].append(dict(row, reason=reason))
					fresh = proposals["out_of_service"][-1]
				elif (today - seen).days >= REMOVE_AFTER_DAYS:
					proposals["remove"].append(dict(row, since=missing[k]))
					continue
				else:
					reason_row = check_reason(sat, row, "missing", reason)
					proposals["waiting"].append(dict(row, since=missing[k],
						remove_from=(seen + timedelta(days=REMOVE_AFTER_DAYS)).isoformat()))
			else:
				obj = placed[0]
				row["object"] = obj
				change = inclination_change(sat, obj)
				if change:
					proposals["inclined"].append(dict(row, **change))
				confirmable = True
				if p.difference(obj["longitude"], sat["position"]) > TOLERANCE + 1e-9:
					celestrak, confirmable = moved_reason(obj, sat["position"]), False
					sat["position"] = round(obj["longitude"], 1)
					proposals["moved"].append(dict(row, new_position=sat["position"]))
				if sat.get("uncertain") and not (fleet or {}).get(op["name"]):
					# In place: the script cannot judge the reason; only a missing one is filled in.
					reason_row = check_reason(sat, row, None, "position not confirmed by the fleet page or a second source")
			if not skip_fleet:
				check_fleet(op, original, sat, row, celestrak, confirmable, fresh, reason_row)
			new_op["satellites"].append(sat)
		result.append(new_op)
	for obj in sorted(objects, key=lambda o: o["longitude"]):
		if id(obj) in matched or not obj["geostationary"] or names(obj["name"]) & skip:
			continue
		op_name = p.operator_of(obj["name"], operators)
		if not op_name:
			continue
		target = next(o for o in result if o["name"] == op_name)
		if any(s["name"] == obj["name"] for s in target["satellites"]):
			continue
		position = round(obj["longitude"], 1)
		row = {"operator": op_name, "name": obj["name"], "position": position, "object": obj}
		known = tv_near(tv, obj["longitude"])
		if not known:
			proposals["no_tv"].append(dict(row, tv_checked=tv is not None))
			continue
		evidence = (fleet or {}).get(op_name)
		reason = new_reason(obj, fleet_part(evidence, {"name": obj["name"], "position": position})[0] if evidence else None)
		added = {"name": obj["name"], "position": position, "uncertain": True, "uncertain_reason": reason}
		inclination_change(added, obj)
		target["satellites"].append(added)
		proposals["new"].append(dict(row, tv_position=known[0], tv_sources=known[1], reason=reason))
	return result, proposals, {"missing": dict(sorted(missing.items()))}


def changed(proposals):
	return any(proposals[k] for k in ("renamed", "out_of_service", "remove", "moved", "inclined", "new", "reason",
		"confirmed"))


def label(degrees):
	return p.degrees_label(degrees)


def _obj(obj):
	if not obj:
		return "-"
	return f"{obj['name']} (NORAD {obj['norad']}, elements {obj['epoch']})"


FLEET_LIST_MAX_AGE_DAYS = 30  # a fleet list of the maintainers older than this is reported as outdated
FLEET_LIST_MAX_AGE_DAYS_SEC = 120  # a fleet list from the reports at the SEC (quarterly): outdated after this
# fleet_access of the pages whose fleet list (inputs/fleets/) is compared: read by hand (cloudflare, waf, robots) or
# from the reports at the SEC (sec, scripts/satellites/sec_fleets.py)
BLOCKED_ACCESS = ("cloudflare", "waf", "robots", "sec")
ITU_POSITION_SUFFIX = re.compile(r"[-\s]*\d+(?:\.\d+)?\s*[EW]$")  # "ARABSAT 5A-30.5E" -> "ARABSAT 5A"  # NOSONAR - polynomial at worst; one line or a short header


def read_fleet_lists(folder):
	"""{operator name: fleet list} of the maintainers' fleet lists (inputs/fleets/*.json, format dvb-tuning-fleet-list 1, see
	docs/sources/satellites.md); files of another format are skipped."""
	out = {}
	if not folder or not os.path.isdir(folder):
		return out
	for name in sorted(os.listdir(folder)):
		if not name.endswith(".json"):
			continue
		data = read_json(os.path.join(folder, name))
		if (not isinstance(data, dict) or (data.get("format"), data.get("version")) != ("dvb-tuning-fleet-list", 1)
				or not isinstance(data.get("operator"), str) or not isinstance(data.get("satellites"), list)):
			continue
		out[data["operator"]] = dict(data, file=f"inputs/fleets/{name}")
	return out


def _number(value):
	return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def compare_fleet_list(operator, fleet, objects=None, filings=None, today=None):
	"""One operator's list compared with the maintainers' fleet list of its blocked page (same names() as the
	proposals): {operator, file, fetched, outdated, missing, proposed, unknown, moved}. A name of the fleet list that is
	not listed is proposed only when an active CelesTrak object or an ITU filing has that name (evidence), else it is
	"unknown" (a text on the page that is no satellite, such as "Arabsat 50"). moved: the fleet list gives a position
	more than TOLERANCE degree from the listed one. Information only, nothing is applied."""
	today = today or date.today()
	sats = [s for s in fleet.get("satellites", []) if isinstance(s, dict) and isinstance(s.get("name"), str)]
	fleet_names = {n for s in sats for n in names(s["name"])}
	by_object = {}
	for obj in objects or []:
		for n in names(obj["name"]):
			by_object.setdefault(n, obj)
	by_filing = {}
	for filing in filings or []:
		for n in names(ITU_POSITION_SUFFIX.sub("", filing.get("name", "").strip())):
			by_filing.setdefault(n, filing)
	result = {"operator": operator["name"], "file": fleet.get("file"), "fetched": fleet.get("fetched"),
		"missing": [s["name"] for s in operator["satellites"] if not sat_names(s) & fleet_names],
		"proposed": [], "unknown": [], "moved": []}
	max_age = FLEET_LIST_MAX_AGE_DAYS_SEC if operator.get("fleet_access") == "sec" else FLEET_LIST_MAX_AGE_DAYS
	result["max_age"] = max_age
	try:
		result["outdated"] = (today - date.fromisoformat(str(fleet.get("fetched")))).days > max_age
	except ValueError:
		result["outdated"] = True
	for s in sats:
		ns = names(s["name"])
		position = _number(s.get("position"))
		listed = next((sat for sat in operator["satellites"] if sat_names(sat) & ns), None)
		if listed:
			if position is not None and p.difference(position, listed["position"]) > TOLERANCE + 1e-9:
				result["moved"].append({"name": listed["name"], "listed": listed["position"], "fleet": position})
			continue
		obj = next((by_object[n] for n in sorted(ns) if n in by_object), None)
		filing = next((by_filing[n] for n in sorted(ns) if n in by_filing), None)
		row = {"name": s["name"], "position": position}
		if obj:
			result["proposed"].append(dict(row, evidence=f"CelesTrak {obj['name']} at {label(obj['longitude'])}"))
		elif filing:
			result["proposed"].append(dict(row, evidence=f"ITU filing {filing['name']}"))
		else:
			result["unknown"].append(row)
	return result


def compare_fleet_lists(operators, fleets, objects=None, filings=None, today=None):
	"""compare_fleet_list() for every operator whose page is blocked (fleet_access cloudflare, waf or robots) or whose
	fleet list comes from the reports at the SEC (sec); an operator without a fleet list gets {operator, file: None}."""
	out = []
	for op in operators:
		if op.get("fleet_access") not in BLOCKED_ACCESS:
			continue
		fleet = fleets.get(op["name"])
		out.append(compare_fleet_list(op, fleet, objects, filings, today) if fleet else {"operator": op["name"], "file": None})
	return out


def fleet_list_section(rows):
	"""The part of the description about the maintainers' fleet lists of the blocked pages."""
	if not rows:
		return []
	lines = ["### Fleet lists of the blocked pages", "", "The pages blocked by a bot protection or by robots.txt are read "
		"by the maintainers by hand into `inputs/fleets/` (docs/sources/satellites.md); for `fleet_access` `sec` "
		"the list comes from the newest quarterly or annual report at the SEC (`scripts/satellites/sec_fleets.py`). Compared here like a fleet page: names (same normalisation "
		"as the proposals) and, where the list gives one, positions more than "
		f"{TOLERANCE} degree apart. A name of the fleet list is proposed only when an active CelesTrak object or an ITU "
		f"filing has that name. Information only, nothing is applied. A list older than {FLEET_LIST_MAX_AGE_DAYS} days "
		f"({FLEET_LIST_MAX_AGE_DAYS_SEC} days for a report at the SEC, by its filing date) is outdated: read the page again "
		"(for the SEC: see whether a newer report was filed).", "",
		"| Operator | Fleet list | Listed, not in the fleet list | In the fleet list, not listed | Position differs |",
		"|---|---|---|---|---|"]
	unknown = []
	for r in rows:
		if not r.get("file"):
			lines.append(f"| {_cell(r['operator'])} | none in `inputs/fleets/`: compare by hand | - | - | - |")
			continue
		fetched = f"`{r['file']}`, fetched {r['fetched']}" + (" (**outdated**)" if r["outdated"] else "")
		proposed = ", ".join(f"{x['name']}" + (f" at {label(x['position'])}" if x["position"] is not None else "")
			+ f" ({x['evidence']})" for x in r["proposed"])
		moved = ", ".join(f"{x['name']}: listed {label(x['listed'])}, fleet list {label(x['fleet'])}" for x in r["moved"])
		lines.append(f"| {_cell(r['operator'])} | {fetched} | {_cell(', '.join(r['missing']) or '-')} | "
			f"{_cell(proposed or '-')} | {_cell(moved or '-')} |")
		unknown += [(r, x) for x in r["unknown"]]
	lines.append("")
	if unknown:
		lines += ["<details>", f"<summary>Names on the fleet page without a known object ({len(unknown)})</summary>", "",
			"In a fleet list, but no active CelesTrak object or ITU filing has that name: often a text on the page that "
			"is no satellite, or a satellite not launched yet. Not proposed.", "", "| Operator | Name | Fleet list |",
			"|---|---|---|"]
		lines += [f"| {_cell(r['operator'])} | {_cell(x['name'])} | `{r['file']}`, fetched {r['fetched']} |" for r, x in unknown]
		lines += ["", "</details>", ""]
	return lines


def sec_section(sec):
	"""The part of the description about the reports at the SEC (the --status JSON of scripts/satellites/sec_fleets.py)."""
	rows = (sec or {}).get("operators") or []
	if not rows:
		return []
	lines = ["### Fleet lists from the reports at the SEC", "", "`scripts/satellites/sec_fleets.py` asks the EDGAR API for the "
		"newest 10-Q or 10-K of the operators with `fleet_access` `sec` and reads its satellite table only when it is "
		"newer than the fleet list we have (docs/maintainers/operators-pr.md, \"Fleet lists from the SEC\"). A new list is part of this "
		"pull request: compare it with the report before merging.", ""]
	for r in rows:
		state = {"new": "new report read", "unchanged": "no newer report", "warning": "**WARNING**"}.get(r.get("status"), r.get("status"))
		lines.append(f"- {_cell(r.get('operator', '?'))}: {state}: {_cell(r.get('detail', ''))}")
	return lines + [""]


def body(proposals, index=None, fleet=None, today=None, tv_available=True, fleet_lists=None, sec=None):
	"""The pull request description (Markdown). fleet: the JSON of scripts/satellites/check_operators.py, or None. fleet_lists:
	compare_fleet_lists(). sec: the --status JSON of scripts/satellites/sec_fleets.py, or None."""
	today = today or date.today()
	cel = (index or {}).get("celestrak", {})
	fetched = cel.get("fetched", "")[:16].replace("T", " ")
	lines = ["Weekly proposals for `curated/satellites/operators.json` from the CelesTrak GP data of the active geosynchronous objects "
		"(the copy of the position check in the `cache` branch" + (f", downloaded {fetched} UTC" if fetched else "") + "). "
		"Made by the `operators` workflow (`scripts/satellites/operators_update.py`); `curated/satellites/operators.md` is regenerated.", "",
		"**Check every proposal before merging; this pull request is never merged automatically.** CelesTrak is not "
		"always right: a satellite can be missing from its active objects while other sources show it in service (for "
		"example Intelsat 901 in December 2026), an object can carry another name than the operator uses, and a new "
		"object can be a spare, carry no TV or be on its way elsewhere. Remove the proposals you do not want (or apply "
		"the good ones in a commit to main), and set `checked` only after comparing a list with the fleet page by hand "
		"(docs/maintainers/operators-pr.md, \"Weekly operators pull request\").", ""]
	if cel.get("error"):
		lines += [f"Note on the CelesTrak data: {cel['error']}", ""]
	sections = [
		("renamed", "Probably renamed: add alias", "No object of this name stays in place, but an active geostationary "
			"object of the same operator that no listed satellite names is within "
			f"{TOLERANCE} degree of the listed position: most likely the same satellite under another name. The object "
			"name is added to `aliases` of the satellite (not marked out of service, not added as new). If it is "
			"another satellite, undo the alias and record the object in `curated/satellites/operators-ignore.json` if needed."),
		("out_of_service", "Out of service? Marked uncertain", "No object of this name stays in place (missing from the "
			"active objects, drifting or in an eccentric orbit); `uncertain_reason` says which."),
		("remove", "Out of service in two runs: removed", "Already uncertain and missing in the previous weekly run too."),
		("moved", "Moved: new position", f"The object is more than {TOLERANCE} degree from the listed position; rounded to "
			"0.1 degree."),
		("inclined", "Inclined orbit (information only)", f"Inclination above {INCLINED} degree: `inclination` and "
			"`inclination_date` (the date of the elements) are set, or updated when the inclination changed by more than "
			f"{INCLINATION_STEP} degree; removed at {INCLINED} degree or less. Never a reason for uncertain: the longitude "
			"of a satellite in an inclined orbit holds (operators often let a satellite swing north-south on purpose, "
			"inclined-orbit operation, to save fuel); the position is not changed."),
		("new", "New: added as uncertain", "An active geostationary object of an operator (by `object_prefixes`, anywhere "
			"in the world) that no listed satellite names, with TV transponders known to our sources within "
			f"{TV_TOLERANCE} degree of its position (the last `satellites.xml`, its per-source files and the feeds); "
			"added with the CelesTrak name and the measured position, and `uncertain_reason` \"added from CelesTrak "
			"(date)\" plus what the operator's fleet page says (\"on the fleet page (date)\", \"not on the operator's "
			"fleet page (date)\", \"fleet page shows no satellite names (date)\"; \"not yet compared with the operator's "
			"fleet page\" when it could not be read)."),
		("reason", "Reason changed", "Already uncertain, but `uncertain_reason` no longer describes what CelesTrak and "
			"the operator's fleet page show (or there was none): the new reason replaces it. A reason that still holds is "
			"never overwritten (a new date of the fleet page or a slightly other inclination alone changes nothing). Keep "
			"the old one if it is better."),
		("confirmed", "Confirmed", "Uncertain, but on the operator's fleet page (or in the maintainers' fleet list of a "
			"page that cannot be read automatically) by its name or an alias, and the CelesTrak object of that name stays "
			f"in place within {TOLERANCE} degree of the listed position (whatever its inclination): "
			"`uncertain` and `uncertain_reason` are removed. "
			"`checked` stays a date set by hand."),
	]
	for kind, title, about in sections:
		rows = proposals[kind]
		lines += [f"## {title} ({len(rows)})", "", about, ""]
		if not rows:
			lines += ["None.", ""]
			continue
		if kind == "renamed":
			lines += ["| Operator | Satellite | Listed | Alias added (CelesTrak object) | Measured | Inclination |",
				"|---|---|---|---|---|---|"]
			lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {_obj(r['object'])} | "
				f"{label(r['object']['longitude'])} | {r['object']['inclination']} |" for r in rows]
		elif kind == "moved":
			lines += ["| Operator | Satellite | Listed | Proposed | CelesTrak object | Inclination |", "|---|---|---|---|---|---|"]
			lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {label(r['new_position'])} | "
				f"{_obj(r['object'])} | {r['object']['inclination']} |" for r in rows]
		elif kind == "new":
			lines += ["| Operator | Object | Position | TV known at | CelesTrak object | Inclination | Reason |",
				"|---|---|---|---|---|---|---|"]
			lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {label(r['tv_position'])} "
				f"({', '.join(r['tv_sources'])}) | {_obj(r['object'])} | {r['object']['inclination']} | {_cell(r['reason'])} |"
				for r in rows]
		elif kind == "confirmed":
			lines += ["| Operator | Satellite | Listed | Fleet page | CelesTrak object | Measured | Inclination | Old reason |",
				"|---|---|---|---|---|---|---|---|"]
			lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {_source(r)} | {_obj(r['object'])} | "
				f"{label(r['object']['longitude'])} | {r['object']['inclination']} | {_cell(r['old_reason'] or '-')} |"
				for r in rows]
		elif kind == "inclined":
			lines += ["| Operator | Satellite | Listed | CelesTrak object | Inclination | Change |", "|---|---|---|---|---|---|"]
			lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {_obj(r['object'])} | "
				f"{r['inclination']} | {r['change']}" + (f" (was {r['old_inclination']})" if r.get("old_inclination") is not None
				else "") + " |" for r in rows]
		elif kind == "reason":
			lines += ["| Operator | Satellite | Listed | Old reason | New reason |", "|---|---|---|---|---|"]
			lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {_cell(r['old_reason'] or '-')} | "
				f"{_cell(r['reason'])} |" for r in rows]
		else:
			reasons = kind == "out_of_service"
			lines += ["| Operator | Satellite | Listed | CelesTrak object | Measured | Inclination |" + (" Reason |" if reasons else ""),
				"|---|---|---|---|---|---|" + ("---|" if reasons else "")]
			for r in rows:
				o = r.get("object")
				lines.append(f"| {r['operator']} | {r['name']} | {label(r['position'])} | {_obj(o)} | "
					f"{label(o['longitude']) if o else '-'} | {o['inclination'] if o else '-'} |"
					+ (f" {_cell(r['reason'])} |" if reasons else ""))
		lines.append("")
	no_tv = proposals["no_tv"]
	if no_tv:
		about = (f"Active geostationary objects of the operators without TV transponders known to our sources within "
			f"{TV_TOLERANCE} degree (often data, mobile or government satellites, or spares). Not added to "
			"`curated/satellites/operators.json`; a later run proposes an object as soon as a source shows TV at its position.")
		if not tv_available:
			about = ("The TV data (the last `satellites.xml` of the `results` branch, its per-source files and the feeds) "
				"could not be read in this run, so no new object was added: all are listed here, not checked.")
		lines += ["<details>", f"<summary>No TV known at this position ({len(no_tv)})</summary>", "", about, "",
			"| Operator | Object | Position | CelesTrak object | Inclination |", "|---|---|---|---|---|"]
		lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {_obj(r['object'])} | "
			f"{r['object']['inclination']} |" for r in no_tv]
		lines += ["", "</details>", ""]
	kept = proposals["kept"]
	if kept:
		lines += [f"## Kept although missing ({len(kept)})", "", "Not in place at CelesTrak, but in `keep` of "
			"`curated/satellites/operators-ignore.json` (in service according to other sources): no change.", "",
			"| Operator | Satellite | Listed | Reason |", "|---|---|---|---|"]
		lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {_cell(r.get('reason') or '-')} |"
			for r in kept]
		lines.append("")
	waiting = proposals["waiting"]
	if waiting:
		lines += [f"## Missing, already uncertain ({len(waiting)})", "", "No change yet: proposed for removal when still "
			"missing in a run on or after the date shown.", "", "| Operator | Satellite | Listed | Missing since | Removal from |",
			"|---|---|---|---|---|"]
		lines += [f"| {r['operator']} | {r['name']} | {label(r['position'])} | {r['since']} | {r['remove_from']} |" for r in waiting]
		lines.append("")
	return "\n".join(lines + fleet_section(fleet) + fleet_list_section(fleet_lists) + sec_section(sec)) + "\n"


def _source(row):
	"""Where a confirmation comes from: the fleet page (and the date it was read) or the maintainers' fleet list."""
	if row["kind"] == "list":
		return f"fleet list `{row['source']}`, fetched {row['date']}"
	return f"{_cell(row['source'])} ({row['date']})"


def _cell(text):
	return str(text).replace("|", "\\|").replace("\n", " ")


def fleet_section(fleet):
	"""The "Fleet pages" part of the description from the JSON of scripts/satellites/check_operators.py."""
	lines = ["## Fleet pages", "", "Checked by `scripts/satellites/check_operators.py` (one GET per page; nothing is changed). The "
		"known situation of each page is `fleet_access` in `curated/satellites/operators.json`; only a difference from it is a finding."]
	if not fleet or not fleet.get("operators"):
		return lines + ["", "Not checked.", ""]
	rows = fleet["operators"]
	changed_rows = [r for r in rows if r.get("change")]
	lines += ["", f"### Changed since the known situation ({len(changed_rows)})", ""]
	if changed_rows:
		lines += ["| Operator | Known | Now | Status |", "|---|---|---|---|"]
		lines += [f"| {_cell(r['name'])} | {r['known']} | {r['access']} | {_cell(r['line'])} |" for r in changed_rows]
		lines += ["", "Update `fleet_access` (or `fleet_url`) when the new situation stays."]
	else:
		lines.append("None: every page answers as known.")
	warnings = [r for r in rows if r.get("fallback")]
	if warnings:
		lines += ["", "Fetched with a read-only fallback (a GET of the fleet page only, no cookies, nothing sent): "
			+ "; ".join(f"{_cell(r['name'])}: {r['fallback']}" for r in warnings) + "."]
	lines += ["", "<details>", f"<summary>All fleet pages ({len(rows)})</summary>", "", "```"]
	lines += [r["line"] for r in rows]
	if fleet.get("summary"):
		lines.append(fleet["summary"])
	lines += ["```", "", "</details>", ""]
	compared = [r for r in rows if r.get("names")]
	if compared:
		lines += ["<details>", "<summary>Names on the fleet pages (information only)</summary>", "",
			"The satellite names of our list compared with the text of each fetched page (same name normalisation as the "
			"proposals; most pages show no positions, so only names are compared). Nothing is applied: check by hand.", "",
			"| Operator | Listed, not on the page | On the page, not listed |", "|---|---|---|"]
		for r in compared:
			n = r["names"]
			if not n.get("page_has_names"):
				lines.append(f"| {_cell(r['name'])} | " + ("no satellite names, also not in the headless browser (a better "
					"`fleet_url` or a fleet list?)" if r.get("access") == "script" else
					"no satellite names on the page (filled in by scripts?)") + " | - |")
				continue
			lines.append(f"| {_cell(r['name'])} | {_cell(', '.join(n['missing_on_page']) or '-')} | "
				f"{_cell(', '.join(n['not_listed']) or '-')} |")
		lines += ["", "</details>", ""]
	return lines


def option(argv, name, default=None):
	if name in argv:
		i = argv.index(name)
		value = argv[i + 1]
		del argv[i:i + 2]
		return value
	return default


def read_json(path, default=None):
	if not path or not os.path.exists(path):
		return default
	try:
		with open(path, encoding="utf-8") as file:
			return json.load(file)
	except (OSError, ValueError):
		return default


def write_json(path, data):
	with open(path, "w", encoding="utf-8") as file:
		file.write(json.dumps(data, indent="\t", ensure_ascii=False) + "\n")


def main(argv):
	argv = list(argv)
	celestrak = option(argv, "--celestrak")
	index = read_json(option(argv, "--index"), {})
	path = option(argv, "--operators", os.path.join(ROOT, "curated", "satellites", "operators.json"))
	ignore = read_json(option(argv, "--ignore", os.path.join(ROOT, "curated", "satellites", "operators-ignore.json")), {})
	state = read_json(option(argv, "--state"), {})
	new_state = option(argv, "--new-state")
	fleet = read_json(option(argv, "--fleet"))
	fleets_dir = option(argv, "--fleets", os.path.join(ROOT, "inputs", "fleets"))
	sec = read_json(option(argv, "--sec"))
	itu_path = option(argv, "--itu")
	tv_paths = []
	while "--tv" in argv:
		tv_paths.append(option(argv, "--tv"))
	body_path = option(argv, "--body")
	today = date.fromisoformat(option(argv, "--today") or date.today().isoformat())
	if not celestrak or not os.path.exists(celestrak):
		print("CelesTrak data not available: nothing proposed")
		return 2
	try:
		objects = read_objects(celestrak)
	except (OSError, ValueError) as error:
		print(f"CelesTrak data not readable ({error}): nothing proposed")
		return 2
	data = read_json(path)
	tv = tv_positions(tv_paths)
	print(f"TV positions: {len(tv)}" if tv is not None else "TV data not available: no new object is added")
	fleet_lists = read_fleet_lists(fleets_dir)
	evidence = fleet_evidence(data["operators"], fleet, fleet_lists, today) if fleet or fleet_lists else None
	operators, proposals, state_out = propose(data["operators"], objects, state, today, ignore, tv, evidence)
	for kind, rows in proposals.items():
		print(f"{kind}: {len(rows)}" + "".join(f"\n  {r['operator']}: {r['name']}" for r in rows))
	if new_state:
		write_json(new_state, state_out)
	filings = []
	if itu_path and os.path.exists(itu_path):
		try:
			filings = p.itu_filings(itu_path)
		except Exception as error:  # a broken workbook only loses the ITU evidence
			print(f"ITU filings not readable ({error})")
	lists = compare_fleet_lists(data["operators"], fleet_lists, objects, filings, today)
	for r in lists:
		print(f"fleet list {r['operator']}: " + (f"{r['file']} ({r['fetched']}{', outdated' if r['outdated'] else ''}): "
			f"{len(r['missing'])} listed not in it, {len(r['proposed'])} proposed, {len(r['unknown'])} without object, "
			f"{len(r['moved'])} position differs" if r.get("file") else "none"))
	if body_path:
		with open(body_path, "w", encoding="utf-8") as file:
			file.write(body(proposals, index, fleet, today, tv is not None, lists, sec))
	if changed(proposals):
		write_json(path, dict(data, operators=operators))
		print("changed")
	else:
		print("unchanged")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
