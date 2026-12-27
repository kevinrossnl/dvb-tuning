"""Official network sources (dvbgen/official/): the lists of regulators, multiplex operators and cable providers.

Two uses, one module per source (cables_<country>_<source>.py, terrestrial_<country>_<source>.py, with its terms,
attribution and parser):

1. The check of terrestrial.xml against official transmitter lists (this file; information only: never a vote, never a
   reason to leave something out). scripts/cables-terrestrial/check_official.py reads them from the feeds below, asks no
   source itself and appends the differences to the report.
2. The cable and terrestrial feeds (feeds.py, registry.py, network_feed.py, guard.py; workflow
   cables-terrestrial-sources.yml): one feed per source, weekly, kept in the cache branch. They are in the report
   (counts, the comparison with cables.xml/terrestrial.xml and what would change if they voted: vote.py) and vote only
   when the setting CABLES_TERRESTRIAL_FEEDS_VOTE is on (default off).

The check, per country one source:

| Country | Source | Terms | Attribution |
|---|---|---|---|
| GB | Ofcom, television transmitter frequency data (XLSX; the feed terrestrial/gb-ofcom.json of the maintainers) | Ofcom re-use terms: free use with attribution | "Contains Ofcom data (c) Ofcom" |
| CZ | ČTÚ, register of TV transmitter licences (CSV export; the feed terrestrial/cz-ctu.json of the maintainers) | © ČTÚ; ČTÚ open data terms (share, use, cite, commercial use) | "Source: ČTÚ" |
| FI | Traficom open data API, TV stations (OData JSON) | Traficom open data: free use with attribution | "Source: Traficom" |
| ES | MTDFP, national DTT station lists (one ODS per multiplex) | general reuse conditions of the Spanish public sector (Ley 37/2007; datos.gob.es/aviso-legal), source to be cited | "Source: Ministerio para la Transformación Digital y de la Función Pública" |

Why two uses: the check came first and reads a few complete regulator lists to compare channel numbers per country (it
never changes the output); the feeds came later and give every line with its values per network, to be voted on and
published per source. A list that only the maintainers can read is read from their feed by both (Source.feed: ČTÚ and
Ofcom), so the two never disagree about whether it is available; FI and ES are read from their feed of the workflow
(Source.workflow_feed), so they are asked once a week and not twice. terrestrial-official.json has the state of the check per country and, in "feeds", the state of every terrestrial
feed of the run (feed_states).

Only channel numbers and frequencies are compared; the report names the differences per country and, where a region
of terrestrial.xml has the name of an official site, per site. Robots.txt of every host allows these paths (checked
2026-12-14); a source that does not answer with HTTP 200 is listed as not reachable, never worked around.
docs/sources/attribution.md has every source with its terms, docs/sources/takedown.md what to do when a source asks to stop.
"""
import json
import os
import shutil

from .channelplan import PLANS
from .common import channel_of, compact, feed_sites
from .registry import CHECKS as SOURCES  # {country: Source}: the CHECK of every parser module that has one

SECTION = "Official terrestrial frequencies"
# The check. The helpers shared by the sources are in common.py, each reader in the module of its source.
__all__ = ["SECTION", "SOURCES", "collect", "our_networks", "check", "feed_states", "differences",
	"new_differences", "markdown"]


# --- the feeds the check reads ---

def collect(out, feeds=None):
	"""The input of the check in the folder out: a copy of the feed of every source the maintainers deliver (Source.feed), from
	feeds (inputs/feeds/ of this repository), dated by its source_fetched, and index.json {"sources": {country: {"date",
	"files", "feed"} or {"error"}}}. No source is asked: one with a feed of the workflow (Source.workflow_feed) has an
	empty entry, and check reads that feed (_same_feed), never an older copy that is still in out. Never raises for a
	source without a feed. -> the index."""
	os.makedirs(out, exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	index = {"sources": {}}
	for country, source in SOURCES.items():
		_remove(os.path.join(out, source.file))
		index["sources"][country] = _from_feed(source, out, feeds) if source.feed else {}
	with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		json.dump(index, f, indent="\t")
	return index


def _remove(path):
	"""Remove a file or folder of the download folder, when it is there."""
	if os.path.isdir(path) and not os.path.islink(path):
		shutil.rmtree(path)
	elif os.path.lexists(path):
		os.remove(path)  # NOSONAR - folder from the caller, name of the source registry


def _from_feed(source, out, feeds):
	"""The index entry of a source read from the maintainers' feed (copied to out/<file> as the reader's input)."""
	from . import network_feed
	path = os.path.join(feeds, source.feed) if feeds else None
	if not path or not os.path.isfile(path) or os.path.islink(path):
		return {"error": "no feed of the maintainers yet (inputs/feeds/" + source.feed + ")"}
	try:
		header = network_feed.read(path)[0]
	except (OSError, ValueError) as error:
		return {"error": f"the feed of the maintainers is not readable ({type(error).__name__})"}
	with open(path, "rb") as src, open(os.path.join(out, source.file), "wb") as dst:  # NOSONAR - path from the caller (command line or workflow), not from external data
		dst.write(src.read())
	return {"date": header.get("source_fetched") or header.get("generated"), "files": [source.file],
		"feed": "inputs/feeds/" + source.feed}


# --- comparison ---

def our_networks(path):
	"""{alpha-2 country: [(name, set of channels)]} of a terrestrial.xml (networks without a country, or of a country
	without a channel plan, are left out: the check has no list for those)."""
	from ..countries import alpha2
	from ..formats.networkxml import parse_terrestrial
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		networks = parse_terrestrial(f.read())
	out = {}
	for n in networks:
		country = alpha2(n.countrycode)
		if country not in PLANS:
			continue
		channels = {channel_of(tp.centre_frequency // 1000, country) for tp in n.transponders} - {None}
		out.setdefault(country, []).append((n.name, channels))
	return out


def _region_key(name):
	"""The compact region of a terrestrial.xml name, without the system notes ("(Europe DVB-T/T2)") of oe-alliance."""
	from ..networks import clean_region
	return compact(clean_region(name))


FORMAT = 1
ABOUT = ("The check of terrestrial.xml against the transmitter lists of regulators (information only, never a vote): "
	"\"countries\" has one entry per list the check reads, \"feeds\" the state of every terrestrial feed of official "
	"sources in this run (the feeds are in the output and the report, dvbgen/official/vote.py). A list of \"countries\" "
	"that is also a feed has the same state as its feed (\"feed\": the feed it was read from). Format: "
	"docs/sources/cables-terrestrial-official.md, \"terrestrial-official.json\".")


def _same_feed(source, feeds):
	"""(path, date, feed) of the terrestrial feed of the run that is the same list as a source of the check (same
	country and page), None without one; feed: "inputs/feeds/<feed>" for a feed of the maintainers, else "<feed>"."""
	from . import network_feed, registry
	if not feeds:
		return None
	for s in registry.SOURCES:
		path = os.path.join(feeds, s.feed)
		if s.delivery == "terrestrial" and s.country == source.country and s.page == source.page and os.path.isfile(path):
			try:
				header = network_feed.read(path)[0]
			except (OSError, ValueError):
				return None
			return path, header.get("source_fetched") or header.get("generated"), ("inputs/feeds/" if s.maintainers else "") + s.feed
	return None


def feed_states(feeds, countries=()):
	"""The state of every terrestrial feed of dvbgen/official/registry.py in the folder feeds (the unpacked feeds of the
	run, terrestrial/<name>.json): [{"source", "country", "state" ("read" or "not delivered"), "date", "lines",
	"networks", "check" (the country of "countries" that reads the same list, else null)}]."""
	from . import network_feed, registry
	from ..model import TERRESTRIAL
	if feeds is None:
		return []
	same = {(c["country"], c["page"]): c["country"] for c in countries}
	out = []
	for s in registry.SOURCES:
		if s.delivery != TERRESTRIAL:
			continue
		entry = {"source": s.name, "country": s.country, "state": "not delivered", "date": None, "lines": 0, "networks": 0,
			"check": same.get((s.country, s.page))}
		path = os.path.join(feeds, s.feed) if feeds else None
		if path and os.path.isfile(path):
			try:
				header, lines = network_feed.read(path)
			except (OSError, ValueError) as error:
				entry["state"] = f"not readable ({type(error).__name__})"
			else:
				entry.update(state="read", date=header.get("source_fetched") or header.get("generated"),
					**network_feed.counts(lines))
				entry["lines"] = entry.pop("transponders")
		out.append(entry)
	return out


def check(terrestrial_xml, folder, feeds=None):
	"""-> {"format", "about", "countries": [...], "feeds": [...]}: per country the source, its state and the differences;
	feeds: the folder of the unpacked feeds of the run (feed_states)."""
	index = {}
	try:
		with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			index = json.load(f).get("sources", {})
	except (OSError, ValueError):
		pass
	ours = our_networks(terrestrial_xml)
	result = {"format": FORMAT, "about": ABOUT, "countries": [], "feeds": []}
	for country, source in SOURCES.items():
		entry = {"country": country, "source": source.name, "page": source.page, "attribution": source.attribution,
			"terms": source.terms, "date": index.get(country, {}).get("date"), "error": index.get(country, {}).get("error"),
			"feed": index.get(country, {}).get("feed")}
		path = os.path.join(folder, source.file)
		reader = source.read
		if not os.path.exists(path):
			same = _same_feed(source, feeds)
			if same is None:
				entry["state"] = "not available" + (f" ({entry['error']})" if entry.get("error") else "")
				result["countries"].append(entry)
				continue
			# The feed of the same list is in this run: one state per source
			path, reader = same[0], feed_sites
			entry.update(date=same[1], feed=same[2], download_error=entry.get("error"), error=None)
		try:
			data = reader(path)
		except Exception as error:  # noqa: BLE001 - a changed format must not stop the run
			entry["state"] = f"not readable ({type(error).__name__}: {error})"
			result["countries"].append(entry)
			continue
		networks = ours.get(country, [])
		mine = set().union(*[c for _, c in networks]) if networks else set()
		entry.update({"state": "checked", "official_sites": len(data["sites"]), "official_channels": sorted(data["channels"]),
			"networks": len(networks), "our_channels": sorted(mine),
			"not_official": sorted(mine - data["channels"]), "not_ours": sorted(data["channels"] - mine), "sites": []})
		official_by_key = {}
		for site, chans in data["sites"].items():
			official_by_key.setdefault(compact(site), set()).update(chans)
		for name, chans in sorted(networks):
			key = _region_key(name)
			if key and key in official_by_key:
				off = official_by_key[key]
				if chans != off:
					entry["sites"].append({"network": name, "missing": sorted(off - chans), "extra": sorted(chans - off)})
				else:
					entry["sites"].append({"network": name, "missing": [], "extra": []})
		result["countries"].append(entry)
	result["feeds"] = feed_states(feeds, result["countries"])
	_add_pages(result, _region_names(terrestrial_xml))
	return result


def _region_names(terrestrial_xml):
	"""{name: network key} of the regions of a terrestrial.xml, from the terrestrial-regions.json next to it."""
	path = os.path.join(os.path.dirname(terrestrial_xml), "terrestrial-regions.json")
	if not os.path.exists(path):
		return {}
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		return {r["name"]: r["key"] for r in json.load(f)["regions"]}


def _add_pages(result, keys):
	"""The channels that differ to the report page of their country (dvbgen/report_pages.py, part "check"), and how many rows
	that are to dvbgen/run_numbers.py ("official")."""
	from ..model import TERRESTRIAL
	from ..network_pages import CHECK_COLUMNS, put
	from ..networks import network_key
	from ..report_pages import network_name
	from ..run_numbers import note

	def channels(found):
		return ("channel " if len(found) == 1 else "channels ") + ", ".join(map(str, found))

	rows = []
	for c in result["countries"]:
		if c["state"] != "checked":
			continue
		what = f"compared with {c['source']}"
		for name, text in (("not_official", "at no site of the official list"), ("not_ours", "in the official list, in no region here")):
			if c[name]:
				rows.append((f"{c['country']}-", ["the whole country", channels(c[name]), what, text]))
		for s in c["sites"]:
			key = keys.get(s["network"]) or network_key(c["country"], s["network"])
			for name, text in (("missing", "at this site in the official list, not in the region"),
					("extra", "in the region, not at this site in the official list")):
				if s[name]:
					rows.append((key, [network_name(s["network"], key), channels(s[name]), what, text]))
	note("terrestrial", official=put(TERRESTRIAL, "check", CHECK_COLUMNS, rows))


def _channels(chs, limit=30):
	text = ", ".join(str(c) for c in chs[:limit])
	return text + (f" and {len(chs) - limit} more" if len(chs) > limit else "") if chs else "none"


def differences(result):
	"""Every difference of a check as a short text (country, kind, region, channel), to compare two runs."""
	out = set()
	for c in (result or {}).get("countries", []):
		if c.get("state") != "checked":
			continue
		out.update(f"{c['country']} not official: {ch}" for ch in c.get("not_official", []))
		out.update(f"{c['country']} not in terrestrial.xml: {ch}" for ch in c.get("not_ours", []))
		for s in c.get("sites", []):
			out.update(f"{c['country']} {s['network']}: official, not in the region: {ch}" for ch in s.get("missing", []))
			out.update(f"{c['country']} {s['network']}: in the region, not official: {ch}" for ch in s.get("extra", []))
	return out


def new_differences(result, previous):
	"""The differences of result that the previous check did not have (sorted)."""
	return sorted(differences(result) - differences(previous))


def markdown(result, previous=None):
	"""The report section. previous: the check of the previous run (its JSON), for one line with what is new (the
	differences themselves never open an issue)."""
	if previous is None:
		line = "- No previous check to compare with: the differences below are not counted as new."
	else:
		line = (f"- {len(new_differences(result, previous))} new differences with the official terrestrial lists since the "
			"previous run (the countries checked in this run).")
	feeds = result.get("feeds") or []
	if feeds:
		read = [f["source"] for f in feeds if f["state"] == "read"]
		line += (f"\n- Terrestrial feeds of official sources in this run: {len(read)} of {len(feeds)} read (the state of "
			"each in terrestrial-official.json, \"feeds\"; their lines in the section \"Terrestrial feeds of official sources\").")
	lines = [f"## {SECTION}", "",
		"terrestrial.xml compared with the transmitter lists of the regulators (channels in the European raster; "
		"information only: this never changes the output). \"Not in the official list\": channels in a region of that "
		"country that no transmitter of the country uses (possibly outdated, for example after the 700 MHz clearance). "
		"\"Not in terrestrial.xml\": channels in use that no region of the country lists (a scan from these start "
		"frequencies can still find them through the network information).", "", line, ""]
	for c in result["countries"]:
		head = f"### {c['country']}: {c['source']}"
		lines += [head, ""]
		if c["state"] != "checked":
			lines += [f"Not checked: the source is {c['state']}.", ""]
			continue
		feed = c.get("feed") or ""
		got = "read by the maintainers" if feed.startswith("inputs/feeds/") else f"from the feed {feed}" if feed else "downloaded"
		lines += [f"- Source: [{c['source']}]({c['page']}), {got} {(c.get('date') or '?')[:10]}; {c['attribution']}.",
			f"- Official: {c['official_sites']} sites, {len(c['official_channels'])} channels in use; terrestrial.xml: "
			f"{c['networks']} regions with {len(c['our_channels'])} channels.",
			f"- Not in the official list: {_channels(c['not_official'])}.",
			f"- Not in terrestrial.xml: {_channels(c['not_ours'])}."]
		differ = [s for s in c["sites"] if s["missing"] or s["extra"]]
		if c["sites"]:
			lines.append(f"- Regions with the name of an official site: {len(c['sites'])}, {len(differ)} with other channels.")
		lines.append("")
		if differ:
			lines += [f"Every region with other channels: `reports/terrestrial/{c['country'].lower()}.md`.", ""]
	return lines
