"""The website of the published data (docs/maintainers/website.md): static pages, change feeds and history series.

	python -m dvbgen site --results DIR --out DIR --repo OWNER/NAME [--history GIT_DIR --history-ref REF] [--base-url URL]
		[--sqljs DIR]

Built by .github/workflows/site.yml from a copy of the results branch and the history branch; nothing it writes is
committed. Pages (English, no scripts but on the search page and the maps, one local CSS file, charts as inline SVG): a start page, one page per
satellite position, one per country for cable and terrestrial, the maps to find a terrestrial region (dvbgen/map_page.py), one per satellite meter
(of docs/users/), the history and how to use the files. Feeds (Atom, dvbgen/atom.py):
all changes, one per satellite position and one per country (cable, terrestrial and ATSC together). Data: the series of
dvbgen/history.py as CSV and JSON. dvbgen/site_data.py adds the pages per source (sources/), the JSON lists (json-draft/,
a draft) and the search page with its data set (search/).

Every link inside the site is relative and points at a file (".../index.html"), so the folder works from file://, a
local web server and a sub-path of GitHub Pages. Only the feeds hold absolute URLs (Atom needs them): the base URL is
--base-url, by default https://<owner>.github.io/<name>/.

What the site never shows: service names (services only as counts), receiver accounts or boxes (receiver scans only as
"receiver scans (n)"; check() stops the build if a name of one turns up; a name that is also an ordinary word counts
when it is there more often than on the same site made without the receivers), reception cells of fewer than 3 accounts.
"""
import html
import json
import os
import posixpath
import re
import secrets
import shutil
import sys
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from urllib.parse import quote

from . import atom, changes, deliveries, history, map_page, markdown_html, provenance
from .formats import satxml
from .checks import degrees
from .countries import NO_COUNTRY
from .dataset import JOINT, independent
from .countries import plugin as _countries
from .gate import real_tenths
from .model import POL_LETTERS, SATELLITE, TERRESTRIAL, band
from .official.registry import basis

CSS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site.css")
MIN_ACCOUNTS = 3  # reception cells: never fewer accounts (dvbgen/signal.py publishes no smaller ones either)
LATEST = 15  # changes on the start page
RECENT = 10  # changes on a position or country page
SITES_SHOWN = 20  # places of a list on the page of a country
TEXT_FILES = (".html", ".atom", ".csv", ".json", ".css")
DATABASES = (".sqlite",)
TITLE = "dvb-tuning"
DELIVERY_TITLE = deliveries.values("title")
FOLDER = deliveries.values("folder", networks=True)
WHAT = {d.key: (d.unit, d.units) for d in deliveries.NETWORKS}
# Under the heading of the page with every country.
TOP_LINK = {TERRESTRIAL: '<p>Which region has your town? <a href="../map/index.html">Find it on a map</a>.</p>\n'}
FILE = deliveries.values("filename")
DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "users")
# The satellite meters: page in docs/users/ = page in meters/ -> (name, what a search engine shows below its title). The text is
# that of docs/users/, so there is one text to keep right.
METERS = {
	"satlook": ("Satlook Micro+, G2 and HD", "New satellite and transponder list (.smd) for the Emitor Satlook Micro+, Micro G2 and Micro HD: "
		"download, load it with Emitor Editor, update the firmware and solve problems."),
	"satlink": ("Satlink ST-6986", "New satellite and transponder list (user_db.bin) for the satellite meter Satlink ST-6986: download, "
		"make a backup, load it from a USB stick and go back."),
}


def esc(text):
	return html.escape(str(text), quote=True)


def _load(path, default=None):
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			return json.load(f)
	except (OSError, ValueError):
		return default


def is_receiver(source):
	return "/" in str(source)


def grouped(sources):
	"""Source names with the receiver scans as one "receiver scans (n)" (as the report and the provenance of cable and
	terrestrial do); names already in that form are merged (the largest n)."""
	plain, scans = set(), 0
	for s in sources:
		m = re.fullmatch(r"receiver scans \((\d+)\)", str(s))
		if m:
			scans = max(scans, int(m.group(1)))
		elif is_receiver(s):
			scans += 1
		else:
			plain.add(str(s))
	return sorted(plain) + ([f"receiver scans ({scans})"] if scans else [])


def country_name(cc):
	if cc == NO_COUNTRY:
		return "No country (generic lists)"
	return _countries.COUNTRIES.get(cc, cc)


# --- the data of the results branch ---

def _file(results, name):
	"""A file of the copy of the results branch by its name (satellites.xml -> formats/enigma2/satellites.xml,
	cables-changes.json -> metadata/cables-changes.json; dvbgen/layout.py)."""
	from . import layout
	return layout.find(results, name)


class Data:
	def __init__(self, results):
		self.results = results
		path = _file(results, "satellites.xml")
		self.satellites = satxml.read(path) if os.path.exists(path) else []
		self.sat_prov = defaultdict(list)  # two lines can have one label: 11727 H with two symbol rates
		for e in provenance.of_results(results, "satellites"):
			self.sat_prov[(e.get("position"), e.get("transponder"))].append(e)
		self.networks, self.net_prov = {}, {}
		for d in deliveries.NETWORK_KEYS:
			path = _file(results, FILE[d])
			prov = provenance.path_of(results, FOLDER[d])
			if os.path.exists(path):
				from .networks import read_output
				self.networks[d] = read_output(path, d, prov)
			else:
				self.networks[d] = []
			self.net_prov[d] = {(e.get("network"), e.get("transponder")): e for e in provenance.read(prov)}
		self.services = {d: self._services(d) for d in deliveries.FOLDERS}
		self.reception = Counter()
		cells = (_load(_file(results, "satellites-reception.json"), {}) or {}).get("cells") or []
		for p, lines in self._reception_lines(cells).items():
			self.reception[p] = len(lines)
		# with every line, not the extracts for the receivers
		self.changes = {d.key: _load(_file(results, f"{d.folder}-changes-full.json")) for d in deliveries.DELIVERIES}
		self.slugs = {}
		used = set()
		for s in self.satellites:
			slug = position_slug(s)
			if slug in used:
				slug = f"{slug}-{s.position}"
			used.add(slug)
			self.slugs[s.position] = slug

	def entry(self, position, t):
		"""The provenance entry of a line of satellites.xml: with its values, else with its label; None without."""
		found = self.sat_prov.get((position, t.label())) or [None]
		if len(found) > 1:
			text = provenance.line_text(SATELLITE, t)
			found = sorted(found, key=lambda e: (e.get("line") != text, e.get("frequency") != t.frequency))
		return found[0]

	@staticmethod
	def _reception_lines(cells):
		out = defaultdict(set)
		for c in cells:
			if isinstance(c, dict) and int(c.get("accounts") or 0) >= MIN_ACCOUNTS:
				out[c.get("position")].add((c.get("frequency"), c.get("polarization"), c.get("is_id"), c.get("t2mi_plp_id")))
		return out

	def _services(self, folder):
		"""{group: number of services} from the summaries of services/<folder>/<group>/services.json (counts only)."""
		root = os.path.join(self.results, "services", folder)
		out = {}
		if not os.path.isdir(root):
			return out
		for group in sorted(os.listdir(root)):
			data = _load(os.path.join(root, group, "services.json"))
			if isinstance(data, dict) and isinstance(data.get("summary"), dict):
				out[data.get("group", group)] = int(data["summary"].get("services") or 0)  # "19.2E"; the folder is in lower case
		return out


def sat_band(sat):
	return band(sat.transponders[0].frequency) if sat.transponders else ""


def sat_real(sat):
	return real_tenths(sat.position, sat.transponders[0].frequency) if sat.transponders else sat.position


def position_slug(sat):
	b = sat_band(sat)
	return degrees(sat_real(sat)).lower() + (f"-{b.lower()}" if b else "")


def sat_title(sat):
	return changes.display_name(sat)


# --- feeds ---

def _title(text):
	return text[:1].upper() + text[1:]


def entries(data, runs, base):
	"""Every change as a feed entry: (delivery, key, entry). key: the satellites.xml position, or the country code."""
	out = []
	for r in runs:
		for e in r.changes or []:
			slug = data.slugs.get(e["position"])
			link = base + (f"satellites/{slug}.html" if slug else "satellites/index.html")
			out.append((SATELLITE, e["position"], {"id": atom.make_id(SATELLITE, atom.rfc3339(r.time), e["position"]),
				"title": _title(changes.entry_phrase(e)), "updated": r.time, "link": link, "lines": changes.lines(e)}))
	current = {d: data.changes.get(d) for d in deliveries.NETWORK_KEYS}
	for delivery, items in history.network_runs(runs, current).items():
		for item in items:
			when = history.generated_time(item["generated"])
			per = defaultdict(list)
			for n in item.get("networks") or []:
				per[str(n.get("key") or "").split("-", 1)[0] or NO_COUNTRY].append(n)
			for cc, nets in sorted(per.items()):
				one, many = WHAT[delivery]
				names = ", ".join(str(n.get("name", "")) for n in nets[:3]) + (f" and {len(nets) - 3} more" if len(nets) > 3 else "")
				title = f"{DELIVERY_TITLE[delivery]} {country_name(cc)}: {len(nets)} {one if len(nets) == 1 else many} changed ({names})"
				lines = [f"{n.get('name', '')}: {line}" for n in nets for line in (n.get("lines") or [])]
				out.append((delivery, cc, {"id": atom.make_id(delivery, item["generated"], cc), "title": title,
					"updated": when, "link": base + f"{FOLDER[delivery]}/{cc.lower()}.html", "lines": lines}))
	return out


# --- HTML ---

NAV = (("index.html", "Home"), ("satellites/index.html", "Satellites"),
	*((f"{d.folder}/index.html", d.title) for d in deliveries.NETWORKS), ("sources/index.html", "Sources"),
	("meters/index.html", "Meters"), ("search/index.html", "Search"), ("history.html", "History"), ("how-to-use.html", "How to use"))


def nav(root):
	"""The links at the top of every page, also of the search page (dvbgen/search_data.py); root: the way to the start page."""
	return " ".join(f'<a href="{root}{href}">{esc(name)}</a>' for href, name in NAV)


def page(title, root, body, feed=None, about=None):
	"""about: the description of the page for search engines."""
	alt = f'\n<link rel="alternate" type="application/atom+xml" title="Changes" href="{root}{feed}">' if feed else ""
	alt = (f'\n<meta name="description" content="{esc(about)}">' if about else "") + alt
	return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
		f'<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{esc(title)} · {TITLE}</title>\n'
		f'<link rel="stylesheet" href="{root}site.css">{alt}\n</head>\n<body>\n<header><nav>{nav(root)}</nav></header>\n<main>\n'
		f"{body}\n</main>\n<footer>Data under the licences of their sources "
		f'(<a href="{root}how-to-use.html#licences">licences</a>). Changes: <a href="{root}feeds/all.atom">Atom feed</a>.'
		"</footer>\n</body>\n</html>\n")


def table(head, rows, numeric=()):
	h = "".join(f'<th{" class=n" if i in numeric else ""}>{esc(c)}</th>' for i, c in enumerate(head))
	body = "".join("<tr>" + "".join(f'<td{" class=n" if i in numeric else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>\n"
		for r in rows)
	return f'<div class="scroll"><table>\n<thead><tr>{h}</tr></thead>\n<tbody>\n{body}</tbody></table></div>'


def facts(rows):
	return '<table class="facts">\n' + "".join(f"<tr><th>{esc(k)}</th><td>{v}</td></tr>\n" for k, v in rows) + "</table>"


def change_list(items, root, with_link=True):
	if not items:
		return "<p>No changes recorded yet.</p>"
	out = []
	for _, _, e in items:
		when = e["updated"].strftime("%Y-%m-%d %H:%M UTC")
		title = esc(e["title"])
		if with_link:
			title = f'<a href="{root}{e["_page"]}">{title}</a>'
		lines = "".join(f"<li>{esc(line)}</li>" for line in e["lines"][:20])
		more = f"<li>… {len(e['lines']) - 20} more</li>" if len(e["lines"]) > 20 else ""
		out.append(f"<li><time>{when}</time> {title}" + (f"<ul>{lines}{more}</ul>" if lines else "") + "</li>")
	return '<ul class="changes">\n' + "\n".join(out) + "\n</ul>"


def _num(n):
	return f"{n:,}".replace(",", "\u202f")


def _satellites(n):
	return f"{_num(n)} satellite{'' if n == 1 else 's'}"


# --- charts (inline SVG, no scripts: values as <title> tooltips and in a table next to each chart) ---

def _nice(top):
	if top <= 0:
		return 1
	mag = 10 ** (len(str(int(top))) - 1)
	for step in (1, 2, 2.5, 5, 10):
		if top <= step * mag:
			return step * mag
	return 10 * mag


def line_chart(title, series, unit="transponders"):
	"""series: [(name, css class, [(date 'YYYY-MM-DD', value), ...]), ...] on one axis. Fewer than 2 days: a note."""
	days = sorted({d for _, _, pts in series for d, _ in pts})
	if len(days) < 2:
		return f'<figure><figcaption>{esc(title)}</figcaption><p class="empty">Not enough history yet: the chart starts once two days are recorded.</p></figure>'
	w, h, left, right, top, bottom = 640, 240, 56, 110 if len(series) > 1 else 16, 12, 28
	ordinal = {d: datetime.strptime(d, "%Y-%m-%d").toordinal() for d in days}
	x0, x1 = ordinal[days[0]], ordinal[days[-1]]
	ymax = _nice(max(v for _, _, pts in series for _, v in pts))

	def x(d):
		return left + (ordinal[d] - x0) / (x1 - x0) * (w - left - right)

	def y(v):
		return top + (1 - v / ymax) * (h - top - bottom)
	parts = [f'<div class="scroll"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">']
	for i in range(5):
		v = ymax * i / 4
		parts.append(f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
			f'<text class="tick" x="{left - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{_num(round(v))}</text>')
	for d in (days[0], days[-1]):
		parts.append(f'<text class="tick" x="{x(d):.1f}" y="{h - 8}" text-anchor="{"start" if d == days[0] else "end"}">{d}</text>')
	for name, cls, pts in series:
		path = " ".join(f"{x(d):.1f},{y(v):.1f}" for d, v in pts)
		parts.append(f'<polyline class="line {cls}" points="{path}"/>')
		for d, v in pts:
			parts.append(f'<circle class="dot {cls}" cx="{x(d):.1f}" cy="{y(v):.1f}" r="4"><title>{esc(name)} {d}: {_num(v)} {esc(unit)}</title></circle>')
		if len(series) > 1 and pts:
			parts.append(f'<text class="label" x="{w - right + 8}" y="{y(pts[-1][1]) + 4:.1f}">{esc(name)}</text>')
	parts.append("</svg></div>")
	rows = [[d] + [_num(dict(pts).get(d, 0)) if d in dict(pts) else "" for _, _, pts in series] for d in days]
	tab = table(["Date"] + [n for n, _, _ in series], rows, numeric=range(1, len(series) + 1))
	legend = ""
	if len(series) > 1:
		legend = '<p class="legend">' + " ".join(f'<span class="key {c}"></span>{esc(n)}' for n, c, _ in series) + "</p>"
	return (f"<figure><figcaption>{esc(title)}</figcaption>{legend}{''.join(parts)}"
		f"<details><summary>Table</summary>{tab}</details></figure>")


def bar_chart(title, bars, unit="changes"):
	"""bars: [(label, value), ...]."""
	if not bars:
		return f'<figure><figcaption>{esc(title)}</figcaption><p class="empty">Not enough history yet: no week with changes recorded.</p></figure>'
	w, h, left, top, bottom = 640, 220, 56, 12, 28
	ymax = _nice(max(v for _, v in bars))
	slot = (w - left - 8) / len(bars)
	bw = max(4, min(48, slot - 6))
	parts = [f'<div class="scroll"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">']
	for i in range(5):
		v = ymax * i / 4
		yy = top + (1 - v / ymax) * (h - top - bottom)
		parts.append(f'<line class="grid" x1="{left}" x2="{w - 8}" y1="{yy:.1f}" y2="{yy:.1f}"/>'
			f'<text class="tick" x="{left - 6}" y="{yy + 4:.1f}" text-anchor="end">{_num(round(v))}</text>')
	for i, (label, v) in enumerate(bars):
		bh = v / ymax * (h - top - bottom)
		bx = left + i * slot + (slot - bw) / 2
		parts.append(f'<rect class="bar s1" x="{bx:.1f}" y="{h - bottom - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2">'
			f"<title>{esc(label)}: {_num(v)} {esc(unit)}</title></rect>")
		if len(bars) <= 12 or i in (0, len(bars) - 1):
			parts.append(f'<text class="tick" x="{bx + bw / 2:.1f}" y="{h - 8}" text-anchor="middle">{esc(label)}</text>')
	parts.append("</svg></div>")
	tab = table(["Week", unit.capitalize()], [[esc(l), _num(v)] for l, v in bars], numeric=(1,))
	return f"<figure><figcaption>{esc(title)}</figcaption>{''.join(parts)}<details><summary>Table</summary>{tab}</details></figure>"


# --- pages ---

SYSTEM = {0: "DVB-S", 1: "DVB-S2"}
FIELD_LABELS = {"frequency": "frequency", "symbol_rate": "symbol rate", "fec_inner": "FEC", "system": "system",
	"modulation": "modulation", "is_id": "MIS", "pls_mode": "PLS mode", "pls_code": "PLS code", "t2mi_plp_id": "T2MI PLP",
	"t2mi_pid": "T2MI PID"}


def _extra(t):
	parts = []
	if t.is_id is not None:
		parts.append(f"MIS {t.is_id}")
	if t.pls_code is not None and (t.pls_mode or t.pls_code):
		parts.append(f"PLS {t.pls_mode}/{t.pls_code}")
	if t.t2mi_plp_id is not None:
		parts.append(f"T2MI PLP {t.t2mi_plp_id}" + (f" PID {t.t2mi_pid}" if t.t2mi_pid is not None else ""))
	return ", ".join(parts)


def _disputed(entry):
	if not entry or not entry.get("disputed"):
		return ""
	total = len(entry.get("sources") or [])
	out = []
	for f in entry["disputed"]:
		chosen = len(entry.get("fields", {}).get(f) or [])
		label = FIELD_LABELS.get(f, f)
		out.append(f"{label} ({chosen} of {total})" if chosen and total else label)
	return ", ".join(out)


def _sources_text(entry):
	if entry is None:
		return ""
	if entry.get("kept_days"):
		return f"kept (no longer confirmed, day {int(entry['kept_days'])})"
	return ", ".join(grouped(entry.get("sources") or []))


def _sites(names):
	"""The places of a list: up to SITES_SHOWN as they are, more behind a click."""
	text = esc(", ".join(names)) or "-"
	return text if len(names) <= SITES_SHOWN else f"<details><summary>{_num(len(names))} places</summary>{text}</details>"


class Builder:
	def __init__(self, data, runs, out, repo, base):
		self.data, self.runs, self.out, self.repo, self.base = data, runs, out, repo, base
		self.raw = f"https://raw.githubusercontent.com/{repo}/results/"
		self.tree = f"https://github.com/{repo}/tree/results/"
		self.pages = 0
		self.networks_cur = {d: data.changes.get(d) for d in deliveries.NETWORK_KEYS}
		self.series = history.series(runs, history.network_runs(runs, self.networks_cur))
		self.maps = map_page.countries(data, data.results)
		self.entries = entries(data, runs, base)
		for _, _, e in self.entries:
			e["_page"] = e["link"][len(base):]

	def write(self, rel, text):
		path = os.path.join(self.out, *rel.split("/"))
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "w", encoding="utf-8", newline="\n") as f:
			f.write(text)
		if rel.endswith(".html"):
			self.pages += 1

	def newest(self, test=None, limit=LATEST):
		chosen = [x for x in self.entries if test is None or test(x)]
		return sorted(chosen, key=lambda x: (x[2]["updated"], x[2]["id"]), reverse=True)[:limit]

	def last_run(self):
		sat = self.data.changes.get(SATELLITE) or {}
		gen = sat.get("checked") or sat.get("generated")  # "generated" is the last change, "checked" the last run
		if gen:
			return gen
		return self.runs[-1].time.strftime("%Y-%m-%d %H:%M UTC") if self.runs else "unknown"

	def index(self):
		d = self.data
		tps = [t for s in d.satellites for t in s.transponders]
		s2 = sum(t.system == 1 for t in tps)
		positions = {sat_real(s) for s in d.satellites}
		sat_sources = grouped({s for found in d.sat_prov.values() for e in found for s in e.get("sources") or []})
		rows = [("Last run", esc(self.last_run())),
			("Orbital positions", f"{_num(len(positions))}, with {_satellites(len(d.satellites))} in satellites.xml (one per band)"),
			("Satellite transponders", f"{_num(len(tps))} ({_num(s2)} DVB-S2)"),
			("Satellite services (count)", _num(sum(d.services["satellites"].values())))]
		for delivery in deliveries.NETWORK_KEYS:
			nets = d.networks[delivery]
			cc = {n.key.split("-", 1)[0] for n in nets}
			rows.append((f"{DELIVERY_TITLE[delivery]} {WHAT[delivery][1]}",
				f"{_num(len(nets))} in {_num(len(cc))} countries, {_num(sum(len(n.transponders) for n in nets))} transponders"))
		rows.append(("Satellite sources", esc(", ".join(sat_sources))))
		files = [(FILE[SATELLITE], "satellite transponders for enigma2")]
		files += [(d.filename, f"{d.key} {d.units} for enigma2") for d in deliveries.NETWORKS]
		files += [("CHANGES.md", "what changed in the last run"),
			("satellites-changes.json", "the same, for programs (also cables-, terrestrial- and atsc-changes.json)"),
			("SOURCES.md", "the sources and their licences")]
		from . import layout
		file_list = "".join(f'<li><a href="{esc(self.raw + layout.place(f))}">{esc(f)}</a>: {esc(t)}</li>' for f, t in files)
		trend = line_chart("Satellite transponders per day",
			[("Transponders", "s1", [(r["date"], r["transponders"]) for r in self.series["transponders"]])])
		body = (f"<h1>Frequency lists for enigma2 receivers</h1>\n"
			"<p><code>satellites.xml</code>, <code>cables.xml</code>, <code>terrestrial.xml</code> and <code>atsc.xml</code> for enigma2 "
			"receivers, combined every day from several open frequency lists, official data and the scans of "
			"receivers. Many satellite lines have only one source, LyngSat. This site shows per orbital position "
			f'and per country which sources support each line and where they disagree. <a href="https://github.com/{esc(self.repo)}'
			'/blob/main/docs/how-it-works/voting.md">When a line is in a list</a>.</p>\n'
			f"<h2>In the files now</h2>\n{facts(rows)}\n"
			f'<h2 id="latest">Latest changes</h2>\n{change_list(self.newest(), "")}\n'
			f'<p><a href="feeds/all.atom">Atom feed of all changes</a> · <a href="history.html">History</a></p>\n'
			f"{trend}\n"
			f'<h2 id="files">Files</h2>\n<ul>{file_list}</ul>\n'
			f'<p>All files: <a href="{esc(self.tree)}">the results branch</a>. How to install them: '
			'<a href="how-to-use.html">how to use</a>.</p>')
		self.write("index.html", page("Home", "", body, "feeds/all.atom"))

	def satellites(self):
		d = self.data
		rows, positions = [], len({sat_real(s) for s in d.satellites})
		for s in d.satellites:
			slug = d.slugs[s.position]
			disputed = sum(1 for t in s.transponders if (d.entry(s.position, t) or {}).get("disputed"))
			rows.append([esc(degrees(sat_real(s))), esc(sat_band(s)), f'<a href="{slug}.html">{esc(s.name)}</a>',
				_num(len(s.transponders)), _num(sum(t.system == 1 for t in s.transponders)), _num(disputed)])
		body = (f"<h1>Orbital positions</h1>\n<p>{_satellites(len(d.satellites))} of satellites.xml at "
			f"{_num(positions)} orbital position{'' if positions == 1 else 's'}, west to east. A position with two bands is in the list "
			"once per band.</p>\n"
			+ table(["Position", "Band", "Satellite", "Transponders", "DVB-S2", "Lines with a disagreement"], rows, numeric=(3, 4, 5)))
		self.write("satellites/index.html", page("Orbital positions", "../", body, "feeds/all.atom"))
		per_position = defaultdict(list)
		for row in self.series["positions"]:
			per_position[row["position"]].append(row)
		for s in d.satellites:
			self.position(s, per_position.get(s.position, []))

	def position(self, s, rows):
		d = self.data
		slug = d.slugs[s.position]
		real = sat_real(s)
		lines, per_source, disputed = [], Counter(), 0
		scanned = any(is_receiver(src) or str(src).startswith("receiver scans") for t in s.transponders
			for src in (d.entry(s.position, t) or {}).get("sources") or [])
		for t in sorted(s.transponders, key=lambda t: (t.frequency, t.polarization, t.is_id or -1, t.t2mi_plp_id or -1)):
			e = d.entry(s.position, t)
			for src in grouped((e or {}).get("sources") or []):
				per_source[re.sub(r" \(\d+\)$", "", src)] += 1
			dis = _disputed(e)
			disputed += bool(dis)
			named = grouped((e or {}).get("sources") or [])
			seen = any(n.startswith("receiver scans") for n in named)
			lines.append([f'<a href="{self.search(degrees(real), t.frequency // 1000)}">{t.frequency // 1000}</a>', POL_LETTERS[t.polarization], SYSTEM.get(t.system, str(t.system)),
				esc(changes.MODULATION_NAMES.get(t.modulation, t.modulation)), str(t.symbol_rate // 1000),
				esc(changes.FEC_NAMES.get(t.fec_inner, t.fec_inner)), esc(_extra(t)), esc(_sources_text(e)),
				str(independent(named)) if named else "", *(["seen" if seen else "not seen"] if scanned else []), esc(dis)])
		group = degrees(real)
		services = d.services["satellites"].get(group)
		info = [("Position", esc(degrees(real))), ("Band", esc(sat_band(s) or "-")),
			("Transponders", _num(len(s.transponders))), ("DVB-S2", _num(sum(t.system == 1 for t in s.transponders))),
			("Lines with a disagreement", _num(disputed)),
			(f"Services at {group}, all bands (count)", _num(services) if services is not None else "-"),
			(f"Reception reports (cells of {MIN_ACCOUNTS} accounts or more)", _num(d.reception.get(s.position, 0)))]
		src_rows = [[esc(name), _num(n)] for name, n in sorted(per_source.items(), key=lambda kv: (-kv[1], kv[0]))]
		trend = []
		for row in rows:
			trend.append((row["date"], row["transponders"]))
		if trend and self.series["transponders"]:  # carry the last value to the last day, so the line reaches today
			last_day = self.series["transponders"][-1]["date"]
			if trend[-1][0] != last_day:
				trend.append((last_day, trend[-1][1]))
		recent = self.newest(lambda x: x[0] == SATELLITE and x[1] == s.position, RECENT)
		body = (f"<h1>{esc(sat_title(s))}</h1>\n<p>As listed in satellites.xml: <code>{esc(s.name)}</code>.</p>\n{facts(info)}\n"
			f'<h2 id="sources">Sources</h2>\n<p>Lines of this position per source.</p>\n'
			+ table(["Source", "Lines"], src_rows, numeric=(1,)) +
			f'\n<h2 id="changes">Recent changes</h2>\n{change_list(recent, "../", with_link=False)}\n'
			f'<p><a href="../feeds/satellites/{slug}.atom">Atom feed of this position</a></p>\n'
			+ line_chart("Transponders per day", [("Transponders", "s1", trend)]) +
			'\n<h2 id="transponders">Transponders</h2>\n<p>Values as in satellites.xml; Sources: who lists the line; '
			"Independent: how many of them do not rest on each other, all receiver scans together are one; "
			+ ("Receivers: whether a receiver scan has the line. Not seen is no proof that it is off: a small dish or another beam does "
				"not get everything; " if scanned else "") +
			"Disagreement: fields on which the sources differ (how many sources gave the value in the file). A frequency links to "
			"everything that is known about it.</p>\n"
			+ table(["MHz", "Pol", "System", "Modulation", "kS/s", "FEC", "Stream", "Sources", "Independent", *(["Receivers"] if scanned else []),
				"Disagreement"], lines, numeric=(0, 4, 8)))
		self.write(f"satellites/{slug}.html", page(sat_title(s), "../", body, f"feeds/satellites/{slug}.atom"))

	@staticmethod
	def search(place, mhz=""):
		"""The link from a page in a folder to "Find a line" of the search page (dvbgen/search/search.js reads the address)."""
		return f"../search/index.html#line?place={quote(str(place))}&amp;mhz={mhz}"

	def countries(self, delivery):
		d = self.data
		folder = FOLDER[delivery]
		one, many = WHAT[delivery]
		by_cc = defaultdict(list)
		for n in d.networks[delivery]:
			by_cc[n.key.split("-", 1)[0]].append(n)
		rows = []
		for cc in sorted(by_cc, key=lambda c: (c == NO_COUNTRY, country_name(c))):
			nets = by_cc[cc]
			rows.append([f'<a href="{cc.lower()}.html">{esc(country_name(cc))}</a>', esc(cc), _num(len(nets)),
				_num(sum(len(n.transponders) for n in nets))])
			self.country(delivery, cc, nets)
		body = (f"<h1>{DELIVERY_TITLE[delivery]}: {many} per country</h1>\n<p>{_num(len(d.networks[delivery]))} {many} "
			f"in {FILE[delivery]}.</p>\n" + TOP_LINK.get(delivery, "") + table(["Country", "Code", many.capitalize(), "Transponders"], rows, numeric=(2, 3)))
		self.write(f"{folder}/index.html", page(f"{DELIVERY_TITLE[delivery]} {many}", "../", body, "feeds/all.atom"))

	def country(self, delivery, cc, nets):
		d = self.data
		one, many = WHAT[delivery]
		rows, plans = [], set()
		with_sites = any((d.net_prov[delivery].get((n.key, t.label())) or {}).get("sites") for n in nets for t in n.transponders)
		for n in nets:
			entries_ = [d.net_prov[delivery].get((n.key, t.label())) or {} for t in n.transponders]
			sources = grouped({s for e in entries_ for s in e.get("sources") or []})
			plans |= {s for s in sources if basis(s) == "plan"}
			disputed = sum(1 for e in entries_ if e.get("disputed"))
			kept = sum(1 for e in entries_ if e.get("kept_days"))
			services = d.services[FOLDER[delivery]].get(n.key)
			sites = sorted({x["name"] for e in entries_ for x in e.get("sites") or [] if x.get("name")})
			rows.append([f'<a href="{self.search(n.key)}">{esc(n.name)}</a>', *([_sites(sites)] if with_sites else []), _num(len(n.transponders)),
				esc(", ".join(sources)), _num(disputed), _num(kept), _num(services) if services is not None else "-"])
		recent = self.newest(lambda x: x[0] == delivery and x[1] == cc, RECENT)
		planned = (f"<p>Lines that only {esc(' or '.join(sorted(plans)))} lists are according to the official plan, not confirmed on "
			"the air.</p>\n") if plans else ""
		body = (f"<h1>{DELIVERY_TITLE[delivery]}: {esc(country_name(cc))}</h1>\n"
			f"<p>{_num(len(nets))} {one if len(nets) == 1 else many}, {_num(sum(len(n.transponders) for n in nets))} "
			f"transponders in {FILE[delivery]}.</p>\n" + (f'<p>Which region has your town? <a href="../map/{cc.lower()}.html">Find it on the map</a>.</p>\n'
				if delivery == TERRESTRIAL and cc in self.maps else "") + planned
			+ table([one.capitalize(), *(["Places"] if with_sites else []), "Transponders", "Sources", "Lines with a disagreement",
				"Kept, no longer confirmed", "Services (count)"], rows, numeric=[i + with_sites for i in (1, 3, 4, 5)]) +
			f'\n<h2 id="changes">Recent changes</h2>\n{change_list(recent, "../", with_link=False)}\n'
			f'<p><a href="../feeds/countries/{cc.lower()}.atom">Atom feed of {esc(country_name(cc))} (cable, terrestrial and ATSC)</a></p>')
		self.write(f"{FOLDER[delivery]}/{cc.lower()}.html", page(f"{DELIVERY_TITLE[delivery]} {country_name(cc)}", "../",
			body, f"feeds/countries/{cc.lower()}.atom"))

	def history_page(self):
		sr = self.series
		t = sr["transponders"]
		charts = [line_chart("Satellite transponders per day", [("Transponders", "s1", [(r["date"], r["transponders"]) for r in t])]),
			line_chart("DVB-S and DVB-S2", [("DVB-S2", "s1", [(r["date"], r["dvb_s2"]) for r in t]),
				("DVB-S", "s2", [(r["date"], r["dvb_s"]) for r in t])]),
			line_chart("Per band", [("Ku band", "s1", [(r["date"], r["ku_band"]) for r in t]),
				("C band", "s2", [(r["date"], r["c_band"]) for r in t]), ("Ka band", "s3", [(r["date"], r["ka_band"]) for r in t])])]
		weeks = defaultdict(int)
		for r in sr["changes_per_week"]:
			weeks[r["week"]] += int(r["new"]) + int(r["removed"]) + int(r["changed"])
		charts.append(bar_chart("Changed transponders per week (new, removed and changed; all files)", sorted(weeks.items())))
		data_links = "".join(f'<li><a href="data/{name}">{name}</a>: {esc(sr["notes"].get(key.replace("-", "_"), ""))}</li>'
			for name, (key, _) in history.CSV.items())
		since = sr["first_run"][:10] if sr["first_run"] else None
		intro = (f"<p>{_num(sr['runs'])} runs recorded since {since}.</p>" if since else
			"<p>Not enough history yet: the series start with the first recorded run.</p>")
		body = (f"<h1>History</h1>\n{intro}\n" + "\n".join(charts) +
			f'\n<h2 id="data">Data</h2>\n<ul>{data_links}<li><a href="data/series.json">series.json</a>: all of them, with notes</li></ul>\n'
			"<p>Cable and terrestrial changes and the sources named at a satellite change are recorded from "
			f"{esc(sr['notes']['changes_per_week'].rsplit('from ', 1)[-1])}; the satellite series go back to the first run.</p>")
		self.write("history.html", page("History", "", body, "feeds/all.atom"))

	def how_to(self):
		raw = self.raw
		from .formats import registry
		downloads = "".join(f'<li><a href="{esc(f"{raw}{f.folder}/{f.archive}")}">{esc(f.archive)}</a>: {esc(f.use)} '
			f'(<a href="{esc(self.tree + f.folder)}">{esc(f.folder)}/</a>)</li>' for f in registry.EXPORTS)
		body = ("<h1>How to use the files</h1>\n"
			'<h2 id="plugin">With the plugin (recommended)</h2>\n'
			f'<p>The enigma2 plugin Channel Lists Update installs the files and keeps them up to date: see the '
			f'<a href="https://github.com/{esc(self.repo)}/releases/latest">latest release</a> and the '
			f'<a href="https://github.com/{esc(self.repo)}/blob/main/docs/users/README.md">user guide</a>.</p>\n'
			'<h2 id="by-hand">By hand</h2>\n<p>Copy a file to <code>/etc/enigma2/</code> on the receiver and restart the '
			"user interface. enigma2 reads <code>/etc/enigma2/</code> before <code>/etc/tuxbox/</code>, so the file of the "
			"image stays as it is.</p>\n"
			f"<pre>wget -O /tmp/satellites.xml {esc(raw)}formats/enigma2/satellites.xml &amp;&amp; \\\n"
			"mv /tmp/satellites.xml /etc/enigma2/ &amp;&amp; init 4 &amp;&amp; sleep 5 &amp;&amp; init 3</pre>\n"
			"<p>A download that fails changes nothing. The same for <code>cables.xml</code>, <code>terrestrial.xml</code> and "
			"<code>atsc.xml</code>.</p>\n"
			'<h2 id="region">Your terrestrial region</h2>\n<p>For television through an aerial the receiver asks for a region in the tuner '
			'configuration: <a href="map/index.html">find the region of your town on a map</a>.</p>\n'
			'<h2 id="formats">For other programs</h2>\n<p>The same lines in the format of other programs, one archive per '
			f"format with a README; ProgDVB reads <code>satellites.xml</code> itself.</p>\n<ul>{downloads}</ul>\n"
			'<p>For satellite meters: <a href="meters/index.html">how to load the list in a Satlook Micro or a Satlink ST-6986</a>.</p>\n'
			"<p>Do you have another satellite meter or receiver that saves its list as <code>user_db.bin</code> on a USB stick? We can try to "
			'add it, if you want to test: <a href="meters/satlink.html#other-receivers-and-meters">other '
			"receivers and meters</a>.</p>\n"
			'<h2 id="feeds">Change feeds</h2>\n<p>Atom feeds: <a href="feeds/all.atom">all changes</a>, and one per '
			"orbital position and per country, linked on their pages.</p>\n"
			'<h2 id="data">Data and history</h2>\n<p>The series behind the charts are on the '
			'<a href="history.html#data">history page</a> as CSV and JSON. Per line, which sources list it: '
			f'<a href="{esc(self.tree)}provenance">provenance/</a> on the results branch.</p>\n'
			'<p>For programs: a small JSON file per orbital position and per country. This is a <strong>draft in development</strong>: anything '
			'may change without notice, so do not build on it yet '
			f'(<a href="https://github.com/{esc(self.repo)}/blob/main/docs/data/tuning-list.md">format</a>). Every line in one SQLite '
			'file, also to download: <a href="search/index.html">search</a>.</p>\n'
			f'<h2 id="licences">Licences</h2>\n<p>The combined files are under GPL-2.0-or-later; every source keeps its own '
			f'terms: <a href="{esc(raw)}SOURCES.md">SOURCES.md</a>. Services appear on this site only as counts; '
			"receiver scans only as a number.</p>")
		self.write("how-to-use.html", page("How to use", "", body))

	def doc_link(self, target):
		"""A link of a page in docs/users/ on its page in meters/: to the page here when there is one, else to GitHub."""
		if re.match(r"[a-z]+:|#", target):
			return target
		path, _, anchor = target.partition("#")
		anchor = anchor and "#" + anchor
		if path.endswith(".md") and path[:-3] in METERS:
			return path[:-3] + ".html" + anchor
		return f"https://github.com/{self.repo}/blob/main/{posixpath.normpath('docs/users/' + path)}{anchor}"

	def meters(self):
		"""The pages of the satellite meters, of docs/users/<meter>.md."""
		for name, (title, about) in METERS.items():
			with open(os.path.join(DOCS, name + ".md"), encoding="utf-8") as f:
				body = markdown_html.convert(f.read(), self.doc_link)
			self.write(f"meters/{name}.html", page(f"{title}: update the satellite list", "../", body, about=about))
		rows = [[f'<a href="{name}.html">{esc(title)}</a>', esc(about)] for name, (title, about) in METERS.items()]
		self.write("meters/index.html", page("Satellite meters: new transponder lists", "../", "<h1>New lists for satellite meters</h1>\n"
			"<p>A meter to align a dish has a list of satellites and transponders in its memory, and an old list no longer finds a "
			"signal. These lists are made again with every run. They are <strong>experimental</strong>: read the page of your meter first, "
			f"and make a backup.</p>\n{table(('Meter', 'What is on its page'), rows)}\n"
			"<p>Do you have another meter? See "
			'<a href="satlink.html#other-receivers-and-meters">other receivers and meters</a>.</p>',
			about="Up-to-date satellite and transponder lists for the satellite meters Satlook Micro+, G2 and HD and Satlink ST-6986."))

	def feeds(self):
		empty = self.runs[-1].time if self.runs else datetime(1970, 1, 1, tzinfo=timezone.utc)
		base = self.base
		every = [e for _, _, e in self.entries]

		def write(rel, title, alternate, items):
			self.write(rel, atom.feed(atom.make_id("feed", rel), title, base + rel, base + alternate, items, empty))
		write("feeds/all.atom", f"{TITLE}: all changes", "index.html", every)
		for s in self.data.satellites:
			slug = self.data.slugs[s.position]
			write(f"feeds/satellites/{slug}.atom", f"{TITLE}: {sat_title(s)}", f"satellites/{slug}.html",
				[e for dl, k, e in self.entries if dl == SATELLITE and k == s.position])
		countries = defaultdict(set)
		for delivery in deliveries.NETWORK_KEYS:
			for n in self.data.networks[delivery]:
				countries[n.key.split("-", 1)[0]].add(delivery)
		for dl, k, _ in self.entries:
			if dl != SATELLITE:
				countries[k].add(dl)
		for cc, kinds in sorted(countries.items()):
			alt = f"{FOLDER[sorted(kinds)[0]]}/{cc.lower()}.html"
			if not os.path.exists(os.path.join(self.out, *alt.split("/"))):
				alt = f"{FOLDER[sorted(kinds)[0]]}/index.html"
			write(f"feeds/countries/{cc.lower()}.atom", f"{TITLE}: cable, terrestrial and ATSC, {country_name(cc)}", alt,
				[e for dl, k, e in self.entries if dl != SATELLITE and k == cc])

	def data_files(self):
		for name, (key, fields) in history.CSV.items():
			self.write(f"data/{name}", history.to_csv(self.series[key], fields))
		self.write("data/series.json", json.dumps(self.series, indent=1, ensure_ascii=False) + "\n")

	def run(self):
		if os.path.isdir(self.out):
			shutil.rmtree(self.out)
		os.makedirs(self.out)
		shutil.copyfile(CSS, os.path.join(self.out, "site.css"))
		self.index()
		self.satellites()
		for delivery in deliveries.NETWORK_KEYS:
			self.countries(delivery)
		map_page.write(self, self.maps)
		self.history_page()
		self.how_to()
		self.meters()
		self.data_files()
		self.feeds()


# --- what must never be on the site ---

SERVICES_IN_A_FILE = 3  # different service names in one file of the site: a list of services


def receiver_names(results):
	"""The receiver accounts and boxes of the provenance: "account/box", and the account and the box alone when they have 6
	characters or more (shorter ones such as "box" are ordinary words)."""
	out = set()
	for folder in deliveries.FOLDERS:
		for e in provenance.of_results(results, folder):
			for s in e.get("sources") or []:
				if is_receiver(s):
					out.add(s)
					out.update(part for part in s.split("/") if len(part) >= 6)
	return out


def service_names(results):
	"""Every service name in services/ of the results. Only for the check below: the pages have the numbers of _services()."""
	out = set()
	for base, _, files in os.walk(os.path.join(results, "services")):
		data = _load(os.path.join(base, "services.json")) if "services.json" in files else None
		for t in (data.get("transponders") if isinstance(data, dict) else None) or []:
			out.update(str(s.get("name") or "").strip() for s in t.get("services") or [])
	return out - {""}


def telling(names):
	"""The service names with at least two different words of letters. The others (5, Channel 44, Slovakia) are on a page for another
	reason too."""
	return {n for n in names if len({w for w in _words(n) if len(w) > 1 and w.isalpha()}) > 1}


def _words(text):
	return tuple(re.findall(r"\w+", text.lower()))


def _texts(path):
	"""The texts of a file of the site to look for names in: the file itself, or every text in a table of a database."""
	if not path.endswith(DATABASES):
		with open(path, encoding="utf-8", errors="replace") as f:
			return Counter([f.read()])
	import sqlite3
	from contextlib import closing
	with closing(sqlite3.connect(f"file:{quote(os.path.abspath(path))}?mode=ro&immutable=1", uri=True)) as db:
		tables = [t for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
		return Counter(v for t in tables for row in db.execute('SELECT * FROM "{}"'.format(t.replace('"', '""')))
			for v in row if isinstance(v, str))


class _Names:
	"""Names to look for in texts: any case, as whole words; punctuation between the words is not compared, a name without letters
	or digits is no name. A text is cut into words once and compared as runs of words, so thousands of names take a moment."""

	def __init__(self, names):
		self.wanted = {}
		for n in sorted(names):
			w = _words(n)
			if w:
				self.wanted.setdefault(w, n)
		self.lengths = sorted({len(w) for w in self.wanted})

	def count(self, text):
		words, out = _words(text), Counter()
		for k in self.lengths:
			for i in range(len(words) - k + 1):
				n = self.wanted.get(words[i:i + k])
				if n is not None:
					out[n] += 1
		return out


def times(out, names):
	"""{(file, name): how often} of the names found in the text files and the SQLite file of the built site, as written and
	HTML-escaped."""
	look, found = _Names(names), Counter()
	for base, _, files in os.walk(out):
		for name in files:
			if not name.endswith(TEXT_FILES + DATABASES):
				continue
			path = os.path.join(base, name)
			rel = os.path.relpath(path, out).replace(os.sep, "/")
			for text, n in _texts(path).items():
				plain = html.unescape(text)
				here = look.count(text)
				for hits in (here, here if plain == text else look.count(plain)):
					for hit, m in hits.items():
						found[(rel, hit)] += n * m
	return found


def leaks(out, names, without=None):
	"""[(file, name)] of the names that are in a file of the built site. without: a function that gives the folder of the same site
	made without the names it gets (_Without). A name that is a word of the site itself (receiver, satellite) is there just as
	often, so only a file that has it more often counts. It is only called when a name was found."""
	found = times(out, names)
	if found and without is not None:
		found -= times(without({n for _, n in found}), names)
	return sorted(found)


def check(out, names, without=None):
	"""ValueError when a name is in a file of the site for another reason than the texts and the lists (see leaks())."""
	hits = leaks(out, names, without)
	if hits:
		raise ValueError("names that must not be on the site: " + "; ".join(f"{f}: {n!r}" for f, n in hits[:20]))


def check_services(out, names, without=None):
	"""ValueError when a file of the site lists services: SERVICES_IN_A_FILE or more of the telling names. Fewer can be chance: anyone who
	uploads a scan could otherwise stop the site with the name of a channel."""
	found = defaultdict(list)
	for file, name in leaks(out, telling(names), without):
		found[file].append(name)
	listed = {file: hits for file, hits in found.items() if len(hits) >= SERVICES_IN_A_FILE}
	if listed:
		raise ValueError("service names must not be on the site: " + "; ".join(f"{f}: {len(h)}, such as {h[0]!r}" for f, h in sorted(listed.items())[:20]))


SOURCE_KEYS = ("source", "sources", "last_sources", "changed")  # in the JSON files: what is below them names sources
NAME_KEYS = ("name", "renamed_from", "site_names", "id", "key", "keys", "network", "line")  # names and IDs of satellites, providers and regions, and their lines


class _Without:
	"""The results and the history without the receivers and the names of services, to make the same site of. Another word stands for:

	- a receiver where the data name a source, and the name of a service in services/: always;
	- one of names anywhere else in the data: only when it is no ordinary word, one of the program, the guides or the lists. Those
	  are on the site without any scan, and a receiver with such a name must not stop the site.

	The other word is new in every build: nobody can choose it as a name."""
	FOLDERS = ("metadata", "provenance", "services")

	def __init__(self, results, runs, names, folder):
		self.results, self.runs, self.names, self.folder = results, runs, names, folder
		self.rare = None
		self.other = defaultdict(lambda: "x" + secrets.token_hex(8))
		self.wanted = {_words(n) for n in names} - {_words(s) for s in _plain_sources(results)}

	def make(self):
		"""-> (the folder with the results, the runs of the history)."""
		data = {rel: _load(os.path.join(self.results, rel)) for rel in self._json_files()}
		runs = [[r.sat_changes_json, r.networks] for r in self.runs]
		look = _Names(self.names)
		ordinary = Counter()
		for text in (*_own_texts(), *_list_texts(self.results), *_named([data, runs])):
			ordinary += look.count(text)
		rare = sorted((n for n in look.wanted.values() if n not in ordinary), key=len, reverse=True)
		if rare:
			self.rare = re.compile("|".join(r"(?<!\w)" + r"[\W_]+".join(map(re.escape, _words(n))) + r"(?!\w)" for n in rare), re.I)
		out = os.path.join(self.folder, "results")
		os.makedirs(out)
		for name in os.listdir(self.results):
			if name not in self.FOLDERS:
				os.symlink(os.path.abspath(os.path.join(self.results, name)), os.path.join(out, name))
		for rel, content in data.items():
			path = os.path.join(out, rel)
			os.makedirs(os.path.dirname(path), exist_ok=True)
			with open(path, "w", encoding="utf-8") as f:
				json.dump(self._change(content), f)
		return out, [replace(r, sat_changes_json=self._change(sat), networks=self._change(nets)) for r, (sat, nets) in zip(self.runs, runs)]

	def _json_files(self):
		return [os.path.relpath(os.path.join(base, name), self.results) for folder in self.FOLDERS
			for base, _, files in os.walk(os.path.join(self.results, folder)) for name in files if name.endswith(".json")]

	def _change(self, value, source=False, service=False):
		if isinstance(value, dict):
			return {self._change(k, source): self.other[v] if service and k == "name" else self._change(v, k in SOURCE_KEYS, k == "services")
				for k, v in value.items()}
		if isinstance(value, list):
			return [self._change(v, source, service) for v in value]
		if not isinstance(value, str):
			return value
		if source:
			value = ", ".join(map(self._source, value.split(", ")))
		return self.rare.sub(lambda m: self.other[m.group(0).lower()], value) if self.rare else value

	def _source(self, name):
		"""A receiver ("account/box", or one of the two alone) as another one; any other source as it is."""
		if is_receiver(name):
			return "/".join(self.other[part] for part in name.split("/"))
		return self.other[name] if _words(name) in self.wanted else name


def _plain_sources(results):
	"""The names of the sources that are no receiver."""
	from .official import registry
	from .per_source import SOURCES
	folder = os.path.join(results, "sources")
	files = [name[:-4] for _, _, names in os.walk(folder) for name in names if name.endswith(".xml")]
	return {*files, *SOURCES, *registry.BY_NAME, *JOINT}


def _own_texts():
	"""The texts of this program and of the guides the site shows."""
	for folder, kinds in ((os.path.dirname(CSS), (".py", ".css", ".js", ".json", ".template")), (DOCS, (".md",))):
		for base, _, files in os.walk(folder):
			for name in files:
				if name.endswith(kinds):
					with open(os.path.join(base, name), encoding="utf-8", errors="replace") as f:
						yield f.read()


def _list_texts(results):
	for d in deliveries.DELIVERIES:
		path = _file(results, d.filename)
		if os.path.exists(path):
			with open(path, encoding="utf-8", errors="replace") as f:
				yield f.read()


def _named(value, named=False):
	"""The texts below NAME_KEYS in JSON data."""
	if isinstance(value, dict):
		for k, v in value.items():
			if named:
				yield k
			if k != "services":  # the names below it are of channels
				yield from _named(v, named or k in NAME_KEYS)
	elif isinstance(value, list):
		for v in value:
			yield from _named(v, named)
	elif named and isinstance(value, str):
		yield value


def default_base(repo):
	owner, _, name = repo.partition("/")
	return f"https://{owner.lower()}.github.io/{name}/"


def build(results, out, repo, history_git=None, history_ref="history", base_url=None, library=None):
	"""Build the site in out (replaced). library: the files of sql.js for the search page (dvbgen/search_data.py).
	-> {"pages", "files", "bytes", "seconds"}. Stops (ValueError) when a receiver account or box name, or a list of
	services, ended up in a file."""
	from . import site_data
	start = time.monotonic()
	base = (base_url or default_base(repo)).rstrip("/") + "/"
	runs = history.collect(history_git, history_ref) if history_git else []

	def make(results, runs, out):
		b = Builder(Data(results), runs, out, repo, base)
		b.run()
		return b.pages + site_data.add(results, out, library, runs)["pages"]
	pages = make(results, runs, out)
	with tempfile.TemporaryDirectory() as folder:
		def without(names):
			here = tempfile.mkdtemp(dir=folder)
			plain = os.path.join(here, "site")
			make(*_Without(results, runs, names, here).make(), plain)
			return plain
		check(out, receiver_names(results), without)
		check_services(out, service_names(results), without)
	files = [os.path.join(dp, f) for dp, _, fs in os.walk(out) for f in fs]
	return {"pages": pages, "files": len(files), "bytes": sum(os.path.getsize(f) for f in files),
		"seconds": round(time.monotonic() - start, 1), "runs": len(runs)}


def main(argv):
	import argparse
	p = argparse.ArgumentParser(prog="dvbgen site", description="build the website, feeds and history series")
	p.add_argument("--results", required=True, help="a copy of the results branch")
	p.add_argument("--out", required=True, help="output folder (replaced)")
	p.add_argument("--repo", required=True, help="OWNER/NAME of the repository (links to the files and releases)")
	p.add_argument("--history", metavar="GIT_DIR", help="a git repository with the history branch")
	p.add_argument("--history-ref", default="history", help="the ref of the history branch in it (default history)")
	p.add_argument("--base-url", default="", help="public address of the site, for the feeds (default "
		"https://<owner>.github.io/<name>/)")
	p.add_argument("--sqljs", metavar="DIR", help="the files of sql.js for the search page (scripts/results/search_data.py library DIR)")
	a = p.parse_args(argv)
	stats = build(a.results, a.out, a.repo, a.history, a.history_ref, a.base_url or None, a.sqljs)
	print(f"{stats['pages']} pages, {stats['files']} files, {stats['bytes'] / 1e6:.1f} MB, {stats['runs']} runs of the "
		f"history, {stats['seconds']} s")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
