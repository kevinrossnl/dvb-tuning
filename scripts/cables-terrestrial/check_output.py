#!/usr/bin/env python3
"""Check cables.xml or terrestrial.xml before it is published (dvbgen/checks.py, check_networks): a line outside the
broadcasting bands (cable 47-999 MHz, terrestrial 47-862 MHz) is an error.

	cables-terrestrial/check_output.py CABLES_OR_TERRESTRIAL.XML [--report README.md]

The kind of file comes from its root element. Exit code 1 when there is an error, else 0. --report appends the section
"Output check: <file>" to a report and its lines to the report pages per country (dvbgen/report_pages.py). In a GitHub workflow the findings are also shown as annotations.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import checks, deliveries, networks, plausibility, provenance  # noqa: E402
from dvbgen.formats import networkxml  # noqa: E402


def main(argv):
	if not argv or argv[0].startswith("-"):
		print(__doc__)
		return 2
	report = argv[argv.index("--report") + 1] if "--report" in argv else None
	delivery = networkxml.delivery_of(Path(argv[0]).read_bytes())
	if delivery not in checks.FREQUENCY_LIMITS:
		print(f"{argv[0]}: no cables.xml or terrestrial.xml")
		return 2
	folder = deliveries.get(delivery).folder
	# the keys of the list, when its provenance file is next to it
	nets = networks.read_output(argv[0], delivery, os.path.join(os.path.dirname(argv[0]), provenance.file_name(folder)))
	try:  # the frequencies as they are written: enigma2 divides a cable frequency of 1 GHz or more by 10
		written = networkxml.parse_layout(Path(argv[0]).read_text(encoding="utf-8"), delivery)
	except ValueError as e:
		written, unreadable = nets, [checks.Finding("error", 0, str(e))]
	else:
		unreadable = []
	keys = {n.name: n.key for n in nets}
	for n, plain in zip(written, networks.plain_names(written, delivery)):
		n.key = keys.get(plain.name, n.key)
	outside = checks.check_networks(written, delivery)
	findings = unreadable + outside
	# Impossible values are errors that stop the publication
	impossible = plausibility.impossible_networks(nets, delivery)
	findings += [checks.Finding("error", 0, f"{f.text}: {f.why} ({plausibility.IMPOSSIBLE[f.check]})") for f in impossible]
	plausible = plausibility.networks(nets, delivery)  # The doubtful cases, warnings in the report only
	annotate = os.environ.get("GITHUB_ACTIONS") == "true"
	for f in findings:
		print(f"::{f.level}::{f.text}" if annotate else f"{f.level}: {f.text}")
	if report:
		with open(report, "a", encoding="utf-8") as file:
			file.write("\n" + "\n".join(checks.markdown(findings, Path(argv[0]).name, delivery)) + "\n")
			file.write("\n" + "\n".join(plausibility.markdown(plausible, Path(argv[0]).name, impossible)) + "\n")
	errors = sum(f.level == "error" for f in findings)
	print(f"{argv[0]}: {errors} errors, {len(findings) - errors} warnings, {len(plausible)} plausibility warnings")
	return 1 if errors else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
