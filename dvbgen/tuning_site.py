"""The JSON lists (dvbgen/tuning_list.py, a DRAFT) on the website, made from a copy of the results branch, with two things a
receiver does not need:

	json-draft/sources/<kind>/<country or position>.json   who lists every line
	json-draft/latest-changes.json                         what the newest change of every list touched, by file

A file of a position or country has no date in it: it only changes when its data change, so its checksum in the index says whether
to fetch it again. Format: docs/data/tuning-list.md; schemas/tuning-list.schema.json and schemas/tuning-list-sources.schema.json.
"""
import hashlib
import json
import os
import shutil

from . import dataset, list_ages, tuning_list
from .model import DELIVERY_SYSTEMS, FOLDERS, SATELLITE
from .official.registry import basis

MAX_LINES = 50  # change lines per list in latest-changes.json; "more" counts the rest
SOURCES, CHANGES = "sources", "latest-changes.json"


def _line(line):
	out = {"frequency": line.values["frequency"], "sources": line.sources}
	if line.disputed:
		out["disputed"] = line.disputed
	if line.kept_days:
		out["kept"] = True
	return out


def sources_file(kind, group, entries, places):
	"""The content of one file of sources/: the lines in the order of the transponders of the list with the same ID."""
	lists, names = [], set()
	for entry in entries:
		place = places[entry["_xml"]]
		if [line.values["frequency"] for line in place.lines] != [t["frequency"] for t in entry["transponders"]]:
			raise ValueError(f"{kind}: {entry['id']}: the lines are not in the order of the list")
		names |= {s for line in place.lines for s in line.sources}
		lists.append(({"id": entry["id"], **({"changed": place.changed} if place.changed else {})}, [_line(line) for line in place.lines]))
	rests_on = {s: basis(s) for s in sorted(names) if basis(s)}
	return tuning_list.lines_text(tuning_list.head(kind=kind, **tuning_list.place(kind, group), **({"basis": rests_on} if rests_on else {})),
		lists, "lines")


def changes_file(data, ids):
	"""latest-changes.json: per kind when its list last changed, and which files that touched. ids: {kind: {place key: (file, ID)}}.
	A list that is gone has no ID here; "gone" on a file: nothing of that position or country is left."""
	out = {}
	for delivery in DELIVERY_SYSTEMS:
		found, kind = data.changes.get(delivery), FOLDERS[delivery]
		if not found:
			continue
		present, groups = {group for group, _ in ids.get(kind, {}).values()}, {}
		for e in found.get("satellites" if delivery == SATELLITE else "networks") or []:
			key = e.get("position") if delivery == SATELLITE else e.get("key")
			group, ident = ids.get(kind, {}).get(key) or (_gone_group(delivery, key, present), None)
			g = groups.setdefault(group, {**tuning_list.place(kind, group), "new": 0, "removed": 0, "changed": 0, "lists": []})
			for k in ("new", "removed", "changed"):
				g[k] += int(e.get(k) or 0)
			lines = [str(line) for line in e.get("lines") or []]
			g["lists"].append({**({"id": ident} if ident else {}), "name": str(e.get("name") or ""), "status": str(e.get("status") or ""),
				"lines": lines[:MAX_LINES], **({"more": len(lines) - MAX_LINES} if len(lines) > MAX_LINES else {})})
		out[kind] = {"changed": str(found.get("generated") or ""), "first_version": bool(found.get("first_version")),
			"files": [dict(g, **({} if group in present else {"gone": True})) for group, g in sorted(groups.items())]}
	return tuning_list.head(generated=data.generated, kinds=out)


def _gone_group(delivery, key, present):
	"""The file of a place that is no longer in its list. A position that left: which band step it had is not known, so
	a neighbour within the step that is still there, else the position as satellites.xml had it."""
	if delivery != SATELLITE:
		return str(key or "XX").split("-", 1)[0].lower()
	from .checks import degrees
	key = int(key or 0)
	names = [degrees(key + step if key < 0 else key - step).lower() for step in (0, 1, 2)]
	return next((n for n in names if n in present), names[0])


def write(results, data, out):
	"""Write json-draft/ in out (replaced) from the folder results; data: its dataset. -> as tuning_list.write(), or None when the
	lists have no IDs (results of before 2027)."""
	base = os.path.join(out, tuning_list.ROOT)
	if os.path.isdir(base):
		shutil.rmtree(base)
	texts = {kind: text.decode("utf-8") for kind in tuning_list.KINDS if (text := dataset.published_text(results, kind)) is not None}
	changed = {FOLDERS[delivery]: {p.key if delivery == SATELLITE else p.name: list_ages.last_changed(p.changed) for p in places} for delivery, places in data.places.items()}
	try:
		made = tuning_list.write(texts, out, data.generated, changed)
	except tuning_list.NoIds as e:
		shutil.rmtree(base, ignore_errors=True)  # what was written before the list without one
		print(f"no {tuning_list.ROOT}/: {e}")
		return None
	path = os.path.join(base, "index.json")
	index = json.loads(dataset.read_file(path))
	index[SOURCES], ids = [], {}
	for delivery in DELIVERY_SYSTEMS:
		kind = FOLDERS[delivery]
		places = {p.key if delivery == SATELLITE else p.name: p for p in data.places[delivery]}
		for group, entries in made["entries"].get(kind, {}).items():
			raw = dataset.write_file(os.path.join(base, SOURCES, kind, f"{group}.json"), sources_file(kind, group, entries, places))
			index[SOURCES].append({"path": f"{SOURCES}/{kind}/{group}.json", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
			ids.setdefault(kind, {}).update({places[e["_xml"]].key: (group, e["id"]) for e in entries})
	dataset.write_file(os.path.join(base, CHANGES), json.dumps(changes_file(data, ids), ensure_ascii=False, indent=1) + "\n")
	dataset.write_file(path, json.dumps(index, ensure_ascii=False, indent=1) + "\n")
	return dict(made, files=made["files"] + len(index[SOURCES]) + 1)
