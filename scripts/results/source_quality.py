#!/usr/bin/env python3
"""The quality report per source (dvbgen/source_quality.py, docs/data/source-quality.md), written in the results folder
after the layout step (scripts/results/layout.py) and before the checksums.

	results/source_quality.py OUT_DIR [--previous PREVIOUS_RESULTS_DIR] [--day YYYY-MM-DD]

PREVIOUS_RESULTS_DIR: a copy of the results branch of the run before (provenance/, sources/, state/); without it, or without the
state in it, the measurement of who reports first starts with this run. When the report can not be made, the state of
the run before is kept, so the measurement goes on in the next run, and the exit code is 1 (the workflow then publishes
without the report: it is information only).
"""
import argparse
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import layout, source_quality  # noqa: E402


def keep_state(previous, out):
	name = os.path.join(*layout.QUALITY_STATE.split("/"))
	if previous and os.path.isfile(os.path.join(previous, name)):
		os.makedirs(os.path.join(out, layout.STATE), exist_ok=True)
		shutil.copyfile(os.path.join(previous, name), os.path.join(out, name))


def main(argv):
	p = argparse.ArgumentParser(prog="source_quality.py", description="the quality report per source")
	p.add_argument("out")
	p.add_argument("--previous")
	p.add_argument("--day")
	a = p.parse_args(argv)
	start = time.monotonic()
	previous = a.previous if a.previous and os.path.isdir(a.previous) else None
	try:
		report = source_quality.write(a.out, previous, a.day)
	except Exception as e:  # noqa: BLE001 - information only: whatever is wrong, the state must survive
		print(f"error: no quality report: {type(e).__name__}: {e}", file=sys.stderr)
		keep_state(previous, a.out)
		return 1
	size = sum(os.path.getsize(os.path.join(a.out, n)) for n in (layout.place(source_quality.REPORT), layout.QUALITY_STATE))
	print(f"{a.out}: {sum(len(t['sources']) for t in report['types'].values())} sources, "
		f"{sum(t['events'] for t in report['types'].values())} changes since {report['measured_since']}, "
		f"{size // 1024} KB, {time.monotonic() - start:.1f} s")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
