#!/usr/bin/env python3
"""Cable and terrestrial operator lists: curated/cables/operators.json and curated/terrestrial/operators.json.

cables-terrestrial/operators.py                            exits 1 when one of the lists breaks the rules (the tests run it)
cables-terrestrial/operators.py --coverage KIND REGIONS    prints the section of the report with the providers (KIND cable) or
                                                           countries (terrestrial) of a run that the list does not have;
                                                           REGIONS: cables-regions.json or terrestrial-regions.json of the run

The readable versions (operators.md) are made by scripts/docs/curated_md.py. See docs/sources/operators.md.
"""
import json
import os
import re
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from dvbgen import countries  # noqa: E402
from dvbgen.model import FOLDERS  # noqa: E402
from dvbgen.markdown_text import escape as _esc  # noqa: E402
from dvbgen.network_report import fold  # noqa: E402
from dvbgen.networks import KEY_LENGTH, network_key  # noqa: E402

DATA = os.path.join(ROOT, "curated")
DELIVERIES = ("cable", "terrestrial")  # the kinds with an operators.json (closed: a new kind needs its own lists)
FILES = {d: os.path.join(DATA, FOLDERS[d], "operators.json") for d in DELIVERIES}
ACCESS = {
	"ok": "ok",
	"js-only": "script page",
	"robots.txt": "robots.txt, by hand",
	"bot protection": "bot protection, by hand",
	"timeout": "no answer",
	"geo filter": "only from some countries, by hand",
}
REACHABLE = ("yes", "no", "unknown")
ROLES = ("multiplex operator", "platform", "regulator")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEY = re.compile(r"^([A-Z]{2})-([a-z0-9]{1,%d})$" % KEY_LENGTH)
ENTRY_FIELDS = {"name", "key", "role", "other_keys", "pages", "note"}
PAGE_FIELDS = {"url", "content", "terms", "access", "reachable_from_actions", "checked", "note"}


def load(delivery):
	with open(FILES[delivery], encoding="utf-8") as f:
		return json.load(f)


def problems(delivery, data):
	"""Schema errors of one list, as readable lines ([] = valid)."""
	out = []
	if not isinstance(data.get("about"), str) or not data["about"]:
		out.append("about: missing")
	out += not_listed_problems(delivery, data)
	cs = data.get("countries")
	if not isinstance(cs, dict) or not cs:
		return out + ["countries: missing or empty"]
	if list(cs) != sorted(cs):
		out.append("countries: not in alphabetical order")
	keys = Counter()
	for cc, entries in cs.items():
		if cc not in countries.ALPHA3_OF or cc == countries.NO_COUNTRY:
			out.append(f"{cc}: not an ISO 3166-1 alpha-2 code")
		if not isinstance(entries, list) or not entries:
			out.append(f"{cc}: no entries")
			continue
		for e in entries:
			where = f"{cc} {e.get('name')!r}"
			if set(e) - ENTRY_FIELDS:
				out.append(f"{where}: unknown fields {sorted(set(e) - ENTRY_FIELDS)}")
			if not isinstance(e.get("name"), str) or not e["name"].strip():
				out.append(f"{where}: no name")
				continue
			if e.get("key") != network_key(cc, e["name"]):
				out.append(f"{where}: key {e.get('key')!r}, the generator makes {network_key(cc, e['name'])!r}")
			if delivery == "terrestrial":
				if e.get("role") not in ROLES:
					out.append(f"{where}: role {e.get('role')!r} is not one of {', '.join(ROLES)}")
			elif "role" in e:
				out.append(f"{where}: role is only for terrestrial")
			for k in [e.get("key")] + list(e.get("other_keys", [])):
				m = KEY.match(str(k))
				if not m or m.group(1) != cc:
					out.append(f"{where}: {k!r} is not a network key of {cc} (\"{cc}-<compact name>\")")
				keys[k] += 1
			if "other_keys" in e and (not e["other_keys"] or e["other_keys"] != sorted(set(e["other_keys"]))):
				out.append(f"{where}: other_keys empty, repeated or not sorted")
			pages = e.get("pages")
			if not isinstance(pages, list) or not pages:
				out.append(f"{where}: no pages")
				continue
			for p in pages:
				out += [f"{where}: {x}" for x in page_problems(p)]
	out += [f"key {k!r} is used {n} times" for k, n in sorted(keys.items()) if n > 1]
	return out


def not_listed_problems(delivery, data):
	"""not_listed (optional): what was looked up but is no entry, each with the reason (no official page, provider
	unknown, no successor, wrong country). Cable: network keys of cables.xml; terrestrial (grouped by region, recognised
	per country): ISO 3166-1 alpha-2 codes of countries of terrestrial.xml without an entry."""
	if "not_listed" not in data:
		return []
	nl = data["not_listed"]
	if not isinstance(nl, dict) or not nl:
		return ["not_listed: must be a non-empty object of " + ("network key" if delivery == "cable" else "country") + " -> reason"]
	out = []
	if list(nl) != sorted(nl):
		out.append("not_listed: not in alphabetical order")
	cs = data.get("countries") or {}
	listed = {k for v in cs.values() if isinstance(v, list) for e in v for k in [e.get("key")] + list(e.get("other_keys", []))}
	for k, why in nl.items():
		if delivery == "cable":
			m = KEY.match(str(k))
			if not m or m.group(1) == countries.NO_COUNTRY:
				out.append(f"not_listed: {k!r} is not a network key (\"<ISO2>-<compact name>\")")
			if k in listed:
				out.append(f"not_listed: {k!r} is also the key or one of the other_keys of a provider")
		else:
			if k not in countries.ALPHA3_OF or k == countries.NO_COUNTRY:
				out.append(f"not_listed: {k!r} is not an ISO 3166-1 alpha-2 code (terrestrial: one per country)")
			if k in cs:
				out.append(f"not_listed: {k!r} has an entry in countries")
		if not isinstance(why, str) or not why.strip():
			out.append(f"not_listed: {k!r} has no reason")
	return out


def page_problems(p):
	out = []
	if set(p) - PAGE_FIELDS:
		out.append(f"unknown page fields {sorted(set(p) - PAGE_FIELDS)}")
	url = p.get("url")
	if not isinstance(url, str) or not re.match(r"^https://[a-z0-9.-]+\.[a-z]{2,}(/\S*)?$", url, re.I):
		out.append(f"url {url!r} is not an https URL")
	for name in ("content", "terms"):
		if not isinstance(p.get(name), str) or not p[name].strip():
			out.append(f"{url}: no {name}")
	if p.get("access") not in ACCESS:
		out.append(f"{url}: access {p.get('access')!r} is not one of {', '.join(ACCESS)}")
	if p.get("reachable_from_actions") not in REACHABLE:
		out.append(f"{url}: reachable_from_actions {p.get('reachable_from_actions')!r} is not yes, no or unknown")
	if p.get("access") == "robots.txt" and p.get("reachable_from_actions") != "no":
		out.append(f"{url}: robots.txt does not allow it, so reachable_from_actions must be no")
	if "checked" not in p or not (p["checked"] is None or (isinstance(p["checked"], str) and DATE.match(p["checked"]))):
		out.append(f"{url}: checked must be a date (YYYY-MM-DD) or null")
	return out


def recognised(delivery, key, data):
	"""True when a network key of cables.xml or terrestrial.xml is known to the list (data) of its kind. Cable: the key is the
	key or one of the other_keys of a provider. Terrestrial: terrestrial.xml is grouped by region, so the country has an entry.
	Networks for any country (XX: brute-force scans, generic lists) are no provider and always count as recognised."""
	cc = key.split("-", 1)[0]
	if cc == countries.NO_COUNTRY:
		return True
	entries = data["countries"].get(cc, [])
	if delivery == "terrestrial":
		return bool(entries)
	return any(key == e["key"] or key in e.get("other_keys", ()) for e in entries)


def coverage(delivery, data, regions):
	"""The section of the report, as lines. regions: the entries of <cables|terrestrial>-regions.json of the run. What nobody has
	looked up yet comes first; what has no entry for a reason ("not_listed") is folded; then what can leave the list."""
	names = {r["key"]: r["name"] for r in regions if not r.get("kept") and not r["key"].startswith(countries.NO_COUNTRY + "-")}
	missing = defaultdict(list)  # country -> the keys the list does not recognise
	for key in sorted(names):
		if not recognised(delivery, key, data):
			missing[key.split("-", 1)[0]].append(key)
	why = data.get("not_listed", {})
	if delivery == "cable":
		title, unit, units, total = "Cable", "provider", "providers", len(names)
		todo = {k: names[k] for ks in missing.values() for k in ks if k not in why}
		looked = {k: names[k] for ks in missing.values() for k in ks if k in why}
		known = total - len(todo) - len(looked)
		gone = sorted(k for v in data["countries"].values() for e in v for k in e.get("other_keys", ()) if k not in names)
	else:
		title, unit, units, total = "Terrestrial", "country", "countries", len({k.split("-", 1)[0] for k in names})
		size = {cc: f"{countries.plugin.name(cc)}, {len(ks)} region{'' if len(ks) == 1 else 's'}" for cc, ks in missing.items()}
		todo = {cc: text for cc, text in size.items() if cc not in why}
		looked = {cc: text for cc, text in size.items() if cc in why}
		known, gone = total - len(missing), []
	file = f"curated/{FOLDERS[delivery]}/operators.json"
	out = [f"### {title}: not in the list of operators ({len(todo)})", "",
		f"{file} knows {known} of the {total} {units} of this list; {len(looked)} were looked up and have no entry for a reason. "
		"Information only: a maintainer looks for the official page of the others (docs/sources/operators.md).", ""]
	if todo:
		rows = [f"| {unit.capitalize()} | Name |", "|---|---|"] + [f"| `{k}` | {_esc(n)} |" for k, n in sorted(todo.items())]
		out += fold(rows, len(todo), units) + [""]
	if looked:
		rows = [f"| {unit.capitalize()} | Name | Why it has no entry |", "|---|---|---|"]
		rows += [f"| `{k}` | {_esc(n)} | {_esc(why[k])} |" for k, n in sorted(looked.items())]
		out += ["<details>", f"<summary>Show the {len(looked)} {units} without an entry for a reason</summary>", ""] + rows + ["", "</details>", ""]
	stale = sorted(k for k in why if k not in looked)
	if stale:
		out += ["In `not_listed` and no longer needed there (gone, or recognised now): " + ", ".join(f"`{k}`" for k in stale) + ".", ""]
	if gone:
		out += ["In `other_keys` of a provider and no longer in this list: " + ", ".join(f"`{k}`" for k in gone) + ".", ""]
	return out


def main(argv):
	if argv[:1] == ["--coverage"] and len(argv) == 3 and argv[1] in DELIVERIES:
		with open(argv[2], encoding="utf-8") as f:
			print("\n".join([""] + coverage(argv[1], load(argv[1]), json.load(f)["regions"])))
		return 0
	if argv:
		print(__doc__, file=sys.stderr)
		return 2
	errors = [f"{d}: {e}" for d in DELIVERIES for e in problems(d, load(d))]
	if errors:
		print("\n".join(errors), file=sys.stderr)
	return 1 if errors else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
