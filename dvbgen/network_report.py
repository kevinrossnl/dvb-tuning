"""The report of cable, terrestrial and ATSC: the text of a kind of list in README.md, and the rows of its countries on the
report pages (dvbgen/report_pages.py).

section(Made(...)) is the whole section, in the order of the page, and adds every row to the report page of its country
(dvbgen/network_pages.py): the section itself has the counts and says where the rows are. Every part comes from the module
that made the decision (dvbgen/bandlimits.py, dvbgen/list_systems.py, dvbgen/official/), the two below from here:

	lists(result, ...)              the networks, where the sources disagree, what is kept for now
	regions_per_country(rg, ...)    what dvbgen/regions.py folded into country and area lists

`dvbgen networks` calls section() once per kind, after the lists and the JSON files are written, so nothing here can
change them.
"""
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date

from . import countries, deliveries, networks, report_pages as pages
from .markdown_text import cell, escape
from .model import ATSC, TERRESTRIAL

LISTED_EXAMPLES = 5  # folded sites of curated/terrestrial/names.json named in the report (the others only counted)


@dataclass
class Made:
	"""What a run of `dvbgen networks` made of one kind of list. None: that step did not run."""
	result: object  # networks.NetworkResult, its networks as published
	kept: list
	removed: list
	days: int  # REMOVE_AFTER_DAYS
	per_source: list = None  # [(name, networks, lines)] of the files per source
	sources_folder: str = "sources"
	services: object = None  # services.build()
	unnamed: dict = None  # {key: name} the names file does not list
	names_listed: tuple = ()  # the keys it does list
	voted_feeds: dict = None  # {name: (origin, licence)} of the official feeds that voted
	out_of_band: dict = None  # {source: [(file, frequency)]}
	feeds: dict = None  # the official feeds: {"previews", "on", "note", "atsc3", ...} (__main__.run_network_feeds)
	unsettled: dict = None  # ATSC: {country: [why its list waits]}
	band: object = None  # bandlimits.apply()
	band_limits: str = None  # the path of its settings
	complete: tuple = None  # the complete official lists: the arguments of complete.markdown after the title
	regrouped: object = None  # regions.Regrouped
	systems: object = None  # list_systems.apply()
	new_ids: list = None  # keys of the regions whose ID is not recorded yet
	region_ids: str = None  # the path of the recorded IDs
	ages: object = None  # list_ages.Ages, after of_result()


def section(made):
	"""The section of README.md for one kind of list; its rows go to the report pages."""
	from . import network_pages
	network_pages.add(made)
	d, nets, feeds = made.result.delivery, made.result.networks, made.feeds
	parts = [lists(made.result, made.kept, made.removed, made.days, made.per_source, made.sources_folder, made.services,
		made.unnamed, extra=made.voted_feeds, out_of_band=made.out_of_band)]
	if made.ages is not None:
		from . import list_ages
		parts.append(list_ages.markdown(made.ages, nets, networks.TITLES[d], deliveries.get(d).units, date.today())[:-1])
	if d == ATSC:
		from .sources import atsc
		parts.append(atsc.markdown(nets, made.unsettled, feeds["atsc3"] if feeds else ()))
	if made.band is not None:
		from . import bandlimits
		parts.append(bandlimits.markdown(made.band, made.band_limits))
	if made.complete is not None:
		from .official import complete
		parts.append(complete.markdown(networks.TITLES[d], *made.complete))
	if made.regrouped:
		parts.append(regions_per_country(made.regrouped, nets, made.names_listed))
	if made.systems:
		from . import list_systems
		parts.append(list_systems.markdown(made.systems))
	if made.new_ids:
		parts.append([f"- Region IDs: {len(made.new_ids)} {deliveries.get(d).units} have an ID that "
			f"{made.region_ids or 'curated/'} does not record yet (dvbgen/region_ids.py; record them with "
			"scripts/results/region_ids.py): " + ", ".join(made.new_ids[:10]) + (" …" if len(made.new_ids) > 10 else "") + ".\n"])
	if feeds:
		from .official import vote
		parts.append(vote.markdown(d, feeds["previews"], nets, feeds["on"], feeds["note"]))
	return "\n\n".join("\n".join(lines) for lines in parts)


def fold(lines, count, what):
	if count <= 10:
		return lines
	return ["<details>", f"<summary>Show the {count} {what}</summary>", ""] + lines + ["", "</details>"]


def on_pages(delivery, what):
	"""The sentence that says where the rows of a part are."""
	return f"{what}: `reports/{networks.FOLDER[delivery]}/<country>.md`."


def is_receiver(source, config):
	return bool(config is not None and config.groups.get(source))


def who(sources, config):
	"""Source names for the report; receiver scans are never named here (a cable or terrestrial scan tells where a
	receiver is): they count as "receivers (n)"."""
	plain = sorted({s for s in sources if not is_receiver(s, config)})
	receivers = {s for s in sources if is_receiver(s, config)}
	return plain + ([f"receivers ({len(receivers)})"] if receivers else [])


def reason_text(reason):
	"""The reason of combine._inclusion without the account name of a receiver."""
	return re.sub(r"only receivers of \S+", "receivers of 1 account only", reason)


def lists(result, kept=(), removed=(), days=3, per_source=None, prefix="sources", found_services=None, unnamed=None,
		extra=None, out_of_band=None):
	"""Section of the report for one delivery system. found_services: the services.json groups of services.build()
	(None: services not asked for). unnamed: {key: name} of the networks curated/<folder>/names.json does not list (None:
	no names file). out_of_band: {source: [(file, frequency)]} of the lines a reader left out because their frequency
	is outside the broadcasting bands (dvbgen/checks.py FREQUENCY_LIMITS)."""
	d = result.delivery
	title, file = networks.TITLES[d], networks.FILES[d]
	nets = result.networks
	lines_total = sum(len(n.transponders) for n in nets)
	by_country = defaultdict(lambda: [0, 0])
	for n in nets:
		by_country[networks.country_of(n.key)][0] += 1
		by_country[networks.country_of(n.key)][1] += len(n.transponders)
	unit = deliveries.get(d).units
	lines = [f"## {title} ({file})", "",
		f"{len(nets)} {unit} in {len([c for c in by_country if c != countries.NO_COUNTRY])} countries"
		+ (f" plus {by_country[countries.NO_COUNTRY][0]} lists for any country" if countries.NO_COUNTRY in by_country else "")
		+ f", {lines_total} transponders (start frequencies for a scan; enigma2 finds the rest through the network "
		f"information). Sources: {', '.join(who(result.sources, result.config)) or 'none'}. One open list is enough for a line here; "
		f"lines of the same {unit[:-1]} from several sources are voted like satellite transponders.", ""]
	scans = [n for n in nets if networks.is_scan_list(n.key)]
	if scans:
		lines += [f"Scan lists of every channel of a country: {len(scans)} {unit}, "
			f"{sum(len(n.transponders) for n in scans)} transponders ({', '.join(sorted(n.key for n in scans))}). A choice to "
			"scan the whole country, no confirmation that a channel is in use: not compared with the complete official "
			"lists.", ""]
	if unnamed is not None:
		listed = len(nets) - len(unnamed)
		lines += [f"Names, countries and flags: {listed} {unit} from curated/{networks.FOLDER[d]}/names.json; not in "
			f"curated/{networks.FOLDER[d]}/names.json: {len(unnamed)} (they keep the name, country and flags of the sources; a "
			"maintainer adds them, docs/maintainers/)" + (": " + ", ".join(f"{escape(n)} ({k})" for k, n in sorted(unnamed.items())[:50])
			+ (f" and {len(unnamed) - 50} more" if len(unnamed) > 50 else "") if unnamed else "") + ".", ""]
	skipped = {name: found for name, found in (out_of_band or {}).items() if found}
	if skipped:
		from .checks import limits_text
		listed = [f"{f} {freq}" for found in skipped.values() for f, freq in found]
		lines += [f"Lines left out because their frequency is outside the broadcasting bands ({limits_text(d)}; a unit "
			f"error in the source): {sum(len(v) for v in skipped.values())} ("
			+ "; ".join(f"{name}: {len(v)}" for name, v in sorted(skipped.items())) + "): "
			+ escape(", ".join(listed[:20])) + (f" and {len(listed) - 20} more" if len(listed) > 20 else "") + ".", ""]
	if result.out_of_range:
		listed = [f"{who([source], result.config)[0]}: {network} {label}" for source, network, label in result.out_of_range]
		lines += [f"Lines left out because no tuner receives them (frequency or symbol rate, dvbgen/model.py): {len(listed)} ("
			+ escape(", ".join(listed[:20])) + (f" and {len(listed) - 20} more" if len(listed) > 20 else "") + ").", ""]
	if result.duplicates:
		lines += [f"Lines a source lists twice in one {unit[:-1]} with the same values: {result.duplicates}, counted once.", ""]
	rows = ["| Country | " + unit.capitalize() + " | Transponders |", "|---|---|---|"]
	for cc in sorted(by_country, key=lambda c: (c == countries.NO_COUNTRY, c)):
		label = "any country" if cc == countries.NO_COUNTRY else f"{countries.plugin.name(cc)} ({cc})"
		rows.append(f"| {label} | {by_country[cc][0]} | {by_country[cc][1]} |")
	lines += fold(rows, len(by_country), "countries") + [""]
	conflicts = [c for c in result.clusters if c.included and c.conflicts]
	lines += [f"### {title}: sources disagree ({len(conflicts)})", ""]
	if conflicts:
		per_field = Counter(fname for c in conflicts for fname in c.conflicts)
		lines += [f"{len(conflicts)} transponders, {sum(per_field.values())} values: "
			+ ", ".join(f"{networks.field_name(f)} {n}" for f, n in sorted(per_field.items(), key=lambda kv: (-kv[1], kv[0])))
			+ ". The heaviest value is used. " + on_pages(d, "Every value with its weight and sources"), ""]
	else:
		lines += ["None.", ""]
	if result.corrections is not None:
		from . import corrections as corr
		lines += [f"### {title}: maintainers' corrections ({len(result.corrections)})", "",
			f"curated/{networks.FOLDER[d]}/corrections.json: corrections the maintainers made by hand, each with its reason and evidence "
			f"(\"add\": a line as it should be, a vote of the source \"{corr.SOURCE}\" that outweighs all other sources; "
			"\"remove\": the matching lines are left out).", ""]
		if result.corrections:
			lines += [f"| Action | {unit.capitalize()[:-1]} | Line | Reason | Evidence | Effect |", "|---|---|---|---|---|---|"]
			lines += [f"| {e['action']} | {escape(e['where'])} | {escape(corr.describe(d, e['transponder']))} | {cell(e['reason'])} | "
				f"{cell(e['evidence'])} | {escape(e['effect'])} |" for e in result.corrections]
		else:
			lines.append("None.")
		lines.append("")
	left = [c for c in result.clusters if not c.included]
	if left:
		lines += [f"Left out: {len(left)} lines without enough sources (" + "; ".join(sorted({reason_text(c.reason) for c in left})[:5]) + "). "
			+ on_pages(d, "Every line with the reason"), ""]
	lines += [f"### {title}: kept for now ({len(kept)})", "",
		f"Lines of the previous {file} that their sources no longer give; they stay until they have been missing on "
		f"{days} different days in a row (REMOVE_AFTER_DAYS)." + (f" Removed in this run: {len(removed)}." if removed else ""), ""]
	lines += [on_pages(d, "Every line with its day and the reason") if kept else "None.", ""]
	if found_services is not None:
		from . import services
		lines += services.markdown(found_services, f"### {title}: services ({len(found_services)} {unit})")[:-1]
		if not found_services:
			lines[-1] = (f"No receiver scan with the opt-in for {d} reported services of a {unit[:-1]} in this run "
				"(services of receivers alone need receivers of 2 accounts).")
		lines.append("")
	if per_source is not None:
		folder = f"{prefix}/{networks.FOLDER[d]}"
		lines += [f"### {title}: one file per source", ""]
		if per_source:
			lines += [f"| File | {unit.capitalize()} | Transponders | Source | Licence |", "|---|---|---|---|---|"]
			for name, n, t in per_source:
				origin, licence = networks.source_info(name, d, extra)
				lines.append(f"| [{folder}/{name}.xml]({folder}/{name}.xml) | {n} | {t} | {origin} | {licence} |")
		else:
			lines.append("None.")
		lines.append("")
	return lines


def _label(cc):
	return f"{countries.plugin.name(cc)} ({cc})" if cc != countries.NO_COUNTRY else "any country"


def regions_per_country(rg, nets, names_listed=None):
	"""The report section: regions per country of the regrouped countries, the countries with more than the limit,
	the folded sites without an area and the folded sites that curated/terrestrial/names.json still lists."""
	from . import network_pages
	per = defaultdict(int)
	for n in nets:
		per[n.key.split("-", 1)[0]] += 1
	of = network_pages.Regions({n.key: n.name for n in nets}, rg.moved, {**rg.folded, **rg.dropped})
	lines = ["### Terrestrial: regions per country", "",
		"For the countries with an official feed (curated/terrestrial/regions.json, dvbgen/regions.py): a country list with "
		"every channel in use, area lists and the main stations; the other transmitter sites are folded into their area "
		"and the country list (their lines stay in sources/terrestrial/<feed>.xml and provenance/terrestrial/).", ""]
	if rg.countries:
		lines += ["| Country | Regions | Country list | Area lists | Main stations | Sites folded | Sites without area | "
			"Other regions folded |", "|---|---|---|---|---|---|---|---|"]
		for cc, s in sorted(rg.countries.items()):
			lines.append(f"| {_label(cc)} | {per[cc]} | {s['lists']} | {s['areas']} | {s['main']} | {s['folded']} | "
				f"{s['unmapped']} | {s.get('dropped', 0)} |")
		lines.append("")
	else:
		lines += ["No country regrouped in this run (no feed lines of the countries of the settings).", ""]
	over = sorted(cc for cc, n in per.items() if n > rg.limit)
	if over:
		lines += [f"- Warning: {_label(cc)}: {per[cc]} regions, more than {rg.limit}." for cc in over] + [""]
	lines += [f"- {escape(note)}" for note in rg.notes] + ([""] if rg.notes else [])
	if rg.same:
		lines += [f"- {len(rg.same)} regions are the same as another region (curated/terrestrial/regions.json \"same\") "
			"and are one region now: " + ", ".join(escape(of(k)) for k in sorted(rg.same)) + ".", ""]
	for cc, names in sorted(rg.unmapped.items()):
		lines += ["<details>", f"<summary>{_label(cc)}: {len(names)} folded sites without an area (only in the country "
			"list until the feed gives their area or a maintainer adds it to \"areas\" of curated/terrestrial/regions.json)"
			"</summary>", "", ", ".join(map(escape, names)), "", "</details>", ""]
	if rg.dropped:
		lines += ["<details>", f"<summary>{len(rg.dropped)} regions no official feed has, folded into the country list of "
			"their country (the regions follow the source)</summary>", "",
			", ".join(escape(pages.network_name(v, k)) for k, v in sorted(rg.dropped.items())), "", "</details>", ""]
	if rg.unconfirmed:
		lines += [f"- {len(rg.unconfirmed)} lines of these regions only the open lists give are not in the complete "
			"official list of their country and leave through the retention: " + ", ".join(
			f"{cc} {n}" for cc, n in sorted(Counter(u["network"][:2] for u in rg.unconfirmed).items()))
			+ ". " + on_pages(TERRESTRIAL, "Every line"), ""]
	listed = sorted(k for k in rg.folded if k in (names_listed or ()))
	if listed:
		# The maintainers keep these names (a site may become a region of its own again), so only a count and a
		# few examples, not the whole list on every run.
		shown = ", ".join(escape(pages.network_name(rg.folded[k], k)) for k in listed[:LISTED_EXAMPLES])
		more = f" and {len(listed) - LISTED_EXAMPLES} more" if len(listed) > LISTED_EXAMPLES else ""
		lines += [f"- {len(listed)} folded sites are still in curated/terrestrial/names.json (kept, not used while they are "
			f"folded), for example {shown}{more}.", ""]
	return lines
