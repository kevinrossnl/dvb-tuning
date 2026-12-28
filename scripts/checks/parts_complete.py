#!/usr/bin/env python3
"""Whether the parts of the tests (tests/split_tests.py) together ran every test, for the job unit of tests.yml.

	parts_complete.py FOLDER     FOLDER: the reports of the parts of one Python version (pytest --part-report), *.json

A part writes its report only after a run without a failure. Exit status 1 when a part is missing, when two parts did not
find the same tests, or when a test ran in no part or in more than one. Prints the number of tests.
"""
import collections
import json
import pathlib
import sys

FORMAT = 1  # tests/split_tests.py


def problems(reports):
	"""What is wrong with the reports, one line each; an empty list when every test ran once."""
	if not reports:
		return ["no part has a report: no tests ran, or a test failed"]
	if any(r.get("format") != FORMAT for r in reports):
		return ["a report of another format"]
	parts = {r["parts"] for r in reports}
	if len(parts) != 1:
		return [f"the reports are of a division in {sorted(parts)} parts"]
	expected, given = list(range(1, parts.pop() + 1)), sorted(r["part"] for r in reports)
	if given != expected:
		return [f"the parts {given} have a report, not {expected}: the others failed or did not run"]
	found = reports[0]["found"]
	if not found:
		return ["no tests found"]
	if any(r["found"] != found for r in reports):
		return ["the parts did not find the same tests"]
	count = collections.Counter(t for r in reports for t in r["ran"])
	out = [f"ran {count[t]} times: {t}" for t in found if count[t] != 1]
	return out + [f"ran but not found: {t}" for t in sorted(set(count) - set(found))]


def main(argv):
	if len(argv) != 1:
		sys.exit(__doc__)
	reports = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(pathlib.Path(argv[0]).rglob("*.json"))]
	wrong = problems(reports)
	for line in wrong[:20]:
		print(f"::error::{line}")
	if wrong:
		return 1
	total, skipped = len(reports[0]["found"]), sum(r["skipped"] for r in reports)
	print(f"{total} tests in {len(reports)} parts, every test once: {total - skipped} passed, {skipped} skipped")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
