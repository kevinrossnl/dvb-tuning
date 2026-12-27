#!/usr/bin/env python3
"""How complete the lists are (dvbgen/completeness.py, docs/data/completeness.md): reports/completeness.md and
metadata/completeness.json, from what the run already has.

	results/completeness.py OUT_DIR [--open OPEN_DIR] [--feeds FEEDS_DIR]

OUT_DIR: the output of compare.sh while it works (then with --open, for which sources were delivered), or a copy of the results
branch. When the page can not be made nothing is written and the exit code is 1; the run goes on without it, as it is
information only.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import completeness, run_info  # noqa: E402


def main(argv):
	p = argparse.ArgumentParser(prog="completeness.py", description="how complete the lists are")
	p.add_argument("out")
	p.add_argument("--open")
	p.add_argument("--feeds", default="inputs/feeds")
	a = p.parse_args(argv)
	try:
		report = completeness.write(a.out, run_info.sources_of(a.open, a.feeds) if a.open else None)
	except Exception as e:  # noqa: BLE001 - information only: whatever is wrong, the run goes on
		print(f"error: no completeness report: {type(e).__name__}: {e}", file=sys.stderr)
		return 1
	for kind, n in report["lists"].items():
		print(f"{kind}: {n['lines']} lines, " + (f"{n['official']} official, " if "official" in n else "") + f"{n['measured']} measured")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
