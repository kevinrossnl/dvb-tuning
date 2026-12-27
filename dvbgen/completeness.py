"""How complete the lists are: which part of every list an official source confirms, per country, and which part is measured
(docs/data/completeness.md).

	python3 scripts/results/completeness.py OUT [--open DIR] [--feeds DIR]

Reads the provenance of the run (dvbgen/provenance.py), the register of official sources (dvbgen/official/registry.py) and which of
them were delivered (dvbgen/run_info.py): nothing is downloaded. Writes

	metadata/completeness.json     the numbers
	reports/completeness.md        the page

What counts: a line is confirmed when an official source gives it. The lists for any country (XX) do not count, and the lists of
all channels of a country (COUNTRY_LISTS) not in the lines and regions, as they repeat them or are worked out; an official source of
only such a list does count for the number of countries. A line is measured when a receiver scan or a text from the signal has it.

Confirmed is not the same as complete: nobody knows the lines that are missing. So a country is only "complete" when its
source says that it names every multiplex (FeedSource.complete).

Cable, terrestrial and ATSC: the measured lines are only a total of the whole list, in the page and in the file. A country with few
receivers would otherwise stand out here; which line was measured is in the provenance.
"""
import json
import os
from collections import Counter, defaultdict

from . import dataset, deliveries, layout, provenance, report_pages, run_info
from .countries import plugin
from .networks import SCAN_LIST_PART
from .official import registry
from .source_quality import SCANS, source_name

FORMAT = 1
REPORT = "completeness.json"
PAGE = "completeness.md"
TITLES = {d.folder: d.title for d in deliveries.DELIVERIES}
ORDER = ("satellites", "terrestrial", "cables", "atsc")
COUNTRY_LISTS = (SCAN_LIST_PART, "allchannelsinuse")  # "<country>: all possible channels" and "<country>: channels in use"
SIGNAL_LISTS = ("sat-si", "receiver-si")  # texts from the signal itself; together one source (scripts/results/compare.sh --joint)
SHOWN_POSITIONS = 15

COMPLETE, CONFIRMED, PARTLY, COUNTRY_LIST = "complete", "all lines confirmed", "partly", "only a country list"
START_VALUES, WAITING, NO_SOURCE = "start values only", "waiting for the first reading", "no official source"
STATUSES = {
	COMPLETE: "an official source confirms every line, and it says that it names every multiplex at its transmitters",
	CONFIRMED: "an official source confirms every line, but a channel can be missing",
	PARTLY: "an official source confirms some of the lines",
	COUNTRY_LIST: "the official source names channels of the country, without their regions",
	START_VALUES: "the provider only publishes the start frequency for a scan; its other lines are not confirmed",
	WAITING: "an official source is known, but this run had no reading of it",
	NO_SOURCE: "no official source is in use",
}


def country_codes():
	return sorted(plugin.COUNTRIES)


def origins(sources):
	"""The independent sources: all receiver scans are one, and so are the texts from the signal."""
	return {SIGNAL_LISTS[0] if n in SIGNAL_LISTS else n for n in map(source_name, sources) if n}


def official(sources):
	return [s for s in sources if s in registry.BY_NAME]


# --- the numbers ---

def _status(place, known):
	"""The status of a country with its numbers; known: its sources that were not delivered."""
	if not place["sources"]:
		return WAITING if known else NO_SOURCE
	if not place["official"]:
		return COUNTRY_LIST
	if place["official"] == place["start_values"]:
		return START_VALUES
	if place["official"] < place["lines"] or place["start_values"]:
		return PARTLY
	return COMPLETE if any(registry.BY_NAME[s].complete for s in place["sources"]) else CONFIRMED


def network_numbers(entries, folder, missing):
	"""The numbers of a list with regions or providers. missing: the names of the official sources that were not delivered."""
	total, places = Counter(), {}
	units, seen = defaultdict(lambda: defaultdict(set)), set()
	for e in entries:
		code, _, name = e["network"].partition("-")
		if code == "XX":
			continue
		place = places.setdefault(code, Counter())
		sources, given = e["sources"], official(e["sources"])
		units[code]["sources"].update(given)
		seen.update(given)
		if name in COUNTRY_LISTS:
			place["country_list_official"] += bool(given)
			continue
		start = bool(given) and all(registry.BY_NAME[s].start_values for s in given)
		place.update(lines=1, official=bool(given), start_values=start)
		units[code]["all"].add(name)
		if given:
			units[code]["official"].add(name)
		if given and not start:
			units[code]["listed"].add(name)
		measured = bool(origins(sources) & {SCANS, SIGNAL_LISTS[0]})
		total.update(measured=measured, both=measured and bool(given), only_open_lists=bool(sources) and not given and not measured,
			no_source_now=not sources)
	known = [s for s in registry.SOURCES if deliveries.get(s.delivery).folder == folder]
	waiting = [s for s in known if s.name in missing]
	out = []
	for code, n in sorted(places.items(), key=lambda x: dataset.country_name(x[0])):
		u = units[code]
		place = {"code": code, "name": dataset.country_name(code), "units": len(u["all"]), "units_official": len(u["official"]),
			"units_start_values": len(u["official"] - u["listed"]), **{k: int(n[k]) for k in ("lines", "official", "start_values",
			"country_list_official")}, "sources": sorted(u["sources"])}
		out.append({**place, "status": _status(place, [s for s in waiting if s.country == code])})
	return {"lines": sum(p["lines"] for p in out), "official": sum(p["official"] for p in out),
		**{k: int(total[k]) for k in ("measured", "both", "only_open_lists", "no_source_now")},
		**{k: sum(p[k] for p in out) for k in ("start_values", "units", "units_official", "units_start_values")},
		"countries": len(out), "countries_official": sum(bool(p["sources"]) for p in out), "places": out,
		"waiting": [{"source": s.name, "country": s.country} for s in sorted(waiting, key=lambda s: (dataset.country_name(s.country), s.name))],
		"not_used": sorted(s.name for s in known if s.name not in missing and s.name not in seen)}


def satellite_numbers(entries):
	total, positions = Counter(), defaultdict(Counter)
	for e in entries:
		found = origins(e["sources"])
		signal, scans = SIGNAL_LISTS[0] in found, SCANS in found
		n = Counter(lines=1, measured=signal or scans, two_or_more=len(found) > 1, one_source=bool(e["sources"]) and len(found) < 2)
		total.update(n)
		total.update(measured_signal_lists=signal, measured_receivers=scans, only_open_lists=bool(e["sources"]) and not (signal or scans),
			no_source_now=not e["sources"])
		positions[report_pages.satellite_code(e["position"], int(e["transponder"].split(" ", 1)[0]) * 1000)].update(n)
	keys = ("lines", "measured", "two_or_more", "one_source")
	return {**{k: int(total[k]) for k in (*keys, "measured_signal_lists", "measured_receivers", "only_open_lists", "no_source_now")},
		"positions": [{"code": c, **{k: int(n[k]) for k in keys}} for c, n in sorted(positions.items())]}


def build(out, sources=None):
	"""The numbers of a run (a results folder, or the flat output of compare.sh). sources: those of run.json; None: the ones in it."""
	run = run_info._load(report_pages.file_of(out, run_info.NAME))  # pylint: disable=protected-access
	sources = run.get("sources") if sources is None else sources
	if not sources:
		raise ValueError("the sources of the run are not known (run.json)")
	missing = {s["name"] for s in sources if s.get("state") == run_info.NOT_DELIVERED}
	lists = {}
	for kind in ORDER:
		entries = provenance.read(report_pages.file_of(out, provenance.file_name(kind))) or provenance.of_results(out, kind)
		if entries:
			lists[kind] = satellite_numbers(entries) if kind == "satellites" else network_numbers(entries, kind, missing)
	if not lists:
		raise ValueError("no provenance")
	run = run if run.get("generated") else run_info.of_run()
	return {"format": FORMAT, "generated": run["generated"], "commit": run.get("commit"), "run": run.get("run"), "lists": lists}


# --- the page ---

def percent(part, whole):
	"""Rounded down: 99.9% is not 100%."""
	if not whole:
		return "-"
	return "<1%" if 0 < 100 * part < whole else f"{100 * part // whole}%"


def _share(part, whole):
	return f"{part} ({percent(part, whole)})" if part else "0"


def _table(head, rows, right=()):
	return ["| " + " | ".join(head) + " |", "|" + "|".join("---:" if h in right else "---" for h in head) + "|"] \
		+ ["| " + " | ".join(map(str, r)) + " |" for r in rows] + [""]


def _summary(lists):
	rows = []
	for kind, n in lists.items():
		own = kind != "satellites"
		units = deliveries.by_folder(kind).units
		rows.append((f"[{TITLES[kind]}]({kind}.md)", n["lines"], _share(n["official"], n["lines"]) if own else "none exists",
			_share(n["measured"], n["lines"]), _share(n["both"], n["lines"]) if own else "-", _share(n["only_open_lists"], n["lines"]),
			f"{n['units_official']} of {n['units']} {units}" if own else "-", f"{n['countries_official']} of {n['countries']}" if own else "-"))
	head = ("List", "Lines", "Official source", "Measured", "Both", "Only open lists", "With an official source", "Countries with an official source")
	return _table(head, rows, head[1:6])


def _notes(lists):
	out = []
	for kind, n in lists.items():
		units = deliveries.by_folder(kind).units
		if n.get("start_values"):
			out.append(f"- **{TITLES[kind]}:** {n['start_values']} of the {n['official']} confirmed lines are only the start frequency of a "
				f"provider. {n['units_start_values']} of the {n['units_official']} {units} with an official source have nothing more, and so have "
				f"{sum(p['status'] == START_VALUES for p in n['places'])} of the {n['countries_official']} countries.")
		if n["no_source_now"]:
			out.append(f"- **{TITLES[kind]}:** {n['no_source_now']} lines have no source in this run and wait to be removed.")
	return out + [""] if out else []


def _confirmed(place):
	listed = place["official"] - place["start_values"]
	if place["status"] == COUNTRY_LIST:
		return f"{place['country_list_official']} in the country list"
	return " + ".join([_share(listed, place["lines"])] * bool(listed) + [f"{place['start_values']} start value{'s' * (place['start_values'] > 1)}"] * bool(place["start_values"]))


def _place(kind, place):
	return f"[{place['name']}]({kind}/{place['code'].lower()}.md)"


def _networks(kind, n):
	title, units = TITLES[kind], deliveries.by_folder(kind).units.capitalize()
	by = [p for p in n["places"] if p["sources"]]
	lines = [f"## {title}", ""]
	if by:
		lines += _table(("Country", units, "With an official source", "Lines", "Confirmed", "Status", "Official sources"),
			[(_place(kind, p), p["units"], p["units_official"], p["lines"], _confirmed(p), p["status"], ", ".join(p["sources"])) for p in by],
			(units, "With an official source", "Lines", "Confirmed"))
	if n["waiting"]:
		status = {p["code"]: p["status"] for p in n["places"]}
		lines += [f"### {title}: waiting for the first reading", "", "An official source is known, but this run had no reading of it.", "",
			*_table(("Country", "Official source", "Status of the country now"), [(dataset.country_name(w["country"]), w["source"],
				status.get(w["country"], "not in the list")) for w in n["waiting"]])]
	none = [p for p in n["places"] if p["status"] == NO_SOURCE]
	if none:
		lines += [f"### {title}: no official source", "", *_table(("Country", units, "Lines"),
			[(_place(kind, p), p["units"] or "only the scan list", p["lines"] or "-") for p in none], (units, "Lines"))]
	if n["not_used"]:
		lines += [f"Read, but no line of the list rests on it: {', '.join(n['not_used'])}. The reason is in [the sources](sources.md).", ""]
	return lines


def _satellites(n):
	places = n["positions"]
	several = sum(p["two_or_more"] == p["lines"] for p in places)
	single = sum(p["one_source"] == p["lines"] for p in places)
	most = sorted(places, key=lambda p: (-p["one_source"], p["code"]))[:SHOWN_POSITIONS]
	return ["## Satellite", "", "There are no official lists of transponders. Two other things say how sure a line is: a measurement of the signal, "
		"and a second independent source.", "",
		*_table(("Lines", "Number"), (("measured", _share(n["measured"], n["lines"])),
			("- in a list the operator broadcasts itself (`sat-si`)", n["measured_signal_lists"]), ("- received by a receiver", n["measured_receivers"]),
			("two or more independent sources", _share(n["two_or_more"], n["lines"])), ("only one source", _share(n["one_source"], n["lines"]))), ("Number",)),
		"A measured line can also have two or more sources. All receivers together count as one source.", "",
		*_table(("Positions", "Number"), (("every line has two or more sources", several),
			("some lines have only one source", len(places) - several - single), ("every line has only one source", single),
			("all positions", len(places))), ("Number",)),
		"### Positions with the most lines of only one source", "",
		*_table(("Position", "Lines", "Measured", "Two or more sources", "Only one source"),
			[(f"[{p['code'].upper()}](satellites/{p['code']}.md)", p["lines"], p["measured"], p["two_or_more"], p["one_source"]) for p in most],
			("Lines", "Measured", "Two or more sources", "Only one source")),
		f"Every position is in [completeness.json](../{layout.METADATA}/{REPORT}).", ""]


COUNTING = """## How this is counted

- **Confirmed** (*Official source*): a regulator, network operator or provider lists the line itself. It does not mean that every
  channel is in the list: nobody can count what is missing.
- **Measured**: a receiver scan has the line, or a list that is broadcast in the signal itself. *Both*: also an official source.
- **Only open lists**: neither of the two. The line can be right, but only lists made by volunteers or websites have it.
- **Not counted**: the lists for any country, and in the lines and regions also the lists "all channels" of a country. A country where only
  such a list has an official source does count as a country with one.
- **Measured** is only a total here for terrestrial, cable and ATSC. So a country below without an official source can still have
  measured lines. Which ones is in [provenance/](../provenance/), as a number of receivers.
- Percentages are rounded down.

"""


def markdown(report):
	lists = report["lists"]
	lines = ["# How complete are the lists", "", run_info.made_line(report), "",
		"Which part of the lists an official source confirms, and which part was measured on the air or the cable. "
		"The rest comes only from open lists.", "", *_summary(lists), *_notes(lists), COUNTING.rstrip("\n"), ""]
	if any(k != "satellites" for k in lists):
		lines += ["## What the status means", "", *_table(("Status", "Meaning"), STATUSES.items())]
	for kind, n in lists.items():
		lines += _satellites(n) if kind == "satellites" else _networks(kind, n)
	return "\n".join(lines).rstrip("\n") + "\n"


def write(out, sources=None):
	"""Write the numbers and the page in their place of the results branch. -> the numbers."""
	report = build(out, sources)
	page = markdown(report)  # both are made before one is written
	dataset.write_file(os.path.join(out, layout.METADATA, REPORT), json.dumps(report, ensure_ascii=False, indent=1) + "\n")
	dataset.write_file(os.path.join(out, layout.REPORTS, PAGE), page)
	return report
