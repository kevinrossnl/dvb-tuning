"""How old the lists of the sources are: the day the content of a provider, region or list last changed at its source.

Never the day it was read. A day comes from one of these, and without one it is "not known":

	the open lists     list-dates.json of the cache branch: per list a checksum of its content and the day that content came,
	                   from the history of their repositories (scripts/results/list_dates.py, once a week). A list with another
	                   content now changed after that: its day is not known until the next time.
	official sources   the "changed" of their feed: the date the document itself has (dvbgen/official/dated.py)

	satellites         "source_changed" of the lines of a feed, the day the source gives itself. It can also be a change of a
	                   channel. The "updated" of a line is no such day: a line that is kept from an older feed has there
	                   the day it was last read.

Content is the values of the lines, not the name of the list, the order or the layout of the file. So a day only changes
when the content does, and a run without new content writes the same text.

Cable, terrestrial and ATSC: receiver scans are left out here without a word, also where they are the only source of a
region and where they confirm an old list. Neither the day nor the mark "old" says that somebody measures there.
"""
import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, fields

from .countries import NO_COUNTRY
from .dataset import read_file
from .markdown_text import escape
from .networks import is_scan_list

FORMAT = 1
OLD_YEARS = 3
NOT_KNOWN = "not known"
CALCULATED_TEXT = "worked out"
CALCULATED = ("scan-lists", "channel-plan")  # made by this project from the channels of a band: no source has them
HELP = "docs/data/list-ages.md#help-with-an-old-list"
DAY = re.compile(r"\d{4}-\d{2}(-\d{2})?")  # a document can have only a month


@dataclass(frozen=True, order=True)
class Day:
	date: str  # "2018-03-10", or "2019-04" when the source only names the month
	or_earlier: bool = False  # the history of the source starts there, or can not be read before it

	def __str__(self):
		return self.date + (" or earlier" if self.or_earlier else "")

	def as_json(self):
		return {"date": self.date, **({"or_earlier": True} if self.or_earlier else {})}


def content(transponders):
	"""A checksum of the lines of a list: their values, in any order, each once. A value at its default is left out, so a new
	field of the model changes nothing."""
	lines = {json.dumps({f.name: getattr(t, f.name) for f in fields(t) if getattr(t, f.name) != f.default}, sort_keys=True)
		for t in transponders}
	return hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()[:16]


def per_list(observations):
	"""{(source, network key): [transponder]} of what the sources give."""
	out = defaultdict(list)
	for o in observations:
		out[(o.source, o.network)].append(o.transponder)
	return out


def read(path):
	"""{source: {kind of list: {network key: (content, Day)}}} of the recorded days; ValueError when it is no such file."""
	data = json.loads(read_file(path).decode("utf-8"))
	try:
		if data["format"] != FORMAT:
			raise ValueError(f"format {data['format']!r}, not {FORMAT}")
		out = {}
		for source, about in data["sources"].items():
			out[source] = {}
			for kind, lists in about["lists"].items():
				out[source][kind] = {e["key"]: (e["content"], _day(e["date"], e.get("or_earlier", False))) for e in lists}
		return out
	except (KeyError, TypeError, AttributeError) as e:
		raise ValueError(f"{path}: not a list of days ({type(e).__name__}: {e})") from None


def _day(text, or_earlier=False):
	if not isinstance(text, str) or not DAY.fullmatch(text):
		raise ValueError(f"not a day: {text!r}")
	return Day(text, bool(or_earlier))


@dataclass
class Ages:
	"""The days of one kind of list in a run."""
	days: dict  # (source, network key) -> Day
	outdated: set  # (source, network key): the recorded day is of another content
	per_network: dict = None  # published network key -> {source: Day or None}, after of_result()

	def of_result(self, result, networks, regrouped=None):
		"""Fill per_network: which sources the lines of every published network come from, and the day of each. A list made of
		sites (dvbgen/regions.py) has per source the newest day of its sites."""
		by_site = defaultdict(set)
		for c in result.clusters:
			if c.included:
				by_site[c.position] |= {s for s in c.sources if not _is_receiver(s, result.config)}
		self.per_network = {}
		for n in networks:
			members = regrouped.members[n.key] if regrouped is not None and n.key in regrouped.generated else [n.key]
			found = {}
			for site in members:
				for s in by_site.get(site, ()):
					found.setdefault(s, set()).add(self.days.get((s, site)))
			# one site without a day: it can be the newest, so the day of the source is not known
			self.per_network[n.key] = {s: None if None in d else max(d) for s, d in sorted(found.items())}
		return self

	def known(self, key):
		"""{source: Day} of a published network, only the sources with a day."""
		return {s: d for s, d in (self.per_network or {}).get(key, {}).items() if d is not None}


def _is_receiver(source, config):
	return "/" in source or bool(config is not None and config.groups.get(source))


def of_networks(observations, feeds, folder, recorded=None):
	"""The Ages of a kind of list (folder: "cables", ...). observations: of every source, as read; feeds: [(path, header,
	lines)] of the official sources; recorded: read()."""
	days, outdated = {}, set()
	for (source, key), transponders in per_list(observations).items():
		entry = (recorded or {}).get(source, {}).get(folder, {}).get(key)
		if entry is None:
			continue
		if entry[0] == content(transponders):
			days[(source, key)] = entry[1]
		else:
			outdated.add((source, key))
	for _, header, _ in feeds or ():
		for key, day in (header.get("changed") or {}).items():
			days[(header["source"], key)] = _day(day)
	return Ages(days, outdated)


# --- as text ---

def limit(today):
	"""The day before which a list is old."""
	try:
		return today.replace(year=today.year - OLD_YEARS).isoformat()
	except ValueError:  # 29 February
		return today.replace(year=today.year - OLD_YEARS, day=28).isoformat()


def is_old(key, days, today):
	"""days: {source: Day or None} of the network key. Whether every source of it is known to be older than OLD_YEARS: a source
	without a day, and a list that is worked out, may be newer. Never a list of every channel or one without a country: nobody can
	check those on the spot."""
	if is_scan_list(key) or key.startswith(NO_COUNTRY + "-"):
		return False
	return bool(days) and all(d is not None and (d.date + "-31")[:10] < limit(today) for d in days.values())


def text(days):
	""""2023-05-12 (oe-alliance); 2009-06-05 (dtv-scan-tables)": the newest first, the sources without a day not named."""
	by_day = defaultdict(list)
	for source, d in days.items():
		if d is not None:
			by_day[d].append(source)
	if by_day:
		return "; ".join(f"{d} ({', '.join(sorted(by_day[d]))})" for d in sorted(by_day, reverse=True))
	return CALCULATED_TEXT if days and set(days) <= set(CALCULATED) else NOT_KNOWN


def last_changed(changed):
	"""The newest exact day of the "changed" of a list in the provenance: "2026-12-17", or "2026-11" when that source only names a
	month. None when no source has an exact day, or when "2016-10-31 or earlier" is the newest."""
	newest_one = max(changed.values(), key=lambda d: d["date"], default=None)
	return newest_one["date"] if newest_one and not newest_one.get("or_earlier") else None


def cell(key, days, today):
	"""The column "Last changed" of a report page, as Markdown."""
	from . import run_info
	return escape(text(days)) + (f"; **old**, [can you check it?]({run_info.repository()}/blob/main/{HELP})" if is_old(key, days, today) else "")


def newest(days):
	"""The year of the newest day of a network, else what text() says instead."""
	known = [d for d in days.values() if d is not None]
	return max(known).date[:4] if known else text(days)


def markdown(ages, networks, title, units, today):
	"""The part of the page of a kind of list: how many lists per year of their last change."""
	found = {n.key: (ages.per_network or {}).get(n.key, {}) for n in networks}
	years = Counter(newest(d) for d in found.values())
	order = sorted((y for y in years if y[:1].isdigit()), reverse=True) + [t for t in (CALCULATED_TEXT, NOT_KNOWN) if t in years]
	old = sum(is_old(key, d, today) for key, d in found.items())
	lines = [f"### {title}: age of the lists", "",
		f"The year in which the content of the {units} last changed at the newest of their sources that has a date. It is never the day we read it. "
		f"\"{NOT_KNOWN.capitalize()}\": no source says when, or it changed after the dates were last looked up. "
		f"\"{CALCULATED_TEXT.capitalize()}\": a list of every channel, made by this project.", "",
		f"| Last changed | {units.capitalize()} |", "|---|---:|", *(f"| {y} | {years[y]} |" for y in order), "",
		f"Old {units}: {old}, marked on the page of their country. Every source we name for them is more than {OLD_YEARS} years without a change. "
		"Lists of every channel do not count."]
	outdated = sorted(f"{key} ({source})" for source, key in ages.outdated)
	if outdated:
		lines += ["", f"Changed after the dates were last looked up (once a week): {len(outdated)}: " + escape(", ".join(outdated[:10]))
			+ (f" and {len(outdated) - 10} more" if len(outdated) > 10 else "") + "."]
	return lines + [""]


# --- satellites ---

def of_satellites(clusters, config=None):
	"""{position: {source: the newest Day of its lines there}} of the lines in the list. A source with a line without a day is not
	in it: that line can be the newest."""
	found = defaultdict(set)
	for c in clusters:
		if c.included:
			for o in c.observations:
				if not _is_receiver(o.source, config):
					found[(c.position, o.source)].add(o.source_changed)
	out = defaultdict(dict)
	for (position, source), days in sorted(found.items()):
		if None not in days:
			out[position][source] = Day(max(days))
	return dict(out)
