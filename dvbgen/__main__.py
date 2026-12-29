"""Command line:
	python -m dvbgen combine --source NAME=PATH[:WEIGHT] ... [--joint NAME=SOURCE,SOURCE] [--confirm-only NAME] [--out satellites.xml] [--report report.md] [--provenance p.json]
		[--services DIR [--previous-services DIR] [--remove-after-days N]] [--reception satellites-reception.json]
		[--signal-edge-db DB] [--signal-edge-factor F] [--absence-margin-db DB] [--reception-min-accounts N]
	python -m dvbgen networks --delivery cable|terrestrial --source [TYPE:]NAME=PATH[:WEIGHT] ... [--out cables.xml]
		[--report report.md] [--previous OLD.xml --state cables-retention.json --state-out NEW.json] [--per-source DIR]
		[--feeds DIR]
	python -m dvbgen feed --source [TYPE:]NAME=PATH --out feed.json [--generated DATE] [--weight-hint W]
	python -m dvbgen changes --old OLD.xml --new NEW.xml [--provenance p.json] [--out CHANGES.md] [--json satellites-changes.json]
	python -m dvbgen readmes OUT_DIR
	python -m dvbgen keep-changes OUT_DIR [--previous DIR]
	python -m dvbgen site --results DIR --out DIR --repo OWNER/NAME [--history GIT_DIR [--history-ref REF]] [--base-url URL]
	python -m dvbgen attribution docs [--check] | results OUT_DIR [--open DIR] [--feeds DIR]
	python -m dvbgen positions --satellites satellites.xml [--itu ITU.xlsx] [--celestrak GEO.json]
		[--operators curated/satellites/operators.json] [--fetched index.json] [--out satellites-positions.md] [--json satellites-positions.json]
"""
import argparse
import json
import os
import sys
from datetime import date, datetime, timezone

from . import changes, deliveries, feed, gate, list_ages, outputs, per_source as persource, positions, provenance, receiver_si, removals, report, services, signal, status
from .formats import satxml
from . import names as names_file
from .combine import Config, combine, scan_counts
from .model import ATSC, SATELLITE, normalize_pls
from .sources import atsc, dtv_scan_tables, e2networks, lamedb, observations, satxml_source, scan_lists

LOADERS = {"satxml": satxml_source.observations, "lamedb": lamedb.observations,
	"observations": observations.observations,
	# cable and terrestrial (dvbgen/networks.py, command "networks")
	"cablesxml": e2networks.cables, "terrestrialxml": e2networks.terrestrial,
	"dtv-c": dtv_scan_tables.cable_observations, "dtv-t": dtv_scan_tables.terrestrial_observations,
	# ATSC and QAM-B: enigma2 file, dtv-scan-tables atsc/, the channel plans (dvbgen/sources/atsc.py)
	"atscxml": e2networks.atsc, "dtv-a": atsc.dtv_observations, "channel-plan": atsc.plan_observations,
	# lists to search every channel, by calculation (dvbgen/sources/scan_lists.py)
	"scan-cable": scan_lists.cable_observations, "scan-terrestrial": scan_lists.terrestrial_observations}


def register(kind, loader):
	"""Add a source type: loader(path, name) -> list of Observation, for a program that uses this command line with a
	source of its own."""
	LOADERS[kind] = loader


def load(kind, path, name):
	"""The observations of one source (LOADERS[kind]), with the PLS of every satellite transponder written one way
	(model.normalize_pls), also for a source type added with register()."""
	found = LOADERS[kind](path, name)
	for o in found:
		if o.delivery == SATELLITE:
			normalize_pls(o.transponder)
	return found


def parse_source(text):
	"""NAME=PATH[:WEIGHT], optionally TYPE:NAME=PATH (type satxml is the default)."""
	kind = "satxml"
	if ":" in text.split("=", 1)[0]:
		kind, text = text.split(":", 1)
	name, rest = text.split("=", 1)
	weight = None
	if ":" in rest and rest.rsplit(":", 1)[1].replace(".", "", 1).isdigit():
		rest, weight = rest.rsplit(":", 1)
	return kind, name, rest, float(weight) if weight else 1.0


def parse_joint(texts, sources):
	"""{source: joint name} from NAME=SOURCE,SOURCE[,...] (combine.Config.joint). Members that are not a source of this
	run are ignored (for example a file that is the same as another one and read once)."""
	joint = {}
	for text in texts:
		name, sep, rest = text.partition("=")
		members = [x.strip() for x in rest.split(",") if x.strip()]
		if not sep or not name or len(members) < 2:
			raise ValueError(f"--joint {text!r}: expected NAME=SOURCE,SOURCE[,...]")
		for m in members:
			if m in sources:
				joint[m] = name
	return joint


def read_corrections(path, delivery, found, weights, kinds):
	"""The maintainers' corrections of a corrections.json (dvbgen/corrections.py): their "add" lines are added to found
	as the source corrections.SOURCE. -> the entries for Config.corrections (None without a path)."""
	from . import corrections
	if not path:
		return None
	with open(path, encoding="utf-8") as file:
		obs, entries = corrections.load(json.load(file), delivery, path)
	if obs:
		found += obs
		weights[corrections.SOURCE], kinds[corrections.SOURCE] = corrections.WEIGHT, corrections.KIND
	return entries


def parse_tie_break(text):
	"""--tie-break "a,b" -> ("a", "b"); "" -> ()."""
	return tuple(s.strip() for s in (text or "").split(",") if s.strip())


def account_id(value):
	"""A GitHub account id (a positive whole number) or None."""
	return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def trusted_accounts_data(data):
	"""The account keys ("id:<id>", see combine.Config.accounts) of the trusted accounts of curated/trusted-receivers.json:
	{"accounts": [{"id": <GitHub account id>, "login": <login, only to show who it is>}, ...]}."""
	accounts = data.get("accounts") if isinstance(data, dict) else None
	if not isinstance(accounts, list) or not all(isinstance(a, dict) and account_id(a.get("id"))
			and isinstance(a.get("login"), str) and a["login"].strip() for a in accounts):
		raise ValueError('expected {"accounts": [{"id": <GitHub account id>, "login": <login>}, ...]}')
	return {f"id:{a['id']}" for a in accounts}


def trusted_accounts(path):
	"""The trusted receiver accounts of curated/trusted-receivers.json (trusted_accounts_data); an empty set without the
	file. A file that can not be read is an error: it must never silently trust nobody or everybody."""
	if not path or not os.path.exists(path):
		return set()
	with open(path, encoding="utf-8") as file:
		data = json.load(file)
	try:
		return trusted_accounts_data(data)
	except ValueError as e:
		raise ValueError(f"{path}: {e}") from None


def folder_account(path):
	"""The account key of the folder of a receiver scan: "id:<id>" from account.json next to it (the GitHub account id
	that the pull request check compared with the author), else None."""
	try:
		with open(os.path.join(os.path.dirname(path), "account.json"), encoding="utf-8") as file:
			data = json.load(file)
	except (OSError, ValueError):
		return None
	found = account_id(data.get("id")) if isinstance(data, dict) else None
	return f"id:{found}" if found else None


def scan_date(path):
	"""The "scanned" date (YYYY-MM-DD) of the description of a receiver scan; "" when there is none (then the scan does
	not count, see combine.Config.scanned)."""
	meta = lamedb.description(path) or {}
	value = meta.get("scanned") if isinstance(meta, dict) else None
	return value[:10] if isinstance(value, str) else ""


def receiver_texts(sources, trusted_path, today=None):
	"""What the providers broadcast about their transponders, from the "si" of the receiver scans among sources that
	still count by their date (dvbgen/receiver_si.py, combine.scan_counts)."""
	scans = []
	for kind, name, path, _weight in map(parse_source, sources):
		if kind != "lamedb" or "/" not in name:
			continue
		scanned = scan_date(path)
		if scan_counts(scanned, today):
			about = lamedb.description(path)
			if not lamedb.only_presence(about):
				scans.append((folder_account(path) or name.split("/", 1)[0].lower(), scanned, receiver_si.read(about)))
	return receiver_si.observations(scans, trusted_accounts(trusted_path))


def satellite_names(choices, found):
	"""position -> name from the --names-from choices, in order: the first choice that has a position wins."""
	names = {}
	for choice in choices:
		if choice.startswith("file:"):
			path = choice[5:]
			pairs = [(sat.position, sat.name) for sat in satxml.read(path)] if os.path.exists(path) else []
		else:
			pairs = [(o.position, o.satellite) for o in found if o.source == choice]
		for position, name in pairs:
			names.setdefault(position, name)
	return names


def reference_positions(choices, found):
	"""[{band: positions}, ...] from the --align-to choices, in order; choices without positions are left out."""
	from .model import band
	refs = []
	for choice in choices:
		known = {}
		if choice.startswith("file:"):
			path = choice[5:]
			for sat in (satxml.read(path) if os.path.exists(path) else []):
				for tp in sat.transponders:
					known.setdefault(band(tp.frequency), set()).add(sat.position)
		else:
			for o in found:
				if o.source == choice:
					known.setdefault(band(o.transponder.frequency), set()).add(o.position)
		if known:
			refs.append(known)
	return refs


def main(argv=None):
	parser = argparse.ArgumentParser(prog="dvbgen")
	sub = parser.add_subparsers(dest="command", required=True)
	c = sub.add_parser("combine", help="combine sources into one satellites.xml and report the differences")
	c.add_argument("--source", action="append", required=True, help="[TYPE:]NAME=PATH[:WEIGHT]")
	c.add_argument("--trusted", metavar="PATH", help="trusted receiver accounts (curated/trusted-receivers.json): their "
		"scans keep the full group weight; one other account alone only makes proposals (default: nobody is trusted)")
	c.add_argument("--min-sources", type=int, default=2)
	c.add_argument("--single-source-weight", type=float, default=3.0)
	c.add_argument("--names-from", action="append", default=[], metavar="NAME|file:PATH",
		help="take satellite names from this source, or from a satellites.xml that is not a source (for example the "
		"previous output); repeat it for fallbacks, the first one that has a position wins")
	c.add_argument("--corrections", metavar="PATH", help="curated/satellites/corrections.json (dvbgen/corrections.py): the "
		"maintainers' corrections, \"add\" as a vote that outweighs all other sources, \"remove\" leaves lines out")
	c.add_argument("--names-file", metavar="PATH", help="curated/satellites/names.json (dvbgen/names.py): name, order and "
		"flags per position, before --names-from; a position it does not list is named in the report")
	c.add_argument("--align-to", action="append", default=[], metavar="NAME|file:PATH",
		help="align the positions of all sources to this source or satellites.xml (for example the previous output); "
		"repeat it for fallbacks. Default: the heaviest source that is no receiver scan and no feed")
	c.add_argument("--joint", action="append", default=[], metavar="NAME=SOURCE,SOURCE[,...]",
		help="these sources are one vote (two lists that copy from each other): the value most of them report, with the "
		"weight of the heaviest; for inclusion they count as one source")
	c.add_argument("--enough-alone", action="append", default=[], metavar="NAME", help="a transponder this source lists goes "
		"in, also when no other source has it; its weight in the vote on a value stays the same")
	c.add_argument("--receiver-si", type=float, default=0, metavar="WEIGHT", help="what the providers broadcast about their "
		"transponders, read by the receivers (\"si\" of their scans), as one confirming source receiver-si with this weight")
	c.add_argument("--confirm-only", action="append", default=[], metavar="NAME", help="this source only confirms: it adds "
		"no transponder by itself, and a value that only it gives never wins from a value of another source")
	c.add_argument("--tie-break", default="lyngsat", metavar="SOURCE[,SOURCE...]", help="an exact tie in the vote of a "
		"field goes to the value of these sources, in this order (default lyngsat); not over receiver scans or maintainers' corrections. \"\": the value as text decides")
	c.add_argument("--previous", metavar="PATH", help="the previous output (satellites.xml): positions in it are not "
		"new for the position gate; give it as the first --align-to too. With --out: why lines of it are gone, for "
		"keep_missing.py, in satellites-missing.json next to --out")
	c.add_argument("--celestrak", metavar="PATH", help="position gate (dvbgen/gate.py): CelesTrak GP data (GROUP=geo) or the derived "
		"geo-objects.json; without it the gate is off and nothing is held back")
	c.add_argument("--itu", metavar="PATH", help="position gate: the ITU annexes workbook or the derived itu-filings.json (fallback for new positions)")
	c.add_argument("--approved", metavar="PATH", help="position gate: approved positions (curated/satellites/positions-allowlist.json)")
	c.add_argument("--signal-edge-db", type=float, default=1.0, metavar="DB", help="signal values of receiver scans "
		"(dvbgen/signal.py): a lock with less margin than this above the SNR its carrier needs weighs --signal-edge-factor")
	c.add_argument("--signal-edge-factor", type=float, default=0.5, metavar="F", help="the part of its weight such a lock "
		"keeps (0..1)")
	c.add_argument("--absence-margin-db", type=float, default=3.0, metavar="DB", help="a line a scan with signal values "
		"did not lock only counts as not seen when it locked another one of the same position, polarization and LNB "
		"band with this margin")
	c.add_argument("--reception", metavar="PATH", help="write the reception per transponder, country and dish band "
		"(satellites-reception.json) and PATH with .md instead of .json")
	c.add_argument("--reception-min-accounts", type=int, default=3, metavar="N", help="publish a cell of the reception "
		"file only with receivers of at least N accounts (at least 3)")
	c.add_argument("--out")
	c.add_argument("--report")
	c.add_argument("--provenance")
	c.add_argument("--per-source", metavar="DIR", help="also write DIR/<source>.xml for every open list and feed "
		"(dvbgen/per_source.py; never for receiver scans) and list them in the report")
	c.add_argument("--services", metavar="DIR", help="also write the services the sources report (dvbgen/services.py): "
		"DIR/<delivery>/<group>/services.json, lamedb5 and channels.dvbv5; nothing is written when no source has services")
	c.add_argument("--previous-services", metavar="DIR", help="the services/ folder of the previous run (first_seen, "
		"and services that are missing are kept for --remove-after-days days)")
	c.add_argument("--remove-after-days", type=int, default=services.DEFAULT_REMOVE_AFTER_DAYS, metavar="N",
		help="a service that is missing leaves after N different days in a row (default %(default)s)")
	n = sub.add_parser("networks", help="combine the cable providers or terrestrial regions of several sources into "
		"one cables.xml or terrestrial.xml (dvbgen/networks.py)")
	n.add_argument("--delivery", required=True, choices=deliveries.NETWORK_KEYS)
	n.add_argument("--source", action="append", required=True, help="[TYPE:]NAME=PATH[:WEIGHT]; types cablesxml, "
		"terrestrialxml (enigma2 files), dtv-c, dtv-t (dtv-scan-tables)")
	n.add_argument("--joint", action="append", default=[], metavar="NAME=SOURCE,SOURCE[,...]", help="as for combine")
	n.add_argument("--trusted", metavar="PATH", help="trusted receiver accounts (as for combine)")
	n.add_argument("--single-source-weight", type=float, default=1.0, help="weight one source needs for a line (default 1: "
		"one open list is enough)")
	n.add_argument("--corrections", metavar="PATH", help="curated/cables|terrestrial/corrections.json (as for combine)")
	n.add_argument("--names-file", metavar="PATH", help="curated/cables|terrestrial/names.json (dvbgen/names.py): name, "
		"countrycode and flags per network key; a network it does not list keeps the values of the sources and is named "
		"in the report")
	n.add_argument("--joined", metavar="PATH", help="curated/cables/joined-networks.json (dvbgen/joined_networks.py): networks that "
		"went into another one; they count only when a feed of --feeds gives that one")
	n.add_argument("--regions", metavar="PATH", help="curated/terrestrial/regions.json (dvbgen/regions.py): with --feeds, "
		"a country list, area lists and the main stations instead of a region per transmitter site of an official feed")
	n.add_argument("--out", help="cables.xml or terrestrial.xml")
	n.add_argument("--feeds", help="folder with the feeds of official sources (cables/*.json, terrestrial/*.json; "
		"dvbgen/official/feeds.py): reported, and voting when CABLES_TERRESTRIAL_FEEDS_VOTE is on")
	n.add_argument("--band-limits", metavar="PATH", help="terrestrial only: curated/terrestrial/band-limits.json "
		"(dvbgen/bandlimits.py): a line above the highest broadcasting frequency of its country leaves (through the "
		"retention) unless an official feed of that country lists it")
	n.add_argument("--report", help="append the section of this delivery system to this report (Markdown)")
	n.add_argument("--previous", help="the previous output: a line missing now stays for --remove-after-days days")
	n.add_argument("--state", help="the retention state of the previous run (JSON)")
	n.add_argument("--state-out", help="write the new retention state here")
	n.add_argument("--remove-after-days", type=int, default=3, metavar="N")
	n.add_argument("--per-source", metavar="DIR", help="also write DIR/<source>.xml for every open list")
	n.add_argument("--changes-json", metavar="PATH", help="what changed since --previous, for programs "
		"(cables-changes.json, terrestrial-changes.json; dvbgen/network_changes.py)")
	n.add_argument("--changes-md", metavar="PATH", help="append the section of this delivery system to this CHANGES.md")
	n.add_argument("--provenance", metavar="PATH", help="which source gave which value, per transponder of the output")
	n.add_argument("--region-ids", metavar="PATH", help="curated/<terrestrial|cables>/region-ids.json: the recorded stable "
		"IDs of the regions or providers (dvbgen/region_ids.py); with --regions-out")
	n.add_argument("--list-dates", metavar="PATH", help="list-dates.json: since when the lists of the open sources have "
		"their content (dvbgen/list_ages.py)")
	n.add_argument("--regions-out", metavar="PATH", help="write the regions or providers of the output with their stable IDs "
		"(terrestrial-regions.json, cables-regions.json, dvbgen/region_ids.py)")
	n.add_argument("--previous-regions", metavar="PATH", help="that file of the run before: its IDs are kept")
	n.add_argument("--generated", help="date and time of the run in the changes (default: now, UTC)")
	n.add_argument("--services", metavar="DIR", help="also write the services of the receiver scans (dvbgen/services.py): "
		"DIR/<cables|terrestrial>/<network>/services.json, lamedb5 and channels.dvbv5; nothing when no source has services")
	n.add_argument("--previous-services", metavar="DIR", help="the services/ folder of the previous run (only the "
		"folders of this delivery system are used)")
	f = sub.add_parser("feed", help="write one source as a generic feed (dvbgen/feed.py)")
	f.add_argument("--source", required=True, help="[TYPE:]NAME=PATH")
	f.add_argument("--out", required=True)
	f.add_argument("--generated", help="date in the feed (default: today, UTC)")
	f.add_argument("--weight-hint", type=float)
	ch = sub.add_parser("changes", help="what changed between two satellites.xml files, in plain language")
	ch.add_argument("--old", required=True, help="previous satellites.xml (missing file: first version)")
	ch.add_argument("--new", required=True, help="new satellites.xml; the reasons of removed lines come from satellites-retention.json "
		"next to it (scripts/satellites/keep_missing.py)")
	ch.add_argument("--provenance", help="satellites-provenance.json of the new file: which sources gave a transponder")
	ch.add_argument("--out", help="Markdown (default: standard output)")
	ch.add_argument("--json", help="machine-readable changes (docs/how-it-works/, satellites-changes.json)")
	ch.add_argument("--generated", help="date and time of the run in satellites-changes.json (default: now, UTC)")
	po = sub.add_parser("positions", help="check the orbital positions against ITU filings, CelesTrak objects and the "
		"operators' fleet lists (information only; a missing source is not checked)")
	po.add_argument("--satellites", required=True, help="satellites.xml to check")
	po.add_argument("--itu", help="ITU annexes workbook (sheet Annex 1A GSO) or the derived itu-filings.json")
	po.add_argument("--celestrak", help="CelesTrak GP data in JSON (GROUP=geo) or the derived geo-objects.json")
	po.add_argument("--operators", help="fleet lists (curated/satellites/operators.json)")
	po.add_argument("--fetched", help="index.json of scripts/satellites/positions_sources_cached.py (download dates and errors)")
	po.add_argument("--out", help="Markdown (default: standard output)")
	po.add_argument("--json", help="machine-readable result")
	kc = sub.add_parser("keep-changes", help="the changes files and CHANGES.md keep the last run that changed something "
		"(dvbgen/changes.py keep_last_run)")
	kc.add_argument("out", help="the results folder of this run")
	kc.add_argument("--previous", help="folder with previous-<file> of the previous run (results branch)")
	ar = sub.add_parser("arrange-report", help="move the Run section of a finished report up and add files and contents")
	ar.add_argument("report")
	ar.add_argument("--file", action="append", default=[], metavar="NAME=DESCRIPTION", help="a file to link at the top")
	ar.add_argument("--licence", help="licence line (Markdown) under the files")
	lo = sub.add_parser("left-out", help="collect the lines of the feeds that are not for the lists (dvbgen/left_out.py)")
	lo.add_argument("--feeds", required=True, metavar="DIR", help="the satellite feeds (inputs/feeds)")
	lo.add_argument("--network-feeds", metavar="DIR", help="the cable and terrestrial feeds (cables-terrestrial/sources.py unpack)")
	lo.add_argument("--out", required=True, metavar="PATH")
	rd = sub.add_parser("readmes", help="write the README.md files of the folders of a results folder (sources/, services/)")
	rd.add_argument("out")
	rp = sub.add_parser("report-pages", help="write the collected rows as reports/<kind>/<code>.md (dvbgen/report_pages.py)")
	rp.add_argument("out")
	sub.add_parser("run-info", help="run.json: the commit, run and sources of a results run (dvbgen/run_info.py)", add_help=False)
	sub.add_parser("attribution", help="docs/sources/attribution.md, or SOURCES.md of a results folder (dvbgen/attribution.py)",
		add_help=False)
	sub.add_parser("site", help="the website, change feeds and history series (dvbgen/site.py)", add_help=False)
	argv = sys.argv[1:] if argv is None else argv
	sub.add_parser("explain", help="is a line in the published lists, and why (not) (dvbgen/explain.py)", add_help=False)
	if argv[:1] == ["explain"]:
		from . import explain
		return explain.main(argv[1:])
	if argv[:1] == ["site"]:
		from . import site
		return site.main(argv[1:])
	if argv[:1] == ["attribution"]:
		from . import attribution
		return attribution.main(argv[1:])
	if argv[:1] == ["run-info"]:
		from . import run_info
		return run_info.main(argv[1:])
	args = parser.parse_args(argv)
	if args.command == "report-pages":
		from . import report_pages
		print(f"{len(report_pages.write(args.out))} report pages")
		return 0
	if args.command == "readmes":
		from . import readmes
		return readmes.main([args.out])
	if args.command == "left-out":
		from . import left_out
		return left_out.run(args.feeds, args.network_feeds, args.out)
	if args.command == "keep-changes":
		for name, own in changes.keep_last_run(args.out, args.previous).items():
			print(f"{name}: {'this run' if own else 'the last change of before, checked again'}")
		return 0
	if args.command == "arrange-report":
		with open(args.report, encoding="utf-8") as file:
			text = file.read()
		files = [tuple(f.split("=", 1)) for f in args.file if "=" in f]
		with open(args.report, "w", encoding="utf-8") as file:
			file.write(report.arrange(text, files, args.licence, details=os.path.dirname(os.path.abspath(args.report))))
		return 0
	if args.command == "feed":
		return run_feed(args)
	if args.command == "networks":
		return run_networks(args, parser)
	if args.command == "changes":
		return run_changes(args)
	if args.command == "positions":
		return run_positions(args)

	found, streams, weights, kinds, groups, scanned, accounts = [], [], {}, {}, {}, {}, {}
	for text in args.source:
		kind, name, path, weight = parse_source(text)
		weights[name] = weight
		kinds[name] = kind
		if kind == "lamedb" and "/" in name:
			groups[name] = "receivers"  # account/receiver: the receiver scans vote together, as one source
			scanned[name] = scan_date(path)
			key = folder_account(path)
			if key:
				accounts[name.split("/", 1)[0].lower()] = key
		if kind not in LOADERS:
			parser.error(f"unknown source type {kind} (known: {', '.join(sorted(LOADERS))})")
		# Cable and terrestrial lines (receiver uploads with the opt-in) go through the command networks.
		loaded = [o for o in load(kind, path, name) if o.delivery == SATELLITE]
		if kind == "lamedb" and "/" in name:  # the signal values of a receiver scan (description format 2)
			about = lamedb.description(path)
			if not lamedb.only_presence(about):
				signal.attach(loaded, signal.read(about), about.get("tuner") if isinstance(about, dict) else None)
		found += loaded
		if kind == "observations" and args.services:  # they only confirm channels, no list sees them
			streams += feed.read(path, name, statuses=(status.STREAM,))
	if args.receiver_si:
		texts = receiver_texts(args.source, args.trusted)
		if texts:
			found += texts
			weights[receiver_si.NAME], kinds[receiver_si.NAME] = args.receiver_si, "observations"
	try:
		fixes = read_corrections(args.corrections, SATELLITE, found, weights, kinds)
		joint = parse_joint(args.joint, weights)
	except ValueError as e:
		parser.error(str(e))
	refs = reference_positions(args.align_to, found)
	position_reference, previous, before, anchor_after = None, None, None, 0
	if args.celestrak or args.itu or args.previous:
		position_reference = gate.load(args.celestrak, args.itu, args.approved)
		if args.previous and os.path.exists(args.previous):
			before = satxml.read(args.previous)
			previous = {sat.position for sat in before}
			# The previous output keeps its precedence: it is the first reference when it is among --align-to.
			if args.align_to and args.align_to[0] == "file:" + args.previous and refs:
				anchor_after = 1
	try:
		trusted = trusted_accounts(args.trusted)
	except ValueError as e:
		parser.error(str(e))
	config = Config(weights=weights, min_sources=args.min_sources, single_source_weight=args.single_source_weight,
		kinds=kinds, groups=groups, joint=joint, corrections=fixes, trusted=trusted, scanned=scanned, accounts=accounts, reference_positions=refs or None, position_reference=position_reference,
		previous_positions=previous, anchor_after=anchor_after, tie_break=parse_tie_break(args.tie_break),
		confirm_only={s for s in args.confirm_only + [receiver_si.NAME] if s in weights},
		enough_alone={s for s in args.enough_alone if s in weights},
		signal_edge_db=args.signal_edge_db, signal_edge_factor=min(1.0, max(0.0, args.signal_edge_factor)),
		absence_margin_db=args.absence_margin_db, reception_min_accounts=max(3, args.reception_min_accounts))
	names = satellite_names(args.names_from, found) if args.names_from else None
	try:
		listed = names_file.read(args.names_file, "satellites")
	except ValueError as e:
		parser.error(str(e))
	result = combine(found, config, names, listed)
	if args.out:
		with open(args.out, "w", encoding="utf-8") as file:
			file.write(outputs.output_for("satellite").write(result.satellites))
		if before is not None:  # why its lines are gone, for scripts/satellites/keep_missing.py
			removals.write_missing(os.path.dirname(args.out), removals.of_satellites(result, config, before))
	text = report.markdown(result)
	if args.services:
		found_services = services.build(result, config, services.read_all(args.previous_services),
			remove_after_days=args.remove_after_days, deliveries={SATELLITE}, streams=streams)
		if found_services:
			services.write_all(found_services, args.services)
			text += "\n\n" + "\n".join(services.markdown(found_services))
	if args.per_source:
		written = persource.write_all(result, args.per_source, groups)
		# links relative to the report (sources/satellites/<source>.xml next to README.md)
		prefix = os.path.relpath(args.per_source, os.path.dirname(os.path.abspath(args.report))) if args.report else args.per_source
		text += "\n\n" + "\n".join(persource.markdown(written, prefix.replace(os.sep, "/").rstrip("/")))
	if args.report:
		with open(args.report, "w", encoding="utf-8") as file:
			file.write(text)
	else:
		print(text)
	if args.provenance:
		days = list_ages.of_satellites(result.clusters, result.config)
		provenance.write(args.provenance, provenance.with_days(provenance.satellites(result), lambda position: days.get(position, {})))
	if args.reception:
		data = signal.reception(result.clusters, config, date.today().isoformat())
		with open(args.reception, "w", encoding="utf-8") as file:
			json.dump(data, file, indent=1, ensure_ascii=False)
			file.write("\n")
		with open(os.path.splitext(args.reception)[0] + ".md", "w", encoding="utf-8") as file:
			file.write(signal.reception_markdown(data))
	return 0


def run_networks(args, parser):
	from . import joined_networks, network_report, networks, region_ids, regions
	found, weights, kinds, groups, scanned, accounts, out_of_band = [], {}, {}, {}, {}, {}, {}
	for text in args.source:
		kind, name, path, weight = parse_source(text)
		if kind not in LOADERS:
			parser.error(f"unknown source type {kind} (known: {', '.join(sorted(LOADERS))})")
		weights[name], kinds[name] = weight, kind
		if kind == "lamedb" and "/" in name:
			groups[name] = "receivers"
			scanned[name] = scan_date(path)
			key = folder_account(path)
			if key:
				accounts[name.split("/", 1)[0].lower()] = key
		found += [o for o in load(kind, path, name) if o.delivery == args.delivery]
		if LOADERS[kind] in (dtv_scan_tables.cable_observations, dtv_scan_tables.terrestrial_observations):
			out_of_band[name] = dtv_scan_tables.out_of_band(name, args.delivery)
	read_now = list(found)  # as the sources give it, for the age of their lists
	if scan_lists.NAME in weights and args.delivery == "terrestrial":
		found = scan_lists.without_others(found)
	if scan_lists.NAME in weights and args.delivery == "cable":
		from .official import feeds as official_feeds
		from .official import vote
		found = scan_lists.around(found, official_feeds.read_folder(args.feeds, args.delivery, out=lambda t: None) if args.feeds and vote.voting() else ())
	try:
		fixes = read_corrections(args.corrections, args.delivery, found, weights, kinds)
		joint = parse_joint(args.joint, weights)
	except ValueError as e:
		parser.error(str(e))
	try:
		trusted = trusted_accounts(args.trusted)
	except ValueError as e:
		parser.error(str(e))
	config = Config(weights=weights, kinds=kinds, groups=groups, joint=joint, corrections=fixes, trusted=trusted,
		scanned=scanned, accounts=accounts)
	try:
		listed = names_file.read(args.names_file, "networks")
		region_settings = regions.read(args.regions) if args.delivery == "terrestrial" else None
		joined = joined_networks.read(args.joined)
	except ValueError as e:
		parser.error(str(e))
	from . import bandlimits
	limits = None
	if args.band_limits:
		if args.delivery != "terrestrial":
			parser.error("--band-limits is for terrestrial only")
		try:
			limits = bandlimits.read(args.band_limits)
		except (OSError, ValueError) as e:
			parser.error(str(e))
	result = networks.combine(found, args.delivery, config, single_source_weight=args.single_source_weight)
	from .official import network_feed  # the kinds with feeds of official sources
	with_feeds = args.feeds and args.delivery in network_feed.DELIVERIES
	feed_section = run_network_feeds(args, found, result, config) if with_feeds else None
	if feed_section:
		result = feed_section["result"]
	# The old lists of a network that went into another one, while a feed gives that one
	joined = joined_networks.active(joined, result, feed_section["previews"] if feed_section and feed_section["on"] else ())
	joined_networks.apply(result, joined)
	# Lines above the broadcasting band of their country leave (through the retention below)
	band = bandlimits.apply(result, limits, feed_section["feeds"] if feed_section else (), date.today()) \
		if limits is not None else None
	# A complete, fresh official list makes the lines only the open lists give in its regions unconfirmed
	authority = None
	if feed_section:
		from .official import complete
		checked = complete.check(feed_section["previews"], feed_section["on"])
		authority = (checked, complete.apply(result, [f for f in checked if f["state"] == "used"]), complete.max_age())
	nets, kept, removed, previous, users = result.networks, [], [], None, None  # users: the list they have (changes.published())
	result_keys = {n.key for n in nets}
	regrouped = None  # Country list, area lists and main stations (dvbgen/regions.py)
	if region_settings and feed_section:
		used = [f for f in authority[0] if f["state"] == "used"] if authority else []
		regrouped = regions.regroup(result, [l for p in feed_section["previews"] for l in p["lines"]], region_settings,
			complete=used)
		nets = regrouped.networks
	proven = None  # DVB-T or DVB-T2 in the lists of a whole country only with evidence (dvbgen/list_systems.py)
	if args.delivery == "terrestrial":
		from . import list_systems
		proven = list_systems.apply(nets, result, regrouped.members if regrouped else None,
			[line for p in (feed_section or {}).get("previews", []) for line in p["lines"]])
		nets = proven.networks
	of_this_run = {n.key for n in nets}
	why = removals.Networks(result, nets, authority, band, regrouped)  # before the retention adds its lines
	last = removals.last_sources(args.previous, deliveries.get(args.delivery).folder, "network")
	try:
		now_key = region_ids.current_keys(region_ids.read_former(args.region_ids), of_this_run | result_keys)
	except ValueError as e:
		parser.error(str(e))
	held, unsettled = set(), {}
	if args.delivery == ATSC and with_feeds:
		from .official import guard, stationlists, vote
		voted = {p["feed"] for p in feed_section["previews"] if p["may_vote"]} if feed_section["on"] else set()
		unsettled = stationlists.unsettled(feed_section["feeds"], voted, guard.read_baseline(guard.BASELINE)) if vote.voting() else {}
		held = {key for country in unsettled for key in stationlists.of(country).keys()}
	waits = regions.waiting(region_settings, regrouped) if regrouped and feed_section and feed_section["on"] else set()
	new_state = {"format": 1, "updated": date.today().isoformat(), "remove_after_days": args.remove_after_days, "missing": []}
	if args.previous and os.path.exists(args.previous):
		state = {}
		if args.state and os.path.exists(args.state):
			with open(args.state, encoding="utf-8") as file:
				try:
					state = json.load(file)
				except ValueError:
					state = {}
		def list_of_before(path):  # a region under a former key is the same region: it gets the key of now, also in the state below
			nets = names_file.with_known_keys(networks.plain_names(outputs.output_for(args.delivery).read(path), args.delivery),
				regions.names_used(listed, regrouped), region_ids.plain_rows(region_ids.read_run(args.previous_regions)))
			for net in nets:
				net.key = now_key.get(net.key, net.key)
			return nets
		previous = list_of_before(args.previous)
		published = changes.published(args.previous)
		users = previous if published == args.previous else list_of_before(published)
		for entry in state.get("missing", []):
			entry["network"] = now_key.get(entry.get("network"), entry.get("network"))
		before_rule = list_systems.previous(previous, proven) if proven else previous
		if waits:
			nets, stay = regions.as_before(nets, before_rule, waits)
			held |= stay
			regrouped.notes += [f"{cc}: no official feed in this run, its regions stay as they were" for cc in
				sorted({networks.country_of(key) for key in stay})]
		nets, new_state, kept, removed = networks.retain(before_rule, nets, args.delivery, state, args.remove_after_days,
			date.today(), moved=regrouped.moved if regrouped else None, hold=held, last=last)
	unnamed = None
	if listed is not None:
		# the regions of a country that follow its official source keep the names of the source (dvbgen/regions.py)
		nets, unnamed = names_file.apply_networks(nets, regions.names_used(listed, regrouped))
		unnamed = {k: v for k, v in unnamed.items() if not regrouped or (k not in regrouped.generated
			and k[:2] not in regrouped.countries)}
		networks.unique_names(nets)
		nets.sort(key=networks.order_key)
	nets = networks.plain_names(nets, args.delivery)  # an open list can have the words of the channel plan in a name
	networks.unique_names(nets)
	if args.state_out:
		new_state["kept"], new_state["removed"] = kept, removed
		with open(args.state_out, "w", encoding="utf-8") as file:
			json.dump(new_state, file, indent=1, ensure_ascii=False)
			file.write("\n")
	if args.out:
		with open(args.out, "w", encoding="utf-8") as file:
			file.write(networks.write(args.delivery, networks.shown_names(nets, args.delivery)))
	new_ids, ids, before, leaving = None, {}, [], {n.key for n in nets} - of_this_run  # leaving: only there until the retention drops their last lines
	if args.regions_out and args.delivery in region_ids.DELIVERIES:
		if args.delivery == "terrestrial":
			kinds = dict(regrouped.kinds) if regrouped else {}
			for p in (feed_section or {}).get("previews", []):
				for line in p["lines"]:
					kinds.setdefault(line.network, ("site", p["source"], None))
		elif args.delivery == "cable":
			kinds = {n.key: ("provider", None, region_ids.country_of(n)) for n in nets}
		else:
			raise deliveries.unknown(args.delivery)
		before = region_ids.with_current_keys(region_ids.read_run(args.previous_regions), now_key)
		try:
			ids, new_ids = region_ids.assign(nets, region_ids.read(args.region_ids), kinds, before)
		except ValueError as e:
			parser.error(str(e))
		new_ids = [k for k in new_ids if k not in leaving]
		region_ids.write(args.regions_out, networks.shown_names(nets, args.delivery), ids, regrouped.members if regrouped else None, kept=leaving,
			what=deliveries.get(args.delivery).filename,
			moved={**(regrouped.moved if regrouped else {}), **{old: [into] for old, into in joined.items()}}, previous=before)
	if args.changes_json or args.changes_md:
		from . import network_changes as netchanges
		first = None if users is not None else (len(nets), sum(len(n.transponders) for n in nets))
		left = removals.Regions(why, last, removed, ids, before, nets, leaving, put_back=previous if users is not previous else None)
		entries = netchanges.compare(users, nets, args.delivery, left) if users is not None else []
		if args.changes_json:
			generated = args.generated or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
			with open(args.changes_json, "w", encoding="utf-8") as file:
				json.dump(netchanges.as_json(entries, args.delivery, first, generated), file, indent=1, ensure_ascii=False)
				file.write("\n")
		if args.changes_md:
			with open(args.changes_md, "a", encoding="utf-8") as file:
				file.write("\n" + netchanges.markdown(entries, args.delivery, first))
				note = regions.changes_note(regrouped, users) if regrouped else ""
				if note:
					file.write("\n" + note)
	try:
		recorded = list_ages.read(args.list_dates) if args.list_dates else None
	except (OSError, ValueError) as e:
		print(f"::warning::the days of the open lists can not be read, they are \"not known\": {e}", file=sys.stderr)
		recorded = None
	ages = list_ages.of_networks(read_now, feed_section["feeds"] if feed_section else (), deliveries.get(args.delivery).folder,
		recorded).of_result(result, nets, regrouped)
	if args.provenance:
		provenance.write(args.provenance, provenance.with_days(provenance.networks(result, networks.shown_names(nets, args.delivery), kept, regrouped, proven), ages.known))
	# the feeds of official sources that voted get their own file too (their terms and attribution)
	voted_feeds = feed_section["sources"] if feed_section else None
	written = networks.write_per_source(result, args.per_source, extra=voted_feeds) if args.per_source else None
	found_services = None
	if args.services and deliveries.get(args.delivery).uploads:  # services come from receivers
		found_services = services.build(result, result.config, services.read_all(args.previous_services),
			remove_after_days=args.remove_after_days, deliveries={args.delivery})
		if found_services:
			services.write_all(found_services, args.services)
	result.networks = nets
	text = network_report.section(network_report.Made(result, kept, removed, args.remove_after_days, per_source=written,
		sources_folder=os.path.basename(os.path.dirname(args.per_source.rstrip("/"))) if args.per_source else "sources",
		services=found_services, unnamed=unnamed, names_listed={e["key"] for e in listed or []}, voted_feeds=voted_feeds,
		out_of_band=out_of_band, feeds=feed_section, unsettled=unsettled, band=band, band_limits=args.band_limits,
		complete=authority, regrouped=regrouped, systems=proven, new_ids=new_ids, region_ids=args.region_ids, ages=ages))
	if args.report:
		with open(args.report, "a", encoding="utf-8") as file:
			file.write("\n" + text + "\n")
	else:
		print(text)
	return 0


def run_network_feeds(args, found, result, config):
	"""The cable or terrestrial feeds of official sources (--feeds, dvbgen/official/vote.py): what each would change,
	and, with the setting CABLES_TERRESTRIAL_FEEDS_VOTE on, the result with the feeds that remove nothing."""
	from dataclasses import replace as replace_config
	from . import networks
	from .official import feeds as official_feeds
	from .official import vote
	feeds = official_feeds.read_folder(args.feeds, args.delivery, out=lambda t: print(t, file=sys.stderr))
	voters, atsc3 = feeds, set()
	if args.delivery == ATSC:
		from .official import guard, usstates
		atsc3 = usstates.atsc3_only(official_feeds.read_folder(args.feeds, ATSC, out=lambda t: None, statuses=None),
			guard.read_baseline(guard.BASELINE))
		voters = usstates.without(feeds, atsc3)

	def combine_with(observations, cfg):
		return networks.combine(observations, args.delivery, cfg, single_source_weight=args.single_source_weight)

	previews, extra, weights = vote.plan(found, result, voters, args.delivery, config, combine_with)
	if args.delivery == "terrestrial" and scan_lists.NAME in config.weights:
		extra = scan_lists.without_others(extra)
	on, note = vote.voting(), None
	if on and extra:
		cfg = replace_config(config, weights={**config.weights, **weights}, kinds={**config.kinds, **{n: vote.KIND for n in weights}})
		voted = combine_with(found + extra, cfg)
		if vote.difference(result.networks, voted.networks)["removed"]:
			note = "The feeds together would remove lines: none of them voted in this run."
			on = False
		else:
			result = vote.unattribute(voted, previews)
	elif on:
		on, note = False, "No feed may vote in this run (none, or each would remove lines)." if feeds else None
	sources = vote.feed_sources(previews) if on else {}
	return {"result": result, "previews": previews, "on": on, "note": note, "sources": sources, "feeds": feeds, "atsc3": atsc3}


def run_changes(args):
	text, data = changes.run(args.old, args.new, args.provenance, args.generated,
		os.path.join(os.path.dirname(args.new), "satellites-retention.json"))
	if args.out:
		with open(args.out, "w", encoding="utf-8") as file:
			file.write(text)
	else:
		print(text, end="")
	if args.json:
		with open(args.json, "w", encoding="utf-8") as file:
			json.dump(data, file, indent=1, ensure_ascii=False)
			file.write("\n")
	return 0


def run_positions(args):
	text, data = positions.run(args.satellites, args.itu, args.celestrak, args.operators, args.fetched)
	if args.out:
		with open(args.out, "w", encoding="utf-8") as file:
			file.write(text)
	else:
		print(text, end="")
	if args.json:
		with open(args.json, "w", encoding="utf-8") as file:
			json.dump(data, file, indent=1, ensure_ascii=False)
			file.write("\n")
	return 0


def run_feed(args):
	kind, name, path, _ = parse_source(args.source)
	if kind not in LOADERS:
		print(f"unknown source type {kind} (known: {', '.join(sorted(LOADERS))})", file=sys.stderr)
		return 2
	found = load(kind, path, name)
	feed.write(args.out, found, name, args.generated or datetime.now(timezone.utc).strftime("%Y-%m-%d"), args.weight_hint)
	print(f"{len(found)} observations from {name} written to {args.out}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
