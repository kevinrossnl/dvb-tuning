"""The quality report per source (docs/data/source-quality.md): what each source adds, how often the vote goes against
it, how old its data are and whether it reports a change before or after the others.

	python3 scripts/results/source_quality.py OUT --previous PREVIOUS_RESULTS

Reads only what a run publishes, after the layout step: provenance/, sources/<type>/<source>.xml and
SOURCES.md of this run, and the same files of the run before (PREVIOUS_RESULTS). Writes

	metadata/sources-quality.json         the numbers of this run, for the website (dvbgen/site_data.py)
	state/sources-quality.json            what the next run needs: the changes seen and the weekly series
	reports/<type>-source-quality.md      the table per type

Lead and lag. The results only have the present, so a change is dated by the run that saw it first, per source, and
kept in the state for WINDOW_DAYS days:
- satellites: the file of each source is compared with its file in the run before. A change is a line that appears or
  leaves, or another symbol rate, FEC, system or modulation of a line. The same change in two sources is one event;
  frequencies match within the tolerance of the generator.
- cable and terrestrial: every source names its networks in its own way, so the provenance says which source lists a
  line of the output; a change is a source that starts or stops listing it. Networks that are new or gone (often only
  another name) are not compared.
The first source leads by the days until the second one, each later source lags by the days since the first. A source
that starts to say what another already said before the measurement began only counts as "caught up": by how much is
not known. A source that is read once a week can not be more precise than that week.

Receiver scans are one row, without lead and lag and without a name of an account or receiver.
"""
import json
import os
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from statistics import median

from . import dataset, layout, provenance
from .combine import Config
from .formats import satxml
from .model import DELIVERY_SYSTEMS, FOLDERS, SATELLITE, band

FORMAT = 1
REPORT = "sources-quality.json"
SCANS = "receiver scans"
WINDOW_DAYS = 180  # a change leaves the state this many days after a source last reported it
MAX_EVENTS = 5000  # per type; the oldest leave first (a source that changes its whole list)
MAX_WEEKS = 104
VALUES = ("symbol_rate", "fec_inner", "system", "modulation")
LISTED = "listed"
SKIP = {"corrections"}  # the maintainers' corrections are no source with a quality
TITLES = {"satellite": "Satellites", "cable": "Cable", "terrestrial": "Terrestrial", "atsc": "ATSC"}
_TOLERANCE = Config().tolerance_khz
_SR_TOLERANCE = Config().symbol_rate_tolerance


def source_name(name):
	"""One name for all receiver scans; None for what is no source."""
	name = str(name)
	if name in SKIP:
		return None
	return SCANS if "/" in name or name.startswith(SCANS) else name


def _names(names):
	return {n for n in map(source_name, names or []) if n}


# --- the numbers of one run ---

def scorecard(results, delivery):
	"""{source: {"in_output", "only_here", "minority"}} from the provenance."""
	entries = [e for e in provenance.of_results(results, FOLDERS[delivery]) if e.get("sources")]
	states = defaultdict(set)  # source -> the fields it says anything about: silence is no other opinion
	for e in entries:
		for f, who in (e.get("fields") or {}).items():
			for s in _names(who):
				states[s].add(f)
	out = defaultdict(lambda: {"in_output": 0, "only_here": 0, "minority": 0})
	for e in entries:
		sources = _names(e["sources"])
		against = set()
		for f in e.get("disputed") or []:
			against |= {s for s in sources - _names((e.get("fields") or {}).get(f)) if f in states[s]}
		for s in sources:
			row = out[s]
			row["in_output"] += 1
			row["only_here"] += len(sources) == 1
			row["minority"] += s in against
	return dict(out)


def _source_files(results, delivery):
	folder = os.path.join(results, layout.SOURCES, FOLDERS[delivery])
	if not os.path.isdir(folder):
		return {}
	return {n[:-4]: os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".xml")}


def _own_lines(path):
	return dataset.read_file(path).count(b"<transponder ")


_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_LONG_DAY = re.compile(r"(\d{1,2})(?:st|nd|rd|th) of ([A-Z][a-z]+) (\d{4})")


def dates(results):
	"""{(folder, source): (day it was last read, day of its own data or None)} from the tables of SOURCES.md."""
	out, columns = {}, None
	try:
		lines = dataset.read_file(os.path.join(results, "SOURCES.md")).decode("utf-8", "replace").splitlines()
	except OSError:
		return out
	for line in lines:
		if not line.startswith("|"):
			columns = None
			continue
		cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
		if columns is None:
			columns = cells
			continue
		row = dict(zip(columns, cells))
		read = _DAY.match(row.get("Last read", ""))
		if not read:
			continue
		note = row["Last read"][read.end():]
		own = _DAY.search(note)
		own = own.group(0) if own else None
		long = _LONG_DAY.search(note)
		if long:
			try:
				own = datetime.strptime(" ".join(long.groups()), "%d %B %Y").date().isoformat()
			except ValueError:
				own = None
		for folder, name in re.findall(r"`sources/([a-z]+)/([A-Za-z0-9._-]+)\.xml`", row.get("File", "")):
			out[(folder, name)] = (read.group(0), own)
	return out


# --- what changed per source since the run before ---

def _place(position, t):
	return (position, t.polarization, t.is_id, t.t2mi_plp_id)


def _near(a, b):
	return abs(a - b) <= _TOLERANCE[band(a)]


def _same(what, a, b):
	if what == "symbol_rate":
		return abs(a - b) <= _SR_TOLERANCE * max(a, b)
	return a == b


def _satellite_lines(path):
	"""{(position, polarization, stream, PLP): [Transponder]} of one source."""
	out = defaultdict(list)
	for s in satxml.read(path):
		for t in s.transponders:
			out[_place(s.position, t)].append(t)
	return out


def _find(lines, place, khz):
	found = [t for t in lines.get(place, ()) if _near(t.frequency, khz)]
	return min(found, key=lambda t: abs(t.frequency - khz)) if found else None


def _pairs(old, new):
	"""The lines of one place in two runs -> (kept pairs, gone, new): the closest frequencies first, the same symbol rate
	before another one."""
	options = sorted((not _same("symbol_rate", a.symbol_rate, b.symbol_rate), abs(a.frequency - b.frequency), i, j)
		for i, a in enumerate(old) for j, b in enumerate(new) if _near(a.frequency, b.frequency))
	used_old, used_new, pairs = set(), set(), []
	for _, _, i, j in options:
		if i not in used_old and j not in used_new:
			used_old.add(i)
			used_new.add(j)
			pairs.append((old[i], new[j]))
	return (pairs, [t for i, t in enumerate(old) if i not in used_old], [t for j, t in enumerate(new) if j not in used_new])


def _satellite_changes(previous, current):
	"""-> [(source, place, kHz, what, value, sources that already said so in the run before)]."""
	before = {n: _satellite_lines(p) for n, p in _source_files(previous, SATELLITE).items()}
	now = {n: _satellite_lines(p) for n, p in _source_files(current, SATELLITE).items()}
	out = []

	def holders(source, place, khz, what, value):
		held = []
		for other, lines in before.items():
			t = _find(lines, place, khz) if other != source else None
			if t is not None and (what == LISTED or _same(what, getattr(t, what), value)):
				held.append(other)
		return held

	for source in sorted(set(before) & set(now)):
		old, new = before[source], now[source]
		if not old or not new:
			continue  # not read in one of the runs: no change of its data
		for place in sorted(set(old) | set(new), key=repr):
			pairs, gone, added = _pairs(old.get(place, []), new.get(place, []))
			for t in gone:
				out.append((source, place, t.frequency, LISTED, False, []))
			for t in added:
				out.append((source, place, t.frequency, LISTED, True, holders(source, place, t.frequency, LISTED, True)))
			for a, b in pairs:
				for what in VALUES:
					value = getattr(b, what)
					if _same(what, getattr(a, what), value) or (what in ("fec_inner", "modulation") and value == 0):
						continue  # "auto" says nothing about the signal
					out.append((source, place, b.frequency, what, value, holders(source, place, b.frequency, what, value)))
	return out


def _network_lines(results, delivery):
	lines, networks, sources = defaultdict(set), set(), set()
	for e in provenance.of_results(results, FOLDERS[delivery]):
		who = _names(e.get("sources")) - {SCANS}
		networks.add(e.get("network"))
		sources |= who
		lines[(e.get("network"), e.get("transponder"))] |= who
	return lines, networks, sources


def _network_changes(previous, current, delivery):
	old, old_networks, old_sources = _network_lines(previous, delivery)
	new, new_networks, new_sources = _network_lines(current, delivery)
	both, networks = old_sources & new_sources, old_networks & new_networks
	out = []
	for network, label in sorted(set(old) | set(new), key=repr):
		if network not in networks:
			continue
		was, now = old.get((network, label), set()), new.get((network, label), set())
		for s in sorted((now - was) & both):
			out.append((s, (network, label), 0, LISTED, True, sorted(was)))
		for s in sorted((was - now) & both):
			out.append((s, (network, label), 0, LISTED, False, []))
	return out


def source_changes(previous, current, delivery):
	if delivery == SATELLITE:
		return _satellite_changes(previous, current)
	return _network_changes(previous, current, delivery)


# --- the events over time ---

def _matches(event, khz, what, value):
	return (event["what"] == what and _same(what, event["value"], value)
		and (event["khz"] == khz or (khz and event["khz"] and _near(event["khz"], khz))))


def add_changes(events, changes, day):
	"""Put the changes of one run in the events (in place; a list of {"place", "khz", "what", "value", "first":
	{source: day}, "held": [sources]})."""
	by_place = defaultdict(list)
	for e in events:
		by_place[tuple(e["place"])].append(e)
	for source, place, khz, what, value, held in changes:
		here = by_place[tuple(place)]
		for e in here:  # it now says something else than before: its older report no longer counts
			if e["what"] == what and source in e["first"] and _matches(dict(e, value=value), khz, what, value) \
					and not _same(what, e["value"], value):
				del e["first"][source]
		found = next((e for e in here if e["first"] and _matches(e, khz, what, value)), None)
		if found is None:
			found = {"place": list(place), "khz": khz, "what": what, "value": value, "first": {}, "held": []}
			events.append(found)
			here.append(found)
			found["held"] = sorted(held)
		if source not in found["held"]:
			found["first"].setdefault(source, day)
	events[:] = [e for e in events if e["first"]]
	return events


def expire(events, day):
	oldest = (date.fromisoformat(day) - timedelta(days=WINDOW_DAYS)).isoformat()
	kept = [e for e in events if max(e["first"].values()) >= oldest]
	kept.sort(key=lambda e: max(e["first"].values()))
	return kept[-MAX_EVENTS:]


def _days(a, b):
	return (date.fromisoformat(b) - date.fromisoformat(a)).days


def lead_lag(events):
	"""{source: {"changes", "first", "same_day", "later", "caught_up", "alone", "lead_days", "lag_days"}}; lead_days and
	lag_days are medians (None without a case), max_lead_days and max_lag_days the largest."""
	count, leads, lags = defaultdict(Counter), defaultdict(list), defaultdict(list)
	for e in events:
		first = e["first"]
		days = sorted(first.values())
		for source, day in first.items():
			c = count[source]
			c["changes"] += 1
			if e["held"]:
				c["caught_up"] += 1
			elif len(first) == 1:
				c["alone"] += 1
			elif day > days[0]:
				c["later"] += 1
				lags[source].append(_days(days[0], day))
			elif days[1] == day:
				c["same_day"] += 1
			else:
				c["first"] += 1
				leads[source].append(_days(day, days[1]))
	out = {}
	for source, c in count.items():
		out[source] = {k: c[k] for k in ("changes", "first", "same_day", "later", "caught_up", "alone")}
		for name, values in (("lead", leads[source]), ("lag", lags[source])):
			out[source][f"{name}_days"] = median(values) if values else None
			out[source][f"max_{name}_days"] = max(values) if values else None
	return out


NO_CHANGES = {"changes": 0, "first": 0, "same_day": 0, "later": 0, "caught_up": 0, "alone": 0, "lead_days": None,
	"max_lead_days": None, "lag_days": None, "max_lag_days": None}


# --- one run ---

def _week(day):
	year, week, _ = date.fromisoformat(day).isocalendar()
	return f"{year}-W{week:02d}"


def _state_of(previous):
	found = dataset.load_json(os.path.join(previous, *layout.QUALITY_STATE.split("/"))) if previous else None
	return found if isinstance(found, dict) and found.get("format") == FORMAT else None


def build(results, previous=None, day=None):
	"""-> (report, state) of this run. previous: the results folder of the run before with its state; without it, or
	without a state in it, the measurement starts with this run."""
	data = dataset.load_json(layout.find(results, "satellites-changes-full.json"), {}) or {}
	day = day or str(data.get("checked") or data.get("generated") or "")[:10]
	from .official.registry import basis
	date.fromisoformat(day)  # ValueError: no date to give the changes
	state = _state_of(previous)
	old = (state or {}).get("types", {})
	read = dates(results)
	report_types, state_types = {}, {}
	for delivery in DELIVERY_SYSTEMS:
		kind = FOLDERS[delivery]
		mine = old.get(kind) or {}
		events = [e for e in mine.get("events", []) if e.get("first")]
		if state is not None and os.path.isdir(os.path.join(results, layout.SOURCES, kind)):
			add_changes(events, source_changes(previous, results, delivery), day)
		events = expire(events, day)
		card, timing, files = scorecard(results, delivery), lead_lag(events), _source_files(results, delivery)
		series = dict(mine.get("series") or {})
		week, rows = _week(day), []
		for source in sorted(set(card) | set(files)):
			row = {"source": source, **card.get(source, {"in_output": 0, "only_here": 0, "minority": 0})}
			rests_on = "measurement" if source == SCANS else basis(source)
			if rests_on:
				row["basis"] = rests_on
			if source in files:
				row["lines"] = _own_lines(files[source])
			last, own = read.get((kind, source), (None, None))
			if last:
				row["last_read"], row["read_days_ago"] = last, max(0, _days(last, day))
			if own:
				row["data_of"], row["data_days_old"] = own, max(0, _days(own, day))
			if source != SCANS:
				row["timing"] = timing.get(source) or dict(NO_CHANGES)
			rows.append(row)
			point = [week, row["in_output"], row["only_here"], row["minority"]]
			series[source] = ([p for p in series.get(source, []) if p[0] != week] + [point])[-MAX_WEEKS:]
		started = (state or {}).get("started") or day
		report_types[kind] = {"events": len(events), "sources": rows}
		state_types[kind] = {"events": events, "series": series}
	report = {"format": FORMAT, "generated": day, "measured_since": started, "window_days": WINDOW_DAYS, "types": report_types,
		"series_columns": ["week", "in_output", "only_here", "minority"],
		"series": {kind: t["series"] for kind, t in state_types.items()}}
	return report, {"format": FORMAT, "started": started, "updated": day, "types": state_types}


# --- the report ---

def percent(part, whole):
	return f"{100 * part / whole:.1f}%" if whole else "-"


def days_text(value):
	return "-" if value is None else f"{value:g}"


COLUMNS = ("Source", "Lines", "In the output", "Only here", "In the minority", "Last read", "Data of",
	"Changes", "First", "Lead (days)", "Later", "Lag (days)", "Same day", "Caught up")


def row_cells(row):
	"""The cells of COLUMNS of one source as text, for the report and the website."""
	n, t = row["in_output"], row.get("timing")
	cells = [row["source"], str(row.get("lines", "-")), str(n), f"{row['only_here']} ({percent(row['only_here'], n)})",
		f"{row['minority']} ({percent(row['minority'], n)})",
		row.get("last_read", "-"), row.get("data_of", "-")]
	if t is None:
		return cells + ["-"] * 7
	return cells + [str(t["changes"]), str(t["first"]), days_text(t["lead_days"]), str(t["later"]), days_text(t["lag_days"]),
		str(t["same_day"]), str(t["caught_up"])]


EXPLAIN = ("*Lines*: what the source lists itself; *In the output*: its lines that are in the list; *Only here*: no other "
	"source has them; *In the minority*: the output has another value than this source on at least one field. *Changes* and "
	"what follows: the changes of the last {window} days, measured since {since}: how often the source was the first or later "
	"than another one, with the median number of days; *Caught up*: another source already had it when the measurement "
	"began or before. The day is the day of the run that read it, so a source that is read weekly can look up to a week late.")


def markdown(report, kind):
	delivery = next(d for d, folder in FOLDERS.items() if folder == kind)
	lines = [f"# {TITLES[delivery]}: quality per source", "",
		EXPLAIN.format(window=report["window_days"], since=report["measured_since"]), "",
		"| " + " | ".join(COLUMNS) + " |", "|---|" + "---:|" * (len(COLUMNS) - 1)]
	lines += ["| " + " | ".join(row_cells(r)) + " |" for r in report["types"][kind]["sources"]]
	return "\n".join(lines) + "\n"


def write(results, previous=None, day=None):
	"""Write the report, the state and the tables in the results folder. -> the report."""
	report, state = build(results, previous, day)
	dataset.write_file(layout.find(results, REPORT), json.dumps(report, ensure_ascii=False, indent=1) + "\n")
	dataset.write_file(os.path.join(results, *layout.QUALITY_STATE.split("/")), json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n")
	for kind, found in report["types"].items():
		if found["sources"]:
			dataset.write_file(os.path.join(results, layout.REPORTS, f"{kind}-source-quality.md"), markdown(report, kind))
	return report
