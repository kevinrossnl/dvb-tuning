"""The report pages: one Markdown page per country of a list and per orbital position, reports/<kind>/<code>.md.

A run is several processes (combine, a networks command per kind, the checks). Each adds the rows it knows and the pages
are written once, at the end:

	add(kind, code, part, columns, rows)   any part of the generator, in any process of the run
	python3 -m dvbgen report-pages OUT     scripts/results/compare.sh, when every row is there: OUT/reports/<kind>/

kind: the folder of the list ("satellites", "cables", "terrestrial", "atsc"). code: the country of a network key in small
letters ("nl", "xx" without a country; code_of()) or the real position ("19.2e"; satellite_code()). part: a key of
PARTS; it gives the heading and the place on the page, not the order of the calls. columns: the headings of the table;
rows: a sequence of values per row. A value is shown as it is (escaped), a Markdown value (a link, bold) as Markdown. No limit and no
"and 12 more": every row is added, the heading has their number. Rows added to one part in several calls are one table
in the order of the calls, so the columns must be the same each time.

Names are the same on every page: network_name("Hannington", "GB-hannington"), position_name(-8, 12399000).

write() makes a page for every country and position of the published lists, also without rows, so a link to one always
works: when it was made, from which commit, how much the list has there (listed()), the links to the list and to the
origin of its values, and the parts that have rows.

The rows wait in the folder of the environment variable DVBGEN_REPORT_PAGES (compare.sh makes it), one file per kind.
Without that variable add() checks its arguments and keeps nothing, so a command run by hand needs no folder. In a test:

	with report_pages.collecting(tmp_path):
		...
		assert report_pages.collected("cables", "nl")["differences"].rows == [...]
"""
import json
import os
import posixpath
import re
from contextlib import contextmanager
from dataclasses import dataclass, field

from . import deliveries, layout, run_info
from .markdown_text import escape

ENV = "DVBGEN_REPORT_PAGES"
FOLDER = "reports"
# part -> heading, in the order of the page. None: the units of the kind ("Providers").
PARTS = {
	"overview": None,
	"disagree": "Sources disagree",
	"left_out": "Not in the list",
	"kept": "Waiting to be removed",
	"check": "Check these lines",
}
COUNTRY = re.compile(r"[a-z]{2}")
POSITION = re.compile(r"\d{1,3}\.\d[ew]")
NO_COUNTRY = "xx"  # the code of dvbgen/countries.py NO_COUNTRY


class Markdown(str):
	"""A value that is Markdown already: the caller escaped what came from a source."""


@dataclass
class Part:
	columns: tuple
	rows: list = field(default_factory=list)


# --- codes and names ---

def code_of(key):
	"""The code of the page of a network: "NL-ziggo" -> "nl", "XX-default" -> "xx"."""
	return str(key).split("-", 1)[0].lower()


def satellite_code(position, frequency):
	"""The code of the page of a satellites.xml position (tenths, with enigma2's own position for C band) and a frequency
	in kHz on it: the real position, so 382 (Ku) and 383 (C) are both "38.2e"."""
	from .checks import degrees
	from .gate import real_tenths
	return degrees(real_tenths(position, frequency)).lower()


def network_name(name, key):
	"""Hannington (GB-hannington)"""
	return f"{name} ({key})"


def position_name(position, frequency):
	"""0.8W Ku (-8): the real position, the band, and between the brackets the position enigma2 knows."""
	from .checks import degrees
	from .gate import real_tenths
	from .model import band
	return f"{degrees(real_tenths(position, frequency))} {band(frequency)} ({position})"


# --- adding ---

def _check(kind, code, part, columns, rows):
	wanted = COUNTRY if deliveries.by_folder(kind).networks else POSITION
	if not wanted.fullmatch(str(code)):
		raise ValueError(f"{kind}: {code!r} is no code of a page")
	if part not in PARTS:
		raise ValueError(f"{part!r} is no part of a page (known: {', '.join(PARTS)})")
	if not columns or isinstance(columns, str):
		raise ValueError(f"{kind}/{code} {part}: columns must be a list of headings")
	for row in rows:
		if isinstance(row, str) or len(row) != len(columns):
			raise ValueError(f"{kind}/{code} {part}: {row!r} does not have the {len(columns)} values of the columns")


def _keep(value):
	return {"md": str(value)} if isinstance(value, Markdown) else str(value) if value is not None else "-"


def add(kind, code, part, columns, rows):
	"""Add rows to a part of a page (see the module text). Without rows nothing happens: an empty part is left out."""
	columns, rows = list(columns) if not isinstance(columns, str) else columns, [r if isinstance(r, str) else list(r) for r in rows]
	_check(kind, code, part, columns, rows)
	folder = os.environ.get(ENV)
	if not rows or not folder:
		return
	line = json.dumps({"code": code, "part": part, "columns": columns, "rows": [[_keep(v) for v in r] for r in rows]},
		ensure_ascii=False)
	with open(os.path.join(folder, f"{kind}.jsonl"), "a", encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a checked kind
		f.write(line + "\n")


@contextmanager
def collecting(folder):
	"""Keep what add() gets in this folder (tests, and a caller without compare.sh)."""
	before = os.environ.get(ENV)
	os.environ[ENV] = str(folder)
	try:
		yield
	finally:
		if before is None:
			del os.environ[ENV]
		else:
			os.environ[ENV] = before


def pages(folder=None):
	"""{(kind, code): {part: Part}} of the rows in folder (default: the one of DVBGEN_REPORT_PAGES), the kinds in the order
	of the lists, the codes in order and the parts in the order of PARTS."""
	folder = folder or os.environ.get(ENV)
	out = {}
	for kind in deliveries.FOLDERS:
		path = os.path.join(folder or "", f"{kind}.jsonl")
		if not folder or not os.path.exists(path):
			continue
		found = {}
		with open(path, encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a known kind
			for line in f:
				e = json.loads(line)
				part = found.setdefault(e["code"], {}).setdefault(e["part"], Part(tuple(e["columns"])))
				if part.columns != tuple(e["columns"]):
					raise ValueError(f"{kind}/{e['code']} {e['part']}: rows with other columns ({', '.join(e['columns'])}; "
						f"before: {', '.join(part.columns)})")
				part.rows += [[Markdown(v["md"]) if isinstance(v, dict) else v for v in r] for r in e["rows"]]
		for code in sorted(found, key=_order):
			out[(kind, code)] = {p: found[code][p] for p in PARTS if p in found[code]}
	return out


def collected(kind, code, folder=None):
	"""{part: Part} of one page, {} without rows."""
	return pages(folder).get((kind, code), {})


def _order(code):
	"""Countries by name of their code, "xx" last; positions from west to east."""
	if COUNTRY.fullmatch(code):
		return (code == NO_COUNTRY, 0, code)
	return (False, float(code[:-1]) * (-1 if code[-1] == "w" else 1), "")


# --- what the lists have ---

@dataclass
class Place:
	"""A country of a list, or an orbital position."""
	names: list = field(default_factory=list)  # satellites: the names enigma2 shows, with its position
	entries: int = 0  # providers or regions; satellites: the positions of enigma2 (one per band)
	lines: int = 0
	files: list = field(default_factory=list)  # published paths of the list, or of its part for this place


def file_of(out, name):
	"""The path of a file of a run, by its name in the flat output: there while compare.sh works, else in its place."""
	flat = os.path.join(out, name)
	return flat if os.path.exists(flat) else layout.find(out, name)


def read_list(out, kind):
	"""The satellites or networks of the list of a kind; None when this run did not make it."""
	d = deliveries.by_folder(kind)
	path = file_of(out, d.filename)
	if not os.path.exists(path):
		return None
	if not d.networks:
		from .formats import satxml
		return satxml.read(path)
	from . import networks, provenance  # networks read the plugin's country table: only with such a list
	return networks.read_output(path, d.key, file_of(out, provenance.file_name(kind)))


def listed(out):
	"""{(kind, code): Place} of the lists of a run, in the order of pages()."""
	found = {}
	for kind in deliveries.FOLDERS:
		entries = read_list(out, kind)
		for e in entries or ():
			for code, lines in _codes(kind, e).items():
				place = found.setdefault((kind, code), Place())
				place.entries += 1
				place.lines += lines
				if hasattr(e, "position"):
					place.names.append(f"{e.name} ({e.position})")
				file = _part_file(kind, e)
				if file not in place.files:
					place.files.append(file)
	return {k: found[k] for k in sorted(found, key=_page_order)}


def _codes(kind, entry):
	"""{code: number of lines} of a satellite or a network."""
	if deliveries.by_folder(kind).networks:
		return {code_of(entry.key): len(entry.transponders)}
	out = {}
	for t in entry.transponders:
		code = satellite_code(entry.position, t.frequency)
		out[code] = out.get(code, 0) + 1
	return out


def _part_file(kind, entry):
	"""The published file with this entry: the part of its country or position (dvbgen/parts.py), else the whole list."""
	d = deliveries.by_folder(kind)
	if not d.parts:
		return f"{layout.ENIGMA2}/{d.filename}"
	from . import parts
	if not d.networks:
		return f"{layout.ENIGMA2}/{parts.part_path(kind, parts.position_code(entry.position))}"
	from . import countries
	code = countries.ALPHA3.get(entry.countrycode.upper())
	return f"{layout.ENIGMA2}/{parts.part_path(kind, code.lower() if code else parts.COMMON)}"


def _page_order(key):
	return (deliveries.FOLDERS.index(key[0]), _order(key[1]))


# --- the pages ---

def title(kind, code):
	"""Cable, Netherlands (NL); Satellite, 19.2E"""
	d = deliveries.by_folder(kind)
	if not d.networks:
		return f"{d.title}, {code.upper()}"
	if code == NO_COUNTRY:
		return f"{d.title}, no country"
	from . import countries  # reads the plugin's country table: only when there is a page of a country
	return f"{d.title}, {countries.plugin.name(code.upper())} ({code.upper()})"


def heading(kind, part, count):
	units = deliveries.by_folder(kind).units.capitalize()
	return f"## {PARTS[part] or units} ({count})"


def table(part):
	"""The Markdown lines of a Part."""
	def cell(value):
		return value if isinstance(value, Markdown) else escape(value)
	return ["| " + " | ".join(part.columns) + " |", "|" + "---|" * len(part.columns)] \
		+ ["| " + " | ".join(cell(v) for v in row) + " |" for row in part.rows]


ABOUT = ("For every {unit} of this {place}: where the sources disagree, which lines "
	"are not in the list and why, and which leave soon. A part that is not here has nothing to report.")


def amount(count, kind, word=None):
	"""1 provider, 20 providers; with word: 1 line, 914 lines."""
	d = deliveries.by_folder(kind)
	one, more = (word, word + "s") if word else (d.unit, d.units)
	return f"{count} {one if count == 1 else more}"


def _about(kind, code, place, origin):
	"""The lines below the title: made when, what the list has here, what this page is and where to go."""
	d = deliveries.by_folder(kind)
	lines = [run_info.made_line(), ""]
	if place is None:
		lines += [f"{d.filename} has no lines here in this run."]
	else:
		what = [escape(n) for n in place.names] or [amount(place.entries, kind)]
		lines += [f"{', '.join(what)}: {amount(place.lines, kind, 'line')}."]
	lines += ["", ABOUT.format(unit=d.unit if d.networks else "satellite", place="country" if d.networks and code != NO_COUNTRY
		else "group" if d.networks else "position"), ""]
	files = place.files if place else []
	links = [f"[{'the list' if len(files) == 1 else posixpath.basename(f)}](../../{f})" for f in files]
	links += [f"[the origin of every value](../../{origin})"] if origin else []
	return lines + [" · ".join(links + ["[all countries and positions](../README.md)"]), ""]


def origin_file(out, kind, code):
	"""The published file that says which source gave the values of this place of a list; None without one. The pages are
	made before the layout step, which splits the one file of the run."""
	from . import provenance
	own = f"{layout.PROVENANCE}/{kind}/{code}.json"
	if not os.path.exists(file_of(out, provenance.file_name(kind))) and not os.path.exists(os.path.join(out, *own.split("/"))):
		return None
	return own


def markdown(kind, code, parts, place=None, origin=None):
	"""The text of one page: the title, what it is about and the parts that have rows. place: what the list has there
	(listed()); origin: the published file with the origin of its values."""
	lines = [f"# {title(kind, code)}", "", *_about(kind, code, place, origin)]
	for name, part in parts.items():
		lines += [heading(kind, name, len(part.rows)), "", *table(part), ""]
	return "\n".join(lines).rstrip("\n") + "\n"


def write(out, folder=None):
	"""Write OUT/reports/<kind>/<code>.md for every place of the lists in OUT and every page with rows. -> [published path]."""
	written, rows, places = [], pages(folder), listed(out)
	for kind, code in sorted({**rows, **places}, key=_page_order):
		rel = f"{FOLDER}/{kind}/{code}.md"
		path = os.path.join(out, *rel.split("/"))
		os.makedirs(os.path.dirname(path), exist_ok=True)  # NOSONAR - path from the caller, kind and code checked by add()
		with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller, kind and code checked by add()
			f.write(markdown(kind, code, rows.get((kind, code), {}), places.get((kind, code)), origin_file(out, kind, code) if (kind, code) in places else None))
		written.append(rel)
	if written:
		_write_not_listed(out, rows)
	return written


NOT_LISTED = "not-listed.json"


def _write_not_listed(out, rows):
	"""The rows "Not in the list" of all pages in one file, metadata/not-listed.json: for the search of the website and for programs.
	Their columns are the same on every page: the place, the line, why, the sources."""
	lines = [json.dumps({"kind": kind, "code": code, "name": name, "line": line, "why": why, "sources": sources}, ensure_ascii=False)
		for (kind, code), parts in rows.items() if "left_out" in parts for name, line, why, sources in parts["left_out"].rows]
	head = json.dumps({"format": 1, "about": "The lines that a source has and the lists do not, with the reason (reports/<kind>/<code>.md)."})
	with open(os.path.join(out, NOT_LISTED), "w", encoding="utf-8") as f:  # NOSONAR - path from the caller, a fixed name
		f.write(head[:-1] + ', "lines": [' + ("\n" if lines else "") + ",\n".join(lines) + "]}\n")
