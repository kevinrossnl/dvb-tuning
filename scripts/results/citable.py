#!/usr/bin/env python3
"""The data set others can cite, from a copy of the results branch (dvbgen/citable.py, docs/data/citable-data-set.md). Writes two
files and publishes nothing.

	results/citable.py RESULTS_DIR OUT_DIR [--doi 10.5281/zenodo.1234567] [--revision 2]
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import citable  # noqa: E402


def main():
	p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	p.add_argument("results")
	p.add_argument("out")
	p.add_argument("--doi", help="the DOI the archive site reserved for this version")
	p.add_argument("--revision", type=int, help="2 for the second version in the same month, then 3, ...")
	a = p.parse_args()
	try:
		made = citable.build(a.results, a.out, a.revision, a.doi)
	except (OSError, ValueError) as e:
		print(f"error: {e}", file=sys.stderr)
		return 1
	print(f"{made['archive']}: version {made['version']}, {made['lines']} lines, {os.path.getsize(made['archive']) // 1024} KB")
	print(f"{made['fields']}: the fields of the upload form")
	return 0


if __name__ == "__main__":
	sys.exit(main())
