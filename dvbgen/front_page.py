"""The front page of the results branch and the pages of reports/ that are about a whole run.

	python3 -m dvbgen.front_page OUT --open DIR [--feeds DIR]

the last command of scripts/results/compare.sh. OUT/README.md is then the text report the other commands added to, with a
## heading per subject. This module divides it over the pages below and writes the front page in its place:

	README.md                 the lists, every format, where to find what, what needs attention, a link to every country
	reports/README.md         every country and position with its numbers
	reports/<kind>.md         one kind of list: its numbers, then the text of the report about that kind
	reports/sources.md        what every source delivered, then the text about the feeds of official sources
	reports/run.md            the section "Run": settings, weights and exports (scripts/results/monitor.py adds the load)

Where a section goes follows from its heading (page_of()). Every number comes from the files of the run: the lists, the
changes files, the retention state, the rows of the report pages (dvbgen/report_pages.py) and the sources
(dvbgen/run_info.py). A file or part that is not there is left out of the page; it never stops the run. "Needs attention"
(attention()) is worked out from the same data, nothing in it is written by hand. Receivers are never named here.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import changes, checks, deliveries, layout, provenance, report_pages, run_info
from .formats import registry as formats
from .markdown_text import escape
from .model import ATSC
from .official import vote

OLD_DAYS = 14  # a source that was read longer ago needs attention
SHOWN = 8  # names in a row of "Needs attention"; reports/sources.md has all of them
POPULAR = ("13.0e", "19.2e", "28.2e")  # the positions the front page links itself
TITLES = {"satellites": "satellites", "cables": "cable", "terrestrial": "terrestrial", "atsc": "ATSC"}
# pages of reports/ that another command writes -> the text of the link to them
OTHER_PAGES = {"completeness.md": "how complete the lists are",
	"satellites-positions.md": "are the positions real", "satellites-reception.md": "reception of the satellites"}
REFERENCES = ("itu", "celestrak")  # the data of the position check (dvbgen/run_info.py): no source of lines
SOURCES, RUN = "sources", "run"  # the pages that are of no kind of list


@dataclass
class Kind:
	"""The numbers of one list."""
	folder: str
	entries: int
	lines: int
	change: str = "-"  # the last change, short
	waiting: list = field(default_factory=list)  # the lines the retention keeps for now: [[day it was missing]]
	remove_after: int = 0
	findings: list = field(default_factory=list)  # of the checks of the list


@dataclass
class Source:
	"""A source of one or more lists in this run."""
	name: str
	lists: list
	read: str = None  # the day
	delivered: bool = True
	official: bool = False  # a feed of an official source
	country: str = ""
	title: str = ""
	page: str = ""
	networks: int = 0  # official sources: what the feed has for the lists
	lines: int = 0
	silent: str = None  # official sources: why it does not vote in this run
	counted: bool = True  # other sources: False when no line of it was counted (weight 0, or the same file as another list)
	version: str = ""


@dataclass
class Run:
	kinds: dict  # {folder: Kind}, only the lists of this run
	sources: list
	places: dict  # report_pages.listed()
	rows: dict  # report_pages.pages()
	origins: dict  # {(kind, code): Counter({source: lines})}
	today: date
	voting: bool = True  # the official sources may vote (dvbgen/official/vote.py)
	positions: dict = field(default_factory=dict)  # {status: number of positions} of the position check
	completeness: bool = False  # the page about it is there (dvbgen/completeness.py)
	formats: tuple = ()  # the formats of this run (dvbgen/formats/registry.py)


# --- reading the run ---

def _json(path):
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			data = json.load(f)
	except (OSError, ValueError):
		return {}
	return data if isinstance(data, dict) else {}


def read_run(out, open_dir="open", feeds_dir="inputs/feeds"):
	kinds = {}
	for d in deliveries.DELIVERIES:
		entries = report_pages.read_list(out, d.folder)
		if entries is None:
			continue
		state = _json(report_pages.file_of(out, f"{d.folder}-retention.json"))
		kinds[d.folder] = Kind(d.folder, len(entries), sum(len(e.transponders) for e in entries),
			last_change(_json(report_pages.file_of(out, f"{d.folder}-changes.json")), d.folder),
			[m.get("days") or [] for m in state.get("missing") or []],
			state.get("remove_after_days") or 0,
			checks.check_networks(entries, d.key) if d.networks else checks.check(entries))
	voting = vote.voting()
	made = run_info.of_run()["generated"]
	return Run(kinds, _sources(out, kinds, open_dir, feeds_dir, voting), report_pages.listed(out), report_pages.pages(),
		_origins(out, kinds), date.fromisoformat(made[:10]), voting,
		Counter(p.get("status") for p in _json(report_pages.file_of(out, "satellites-positions.json")).get("positions") or []),
		os.path.exists(report_pages.file_of(out, "completeness.md")),
		tuple(f for f in formats.FORMATS if (os.path.isdir(os.path.join(out, f.name)) if f.make else kinds)))


def last_change(data, kind):
	"""The last change of a list in a few words, of its changes file: "this run: 2 providers removed"."""
	if not changes.has_changes(data):
		return "-"
	when = "this run" if changes.from_this_run(data) else data["generated"][:10]
	if data.get("first_version"):
		return f"{when}: first version"
	c = Counter({k: v for k, v in data["counts"].items() if isinstance(v, int)})
	if deliveries.by_folder(kind).networks:
		n = {"new": c["new_networks"], "removed": c["removed_networks"]}
		n["changed"] = c["networks"] - n["new"] - n["removed"]
		said = [f"{report_pages.amount(v, kind)} {what}" for what, v in n.items() if v > 0]
	else:
		said = [f"{report_pages.amount(c[what + '_transponders'], kind, 'line')} {what}" for what in ("new", "removed", "changed")
			if c[what + "_transponders"]] or [f"{c['satellites']} satellites renamed"]
	return f"{when}: {', '.join(said)}"


def _origins(out, kinds):
	"""How many lines of a place each source gives, of the provenance files. Receiver scans are one source."""
	found = {}
	for kind in kinds:
		for e in provenance.read(report_pages.file_of(out, provenance.file_name(kind))) or provenance.of_results(out, kind):
			if e.get("network"):
				code = report_pages.code_of(e["network"])
			elif e.get("frequency"):
				code = report_pages.satellite_code(e["position"], e["frequency"])
			else:
				continue
			names = {"receiver scans" if "/" in s or s.startswith("receiver scans") else s for s in e.get("sources") or ()}
			found.setdefault((kind, code), Counter()).update(names)
	return found


def _sources(out, kinds, open_dir, feeds_dir, voting):
	"""Every source of the lists that this run made."""
	from .official import registry
	out_, feeds = [], _feeds(open_dir, kinds)
	for s in run_info.sources_of(open_dir, feeds_dir):
		lists = [k for k in s["lists"] if k in kinds]
		if not lists:
			continue
		one = Source(s["name"], lists, s.get("read"), s.get("state") != run_info.NOT_DELIVERED,
			version=f"commit {s['commit'][:8]}" if s.get("commit") else f"SHA-256 {s['sha256'][:8]}" if s.get("sha256") else "")
		known = registry.BY_NAME.get(one.name)
		if known is not None:
			one.official, one.title, one.page = True, known.title, known.page
			one.country = known.country
			lines = feeds.get(one.name, [])
			one.networks, one.lines = len({line.network for line in lines}), len(lines)
			if one.delivered:
				one.silent = _why_silent(out, one, known, lines, voting)
		elif one.name not in REFERENCES:
			one.counted = any(os.path.exists(os.path.join(out, layout.SOURCES, k, one.name + ".xml")) for k in lists)
		out_.append(one)
	return out_


def _feeds(open_dir, kinds):
	"""{official source: the lines of its feed}"""
	from .official import feeds
	folder = os.path.join(open_dir, "network-feeds")
	return {os.path.splitext(os.path.basename(path))[0]: lines for d in deliveries.NETWORKS if d.folder in kinds
		for path, _header, lines in feeds.read_folder(folder, d.key, out=lambda text: None)} if os.path.isdir(folder) else {}


def _why_silent(out, source, known, lines, voting):
	"""Why an official source that was read does not vote; None when it votes. A source that voted has a file of its own in
	sources/<kind>/ (dvbgen/networks.py write_per_source); the reasons are those of vote.plan()."""
	folder = os.path.join(out, layout.SOURCES, source.lists[0])
	if os.path.exists(os.path.join(folder, source.name + ".xml")):
		return None
	if not voting:
		return "official sources do not vote in this run"
	if not lines:
		return "nothing in it for the lists"
	if known.delivery == ATSC:
		from .official import guard
		if known.feed not in guard.read_baseline(guard.BASELINE):
			return "no lower limit for its number of lines yet"
	return "it would remove lines"


# --- needs attention ---

def _names(names):
	names = sorted(names)
	return ", ".join(names[:SHOWN]) + (f" and {len(names) - SHOWN} more" if len(names) > SHOWN else "")


def _named(source, sources):
	"""The name of a source, with its list when the same name is a source of several lists."""
	same = [s for s in sources if s.name == source.name]
	return source.name if len(same) == 1 else f"{source.name} ({', '.join(source.lists)})"


def attention(run):
	"""[(what, since, effect)] of this run that somebody should look at."""
	rows = []
	gone = [s for s in run.sources if not s.delivered]
	for official, effect in ((True, "their countries rest on other sources"), (False, "this run went without them")):
		names = [_named(s, run.sources) for s in gone if s.official == official]
		if names:
			rows.append((f"{_names(names)}: not delivered", "-", effect))
	limit = (run.today - timedelta(days=OLD_DAYS)).isoformat()
	old = [s for s in run.sources if s.delivered and s.read and s.read < limit]
	if old:
		rows.append((f"{_names(_named(s, run.sources) for s in old)}: last read more than {OLD_DAYS} days ago",
			min(s.read for s in old), "changes since then are not in the lists"))
	silent = {}
	for s in run.sources:
		if s.silent:
			silent.setdefault(s.silent, []).append(s.name)
	for why, names in sorted(silent.items()):
		rows.append((f"{_names(names)}: read, but {'does' if len(names) == 1 else 'do'} not vote ({why})", "-", "none on the lists"))
	for kind, k in run.kinds.items():
		found = {level: [f.text for f in k.findings if f.level == level] for level in ("error", "warning")}
		for level, texts in found.items():
			if texts:
				text = escape(texts[0]) if len(texts) == 1 else f"{len(texts)} {level}s in the check of [{kind}.xml](reports/{kind}.md)"
				rows.append((text, "-", "none, a warning" if level == "warning" else "nothing is published"))
	from .positions import NO_OBJECT
	if run.positions.get(NO_OBJECT):
		rows.append((f"{run.positions[NO_OBJECT]} positions [without an active satellite](reports/satellites-positions.md)", "-",
			"none, a warning"))
	waiting = {k.folder: k.waiting for k in run.kinds.values() if k.waiting}
	if waiting:
		total = sum(map(len, waiting.values()))
		first = min((d for w in waiting.values() for days in w for d in days), default="-")
		each = ", ".join(f"{len(w)} {deliveries.by_folder(f).title if f == 'atsc' else deliveries.by_folder(f).key}" for f, w in waiting.items())
		days = max(run.kinds[f].remove_after for f in waiting)
		rows.append((f"{total} line{'s wait' if total != 1 else ' waits'} to be removed: {each}", first,
			f"{'they leave' if total != 1 else 'it leaves'} after {days} days without a source"))
	missing = [d.filename for d in deliveries.DELIVERIES if d.folder not in run.kinds]
	if missing:
		rows.append((f"{', '.join(missing)}: not made in this run", "-", "not on this branch now"))
	return rows


# --- the pages ---

def title(lists):
	"""The first line of the front page, for the lists of a run (file names)."""
	names = [TITLES[d.folder] for d in deliveries.DELIVERIES if d.filename in lists]
	return "# DVB lists" + (": " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]) if names else "")


def _table(head, rows, numbers=()):
	"""The lines of a table; numbers: the columns that are aligned right."""
	return ["| " + " | ".join(head) + " |", "|" + "|".join("---:" if h in numbers else "---" for h in head) + "|"] \
		+ ["| " + " | ".join(map(str, r)) + " |" for r in rows]


def _label(kind, code):
	if code == report_pages.NO_COUNTRY and deliveries.by_folder(kind).networks:
		return "any country"
	return code.upper()


def _formats(run):
	"""The section with every format of the run: a new one of the register is in it by itself."""
	rows = [(f"[{escape(f.title)}]({f.folder}/)", f.use if f.use.startswith("channels.conf") else f.use[0].upper() + f.use[1:],
		f"[{f.archive}]({f.folder}/{f.archive})" if f.archive else "the files above") for f in run.formats]
	return ["## Formats", "", "The same lists for other receivers, programs and meters. What is in each folder: [formats/](formats/README.md).", "",
		*_table(("Format", "What for", "All in one file"), rows), ""] if rows else []


def _positions(run):
	return sum(k == "satellites" for k, _ in run.places)


def _entries(run, kind):
	"""How much is in a list: "174 providers". A position with two bands is two satellites in satellites.xml: "211 satellites at
	147 positions"."""
	n = run.kinds[kind].entries
	if deliveries.by_folder(kind).networks:
		return report_pages.amount(n, kind)
	return f"{report_pages.amount(n, kind, 'satellite')} at {report_pages.amount(_positions(run), kind)}"


def front_page(run):
	repo = run_info.repository()
	lines = [title([f"{k}.xml" for k in run.kinds]), "", run_info.made_line(),
		"These lists tell a receiver where to search for channels. They are made from open lists, official sources and receiver scans.", "",
		*_table(("List", "Entries", "Lines", "Last change"),
			[(f"[{k}.xml]({layout.ENIGMA2}/{k}.xml)", _entries(run, k), v.lines, v.change)
				for k, v in run.kinds.items()]), "",
		f"What changed: [CHANGES.md](CHANGES.md). Every older version: the [history]({repo}/tree/history) branch.", "",
		*_formats(run), "## I am looking for...", "",
		*_table(("Question", "Go to"), (
			("the list for my receiver, program or meter", "[Formats](#formats)" if run.formats else "[formats/](formats/)"),
			("everything about my country or satellite", "the links below, or [reports/](reports/README.md)"),
			("why a line is in the list, or not", "the report of that country or position"),
			("which source gave a value", "[provenance/](provenance/)"),
			*([("how complete the lists are", "[reports/completeness.md](reports/completeness.md)")] if run.completeness else []),
			("where a removed region went", "[CHANGES.md](CHANGES.md)"),
			("who the sources are, and their terms", "[SOURCES.md](SOURCES.md)"),
			("how to report a mistake", f"[open an issue]({repo}/issues/new/choose)"))), "",
		"## Needs attention", ""]
	rows = attention(run)
	lines += [*_table(("What", "Since", "Effect"), rows)] if rows else ["Nothing in this run."]
	errors = sum(f.level == "error" for k in run.kinds.values() for f in k.findings)
	lines += ["", f"{'No' if not errors else errors} error{'' if errors == 1 else 's'} in the checks of this run. "
		"More: [the run](reports/run.md) · [the sources](reports/sources.md).", "", "## Per country", ""]
	for d in deliveries.NETWORKS:
		codes = [c for k, c in run.places if k == d.folder]
		if codes:
			lines.append(f"- **{d.title}**: " + " · ".join(f"[{_label(d.folder, c)}](reports/{d.folder}/{c}.md)" for c in codes)
				+ f" ({len(codes)})")
	positions = [c for k, c in run.places if k == "satellites"]
	if positions:
		lines.append("- **Satellite**: " + " · ".join([f"[{c.upper()}](reports/satellites/{c}.md)" for c in POPULAR if c in positions]
			+ [f"[all {len(positions)}](reports/README.md#satellite)"]))
	return "\n".join(lines + ["", "Per list: " + " · ".join(f"[{TITLES[k]}](reports/{k}.md)" for k in run.kinds), "",
		"## Licence", "", "[GPL-2.0-or-later](LICENSE) for what this project makes. Files in [sources/](sources/) keep the terms of their source."]) + "\n"


def _page(heading, about, body):
	return "\n".join([f"# {heading}", "", run_info.made_line(), "", about, "", *body]).rstrip("\n") + "\n"


COUNTED = {"disagree": "Sources disagree", "left_out": "Not in the list",
	"kept": "Waiting", "check": "To check"}  # part of a page (report_pages.PARTS) -> the column with its number of rows


def signpost(run, out):
	"""reports/README.md: every country and position of every list."""
	own = [f"[{TITLES[k]}]({k}.md)" for k in run.kinds] + ["[the sources](sources.md)", "[the run](run.md)"]
	own += [f"[{text}]({name})" for name, text in OTHER_PAGES.items() if os.path.exists(report_pages.file_of(out, name))]
	body = ["About the whole list: " + " · ".join(own), ""]
	for kind in run.kinds:
		d = deliveries.by_folder(kind)
		counted = [p for p in COUNTED if any(k == kind and p in parts for (k, _), parts in run.rows.items())]
		numbers = ("Lines", d.units.capitalize(), *COUNTED.values())
		head = ("Country" if d.networks else "Position", "Satellites" if not d.networks else d.units.capitalize(),
			"Lines", *(COUNTED[p] for p in counted), "Lines per source")
		rows = []
		for (k, code), place in run.places.items():
			if k == kind:
				parts = run.rows.get((kind, code), {})
				given = sorted(run.origins.get((kind, code), {}).items(), key=lambda x: (-x[1], x[0]))
				rows.append((f"[{_place_name(kind, code)}]({kind}/{code}.md)",
					place.entries if d.networks else ", ".join(map(escape, place.names)), place.lines,
					*(len(parts[p].rows) if p in parts else 0 for p in counted), ", ".join(f"{escape(n)} {c}" for n, c in given) or "-"))
		body += [f"## {d.title}", "", *_table(head, rows, numbers if d.networks else ("Lines", *COUNTED.values())), ""]
	return _page("Reports", "Every country and every orbital position of the lists, each with a page of its own that says why its "
		"lines are there.", body)


def _place_name(kind, code):
	if not deliveries.by_folder(kind).networks:
		return code.upper()
	if code == report_pages.NO_COUNTRY:
		return "any country"
	return report_pages.title(kind, code).split(", ", 1)[1]


def kind_page(run, kind, text):
	k, d = run.kinds[kind], deliveries.by_folder(kind)
	totals = Counter()
	for (one, _), parts in run.rows.items():
		if one == kind:
			totals.update({p: len(part.rows) for p, part in parts.items()})
	entries = [(d.units.capitalize(), k.entries)] if d.networks else [("Satellites, one per band of a position", k.entries),
		("Orbital positions", _positions(run))]
	rows = [*entries, ("Lines", k.lines), ("Last change", k.change),
		("Lines that wait to be removed", len(k.waiting))]
	rows += [(COUNTED[p] + ", rows on the pages", totals[p]) for p in COUNTED if totals[p]]
	body = [f"[The list](../{layout.ENIGMA2}/{d.filename}) · [what changed](../CHANGES.md) · "
		f"[every {'country' if d.networks else 'position'}](README.md#{d.title.lower()})", "", *_table(("What", "Now"), rows), "", *text]
	return _page(f"{d.title} ({d.filename})", f"How {d.filename} was made in this run: its sources, the checks and what the numbers "
		"mean.", body)


def _state(s):
	return "not delivered" if not s.delivered else f"does not vote: {s.silent}" if s.silent else "votes"


def sources_page(run, text):
	body = []
	official = [s for s in run.sources if s.official]
	if official:
		body += ["## Official sources", "", *_table(("Source", "Country", "List", "Last read", "Regions or providers", "Lines", "In this run"),
			[(f"[{escape(s.name)}]({s.page})", s.country, f"{s.lists[0]}.xml", s.read or "-", s.networks if s.delivered else "-",
				s.lines if s.delivered else "-", _state(s)) for s in official], ("Regions or providers", "Lines")), ""]
	other = [s for s in run.sources if not s.official]
	body += ["## Open lists, feeds and references", "", *_table(("Source", "Lists", "Last read", "Version", "In this run"),
		[(escape(s.name), ", ".join(f"{k}.xml" for k in s.lists), s.read or "-", s.version or "-", "not delivered" if not s.delivered
			else "used" if s.counted else "not counted (weight 0, or the same file as another list)") for s in other]), "", *text]
	return _page("Sources", "What every source delivered to this run and whether it counts; their terms and attribution are in "
		"[SOURCES.md](../SOURCES.md).", body)


def run_page(text):
	return _page("The run", "How this run was made: the settings, the weight of every source, the exports to other formats and the "
		"load of the project.", text)


# --- the text report ---

OFFICIAL = re.compile(r"^## .* feeds of official sources\b")


def kind_of(heading):
	"""The kind of list a heading is about: the file it names, else the kind it starts with, else satellites (their
	sections do not name a kind)."""
	for d in deliveries.DELIVERIES:
		if re.search(rf"(?<![\w.-]){re.escape(d.filename)}(?![\w.-])", heading):
			return d.folder
	words = heading.lstrip("# ").lower()
	for d in deliveries.NETWORKS:
		if words.startswith((d.key, f"official {d.key}")):
			return d.folder
	return "satellites"


def page_of(heading):
	"""The page a ## section goes to: a kind of list, SOURCES or RUN."""
	if re.match(r"^## Run\b", heading):
		return RUN
	return SOURCES if OFFICIAL.match(heading) else kind_of(heading)


def divide(text):
	"""{page: [the text of its sections, for a file in reports/]} of the text report."""
	out = {}

	def put(page, part):
		out.setdefault(page, []).append(layout.relink(part.strip("\n"), "", report_pages.FOLDER, {}) + "\n")
	head, *sections = re.split(r"(?m)^(?=## )", text)
	head = re.sub(r"\A# [^\n]*\n", "", head).strip("\n")
	if head:
		put("satellites", head)
	for section in sections:
		heading = section.split("\n", 1)[0]
		first, *parts = re.split(r"(?m)^(?=### )", section)
		if OFFICIAL.match(heading):  # the parts below it are about the list, added after it
			put(SOURCES, first)
			for part in parts:
				put(kind_of(part.split("\n", 1)[0]), "##" + part.lstrip("#"))
		else:
			put(page_of(heading), section)
	return out


def _add_made(path):
	"""Put the line with the time and commit of the run below the title of a page another command wrote."""
	if not os.path.exists(path):
		return
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		head, _, rest = f.read().partition("\n")
	if head.startswith("# ") and not re.match(r"\n*Made \d{4}-", rest):
		with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write(f"{head}\n\n{run_info.made_line()}\n\n" + rest.lstrip("\n"))


def write(out, open_dir="open", feeds_dir="inputs/feeds"):
	"""Write the pages of the run in OUT. -> [published path]."""
	path = os.path.join(out, "README.md")
	text = ""
	if os.path.exists(path):
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			text = f.read()
	parts, run = divide(text), read_run(out, open_dir, feeds_dir)
	made = {"reports/README.md": signpost(run, out), "reports/sources.md": sources_page(run, parts.get(SOURCES, [])),
		"reports/run.md": run_page(parts.get(RUN, []))}
	made.update({f"reports/{kind}.md": kind_page(run, kind, parts.get(kind, [])) for kind in run.kinds})
	made["README.md"] = front_page(run)
	for name in OTHER_PAGES:
		_add_made(report_pages.file_of(out, name))
	os.makedirs(os.path.join(out, report_pages.FOLDER), exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	for name, page in made.items():
		with open(os.path.join(out, *name.split("/")), "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write(page)
	return list(made)


def main(argv):
	parser = argparse.ArgumentParser(prog="python3 -m dvbgen.front_page")
	parser.add_argument("out")
	parser.add_argument("--open", default="open")
	parser.add_argument("--feeds", default="inputs/feeds")
	a = parser.parse_args(argv)
	print(f"{len(write(a.out, a.open, a.feeds))} pages of the run")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
