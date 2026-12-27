#!/usr/bin/env python3
"""Check the whole results folder before it is published (dvbgen/published.py): every JSON file parses and has
its keys, the provenance files describe exactly their lists, short fixed names in report/, the title of README.md,
sources/ and SOURCES.md name the same files, SHA256SUMS covers every list, terrestrial-official.json names every
terrestrial feed, every list below the size the receivers accept (a warning from 90% of it).

	results/check_published.py OUT_DIR

Exit code 1 when there is an error, else 0 (also with warnings). In a GitHub workflow the findings are also shown as annotations.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import published  # noqa: E402


def main(argv):
	if len(argv) != 1 or argv[0].startswith("-") or not os.path.isdir(argv[0]):
		print(__doc__)
		return 2
	findings = published.check(argv[0])
	annotate = os.environ.get("GITHUB_ACTIONS") == "true"
	for f in findings:
		print(f"::{f.level}::{f.text}" if annotate else f"{f.level}: {f.text}")
	errors = [f for f in findings if f.level == "error"]
	print(f"{argv[0]}: {len(errors)} errors in the published files ({len(findings) - len(errors)} warnings)")
	return 1 if errors else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
