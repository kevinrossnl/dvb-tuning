"""Position check: are the orbital positions in satellites.xml real? The report changes nothing in satellites.xml and
never stops a run; the position gate (dvbgen/gate.py) uses the same sources to hold back new positions.

Three independent sources, each optional (a missing or unreadable source is reported as "not checked"):
- ITU: the annual list of geostationary space networks (ITU BR report to UN-COPUOS STSC, "Annex 1A GSO" of the
  annexes workbook): the filed nominal longitude of every network. A filing is paper: it does not prove a satellite.
- CelesTrak: the GP data (orbital elements) of the active geosynchronous objects; the sub-satellite longitude is
  computed here (sublongitude below). Only objects that really stay in place count (GEO_LIMITS).
- Operators: curated/satellites/operators.json, a maintained list of the fleets of the operators that carry TV, by hand from the
  fleet pages of the operators.

Positions in satellites.xml are in tenths of a degree, west negative; the C band of a position is listed one step
(0.1 degree) further out and the Ka band two steps (model.band_position): that step is undone before comparing.
"""
import json
import math
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone

from . import download
from .checks import position_label
from .formats import satxml
from .model import main_band, without_band_step

ITU_TOLERANCE = 0.5  # degrees: an ITU filing counts for a position within this distance
OBJECT_TOLERANCE = 0.3  # degrees: an active object or an operator mention counts within this distance
# An object counts as geostationary (in place, not drifting or in an inclined orbit) within these limits.
GEO_LIMITS = {"eccentricity": 0.01, "inclination": 3.0, "drift": 0.5}  # drift: degrees of longitude per day
SIDEREAL_DAY_REVS = 1.0027379093  # revolutions of the Earth per solar day: the mean motion of a geostationary orbit

OK, ITU_ONLY, NO_OBJECT, UNKNOWN = "OK", "ITU only", "no active object found", "unknown"
STATUS_ORDER = (NO_OBJECT, ITU_ONLY, UNKNOWN, OK)


def difference(a, b):
	"""Smallest distance in degrees between two longitudes (across 180)."""
	d = abs(a - b) % 360
	return min(d, 360 - d)


def degrees_label(value):
	"""19.2 -> '19.2E', -5.0 -> '5.0W'."""
	return f"{abs(value):.1f}{'W' if value < 0 else 'E'}"


# --- satellites.xml ---------------------------------------------------------------------------------------------

def real_position(position, transponders):
	"""Degrees (west negative) of a satellites.xml entry, with the band step undone: the step of the band most of its
	transponders are in (C one step, Ka two steps further out)."""
	main = main_band(transponders)
	return without_band_step(position, main) / 10.0, main


def listed_positions(path):
	"""[{position, name, band, real}] of a satellites.xml."""
	out = []
	for sat in satxml.read(path):
		real, main = real_position(sat.position, sat.transponders)
		out.append({"position": sat.position, "name": sat.name, "band": main, "real": real})
	return out


# --- ITU --------------------------------------------------------------------------------------------------------

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
	"r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
	"p": "http://schemas.openxmlformats.org/package/2006/relationships"}


def _cell_text(cell, shared):
	value = cell.find("m:v", NS)
	if cell.get("t") == "s" and value is not None:
		return shared[int(value.text)]
	if cell.get("t") == "inlineStr":
		return "".join(t.text or "" for t in cell.iter("{%s}t" % NS["m"]))
	return value.text if value is not None and value.text is not None else ""


def _column(ref):
	return re.match(r"[A-Z]+", ref).group(0)


XLSX_MEMBER_LIMIT = 256 * 1024 * 1024  # bytes per part of a workbook, unpacked


def _xml(z, name):
	"""A part of a workbook as XML: at most XLSX_MEMBER_LIMIT bytes unpacked, no DOCTYPE or ENTITY (dvbgen/download.py)."""
	data = download.zip_member(z, name, XLSX_MEMBER_LIMIT)
	download.refuse_doctype(data)
	return ET.fromstring(data)


def read_sheet_rows(path, wanted=lambda name: name.lower().startswith("annex 1a")):
	"""Rows of the first worksheet whose name passes wanted, as dicts by the header of the first row. Reads the
	xlsx with zipfile and ElementTree only (no extra package)."""
	with zipfile.ZipFile(path) as z:
		workbook = _xml(z, "xl/workbook.xml")
		rels = _xml(z, "xl/_rels/workbook.xml.rels")
		targets = {r.get("Id"): r.get("Target") for r in rels.findall("p:Relationship", NS)}
		shared = []
		if "xl/sharedStrings.xml" in z.namelist():
			for si in _xml(z, "xl/sharedStrings.xml").findall("m:si", NS):
				shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
		for sheet in workbook.find("m:sheets", NS):
			if not wanted(sheet.get("name", "")):
				continue
			target = targets[sheet.get("{%s}id" % NS["r"])].lstrip("/")
			target = target if target.startswith("xl/") else "xl/" + target
			rows = _xml(z, target).findall(".//m:row", NS)
			if not rows:
				return []
			header = {_column(c.get("r")): _cell_text(c, shared).strip() for c in rows[0]}
			out = []
			for row in rows[1:]:
				values = {header.get(_column(c.get("r"))): _cell_text(c, shared).strip() for c in row}
				values.pop(None, None)
				out.append(values)
			return out
	raise ValueError("no worksheet 'Annex 1A' in " + path)


def itu_filings(path):
	"""[{name, adm, longitude, reason}] from the ITU annexes workbook (sheet Annex 1A GSO: sat_name, adm, long_nom,
	ntf_rsn = A advance publication, C coordination, N notification), or from the derived list of the cache branch
	(itu-filings.json, ITU_FORMAT: the same rows, see derive_reference)."""
	derived = _derived(path, ITU_FORMAT)
	if derived is not None:
		return [dict(f) for f in derived["filings"]]
	out = []
	for row in read_sheet_rows(path):
		try:
			longitude = float(row.get("long_nom", ""))
		except ValueError:
			continue
		out.append({"name": row.get("sat_name", ""), "adm": row.get("adm", ""), "longitude": longitude,
			"reason": row.get("ntf_rsn", "")})
	return out


# --- CelesTrak --------------------------------------------------------------------------------------------------

def _parse_time(text):
	when = datetime.fromisoformat(text.replace("Z", "+00:00"))
	return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def gmst_degrees(when):
	"""Greenwich mean sidereal time in degrees (IAU 1982, enough for 0.01 degree)."""
	jd = when.timestamp() / 86400.0 + 2440587.5
	t = (jd - 2451545.0) / 36525.0
	return (280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * t * t - t ** 3 / 38710000.0) % 360


def true_anomaly(mean_anomaly_deg, e):
	m = math.radians(mean_anomaly_deg)
	ecc = m
	for _ in range(10):  # Kepler's equation; converges at once for near-circular orbits
		ecc -= (ecc - e * math.sin(ecc) - m) / (1 - e * math.cos(ecc))
	return math.degrees(2 * math.atan2(math.sqrt(1 + e) * math.sin(ecc / 2), math.sqrt(1 - e) * math.cos(ecc / 2)))


def sublongitude(gp, when=None):
	"""Sub-satellite longitude in degrees (west negative) of a near-geostationary object at `when` (default: its
	epoch). Own approximation instead of a full SGP4 propagation: a two-body orbit from the mean elements. The mean
	anomaly moves on with the mean motion from the epoch to `when`; the right ascension of the satellite is node +
	argument of perigee + true anomaly (the small tilt of the orbit ignored: under 0.01 degree below 3 degrees
	inclination), the longitude that minus the sidereal time of Greenwich at `when`. Perturbations (the Earth's
	oblateness, sun and moon) are ignored; compared with SGP4 on the GEO group the difference is a few hundredths of a
	degree, far below the 0.3 degree tolerance (docs/how-it-works/position-check.md, "Position check")."""
	epoch = _parse_time(gp["EPOCH"])
	when = when or epoch
	days = (when - epoch).total_seconds() / 86400.0
	mean_anomaly = float(gp["MEAN_ANOMALY"]) + float(gp["MEAN_MOTION"]) * 360.0 * days
	nu = true_anomaly(mean_anomaly % 360, float(gp["ECCENTRICITY"]))
	right_ascension = float(gp["RA_OF_ASC_NODE"]) + float(gp["ARG_OF_PERICENTER"]) + nu
	longitude = (right_ascension - gmst_degrees(when)) % 360
	return longitude - 360 if longitude > 180 else longitude


def drift_per_day(gp):
	"""Degrees of longitude per day the object moves east (positive) or west."""
	return (float(gp["MEAN_MOTION"]) - SIDEREAL_DAY_REVS) * 360.0


def is_geostationary(gp, limits=GEO_LIMITS):
	return (float(gp["ECCENTRICITY"]) <= limits["eccentricity"] and float(gp["INCLINATION"]) <= limits["inclination"]
		and abs(drift_per_day(gp)) <= limits["drift"])


def celestrak_objects(path, when=None):
	"""[{name, norad, longitude, inclination}] of the objects in a CelesTrak GP JSON file that are geostationary, or of
	the derived list of the cache branch (geo-objects.json, OBJECTS_FORMAT, see derive_reference). Without `when`
	the longitude at the epoch of the elements (the same from both files); with `when`, the derived list moves the
	longitude on with the drift per day, an approximation of sublongitude (within a few hundredths of a degree for an
	object that stays in place; the daily swing of an eccentric orbit is not in the list)."""
	derived = _derived(path, OBJECTS_FORMAT)
	if derived is not None:
		return [_object_at(o, when) for o in derived["objects"]]
	with open(path, encoding="utf-8") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
		data = json.load(file)
	out = []
	for gp in data:
		try:
			if not is_geostationary(gp):
				continue
			out.append({"name": gp.get("OBJECT_NAME", ""), "norad": gp.get("NORAD_CAT_ID"),
				"longitude": round(sublongitude(gp, when), 2), "inclination": float(gp["INCLINATION"])})
		except (KeyError, TypeError, ValueError):
			continue
	return out


# --- the derived reference (cache branch) ---------------------------------------------------------------------------
# The downloaded files (the ITU workbook, the CelesTrak GP data) are kept in the GitHub Actions cache and are not
# published. The public "cache" branch keeps only what the position check and the gate read from them, with the
# download dates (positions/positions-reference.json): the filings (name, administration, nominal longitude, reason)
# and the geostationary objects (name, catalogue number, epoch, longitude at the epoch, inclination, drift per day).

ITU_FORMAT = "dvb-xml itu filings"
OBJECTS_FORMAT = "dvb-xml geostationary objects"
REFERENCE_FORMAT = "dvb-xml positions reference"


def _derived(path, kind):
	"""The derived list of `kind` in path, or None when path is a downloaded file (an xlsx or a GP JSON list)."""
	with open(path, "rb") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
		head = file.read(64).lstrip()
	if not head.startswith(b"{"):
		return None
	with open(path, encoding="utf-8") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
		data = json.load(file)
	if data.get("format") != kind:
		raise ValueError(f"{path}: not a list of the format {kind!r}")
	return data


def _object_at(o, when):
	longitude = o["longitude"]
	if when is not None:
		days = (when - _parse_time(o["epoch"])).total_seconds() / 86400.0
		longitude = (longitude + o["drift"] * days + 180) % 360 - 180
	return {"name": o["name"], "norad": o["norad"], "longitude": round(longitude, 2), "inclination": o["inclination"]}


def derive_itu(path):
	return {"format": ITU_FORMAT, "filings": itu_filings(path)}


def derive_objects(path):
	"""The geostationary objects of a CelesTrak GP JSON file, without the elements themselves."""
	with open(path, encoding="utf-8") as file:
		data = json.load(file)
	out = []
	for gp in data:
		try:
			if not is_geostationary(gp):
				continue
			out.append({"name": gp.get("OBJECT_NAME", ""), "norad": gp.get("NORAD_CAT_ID"), "epoch": str(gp["EPOCH"]),
				"longitude": round(sublongitude(gp), 2), "inclination": float(gp["INCLINATION"]),
				"drift": round(drift_per_day(gp), 5)})
		except (KeyError, TypeError, ValueError):
			continue
	return {"format": OBJECTS_FORMAT, "objects": out}


def derive_reference(itu=None, celestrak=None, index=None):
	"""The reference of the cache branch from the downloaded files (each optional) and their index.json."""
	ref = {"format": REFERENCE_FORMAT, "about": "Derived from the downloaded ITU annexes and CelesTrak GP data "
		"(scripts/satellites/positions_sources_cached.py); the downloaded files are not published.", "index": index or {}}
	if itu:
		ref["itu"] = derive_itu(itu)
	if celestrak:
		ref["celestrak"] = derive_objects(celestrak)
	return ref


# --- operators --------------------------------------------------------------------------------------------------

def read_operators(path):
	with open(path, encoding="utf-8") as file:
		return json.load(file)["operators"]


def operator_mentions(operators):
	"""[{operator, name, aliases, longitude, uncertain}] from curated/satellites/operators.json; aliases: the other names of the
	satellite (as CelesTrak, the ITU or a fleet page write them), [] when it has none."""
	out = []
	for op in operators:
		for sat in op.get("satellites", []):
			out.append({"operator": op["name"], "name": sat["name"], "aliases": list(sat.get("aliases") or []),
				"longitude": float(sat["position"]), "uncertain": bool(sat.get("uncertain"))})
	return out


def operator_of(object_name, operators):
	"""The operator whose object_prefixes match the start of a CelesTrak object name, or None."""
	upper = object_name.upper()
	for op in operators:
		for prefix in op.get("object_prefixes", []):
			if upper.startswith(prefix.upper()):
				return op["name"]
	return None


# --- name suggestions -------------------------------------------------------------------------------------------

def _clean(name):
	"""Satellite name without parts in brackets: "ASTRA 1P (SES-24)" -> "ASTRA 1P"."""
	return re.sub(r"\s*\(.*?\)", "", name).strip()  # NOSONAR - polynomial at worst; one line or a short header


# Families that CelesTrak and satellites.xml name differently.
FAMILY_ALIASES = {"ZHONGXING": "CHINASAT", "BANGABANDHUSAT": "BANGLADESH", "IS": "INTELSAT", "HELLASSAT": "HELLAS"}


def _upper_ascii(text):
	return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().upper()


def name_matches(listed_name, fleet_name):
	"""Any of the names of a fleet entry (split at /, the part in brackets as another name) mentioned?"""
	names = [n for part in re.split(r"[/()]", fleet_name) for n in [part.strip()] if n]
	return any(_name_matches(listed_name, n) for n in names)


def _name_matches(listed_name, fleet_name):
	"""Does the satellites.xml name mention this satellite? "19.2E Astra 1KR/1L/1M/1N/1P" mentions "Astra 1P" and
	"ASTRA 1N"; "26.0E Badr 7/8" mentions "Badr-8". The family (all words but the last) must appear, and the last word
	(the designator) as a word of its own or straight after the family."""
	upper = _upper_ascii(listed_name)
	joined = re.sub(r"[^A-Z0-9]", "", upper)
	words = set(w for w in re.split(r"[^A-Z0-9]+", upper) if w)
	parts = [w for w in re.split(r"[^A-Z0-9]+", _upper_ascii(fleet_name)) if w]
	if not parts:
		return False
	if len(parts) == 1:  # "TURKMENALEM52E", "MONACOSAT": a name of one word
		m = re.match(r"^([A-Z]+?)(\d.*)?$", parts[0])
		parts = [m.group(1)] + ([m.group(2)] if m and m.group(2) else []) if m else parts
		if len(parts) == 1:
			return parts[0] in joined
	parts = [FAMILY_ALIASES.get(w, w) for w in parts[:-1]] + parts[-1:]
	family, designator = parts[:-1], parts[-1]
	family_ok = not family or "".join(family) in joined or any(len(w) >= 4 and w in joined for w in family)
	return family_ok and (designator in words or "".join(family) + designator in joined)


def name_suggestion(row):
	"""A suggested name when the active fleet at a position (operator lists, without uncertain entries, and CelesTrak
	objects) does not match the name in satellites.xml; None when it matches or nothing active is known there. A
	satellite of an operator list matches by its name or one of its aliases; the suggestion uses its name."""
	objects = row.get("objects") or []
	if not objects:
		return None
	active = [m for m in (row.get("operators") or []) if not m["uncertain"]]
	fleet = [m["name"] for m in active]
	aliases = [a for m in active for a in m.get("aliases") or []]
	if any(name_matches(row["name"], n) for n in fleet + aliases + [o["name"] for o in objects]):
		return None
	names = sorted(set(fleet)) or sorted({_clean(o["name"]) for o in objects})
	band_text = "" if row["band"] == "Ku" else f" {row['band']}-band"
	return f"{degrees_label(row['real'])}{band_text} {'/'.join(names)}"


# --- check ------------------------------------------------------------------------------------------------------

def status(objects, filings, itu_checked, celestrak_checked):
	"""OK: an active geostationary object is there. ITU only: no object, but an ITU filing. No active object found:
	CelesTrak was read and nothing is there (and no filing). Unknown: CelesTrak was not read."""
	if not celestrak_checked:
		return UNKNOWN
	if objects:
		return OK
	if itu_checked and filings:
		return ITU_ONLY
	return NO_OBJECT


def near(items, longitude, tolerance):
	return [i for i in items if difference(i["longitude"], longitude) <= tolerance + 1e-9]


def check(listed, filings=None, objects=None, operators=None):
	"""filings, objects, operators: None when that source was not checked."""
	mentions = operator_mentions(operators) if operators is not None else None
	rows = []
	for entry in listed:
		f = near(filings, entry["real"], ITU_TOLERANCE) if filings is not None else None
		o = near(objects, entry["real"], OBJECT_TOLERANCE) if objects is not None else None
		m = near(mentions, entry["real"], OBJECT_TOLERANCE) if mentions is not None else None
		row = dict(entry, itu=f, objects=o, operators=m,
			status=status(o or [], f or [], filings is not None, objects is not None))
		row["suggestion"] = name_suggestion(row)
		rows.append(row)
	unlisted = []
	if objects is not None and operators is not None:
		reals = [e["real"] for e in listed]
		for obj in objects:
			op = operator_of(obj["name"], operators)
			if op and not any(difference(obj["longitude"], r) <= OBJECT_TOLERANCE + 1e-9 for r in reals):
				unlisted.append(dict(obj, operator=op))
		unlisted.sort(key=lambda o: o["longitude"])
	return rows, unlisted


def _names(items, key="name", limit=3):
	names = sorted({i[key] for i in items})
	text = ", ".join(names[:limit])
	return text + (f" (+{len(names) - limit})" if len(names) > limit else "")


def _cell(items, checked, key="name"):
	if not checked:
		return "not checked"
	if not items:
		return "-"
	return f"{len(items)}: {_names(items, key)}"


def markdown(rows, unlisted, sources, generated):
	counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUS_ORDER}
	lines = ["# Position check", "",
		"This report changes nothing in satellites.xml. It compares every position in satellites.xml (the C/Ku/Ka step "
		"of 0.1 degree undone) with three independent sources. The same data drives the position gate of the run: new "
		"positions without an active object or ITU filing are held back (\"Positions to review\" in README.md), see "
		"docs/how-it-works/.", "",
		f"Generated: {generated}", "", "## Sources", ""]
	for key, label in (("itu", "ITU filings"), ("celestrak", "CelesTrak active geostationary objects"),
			("operators", "Operator fleet lists")):
		info = sources[key]
		lines.append(f"- {label}: " + (info["note"] if info["checked"] else "not checked" + (f" ({info['note']})" if info.get("note") else "")))
	lines += ["", f"Tolerances: ITU filings within {ITU_TOLERANCE} degree, active objects and operator mentions within "
		f"{OBJECT_TOLERANCE} degree. Geostationary: eccentricity at most {GEO_LIMITS['eccentricity']}, inclination at most "
		f"{GEO_LIMITS['inclination']} degrees, drift at most {GEO_LIMITS['drift']} degree per day.", "",
		"## Summary", ""]
	lines += [f"- {s}: {counts[s]}" for s in STATUS_ORDER]
	lines += ["", "## Positions", "", "Problems first. Status: OK = an active geostationary object is there; ITU only = "
		"a filing but no active object; no active object found = neither; unknown = CelesTrak was not checked.", "",
		"| Position | Satellite | Status | Active objects | ITU filings | Operators |",
		"|---|---|---|---|---|---|"]
	order = {s: i for i, s in enumerate(STATUS_ORDER)}
	for r in sorted(rows, key=lambda r: (order[r["status"]], r["real"], r["position"])):
		ops = r["operators"]
		op_text = "not checked" if ops is None else ("-" if not ops else ", ".join(sorted(
			{f"{m['operator']}: {m['name']}" + (" (uncertain)" if m["uncertain"] else "") for m in ops}))[:120])
		lines.append(f"| {position_label(r['position'], r['band'])} | {r['name']} | {r['status']} | "
			f"{_cell(r['objects'], r['objects'] is not None)} | {_cell(r['itu'], r['itu'] is not None)} | {op_text} |")
	suggestions = [r for r in sorted(rows, key=lambda r: (r["real"], r["position"])) if r.get("suggestion")]
	lines += ["", "## Name suggestions", "", "The active satellites at these positions (operator lists and CelesTrak "
		"objects) do not match the name in satellites.xml. A suggestion only: names are never changed automatically; a "
		"maintainer decides (names come from the previous output, docs/maintainers/)."]
	if not sources["celestrak"]["checked"]:
		lines += ["", "Not checked (needs CelesTrak)."]
	elif not suggestions:
		lines += ["", "None."]
	else:
		lines += ["", "| Position | In satellites.xml | Suggested | Active objects |", "|---|---|---|---|"]
		lines += [f"| {position_label(r['position'], r['band'])} | {r['name']} | {r['suggestion']} | {_names(r['objects'])} |" for r in suggestions]
	lines += ["", "## Active objects of TV operators without a position in satellites.xml", "",
		"Information only: an object here may carry no TV, be a spare, or be moving to another position."]
	if not sources["celestrak"]["checked"] or not sources["operators"]["checked"]:
		lines += ["", "Not checked (needs CelesTrak and the operator list)."]
	elif not unlisted:
		lines += ["", "None."]
	else:
		lines += ["", "| Longitude | Object | NORAD | Operator |", "|---|---|---|---|"]
		lines += [f"| {degrees_label(o['longitude'])} | {o['name']} | {o['norad']} | {o['operator']} |" for o in unlisted]
	return "\n".join(lines) + "\n"


def summary_text(rows):
	counts = {s: sum(1 for r in rows if r["status"] == s) for s in STATUS_ORDER}
	return ", ".join(f"{counts[s]} {s}" for s in (OK, ITU_ONLY, NO_OBJECT, UNKNOWN) if counts[s])


def _load(label, path, loader):
	"""(data, info) for one source; a missing or unreadable file gives (None, not checked)."""
	if not path:
		return None, {"checked": False, "note": "no file given"}
	if not os.path.exists(path):
		return None, {"checked": False, "note": "file not available"}
	try:
		return loader(path), {"checked": True}
	except Exception as error:  # a broken download must never stop the run
		return None, {"checked": False, "note": f"could not read the file: {type(error).__name__}"}


def run(satellites, itu=None, celestrak=None, operators=None, fetched=None, when=None):
	"""(markdown, json data). fetched: optional index.json of the download cache (dates per source)."""
	when = when or datetime.now(timezone.utc)
	meta = {}
	if fetched and os.path.exists(fetched):
		try:
			with open(fetched, encoding="utf-8") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
				meta = json.load(file)
		except (OSError, ValueError):
			meta = {}
	listed = listed_positions(satellites)
	filings, itu_info = _load("itu", itu, itu_filings)
	objects, cel_info = _load("celestrak", celestrak, lambda p: celestrak_objects(p, when))
	ops, op_info = _load("operators", operators, read_operators)
	if filings is not None:
		m = meta.get("itu", {})
		itu_info["note"] = f"{len(filings)} filings" + (f", {m['file']}" if m.get("file") else "") + (
			f", downloaded {m['fetched'][:10]}" if m.get("fetched") else "")
	if objects is not None:
		m = meta.get("celestrak", {})
		cel_info["note"] = f"{len(objects)} geostationary objects" + (
			f", elements downloaded {m['fetched'][:16].replace('T', ' ')} UTC" if m.get("fetched") else "") + (
			f", longitudes for {when:%Y-%m-%d %H:%M} UTC")
	if ops is not None:
		checked = sorted(o["checked"] for o in ops if o.get("checked"))
		op_info["note"] = f"{len(ops)} operators, {sum(len(o.get('satellites', [])) for o in ops)} satellites; " + (
			f"{len(checked)} of {len(ops)} lists compared with the operator's fleet page by hand ("
			+ (checked[0] if checked[0] == checked[-1] else f"{checked[0]} to {checked[-1]}") + ")"
			if checked else "no list compared with the operator's fleet page yet")
	for info, key in ((itu_info, "itu"), (cel_info, "celestrak")):
		if info["checked"] and meta.get(key, {}).get("note"):
			info["note"] += "; " + meta[key]["note"]
		error = meta.get(key, {}).get("error")
		if error:
			info["note"] = (info["note"] + "; " + error) if info["checked"] else error
	sources = {"itu": itu_info, "celestrak": cel_info, "operators": op_info}
	rows, unlisted = check(listed, filings, objects, ops)
	generated = when.strftime("%Y-%m-%d %H:%M UTC")
	data = {"generated": generated, "summary": summary_text(rows), "sources": sources,
		"tolerances": {"itu": ITU_TOLERANCE, "objects": OBJECT_TOLERANCE, "geostationary": GEO_LIMITS},
		"positions": rows, "unlisted_objects": unlisted,
		"name_suggestions": [{"position": r["position"], "name": r["name"], "suggestion": r["suggestion"]} for r in rows
			if r.get("suggestion")]}
	return markdown(rows, unlisted, sources, generated), data
