"""Everything the published files say about a line: is it in the list, which sources have it, why it is not there, when it changed.

	python3 -m dvbgen explain --results DIR [--history GIT_DIR [--history-ref REF]] PLACE [MHZ]

	python3 -m dvbgen explain --results results 19.2E 11494       a satellite position
	python3 -m dvbgen explain --results results NL-ziggo 474      a provider, by its key or a part of its name
	python3 -m dvbgen explain --results results Enschede          a town: the regions it is in

DIR is a copy of the results branch. The answer is that of "Find a line" on the search page of the website: the same query on the
same data set (dvbgen/search_data.py). Without --history only the newest change of every list is known.
"""
import argparse
import os
import sys
import tempfile

from . import dataset, history, search_data

NOTHING = "Nothing found: no line, no reason and no change with this place and frequency."


def text(columns, rows):
	"""The answer for a person: a line per found line, with what else is known below it."""
	out = []
	for row in rows:
		r = dict(zip(columns, row))
		out.append(f"{r['found']}: {r['name']}: {r['line']}")
		if r["sources"]:
			count = f" ({r['independent']} independent)" if r["independent"] else ""
			out.append(f"    sources: {r['sources']}{count}")
		if r["note"]:
			out.append(f"    {r['note']}")
	return "\n".join(out or [NOTHING])


def main(argv):
	p = argparse.ArgumentParser(prog="dvbgen explain", description="is a line in the lists, and why (not)")
	p.add_argument("--results", required=True, metavar="DIR", help="a copy of the results branch")
	p.add_argument("--history", metavar="GIT_DIR", help="a git repository with the history branch, for the changes of before")
	p.add_argument("--history-ref", default="history", help="the ref of the history branch in it (default history)")
	p.add_argument("place", help="19.2E, a country code, a provider, a region, their key, or a town")
	p.add_argument("mhz", nargs="?", default="", help="the frequency in MHz (2 MHz around it); without it every line")
	p.add_argument("polarization", nargs="?", choices=("H", "V", "L", "R", "h", "v", "l", "r"), help="only this polarization")
	a = p.parse_args(argv)
	try:
		float(a.mhz.replace(",", ".") or 0)
	except ValueError:
		p.error(f"{a.mhz!r} is no frequency in MHz")
	if not os.path.isdir(a.results):
		p.error(f"{a.results}: no folder")
	runs = history.collect(a.history, a.history_ref) if a.history else []
	with tempfile.TemporaryDirectory() as tmp:
		path = os.path.join(tmp, search_data.DATABASE)
		search_data.write_database(dataset.load(a.results), path, runs)
		columns, rows = search_data.ask(path, "line", place=a.place, mhz=a.mhz)
	if a.polarization:
		rows = [r for r in rows if f" {a.polarization.upper()} " in f" {r[columns.index('line')]} "]
	print(text(columns, rows))
	return 0 if rows else 1


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
