"""When the content of an official list last changed, for the "changed" of its feed (network_feed.py): {network key: day}.

A parser that finds the date of the document in it calls set_day(stats, text). The date must say when the list was
changed, not when it was printed: a register that writes a new file every day has no such date (pl-uke), and neither has the
time we read it. A source without one has no "changed", and its age is "not known" (dvbgen/list_ages.py).

days() works per region: a document with a new date and the same lines for a region keeps the day that region had.
"""
import re

from .common import ascii_text

MONTHS = {name: n for n, names in enumerate((
	"january januar janner jaanuar", "february februar veebruar", "march marz marts", "april aprill", "may mai", "june juni juuni", "july juli juuli",
	"august", "september", "october oktober oktoober", "november", "december dezember detsember"), 1) for name in names.split()}
ISO = re.compile(r"\d{4}-\d{2}(-\d{2})?")
WRITTEN = re.compile(r"(?:(\d{1,2})\.?\s*)?([a-z]+)\s+(\d{4})")


def day_of(text):
	"""'3 December 2026', '1.juuli 2025' -> '2026-12-03', '2025-07-01'; 'April 2019' -> '2019-04'; an ISO date stays. None for
	anything else."""
	text = ascii_text(text).strip().lower()
	if ISO.fullmatch(text):
		return text
	m = WRITTEN.fullmatch(text)
	if not m or m.group(2) not in MONTHS:
		return None
	return f"{m.group(3)}-{MONTHS[m.group(2)]:02d}" + (f"-{int(m.group(1)):02d}" if m.group(1) else "")


def set_day(stats, *texts):
	"""Keep the newest of the dates of a document (several files: one each) for the feed. One that is missing or not understood:
	nothing, as that one can be the newest."""
	found = [day_of(t) for t in texts if t]
	stats.day = max(found) if found and None not in found and len(found) == len(texts) else None


def _lines(lines):
	"""{network key: its lines as values}, without names, areas and IDs."""
	out = {}
	for line in lines:
		out.setdefault(line.network, set()).add(tuple(sorted(vars(line.transponder()).items())))
	return out


def days(lines, day, previous=None, today=None):
	"""{network key: day} for a new feed. lines: its normal lines; day: the date of the document or None; previous: (header,
	lines) of the feed of before. A day after today is a mistake in the document."""
	if day and today and day > today:
		day = None
	header, before = previous or ({}, ())
	known, before = header.get("changed") or {}, _lines(before)
	read = (header.get("source_fetched") or header.get("generated") or "")[:10]
	out = {}
	for network, now in sorted(_lines(lines).items()):
		found = day
		if network in before and before[network] == now:
			# the same as when it was read before: a document of after that did not change it
			found = known.get(network) or (day if day and day <= read else None)
		if found:
			out[network] = found
	return out
