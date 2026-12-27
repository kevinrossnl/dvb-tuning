"""The check of the whole results folder before it is published, next to the checks of the lists themselves
(dvbgen/checks.py, dvbgen/formats/enigma2.py): every published file filled, consistent and in its fixed format.

- every file that belongs to a published list is there (expected()): a missing one that receivers read is an error, any
  other one a warning, as is a whole list of networks that this run did not make;
- every JSON file parses; the known ones (JSON_FILES) have their top-level keys and are not empty, except the parts
  that may be empty by design (EMPTY_ALLOWED: no changes, no reception cell yet, nothing kept);
- the files of provenance/<type>/ describe exactly their list: one entry per line of the list (the same lines with the same
  values, as many times as the list has them) under the name the list gives the network, in the file of its country or
  position; an entry without sources says why (`kept_days`: a line kept by the retention);
- the files in reports/ have short fixed names (REPORT_NAME) and a heading without a repeated part;
- README.md has the title of the lists it covers (front_page.title);
- every link in README.md, CHANGES.md and reports/ to a file of the branch goes to one that is there (a warning);
- every file in sources/ is named in the "File" column of SOURCES.md and every file named there exists;
- SHA256SUMS lists every published list and every changes file with its right checksum, and what the receivers look up in it
  is in the part they read (SUMS_READ);
- the changes files the receivers read (<type>-changes.json) are below RECEIVER_CHANGES_MAX; <type>-changes-full.json
  has every line;
- every list and every table the receivers read is below the size they accept (LIST_LIMITS, TABLE_LIMITS: an error), with a warning from LIST_BUDGET of it; a
  full cables.xml or terrestrial.xml frozen above it (dvbgen/parts.py) is a warning;
- the lists per country and per position (dvbgen/parts.py check): index.json in its fixed layout, every part with its
  checksum and counts and in formats/enigma2/SHA256SUMS, the parts give back the current full list;
- terrestrial-official.json names every terrestrial feed of sources/terrestrial/ and calls no source "not available"
  whose feed is published.

- the layout of the results branch (dvbgen/layout.py): nothing at the top level but its files and folders, the lists in
  formats/enigma2/ (with their SHA256SUMS), every file with a status (fixed, info or internal); the folder of every
  other format of the format register (dvbgen/formats/registry.py: formats/dvbv5/, formats/neutrino/, formats/vdr/) as
  its program reads it (validate_folder of its module).

check(folder) -> list of checks.Finding (level "error", or "warning" for a list close to its limit);
scripts/results/check_published.py runs it in the results workflow after the layout and the checksums, and the run
publishes nothing when there is an error (a warning is shown and publishes). Files are named by
their flat name (satellites.xml, cables-changes.json) and found with layout.find.
"""
import hashlib
import json
import os
import re

from . import deliveries, layout, parts, provenance, region_ids, run_info
from .checks import Finding

LISTS = deliveries.FILES
_LIST_KEY = {False: "satellites", True: "networks"}  # the key with the changed satellites or networks
_CHANGES = ("generated", "checked", "summary", "first_version", "counts")


def _changes_keys(d):
	return ("format",) + (("delivery", "file") if d.networks else ()) + _CHANGES + (_LIST_KEY[d.networks],)


WITH_REGIONS = tuple(d for d in deliveries.NETWORKS if d.key in region_ids.DELIVERIES)  # their regions have stable IDs
# file -> (type of the top level, keys it must have)
JSON_FILES = {
	**{f"{d.folder}-changes.json": (dict, _changes_keys(d) + ("not_listed", "full_file")) for d in deliveries.DELIVERIES},
	# every line of the changes (dvbgen/changes.py keep_last_run): the receivers' files above are extracts of these
	**{f"{d.folder}-changes-full.json": (dict, _changes_keys(d)) for d in deliveries.DELIVERIES},
	**{f"{d.folder}-retention.json": (dict, ("format", "updated", "remove_after_days", "missing", "kept", "removed"))
		for d in deliveries.DELIVERIES},
	"satellites-positions.json": (dict, ("generated", "summary", "positions")),
	"satellites-reception.json": (dict, ("format", "generated", "min_accounts", "scan_max_age_days", "dish_bands", "cells")),
	"terrestrial-official.json": (dict, ("format", "about", "countries", "feeds")),
	**{f"{d.folder}-regions.json": (dict, ("format", "about", "regions")) for d in WITH_REGIONS},
	**{f"{d.folder}-region-map.json": (dict, ("format", "about", "source", "countries")) for d in WITH_REGIONS},
	"left-out.json": (dict, ("format", "statuses", "count", "lines")),
	"not-listed.json": (dict, ("format", "about", "lines")),
	run_info.NAME: (dict, ("format", "generated", "commit", "run", "lists", "sources")),
}
# Keys that may be empty: a run without changes, no reception cell with 3 accounts yet (satellites-reception.md says
# so), nothing kept, no position checked (the summary is then empty), no feed folder.
EMPTY_ALLOWED = {"satellites", "networks", "cells", "missing", "kept", "removed", "positions", "feeds", "not_listed"}
# The changes files the receivers read stop at 256 KB (clients/common/channel_lists_update.py CHANGES_MAX_BYTES): each
# must stay below this, with room to spare (dvbgen/changes.py for_receivers keeps them below RECEIVER_MAX_BYTES).
RECEIVER_CHANGES = tuple(f"{folder}-changes.json" for folder in deliveries.FOLDERS)
RECEIVER_CHANGES_MAX = 200 * 1024
EMPTY_ALLOWED_IN = {"satellites-positions.json": {"summary"}, "left-out.json": {"count", "lines"}, "not-listed.json": {"lines"},
	run_info.NAME: {"commit", "run", "sources"},  # a run by hand
	**{f"{d.folder}-region-map.json": {"countries"} for d in WITH_REGIONS}}  # no list of an image and no former name
_FOLDERS = "|".join(deliveries.FOLDERS)
# A file of reports/ (the pages per country and position are in its folders): README, run, sources, completeness, the
# tables of what is tested (scripts/docs/testing_matrix.py), or the type with at most 6 words of letters and digits (and a number when
# two have the same name), at most 60 characters with ".md".
REPORT_NAME = re.compile(rf"^(?:README|run|sources|completeness|testing-matrix(?:-[a-z0-9]+)*|(?:{_FOLDERS})(-[a-z0-9]+){{0,7}})\.md$")
REPORT_NAME_MAX = 60
SUMS = "SHA256SUMS"
SUMS_READ = 64 * 1024  # bytes of a SHA256SUMS clients/shell/lists-common.sh reads: what follows does not exist for it
# The largest list a receiver accepts (bytes): clients/shell/channel-lists-update.sh MAX_BYTES and
# clients/common/channel_lists_update.py SAT_MAX_BYTES / NET_MAX_BYTES (enigma2), MAX_BYTES of
# clients/neutrino/channel-lists-update-neutrino.sh (Neutrino; tests/clients/common/test_perf_budget.py checks that
# they match). A list above it is refused by every receiver: an error, nothing is published (the receivers keep the
# lists of the run before). From LIST_BUDGET of it on a warning, so there is time to shrink the list or to raise the
# limit in a client release (receivers that do not update keep the old limit).
LIST_LIMITS = {**{f"{parts.ENIGMA2}/{name}": parts.LIMIT for name in LISTS},
	"formats/neutrino/satellites.xml": 4 * 1024 * 1024,
	"formats/neutrino/cables.xml": 4 * 1024 * 1024}
# The index of the lists per country and the tables of the region names (clients/common/channel_lists_update.py
# INDEX_MAX_BYTES and REGION_TABLE_MAX_BYTES): a receiver goes on with the ones it has and only notes it in its log.
TABLE_LIMITS = {f"{parts.ENIGMA2}/{parts.INDEX}": 256 * 1024,
	**{f"{layout.METADATA}/{d.folder}-{name}.json": 1024 * 1024 for d in WITH_REGIONS for name in ("regions", "region-map")}}
LIST_BUDGET = 0.90


def _error(text):
	return Finding("error", 0, text)


def _load(path):
	with open(path, encoding="utf-8") as f:
		return json.load(f)


def check_json(folder):
	findings, data = [], {}
	for root, dirs, files in os.walk(folder):
		dirs[:] = sorted(d for d in dirs if not d.startswith("."))
		for name in sorted(files):
			if not name.endswith(".json"):
				continue
			path = os.path.join(root, name)
			rel = os.path.relpath(path, folder).replace(os.sep, "/")
			try:
				data[rel] = _load(path)
			except (OSError, ValueError) as e:
				findings.append(_error(f"{rel}: not valid JSON ({e})"))
	data = {name: data[layout.place(name)] for name in JSON_FILES if layout.place(name) in data}  # by the names of JSON_FILES
	for name, (kind, keys) in JSON_FILES.items():
		if name not in data:
			continue
		value = data[name]
		if not isinstance(value, kind):
			findings.append(_error(f"{name}: the top level is {type(value).__name__}, expected {kind.__name__}"))
			continue
		if not value:
			findings.append(_error(f"{name}: empty"))
			continue
		if isinstance(value, dict):
			missing = [k for k in keys if k not in value]
			if missing:
				findings.append(_error(f"{name}: missing top-level keys {', '.join(missing)}"))
			for k in keys:
				v = value.get(k)
				allowed = EMPTY_ALLOWED | EMPTY_ALLOWED_IN.get(name, set())
				if k in value and k not in allowed and v in (None, "", [], {}) and not isinstance(v, bool):
					findings.append(_error(f"{name}: \"{k}\" is empty"))
	return findings, data


def expected(lists):
	"""{path in the results folder: level when it is missing} of the files that belong to the published lists (names of
	LISTS). A file that receivers read is an error: the publication replaces the folders whole, so a file that a run did
	not make would be gone. A list of networks without a source in a run is a warning: the other lists still publish."""
	out = {f"{layout.ENIGMA2}/{name}": "error" if name == "satellites.xml" else "warning" for name in LISTS}
	kinds = [deliveries.by_file(name) for name in lists]
	in_metadata = {"left-out.json": "warning", run_info.NAME: "error"}  # the next run reads the commit in it
	for d in kinds:
		in_metadata.update({f"{d.folder}-changes.json": "error", f"{d.folder}-changes-full.json": "warning",
			f"{d.folder}-retention.json": "warning"})
		if d in WITH_REGIONS:
			in_metadata.update({f"{d.folder}-regions.json": "error", f"{d.folder}-region-map.json": "error"})
	if "satellites.xml" in lists:
		in_metadata.update({"satellites-positions.json": "warning", "satellites-reception.json": "warning"})
	if "terrestrial.xml" in lists:
		in_metadata["terrestrial-official.json"] = "warning"
	out.update({layout.place(name): level for name, level in in_metadata.items()})
	if any(d.parts for d in kinds):
		out[f"{parts.ENIGMA2}/{parts.INDEX}"] = "error"
	from .formats import registry
	for fmt in registry.EXPORTS:
		if any(d.key in fmt.deliveries for d in kinds):
			out.update({f"{fmt.folder}/{SUMS}": "error", f"{fmt.folder}/{fmt.archive}": "error"})
	return out


def check_expected(folder):
	lists = [name for name in LISTS if os.path.exists(layout.find(folder, name))]
	return [Finding(level, 0, f"{path}: missing") for path, level in expected(lists).items()
		if not os.path.exists(os.path.join(folder, *path.split("/")))]


def check_receiver_changes(folder):
	"""The changes files the receivers read are below RECEIVER_CHANGES_MAX."""
	findings = []
	for name in RECEIVER_CHANGES:
		path = layout.find(folder, name)
		if os.path.exists(path) and os.path.getsize(path) > RECEIVER_CHANGES_MAX:
			findings.append(_error(f"{name}: {os.path.getsize(path) // 1024} KB, more than the {RECEIVER_CHANGES_MAX // 1024} KB "
				"a receiver may read (dvbgen/changes.py for_receivers)"))
	return findings


def check_list_sizes(folder):
	"""Every published list and table of LIST_LIMITS and TABLE_LIMITS below the limit of the receivers (error) and below LIST_BUDGET of it
	(warning)."""
	findings = []
	for rel, limit in {**LIST_LIMITS, **TABLE_LIMITS}.items():
		path = os.path.join(folder, *rel.split("/"))
		if not os.path.exists(path):
			continue
		size = os.path.getsize(path)
		frozen = _frozen(folder, rel)
		if frozen:
			findings.append(Finding("warning", 0, f"{rel}: frozen at the version of {frozen.get('frozen_created') or 'an earlier run'}; "
				f"the current list is {frozen.get('current_bytes')} bytes, above the {limit} bytes a receiver accepts: "
				"the lists per country stay current (dvbgen/parts.py)"))
		share = f"{size} bytes, {100 * size / limit:.1f}% of the {limit} bytes a receiver accepts"
		if size > limit:
			findings.append(_error(f"{rel}: {share}: every receiver would refuse it"))
		elif size > LIST_BUDGET * limit:
			findings.append(Finding("warning", 0, f"{rel}: {share} (warning from {LIST_BUDGET:.0%}): shrink the file or "
				"raise the limit in a client release before it is reached"))
	return findings


def _frozen(folder, rel):
	"""The entry of index.json of a frozen list of formats/enigma2/ (rel: its published path), else None."""
	if not rel.startswith(parts.ENIGMA2 + "/"):
		return None
	try:
		index = parts.load_index(open(os.path.join(folder, *parts.ENIGMA2.split("/"), parts.INDEX), "rb").read())  # NOSONAR - path from the caller (command line or workflow), not from external data
	except (OSError, ValueError):
		return None
	entry = (index.get("lists") or {}).get(rel.rsplit("/", 1)[1][:-4]) or {}
	return entry if entry.get("frozen") else None


def check_parts(folder):
	return [_error(p) for p in parts.check(folder)]


def _list_lines(folder, name):
	"""-> (Counter of (network name or position, provenance.line_text()), names of the networks) of one list, None when it is not there. A
	frozen list (dvbgen/parts.py) counts as its current version: the parts put together."""
	import tempfile
	path = layout.find(folder, name)
	if not os.path.exists(path):
		return None
	if _frozen(folder, f"{parts.ENIGMA2}/{name}"):
		with tempfile.TemporaryDirectory() as tmp:
			current = os.path.join(tmp, name)
			with open(current, "wb") as f:
				f.write(parts.current_list(folder, name[:-4]))
			return _lines_of(current, name)
	return _lines_of(path, name)


def _lines_of(path, name):
	from collections import Counter
	if name == "satellites.xml":
		from .formats import satxml
		sats = satxml.read(path)
		return Counter((s.position, provenance.line_text("satellite", t)) for s in sats for t in s.transponders), None
	from .formats import networkxml
	kind = deliveries.by_file(name).key
	nets = networkxml.read(path, kind)
	return Counter((n.name, provenance.line_text(kind, t)) for n in nets for t in n.transponders), {n.name for n in nets}


def check_provenance(folder):
	"""The provenance of every published list describes exactly its lines (dvbgen/provenance.py)."""
	findings = []
	for d in deliveries.DELIVERIES:
		found = _list_lines(folder, d.filename)
		if found is not None:
			findings += [_error(p) for p in provenance.problems(folder, d, *found)]
	return findings


def check_report(folder):
	findings = []
	target = os.path.join(folder, layout.REPORTS)
	if not os.path.isdir(target):
		return findings
	for name in sorted(n for n in os.listdir(target) if os.path.isfile(os.path.join(target, n)) and n != SUMS):
		if not REPORT_NAME.match(name) or len(name) > REPORT_NAME_MAX:
			findings.append(_error(f"{layout.REPORTS}/{name}: not a short fixed name (<type>-<at most 6 words>[-<n>].md, at most "
				f"{REPORT_NAME_MAX} characters)"))
		with open(os.path.join(target, name), encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			head = f.readline().rstrip("\n")
		parts = [p.split(" (")[0].strip().lower() for p in head[2:].split(": ")] if head.startswith("# ") else []
		if not parts:
			findings.append(_error(f"{layout.REPORTS}/{name}: no heading"))
		elif len(set(parts)) != len(parts):
			findings.append(_error(f"{layout.REPORTS}/{name}: the heading repeats a part: {head}"))
	return findings


def check_readme(folder):
	from . import front_page
	path = os.path.join(folder, "README.md")
	if not os.path.exists(path):
		return [_error("README.md: missing")]
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		head = f.readline().rstrip("\n")
	want = front_page.title([n for n in LISTS if os.path.exists(layout.find(folder, n))])
	return [] if head == want else [_error(f"README.md: the title is {head!r}, expected {want!r}")]


def check_links(folder):
	"""The links between the pages of a run: a page that names a file this run did not make is wrong, but no reason to publish
	nothing. At most one finding per page."""
	pages = [n for n in ("README.md", "CHANGES.md") if os.path.exists(os.path.join(folder, n))]
	for root, _, files in os.walk(os.path.join(folder, layout.REPORTS)):
		pages += [os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/") for n in files if n.endswith(".md")]
	findings = []
	for page in sorted(pages):
		base = os.path.join(folder, os.path.dirname(page))
		with open(os.path.join(folder, page), encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			targets = {m.group(2).partition("#")[0] for m in layout.LINK.finditer(f.read())}
		gone = sorted(t for t in targets if t and not re.match(r"[a-z][a-z0-9+.-]*:", t) and not os.path.exists(os.path.join(base, t)))
		if gone:
			findings.append(Finding("warning", 0, f"{page}: {len(gone)} links to a file that is not there, for example {gone[0]}"))
	return findings


SOURCE_FILE = re.compile(rf"`(sources/(?:{_FOLDERS})/[A-Za-z0-9._-]+\.xml)`")


def check_sources(folder):
	findings = []
	listed = set()
	path = os.path.join(folder, "SOURCES.md")
	if os.path.exists(path):
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			for line in f:
				if line.startswith("|"):
					listed.update(SOURCE_FILE.findall(line))
	present = set()
	base = os.path.join(folder, layout.SOURCES)
	for kind in deliveries.FOLDERS:
		d = os.path.join(base, kind)
		if os.path.isdir(d):
			present.update(f"{layout.SOURCES}/{kind}/{n}" for n in os.listdir(d) if n.endswith(".xml"))
	for f in sorted(present - listed):
		findings.append(_error(f"{f}: not named in SOURCES.md"))
	for f in sorted(listed - present):
		findings.append(_error(f"SOURCES.md names {f}, which is not published"))
	return findings


def _sha256(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:
		for chunk in iter(lambda: f.read(65536), b""):
			h.update(chunk)
	return h.hexdigest()


def _sums(path):
	sums = {}
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		for line in f:
			parts = line.rstrip("\n").split("  ", 1)
			if len(parts) == 2:
				sums[parts[1]] = parts[0]
	return sums


def check_sums(folder):
	"""SHA256SUMS lists formats/enigma2/SHA256SUMS and the changes files (metadata/), formats/enigma2/SHA256SUMS the lists
	(by their names: the receivers read it next to them), every one with its right checksum."""
	path = os.path.join(folder, SUMS)
	if not os.path.exists(path):
		return [_error(f"{SUMS}: missing")]
	findings = []
	top = _sums(path)
	lists_dir = os.path.join(folder, *layout.ENIGMA2.split("/"))
	own_path = os.path.join(lists_dir, SUMS)
	lists = [n for n in LISTS if os.path.exists(os.path.join(lists_dir, n))]
	own = {}
	if lists:
		if not os.path.exists(own_path):
			findings.append(_error(f"{layout.ENIGMA2}/{SUMS}: missing"))
		else:
			own = _sums(own_path)
	folders = [f"{d}/{SUMS}" for d in layout.OWN_SUMS if os.path.isdir(os.path.join(folder, *d.split("/")))]
	findings += [_error(f"{n}: missing") for n in folders if not os.path.exists(os.path.join(folder, *n.split("/")))
		and not n.startswith(layout.ENIGMA2)]
	wanted = [(top, n, SUMS, os.path.join(folder, *n.split("/"))) for n in folders if os.path.exists(os.path.join(folder, *n.split("/")))]
	wanted += [(own, n, f"{layout.ENIGMA2}/{SUMS}", os.path.join(lists_dir, n)) for n in lists]
	for n in lists:
		changes = f"{layout.METADATA}/{n.replace('.xml', '-changes.json')}"
		if os.path.exists(os.path.join(folder, *changes.split("/"))):
			wanted.append((top, changes, SUMS, os.path.join(folder, *changes.split("/"))))
	for sums, name, sums_name, file in wanted:
		if name not in sums:
			findings.append(_error(f"{sums_name}: does not list {name}"))
		elif sums[name] != _sha256(file):
			findings.append(_error(f"{sums_name}: the checksum of {name} is wrong"))
	with open(path, "rb") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		first = f.read(SUMS_READ).decode("utf-8", "replace").splitlines()
	seen = {line.split("  ", 1)[1] for line in first if "  " in line}
	findings += [_error(f"{SUMS}: {n} is not in the first {SUMS_READ // 1024} KB, the part a receiver reads") for n in layout.RECEIVER_FILES
		if n in top and n not in seen]
	return findings


def check_layout(folder):
	"""The layout (dvbgen/layout.py) and the folder of every format of the format register (dvbgen/formats/registry.py)
	that is there, as its program reads it."""
	from .formats import registry
	findings = [_error(p) for p in layout.check(folder)]
	for fmt in registry.EXPORTS:
		directory = os.path.join(folder, *fmt.folder.split("/"))
		if os.path.isdir(directory):
			count, problems = registry.check_folder(fmt, directory)
			findings += [_error(f"{fmt.folder}/{p}") for p in problems[:50]]
			if not count and not fmt.experimental:
				findings.append(_error(f"{fmt.folder}/: no {fmt.title} files"))
	return findings


def check_official(folder, data):
	findings = []
	official = data.get("terrestrial-official.json")
	feeds_dir = os.path.join(folder, layout.SOURCES, "terrestrial")
	if official is None or not os.path.isdir(feeds_dir):
		return findings
	from .official import registry
	published = {s.name: s for s in registry.SOURCES if s.delivery == "terrestrial"
		and os.path.exists(os.path.join(feeds_dir, s.name + ".xml"))}
	named = {f.get("source") for f in official.get("feeds") or [] if isinstance(f, dict)}
	for name in sorted(set(published) - named):
		findings.append(_error(f"terrestrial-official.json: the feed {name} (sources/terrestrial/{name}.xml) is not listed"))
	for c in official.get("countries") or []:
		if not isinstance(c, dict) or str(c.get("state", "")).startswith("checked"):
			continue
		same = sorted(n for n, s in published.items() if s.country == c.get("country") and s.page == c.get("page"))
		if same:
			findings.append(_error(f"terrestrial-official.json: {c.get('country')} {c.get('source')} is \"{c.get('state')}\" "
				f"while its feed is published (sources/terrestrial/{same[0]}.xml)"))
	return findings


def check(folder):
	"""-> list of Finding of the results folder: errors, and warnings (check_list_sizes) that publish anyway."""
	findings, data = check_json(folder)
	findings += check_expected(folder)
	findings += check_provenance(folder)
	findings += check_receiver_changes(folder)
	findings += check_list_sizes(folder)
	findings += check_parts(folder)
	findings += check_report(folder)
	findings += check_readme(folder)
	findings += check_links(folder)
	findings += check_sources(folder)
	findings += check_sums(folder)
	findings += check_official(folder, data)
	findings += check_layout(folder)
	return findings
