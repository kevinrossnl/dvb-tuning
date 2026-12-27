#!/usr/bin/env python3
"""Check satellites.xml before it is published (dvbgen/checks.py): no satellite without transponders (error), not
two satellite names on one position and no name whose position differs from its entry (warnings), no value that can
not exist and no line the reader has to skip (errors, dvbgen/plausibility.py impossible_satellites); with --report also
the section "Plausibility" (dvbgen/plausibility.py: the doubtful cases as warnings, the impossible values as
errors), and every row of the report pages per position: this is the list as it is published, so the rows that wait since
`dvbgen combine` get their place here (dvbgen/report.py finish()).

	satellites/check_output.py SATELLITES.XML [--report README.md]

Exit code 1 when there is an error, else 0. --report appends the section "Output check" to a report. In a GitHub
workflow the findings are also shown as annotations.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import checks, plausibility, report as satellite_report  # noqa: E402
from dvbgen.formats import satxml  # noqa: E402


def main(argv):
	if not argv or argv[0].startswith("-"):
		print(__doc__)
		return 2
	report = argv[argv.index("--report") + 1] if "--report" in argv else None
	skipped = []
	with open(argv[0], encoding="utf-8") as f:
		satellites = satxml.parse(f.read(), source=argv[0], problems=skipped)
	findings = own = checks.check(satellites)
	# Impossible values and lines the reader skipped are errors: they stop the publication
	impossible = plausibility.impossible_satellites(satellites)
	findings = findings + [checks.Finding("error", f.where, f"{f.text}: {f.why} ({plausibility.IMPOSSIBLE[f.check]})") for f in impossible]
	findings += [checks.Finding("error", 0, f"{line} (a line enigma2 can not read)") for line in skipped]
	plausible = plausibility.satellites(satellites)  # The doubtful cases, warnings in the report only
	annotate = os.environ.get("GITHUB_ACTIONS") == "true"
	for f in findings:
		print(f"::{f.level}::{f.text}" if annotate else f"{f.level}: {f.text}")
	if report:
		state = os.path.join(os.path.dirname(argv[0]), "satellites-retention.json")  # the lines that wait to be removed
		numbers = satellite_report.finish(satellites, satellite_report.waiting(state))
		checks.add_pages("satellites", own)
		plausibility.add_pages("satellites", plausible, impossible)
		with open(report, "a", encoding="utf-8") as file:
			file.write("\n" + "\n".join(checks.markdown(findings)) + "\n")
			file.write("\n" + "\n".join(plausibility.markdown(plausible, "satellites.xml", impossible)) + "\n")
			if numbers:
				file.write("\n" + "\n".join(satellite_report.pages_markdown(satellite_report.numbers())) + "\n")
	errors = sum(f.level == "error" for f in findings)
	print(f"{argv[0]}: {errors} errors, {len(findings) - errors} warnings, {len(plausible)} plausibility warnings")
	return 1 if errors else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
