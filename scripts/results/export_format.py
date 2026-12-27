#!/usr/bin/env python3
"""Write satellites.xml (and cables.xml, terrestrial.xml) in another format of the format register
(dvbgen/formats/registry.py: dvbv5, neutrino, vdr, dvbviewer, kaffeine, satlink, satlook), and check the files as the programs of that format read them.

	export_format.py FORMAT SATELLITES.XML OUT_DIR [--provenance satellites-provenance.json] [--cables cables.xml]
		[--terrestrial terrestrial.xml] [--terrestrial-regions terrestrial-regions.json] [--services services/]
		writes the files of the format in OUT_DIR (with its README.md) and prints a summary (the line of the run
		report). With --provenance, satellite transponders whose only sources are restricted channel lists
		(HansSettings) are left out, in every format (dvbgen/formats/licence.py). Every file written is checked; a
		problem is an error (exit code 1). A run without any transponder writes no file: no error then. An experimental
		format never gives an error: without its files the folder has only the README, and the summary says why.
		--services: the services of the run, for a format that chooses transponders (dvbgen/formats/evidence.py).
	export_format.py --check FORMAT DIR
		only the check, of the folder of a format as published (formats/<format>/ of the results branch); exit code 1
		on a problem or when the folder has no files of the format.
	export_format.py --check-all FORMATS_DIR
		the same for every format of the register in FORMATS_DIR/<format>/ (out/formats of the results workflow); a
		missing folder is a problem too.
	export_format.py --list                 the formats, one per line (compare.sh writes one folder per format)
	export_format.py --title FORMAT         its title, as in the report ("Neutrino")
	export_format.py --report FORMAT [--cables X] [--terrestrial Y]
		the text of the link to its folder in the run report (scripts/results/compare.sh, arrange-report)

Exit code 2 for a wrong command line or a format the register does not have.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import deliveries, provenance  # noqa: E402
from dvbgen.formats import networkxml, registry, satxml  # noqa: E402

DELIVERY_OPTIONS = tuple((f"--{d.folder}", d.key) for d in deliveries.NETWORKS)  # --cables FILE, --terrestrial FILE


def option(argv, name):
	return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None


def lookup(name):
	try:
		return registry.get(name)
	except KeyError:
		print(f"{name}: not a format of the register ({', '.join(f.name for f in registry.EXPORTS)})", file=sys.stderr)
		return None


def report_problems(directory, problems):
	"""The problems on stderr. -> exit code."""
	for p in problems[:200]:
		print(f"error: {directory}/{p}", file=sys.stderr)
	return 1 if problems else 0


def check(fmt, directory):
	"""The check of the folder of a format as published: problems on stderr. Only an experimental format may have no files.
	-> exit code."""
	if not os.path.isdir(directory):
		print(f"error: {directory}: missing", file=sys.stderr)
		return 1
	count, problems = registry.check_folder(fmt, directory)
	code = report_problems(directory, problems)
	if not count and not fmt.experimental:
		print(f"error: {directory}: no {fmt.title} files", file=sys.stderr)
		code = 1
	return code


def with_region_ids(nets, path):
	"""The networks with the stable IDs of terrestrial-regions.json (dvbgen/region_ids.py), by country and name: the
	other formats name the file of a region after its ID."""
	import json
	from dataclasses import replace
	with open(path, encoding="utf-8") as f:
		ids = {(r["countrycode"], r["name"]): r["id"] for r in json.load(f)["regions"]}
	return [replace(n, region_id=ids.get((n.countrycode, n.name))) for n in nets]


def export(fmt, argv):
	satellites_path, directory = argv[0], argv[1]
	entries = provenance.read(option(argv, "--provenance")) if "--provenance" in argv else None
	lists = {"satellite": satxml.read(satellites_path)}
	lists.update({d: networkxml.read(option(argv, name), d) for name, d in DELIVERY_OPTIONS if option(argv, name)})
	if "terrestrial" in lists and option(argv, "--terrestrial-regions"):
		lists["terrestrial"] = with_region_ids(lists["terrestrial"], option(argv, "--terrestrial-regions"))
	summary, problems = registry.make_files(fmt, directory, lists, entries, registry.created_header(satellites_path),
		option(argv, "--services"))
	print(summary)
	return report_problems(directory, problems)


def main(argv):
	if argv == ["--list"]:
		print("\n".join(f.name for f in registry.EXPORTS))
		return 0
	if len(argv) == 2 and argv[0] == "--title":
		fmt = lookup(argv[1])
		if fmt:
			print(fmt.title)
		return 0 if fmt else 2
	if len(argv) >= 2 and argv[0] == "--report":
		fmt = lookup(argv[1])
		if fmt and fmt.report:
			print(registry.report_text(fmt, {d for name, d in DELIVERY_OPTIONS if option(argv, name)}))
		return 0 if fmt and fmt.report else 2
	if len(argv) == 3 and argv[0] == "--check":
		fmt = lookup(argv[1])
		if not fmt or fmt not in registry.EXPORTS:
			return 2
		code = check(fmt, argv[2])
		if code == 0:
			print(f"{argv[2]}: the {fmt.title} files are in the format")
		return code
	if len(argv) == 2 and argv[0] == "--check-all":
		codes = []
		for fmt in registry.EXPORTS:
			directory = os.path.join(argv[1], fmt.name)
			codes.append(check(fmt, directory))
			if codes[-1] == 0:
				print(f"{directory}: the {fmt.title} files are in the format")
		return max(codes)
	if len(argv) < 3 or any(a.startswith("-") for a in argv[:3]):
		print(__doc__)
		return 2
	fmt = lookup(argv[0])
	if not fmt or fmt not in registry.EXPORTS:
		return 2
	return export(fmt, argv[1:])


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
