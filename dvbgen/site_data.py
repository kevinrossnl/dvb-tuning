"""The parts of the website made from the exports (docs/maintainers/website.md): a page per source with its quality over time, the
JSON lists (dvbgen/tuning_site.py) and the search page with its data set (dvbgen/search_data.py).

	add(results, out, library, runs)     in the folder of a built site; dvbgen/site.py build() calls it

Each part only needs the results branch. A results folder without metadata/sources-quality.json (from before the
report existed) gives a page that says so. library: the files of sql.js (scripts/results/search_data.py library);
without it the search page is there and says that it can not search.
"""
import os
from datetime import date

from . import dataset, deliveries, layout, search_data, source_quality, tuning_site
from .model import FOLDERS
from .official.common import BASES

SOURCES = "sources"


def _slug(kind, source):
	return f"{kind}-{source.replace(' ', '-').lower()}"


def _heading(kind):
	title = deliveries.by_folder(kind).title
	return title if title.isupper() else kind.capitalize()


def _days(value):
	return "-" if value is None else f"{value:g} day{'' if value == 1 else 's'}"


def _monday(week):
	"""'2026-W52' -> '2026-12-21', for the date axis of the chart."""
	year, number = week.split("-W")
	return date.fromisocalendar(int(year), int(number), 1).isoformat()


def _source_page(site, report, kind, row):
	timing = row.get("timing")
	rows = [("Type", _heading(kind))]
	if row.get("basis") in BASES:
		rows.append(("Its lines are", BASES[row["basis"]]))
	if "lines" in row:
		rows.append(("Lines in the source", str(row["lines"])))
	rows += [("Lines in the output", str(row["in_output"])),
		("Only this source has them", f"{row['only_here']} ({source_quality.percent(row['only_here'], row['in_output'])})"),
		("In the minority on a field", f"{row['minority']} ({source_quality.percent(row['minority'], row['in_output'])})")]
	if row.get("last_read"):
		rows.append(("Last read", row["last_read"]))
	if row.get("data_of"):
		rows.append(("Date of its data", f"{row['data_of']} ({_days(row['data_days_old'])} old)"))
	body = [f"<h1>{site.esc(row['source'])}: {kind}</h1>", site.facts([(k, site.esc(v)) for k, v in rows])]
	body.append("<h2>Who reports a change first</h2>")
	if timing is None:
		body.append('<p class="empty">Not measured for receiver scans.</p>')
	else:
		body.append(f"<p>The changes of the last {report['window_days']} days, measured since {site.esc(report['measured_since'])}.</p>")
		body.append(site.facts([("Changes", str(timing["changes"])),
			("First", f"{timing['first']} (lead: median {_days(timing['lead_days'])}, at most {_days(timing['max_lead_days'])})"),
			("Later than another source", f"{timing['later']} (lag: median {_days(timing['lag_days'])}, at most {_days(timing['max_lag_days'])})"),
			("On the same day", str(timing["same_day"])), ("Another source already had it before", str(timing["caught_up"])),
			("No other source yet", str(timing["alone"]))]))
	weeks = report["series"].get(kind, {}).get(row["source"], [])
	body.append("<h2>Per week</h2>")
	body.append(site.line_chart("Lines per week", [(name, css, [(_monday(p[0]), p[i]) for p in weeks])
		for name, css, i in (("In the output", "s1", 1), ("Only here", "s2", 2), ("Minority", "s3", 3))], "lines"))
	body.append(site.table(("Week", "In the output", "Only here", "In the minority"),
		[[site.esc(w), str(a), str(b), str(c)] for w, a, b, c in reversed(weeks)], numeric=(1, 2, 3)))
	return "\n".join(body)


def source_pages(results, out):
	"""sources/index.html and one page per source. -> number of pages."""
	from . import site
	folder = os.path.join(out, SOURCES)

	def put(name, title, body):
		dataset.write_file(os.path.join(folder, name), site.page(title, "../", body))

	report = dataset.load_json(layout.find(results, source_quality.REPORT))
	if not isinstance(report, dict) or report.get("format") != source_quality.FORMAT:
		put("index.html", "Sources", '<h1>Sources</h1>\n<p class="empty">No quality report yet: it comes with the next results run.</p>')
		return 1
	body, pages = ["<h1>Quality per source</h1>", "<p>What every source adds to the lists, how often the other sources "
		"outvote it, how old its data are and who reports a change first.</p>"], 1
	for kind in FOLDERS.values():
		rows = report["types"].get(kind, {}).get("sources") or []
		if not rows:
			continue
		body.append(f"<h2>{_heading(kind)}</h2>")
		cells = []
		for row in rows:
			name = f"{_slug(kind, row['source'])}.html"
			put(name, f"{row['source']} ({kind})", _source_page(site, report, kind, row))
			pages += 1
			text = [site.esc(c) for c in source_quality.row_cells(row)]
			cells.append([f'<a href="{site.esc(name)}">{text[0]}</a>'] + text[1:])
		body.append(site.table(source_quality.COLUMNS, cells, numeric=(1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13, 14)))
	put("index.html", "Sources", "\n".join(body))
	return pages


def add(results, out, library=None, runs=()):
	"""Add the parts to a built site in out. runs: of the history (history.collect()). -> {"pages", "json", "database"}."""
	data = dataset.load(results)
	pages = source_pages(results, out)
	lists = tuning_site.write(results, data, out)
	search_data.write_page(out, library)
	database = search_data.write_database(data, os.path.join(out, search_data.FOLDER, search_data.DATABASE), runs)
	return {"pages": pages + 1, "json": lists, "database": database}
