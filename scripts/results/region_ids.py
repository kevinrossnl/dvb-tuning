#!/usr/bin/env python3
"""Stable IDs and the table of old and new names (dvbgen/region_ids.py, dvbgen/region_map.py), for the regions of
terrestrial.xml and the providers of cables.xml. The kind (terrestrial or cables) is that of the regions file.

	region_ids.py record <KIND>-REGIONS.JSON [IDS]
		adds the regions of a run (<kind>-regions.json) that IDS (default curated/<kind>/region-ids.json) does not have
		yet; an entry that is there is never changed
	region_ids.py former <KIND>-REGIONS.JSON NAMES.JSON [IDS]
		adds former names to IDS ("former_names"). NAMES.JSON: {old name: ID}. A name the list still has, also only for
		the days of the retention, is not added and is reported: run it again when it is gone
	region_ids.py map LIST.XML <KIND>-REGIONS.JSON OUT [--old NAME=FILE ...] [--ids IDS]
			[--regions curated/terrestrial/regions.json] [--overrides curated/terrestrial/region-overrides.json]
			[--joined curated/cables/joined-networks.json] [--band-limits curated/terrestrial/band-limits.json] [--previous-regions FILE] [--previous-map FILE]
		writes the table old name -> new region(s) by ID (compare.sh: <kind>-region-map.json; curated/<kind>/region-map.json
		is a copy). The rows of --previous-map stay, with the names of the lists of the images; --old: such a list, read again. A table that can not be made is an error (exit code 1), with OUT as a copy of --previous-map:
		the former names of this project are only in that table and must reach the next run.
		Cables: --joined: the names of a provider that went into another one go there. Terrestrial: the countries of the regions settings; --band-limits: the names of a country with another television system stay as gone. --ids, --previous-regions and --previous-map (of the run
		before): the former names of this project
	region_ids.py annotate LIST.XML <KIND>-REGIONS.JSON <KIND>-REGION-MAP.JSON
		adds the ID, the old names and the channel plan to every region or provider of LIST.XML
"""
import json
import os
import sys
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from dvbgen import bandlimits, deliveries, joined_networks, region_ids, region_map, regions  # noqa: E402
from dvbgen.formats import networkxml  # noqa: E402
from dvbgen.official import channelplan  # noqa: E402

CURATED = "curated"
DELIVERY = {"terrestrial": "terrestrial", "cables": "cable"}


def load(path, default=None):
	if not path or not os.path.exists(path):
		return default
	with open(path, encoding="utf-8") as f:
		return json.load(f)


def options(argv, names):
	"""(the other arguments, {name: [values]}) of the options in names ("--old" more than once)."""
	rest, found, i = [], {}, 0
	while i < len(argv):
		if argv[i] in names and i + 1 < len(argv):
			found.setdefault(argv[i], []).append(argv[i + 1])
			i += 2
		else:
			rest.append(argv[i])
			i += 1
	return rest, found


def kind_of(path):
	"""The kind (a key of DELIVERY) of a file such as cables-regions.json."""
	name = os.path.basename(path).split("-", 1)[0]
	if name not in DELIVERY:
		raise SystemExit(f"{path}: the name must start with {' or '.join(f'{k}-' for k in DELIVERY)}")
	return name


def save(path, data):
	with open(path, "w", encoding="utf-8") as f:
		f.write(region_ids.dumps(data))
	print(f"{path}: {len(data['regions'])} networks")


def record(argv):
	path = argv[1] if len(argv) > 1 else os.path.join(CURATED, kind_of(argv[0]), "region-ids.json")
	save(path, region_ids.record(load(path), load(argv[0])["regions"]))
	return 0


def former(argv):
	path = argv[2] if len(argv) > 2 else os.path.join(CURATED, kind_of(argv[0]), "region-ids.json")
	data, waiting, unknown = region_ids.add_former(load(path), load(argv[1]), {r["name"] for r in load(argv[0])["regions"]})
	if waiting:
		print(f"still in the list, not added: {len(waiting)} ({', '.join(waiting[:3])}{', ...' if len(waiting) > 3 else ''})")
	if unknown:
		print(f"their ID is not recorded, not added: {len(unknown)} ({', '.join(unknown[:3])}{', ...' if len(unknown) > 3 else ''})")
	save(path, data)
	return 1 if unknown else 0


def make_map(argv, found):
	list_path, regions_path, out = argv
	kind = kind_of(regions_path)

	def first(name, default=None):
		return found.get(name, [default])[0]
	run = load(regions_path)["regions"]
	live = [r for r in run if not r.get("kept")]  # a region that is leaving is no target
	ids = {r["key"]: r["id"] for r in live}
	key_of = {(r["countrycode"], r["name"]): r["key"] for r in live}
	name_of = {r["id"]: r["name"] for r in live}
	lists, absent, gone = {}, set(), ()
	for text in found.get("--old", ()):
		name, _, path = text.partition("=")
		if os.path.exists(path):
			lists[name] = networkxml.read(path, DELIVERY[kind])
		else:
			absent.add(name)
	old, sources = region_map.merge(lists)
	# the keys of the run (a name made unique, "(2)", has the key of its region, not one computed from the name)
	new = [replace(n, key=key_of[(n.countrycode, n.name)], name=channelplan.plain(n.name)) for n in networkxml.read(list_path, DELIVERY[kind])
		if (n.countrycode, n.name) in key_of]
	into = {}
	if kind == "cables":
		joined = joined_networks.read(first("--joined", os.path.join(CURATED, "cables", "joined-networks.json")))
		into = {k: v for k, v in joined.items() if v in ids and k not in ids}
		data = region_map.build_cables(old, new, ids)
	elif kind == "terrestrial":
		settings = first("--regions", os.path.join(CURATED, "terrestrial", "regions.json"))
		limits = first("--band-limits", os.path.join(CURATED, "terrestrial", "band-limits.json"))
		gone = bandlimits.read(limits).other_systems() if os.path.exists(limits) else ()
		overrides = load(first("--overrides", os.path.join(CURATED, "terrestrial", "region-overrides.json")), {}).get("regions", {})
		unknown = sorted(set(overrides.values()) - set(ids))
		if unknown:
			print(f"note: overrides to regions this run does not have, not used: {', '.join(unknown)}")
		data = region_map.build(old, new, ids, set((regions.read(settings) or {}).get("countries", ())),
			members={r["key"]: r["sites"] for r in live if r.get("sites")}, overrides=overrides, gone=gone)
		for rows in data["countries"].values():  # the names as the list has them
			for r in rows:
				r["names"] = [name_of.get(i, i) for i in r["new"]]
	else:
		raise deliveries.unknown(kind)
	region_map.add_sources(data, sources)
	before = region_map.of_before(load(first("--previous-map"), {}).get("countries", {}))
	data["countries"], before = (region_map.join(rows, into, ids, name_of) for rows in (data["countries"], before))
	if kind == "cables":
		before = region_map.returned(before, {**region_ids.read(first("--ids")), **ids}, name_of)
	absent |= {s for rows in before.values() for r in rows for s in r["sources"]} - {region_map.OWN} - set(lists)
	region_map.rows_of_absent_lists(data, before, absent, name_of, gone)
	# a region under a former key (region-ids.json) is the same region, also when it got another country and ID with it
	previous = region_ids.with_current_keys(region_ids.read_run(first("--previous-regions")),
		region_ids.current_keys(region_ids.read_former(first("--ids")), set(ids)))
	previous = [dict(r, id=ids.get(r["key"], r["id"])) for r in previous]
	previous, former_names = region_map.join_former(previous, region_ids.former_names(load(first("--ids"))), into, ids,
		region_ids.read(first("--ids")))
	region_map.own_rows(data, run, previous, before.items(), former_names, gone)
	with open(out, "w", encoding="utf-8") as f:
		f.write(region_map.dumps(region_map.check(data)))
	kinds, own = {}, 0
	for rows in data["countries"].values():
		for r in rows:
			kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
			own += region_map.OWN in r["sources"]
	print(f"{out}: " + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + f"; former names of this project: {own}")
	return 0


def annotate(argv):
	"""The attributes id, channelplan and oldnames in the list of a run, in place (networkxml.annotate())."""
	path, regions_path, map_path = argv
	kind = kind_of(regions_path)
	with open(path, encoding="utf-8") as f:
		text = f.read()
	rows = [r for rs in (load(map_path) or {"countries": {}})["countries"].values() for r in rs]
	text = networkxml.annotate(text, DELIVERY[kind], {r["name"]: r["id"] for r in load(regions_path)["regions"]}, rows)
	with open(path, "w", encoding="utf-8") as f:
		f.write(text)
	print(f"{path}: {len(text.encode())} bytes with the IDs, old names and channel plans")
	return 0


def keep_previous_map(path, out):
	"""The table of the run before as that of this run. -> True, or False without a good one."""
	try:
		text = region_map.dumps(region_map.check(load(path)))
	except (OSError, ValueError, KeyError, TypeError):
		return False
	with open(out, "w", encoding="utf-8") as f:
		f.write(text)
	return True


def main(argv):
	rest, found = options(argv[1:], ("--old", "--ids", "--regions", "--overrides", "--joined", "--band-limits", "--previous-regions", "--previous-map"))
	if argv and argv[0] == "record" and len(rest) in (1, 2):
		return record(rest)
	if argv and argv[0] == "former" and len(rest) in (2, 3):
		return former(rest)
	if argv and argv[0] == "annotate" and len(rest) == 3:
		return annotate(rest)
	if argv and argv[0] == "map" and len(rest) == 3:
		try:
			return make_map(rest, found)
		except Exception as e:  # noqa: BLE001 - whatever is wrong, the former names must survive
			kept = keep_previous_map(found.get("--previous-map", [None])[0], rest[2])
			print(f"error: {rest[2]}: {type(e).__name__}: {e}; "
				+ ("the table of the run before stays" if kept else "no table in this run"), file=sys.stderr)
			return 1
	print(__doc__, file=sys.stderr)
	return 2


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
