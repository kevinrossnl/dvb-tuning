"""The cable and terrestrial feeds from official sources: the two steps of the workflow cables-terrestrial-sources.yml
(scripts/cables-terrestrial/sources.py fetch / export) and the reading of the result (unpack, read_folder).

fetch(out): downloads every source of registry.WORKFLOW (not those the maintainers deliver) into out/<name>.<kind> (a source of several files: every file
into out/<name>/, all or none) (fetch.Fetcher: robots.txt, Crawl-delay, limits, User-Agent) and writes out/index.json:
per source the URL, the time it was read, size and SHA-256, or the error (written again after every source, so a run that is
stopped keeps what it has). A source that fails is no error of the run: its previous feed is kept by the export.

export(raw, out_dir, previous): parses every downloaded source (registry.WORKFLOW) into a feed (network_feed.py) and checks it against the
previous feed of the same source (previous: the zip of the last run, from the cache branch) with guard.py. Written
into out_dir: cables/<name>.json and terrestrial/<name>.json (the new feed, or the previous one when there is no new one
or the new one is refused), index.json (per feed what happened), refused.txt (feeds refused by the guard or not
understood: the run fails at its end) and alerts.txt (a warning: sources that could not be fetched, and new feeds of which the
parser did not understand some rows), and the zip
ZIP_NAME with index.json and the feeds, for the cache branch.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import zipfile
from datetime import datetime, timedelta, timezone

from .. import checks, download
from ..status import LISTS

from . import channelplan, dated, guard, journal, registry, stationlists
from . import fetch as fetching
from . import network_feed as feed
from .common import ATSC, CABLE, NOT_UNDERSTOOD, PAGE_LIMIT, TERRESTRIAL, Stats, left_out
from .guard import log_text

ZIP_NAME = "cables-terrestrial-feeds.zip"
ZIP_LIMIT = 64 * 1024 * 1024  # one feed, unpacked
ZIP_ENTRIES = 200
# Seconds. One slow server or one broken file may not cost the others their week: a request counts for the week as soon as
# it is made (REQUESTS), so a run that is cut off can not ask them again.
SOURCE_TIME = 10 * 60  # the download of one source (us-fcc: 55 requests, 5 s apart)
RUN_TIME = 30 * 60  # no new source is asked after this; with SOURCE_TIME below the limit of the step in the workflow
PARSE_TIME = 3 * 60  # reading the file of one source


def now_text(now=None):
	return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# Every source is asked at most once a week. Half a day less than 7 days, because the
# weekly run does not start at exactly the same time every week and would else skip a week. A source with its own
# FeedSource.min_interval keeps exactly that (at-rtr: 7 days, strict).
WEEKLY = timedelta(days=6, hours=12)
REQUESTS = "requests.json"  # in the fetch folder; the workflow keeps it in the cache branch (cables-terrestrial/)
REQUESTS_LIMIT = 1024 * 1024


def time_of(text):
	"""'2026-12-20T03:21:33Z' -> an aware datetime; ValueError for anything else."""
	if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", text):
		raise ValueError(f"not a time: {str(text)[:40]!r}")
	return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def read_requests(path):
	"""{source name: entry} of the record of requests (REQUESTS of an earlier run, from the cache branch); {} when
	path is None or the file does not exist. ValueError when it exists but can not be read."""
	if not path or not os.path.exists(path):
		return {}
	try:
		with open(path, "rb") as f:  # NOSONAR - folder given by the workflow step, not by the feed
			data = f.read(REQUESTS_LIMIT + 1)
		if len(data) > REQUESTS_LIMIT:
			raise ValueError("too large")
		doc = json.loads(data.decode("utf-8"))
		sources = doc["sources"]
		if not isinstance(sources, dict):
			raise ValueError("no sources")
		for entry in sources.values():
			time_of(entry["last_request"])
		return sources
	except (OSError, UnicodeDecodeError, ValueError, KeyError, TypeError, AttributeError) as e:
		raise ValueError(f"{os.path.basename(path)}: {type(e).__name__}: {e}"[:200]) from None


def read_last_feed_time(s, previous):
	"""The newest time the feed of s in the zip of the last run was read (its entry in index.json, or source_fetched
	in the feed's header, which a kept feed carries on): the record before REQUESTS existed. None when the zip does
	not exist or has no time for s; ValueError when it exists but can not be read."""
	if not previous or not os.path.exists(previous):
		return None
	times = []
	try:
		with zipfile.ZipFile(previous) as z:
			names = set(z.namelist())
			if "index.json" in names:
				entry = json.loads(download.zip_member(z, "index.json", ZIP_LIMIT).decode("utf-8")).get("feeds", {}).get(s.feed) or {}
				if entry.get("fetched"):
					times.append(time_of(entry["fetched"]))
			if s.feed in names:
				header = feed.loads(download.zip_member(z, s.feed, ZIP_LIMIT).decode("utf-8"))[0]
				if header.get("source_fetched"):
					times.append(time_of(header["source_fetched"]))
	except (OSError, ValueError, KeyError, TypeError, AttributeError, UnicodeDecodeError, zipfile.BadZipFile) as e:
		raise ValueError(f"{os.path.basename(previous)}: {type(e).__name__}: {e}"[:200]) from None
	return max(times) if times else None


def _write_json(path, doc, **how):
	"""Whole or not at all: a run that is stopped while it writes leaves the file of before."""
	with open(path + ".new", "w", encoding="utf-8") as f:  # NOSONAR - folder given by the workflow step, not by the feed
		json.dump(doc, f, indent="\t", ensure_ascii=False, **how)
	os.replace(path + ".new", path)  # NOSONAR - folder given by the workflow step, not by the feed


def write_requests(out, record):
	_write_json(os.path.join(out, REQUESTS), {"about": "the last request per source and the mark of its parser then "
		"(dvbgen/official/feeds.py fetch: at most one request a week per source): written before and after every request, "
		"failed ones too", "sources": record}, sort_keys=True)


def short(moment):
	return moment.strftime("%Y-%m-%d %H:%M UTC")


FEED_BLOCK = re.compile(r"^FEED\w* = FeedSource\(.*?\)\n(?=\S|\Z)", re.M | re.S)


def parser_mark(s):
	"""SHA-256 of what decides which lines come out of the source: the code of its parser module (without comment lines,
	empty lines and the FEED block, so a change of the terms or of "complete" is no change of the parser) and
	where it is read. The log names a source whose mark is another one than at its last request (fetch)."""
	with open(sys.modules[s.parse.__module__].__file__, encoding="utf-8") as f:
		code = FEED_BLOCK.sub("", f.read().replace("\r\n", "\n"))
	lines = [line.rstrip() for line in code.split("\n") if line.strip() and not line.strip().startswith("#")]
	where = [s.url, s.kind, s.pattern, s.multi, [list(f) for f in s.files], s.max_files, s.robots]
	if s.linked:
		where.append([list(page) for page in s.linked])
	return hashlib.sha256((json.dumps(where) + "\n" + "\n".join(lines)).encode("utf-8")).hexdigest()


def fetch(out, fetcher=None, only=None, out_print=print, now=None, requests=None, previous=None):
	"""-> the index (also written to out/index.json). A source with FeedSource.robots False gets one request without
	robots.txt ("robots" in the index).

	A source is asked only when its last request, failed ones included, is at least WEEKLY ago, whatever started the
	run (a push starts many). Earlier only: a source that was never asked, and the ones a person names (only: these and
	no others). A changed parser (parser_mark) waits for the week of its source like any other: until then the last
	feed, made with the parser of before, stays and is read as always. A source with its own FeedSource.min_interval (at-rtr: 7 days) is never asked earlier than that, also not by name.
	The last request is the newest of the record requests (the REQUESTS file of the last run, from the cache branch) and
	the time the feed in previous (the zip of the last run) was read. No record at all (no file, no feed: the first
	run): asked. A record that exists but can not be read: nobody is asked, rather than too often. No record given
	(requests None: a call by hand): a source with a min_interval is not asked, the others are. out/REQUESTS is written
	before and after every request and at the end (it carries the record on); not written when the record can not be
	read, so the broken record stays in the cache branch until a person looks at it.

	A source with a key (FeedSource.key) that is not set is not asked: it waits, and its week is not used up.

	One source gets at most SOURCE_TIME; after RUN_TIME no other one is asked (its week is not used up)."""
	started = time.monotonic()
	fetcher = fetcher or fetching.Fetcher(out=out_print)
	os.makedirs(out, exist_ok=True)  # NOSONAR - folder given by the workflow step, not by the feed
	index = {"created": now_text(now), "agent": fetching.AGENT, "sources": {}}
	try:
		record = read_requests(requests)
		record_error = None
	except ValueError as e:
		record, record_error = None, str(e)

	def note(s, entry):
		index["sources"][s.name] = entry
		_write_json(os.path.join(out, "index.json"), index)
	for s in registry.WORKFLOW:
		entry = {"url": s.url}
		if only and s.name not in only:
			entry["skipped"] = "not asked: not named for this run"
			note(s, entry)
			continue
		if s.key and not key_of(s):
			entry["skipped"] = f"not asked: it waits for its key (the secret {s.key} is not set)"
			out_print(f"{s.name}: {entry['skipped']}")
			note(s, entry)
			continue
		moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
		why = _too_soon(s, record, record_error, requests, previous, moment, bool(only))
		if why:
			entry["skipped"] = why
			warn = "::warning::" if "can not be read" in why or "no record" in why else ""
			out_print(f"{warn}{s.name}: {log_text(why)}")
			note(s, entry)
			continue
		if time.monotonic() - started > RUN_TIME:
			entry["skipped"] = f"not asked: no time left in this run ({RUN_TIME // 60} minutes); the next run asks it"
			out_print(f"::warning::{s.name}: {entry['skipped']}")
			note(s, entry)
			continue
		record[s.name] = {"last_request": now_text(moment), "result": "asked, no answer recorded", "parser": parser_mark(s), **journal.carried(record.get(s.name))}
		write_requests(out, record)
		try:
			with fetching.time_limit(SOURCE_TIME, "the download"):
				if s.journal:
					data = journal.fetch(s, fetcher, record[s.name], out_print)
					_store(s, out, entry, data, out_print)
				else:
					(_fetch_multi if s.multi else _fetch_one)(s, fetcher, out, entry, out_print)
		except (fetching.Refused, fetching.NotAllowed) as e:
			entry["error"] = str(e)
			out_print(f"::warning::{s.name}: not fetched: {log_text(e)}")
		except Exception as e:  # noqa: BLE001 - any other failure: reported, the previous feed stays
			code = getattr(e, "code", None)
			entry["error"] = f"HTTP {code}" if code else f"{type(e).__name__}: {e}"[:200]
			out_print(f"::warning::{s.name}: not fetched: {log_text(entry['error'])}")
		finally:
			result = f"error: {entry['error']}" if "error" in entry else f"ok, {entry.get('bytes')} bytes"
			record[s.name]["result"] = result[:200]
			write_requests(out, record)
		note(s, entry)
	if record is not None:
		write_requests(out, record)  # with the times of the sources that were not asked
	return index


def _too_soon(s, record, record_error, requests, previous, moment, named):
	"""Why s is not asked now (see fetch), or None. named: a person asked for this source. Carries the last known request
	and the mark of the parser into record (so the next run has them even when the time was only known from the zip)."""
	interval = s.min_interval or WEEKLY
	rule = f"at most one request in {interval.days} days" if s.min_interval else "at most one request a week"
	if record_error:
		return f"not asked: the record of earlier requests can not be read ({record_error}); rather not asked than too often ({rule})"
	if requests is None:
		return "not asked: no record of earlier requests given (--requests); rather not asked than too often" \
			if s.min_interval else None
	try:
		from_zip = read_last_feed_time(s, previous)
	except ValueError as e:
		return (f"not asked: the previous feeds, which tell when the source was last read, can not be read ({e}); "
			f"rather not asked than too often ({rule})")
	known = [time_of(record[s.name]["last_request"])] if s.name in record else []
	if from_zip:
		known.append(from_zip)
	if not known:
		return None  # never asked before
	last = max(known)
	if s.name not in record or time_of(record[s.name]["last_request"]) < last:
		record[s.name] = dict(record.get(s.name, {}), last_request=now_text(last), result="the time the feed of the last run was read")
	mark = parser_mark(s)
	changed = record[s.name].setdefault("parser", mark) != mark
	if moment - last >= interval:
		return None
	if not s.min_interval and named:
		return None
	waits = "; its parser changed since then: used from the next request on" if changed else ""
	return f"not asked: last request {short(last)}, {rule}; next from {short(last + interval)}{waits}"


def key_of(s):
	"""The key of a source that wants one, from the environment; "" without it."""
	return os.environ.get(s.key, "").strip()


def _fetch_one(s, fetcher, out, entry, out_print):
	"""A source of one file: s.url, or the link on that page."""
	if s.key:
		key = key_of(s)
		data = fetcher.get(s.url, s.limit, body=s.request(key))
		if key.encode("utf-8") in data:  # the file must never hold it
			raise ValueError("the answer repeats the key: not kept")
		_store(s, out, entry, data, out_print)
		return
	if s.pattern:
		entry["url"] = s.file_url(fetcher.get(s.url, PAGE_LIMIT).decode("utf-8", "replace"))
	if s.robots:
		data = fetcher.get(entry["url"], s.limit)
	else:
		data = fetcher.get(entry["url"], s.limit, robots=False)
		entry["robots"] = "not read (an interface for automated queries)"
	_store(s, out, entry, data, out_print)


def _store(s, out, entry, data, out_print):
	"""Writes the file of a source of one file and notes it in entry."""
	with open(os.path.join(out, s.raw), "wb") as f:  # NOSONAR - s.raw is a name of the source registry
		f.write(data)
	entry.update({"fetched": now_text(), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
	out_print(f"{s.name}: {len(data)} bytes")


def _fetch_multi(s, fetcher, out, entry, out_print):
	"""A source of several files (every link of the page that matches, and one of every page of s.linked): all of them (but
	for s.may_miss) into out/<name>/, or none (an exception: a part of the files would look like a collapse to the guard)."""
	page = fetcher.get(s.url, PAGE_LIMIT).decode("utf-8", "replace") if s.pattern else None
	got = {}
	entries = s.file_entries(page)
	for other, pattern, prefix in s.linked:
		entries.append(s.linked_entry(other, pattern, prefix, fetcher.get(other, PAGE_LIMIT).decode("utf-8", "replace")))
	for base, url in entries:
		if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", base) or base.startswith(".") or base in got:
			raise ValueError(f"unexpected file name {base[:100]!r}")
		try:
			body = fetcher.get(url, s.limit)
		except urllib.error.HTTPError as e:
			if base not in s.may_miss or e.code != 404:
				raise
			out_print(f"{s.name}: {base} left out: {log_text(e)[:200]}")
			continue
		try:
			got[base] = s.reduce(body) if s.reduce else body
		except ValueError as e:  # only an answer without a station; an answer that was cut off stops the source above
			if base not in s.may_miss:
				raise
			out_print(f"{s.name}: {base} left out: {log_text(e)[:200]}")
	folder = os.path.join(out, s.raw)
	os.makedirs(folder, exist_ok=True)  # NOSONAR - folder given by the workflow step, not by the feed
	for base, data in got.items():
		with open(os.path.join(folder, base), "wb") as f:  # NOSONAR - file name checked against [A-Za-z0-9._-] above
			f.write(data)
	entry.update({"url": s.url, "fetched": now_text(), "bytes": sum(len(d) for d in got.values()),
		"files": {b: {"bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for b, d in sorted(got.items())}})
	out_print(f"{s.name}: {len(got)} files, {entry['bytes']} bytes")


def read_zip(path, out=print, unreadable=None):
	"""{feed path ("cables/<name>.json"): (header, [Line])} of a zip of an earlier run (nothing in it is trusted: only
	the names of registry.WORKFLOW_FEEDS, a size limit per entry, the strict reader of network_feed.py). Every line,
	also those that are not normal (dvbgen/status.py): what is written again must not lose them. unreadable: a list that
	gets why the zip or a feed in it can not be read; without it that is only a warning (the comparison of a new feed)."""
	unreadable = [] if unreadable is None else unreadable
	found = {}
	if not path or not os.path.exists(path):
		return found
	try:
		with zipfile.ZipFile(path) as z:
			if len(z.infolist()) > ZIP_ENTRIES:
				raise ValueError(f"more than {ZIP_ENTRIES} entries")
			for name in z.namelist():
				if name not in registry.WORKFLOW_FEEDS:
					continue
				try:
					found[name] = feed.loads(download.zip_member(z, name, ZIP_LIMIT).decode("utf-8"), statuses=None)
				except (ValueError, UnicodeDecodeError) as e:
					unreadable.append(f"{name}: {log_text(e)[:200]}")
					out(f"::warning::previous {name}: not readable ({log_text(e)[:200]}), compared with nothing")
	except (OSError, ValueError, zipfile.BadZipFile) as e:
		unreadable.append(f"{os.path.basename(path)}: {log_text(e)[:200]}")
		out(f"::warning::the previous feeds ({os.path.basename(path)}) can not be read: {log_text(e)[:200]}")
	return found


def unpack(path, folder, out=print, maintainers=None):
	"""One folder with every cable and terrestrial feed, for the report and the vote: the feeds of the workflow's zip
	(read_zip: only what the reader takes) and, with maintainers (inputs/feeds/ of this repository), the feeds the
	maintainers deliver there (read_maintainers), into folder/cables/ and folder/terrestrial/, written again by
	network_feed.dumps (so nothing else of the zip or the folder reaches it). path may be None (no zip yet).
	ValueError for a zip or a feed in it that can not be read: the lists would go on without that source, and lose its
	lines some days later. -> the number of feeds."""
	unreadable = []
	feeds = read_zip(path, lambda text: None, unreadable) if path else {}
	if unreadable:
		raise ValueError(f"{len(unreadable)} feeds of the official sources can not be read: " + "; ".join(unreadable))
	feeds.update(read_maintainers(maintainers, out))
	for name, (header, lines) in sorted(feeds.items()):
		target = os.path.join(folder, name)
		os.makedirs(os.path.dirname(target), exist_ok=True)  # NOSONAR - folder given by the workflow step, not by the feed
		_write_header(target, header, lines)
	return len(feeds)


def read_maintainers(folder, out=print):
	"""{feed path: (header, [Line])} of the feeds the maintainers deliver (registry.MAINTAINERS) in folder
	(inputs/feeds/): only these names, plain files, the strict reader, the delivery and source name of the registry.
	A feed that is not there yet is no error."""
	found = {}
	if not folder:
		return found
	for s in registry.MAINTAINERS:
		path = os.path.join(folder, s.feed)
		if not os.path.exists(path):
			continue
		if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > ZIP_LIMIT:
			out(f"::warning::{s.feed} of the maintainers: not a plain file of at most {ZIP_LIMIT} bytes, left out")
			continue
		try:
			header, lines = feed.read(path, statuses=None)
		except (OSError, ValueError, UnicodeDecodeError) as e:
			out(f"::warning::{s.feed} of the maintainers: not readable ({log_text(e)[:200]}), left out")
			continue
		if header.get("delivery") != s.delivery or header.get("source") != s.name:
			out(f"::warning::{s.feed} of the maintainers: source {header.get('source')!r} / delivery "
				f"{header.get('delivery')!r}, not {s.name} / {s.delivery}: left out")
			continue
		wrong = stationlists.of(s.country).problems(lines) if s.delivery == ATSC else []
		if wrong:
			out(f"::warning::{s.feed} of the maintainers: {log_text('; '.join(wrong[:3]))}: left out")
			continue
		found[s.feed] = (header, lines)
	return found


def _write_header(target, header, lines):
	feed.write(target, lines, header.get("source"), header["delivery"], header.get("generated"),
		source_fetched=header.get("source_fetched"), weight_hint=header.get("weight_hint", 1.0),
		attribution=header.get("attribution"), terms=header.get("terms"), changed=header.get("changed"))


def normal(lines):
	"""The lines the lists are made from (dvbgen/status.py)."""
	return [line for line in lines if not line.status]


def read_folder(folder, delivery=None, out=print, statuses=LISTS):
	"""[(feed path, header, [Line])] of the feeds of a folder (unpack: the workflow's and the maintainers'), the order
	of registry.SOURCES; a feed of a source that is no longer in the registry is not read (a source that asked to
	stop). Only the normal lines, unless statuses asks for more (dvbgen/status.py)."""
	found = []
	for s in registry.SOURCES:
		path = os.path.join(folder or "", s.feed)
		if not folder or (delivery and s.delivery != delivery) or not os.path.exists(path):
			continue
		try:
			header, lines = feed.read(path, statuses=statuses)
		except (OSError, ValueError) as e:
			out(f"{s.feed}: not readable ({log_text(e)[:200]})")
			continue
		if header.get("delivery") != s.delivery:
			out(f"{s.feed}: delivery {header.get('delivery')!r}, not {s.delivery}")
			continue
		found.append((s.feed, header, lines))
	return found


def parse_source(s, raw):
	"""-> ([Line], stats) of the downloaded file of a source; ValueError when it is not understood: no lines, a line for
	the lists that does not fit the channel plan of its country (channelplan.problems) or a value the feed can not hold.
	A cable line outside the band of checks.FREQUENCY_LIMITS is left out, whatever limits the parser has. stats.rest: the
	lines that are not for the lists (common.left_out), each one the feed can hold and none that is among the lines."""
	stats = Stats()
	if s.multi:
		folder = os.path.join(raw, s.raw)
		content = {n: os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith("." + s.kind)}
	else:
		with open(os.path.join(raw, s.raw), "rb") as f:  # NOSONAR - s.raw is a name of the source registry
			data = f.read()
		content = fetching.pdf_text(data) if s.kind == "pdf" else data
	lines = s.parse(content, stats)
	if s.delivery == TERRESTRIAL:
		wrong = channelplan.problems(lines, s.country)
		if wrong:
			raise ValueError(f"{len(wrong)} lines do not fit the TV channel plan of the country: {'; '.join(wrong[:3])}")
	elif s.delivery == ATSC:
		wrong = stationlists.of(s.country).problems(lines)
		if wrong:
			raise ValueError("; ".join(wrong[:3]))
	elif s.delivery == CABLE:
		outside = [x for x in lines if not checks.in_band(CABLE, x.frequency)]
		lines = [x for x in lines if checks.in_band(CABLE, x.frequency)]
		for line in outside:
			left_out(stats, f"lines left out: outside {checks.limits_text(CABLE)}", "implausible", line, "outside the cable band")
	if not lines:
		raise ValueError("no lines for the lists")
	kept = feed.unique(lines)
	feed.loads(feed.dumps(kept, s.name, s.delivery, "2026-01-01"), statuses=None)  # what export writes: it must not fail there
	if len(kept) < len(lines):
		stats["lines written once: the same channel of several sites of one region"] += len(lines) - len(kept)
	stats.rest = rest_of(s, kept, stats)
	return kept, stats


def rest_of(s, kept, stats):
	"""The lines of stats.rest the feed can hold: a line the reader would refuse is only counted (it must not cost the
	feed), and one with the network and values of a normal line says nothing new. Also for a maintainers' source (s: its
	FeedSource), whose feed is written elsewhere."""
	have = {(line.network, json.dumps(line.values, sort_keys=True)) for line in kept}
	out = []
	for line in feed.unique(stats.rest):
		if (line.network, json.dumps(line.values, sort_keys=True)) in have:
			continue
		try:
			feed.loads(feed.dumps([line], s.name, s.delivery, "2026-01-01"), statuses=None)
		except (feed.FeedError, TypeError):
			stats["lines left out that the feed can not hold"] += 1
			continue
		out.append(line)
	return out[:max(0, feed.MAX_LINES - len(kept))]


def export(raw, out_dir, previous=None, baseline=None, force=False, generated=None, out=print, now=None):
	"""-> {feed file name: state} (see the module text)."""
	os.makedirs(out_dir, exist_ok=True)  # NOSONAR - folder given by the workflow step, not by the feed
	try:
		with open(os.path.join(raw, "index.json"), encoding="utf-8") as f:  # NOSONAR - folder given by the workflow step, not by the feed
			fetched = json.load(f).get("sources", {})
	except (OSError, ValueError):
		fetched = {}
	old = read_zip(previous, out)
	base = guard.read_baseline(baseline)
	generated = generated or now_text(now)[:10]
	index = {"created": now_text(now), "feeds": {}}
	refused, alerts, states = [], [], {}
	for s in registry.WORKFLOW:
		name = s.feed
		target = os.path.join(out_dir, name)
		os.makedirs(os.path.dirname(target), exist_ok=True)  # NOSONAR - folder given by the workflow step, not by the feed
		info = fetched.get(s.name, {})
		entry = {"source": s.name, "country": s.country, "delivery": s.delivery, "url": info.get("url", s.url)}
		previous_lines = normal(old[name][1]) if name in old else None
		reason = None
		lines, not_understood = None, 0
		if info.get("skipped") and not info.get("error"):
			why = info["skipped"] if info["skipped"].startswith("not asked") else f"not asked in this run ({info['skipped']})"
			entry["note"] = f"{why}; the last feed stays"
		elif info.get("error") or not os.path.exists(os.path.join(raw, s.raw)):
			why = info.get("error") or "not downloaded"
			alerts.append(f"{name}: source not fetched ({why})")
			entry["note"] = f"not fetched: {why}"
		else:
			try:
				with fetching.time_limit(PARSE_TIME, "reading the file"):
					lines, stats = parse_source(s, raw)
				for k, v in sorted(stats.items()):
					out(f"{name}: {v} {log_text(k)}")
				entry["counts"] = dict(sorted(stats.items()))
				not_understood = stats[NOT_UNDERSTOOD]
			except Exception as e:  # noqa: BLE001 - any failure of one parser leaves only its own feed out
				reason = f"not understood: {e}" if isinstance(e, (ValueError, KeyError, TypeError, OSError)) \
					else f"not understood: {type(e).__name__}: {e}"
		if lines is not None:
			reason = guard.check(name, lines, previous_lines, base.get(name), force, out, not_understood, s.complete) or None
		if lines is not None and not reason:
			feed.write(target, lines + stats.rest, s.name, s.delivery, generated, source_fetched=info.get("fetched"),
				weight_hint=s.weight, attribution=s.attribution, terms=s.terms,
				changed=dated.days(lines, stats.day, (old[name][0], previous_lines) if name in old else None, generated))
			c = feed.counts(lines)
			if stats.rest:
				entry["left_out"] = len(stats.rest)
			entry.update({"state": "new", **c, "fetched": info.get("fetched"), "sha256": info.get("sha256")})
			if info.get("files"):
				entry["files"] = info["files"]
			out(f"{name}: {c['transponders']} transponders in {c['networks']} networks")
			if not_understood:
				entry["note"] = f"{not_understood} rows not understood"
				alerts.append(f"{name}: {entry['note']} (has the layout of the list changed?)")
		else:
			if reason:
				refused.append(f"{name}: {reason}")
				out(f"::error::{name} not taken: {log_text(reason)}")
				entry["note"] = f"refused: {reason}"
			if name in old:
				header, prev = old[name]
				feed.write(target, prev, header.get("source", s.name), s.delivery, header.get("generated", generated),
					source_fetched=header.get("source_fetched"), weight_hint=header.get("weight_hint", s.weight),
					attribution=header.get("attribution"), terms=header.get("terms"), changed=header.get("changed"))
				entry.update({"state": "kept", **feed.counts(normal(prev))})
				out(f"{name}: the previous feed stays ({len(normal(prev))} transponders)")
			else:
				entry["state"] = "none"
		states[name] = entry["state"]
		index["feeds"][name] = entry
	with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8") as f:  # NOSONAR - folder given by the workflow step, not by the feed
		json.dump(index, f, indent="\t", ensure_ascii=False)
	for fname, items in (("refused.txt", refused), ("alerts.txt", alerts)):
		if items:
			with open(os.path.join(out_dir, fname), "a", encoding="utf-8") as f:  # NOSONAR - a fixed name of this module
				f.write("".join(log_text(x) + "\n" for x in items))
	write_zip(os.path.join(out_dir, ZIP_NAME), out_dir)
	return states


def write_zip(path, out_dir):
	"""index.json and the feeds of out_dir (cables/, terrestrial/), for the cache branch (fixed order and times: the
	same feeds give the same zip apart from index.json)."""
	with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
		names = ["index.json"] + sorted(n for n in registry.WORKFLOW_FEEDS if os.path.exists(os.path.join(out_dir, n)))
		for n in names:
			info = zipfile.ZipInfo(n, date_time=(2026, 1, 1, 0, 0, 0))
			info.compress_type = zipfile.ZIP_DEFLATED
			with open(os.path.join(out_dir, n), "rb") as f:  # NOSONAR - a fixed name of this module
				z.writestr(info, f.read())
