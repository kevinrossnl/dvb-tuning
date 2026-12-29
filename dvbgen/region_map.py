"""Table of the old region names and the new regions: per country whose regions follow its official source (curated/terrestrial/regions.json), every region of the
terrestrial.xml of the images (the names the boxes have today) with the region(s) of this project's terrestrial.xml it went to, by
stable ID (dvbgen/region_ids.py), derived from the names (the compact name of a new site or area in the old name, as network keys write them; the name
of a site folded into an area list gives that area) and
else from the overlap of the channels (at least COVER of the old channels and MIN_JACCARD):

- "1:1": one new region has (nearly) all its channels and no other old region goes there;
- "n:1": as 1:1, but other old regions go to the same new region (merged);
- "1:n": several new regions fit about as well (split); "likely" is the best one (most channels in common, then the
  smallest region);
- "dropped": the television of the country is no DVB-T (gone: bandlimits.Limits.other_systems()) and no list of it is left: "<cc>:all", an ID no list has,
  so a client changes nothing. Else: no new region of the country has COVER of its channels: the country list ("<cc>:in-use"), else the scan list
  of the country ("<cc>:possible").
"All regions, <country>" of the lists of the images (Brazil, France and Italy: under another name) goes to the country list, also when a country has no settings; without
that list to the scan list of the country ("<cc>:possible").
A region with the same network key in both files is 1:1 with that region. Country and area lists and scan lists are
no targets of their own except as the fallback (country list) and when no site fits (area list); they always have all
channels. curated/terrestrial/region-overrides.json corrects a row by hand: {old name: key of the region}.

Cable (cables-region-map.json, build_cables()): the providers of the image lists keep their network key, so a row is
1:1 with the provider of that key, whatever its name is now. A provider that is gone is "dropped" to the scan list of its
country; a country without one gives "<cc>:in-use", an ID no list has, so a client changes nothing. When it is in the list again,
its row goes back to it (returned()). A provider of
curated/cables/joined-networks.json goes to the network it is part of now (n:1), in every row and also as a former name of this
project (join(), join_former()), but only while that network is in the list and the old one is not.

"sources" of a row: the lists that have the old name: "oe-alliance", "openpli" (merge()) and "own", a name the lists of
this project had before (own_rows()): only once the name is out of the list, because until then a box needs no
conversion. The other fields and their meaning are the same for every row; a client may ignore "sources".
"""
import json

from .region_ids import IN_USE, POSSIBLE, now

FORMAT = 1
COVER = 0.8  # share of the old region's channels the new region must have
CLOSE = 0.15  # a second candidate within this Jaccard distance of the best: "1:n"
MAX_TARGETS = 5
MIN_NAME = 4  # letters of a name that must be in the other name (network keys, ASCII)
MIN_JACCARD = 0.5  # channels in common / channels of both, for a match by channels alone


def _channels(net):
	return {round(t.centre_frequency / 1e6) for t in net.transponders}


ABOUT = ("Old {what} names -> the {what} of {file} by stable ID (dvbgen/region_map.py): kind 1:1, n:1 (merged), 1:n "
	"(split; likely = the best), dropped (-> the country list). sources: the lists that have the old name (own: a former "
	"name of this project).")
OWN = "own"


def merge(lists):
	"""([Network], {(key, name): [sources]}) of {source: [Network]}: every old name once, with the lists that have it."""
	nets, sources = [], {}
	for source, found in lists.items():
		for n in found:
			at = (n.key, n.name)
			if at not in sources:
				nets.append(n)
			if source not in sources.setdefault(at, []):
				sources[at].append(source)
	return nets, sources


def build_cables(old_nets, new_nets, ids):
	"""As build(), for cables.xml: by network key. The countries are those of the list (a key can have another one)."""
	from .networks import SCAN_LIST_PART
	from .region_ids import country_of
	new = {n.key: n for n in new_nets}
	rows = {}
	for old in old_nets:
		cc = country_of(new.get(old.key, old))
		found = new.get(old.key)
		scan = new.get(f"{cc}-{SCAN_LIST_PART}")  # a provider that is gone: the list to search every channel of its country
		at = found or scan
		target = ids[at.key] if at else f"{cc.lower()}:{IN_USE}"
		rows.setdefault(cc, []).append({"old": old.name, "key": old.key, "kind": "1:1" if found else "dropped", "new": [target],
			"likely": target, "names": [at.name if at else target]})
	return _data(rows, "oe-alliance", "provider", "cables.xml")


def join(countries, into, ids, names):
	"""The rows of before ({cc: [row]}) with those of the providers that went into another one sent there. into: {old key: new key} of
	this run; ids: {key: ID}; names: {ID: name}."""
	def sent(r):
		new = ids[into[r["key"]]]
		return dict(r, kind="n:1", new=[new], likely=new, names=[names[new]])
	return {cc: [sent(r) if r.get("key") in into else r for r in rows] for cc, rows in countries.items()}


def returned(countries, ids, names):
	"""The rows of before ({cc: [row]}) with the providers that left and are in the list again, also under a new key: their old name goes to
	them, no longer to the scan list of the country. ids: {key, also a former one: ID}; names: {ID: name} of this run."""
	def back(r):
		ident = ids.get(r.get("key"))
		return dict(r, kind="1:1", new=[ident], likely=ident, names=[names[ident]]) if r["kind"] == "dropped" and ident in names else r
	return {cc: [back(r) for r in rows] for cc, rows in countries.items()}


def join_former(previous, former, into, ids, recorded):
	"""The same for own_rows(): the regions of the run before with where they went, and the former names with the ID of now.
	recorded: {key: ID} of region-ids.json."""
	now_id = {recorded[old]: ids[new] for old, new in into.items() if old in recorded}
	return ([dict(r, goes_to=ids[into[r["key"]]]) if r["key"] in into else r for r in previous],
		[(name, now_id.get(ident, ident)) for name, ident in former])


def whole_country(cc, live):
	"""The ID of the list a name of country cc falls back on: the list of the channels in use, else the list to search every
	channel; None when live (the IDs of this run) has neither."""
	return next((i for i in (f"{cc.lower()}:{IN_USE}", f"{cc.lower()}:{POSSIBLE}") if i in live), None)


def no_list(cc):
	"""The ID a name of a country without any list gets: no list has it, so a client changes nothing."""
	return f"{cc.lower()}:{IN_USE}"


def rows_of_absent_lists(data, previous, absent, names, gone=()):
	"""Adds the rows the table of the run before (previous: {cc: [row]}) has for the lists that could not be read in this
	run (absent: their names). A row whose region is gone falls back on the list of its country (whole_country()); without
	one it leaves, unless the country is one of gone (build()). names: {ID: name} of this run. -> data"""
	for cc, old_rows in previous.items():
		rows = data["countries"].setdefault(cc, [])
		have = {r["old"]: r for r in rows}
		for r in old_rows:
			lost = [s for s in r.get("sources", ()) if s in absent]
			if not lost:
				continue
			if r["old"] in have:
				have[r["old"]]["sources"] += lost
			elif all(i in names for i in r["new"]) or r["kind"] == "dropped" and not whole_country(cc, names):
				rows.append(dict(r, names=[names.get(i, i) for i in r["new"]], sources=lost))
			elif whole_country(cc, names):
				whole = whole_country(cc, names)
				rows.append(dict(r, kind="dropped", new=[whole], likely=whole, names=[names[whole]], sources=lost))
			elif cc in gone:
				rows.append(dict(r, kind="dropped", new=[no_list(cc)], likely=no_list(cc), names=[no_list(cc)], sources=lost))
	data["countries"] = {cc: sorted(rows, key=lambda r: r["old"].casefold()) for cc, rows in sorted(data["countries"].items()) if rows}
	return data


def own_rows(data, run_regions, previous_regions=(), previous_rows=(), former=(), gone=()):
	"""Adds the former names of this project to the table (data, changed). run_regions: the regions of this run
	(<kind>-regions.json); previous_regions, previous_rows: those of the run before and the rows of its table
	({cc: [row]}); former: region_ids.former_names(). A name goes to the region with its ID, else to where the region
	went ("goes_to"), else to the list of its country (whole_country()). Left out: a name the list still has (also only for the
	retention) and a name an image list has too. A name of a country without a list leaves the table, unless it is one of gone (build()). -> data"""
	from .region_ids import country_of
	live = {r["id"]: r for r in run_regions if not r.get("kept")}
	# a name only made unique ("... [RU-allsites]") was never one to choose
	previous_regions = [r for r in previous_regions if f"[{r['key']}]" not in r["name"]]
	listed = {r["name"] for r in run_regions}
	went = {r["id"]: r.get("goes_to") for r in previous_regions}

	def target(ident):
		seen = set()
		while ident and ident not in live and ident not in seen:
			seen.add(ident)
			ident = went.get(ident)
		return ident if ident in live else None

	names = [(n, i, i[:2].upper(), "1:1") for n, i in former]
	names += [(r["old"], r["likely"], cc, r["kind"]) for cc, rows in previous_rows for r in rows if OWN in r.get("sources", ())]
	names += [(r["name"], r["id"], country_of(_Named(r)), "1:1") for r in previous_regions]  # under the country it had then
	for name, ident, cc, kind in names:
		rows = data["countries"].setdefault(cc, [])
		if name in listed or any(r["old"] == name for r in rows):
			continue
		found = target(ident)
		whole = whole_country(cc, live)
		new = found or whole or (no_list(cc) if cc in gone else None)
		if new is None:  # no region and no list of the country: a client could do nothing with it
			continue
		rows.append({"old": name, "kind": kind if found and (found != whole or ident == whole) else "dropped", "new": [new], "likely": new,
			"names": [live[new]["name"] if new in live else new], "sources": [OWN]})
	data["countries"] = {cc: sorted(rows, key=lambda r: r["old"].casefold()) for cc, rows in sorted(data["countries"].items()) if rows}
	return data


class _Named:
	"""key and countrycode of an entry of a regions file, for region_ids.country_of()."""

	def __init__(self, entry):
		self.key, self.countrycode = entry["key"], entry.get("countrycode", "")


def _data(rows, source, what, file):
	return {"format": FORMAT, "about": ABOUT.format(what=what, file=file), "source": source,
		"countries": {cc: sorted(rs, key=lambda r: r["old"].casefold()) for cc, rs in sorted(rows.items())}}


def of_before(countries):
	"""The rows of the table of a run before ({cc: [row]}) with the IDs of now (region_ids.now())."""
	return {cc: [dict(r, new=[now(i) for i in r["new"]], likely=now(r["likely"])) for r in rows] for cc, rows in countries.items()}


def add_sources(data, sources):
	"""The lists that have each old name in its row. sources: of merge()."""
	for rows in data["countries"].values():
		for r in rows:
			r["sources"] = sources[(r["key"], r["old"])]
	return data


def build(old_nets, new_nets, ids, countries, source="oe-alliance", members=None, overrides=None, gone=()):
	"""old_nets, new_nets: lists of model.Network; ids: {new key: id}; countries: ISO codes; members: {key of a country
	or area list: [keys of the sites folded into it]} (an old region named after a folded site goes to its area);
	overrides: {old name: new key}, corrections by hand; gone: the countries whose television is no DVB-T, so that they have no list any more.
	-> the data of the table."""
	members, overrides = members or {}, overrides or {}
	from .networks import is_scan_list, network_key
	from .regions import AREA_SUFFIX, COUNTRY_SUFFIX
	from .sources.e2networks import ALL_REGIONS_KEYS
	new_by_cc = {}
	for n in new_nets:
		new_by_cc.setdefault(n.key[:2], []).append(n)
	rows = {}
	for old in old_nets:
		cc = old.key[:2]
		slug = old.key.split("-", 1)[-1]
		# "All regions, <country>", also under another name: every channel, in the scan list of the country now
		everything = "allregions" in slug or old.key in ALL_REGIONS_KEYS
		if cc not in new_by_cc:
			if cc in gone:
				rows.setdefault(cc, []).append({"old": old.name, "key": old.key, "kind": "dropped", "new": [no_list(cc)], "likely": no_list(cc)})
			continue
		own = _channels(old)
		cands = new_by_cc[cc]
		same = next((n for n in cands if n.key == old.key), None)
		country = next((n for n in cands if n.name.endswith(COUNTRY_SUFFIX)), None)
		if cc not in countries and same is not None:
			continue  # it is still a region of its own
		row = {"old": old.name, "key": old.key}
		sites = [n for n in cands if not n.name.endswith((COUNTRY_SUFFIX, AREA_SUFFIX)) and not is_scan_list(n.key)]
		areas = [n for n in cands if n.name.endswith(AREA_SUFFIX)]
		scan = next((n for n in cands if is_scan_list(n.key)), None)

		def named(n, area=False):
			part = n.key.split("-", 1)[-1]
			if area:  # the area as an old key has it, without the names of the country: "Zuid-Holland" is "zuid" there
				own_name = network_key(cc, n.name.split(": ", 1)[-1][:-len(AREA_SUFFIX)]).split("-", 1)[-1]
				part = part.removesuffix("allsites") if own_name == "unnamed" else own_name
			return len(part) >= MIN_NAME and (part in slug or (len(slug) >= MIN_NAME and slug in part))

		def ranked(ns):
			scored = [(len(own & _channels(n)) / len(own | _channels(n)) if own | _channels(n) else 0, -len(_channels(n)), n)
				for n in ns]
			return sorted(scored, key=lambda s: (-s[0], -s[1], s[2].key))

		def fits(n):
			got = _channels(n)
			return own and len(own & got) / len(own) >= COVER and len(own & got) / len(own | got) >= MIN_JACCARD

		scored = []
		forced = next((n for n in cands if n.key == overrides.get(old.name)), None)
		if forced is not None:
			scored = [(1, 0, forced)]
		elif same is not None:
			scored = [(1, 0, same)]
		elif country is not None and (everything or slug in ("", cc.lower())):
			scored = [(1, 0, country)]  # the channels in use, also for "All regions, <country>"
		elif everything and scan is not None:
			scored = [(1, 0, scan)]  # a country without that list
		def folded_here(n):
			return any(len(k.split("-", 1)[-1]) >= MIN_NAME and k.split("-", 1)[-1] in slug for k in members.get(n.key, ()))

		for found in ([n for n in sites if named(n)], [n for n in areas if named(n, area=True)],
				[n for n in areas if folded_here(n)], [n for n in sites if fits(n)],
				[n for n in areas if fits(n)]):
			if scored:
				break
			scored = ranked(found)
		if not scored:
			whole = country or scan
			target = ids[whole.key] if whole is not None else f"{cc.lower()}:{IN_USE}"
			row.update(kind="dropped", new=[target], likely=target)
		else:
			best = scored[0]
			close = [s for s in scored if best[0] - s[0] <= CLOSE][:MAX_TARGETS]
			row.update(kind="1:n" if len(close) > 1 else "1:1", new=[ids[s[2].key] for s in close], likely=ids[best[2].key])
		rows.setdefault(cc, []).append(row)
	targets = {}
	for cc, rs in rows.items():
		for r in rs:
			if r["kind"] == "1:1":
				targets.setdefault(r["likely"], []).append(r)
	for rs in targets.values():
		if len(rs) > 1:
			for r in rs:
				r["kind"] = "n:1"
	names = {ids[n.key]: n.name for n in new_nets}
	for rs in rows.values():
		for r in rs:
			r["names"] = [names.get(i, i) for i in r["new"]]
	return _data(rows, source, "region", "terrestrial.xml")


def check(data):
	"""ValueError unless the table is well formed (format, kinds, likely among new)."""
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("countries"), dict):
		raise ValueError("region map: expected {\"format\": 1, \"countries\": {...}}")
	for cc, rows in data["countries"].items():
		olds = [r["old"] for r in rows]
		if len(olds) != len(set(olds)):
			raise ValueError(f"region map: {cc}: an old name twice")
		for r in rows:
			if r.get("kind") not in ("1:1", "n:1", "1:n", "dropped") or not r.get("new") or r.get("likely") not in r["new"]:
				raise ValueError(f"region map: {cc}: {r.get('old')!r}: kind, new and likely")
			if not isinstance(r.get("sources", []), list) or len(r.get("names", r["new"])) != len(r["new"]):
				raise ValueError(f"region map: {cc}: {r['old']!r}: sources, or not a name for every new region")
			if (r["kind"] == "1:n") != (len(r["new"]) > 1):
				raise ValueError(f"region map: {cc}: {r['old']!r}: 1:n has more than one new region, the others one")
	return data


def dumps(data):
	parts = []
	for cc, rows in data["countries"].items():
		body = ",\n".join("\t\t\t" + json.dumps(r, ensure_ascii=False) for r in rows)
		parts.append(f"\t\t{json.dumps(cc)}: [\n{body}\n\t\t]")
	return (f"{{\n\t\"about\": {json.dumps(data['about'], ensure_ascii=False)},\n\t\"format\": {FORMAT},\n"
		f"\t\"source\": {json.dumps(data['source'])},\n\t\"countries\": {{\n" + ",\n".join(parts) + "\n\t}\n}\n")
