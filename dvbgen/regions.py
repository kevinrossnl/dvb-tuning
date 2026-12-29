"""Terrestrial regions per country: for a country with an official feed, terrestrial.xml has one country list,
area lists and the main stations, instead of one region per transmitter site of the feed (docs/how-it-works/cables-terrestrial.md,
"Regions per country").

Settings: curated/terrestrial/regions.json (check(), kept by the maintainers):

	{"about": "...", "format": 1, "limit": 60,
	 "countries": {"SE": {"fold": true, "main_channels": null, "areas": "feed"}, ...},
	 "main": ["<network key>", ...], "relay": ["<network key>", ...], "areas": {"<network key>": "<area>" or ["<area>", ...], ...},
	 "same": {"<network key>": "<network key>", ...}}

Per country of "countries" (the others are not changed):
- the country list "<Country>: channels in use" (COUNTRY_LIST): every line the output has in the networks of the
  country's official feeds (all sources of those networks, not only the feed's lines: a feed can give fewer channels
  than the site has), one line per centre frequency (and PLP; offsets of ±166 kHz are other lines), a value the sites
  do not agree on "auto" (merge());
- with "fold": an area list "<Country>: <area>, all sites" (AREA_LIST) per area: the lines of the feed's sites in that
  area, as above. The area of a site comes from "areas" of the settings, else from the feed ("areas": "feed": the
  county, Bundesland or province the source gives, dvbgen/official/network_feed.py "area"). "areas": "map" means
  only the settings give it; null means no areas for that country. A list of areas in the settings is for a region that is itself
  an area (an allotment area of Greece) and lies in all of these: its lines are in each of their area lists. An area list
  with nothing more than such a region of the same name is not made: that region is the list;
- with "fold": a site keeps its own region when it is a main station (at least "main_channels" channels in the feed,
  or listed in "main"; "relay" overrides the count); every other site of the feed is folded into its area list and the country list and leaves the output
  (moved: the networks its lines went to, for networks.retain(); a site without an area is only in the country list
  and is named in the report). Countries without "fold" (Spain: a region per province, Iceland: per region) only get
  the country list;
- the regions follow the source (docs/how-it-works/cables-terrestrial.md "Regions per country"): a region of the country that no feed has (an oe-alliance, OpenPLi or dtv-scan-tables region,
  a receiver's region) is folded into the country list (dropped; its lines go there, moved for the retention), except
  the country's scan list (networks.is_scan_list); a site that stays has the name the source gives (curated/terrestrial/
  names.json is not used for these countries: names_used()). With a complete official list of the country that is used
  in this run (dvbgen/official/complete.py), a line of a dropped region that only the open lists give and that the list
  has at no site (within TOLERANCE_KHZ) does not go into the country list (unconfirmed: it leaves through the retention).
"same" (a site that is an existing region is no second region): a region that is the same site as another under the name of another open list (dtv-scan-tables "Three Rock",
oe-alliance "Dublin (Primary Tx), (Three Rock)"), key -> the key that stays. It leaves the output and its lines go to
the other (moved, for the retention), in any country and also without a feed, but only when every channel it has is in
the other: otherwise both stay and the report says so. Nothing else of the output changes.
A country whose feed gives the scan list of the country itself (Cyprus: not every channel in use is known) has no country list, area
lists or folding: the scan list is the list of the whole country and every region stays.
Networks no feed has (an oe-alliance region, a dtv-scan-tables list) are not touched. The per-site lines stay in the
files per source (sources/terrestrial/<feed>.xml) and in terrestrial-provenance.json (dvbgen/provenance.py: the
entry of a line of a country or area list names its sites in "from" and, with their names and own sources, in "sites";
a folded site has no entries of its own).

The names give their key back (networks.network_key(country, name) is the key), so the previous file read without
provenance meets the same networks in the retention.
"""
import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field, fields

from . import countries
from .markdown_text import escape
from .model import Network, TerrestrialTransponder

FORMAT = 1
LIMIT = 60  # regions per country above which the report warns
OPEN = ("dtv-scan-tables",)  # the open lists (dvbgen/official/complete.py OPEN)
TOLERANCE_KHZ = 1000
AREA_KINDS = (None, "feed", "map")
KEY = re.compile(r"^[A-Z]{2}-[a-z0-9]+$")
COUNTRY_SUFFIX = ": channels in use"
COUNTRY_PART = "allchannelsinuse"  # of the network key
AREA_SUFFIX = ", all sites"
NAME_MAX = 100
AUTO = {f.name: f.default for f in fields(TerrestrialTransponder) if f.name not in ("centre_frequency", "plp_id")}


def country_list_name(cc):
	return f"{countries.plugin.name(cc)}{COUNTRY_SUFFIX}"


def area_list_name(cc, area):
	return f"{countries.plugin.name(cc)}: {area}{AREA_SUFFIX}"


def list_key(cc, name):
	"""The network key of a country or area list: networks.network_key of its name."""
	from .networks import network_key
	return network_key(cc, name)


def rank(name):
	"""Order within a country (networks.order_key): the country list, then the area lists, the scan list (so it is the first in a
	country without the others: enigma2 takes the first region for a tuner without a choice), then the other regions."""
	from .networks import SCAN_LIST_SUFFIX
	return 0 if name.endswith(COUNTRY_SUFFIX) else 1 if name.endswith(AREA_SUFFIX) else 2 if name.endswith(SCAN_LIST_SUFFIX) else 3


# --- settings ---

def check(data, what="curated/terrestrial/regions.json"):
	"""The settings, checked, with the defaults filled in. ValueError for anything unexpected."""
	if not isinstance(data, dict) or data.get("format") != FORMAT:
		raise ValueError(f"{what}: expected {{\"format\": {FORMAT}, ...}}")
	unknown = set(data) - {"about", "format", "limit", "countries", "main", "relay", "areas", "same"}
	if unknown:
		raise ValueError(f"{what}: unknown keys {', '.join(sorted(unknown))}")
	limit = data.get("limit", LIMIT)
	if type(limit) is not int or limit < 1:
		raise ValueError(f"{what}: limit must be a whole number of 1 or more")
	out = {"limit": limit, "countries": {}, "main": [], "relay": [], "areas": {}, "same": {}}
	if not isinstance(data.get("countries", {}), dict):
		raise ValueError(f"{what}: countries must be an object")
	for cc, c in sorted(data.get("countries", {}).items()):
		if not re.fullmatch(r"[A-Z]{2}", str(cc)) or not countries.alpha3(cc):
			raise ValueError(f"{what}: {cc!r} is no ISO 3166-1 alpha-2 code")
		if not isinstance(c, dict) or set(c) != {"fold", "main_channels", "areas"}:
			raise ValueError(f"{what}: {cc} needs exactly fold, main_channels and areas")
		if type(c["fold"]) is not bool:
			raise ValueError(f"{what}: {cc}: fold must be true or false")
		if c["main_channels"] is not None and (type(c["main_channels"]) is not int or c["main_channels"] < 1):
			raise ValueError(f"{what}: {cc}: main_channels must be null or a whole number of 1 or more")
		if c["areas"] not in AREA_KINDS:
			raise ValueError(f"{what}: {cc}: areas must be null, \"feed\" or \"map\"")
		out["countries"][cc] = dict(c)
	for name in ("main", "relay"):
		keys = data.get(name, [])
		if not isinstance(keys, list) or not all(isinstance(k, str) and KEY.match(k) for k in keys):
			raise ValueError(f"{what}: {name} must be a list of network keys")
		out[name] = list(keys)
	both = set(out["main"]) & set(out["relay"])
	if both:
		raise ValueError(f"{what}: {', '.join(sorted(both))} both in main and relay")
	areas = data.get("areas", {})
	if not isinstance(areas, dict):
		raise ValueError(f"{what}: areas must be an object")
	for k, v in areas.items():
		names = v if isinstance(v, list) else [v]
		if not KEY.match(str(k)) or not names or not all(isinstance(n, str) and n.strip() and len(n) <= NAME_MAX for n in names) \
				or len(set(names)) != len(names):
			raise ValueError(f"{what}: areas: {k!r} needs a network key and an area name of 1 to {NAME_MAX} characters, or a list of them")
		out["areas"][k] = [n.strip() for n in names] if isinstance(v, list) else v.strip()
	same = data.get("same", {})
	if not isinstance(same, dict):
		raise ValueError(f"{what}: same must be an object")
	for k, v in same.items():
		if not KEY.match(str(k)) or not isinstance(v, str) or not KEY.match(v) or k == v or k[:2] != v[:2]:
			raise ValueError(f"{what}: same: {k!r} needs another network key of the same country")
		if v in same:
			raise ValueError(f"{what}: same: {v} is itself the same as another region (no chains)")
		out["same"][k] = v
	return out


def read(path):
	"""The checked settings of a file; None when there is no file."""
	if not path or not os.path.exists(path):
		return None
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		return check(json.load(f), path)


# --- regrouping ---

def merge(transponders):
	"""One line per centre frequency and PLP; a value the lines do not agree on is enigma2's auto (system: DVB-T/T2)."""
	groups = defaultdict(list)
	for t in transponders:
		groups[(t.centre_frequency, t.plp_id)].append(t)
	out = []
	for (freq, plp), ts in sorted(groups.items()):
		values = {k: (getattr(ts[0], k) if len({getattr(t, k) for t in ts}) == 1 else auto) for k, auto in AUTO.items()}
		out.append(TerrestrialTransponder(centre_frequency=freq, plp_id=plp, **values))
	return out


@dataclass
class Regrouped:
	networks: list  # the output networks after the regrouping (networks.order_key order)
	moved: dict = field(default_factory=dict)  # folded site key -> [area list key, country list key]; same: [the key that stays]
	same: dict = field(default_factory=dict)  # region key -> the key of the same region that stays (settings "same")
	folded: dict = field(default_factory=dict)  # folded site key -> its name in the feed
	dropped: dict = field(default_factory=dict)  # region no feed has, folded into the country list: key -> its name
	unconfirmed: list = field(default_factory=list)  # lines of dropped regions a used complete list does not have
	kinds: dict = field(default_factory=dict)  # generated key -> ("country" or "area", None, area): dvbgen/region_ids.py
	members: dict = field(default_factory=dict)  # generated key -> [site keys]
	generated: set = field(default_factory=set)
	unmapped: dict = field(default_factory=dict)  # country -> [names of folded sites without an area]
	countries: dict = field(default_factory=dict)  # country -> {"lists", "areas", "main", "folded", "unmapped"}
	limit: int = LIMIT
	notes: list = field(default_factory=list)


def names_used(entries, rg):
	"""The entries of curated/terrestrial/names.json that are used: none of a country whose regions follow its source
	(rg.countries); all of them without a regrouping."""
	if rg is None:
		return entries
	return [e for e in entries or [] if e["key"][:2] not in rg.countries]


def waiting(settings, rg):
	"""The countries whose regions follow a source (settings) that has no feed in this run, while there is a reader of it: the
	regions of the open lists would come back for as long as the feed is missing."""
	from .model import TERRESTRIAL
	from .official import registry
	with_feed = {s.country for s in registry.SOURCES if s.delivery == TERRESTRIAL}
	return {cc for cc in settings["countries"] if cc in with_feed and cc not in rg.countries}


def as_before(nets, previous, waits):
	"""The countries of waits (waiting()) that had their country list keep the regions they had: no new one, and no line leaves.
	-> (the networks of this run without the new regions, the keys of before that stay)."""
	from .networks import country_of
	countries = {cc for cc in waits if any(n.key == list_key(cc, country_list_name(cc)) for n in previous)}
	stay = {n.key for n in previous if country_of(n.key) in countries}
	return [n for n in nets if country_of(n.key) not in countries or n.key in stay], stay


def regroup(result, feed_lines, settings, complete=()):
	"""result: networks.NetworkResult (the output before the retention); feed_lines: the lines of the official feeds
	(network_feed.Line); settings: check(); complete: the complete official lists used in this run
	(complete.check() rows with state "used": "country", "source", "lines"). -> Regrouped."""
	from dataclasses import replace
	from .networks import DEFAULT_FLAGS, is_scan_list, order_key
	from .model import TERRESTRIAL
	conf = settings["countries"]
	by_key = {n.key: n for n in result.networks}
	line_sources = defaultdict(set)
	for c in result.clusters:
		if c.included:
			line_sources[(c.position, c.transponder.centre_frequency, c.transponder.plp_id)] |= set(c.sources)
	authority = defaultdict(list)
	for f in complete or ():
		authority[f["country"]] += [(line.frequency, f["source"]) for line in f["lines"]]
	channels, feed_area, feed_name = defaultdict(set), {}, {}
	for line in feed_lines:
		if line.network[:2] not in conf:
			continue
		channels[line.network].add(round(line.frequency / 1000))
		feed_name.setdefault(line.network, line.name)
		if line.area:
			feed_area.setdefault(line.network, line.area)
	rg = Regrouped([], limit=settings["limit"])
	for k, into in sorted(settings.get("same", {}).items()):
		if k not in by_key or into not in by_key:
			continue
		own = {(t.centre_frequency // 1000, t.plp_id) for t in by_key[k].transponders}
		other = {(t.centre_frequency // 1000, t.plp_id) for t in by_key[into].transponders}
		if not all(any(abs(f - g) <= 1000 and p == q for g, q in other) for f, p in own):
			rg.notes.append(f"{k} is not the same region as {into} (not the same channels): both stay")
			continue
		rg.same[k] = into
		rg.moved[k] = [into]
	made = []

	def self_confirmed(k, t):
		"""False for a line of a dropped region that only the open lists give and that a used complete list of its
		country has at no site: it does not go into the country list (recorded in rg.unconfirmed)."""
		if k not in rg.dropped or k[:2] not in authority:
			return True
		srcs = line_sources.get((k, t.centre_frequency, t.plp_id), set())
		if not srcs or not srcs <= set(OPEN):
			return True
		if any(abs(khz - t.frequency) <= TOLERANCE_KHZ for khz, _ in authority[k[:2]]):
			return True
		entry = {"network": k, "transponder": t.label(), "feed": authority[k[:2]][0][1]}
		if entry not in rg.unconfirmed:
			rg.unconfirmed.append(entry)
		return False

	for cc in sorted(conf):
		c = conf[cc]
		present = sorted(k for k in channels if k[:2] == cc and k in by_key and k not in rg.same)
		if not present:
			continue
		stats = {"lists": 0, "areas": 0, "main": 0, "folded": 0, "unmapped": 0, "dropped": 0}
		if any(is_scan_list(k) for k in present):  # the feed does not know every channel in use
			rg.countries[cc] = stats
			continue
		areas, targets = defaultdict(list), {}
		for k in present:
			area = settings["areas"].get(k) or (feed_area.get(k) if c["areas"] == "feed" else None)
			if c["fold"] and area:
				for a in area if isinstance(area, list) else [area]:
					areas[a].append(k)
				targets[k] = area
			if not c["fold"]:
				continue
			main = k in settings["main"] or (k not in settings["relay"] and c["main_channels"] is not None
				and len(channels[k]) >= c["main_channels"])
			if main:
				stats["main"] += 1
				continue
			rg.folded[k] = feed_name[k]
			stats["folded"] += 1
			if k not in targets and c["areas"] is not None:
				rg.unmapped.setdefault(cc, []).append(feed_name[k])
		stats["unmapped"] = len(rg.unmapped.get(cc, []))
		itself = {}  # area -> the region that stays and is this area list already
		for a, ks in areas.items():
			lines = {(t.centre_frequency, t.plp_id) for k in ks for t in by_key[k].transponders}
			region = next((k for k in ks if isinstance(settings["areas"].get(k), list) and k not in rg.folded and feed_name[k] == a
				and lines == {(t.centre_frequency, t.plp_id) for t in by_key[k].transponders}), None)
			if region:
				itself[a] = region
		generated_keys = {list_key(cc, country_list_name(cc))} | {list_key(cc, area_list_name(cc, a)) for a in areas}
		others = sorted(n.key for n in result.networks if n.key[:2] == cc and n.key not in channels
			and n.key not in rg.same and n.key not in generated_keys and not is_scan_list(n.key))
		for k in others:
			rg.dropped[k] = by_key[k].name
		stats["dropped"] = len(others)
		lists = [(country_list_name(cc), present + others)] + [(area_list_name(cc, a), ks) for a, ks in sorted(areas.items())
			if a not in itself]
		keys = {}
		for name, members in lists:
			key = list_key(cc, name)
			if key in by_key or key in keys.values():
				rg.notes.append(f"{name}: its key {key} is already a region; not made")
				continue
			keys[name] = key
			made.append(Network(key, name, countries.alpha3(cc), DEFAULT_FLAGS[TERRESTRIAL],
				merge(t for k in members for t in by_key[k].transponders if self_confirmed(k, t))))
			rg.members[key] = list(members)
			rg.generated.add(key)
			rg.kinds[key] = ("area", None, name[len(countries.plugin.name(cc)) + 2:-len(AREA_SUFFIX)]) \
				if name.endswith(AREA_SUFFIX) else ("country", None, None)
			stats["areas" if name.endswith(AREA_SUFFIX) else "lists"] += 1
		country_key = keys.get(country_list_name(cc))
		for k in [k for k in present if k in rg.folded]:
			own = targets.get(k, [])
			area_keys = [itself.get(a) or keys.get(area_list_name(cc, a)) for a in (own if isinstance(own, list) else [own])]
			rg.moved[k] = [x for x in (*area_keys, country_key) if x]
		for k in others:
			rg.moved[k] = [country_key] if country_key else []
		rg.countries[cc] = stats
	for cc in rg.unmapped:
		rg.unmapped[cc].sort(key=str.casefold)
	kept = []
	for n in result.networks:
		if n.key in rg.folded or n.key in rg.same or n.key in rg.dropped:
			continue
		if n.key[:2] in rg.countries and n.key in feed_name:
			n = replace(n, name=feed_name[n.key])  # the name of the source
		kept.append(n)
	rg.networks = sorted(kept + made, key=order_key)
	return rg


# --- the changes ---

def changes_note(rg, previous):
	"""The paragraph of CHANGES.md for a run in which regions of the previous terrestrial.xml were folded, or ""."""
	same = sorted(n.name for n in previous or [] if n.key in rg.same)
	note = (f"**The same region once.** {len(same)} regions were the same as another region (the same site and "
		"channels under the name of another list) and are one region now: " + "; ".join(map(escape, same)) + ". If your tuner was "
		"set to one of them, choose the region of that site.\n") if same else ""
	gone = sorted(n.name for n in previous or [] if n.key in rg.folded or n.key in rg.dropped)
	if not gone:
		return note
	return note + (f"**Regions per country.** {len(gone)} regions are no longer regions of their own: in a country with an "
		"official list the regions follow that list; the channels of the other regions are in \"<Country>: channels in use\" and in the area list of their area "
		"(\"<Country>: <area>, all sites\"); main stations keep their region. A receiver with the Channel Lists Update "
		"plugin asks once before it installs this terrestrial.xml, because many region names are gone: answer yes, or "
		"run the update with --force. If your tuner was set to one of these sites, choose the country list or your area "
		"in the tuner setup.\n")
