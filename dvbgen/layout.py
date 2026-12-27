"""The layout of the results branch: which file is published where.

	README.md, LICENSE, SOURCES.md, CHANGES.md, SHA256SUMS      the top level: nothing else
	formats/enigma2/  satellites.xml, cables.xml, terrestrial.xml, atsc.xml, SHA256SUMS (the files the receivers install), and
	                  the lists per country and per position (dvbgen/parts.py): index.json, terrestrial/<cc>.xml and
	                  _common.xml, cables/<cc>.xml, _common.xml and _common-short.xml, satellites/<position>.xml
	formats/dvbv5/    dvb-s/, dvb-c/, dvb-t/, dvbv5.tar.gz, README.md, SHA256SUMS (dvbgen/formats/dvbv5.py)
	formats/neutrino/ satellites.xml, cables.xml, cables/ and terrestrial/<country>.xml, neutrino.tar.gz, README.md, SHA256SUMS
	                  (dvbgen/formats/neutrino.py)
	formats/vdr/      dvb-s/, dvb-c/, dvb-t/ with channels.conf files, vdr.tar.gz, README.md, SHA256SUMS
	                  (dvbgen/formats/vdr.py)
	formats/dvbviewer/ dvbviewer.tar.gz with <position>.ini, README.md, SHA256SUMS (dvbgen/formats/dvbviewer.py)
	formats/kaffeine/ kaffeine.tar.gz with scanfile.dvb, README.md, SHA256SUMS (dvbgen/formats/kaffeine.py)
	formats/satlink/  experimental: user_db.bin, satellites.txt, satlink.tar.gz, README.md, SHA256SUMS (dvbgen/formats/satlink.py)
	formats/satlook/  experimental: <region>.smd, satellites.txt, satlook.tar.gz, README.md, SHA256SUMS (dvbgen/formats/satlook.py)
	                  (formats for programs on a PC: only as the archive, archive_only in the register)
	                  (every format of the format register dvbgen/formats/registry.py has its folder formats/<format>/;
	                  docs/maintainers/adding-a-format.md)
	services/         the services (dvbgen/services.py)
	metadata/         the JSON files next to the lists: run.json (dvbgen/run_info.py), <kind>-changes.json (the extract the
	                  receivers read), <kind>-changes-full.json, <kind>-regions.json and <kind>-region-map.json, and the checks
	provenance/       which source gave which value: <kind>/<code>.json per country or position (dvbgen/provenance.py), SHA256SUMS
	reports/          the reports in Markdown: <kind>/<code>.md per country or position (dvbgen/report_pages.py), SHA256SUMS
	sources/          one file per source (dvbgen/per_source.py, dvbgen/networks.py)
	state/            what the next run needs of this one, for nobody else

PUBLISHED says of every file whether it is fixed (a contract: its name and meaning stay, it only gets more fields), info
(public, it may change) or internal (state/); status() gives the answer and check() refuses a file it does not know.
docs/data/results-layout.md explains it to users. The history branch keeps a few of these files of every run at the same
place (HISTORY_FILES of .github/workflows/results.yml).

scripts/results/compare.sh writes the lists, the JSON files and the reports of the top level flat (in one folder, the dvbv5
files in dvbv5/, the Neutrino files in neutrino/, the VDR files in vdr/), as the checks of the lists read them, and
reports/, sources/ and services/ already in their place; apply() then puts every file in its place, makes the links
between the Markdown files fit the new places, splits the provenance per country and position and writes the archive of every format (formats/dvbv5/dvbv5.tar.gz,
formats/neutrino/neutrino.tar.gz, formats/vdr/vdr.tar.gz). The results workflow runs
it (scripts/results/layout.py) after the checks of the lists and before the checksums. place() gives the published
path of a file name of the flat folder; find() that path in a results folder.
"""
import os
import posixpath
import re
import shutil

from . import deliveries
from .formats import registry

TOP_FILES = ("README.md", "LICENSE", "SOURCES.md", "CHANGES.md", "SHA256SUMS")
TOP_FOLDERS = ("formats", "services", "metadata", "provenance", "reports", "sources", "state")
LISTS = deliveries.FILES  # satellites.xml, cables.xml, terrestrial.xml, atsc.xml
ENIGMA2 = registry.get("enigma2").folder  # formats/enigma2
METADATA = "metadata"
PROVENANCE = "provenance"
REPORTS = "reports"
STATE = "state"
QUALITY_STATE = f"{STATE}/sources-quality.json"  # written in its place (dvbgen/source_quality.py)
SOURCES = "sources"  # one file per source (dvbgen/per_source.py, dvbgen/networks.py)
# The formats come from the format register (dvbgen/formats/registry.py).
# folder of the flat output (<format>/) -> its place: formats/<format>
FLAT_FORMATS = {f.name: f.folder for f in registry.EXPORTS}
FORMATS = registry.NAMES  # the folders of formats/
# folders with a SHA256SUMS of their own (scripts/results/version.py), so the one at the top stays short
OWN_SUMS = tuple(f.folder for f in registry.FORMATS) + (PROVENANCE, REPORTS)
PART_FOLDERS = tuple(d.folder for d in deliveries.DELIVERIES if d.parts)  # formats/enigma2/<kind>/: the parts (dvbgen/parts.py)
PART_NAME = re.compile(r"^(_common|_common-short|[a-z]{2}|\d{1,3}\.\d[ew])\.xml$")
WITH_REGIONS = ("cables", "terrestrial")  # their regions have stable IDs (dvbgen/region_ids.py)
# What the receivers look up in the SHA256SUMS at the top: first in it, as the shell client reads its first 64 KB.
RECEIVER_FILES = (f"{ENIGMA2}/SHA256SUMS",) + tuple(f"{METADATA}/{d.folder}-changes.json" for d in deliveries.DELIVERIES) \
	+ tuple(f"{METADATA}/{kind}-{name}.json" for kind in WITH_REGIONS for name in ("region-map", "regions"))

FIXED, INFO, INTERNAL = "fixed", "info", "internal"
# (path, status), the first that fits counts. <kind>: a folder of dvbgen/deliveries.py, <regions>: one of WITH_REGIONS,
# <code>: a country or position (nl, 19.2e), <name>: one name of a file; a path that ends in / is everything below it.
PUBLISHED = (
	("README.md", INFO),
	("CHANGES.md", INFO),
	("SOURCES.md", INFO),
	("LICENSE", INFO),
	("SHA256SUMS", FIXED),
	("formats/README.md", INFO),
	("formats/satlink/", INFO),  # experimental
	("formats/satlook/", INFO),  # experimental
	("formats/", FIXED),
	("services/README.md", INFO),
	("services/<kind>/README.md", INFO),
	("services/", FIXED),
	("metadata/run.json", FIXED),
	("metadata/<kind>-changes.json", FIXED),
	("metadata/<kind>-changes-full.json", FIXED),
	("metadata/<regions>-regions.json", FIXED),
	("metadata/<regions>-region-map.json", FIXED),
	("metadata/left-out.json", INFO),
	("metadata/not-listed.json", INFO),
	("metadata/satellites-positions.json", INFO),
	("metadata/satellites-reception.json", INFO),
	("metadata/terrestrial-official.json", INFO),
	("metadata/sources-quality.json", INFO),
	("metadata/completeness.json", INFO),
	("provenance/SHA256SUMS", INFO),
	("provenance/<kind>/<code>.json", INFO),
	("reports/SHA256SUMS", INFO),
	("reports/<name>.md", INFO),
	("reports/<kind>/<code>.md", INFO),
	("sources/", INFO),
	("state/<kind>-retention.json", INTERNAL),
	("state/sources-quality.json", INTERNAL),
	("state/monitor.json", INTERNAL),
)
_WORDS = {"<kind>": "(?:" + "|".join(deliveries.FOLDERS) + ")", "<regions>": "(?:" + "|".join(WITH_REGIONS) + ")",
	"<code>": r"(?:[a-z]{2}|\d{1,3}\.\d[ew])", "<name>": r"[A-Za-z0-9][A-Za-z0-9.-]*"}
_PATTERNS = tuple((re.compile("".join(_WORDS.get(p, re.escape(p)) for p in re.split(r"(<[a-z]+>)", path))
	+ (".+" if path.endswith("/") else "")), path, state) for path, state in PUBLISHED)


def status(path):
	"""FIXED, INFO or INTERNAL for a published path; ValueError for a path the results branch does not have."""
	for pattern, _, state in _PATTERNS:
		if pattern.fullmatch(path):
			return state
	raise ValueError(f"{path}: no place on the results branch (dvbgen/layout.py PUBLISHED)")


# The files of the flat output that do not go to metadata/ or reports/ by their extension.
_PLACES = {"monitor.json": f"{STATE}/monitor.json",
	**{f"{folder}-retention.json": f"{STATE}/{folder}-retention.json" for folder in deliveries.FOLDERS},
	**{f"{folder}-provenance.json": f"{PROVENANCE}/{folder}" for folder in deliveries.FOLDERS}}  # a folder: apply() splits the file


def place(name):
	"""The published path of a file of the flat output: 'satellites.xml' -> 'formats/enigma2/satellites.xml',
	'cables-changes.json' -> 'metadata/cables-changes.json', 'satellites-positions.md' -> 'reports/satellites-positions.md',
	'dvbv5/dvb-s/x' -> 'formats/dvbv5/dvb-s/x'; a path already in its place (reports/, sources/, services/) stays.
	ValueError for a file at the top level that has no place."""
	name = name.replace(os.sep, "/")
	if name in LISTS:
		return f"{ENIGMA2}/{name}"
	for flat, folder in FLAT_FORMATS.items():
		if name == flat or name.startswith(flat + "/"):
			return folder + name[len(flat):]
	if "/" in name:
		if name.split("/", 1)[0] in TOP_FOLDERS:
			return name
		raise ValueError(f"{name}: no place on the results branch")
	if name in TOP_FILES:
		return name
	if name in _PLACES:
		return _PLACES[name]
	if name.endswith(".json"):
		return f"{METADATA}/{name}"
	if name.endswith(".md"):
		return f"{REPORTS}/{name}"
	raise ValueError(f"{name}: no place on the results branch")


def find(folder, name):
	"""The path of a file (its name in the flat output) in a results folder, also when it is not there."""
	return os.path.join(folder, *place(name).split("/"))


LINK = re.compile(r"\[([^\]\n]*)\]\(([^)\s]+)\)")


def _moved(rel, moves):
	"""The new path of a published path (file or folder; a folder ends with '/')."""
	if rel in moves:
		return moves[rel]
	if "/" not in rel:  # a file of the top level: its place, also when this run did not write it
		try:
			return place(rel)
		except ValueError:
			return rel
	stripped = rel.rstrip("/")
	for flat, folder in FLAT_FORMATS.items():
		if stripped == flat or stripped.startswith(flat + "/"):
			return folder + rel[len(flat):]
	return rel


def _relpath(target, start):
	"""posixpath.relpath for two paths relative to the top (target may lead above it with ../), without the working
	folder: posixpath.relpath makes both absolute from os.getcwd(), so a target above the top lost a level when the
	working folder was near the root."""
	t = [p for p in posixpath.normpath(target).split("/") if p not in ("", ".")]
	s = [p for p in posixpath.normpath(start).split("/") if p not in ("", ".")]
	while t and s and t[0] == s[0] and t[0] != "..":
		t.pop(0)
		s.pop(0)
	return "/".join([".."] * len(s) + t) or "."


def relink(text, old_dir, new_dir, moves):
	"""The Markdown links of a file that moves from old_dir to new_dir (posix, relative to the top), with the targets
	at their new places (moves: {old path: new path}). Links to the web, to an anchor or absolute ones stay. A link to a
	folder whose text is its old path gets the new path as text too ([dvbv5/](dvbv5/) -> [formats/dvbv5/](formats/dvbv5/))."""
	def fix(m):
		text, target = m.group(1), m.group(2)
		if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith(("#", "/")):
			return m.group(0)
		path, sep, anchor = target.partition("#")
		if not path:
			return m.group(0)
		folder = path.endswith("/")
		resolved = posixpath.normpath(posixpath.join(old_dir, path)) + ("/" if folder else "")
		if not resolved.startswith("../"):
			resolved = _moved(resolved, moves)
		new = _relpath(resolved.rstrip("/") or ".", new_dir or ".") + ("/" if folder else "")
		if folder and text == path:
			text = new
		return f"[{text}]({new}{sep}{anchor})"
	return LINK.sub(fix, text)


def apply(out):
	"""Put the files of a compare.sh output folder in their places (in place), fix the links of the Markdown files,
	write the archive of every format (formats/dvbv5/dvbv5.tar.gz, ...; dvbgen/formats/registry.py) and a README.md for
	formats/. -> {old path: new path} of the files that moved."""
	moves = {}
	for entry in sorted(os.listdir(out)):
		path = os.path.join(out, entry)
		if os.path.isdir(path):
			if entry in FLAT_FORMATS:
				for root, _, files in os.walk(path):
					for n in files:
						rel = os.path.relpath(os.path.join(root, n), out).replace(os.sep, "/")
						moves[rel] = place(rel)
			elif entry not in TOP_FOLDERS:
				raise ValueError(f"{entry}/: no place on the results branch")
			continue
		target = place(entry)
		if target != entry:
			moves[entry] = target
	from . import provenance  # it reads the lists and run.json in their places, so it is last
	split = {provenance.file_name(folder): folder for folder in deliveries.FOLDERS}
	for old, new in moves.items():
		if old in split:
			continue
		os.makedirs(os.path.dirname(os.path.join(out, new)), exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
		shutil.move(os.path.join(out, old), os.path.join(out, new))
	for name, folder in split.items():
		if name in moves:
			provenance.publish(out, folder)
	for flat in FLAT_FORMATS:
		if os.path.isdir(os.path.join(out, flat)):
			shutil.rmtree(os.path.join(out, flat))
	back = {new: old for old, new in moves.items()}
	for root, dirs, files in os.walk(out):
		dirs.sort()
		for n in sorted(files):
			if not n.endswith(".md"):
				continue
			rel = os.path.relpath(os.path.join(root, n), out).replace(os.sep, "/")
			old = back.get(rel, rel)
			with open(os.path.join(root, n), encoding="utf-8") as f:
				text = f.read()
			fixed = relink(text, posixpath.dirname(old), posixpath.dirname(rel), moves)
			if fixed != text:
				with open(os.path.join(root, n), "w", encoding="utf-8") as f:
					f.write(fixed)
	for fmt in registry.EXPORTS:
		if os.path.isdir(os.path.join(out, *fmt.folder.split("/"))):
			registry.archive(fmt, os.path.join(out, *fmt.folder.split("/")))
	if os.path.isdir(os.path.join(out, "formats")):
		with open(os.path.join(out, "formats", "README.md"), "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write(FORMATS_README)
	return moves


FORMATS_README = registry.formats_readme()


def check(out):
	"""-> problems of the layout of a results folder: a file PUBLISHED does not have, a part or a format that is none."""
	problems = []
	for root, dirs, files in os.walk(out):
		dirs.sort()
		for n in sorted(files):
			rel = os.path.relpath(os.path.join(root, n), out).replace(os.sep, "/")
			try:
				status(rel)
			except ValueError as e:
				problems.append(str(e))
	d = os.path.join(out, *ENIGMA2.split("/"))
	if os.path.isdir(d):
		for n in sorted(os.listdir(d)):
			if n in PART_FOLDERS and os.path.isdir(os.path.join(d, n)):
				for m in sorted(os.listdir(os.path.join(d, n))):
					if not PART_NAME.match(m) or os.path.isdir(os.path.join(d, n, m)):
						problems.append(f"{ENIGMA2}/{n}/{m}: not a part (<code>.xml, dvbgen/parts.py)")
			elif n not in LISTS + ("SHA256SUMS", "index.json"):
				problems.append(f"{ENIGMA2}/{n}: does not belong in {ENIGMA2}/")
	d = os.path.join(out, "formats")
	if os.path.isdir(d):
		for n in sorted(os.listdir(d)):
			if n == "README.md" and os.path.isfile(os.path.join(d, n)):
				continue
			if n not in FORMATS or not os.path.isdir(os.path.join(d, n)):
				problems.append(f"formats/{n}: not a format folder ({', '.join(FORMATS)})")
	return problems
