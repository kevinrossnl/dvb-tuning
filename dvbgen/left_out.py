"""What the feeds hold and the lists do not: metadata/left-out.json on the results branch.

A feed keeps everything its source gives, with a status for what is not for the lists (dvbgen/status.py). This collects those
lines, so that the data can be searched and nobody has to guess why a transponder is not in a list:

	{"format": 1, "statuses": {"test": "a test signal", ...},
	 "count": {"sat-si": {"implausible": 50, "inactive": 77, "test": 1}, ...},
	 "lines": [
	  {"source": "sat-si", "delivery": "satellite", "position": 130, "frequency": 12207000, ..., "status": "test", "note": "..."},
	  ...]}

One line per transponder, as the feed has it, sorted by source; the values of a satellite line as in the satellite feeds,
those of cable and terrestrial as in theirs. It holds only the lines a feed gives with a status: a transponder that the vote
leaves out is on the page of its position or country, not here. A line with the status "stream" is not here either: its
transponder has a normal line, and its channels are used (dvbgen/services.py). Nothing reads this file to make a list.

	python3 -m dvbgen.left_out OUT    scripts/results/compare.sh, when the lists are finished and every other row is added

puts these lines on the report pages too (add_pages()), in the part "Not in the list" with the status as the reason: one row per
transponder, and none for a transponder that is in the list or has a row in that part already.
"""
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict

from . import deliveries, feed, report_pages, status
from .line_text import full_line
from .model import FEC, MODULATIONS, POL_LETTERS, SATELLITE, SYSTEMS, Transponder, band, normalize_pls

NAME = "left-out.json"


def collect(satellite_feeds, network_feeds=None, out=print):
	"""[line] of the feeds in the folder satellite_feeds (inputs/feeds/) and network_feeds (feeds.unpack). A feed that can not
	be read is named and left out: this file is information and must not stop a run."""
	from .official import feeds, network_feed
	other = tuple(s for s in status.STATUSES if s != status.NORMAL)
	lines = []
	for path in sorted(glob.glob(os.path.join(satellite_feeds, "*.json"))):  # NOSONAR - folder given by the workflow step, not by the feed
		try:
			found = feed.read(path, statuses=None)
		except (OSError, ValueError) as e:
			out(f"{os.path.basename(path)}: not readable ({type(e).__name__})")
			continue
		lines += [{"source": o.source, "delivery": SATELLITE, **feed.record(o)} for o in found if o.status not in (None, status.STREAM)]
	for _, header, found in feeds.read_folder(network_feeds, out=out, statuses=other):
		lines += [{"source": header.get("source"), **network_feed.record(line)} for line in found]
	return lines


def dumps(lines):
	"""The text of the file: the header, then one line per transponder. No date: without a new feed it stays the same."""
	count = {}
	for line in lines:
		count.setdefault(line["source"], Counter())[line["status"]] += 1
	head = {"format": 1, "statuses": {k: v for k, v in status.STATUSES.items() if k not in (status.NORMAL, status.STREAM)},
		"count": {source: dict(sorted(c.items())) for source, c in sorted(count.items())}}
	rows = [json.dumps(line, ensure_ascii=False) for line in sorted(lines, key=lambda line: line["source"])]
	return json.dumps(head, ensure_ascii=False)[:-1] + ',\n "lines": [\n' + ",\n".join("  " + r for r in rows) + ("\n" if rows else "") + " ]}\n"


def summary(lines):
	"""The line of the report."""
	if not lines:
		return "Lines of the feeds that are not for the lists: none"
	count = Counter(line["status"] for line in lines)
	return (f"Lines of the feeds that are not for the lists: {len(lines)} ("
		+ ", ".join(f"{name} {count[name]}" for name in sorted(count)) + f"), in [{NAME}]({NAME})")


def run(satellite_feeds, network_feeds, path):
	"""Writes the file; prints the line of the report."""
	lines = collect(satellite_feeds, network_feeds, out=lambda text: print(text, file=sys.stderr))
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		f.write(dumps(lines))
	print(summary(lines))
	return 0


# --- the report pages ---

ALIGN = 3  # tenths of a degree: a source that rounds a position differently means the same one (combine.Config.align_distance)
KEY = re.compile(r"(?:^|\()([A-Z]{2}-[a-z0-9]+)(?:\)|,|$)")  # the key of a region on a page: network_pages.Regions
LABEL = re.compile(r"([\d.]+) MHz(?:.* PLP (\d+))?")
POLARIZATION = {letter: i for i, letter in enumerate(POL_LETTERS)}


def reason(line):
	"""planned: still to come: ... (for a future private national network)"""
	text = f"{line['status']}: {status.STATUSES.get(line['status'], 'not for the lists')}"
	return f"{text} ({line['note']})" if line.get("note") else text


def _merge(rows, same):
	"""One entry per transponder: [(group, transponder, [line, ...])]. rows: [(group, transponder, line)]; same(a, b): whether two
	transponders of a group are the same one."""
	out, by_group = [], defaultdict(list)
	for group, tp, line in rows:
		found = next((e for e in by_group[group] if same(e[1], tp)), None)
		if found is None:
			found = (group, tp, [])
			by_group[group].append(found)
			out.append(found)
		found[2].append(line)
	return out


def _cells(lines):
	"""The cells "Why" and "Sources" of the lines of one transponder."""
	return "; ".join(dict.fromkeys(map(reason, lines))), ", ".join(sorted({line["source"] for line in lines}))


def transponder(line):
	"""The model.Transponder of a satellite line of left-out.json, its PLS written as in the lists."""
	return normalize_pls(Transponder(line["frequency"], POLARIZATION[line["polarization"]], line["symbol_rate"], FEC[line["fec"]],
		SYSTEMS[line["system"]], MODULATIONS[line["modulation"]], **{k: line[k] for k in feed.OPTIONAL if k in line}))


def satellite_rows(lines, satellites, shown):
	"""[(code of the page, row, status)] of the satellite lines. satellites: the finished list; shown: [(position, Transponder)] with a
	row in "Not in the list" already. A position the list writes a little differently is the one of the list."""
	from .retention import distance
	there, places = defaultdict(list), defaultdict(set)  # position -> its transponders; band -> the positions
	for position, tp in [(s.position, t) for s in satellites for t in s.transponders] + list(shown):
		there[position].append(tp)
		places[band(tp.frequency)].add(position)

	def place(position, tp):
		near = [p for p in places[band(tp.frequency)] if abs(p - position) <= ALIGN]
		return min(near, key=lambda p: (abs(p - position), p)) if near else position

	def same(a, b):
		return distance(a, b) is not None
	rows = [(place(line["position"], tp), tp, line) for line in lines for tp in [transponder(line)]]
	rows = [r for r in rows if not any(same(r[1], t) for t in there[r[0]])]
	out = []
	for position, tp, found in sorted(_merge(rows, same), key=lambda e: (e[0], e[1].frequency, e[1].polarization)):
		why, sources = _cells(found)
		out.append((report_pages.satellite_code(position, tp.frequency), (report_pages.position_name(position, tp.frequency), full_line(tp),
			why, sources), found[0]["status"]))
	return out


def _slot(label):
	"""(kHz, PLP) of the label of a cable, terrestrial or ATSC line: "474 MHz PLP 1"."""
	m = LABEL.match(label)
	return (round(float(m.group(1)) * 1000), int(m.group(2) or 0)) if m else None


def _same_slot(a, b):
	from .network_pages import TOLERANCE_KHZ
	return a[1] == b[1] and abs(a[0] - b[0]) <= TOLERANCE_KHZ


def _in_list(out, kind, nets):
	"""{network key: [slot]} of the lines of a list, also of the regions that are part of a list per area or country."""
	from . import provenance
	found = defaultdict(list)
	for n in nets:
		found[n.key] += [_slot(t.label()) for t in n.transponders]
	for e in provenance.read(report_pages.file_of(out, provenance.file_name(kind))):
		for key in (s["network"] for s in e.get("sites") or ()):
			found[key].append(_slot(e["transponder"]))
	return found


def _folded(out, kind):
	"""{key of a region: [keys of the lists that have its channels, the nearest first]} from the regions file."""
	from . import region_ids
	lists = [(len(r["sites"]), r["key"], r["sites"]) for r in region_ids.read_run(report_pages.file_of(out, f"{kind}-regions.json")) if r.get("sites")]
	into = defaultdict(list)
	for _, key, sites in sorted(lists):
		for site in sites:
			into[site].append(key)
	return into


def network_rows(lines, out, kind, nets, shown):
	"""[(network key, row, status)] of the lines of a kind of list. nets: its networks; shown: the rows of "Not in the list" there are."""
	from .network_pages import Regions
	from .official.network_feed import attributes, transponder_class
	d = deliveries.by_folder(kind)
	there = _in_list(out, kind, nets)
	for row in shown:
		key, slot = KEY.search(row[0]), _slot(row[1])
		if key and slot:
			there[key.group(1)].append(slot)
	names = {}
	for line in lines:
		names.setdefault(line["network"], line["name"])
	regions = Regions({n.key: n.name for n in nets}, _folded(out, kind), names)
	fields = [f for part in attributes(d.key) for f in part]
	rows = []
	for line in lines:
		label = transponder_class(d.key)(**{f: line[f] for f in fields if f in line}).label()
		if not any(_same_slot(_slot(label), s) for s in there[line["network"]]):
			rows.append((line["network"], label, line))
	merged = _merge(rows, lambda a, b: _same_slot(_slot(a), _slot(b)))
	return [(key, [regions(key), label, *_cells(found)], found[0]["status"]) for key, label, found
		in sorted(merged, key=lambda e: (e[0], _slot(e[1])))]


def add_pages(out):
	"""The lines of OUT/left-out.json on the report pages, and in the numbers of their lists. -> {kind: rows}"""
	from . import network_pages, report, run_numbers
	with open(report_pages.file_of(out, NAME), encoding="utf-8") as f:  # NOSONAR - path from the caller (command line), not from external data
		lines = defaultdict(list)
		for line in json.load(f)["lines"]:
			lines[deliveries.get(line["delivery"]).folder].append(line)
	pages, added = report_pages.pages(), {}
	for kind, found in lines.items():
		entries = report_pages.read_list(out, kind)
		if entries is None:
			continue  # this run did not make the list
		if kind == "satellites":
			rows = satellite_rows(found, entries, report.left_out_lines())
			for code, row, _ in rows:
				report_pages.add(kind, code, "left_out", report.LEFT_OUT_COLUMNS, [row])
			report.count_left_out(Counter(why for _, _, why in rows))
		else:
			shown = [r for (k, _), parts in pages.items() if k == kind and "left_out" in parts for r in parts["left_out"].rows]
			rows = network_rows(found, out, kind, entries, shown)
			network_pages.put(deliveries.by_folder(kind).key, "left_out", network_pages.LEFT_OUT_COLUMNS, [row[:2] for row in rows])
			before = run_numbers.numbers(kind).get("left_out", {})
			run_numbers.note(kind, left_out={**before, **Counter(why for _, _, why in rows)})
		added[kind] = len(rows)
	return added


def main(argv):
	if len(argv) != 1:
		print(__doc__, file=sys.stderr)
		return 2
	print("lines of the feeds under \"Not in the list\": " + (", ".join(f"{kind} {n}" for kind, n in add_pages(argv[0]).items()) or "none"))
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
