#!/usr/bin/env python3
"""The code coverage of the unit tests as Markdown, for the job summary of tests.yml (tests/README.md, "Coverage").

	coverage_summary.py coverage.json [--lowest N] [--baseline MAIN.json] [--save-total OUT.json]

Reads the JSON report of coverage.py (pytest --cov-report=json): the total, one line per part of the code (the
generator, the shared client code, the plugin, the lite plugin, the scripts) and the N files with the lowest coverage
(default 15). With --baseline (the total of main, coverage_baseline.py) also the difference with main, and a warning
when the coverage dropped by more than 0.5 percentage point (a warning only, the run
stays green). --save-total writes the total and GITHUB_SHA, the artifact coverage-total of a main run. Information
only: the exit code is 0 whatever the numbers (also without a baseline), 1 only when coverage.json can not be read.
"""
import json
import os
import sys

MAX_DROP = 0.5  # percentage point compared with main; more only warns

PARTS = [
	("dvbgen/", "generator (dvbgen)"),
	("clients/common/", "shared client code (clients/common)"),
	("clients/enigma2/", "enigma2 plugin logic"),
	("clients/enigma2-lite/", "lite plugin"),
	("clients/tvheadend/", "TVHeadend client"),
	("scripts/", "scripts"),
]


def percent(covered, total):
	return 100.0 if not total else 100.0 * covered / total


def counts(summary):
	"""(covered, total) of a coverage.py summary: lines and branches together, as coverage.py's own total."""
	return (summary.get("covered_lines", 0) + summary.get("covered_branches", 0),
		summary.get("num_statements", 0) + summary.get("num_branches", 0))


def comparison(total, base):
	"""The lines about the difference with main: nothing to compare with, the difference, and a warning above MAX_DROP."""
	if not base:
		return ["No coverage of main to compare with (no artifact coverage-total of a passed main run yet).", ""]
	now, then = float(total.get("percent_covered", 0.0)), float(base["percent_covered"])
	diff = round(now - then, 1)
	sha = str(base.get("sha", ""))[:7] or "?"
	lines = [f"Compared with main ({sha}): {then:.1f}% → {now:.1f}% ({diff:+.1f} pp).", ""]
	if round(then - now, 2) > MAX_DROP:
		lines += ["> [!WARNING]", f"> The coverage dropped by {then - now:.1f} percentage points compared with main "
			f"({sha}), more than {MAX_DROP}. A warning only: the run stays green.", ""]
	return lines


def markdown(report, lowest=15, base=False):
	files = report.get("files") or {}
	total = report.get("totals") or {}
	lines = ["## Code coverage of the unit tests", "",
		f"**{total.get('percent_covered', 0.0):.1f}%** of the lines and branches ({total.get('covered_lines', 0)} of "
		f"{total.get('num_statements', 0)} lines, {total.get('covered_branches', 0)} of {total.get('num_branches', 0)} "
		"branches). Information only: no lower bound fails the run. The HTML report is the artifact coverage-html.", "",
		]
	if base is not False:
		lines += comparison(total, base)
	lines += ["| Part | Files | Coverage |", "|---|---:|---:|"]
	for prefix, name in PARTS:
		mine = [f["summary"] for path, f in files.items() if path.replace("\\", "/").startswith(prefix)]
		if not mine:
			continue
		covered = sum(counts(s)[0] for s in mine)
		all_ = sum(counts(s)[1] for s in mine)
		lines.append(f"| {name} | {len(mine)} | {percent(covered, all_):.1f}% |")
	ranked = sorted(files.items(), key=lambda item: (item[1]["summary"].get("percent_covered", 0.0), item[0]))[:lowest]
	if ranked:
		lines += ["", f"The {len(ranked)} files with the lowest coverage:", "", "| File | Lines | Coverage |", "|---|---:|---:|"]
		for path, f in ranked:
			s = f["summary"]
			lines.append(f"| `{path}` | {s.get('num_statements', 0)} | {s.get('percent_covered', 0.0):.1f}% |")
	return "\n".join(lines) + "\n"


def main(argv):
	if not argv or argv[0].startswith("-"):
		print(__doc__)
		return 2
	def option(name):
		return argv[argv.index(name) + 1] if name in argv else None
	lowest = int(option("--lowest") or 15)
	try:
		with open(argv[0], encoding="utf-8") as f:
			report = json.load(f)
	except (OSError, ValueError) as e:
		print(f"no coverage report: {e}")
		return 1
	if option("--save-total"):
		with open(option("--save-total"), "w", encoding="utf-8") as f:
			json.dump({"percent_covered": (report.get("totals") or {}).get("percent_covered", 0.0),
				"sha": os.environ.get("GITHUB_SHA", "")}, f)
		return 0
	base = False
	if option("--baseline"):
		try:
			with open(option("--baseline"), encoding="utf-8") as f:
				base = json.load(f)
			float(base["percent_covered"])
		except (OSError, ValueError, KeyError, TypeError):
			base = None
	sys.stdout.write(markdown(report, lowest, base))
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
