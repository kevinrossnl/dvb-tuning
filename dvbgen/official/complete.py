"""A complete official list makes the lines that only the open lists give in its regions unconfirmed.

The open lists (dtv-scan-tables) keep the frequencies of years ago, and one source is enough for a
cable or terrestrial line (dvbgen/networks.py), so next to a regulator's complete list of a country the old lines
stayed. A feed whose source covers every multiplex of the country at the sites it names (FeedSource.complete, set
per source) is used as the authority in the regions (network keys) it lists. Marked complete: se-teracom (Sweden has
one multiplex since January 2026, declared in its module), nl-rdi, ie-2rn, hu-nmhh, pl-uke (local stations declared),
gb-ofcom and nz-rsm; what must be checked before another one is: docs/sources/cables-terrestrial-official.md ("Complete lists").

- after the vote (dvbgen/official/vote.py: the vote itself still never removes a frequency), a line of such a region that
  only the open lists give (its sources are all in OPEN) and that the feed does not list within 1 MHz (on any PLP) is
  left out of this run's result; a line of the previous output then leaves through the normal retention
  (REMOVE_AFTER_DAYS different days in a row), so one run cannot delete it at once;
- a line that any other source gives (a receiver scan, a maintainers' correction, another feed) stays, and so does every
  line of a region the feed does not list (counted in the report as "not known to the list").

A feed is used only when all of these hold (otherwise it removes nothing, and the report says why):
- the feeds vote in this run (CABLES_TERRESTRIAL_FEEDS_VOTE on) and this feed voted (its lines are in the output);
- it is fresh: read at most max_age() days ago (source_fetched of its header, else generated). The setting is the
  environment variable COMPLETE_FEED_MAX_AGE_DAYS (repository variable of the results workflow), default
  DEFAULT_MAX_AGE_DAYS (45: the maintainers deliver some lists monthly, the workflow reads the others weekly);
- it passes the guard against its baseline (guard.compare with dvbgen/official/guard-baseline.json: not more than 15 %
  fewer transponders or networks). The workflow's feeds passed the guard against the previous feed as well (a refused
  download keeps the previous feed, with its own older date); the maintainers' feeds are checked here only;
- it is no list of one channel per site: at most MAX_SINGLE_SHARE of its sites (with at least MIN_SITES sites) have a
  single channel. Such a list reads one multiplex per site only and would remove real lines.
  A list with many genuine local stations of one channel each (a licence list, Poland) says so in its module
  (FeedSource.local_sites); for it the rule becomes "at least MIN_SITES sites with two
  channels or more" and it needs its guard baseline (a broken list shows as fewer sites or lines there).
  A feed of a country with fewer than two multiplexes declares that fact in its module (FeedSource.multiplexes:
  the channels per site, since when, who says so); for that feed only the rule becomes "at most MAX_SINGLE_SHARE of
  its sites (of at least MIN_SITES) have fewer channels than declared". Everything else still applies, and a declared
  feed also needs its guard baseline: a site whose row has no channel is not in the feed at all, so a broken page shows
  as fewer sites, which only the guard against the baseline (MAX_DROP) catches.
"""
import os
from collections import Counter, defaultdict
from datetime import date

from . import guard, registry
from .network_feed import counts

SETTING = "COMPLETE_FEED_MAX_AGE_DAYS"
DEFAULT_MAX_AGE_DAYS = 45
OPEN = ("dtv-scan-tables",)  # the open lists (dvbgen/networks.py SOURCES)
TOLERANCE_KHZ = 1000
MAX_SINGLE_SHARE = 0.5
MIN_SITES = 10
BASELINE = guard.BASELINE


def max_age(environ=None):
	"""Days a complete feed counts after it was read (SETTING; DEFAULT_MAX_AGE_DAYS when unset or not a number >= 0)."""
	text = str((os.environ if environ is None else environ).get(SETTING, "")).strip()
	return int(text) if text.isdigit() else DEFAULT_MAX_AGE_DAYS


def feed_date(header):
	"""The date the source was read (source_fetched, else generated) or None."""
	for key in ("source_fetched", "generated"):
		try:
			return date.fromisoformat(str(header.get(key) or "")[:10])
		except ValueError:
			continue
	return None


def fewer_share(lines, count):
	"""Share of the networks (sites) of a feed with fewer than count lines."""
	per = Counter(line.network for line in lines)
	return sum(1 for n in per.values() if n < count) / len(per) if per else 0


def single_share(lines):
	"""Share of the networks (sites) of a feed with a single line."""
	return fewer_share(lines, 2)


def guard_reason(path, lines, baseline=None):
	"""The guard against the baseline of the feed (guard.compare without a previous feed): reason or ''."""
	base = (guard.read_baseline(BASELINE) if baseline is None else baseline).get(path)
	return guard.compare(counts(lines), None, base)


def check(previews, on, today=None, days=None, baseline=None):
	"""Which complete feeds are used in this run. previews: vote.plan(); on: whether the feeds voted. -> [{"source",
	"country", "feed", "date", "state" ("used" or the reasons it is not), "lines", "regions"}] for every feed of the run."""
	today = today or date.today()
	days = max_age() if days is None else days
	base = guard.read_baseline(BASELINE) if baseline is None else baseline
	out = []
	for p in previews:
		s = registry.BY_NAME.get(p["source"])
		when = feed_date(p["header"])
		row = {"source": p["source"], "country": s.country if s else "", "feed": p["feed"],
			"date": when.isoformat() if when else "?", "lines": p["lines"], "regions": {line.network for line in p["lines"]}}
		if s is None or not s.complete:
			row["state"] = "not complete"
			out.append(row)
			continue
		why = []
		if not on or not p["may_vote"]:
			why.append("did not vote in this run")
		if when is None or (today - when).days > days:
			why.append(f"older than {days} days")
		reason = guard_reason(p["feed"], p["lines"], base)
		if reason:
			why.append(f"refused by the guard ({reason})")
		declared = s.multiplexes
		row["declared"] = declared
		if declared and p["feed"] not in base:
			why.append("no guard baseline (needed for a declared number of multiplexes)")
		local = getattr(s, "local_sites", None)
		if local and not declared:
			if p["feed"] not in base:
				why.append("no guard baseline (needed for a list of local stations)")
			per = Counter(line.network for line in p["lines"])
			if sum(1 for n in per.values() if n >= 2) < MIN_SITES:
				why.append(f"fewer than {MIN_SITES} sites with two channels or more")
			row["state"] = "; ".join(why) or "used"
			out.append(row)
			continue
		if declared:
			share = fewer_share(p["lines"], declared.count)
			text = f"fewer than the {declared.count} channels declared"
		else:
			share, text = single_share(p["lines"]), "a single channel"
		if len(row["regions"]) >= MIN_SITES and share > MAX_SINGLE_SHARE:
			why.append(f"{round(100 * share)} % of its sites with {text}")
		row["state"] = "; ".join(why) or "used"
		out.append(row)
	return out


def apply(result, used):
	"""Leaves out the included lines of result that only OPEN give, in a region of a used feed (check(), state "used"),
	and that the feed does not list within TOLERANCE_KHZ. -> {"unconfirmed": [{"network", "name", "transponder",
	"country", "sources", "feed"}], "unknown": {country: (regions, lines)} of the regions the feeds do not list}."""
	from .. import networks
	index, owner = defaultdict(list), {}
	for f in used:
		for line in f["lines"]:
			index[line.network].append(line.frequency)
		for key in f["regions"]:
			owner.setdefault(key, f)
	countries = {f["country"]: f for f in used}
	names = {n.key: n.name for n in result.networks}
	unconfirmed, leave, unknown = [], [], defaultdict(lambda: [set(), 0])
	for c in result.clusters:
		if not c.included:
			continue
		if networks.is_scan_list(c.position):  # every channel of a country: a scan list, no confirmation either way
			continue
		f = owner.get(c.position)
		cc = c.position.split("-", 1)[0]
		if f is None:
			if cc in countries:
				unknown[cc][0].add(c.position)
				unknown[cc][1] += 1
			continue
		if not c.sources or not set(c.sources) <= set(OPEN):
			continue
		if any(abs(khz - c.transponder.frequency) <= TOLERANCE_KHZ for khz in index[c.position]):
			continue
		c.included = False
		c.reason = f"not in the complete official list {f['source']} ({f['date']})"
		leave.append(c)
		unconfirmed.append({"network": c.position, "name": names.get(c.position, c.position), "country": cc,
			"transponder": c.transponder.label(), "sources": list(c.sources), "feed": f["source"]})
	networks.leave_out(result, leave)
	return {"unconfirmed": unconfirmed, "unknown": {cc: (len(r), n) for cc, (r, n) in unknown.items()}}


def _esc(text):
	return str(text).replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def markdown(title, checked, found, days):
	"""Section of the report: per feed whether it is used as a complete list and why not, and per country what it made
	unconfirmed."""
	from .. import deliveries
	folder = next(d.folder for d in deliveries.NETWORKS if d.title == title)
	rows = found["unconfirmed"] if found else []
	lines = [f"### {title}: complete official lists ({len(rows)})", "",
		"A feed of an official list that covers every multiplex of its country (set per source) makes the lines that "
		f"only the open lists ({', '.join(OPEN)}) give in the regions it lists unconfirmed, when it voted in this run, "
		f"was read at most {days} days ago ({SETTING}), passes the guard against its baseline and is no list of one channel "
		"per site (unless its module declares fewer multiplexes in its country). They are left out of this run's result; a line of the previous file stays until it has been missing "
		"on REMOVE_AFTER_DAYS different days in a row (\"kept for now\" above). Regions the list does not know are not "
		"touched.", ""]
	if not checked:
		return lines + ["No feeds in this run.", ""]
	per = Counter(r["feed"] for r in rows)
	lines += ["| Feed | Country | State | Read | Regions it lists | Lines unconfirmed |", "|---|---|---|---|---|---|"]
	for f in checked:
		lines.append(f"| {f['source']} | {f['country']} | {_esc(f['state'])} | {f['date']} | {len(f['regions'])} | "
			f"{per.get(f['source'], 0)} |")
	lines.append("")
	for f in checked:
		if f["state"] != "used":
			continue
		regions = len({r["network"] for r in rows if r["feed"] == f["source"]})
		unknown = (found or {}).get("unknown", {}).get(f["country"], (0, 0))
		lines.append(f"- {f['country']} ({f['source']}): {per.get(f['source'], 0)} lines unconfirmed in {regions} regions; "
			f"not known to the list (untouched): {unknown[0]} regions, {unknown[1]} lines.")
		d = f.get("declared")
		if d:
			lines.append(f"  {'one multiplex' if d.count == 1 else f'{d.count} multiplexes'} per site declared (since "
				f"{d.since}, {_esc(d.reference)}: {d.url}).")
	lines.append("")
	if rows:
		lines += [f"Every line with its sources: `reports/{folder}/<country>.md`.", ""]
	return lines
