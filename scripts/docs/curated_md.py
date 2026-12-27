#!/usr/bin/env python3
"""The readable pages (Markdown) of the data in curated/, each next to the JSON it is made from:

	curated/terrestrial/<cc>-channel-plan.md, channel-plans.md and curated/atsc/plan.md   the television channels per country
	curated/cables/region-map.md, curated/terrestrial/region-map.md                       where the old names went
	curated/terrestrial/band-limits.md                                                    the highest frequency per country
	curated/cables|terrestrial|satellites/operators.md                                    the operators and their pages

docs/curated_md.py            writes them all
docs/curated_md.py --check    exits 1 and names the pages that are not up to date (tests/results/test_curated_md.py)

Edit the JSON, never a page. A new channel plan gets its page without a change here. docs/maintainers/readable-data.md.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _path in (str(ROOT / "scripts" / "satellites"), str(ROOT), str(Path(__file__).resolve().parent)):
	if _path not in sys.path:
		sys.path.insert(0, _path)

import channel_plans_md  # noqa: E402
import operators_md  # noqa: E402
from channel_plans_md import SCRIPT, mhz  # noqa: E402
from markdown_text import NONE, anchor, dates, esc, generated, host, jump, link, notes, page, prose, table  # noqa: E402

from dvbgen import bandlimits, countries  # noqa: E402
from dvbgen.official import channelplan  # noqa: E402

CURATED = ROOT / "curated"


def read(*parts):
	return json.loads(CURATED.joinpath(*parts).read_text(encoding="utf-8"))


def schema(name):
	return json.loads((ROOT / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def country(cc):
	return "Any country" if cc == countries.NO_COUNTRY else countries.plugin.name(cc)


def by_name(codes):
	"""The country codes by name; the entries for any country last."""
	return sorted(codes, key=lambda cc: (cc == countries.NO_COUNTRY, country(cc)))


# --- where the old names went ---------------------------------------------------------------------------------------------

REGIONS = {
	"terrestrial": {"title": "Terrestrial regions: old and new names", "unit": "region", "what": "Terrestrial region", "edit": "scripts/results/region_ids.py makes the table; "
		"correct a name in [region-overrides.json](region-overrides.json), never on this page"},
	"cables": {"title": "Cable providers: old and new names", "unit": "provider", "what": "Cable provider",
		"edit": "scripts/results/region_ids.py makes the table; never edit this page"},
}


def _happened(row, unit):
	"""What happened to an old name, in words."""
	if row["kind"] == "1:1":
		return "the same" if row["old"] in row["names"] else "new name"
	if row["kind"] == "n:1":
		return f"merged: more old names went to this {unit}"
	if row["kind"] == "1:n":
		return "split: take the one you live in"
	if row["names"] == row["new"] and unit == "region":  # an ID no list has
		return "gone: the television there is no DVB-T"
	return "gone: take the list of the whole country"


def region_map(folder):
	"""region-map.md of curated/<folder>/: every old name with the new name and its ID."""
	kind, unit = REGIONS[folder], REGIONS[folder]["unit"]
	rows = {cc: list(found) for cc, found in read(folder, "region-map.json")["countries"].items()}
	named = {(cc, r["old"]) for cc, found in rows.items() for r in found}
	for e in read(folder, "region-ids.json")["regions"]:  # the names this project had before
		for old in e.get("former_names", []):
			if (e["id"][:2].upper(), old) not in named:
				rows.setdefault(e["id"][:2].upper(), []).append({"old": old, "kind": "1:1", "new": [e["id"]], "likely": e["id"], "names": [NONE]})
	every = [r for found in rows.values() for r in found]
	same = sum(r["kind"] == "1:1" for r in every)
	out = [f"# {kind['title']}", "", generated(["region-map.json", "region-ids.json"], SCRIPT, kind["edit"]), "",
		f"**Your tuner shows an old name?** Look it up under your country and choose the name in the column \"Now\" in the settings of the tuner. The ID stays the same when a {unit} gets another name.", "",
		f"{len(every)} old names of the lists of oe-alliance and OpenPLi: {same} have one {unit} of their own, "
		f"{sum(r['kind'] == 'n:1' for r in every)} are merged, {sum(r['kind'] == '1:n' for r in every)} are split, {sum(r['kind'] == 'dropped' for r in every)} are gone.", "",
		jump(country(cc) for cc in by_name(rows))]
	for cc in by_name(rows):
		cells = []
		for r in sorted(rows[cc], key=lambda r: r["old"].lower()):
			now = [NONE] if "no DVB-T" in _happened(r, unit) else [esc(n) + (" (the most likely one)" if len(r["new"]) > 1 and i == r["likely"] else "") for n, i in zip(r["names"], r["new"])]
			cells.append([esc(r["old"]), _happened(r, unit), "<br>".join(now), "<br>".join(f"`{i}`" for i in r["new"])])
		out += ["", f"## {esc(country(cc))}", "", *table(["Old name", "What happened", "Now", "ID"], cells)]
	return page(out)


# --- the highest frequency per country ------------------------------------------------------------------------------------

def _channel(cc, wanted):
	"""The channels of a country for which wanted(kHz) is true, or [] without a channel plan."""
	try:
		plan = channelplan.plan_of(cc)
	except channelplan.UnknownCountry:
		return []
	return sorted((n for b in plan.bands for n in range(b.first, b.last + 1) if wanted(plan.frequency(n))), key=plan.frequency)


def band_limits():
	data = read("terrestrial", "band-limits.json")
	limits = bandlimits.parse(data)
	rows = []
	for cc in by_name({*limits, *data["countries"]}):
		if cc not in limits:  # an entry of its own that takes the limit of its group away
			e = data["countries"][cc]
			rows.append([esc(country(cc)), "no limit", "", dates(e["from"]), link(e["reference"], e["url"])])
			continue
		one = limits[cc]
		below = _channel(cc, lambda khz, one=one: khz <= one.limit_mhz * 1000)
		own = one.group == cc  # an entry of "countries", not of a group
		rows.append([esc(country(cc)), one.limit_mhz, below[-1] if below else NONE, dates(one.since), link(one.reference if own else one.group, one.url)])
	other = limits.other_systems()
	used = []
	for cc in by_name(set(limits.in_use) - set(other)):
		e = limits.in_use[cc]
		raster = channelplan.plan_of(cc)
		found = ", ".join(f"{raster.channel(round(m * 1000)) or NONE} ({mhz(round(m * 1000))})" for m in e.mhz)
		used.append([esc(country(cc)), found or "none", dates(e.since), link(host(e.url), e.url) if e.url else NONE])
	return page(["# Terrestrial television: the highest frequency per country", "", generated(["band-limits.json"], SCRIPT), "",
		"**Is a channel above the limit missing?** Television left those frequencies: mobile networks use them now. A line above the limit of its country, or on a "
		"frequency a country of the second table no longer uses, leaves terrestrial.xml after a few days, unless an official source of that country has it "
		"([how it works](../../docs/how-it-works/cables-terrestrial.md)). A country that is not here has no limit.", "",
		"## Limits", "", *table(["Country", "Highest frequency (MHz)", "Highest channel", "Since", "Why"], rows, right=(1, 2)), "",
		"Why:", "", *notes([(g["name"], g["reference"]) for g in data["groups"]]), "",
		"## Countries of which every channel is known", "", "The channels still in use, with the frequency in MHz between brackets.", "",
		*table(["Country", "Still in use", "Since", "Source"], used), "", "What the source says:", "",
		*notes([(country(cc), limits.in_use[cc].reference) for cc in by_name(set(limits.in_use) - set(other))]), "",
		"## Countries with another television system", "", "The television there is no DVB-T or DVB-T2. A DVB-T tuner can not receive it and terrestrial.xml has no value for it, so "
		"these countries have no list. Cable is not touched.", "",
		*table(["Country", "System", "Since", "Source"], [[esc(country(cc)), other[cc], dates(limits.in_use[cc].since),
			link(limits.in_use[cc].reference, limits.in_use[cc].url)] for cc in by_name(other)])])


# --- the cable providers and terrestrial operators ------------------------------------------------------------------------

ACCESS = {"ok": "ok", "js-only": "script page", "robots.txt": "by hand (robots.txt)", "bot protection": "by hand (bot protection)",
	"timeout": "no answer", "geo filter": "by hand (some countries only)"}


def operators(folder):
	"""operators.md of curated/<folder>/: a short table per country, the long texts in a list under it."""
	data, cable = read(folder, "operators.json"), folder == "cables"
	entries, unit = data["countries"], "provider" if cable else "operator"
	spec = schema("operators")["properties"]["countries"]["additionalProperties"]["items"]["properties"]
	pages = spec["pages"]["items"]["properties"]
	count = sum(len(v) for v in entries.values())
	out = [f"# {'Cable providers' if cable else 'Terrestrial operators'} and their official pages", "", generated(["operators.json"], SCRIPT), "",
		("**Looking for the frequencies of your cable provider?** Its page is under your country." if cable else
			"**Looking for who runs the transmitters in your country?** The operators, platforms and regulators are under your country, with the pages that have the channels.")
		+ " Information only: the generator does not read this list. How it is kept: [docs/sources/operators.md](../../docs/sources/operators.md).", "",
		f"{len(entries)} countries, {count} {unit}s.", "",
		*table(["Country", f"{unit.capitalize()}s", "Last checked"], [[f"[{esc(country(cc))}](#{anchor(country(cc))})", "; ".join(esc(e["name"]) for e in entries[cc]),
			dates(max((p["checked"] or "" for e in entries[cc] for p in e["pages"]), default="") or "not yet")] for cc in by_name(entries)])]
	for cc in by_name(entries):
		rows, more = [], []
		for e in entries[cc]:
			said = [prose(e["note"]) + "."] if e.get("note") else []
			for p in e["pages"]:
				rows.append([esc(e["name"]), e.get("role", ""), link(host(p["url"]), p["url"]), ACCESS[p["access"]], p["reachable_from_actions"], dates(p["checked"] or "not yet")])
				said.append(f"{link(host(p['url']), p['url'])}: {prose(p['content'])}. Terms: {prose(p['terms'])}." + (f" Note: {prose(p['note'])}." if p.get("note") else ""))
			said.append(f"Key: `{e['key']}`" + (", also " + ", ".join(f"`{k}`" for k in e["other_keys"]) if e.get("other_keys") else "") + ".")
			more.append(f"- **{esc(e['name'])}**: " + " ".join(said))
		out += ["", f"## {esc(country(cc))}", "", *table([unit.capitalize(), "Role", "Page", "Access", "GitHub Actions", "Checked"], rows), "", *more]
	if data.get("not_listed"):
		out += ["", "## Looked up, without an entry", "", *table(["Key" if cable else "Country", "Why"], [[f"`{k}`", prose(v)] for k, v in data["not_listed"].items()])]
	columns = [("GitHub Actions", pages["reachable_from_actions"]), ("Checked", pages["checked"]), ("Terms", pages["terms"]), ("Key", spec["key"])]
	return page([*out, "", "## What the columns mean", "", "- **Access**: how the page answered a program. script page: a script loads its data; by hand: "
		"robots.txt, a bot protection or a filter by country stops a program, so a maintainer reads it.", *notes((name, field["description"]) for name, field in columns)])


# --- all of them ----------------------------------------------------------------------------------------------------------

def pages():
	"""{path: text} of every page."""
	out = channel_plans_md.pages()
	for folder in ("cables", "terrestrial"):
		out[CURATED / folder / "region-map.md"] = region_map(folder)
		out[CURATED / folder / "operators.md"] = operators(folder)
	out[CURATED / "terrestrial" / "band-limits.md"] = band_limits()
	out[CURATED / "satellites" / "operators.md"] = operators_md.render(read("satellites", "operators.json"))
	return out


def left_over(made):
	"""Pages of a channel plan whose JSON is gone."""
	return [p for p in sorted((CURATED / "terrestrial").glob("*-channel-plan.md")) if p not in made]


def main(argv):
	if argv not in ([], ["--check"]):
		print(__doc__, file=sys.stderr)
		return 2
	made = pages()
	if argv:
		stale = [p for p, text in made.items() if not p.exists() or p.read_text(encoding="utf-8") != text] + left_over(made)
		if stale:
			print(f"not up to date: {', '.join(p.relative_to(ROOT).as_posix() for p in stale)}: run python3 {SCRIPT}", file=sys.stderr)
		return 1 if stale else 0
	for path, text in made.items():
		path.write_text(text, encoding="utf-8")
	for path in left_over(made):
		path.unlink()
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
