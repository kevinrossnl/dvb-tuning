"""The rows of cable, terrestrial and ATSC on the report pages (dvbgen/report_pages.py), and the numbers of a run.

add(made) adds every row a run of `dvbgen networks` knows (made: network_report.Made) to the page of its country:

	overview    every provider, region or list with its lines, when its content last changed at its sources (dvbgen/list_ages.py),
	            the places it covers and what waits to be removed
	disagree    every value of a line in the list on which its sources do not agree, the value used in front
	left_out    every line a source gives that is not in the list, with the reason (WHY). A line that only receivers have is counted
	            ("left_out_only_receivers") and not shown: its region would tell where a receiver is
	kept        every line that is only there until it has been missing on enough days, with the day
	check       lines whose values can hardly exist together (dvbgen/plausibility.py)

The comparison with the lists of the regulators comes from dvbgen/official/. No part has a limit, so the rows of a part on all pages together are its number of the whole list.

A region is always written by Regions: "Hannington (GB-hannington)" with the name the list has; one the list no longer has
as its old name and key, and where its channels are now when that is known.

The numbers of a list for a summary go to dvbgen/run_numbers.py: counted(), and how many rows every part has.
"""
from collections import Counter, defaultdict
from datetime import date

from . import deliveries, list_ages, networks, report_pages
from .markdown_text import escape
from .model import ATSC, TERRESTRIAL
from .run_numbers import note

LEFT_OUT_COLUMNS = ("Line", "Why", "Sources")  # behind the region
# The kinds of reasons in the numbers ("left_out"); the text of a row has the details. dvbgen/left_out.py adds rows and numbers of its
# own: the lines a feed gives with a status, by that status.
WHY = ("too_few_sources", "complete_list", "above_band", "not_in_use", "correction", "out_of_range", "does_not_vote")
UNIT = {k: v.capitalize()[:-1] for k, v in deliveries.values("units", networks=True).items()}  # "Provider", "Region", "List"
TOLERANCE_KHZ = 1000
ALL_PLACES = "every place of the lists per area"


class Regions:
	"""The name of a region on a page, by its key."""

	def __init__(self, names, moved=None, old=None):
		"""names: {key: name} of the list; moved: {key: [keys of the lists its channels went to, the nearest first]}; old: {key: name}
		of regions the list does not have (any more)."""
		self.names = names
		self.moved, self.old = moved or {}, old or {}

	def now_in(self, key):
		"""The key of the region of the list the channels of key are in: itself, where it went, or None."""
		waiting, seen = [key], set()
		while waiting:
			k = waiting.pop(0)
			if k in self.names:
				return k
			if k not in seen:
				seen.add(k)
				waiting += self.moved.get(k, [])
		return None

	def __call__(self, key):
		if key in self.names:
			return report_pages.network_name(self.names[key], key)
		now = self.now_in(key)
		text = report_pages.network_name(self.old[key], key) if self.old.get(key) else key  # no source of the run named it
		return text + (f", now in {report_pages.network_name(self.names[now], now)}" if now else ", not in the list")


def regions_of(made):
	"""Regions of a run: the names the sources gave and where dvbgen/regions.py folded a region."""
	result, rg = made.result, made.regrouped
	weights = result.config.weights if result.config is not None else {}
	old = {k: max(sorted(names.items()), key=lambda kv: weights.get(kv[0], 1))[1] for k, names in result.names.items() if names}
	for p in (made.feeds or {}).get("previews", ()):
		for line in p["lines"]:
			old.setdefault(line.network, line.name)
	if rg:
		old.update({**rg.folded, **rg.dropped})
	return Regions({n.key: n.name for n in result.networks}, rg.moved if rg else None, old)


# --- the rows: [(key or country, row)] per part, and the columns ---

def _day(days, wanted):
	return f"day {days} of {wanted}"


def _places(made, net, regions, in_areas):
	"""The names of the sites and regions in a list, "; " between them; a country with lists per area names in its own list
	only the places that are in none of them (in_areas: the ones that are)."""
	rg = made.regrouped
	if not rg:
		return ""

	def names(keys):
		return sorted({regions.names.get(k) or regions.old.get(k) or k for k in keys}, key=str.casefold)

	members = rg.members.get(net.key)
	if members is None:  # a region of its own: the same site under the name of another list
		return "; ".join(names(k for k, into in rg.same.items() if into == net.key))
	if _of_area(rg, net.key) or not in_areas & set(members):
		return "; ".join(names(members))
	return "; ".join([ALL_PLACES, *names(k for k in members if k not in in_areas)])


def _of_area(rg, key):
	return rg.kinds.get(key, ("",))[0] == "area"


def _overview(made, regions):
	waiting = defaultdict(list)
	for k in made.kept:
		waiting[k["network"]].append(k["days"])
	rows, with_places, rg = [], made.result.delivery == TERRESTRIAL, made.regrouped
	in_areas = {k for key, keys in rg.members.items() if _of_area(rg, key) for k in keys} if rg else set()
	for n in made.result.networks:
		days = waiting[n.key]
		text = ""
		if days:
			low, high = min(days), max(days)
			text = f"{len(days)}, " + _day(low if low == high else f"{low} to {high}", made.days)
		changed = [report_pages.Markdown(list_ages.cell(n.key, made.ages.per_network.get(n.key, {}), date.today()))] if made.ages is not None else []
		rows.append((n.key, [regions(n.key), len(n.transponders), *changed, *([_places(made, n, regions, in_areas) or None] if with_places else []), text or 0]))
	return ("Lines", *(["Last changed"] if made.ages is not None else []), *(["Places"] if with_places else []), "Waiting to be removed"), rows


def _disagree(made, regions):
	from .network_report import who
	d, config, rows = made.result.delivery, made.result.config, []
	for c in _ordered(made.result.clusters):
		if not c.included:
			continue
		for name, votes in sorted(c.conflicts.items()):
			values = [f"{escape(networks.value_name(d, name, v.value))}" for v in votes]
			values[0] = f"**{values[0]}**"  # the heaviest is the one the list has
			text = "; ".join(f"{value} ({v.weight:g}, {escape(', '.join(who(v.sources, config)))})" for value, v in zip(values, votes))
			rows.append((c.position, [regions(c.position), c.transponder.label(), networks.field_name(name), report_pages.Markdown(text)]))
	return ("Line", "Field", "Values (weight, sources)"), rows


def _ordered(clusters):
	return sorted(clusters, key=lambda c: (c.position, c.transponder.frequency, c.transponder.label()))


class Reasons:
	"""Why a line of a source is not in the list: (kind of WHY, text)."""

	def __init__(self, made):
		self.by_line = {}  # (network, label) -> the reason of a rule after the vote
		self.clusters = defaultdict(list)  # (network, label) -> the lines the vote left out
		self.regions = defaultdict(set)  # country -> the networks with such a line
		for c in made.result.clusters:
			if not c.included:
				self.regions[networks.country_of(c.position)].add(c.position)
				self.clusters[(c.position, c.transponder.label())].append(c)
		band = made.band or {}
		for row in band.get("dropped", ()):
			limit = band["limits"][row["country"]]
			self.by_line[(row["network"], row["transponder"])] = ("above_band",
				f"above the broadcasting band of {row['country']} ({limit.limit_mhz} MHz since {limit.since})")
		for row in band.get("unused", ()):
			used = band["in_use"][row["country"]]
			self.by_line[(row["network"], row["transponder"])] = ("not_in_use",
				f"{row['country']} broadcasts in {row['system']}, which a DVB-T tuner can not receive" if row["system"] else
				f"channel not in use in this area (channels of {row['country']} since {used.since})" if row["elsewhere"] else
				f"channel no longer in use in {row['country']} (since {used.since})")
		for row in band.get("no_channel", ()):
			self.by_line[(row["network"], row["transponder"])] = ("not_in_use", f"no TV channel of {row['country']} has this frequency")
		checked, found, _ = made.complete or ((), None, None)
		self.read = {f["source"]: f["date"] for f in checked}
		for row in (found or {}).get("unconfirmed", ()):
			self.by_line[(row["network"], row["transponder"])] = self.complete(row["feed"])
		self.unconfirmed = {(u["network"], u["transponder"]): self.complete(u["feed"])
			for u in (made.regrouped.unconfirmed if made.regrouped else ())}

	def complete(self, feed):
		return "complete_list", f"not in the complete official list of {feed} (read {self.read.get(feed, '?')})"

	def of(self, c):
		from .corrections import SOURCE
		from .network_report import reason_text
		found = self.by_line.get((c.position, c.transponder.label()))
		if found:
			return found
		if c.reason.startswith(f"removed by the {SOURCE}"):
			return "correction", c.reason
		return "too_few_sources", f"too few sources: {reason_text(c.reason)}"

	def of_kept(self, key, label, members):
		"""Why the list has a line only for now; members: the regions a list per country or area is made of."""
		for k in (key, *members):
			if self.clusters.get((k, label)):
				return self.of(self.clusters[(k, label)][0])[1]
			if (k, label) in self.unconfirmed:
				return self.unconfirmed[(k, label)][1]
		return "no source has it any more"


def _left_out(made, regions, reasons, counts):
	from .network_report import who
	result, rows = made.result, []
	kept = {(k["network"], k["transponder"]) for k in made.kept}

	def add(key, label, reason, sources):
		if {(key, label), (regions.now_in(key), label)} & kept:
			return  # still there: "Waiting to be removed" has it, with the reason
		counts[reason[0]] += 1
		rows.append((key, [regions(key), label, reason[1], ", ".join(sources)]))

	for c in _ordered(result.clusters):
		if c.included:
			continue
		if _only_receivers(c, result.config):
			counts["only_receivers"] += 1
		else:
			add(c.position, c.transponder.label(), reasons.of(c), who(c.sources, result.config))
	given = defaultdict(set)  # (network, label) -> the sources
	have = defaultdict(list)  # network -> its lines, also those left out
	for c in result.clusters:
		given[(c.position, c.transponder.label())] |= set(c.sources)
		have[c.position].append(c.transponder)
	for (key, label), reason in reasons.unconfirmed.items():
		add(key, label, reason, who(given[(key, label)], result.config))
	nowhere = ("out_of_range", "no tuner receives this frequency or symbol rate (a unit error in the source)")
	for source, key, label in result.out_of_range:
		add(key, label, nowhere, who([source], result.config))
	if result.delivery != ATSC:
		from .sources.dtv_scan_tables import network_of
		for source, found in sorted((made.out_of_band or {}).items()):
			for file, label in found:
				net = network_of(file)
				if net:
					regions.old.setdefault(*net)
					add(net[0], label, nowhere, [source])
	for p, why in _not_voting(made):
		for line in sorted(p["lines"], key=lambda x: (x.network, x.frequency)):
			tp = line.transponder()
			if not any(abs(t.frequency - tp.frequency) <= TOLERANCE_KHZ and getattr(t, "plp_id", 0) == getattr(tp, "plp_id", 0)
					for t in have[line.network]):
				add(line.network, tp.label(), ("does_not_vote", f"only {p['source']} has it, which does not vote ({why})"), [p["source"]])
	return LEFT_OUT_COLUMNS, rows


def _only_receivers(c, config):
	from .network_report import is_receiver
	return all(is_receiver(s, config) for s in c.sources)


def _not_voting(made):
	from .official import vote
	feeds = made.feeds or {}
	return [(p, why) for p in feeds.get("previews", ()) for why in [vote.why_not(p, feeds["on"])] if why]


def _kept(made, regions, reasons):
	rows, held = [], {}
	if made.unsettled:
		from .official import stationlists
		held = {key: why for country, why in made.unsettled.items() for key in stationlists.of(country).keys()}
	order = {n.key: i for i, n in enumerate(made.result.networks)}
	members = made.regrouped.members if made.regrouped else {}
	for k in sorted(made.kept, key=lambda k: (order.get(k["network"], len(order)), float(k["transponder"].split()[0]))):
		key = k["network"]
		wait = held.get(key)
		of = members.get(key, ())
		if of and not _of_area(made.regrouped, key):  # the list of the country: also a region that has no other line left
			of = sorted(reasons.regions[networks.country_of(key)] | set(of))
		rows.append((key, [regions(key), k["transponder"], _day(k["days"], made.days) + (", not counted in this run" if wait else ""),
			"; ".join(wait) if wait else reasons.of_kept(key, k["transponder"], of)]))
	return ("Line", "Day", "Why"), rows


def _check(made, regions):
	from . import plausibility
	rows = []
	for n in made.result.networks:
		for f in plausibility.networks([n], made.result.delivery):
			rows.append((n.key, [regions(n.key), f.line.removeprefix(f"{n.name}: "), plausibility.CHECKS[f.check], f.why]))
	return CHECK_COLUMNS, rows


CHECK_COLUMNS = ("Line", "Check", "Found")


# --- to the pages ---

def put(delivery, part, columns, rows):
	"""Add rows [(network key, [value, ...])] of a kind of list to the pages of their countries. columns: without the first one,
	the region. -> the number of rows"""
	per = defaultdict(list)
	for key, row in rows:
		per[report_pages.code_of(key)].append(row)
	for code, found in sorted(per.items()):
		report_pages.add(networks.FOLDER[delivery], code, part, (UNIT[delivery], *columns), found)
	return len(rows)


def add(made):
	"""Every row of made to the pages, and its numbers to dvbgen/run_numbers.py. -> the numbers"""
	d, regions, reasons, left = made.result.delivery, regions_of(made), Reasons(made), Counter()
	parts = {"overview": _overview(made, regions), "disagree": _disagree(made, regions),
		"left_out": _left_out(made, regions, reasons, left), "kept": _kept(made, regions, reasons), "check": _check(made, regions)}
	rows = {part: put(d, part, columns, found) for part, (columns, found) in parts.items()}
	found = {**counted(made), "disagree": rows["disagree"], "left_out": {k: left[k] for k in WHY if left[k]},
		"left_out_only_receivers": left["only_receivers"], "kept": rows["kept"],
		"check": rows["check"]}
	note(networks.FOLDER[d], **found)
	return found


# --- the numbers ---

def counted(made):
	"""What a summary of the list says next to the rows, as plain JSON values."""
	from .official import vote
	result, feeds = made.result, made.feeds or {}
	per = defaultdict(lambda: {"units": 0, "lines": 0})
	for n in result.networks:
		per[report_pages.code_of(n.key)]["units"] += 1
		per[report_pages.code_of(n.key)]["lines"] += len(n.transponders)
	unconfirmed = Counter(r["feed"] for r in ((made.complete or ((), None, 0))[1] or {}).get("unconfirmed", ()))
	return {
		"units": len(result.networks), "lines": sum(len(n.transponders) for n in result.networks), "countries": dict(sorted(per.items())),
		"removed": len(made.removed), "remove_after_days": made.days,
		"sources": [{"name": name, "units": n, "lines": t} for name, n, t in made.per_source or ()],
		"feeds_vote": bool(feeds.get("on")), "feeds_note": feeds.get("note"),
		"feeds": [vote.numbers(p, feeds["on"]) for p in feeds.get("previews", ())],
		"complete": [{"source": f["source"], "country": f["country"], "state": f["state"], "read": f["date"], "units": len(f["regions"]),
			"left_out": unconfirmed[f["source"]]} for f in (made.complete or ((),))[0]],
		"corrections": len(result.corrections or ()), "listed_twice": result.duplicates,
	}
