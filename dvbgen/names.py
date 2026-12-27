"""The generator's own names and metadata: curated/satellites/names.json (name, order and flags per position) and
curated/cables/names.json, curated/terrestrial/names.json (name, country and flags per network). The maintainers keep them.
The generator uses them first; a position or network that is
not listed keeps what the sources give (the previous output, then the open lists), and the report lists it, so a new
position or network still works (docs/how-it-works/sources-and-weights.md, "Names and metadata").

Format (one entry per line, in output order):
	{"about": "...", "format": 1, "satellites": [{"position": 192, "name": "19.2E Astra 1KR/1L/1M/1N", "flags": 1}, ...]}
	{"about": "...", "format": 1, "networks": [{"key": "DE-kabeldeutschland", "name": "...", "countrycode": "DEU", "flags": 9}, ...]}
position: tenths of a degree, east positive (as satellites.xml); flags: the flags attribute of the file; key: the
network key of dvbgen/networks.py; countrycode: ISO 3166-1 alpha-3 as enigma2 reads it ("" for no country).
"""
import json
import os
import re
from dataclasses import replace

FORMAT = 1
SATELLITE_FIELDS = {"position": int, "name": str, "flags": int}
NETWORK_FIELDS = {"key": str, "name": str, "countrycode": str, "flags": int}
KEY = re.compile(r"^[A-Z]{2}-[a-z0-9]+$")


def _entries(data, list_name, spec, unique, what):
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get(list_name), list):
		raise ValueError(f"{what}: expected {{\"format\": {FORMAT}, \"{list_name}\": [...]}}")
	seen, out = set(), []
	for n, e in enumerate(data[list_name], 1):
		if not isinstance(e, dict) or set(e) != set(spec):
			raise ValueError(f"{what}: entry {n} needs exactly the fields {', '.join(spec)}")
		for name, kind in spec.items():
			if type(e[name]) is not kind:
				raise ValueError(f"{what}: entry {n}: {name} must be a {kind.__name__}")
		if not e["name"].strip():
			raise ValueError(f"{what}: entry {n}: empty name")
		if e[unique] in seen:
			raise ValueError(f"{what}: {unique} {e[unique]} is listed twice")
		seen.add(e[unique])
		out.append(dict(e))
	return out


def satellites(data, what="curated/satellites/names.json"):
	"""The entries of a satellites names file, checked. -> [{"position", "name", "flags"}] in file order."""
	return _entries(data, "satellites", SATELLITE_FIELDS, "position", what)


def networks(data, what="names.json"):
	"""The entries of a cables or terrestrial names file, checked. -> [{"key", "name", "countrycode", "flags"}]."""
	out = _entries(data, "networks", NETWORK_FIELDS, "key", what)
	for e in out:
		if not KEY.match(e["key"]) and not e["key"].startswith("XX-"):
			raise ValueError(f"{what}: {e['key']!r} is no network key (<ISO country>-<letters and digits>)")
		if e["countrycode"] and not re.match(r"^[A-Z]{3}$", e["countrycode"]):
			raise ValueError(f"{what}: {e['key']}: countrycode must be 3 capital letters (ISO 3166-1 alpha-3) or empty")
	return out


def read(path, kind):
	"""The checked entries of a names file (kind "satellites" or "networks"); None when there is no file."""
	if not path or not os.path.exists(path):
		return None
	with open(path, encoding="utf-8") as file:  # NOSONAR - path from the caller (command line or workflow), not from external data
		data = json.load(file)
	return satellites(data, path) if kind == "satellites" else networks(data, path)


def order(positions, listed):
	"""The output order: the listed positions in the order of the file; a position that is not listed goes before the
	first listed one (in file order) that is larger, else at the end. With a file in position order everything stays in
	position order."""
	present = set(positions)
	out = [p for p in listed if p in present]
	known = set(out)
	for p in sorted(present - known):
		out.insert(next((i for i, q in enumerate(out) if q in known and q > p), len(out)), p)
	return out


def apply_networks(nets, entries):
	"""Name, countrycode and flags of the listed networks from the file. -> (networks, {key: name} not listed)."""
	by = {e["key"]: e for e in entries or []}
	out, missing = [], {}
	for n in nets:
		e = by.get(n.key)
		if e is None:
			missing[n.key] = n.name
			out.append(n)
		else:
			out.append(replace(n, name=e["name"], countrycode=e["countrycode"], flags=e["flags"]))
	return out, missing


def with_known_keys(nets, entries, regions=()):
	"""The networks of a list read back, with the network key they had: of the regions file of that run (regions:
	region_ids.read_run()), else the one the names file has for their name and country. The key the reader computes from
	the name is another one for a name without Latin letters (every "Russia: ..., all sites") and when the names file
	gives a network another country or name than its source (key AT-ggapratteln, name "GGA Pratteln (AT)", country CHE):
	the retention then met a network of the previous list as an unknown one that left, kept it for days next to the real
	one and gave both a name made unique, again and again."""
	known, twice = {(r["name"], r.get("countrycode", "")): r["key"] for r in regions}, set()
	recorded = set(known)
	for e in entries or []:
		at = (e["name"], e["countrycode"])
		if at in recorded:
			continue
		if at in known:
			twice.add(at)
		known[at] = e["key"]
	return [replace(n, key=known[(n.name, n.countrycode)]) if (n.name, n.countrycode) in known and
		(n.name, n.countrycode) not in twice else n for n in nets or []]
