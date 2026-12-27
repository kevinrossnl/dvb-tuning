"""A source that publishes only what is new: a page with one file per day or edition, and no file that has the whole state (FeedSource.journal:
the official journal of France, fr-jorf). Its parser starts from a plan in curated/ and applies what the files after it bring.

fetch() reads the page and then every file after the last one it read (a new file is read once), the oldest first and at most max_files per
run: a longer backlog goes on a week later. FeedSource.reduce makes a JSON list of what matters of a file, nothing else is kept. Two values in the
record of requests (feeds.REQUESTS, in the cache branch) carry on from run to run: "read_to", the stamp of the last file, and "kept", everything
the files brought so far. They change together after every file, so a file that fails is read again a week later, and nothing found is lost when the feed
is refused. The parser gets both as one JSON file.

The names must sort by time and have the same stamp in them that pattern finds.
"""
import json
import re

from .common import PAGE_LIMIT

CARRIED = ("read_to", "kept")
KEPT_LIMIT = 256 * 1024  # characters of "kept": a journal brings a few entries a year


def carried(entry):
	"""What the record of a source keeps when a new request is written."""
	return {k: v for k, v in (entry or {}).items() if k in CARRIED}


def fetch(s, fetcher, entry, out_print):
	"""Reads the new files of the source s into entry (its record of requests). -> the bytes for the parser."""
	page = fetcher.get(s.url, PAGE_LIMIT).decode("utf-8", "replace")
	names = {m.group(1): re.search(r'"([^"]+)"', m.group()).group(1) for m in re.finditer(s.pattern, page)}
	if not names:
		raise ValueError("no files on the page")
	entry.setdefault("read_to", s.journal)
	entry.setdefault("kept", [])
	if entry["read_to"] not in page and min(names) > entry["read_to"]:
		out_print(f"::warning::{s.name}: the files between {entry['read_to']} and {min(names)} are no longer on the page: "
			"what they had is not in the list")
	new, size = sorted(n for n in names if n > entry["read_to"]), 0
	for stamp in new[:s.max_files]:
		if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", names[stamp]):
			raise ValueError(f"unexpected file name {names[stamp][:100]!r}")
		data = fetcher.get(s.url + names[stamp], s.limit)
		found = json.loads(s.reduce(data))
		if len(json.dumps(entry["kept"] + found)) > KEPT_LIMIT:
			raise ValueError(f"more than {KEPT_LIMIT} characters kept: put them in the plan in curated/")
		entry["kept"], entry["read_to"] = entry["kept"] + found, stamp
		size += len(data)
		if found:
			out_print(f"{s.name}: {names[stamp]}: {len(found)} entries")
	out_print(f"{s.name}: {min(len(new), s.max_files)} new files, {size} bytes")
	if len(new) > s.max_files:
		out_print(f"{s.name}: {len(new) - s.max_files} files wait for the next run")
	return json.dumps(carried(entry), ensure_ascii=False).encode("utf-8")
