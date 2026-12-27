#!/usr/bin/env python3
"""The lists per country and per position on the results branch (dvbgen/parts.py).

	results/parts.py previous SOURCE OPEN_DIR
		before the checks: SOURCE is the formats/enigma2/ of the results branch of the run before. When its index says a
		full cables.xml or terrestrial.xml is frozen, OPEN_DIR/previous-<kind>.xml becomes the current previous list
		(its parts put together) and the frozen file OPEN_DIR/frozen-<kind>.xml, so the checks of the lists
		(scripts/checks/previous.py) and the retention compare with what really changed. Also keeps the previous index
		(OPEN_DIR/previous-index.json) for the report of networks that are new in the common part.
	results/parts.py write OUT_DIR [--previous OPEN_DIR]
		the parts and index.json in OUT_DIR/formats/enigma2/ (also run by scripts/results/layout.py --previous).
	results/parts.py check OUT_DIR
		the check of the parts and the index (also part of scripts/results/check_published.py).

Exit code 1 on an error.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import parts  # noqa: E402


def main(argv):
	if len(argv) >= 3 and argv[0] == "previous" and os.path.isdir(argv[2]):
		if not os.path.isdir(argv[1]):
			print("no previous formats/enigma2/: nothing to rebuild")
			return 0
		frozen = parts.rebuild_previous(argv[1], argv[2])
		print("frozen in the previous run: " + (", ".join(frozen) if frozen else "none"))
		return 0
	if len(argv) in (2, 4) and argv[0] == "write" and os.path.isdir(argv[1]):
		previous = argv[3] if len(argv) == 4 and argv[2] == "--previous" else None
		try:
			parts.write(argv[1], previous)
		except ValueError as e:
			print(f"error: {e}", file=sys.stderr)
			return 1
		return 0
	if len(argv) == 2 and argv[0] == "check" and os.path.isdir(argv[1]):
		problems = parts.check(argv[1])
		for p in problems:
			print(f"error: {p}", file=sys.stderr)
		return 1 if problems else 0
	print(__doc__)
	return 2


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
