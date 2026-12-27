"""README.md files for the folders of the results branch (scripts/results/compare.sh, after everything else is written):

	sources/README.md and sources/<satellites|cables|terrestrial>/README.md: what is in the folder, one line per file
	with its origin and licence (the tables of dvbgen/per_source.py and dvbgen/networks.py);
	services/README.md and services/<satellites|cables|terrestrial>/README.md (only when the run wrote services/): what a
	group is and how many there are; the cable and terrestrial folders exist also without groups, with a README that
	says how they fill.

The texts hold no date, so a README changes only when its folder changes.
"""
import os
import sys

from . import deliveries
from . import per_source as persource
from .model import CABLE, FOLDERS, SATELLITE, TERRESTRIAL

UPLOADS = tuple(d.key for d in deliveries.DELIVERIES if d.uploads)  # the kinds with services

TITLE = deliveries.values("title")
XML = deliveries.values("filename")
GROUP = {SATELLITE: "the orbital position (`19.2E`, `0.8W`)", CABLE: "the network key of the cable provider in cables.xml "
	"(`<country>-<compact name>`, for example `AT-beispielnetz`)", TERRESTRIAL: "the network key of the terrestrial region "
	"in terrestrial.xml (`<country>-<compact name>`)"}
OPT_IN = ("No services yet: this folder fills through the scans of receivers whose owners switched on the opt-in for "
	"{what} (see docs/plugin/what-is-uploaded.md of the main branch, \"Cable and terrestrial: opt-in\"); a group needs receivers of "
	"at least 2 accounts.")


def _write(path, text, written, out):
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		f.write(text)
	written.append(os.path.relpath(path, out).replace(os.sep, "/"))


def _xml_files(folder):
	return sorted(n for n in os.listdir(folder) if n.endswith(".xml")) if os.path.isdir(folder) else []


def _cell(text):
	return " ".join(text.split()).replace("|", "\\|")


def _source_rows(delivery, names):
	rows = []
	for file in names:
		name = file[:-4]
		if delivery == SATELLITE:
			info = persource.SOURCES.get(name)
			origin, licence = (info.origin, info.licence) if info else (name, "the terms of that source")
		else:
			from . import networks  # only with cable or terrestrial files (it needs the country table of the plugin)
			from .official import registry
			official = registry.BY_NAME.get(name)
			origin, licence = networks.source_info(name, delivery, {name: (f"[{official.title}]({official.page})",
				"; ".join(t for t in (official.terms, official.attribution) if t))} if official else None)
		rows.append(f"| [{file}]({file}) | {_cell(origin)} | {_cell(licence)} |")
	return rows


def write_results(out):
	"""Write the READMEs of OUT (a compare.sh output folder). -> the files written, relative to OUT."""
	written = []
	src = os.path.join(out, "sources")
	present = [d for d in deliveries.KEYS if _xml_files(os.path.join(src, FOLDERS[d]))]
	if present:
		lines = ["# Files per source", "",
			"What every open list and feed says on its own, in the layout of the combined file, each with the licence "
			"of its source (the combined files are under GPL-2.0-or-later; the files "
			"here keep the terms of their source: see SOURCES.md). "
			"Receiver scans have no file of their own.", ""]
		lines += [f"- [{FOLDERS[d]}/]({FOLDERS[d]}/): one {XML[d]} per source" for d in present]
		_write(os.path.join(src, "README.md"), "\n".join(lines) + "\n", written, out)
		for d in present:
			names = _xml_files(os.path.join(src, FOLDERS[d]))
			how = ("every line of that source the generator read, with the values as the source gives them, positions "
				"aligned like the combined satellites.xml and the satellite names of that source" if d == SATELLITE else
				f"every network of that source as the generator read it, in the layout of the combined {XML[d]}")
			lines = [f"# {TITLE[d]}: one {XML[d]} per source", "",
				f"One file per source: {how}. Each passes the same enigma2 reading check as the combined file before it is "
				"published. The first lines of each file name the source and its licence.", "",
				"| File | Source | Licence |", "|---|---|---|"] + _source_rows(d, names)
			_write(os.path.join(src, FOLDERS[d], "README.md"), "\n".join(lines) + "\n", written, out)
	srv = os.path.join(out, "services")
	if os.path.isdir(srv):
		lines = ["# Services", "",
			"The services (channels) the sources report, per group: `services.json` (the data; format and fields in "
			"docs/data/services.md and schemas/services.schema.json of the main branch), `lamedb5` (the same for enigma2) and "
			"`channels.dvbv5` (the same for Linux DVB programs) and `channels.conf` (the same for VDR). In `services.json` the delivery system is written in "
			"the singular (`\"delivery\": \"cable\"`).", ""]
		lines += [f"- [{FOLDERS[d]}/]({FOLDERS[d]}/): {TITLE[d].lower()}, one folder per {GROUP[d].split(' (')[0][4:]}"
			for d in UPLOADS]
		_write(os.path.join(srv, "README.md"), "\n".join(lines) + "\n", written, out)
		for d in UPLOADS:
			folder = os.path.join(srv, FOLDERS[d])
			groups = sorted(g for g in os.listdir(folder) if os.path.isdir(os.path.join(folder, g))) if os.path.isdir(folder) else []
			if not groups and d == SATELLITE:
				continue
			os.makedirs(folder, exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
			lines = [f"# {TITLE[d]} services", ""]
			if groups:
				lines += [f"{len(groups)} groups in this run. A group (folder) is named after {GROUP[d]} and holds "
					"`services.json`, `lamedb5`, `channels.dvbv5` and `channels.conf` (VDR).", "", ", ".join(f"[{g}]({g}/services.json)" for g in groups)]
			else:
				lines += [OPT_IN.format(what=d), "",
					f"A group (folder) will be named after {GROUP[d]}."]
			_write(os.path.join(folder, "README.md"), "\n".join(lines) + "\n", written, out)
	return written


def main(argv):
	if len(argv) != 1:
		print("usage: python -m dvbgen readmes OUT_DIR", file=sys.stderr)
		return 2
	print(f"{len(write_results(argv[0]))} README files written")
	return 0
