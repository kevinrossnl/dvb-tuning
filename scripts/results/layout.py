#!/usr/bin/env python3
"""Put the flat output of scripts/results/compare.sh in the layout of the results branch (dvbgen/layout.py): formats/enigma2/,
formats/dvbv5/ (with dvbv5.tar.gz), metadata/, reports/; links of the Markdown files fixed.

	results/layout.py OUT_DIR [--previous OPEN_DIR]
		in place, with the lists per country and per position (dvbgen/parts.py: formats/enigma2/<kind>/ and index.json;
		OPEN_DIR has previous-<kind>.xml and frozen-<kind>.xml of the run before, for a full list above the limit of
		the receivers); then checks the layout (exit code 1 on a problem)
	results/layout.py --check OUT_DIR     only the check
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import layout, parts  # noqa: E402


def main(argv):
	only_check = argv[:1] == ["--check"]
	args = argv[1:] if only_check else argv
	previous = None
	if not only_check and len(args) == 3 and args[1] == "--previous":
		previous, args = args[2], args[:1]
	if len(args) != 1 or args[0].startswith("-") or not os.path.isdir(args[0]):
		print(__doc__)
		return 2
	if not only_check:
		try:
			moves = layout.apply(args[0])
		except ValueError as e:
			print(f"error: {e}", file=sys.stderr)
			return 1
		print(f"{args[0]}: {len(moves)} files put in their place")
		try:
			index = parts.write(args[0], previous)
		except ValueError as e:
			print(f"error: {e}", file=sys.stderr)
			return 1
		print(f"{args[0]}: {len(index['parts'])} parts per country and position")
	problems = layout.check(args[0])
	for p in problems:
		print(f"error: {p}", file=sys.stderr)
	return 1 if problems else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
