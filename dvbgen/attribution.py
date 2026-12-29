"""Sources and attribution: one table of every source this project reads, with its URL, its licence or terms and the
attribution it asks for.

	python -m dvbgen attribution docs [--check] [PATH]   docs/sources/attribution.md of the main branch and, next to it, a page
	                                                      with the official sources per kind of list (OFFICIAL_PAGES; no
	                                                      dates; --check: are they current?)
	python -m dvbgen attribution results OUT_DIR [--open DIR] [--feeds DIR]
	                                                      OUT_DIR/SOURCES.md of the results branch: the same table with
	                                                      the date each source was last read in this run

The texts come from the tables the generator itself uses (dvbgen/per_source.py, dvbgen/networks.py,
dvbgen/official/registry.py, dvbgen/official/__init__.py), so a new source is listed as soon as it is read. The
dates of the results file come from what the run read: open/index.json (the cache of the open sources), the
channel lists' open/settings/<maker>.json, the "source_fetched" of every feed (inputs/feeds/ and the cable and
terrestrial feeds in open/network-feeds/), open/positions/index.json and open/official/index.json.
"""
import argparse
import json
import os
import re
import sys

from . import deliveries
from . import per_source as persource
from .formats import registry
from .model import ATSC, CABLE, TERRESTRIAL
from .run_info import repository

DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "sources", "attribution.md")
# The official sources have pages of their own in docs/sources/ (a page has a size limit): {file name: (title, kinds of list)}.
OFFICIAL_PAGES = {
	"attribution-cable.md": ("Attribution: official cable sources", (CABLE,)),
	"attribution-terrestrial.md": ("Attribution: official terrestrial sources", (TERRESTRIAL,)),
	"attribution-atsc.md": ("Attribution: official ATSC sources", (ATSC,)),
}
OFFICIAL = "Cable and terrestrial: official sources"  # the title of that section
OUTPUT_LICENCE = "GNU General Public License v2.0 or later (GPL-2.0-or-later)"
OUTPUT_SPDX = "GPL-2.0-or-later"
GPL2 = "https://www.gnu.org/licenses/old-licenses/gpl-2.0.html"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
ITU_PAGE = "https://www.itu.int/en/ITU-R/space/snl/Pages/default.aspx"
CELESTRAK_PAGE = "https://celestrak.org/NORAD/elements/"
# The same text as dvbgen/networks.SOURCES (a test keeps them equal; networks needs the plugin's country table, which a
# results folder made outside the repository may not have).
DTV_SCAN_TABLES_LICENCE = "GPL-2.0, the licence of that repository"
SITES = {"lyngsat": ("https://www.lyngsat.com", "LyngSat", "lyngsat.com"),
	"kingofsat": ("https://kingofsat.net", "KingOfSat", "kingofsat.net")}

LICENCE_TEXT = (
	f"You may use, change and share the files this project makes under the [{OUTPUT_LICENCE}]({GPL2}), which fits the GPL-2.0 of "
	"dtv-scan-tables, a source of the cable, terrestrial and ATSC lists. That goes for:\n\n"
	"- the lists `satellites.xml`, `cables.xml`, `terrestrial.xml` and `atsc.xml`;\n"
	f"- the same lists for other programs and meters, in `formats/`: {registry.titles()};\n"
	"- the services in `services/`;\n"
	"- the report, `CHANGES.md`, `*-changes.json` and the files in `provenance/`;\n"
	"- the code of this project (`LICENSE`).\n\n"
	"**Not for the files per source**, in `sources/` of the results branch. Each of them keeps the licence or terms of its own source. "
	"The tables on this page and the file itself name them.")
# The first lines of LICENSE on the results branch: the GPL-2.0 text alone would not say "or later".
LICENCE_HEADER = (
	f"SPDX-License-Identifier: {OUTPUT_SPDX}\n\n"
	"The files of this folder that this project makes (formats/: satellites.xml, cables.xml, terrestrial.xml, atsc.xml,\n"
	f"{registry.titles()};\n"
	"services/, the reports, CHANGES.md, metadata/) are free software: you can redistribute them and/or\n"
	"modify them under the terms of the GNU General Public License as published by the Free Software Foundation;\n"
	"either version 2 of the License, or (at your option) any later version. The files in sources/ keep the licence\n"
	"or terms of their own source (SOURCES.md). The text of version 2 follows.\n\n")


def _cell(text):
	return str(text or "").replace("|", "\\|").replace("\n", " ")


def open_lists():
	"""[(key, name, url, used for, licence, attribution)] of the open lists (satellite, cable, terrestrial)."""
	sat = persource.SOURCES
	return [
		("dtv-scan-tables", "tvheadend, dtv-scan-tables", "https://github.com/tvheadend/dtv-scan-tables",
			"cable (dvb-c/), terrestrial (dvb-t/) and ATSC (atsc/) lists", DTV_SCAN_TABLES_LICENCE, "dtv-scan-tables"),
		("channel-plan", "dvb-tuning, TV channels per country with ATSC", "curated/atsc/plan.json",
			"atsc.xml (every channel of a country, from the references named in that file)", "GPL-2.0-or-later, this project",
			"none needed"),
		("scan-lists", "dvb-tuning, lists to search every channel", "docs/how-it-works/scan-lists.md",
			"cables.xml and terrestrial.xml (made by calculation, no data of others)", "GPL-2.0-or-later, this project", "none needed"),
		("settings-openpli-community", "HansSettings (channel list)", "https://gitlab.openpli.org/openpli/hanssettings",
			"satellites.xml: the transponders of this channel list count as one vote (weight 1.5 by default), never enough alone to put a "
			"transponder in the list. They are left out of the files of every other format, and the channel list itself is not published",
			sat["settings-openpli-community"].licence, "HansSettings"),
	]


def satellite_feeds():
	"""[(key, name, url, used for, terms, attribution)] of the satellite feeds the maintainers deliver."""
	return [(key, persource.SOURCES[key].title, SITES[key][0],
		"transponders and services of the public website, delivered by the maintainers as a feed "
		f"(`inputs/feeds/{key}.json`)", persource.SOURCES[key].licence, f"Source: {SITES[key][1]} ({SITES[key][2]})")
		for key in ("lyngsat", "kingofsat")] + [("sat-si", persource.SOURCES["sat-si"].title, "https://www.ses.com",
		"confirms transponders of the other sources and adds none; read from the satellite signal by the maintainers and "
		"delivered as a feed (`inputs/feeds/sat-si.json`)", persource.SOURCES["sat-si"].licence,
		"Source: service information broadcast by SES, M7 Group and the other operators of the transponders read")]


def official_feeds():
	"""The cable and terrestrial sources of dvbgen/official/registry.py."""
	from .official import registry
	return list(registry.SOURCES)


def checks():
	"""[(key, name, url, used for, terms, attribution)]: sources of checks only (nothing of them is in the output)."""
	from . import official
	rows = [(f"check-{c.lower()}", f"{s.name} ({c})", s.page, "the check of terrestrial.xml (report only; the downloaded files are not published)", s.terms,
		s.attribution) for c, s in sorted(official.SOURCES.items())]
	rows += [
		("itu", "ITU, Space Network List (annexes of the report to UN-COPUOS STSC)", ITU_PAGE,
			"the position check and gate (report only; the workbook is not published, only the parsed filings: name, "
			"administration, nominal longitude)", "© ITU; read for a check only",
			"Source: ITU"),
		("celestrak", "CelesTrak, GP data of the active geosynchronous objects", CELESTRAK_PAGE,
			"the position check and gate (report only; the downloaded elements are not published, only the derived "
			"longitude, inclination and drift of the geostationary objects)", "the usage terms of celestrak.org; read for a check only",
			"Source: CelesTrak"),
		("operators", "The fleet pages of the satellite operators", "curated/satellites/operators.json",
			"the position check (report only); one page per operator, listed in that file", "the terms of each site",
			"the operator"),
	]
	return rows


NO_FILE = "none in this run"


def _table(rows, dates=None, date_title="Last read", files=None):
	"""files: {key: [paths]} of the files in sources/ of the results branch, a column "File" when given."""
	head = ["Source", "URL", "Used for", "Licence or terms", "Attribution"] + ([date_title] if dates is not None else []) \
		+ (["File"] if files is not None else [])
	out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
	for key, name, url, used, terms, attribution in rows:
		link = f"[{url.split('//')[-1].split('/')[0]}]({url})" if url.startswith("http") else f"`{url}`"
		cells = [name, link, used, terms, attribution] + ([dates.get(key) or "not read in this run"] if dates is not None else [])
		if files is not None:
			cells.append(", ".join(f"`{p}`" for p in files.get(key, [])) or NO_FILE)
		out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
	return out


def published_files(out):
	"""{source name: [sources/<type>/<name>.xml, ...]} of a results folder (the files per source)."""
	found = {}
	for kind in deliveries.FOLDERS:
		folder = os.path.join(out, "sources", kind)
		if not os.path.isdir(folder):
			continue
		for n in sorted(os.listdir(folder)):
			if n.endswith(".xml"):
				found.setdefault(n[:-4], []).append(f"sources/{kind}/{n}")
	return found


def _official_rows(kinds=None, short=False):
	"""The official sources; kinds: only of these deliveries; short: "Used for" in a few words, for a page that explains them."""
	rows = []
	for s in official_feeds():
		if kinds is not None and s.delivery not in kinds:
			continue
		if short:
			how = "by the maintainers" if s.maintainers else "weekly" + (f", at least {s.min_interval.days} days apart" if s.min_interval else "")
			rows.append((s.name, f"{s.title} ({s.country})", s.page, f"`{s.feed}`, {how}", s.terms, s.attribution))
			continue
		how = ("delivered by the maintainers (`inputs/feeds/" + s.feed + "`)") if s.maintainers else \
			"fetched weekly by the workflow cables-terrestrial-sources" + (
				f", never more than once in {s.min_interval.days} days" if s.min_interval else "")
		kind = deliveries.get(s.delivery).key
		rows.append((s.name, f"{s.title} ({s.country})", s.page, f"{kind} feed `{s.feed}`, {how}", s.terms,
			s.attribution))
	return rows


def markdown(dates=None, run=None, files=None):
	"""The whole text: docs/sources/attribution.md (dates None) or SOURCES.md of the results branch. files (results only,
	published_files): the column "File" of the sources of the output, so every file of sources/ is named once."""
	results = dates is not None
	lines = ["# Sources and attribution", ""]
	if results:
		lines += [f"Every source of this run{f' ({run})' if run else ''}, with the date it was last read. The same list "
			f"without dates: [docs/sources/attribution.md]({repository()}/blob/main/docs/sources/attribution.md). How a source asks for "
			f"its data to be removed: [docs/sources/takedown.md]({repository()}/blob/main/docs/sources/takedown.md).", ""]
	else:
		lines += ["Where does the data come from, and what may you do with it? This page names every source, with its address, its "
			"licence or terms, and the attribution: how the source wants to be named.", "",
			"- **You use the lists:** read [the licence of the output](#licence-of-the-output).",
			"- **You want to know when a source was last read:** "
			f"[`SOURCES.md`]({repository()}/blob/results/SOURCES.md) on the results branch has the same list with dates.",
			"- **You own a source and want its data removed:** see [Removal requests](takedown.md).", "",
			"This page is made by a program, so do not edit it: `python3 -m dvbgen attribution docs`.", ""]
	lines += ["## Licence of the output", "", LICENCE_TEXT, "",
		"**Only facts are taken from the sources:** the values that a receiver needs to tune (frequency, polarization, symbol "
		"rate, modulation, IDs), and the names of satellites, networks and services. When a source has terms of its "
		"own, they are in its row and apply to its data.", ""]
	sections = [
		("Open lists", "Lists that anyone may download, and two that this project makes itself. Every results run reads them, at most "
			"once per 24 hours. The downloaded files are not published. The published files hold only the values taken from them.", open_lists()),
		("Satellite feeds", "A feed is a file with the transponders and services of one source. The maintainers make these feeds "
			"from public websites, and from the lists that operators broadcast unencrypted. They respect robots.txt and never go past a "
			"bot check. In the vote these feeds are weighed like the other sources.",
			satellite_feeds()),
		(OFFICIAL, "Lists from the regulators, network operators and cable providers themselves. They are always in the report. They "
			"only count for the lists when the setting `CABLES_TERRESTRIAL_FEEDS_VOTE` is on.\n\n"
			"What is special about a source, and which sources are not used: the notes for [cable](cables-notes.md), "
			"[terrestrial](terrestrial-notes.md), [outside Europe](cables-terrestrial-overseas.md) and [ATSC](atsc-notes.md)." if not results else
			"Regulators, network operators and cable providers (`dvbgen/official/`); details in "
			"docs/sources/ of the main branch.", _official_rows()),
		("Checks only", "The lists are compared with these sources, to find mistakes. Nothing of them goes into the published lists.", checks()),
	]
	for title, intro, rows in sections:
		named = files if title != "Checks only" else None
		lines += [f"## {title}", "", intro, ""]
		if title == OFFICIAL and not results:
			lines += [f"- [{name}]({page}): {len(_official_rows(kinds))} sources" for page, (name, kinds) in OFFICIAL_PAGES.items()] + [""]
		else:
			lines += _table(rows, dates, files=named) + [""]
	lines += ["## Receiver scans", "",
		"The main source of the lists: what the receivers of contributors measured themselves. The scans are in `inputs/receivers/` of "
		f"the main branch. Their contributors publish them under [CC0 1.0]({CC0}): anyone may use them for anything.", ""]
	return "\n".join(lines).rstrip("\n") + "\n"


def docs_pages():
	"""{file name: text} of the generated pages of docs/sources/."""
	pages = {os.path.basename(DOCS): markdown()}
	for page, (title, kinds) in OFFICIAL_PAGES.items():
		pages[page] = "\n".join([f"# {title}", "", "Lists from the regulators, network operators and cable providers themselves. Each row has the "
			"address, the licence or terms, and the attribution: how the source wants to be named.", "",
			"The other sources, and what you may do with the lists: [Sources and attribution](attribution.md). This page is made by a "
			"program, so do not edit it: `python3 -m dvbgen attribution docs`.", "",
			"\"Used for\" names the feed, the file with the lines of that source, and how it is read:", "",
			"- **weekly**: the workflow `cables-terrestrial-sources` reads the source;",
			"- **by the maintainers**: they deliver the feed in `inputs/feeds/`.", ""] + _table(_official_rows(kinds, short=True))) + "\n"
	return pages


def _read_json(path):
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			return json.load(f)
	except (OSError, ValueError):
		return None


def _day(text):
	text = str(text or "")
	return text[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", text) else None


def dates_of_run(open_dir="open", feeds_dir="inputs/feeds", run_day=None):
	"""{source key: "YYYY-MM-DD" (and a note)} from what a run read (see the module text)."""
	dates = {}
	index = _read_json(os.path.join(open_dir, "index.json")) or {}
	opened = _day(index.get("created")) or (run_day if os.path.isdir(open_dir) else None)
	known = index.get("sources") if isinstance(index.get("sources"), dict) else {}

	def read_on(key):  # after a download that failed a source keeps its older copy, with its own date
		return _day((known.get(key) or {}).get("fetched")) or opened
	if opened and os.path.isdir(os.path.join(open_dir, "dtv-scan-tables")):
		dates["dtv-scan-tables"] = read_on("dtv-scan-tables")
	lst = _read_json(os.path.join(open_dir, "settings", "openpli-community.json")) or {}
	if _day(lst.get("fetched")):
		dates["settings-openpli-community"] = _day(lst["fetched"]) + (f" (last change {_day(lst.get('date'))})" if _day(lst.get("date")) else "")
	for key in ("lyngsat", "kingofsat", "sat-si"):
		head = _feed_head(os.path.join(feeds_dir, f"{key}.json"))
		if head:
			dates[key] = _day(head.get("source_fetched")) or f"{_day(head.get('generated'))} (feed written)"
	for s in official_feeds():
		head = _feed_head(os.path.join(open_dir, "network-feeds", s.feed)) or _feed_head(os.path.join(feeds_dir, s.feed))
		if head:
			dates[s.name] = _day(head.get("source_fetched")) or f"{_day(head.get('generated'))} (feed written)"
	positions = _read_json(os.path.join(open_dir, "positions", "index.json")) or {}
	for key in ("itu", "celestrak"):
		if _day((positions.get(key) or {}).get("fetched")):
			dates[key] = _day(positions[key]["fetched"])
	checked = (_read_json(os.path.join(open_dir, "official", "index.json")) or {}).get("sources", {})
	for country, entry in checked.items():
		if _day((entry or {}).get("date")):
			dates[f"check-{country.lower()}"] = _day(entry["date"])
	from . import official
	for country, source in official.SOURCES.items():  # read from the feed of the workflow: the date of that feed
		weekly = next((s.name for s in official_feeds() if s.feed == source.workflow_feed), None)
		if weekly in dates:
			dates.setdefault(f"check-{country.lower()}", dates[weekly])
	return dates


def _feed_head(path):
	"""The header of a feed file (the keys before "observations"), or None."""
	if not os.path.isfile(path):
		return None
	from . import feed
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			return feed.meta(f.read())
	except (OSError, ValueError, feed.FeedError):
		return None


def main(argv):
	parser = argparse.ArgumentParser(prog="dvbgen attribution")
	sub = parser.add_subparsers(dest="what", required=True)
	d = sub.add_parser("docs", help="write docs/sources/attribution.md")
	d.add_argument("path", nargs="?", default=DOCS)
	d.add_argument("--check", action="store_true", help="only check that the file is current (exit 1 if not)")
	r = sub.add_parser("results", help="write OUT_DIR/SOURCES.md with the dates of this run")
	r.add_argument("out")
	r.add_argument("--open", default="open", help="the folder of the open sources (scripts/results/compare.sh $1)")
	r.add_argument("--feeds", default="inputs/feeds", help="the feeds of the maintainers")
	r.add_argument("--run", help="the date of the run (default: today, UTC)")
	r.add_argument("--licence", help="the GPL-2.0 text (LICENSE of the repository): written as OUT_DIR/LICENSE with "
		"the GPL-2.0-or-later header")
	args = parser.parse_args(argv)
	if args.what == "docs":
		folder, stale = os.path.dirname(args.path), []
		for name, text in docs_pages().items():
			path = args.path if name == os.path.basename(DOCS) else os.path.join(folder, name)
			if args.check:
				try:
					with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
						current = f.read() == text
				except OSError:
					current = False
				if not current:
					stale.append(path)
				continue
			with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
				f.write(text)
			print(f"{path} written")
		for path in stale:
			print(f"{path} is not current: run python3 -m dvbgen attribution docs", file=sys.stderr)
		return 1 if stale else 0
	from datetime import datetime, timezone
	run = args.run or datetime.now(timezone.utc).strftime("%Y-%m-%d")
	dates = dates_of_run(args.open, args.feeds, run)
	path = os.path.join(args.out, "SOURCES.md")
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		f.write(markdown(dates, run, published_files(args.out)))
	print(f"{path} written ({len(dates)} sources with a date)")
	if args.licence:
		with open(args.licence, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			gpl = f.read()
		with open(os.path.join(args.out, "LICENSE"), "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write(LICENCE_HEADER + gpl)
	return 0
