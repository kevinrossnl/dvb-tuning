"""Time series from the history branch, for the website (dvbgen/site.py; docs/maintainers/website.md).

The history branch has one commit per results run (scripts/common/publish_branch.sh history), with the lists, run.json and
the changes files with every line (HISTORY_FILES of .github/workflows/results.yml, at the places of dvbgen/layout.py).
The provenance is not on it. So:

- the satellite series (transponders per day, per position and band, DVB-S against DVB-S2) and the satellite changes
  per run are computed from the satellites.xml of every run (dvbgen/changes.py compare), back to the first run;
- the cable and terrestrial changes, and which sources were named at a satellite change, come from the changes files;
  a changes file keeps the last run that changed something
  ("checked" is the run that compared last), so each change is counted once, by its "generated";
- how many days a source led or lagged the others is not derivable: the branch keeps no per-source data.

collect() reads a git ref with one `git log` and one `git cat-file --batch`, so the whole branch takes seconds.
"""
import csv
import io
import json
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import changes, deliveries, layout
from .formats import satxml
from .model import band

SATELLITES = layout.place("satellites.xml")
CHANGES = {d.key: layout.place(changes.full_name(f"{d.folder}-changes.json")) for d in deliveries.DELIVERIES}
PATHS = (SATELLITES, *CHANGES.values())
NETWORK_FILES = {key: CHANGES[key] for key in deliveries.NETWORK_KEYS}
DELIVERIES = deliveries.KEYS


@dataclass
class Run:
	commit: str
	time: datetime  # commit time, UTC: the time of the run
	satellites: list = None  # model.Satellite of this run's satellites.xml
	changes: list = None  # satellite entries of changes.compare against the previous run; None for the first run
	sat_changes_json: dict = None  # satellites-changes.json of this run, when the branch has it
	networks: dict = field(default_factory=dict)  # delivery -> changes JSON of this run (only when published in it)


def _git(git_dir, *args, data=None):
	return subprocess.run(["git", "-C", git_dir, *args], input=data, check=True, capture_output=True).stdout  # NOSONAR - git -C takes the next argument as the folder; no shell


def _blobs(git_dir, shas):
	"""{sha: bytes} with one git cat-file --batch."""
	shas = list(dict.fromkeys(shas))
	if not shas:
		return {}
	data = _git(git_dir, "cat-file", "--batch", data=("\n".join(shas) + "\n").encode())
	out, pos = {}, 0
	for _ in shas:
		end = data.index(b"\n", pos)
		head = data[pos:end].split()
		pos = end + 1
		if len(head) < 3 or head[1] == b"missing":
			continue
		size = int(head[2])
		out[head[0].decode()] = data[pos:pos + size]
		pos += size + 1
	return out


def _json(data):
	try:
		value = json.loads(data.decode("utf-8"))
	except (UnicodeDecodeError, ValueError):
		return None
	return value if isinstance(value, dict) else None


def collect(git_dir, ref):
	"""-> list of Run, oldest first, one per commit of ref that changed satellites.xml."""
	log = _git(git_dir, "log", "--reverse", "--no-renames", "--raw", "--no-abbrev", "--format=C %H %ct", ref, "--",
		*PATHS).decode("utf-8", "replace")
	commits, current = [], None
	for line in log.splitlines():
		if line.startswith("C "):
			_, sha, ts = line.split()
			current = (sha, datetime.fromtimestamp(int(ts), timezone.utc), {})
			commits.append(current)
		elif line.startswith(":") and current is not None:
			meta, path = line.split("\t", 1)
			parts = meta.split()
			if parts[4] != "D":
				current[2][path] = parts[3]
	blobs = _blobs(git_dir, [sha for _, _, files in commits for sha in files.values()])
	parsed = {}
	runs, previous = [], None
	for sha, when, files in commits:
		if SATELLITES not in files:
			continue  # a commit of only other files: no run of its own
		blob = files[SATELLITES]
		if blob not in parsed:
			parsed[blob] = satxml.parse(blobs.get(blob, b"").decode("utf-8", "replace"))
		run = Run(sha, when, parsed[blob])
		if previous is not None:
			run.changes = changes.compare(previous.satellites, run.satellites)
		sat_file = files.get(CHANGES["satellite"])
		if sat_file:
			data = _json(blobs.get(sat_file, b""))
			# A run without changes keeps the last change of before (checked again): not this run's
			if data is not None and data.get("checked", data.get("generated")) == data.get("generated"):
				run.sat_changes_json = data
		for delivery, name in NETWORK_FILES.items():
			if name in files:
				data = _json(blobs.get(files[name], b""))
				if data is not None:
					run.networks[delivery] = data
		runs.append(run)
		previous = run
	return runs


def stats(satellites):
	"""Counts of one satellites.xml: total, per system and band; and transponders per position."""
	out = Counter()
	positions = {}
	for s in satellites:
		positions[s.position] = len(s.transponders)
		for t in s.transponders:
			out["transponders"] += 1
			out["dvb_s2" if t.system == 1 else "dvb_s"] += 1
			out[band(t.frequency).lower() + "_band"] += 1
	return out, positions


def week_of(when):
	year, week, _ = when.isocalendar()
	return f"{year}-W{week:02d}"


def generated_time(text):
	"""'2026-12-18 04:18 UTC' (the generated field of a changes file) -> datetime, None when it can not be read."""
	try:
		return datetime.strptime(str(text or "").strip(), "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
	except ValueError:
		return None


def network_runs(runs, current=None):
	"""{delivery: [changes JSON, ...]} of every run that published one, oldest first, each run once (by its generated
	field); current: {delivery: changes JSON} of the results branch, added when the history does not have it yet."""
	out = {}
	for delivery in NETWORK_FILES:
		seen, items = set(), []
		for data in [r.networks.get(delivery) for r in runs] + [(current or {}).get(delivery)]:
			if not data or generated_time(data.get("generated")) is None or data["generated"] in seen:
				continue
			seen.add(data["generated"])
			items.append(data)
		out[delivery] = sorted(items, key=lambda d: generated_time(d["generated"]))
	return out


TRANSPONDER_FIELDS = ("date", "transponders", "dvb_s", "dvb_s2", "c_band", "ku_band", "ka_band")
WEEK_FIELDS = ("week", "delivery", "runs_with_changes", "new", "removed", "changed")


def _iso(when):
	return when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else None


def series(runs, networks):
	"""The series as plain data (the CSV files and series.json of the site)."""
	daily = {}
	for r in runs:
		daily[r.time.strftime("%Y-%m-%d")] = r  # the last run of a day stands for that day
	transponders, position_rows, last = [], [], {}
	for day, r in sorted(daily.items()):
		counts, per = stats(r.satellites)
		transponders.append({"date": day, **{k: counts.get(k, 0) for k in TRANSPONDER_FIELDS[1:]}})
		for p in sorted(set(per) | set(last)):
			n = per.get(p, 0)
			if last.get(p) != n:
				position_rows.append({"date": day, "position": p, "transponders": n})
				last[p] = n
	weeks = defaultdict(Counter)
	for r in runs:
		if r.changes:
			w = weeks[(week_of(r.time), "satellite")]
			w["runs_with_changes"] += 1
			for k in ("new", "removed", "changed"):
				w[k] += sum(len(e[k]) for e in r.changes)
	for delivery, items in networks.items():
		for data in items:
			nets = data.get("networks") or []
			if not nets:
				continue
			w = weeks[(week_of(generated_time(data["generated"])), delivery)]
			w["runs_with_changes"] += 1
			for k in ("new", "removed", "changed"):
				w[k] += sum(int(n.get(k) or 0) for n in nets)
	week_rows = [{"week": wk, "delivery": d, **{k: c[k] for k in WEEK_FIELDS[2:]}}
		for (wk, d), c in sorted(weeks.items(), key=lambda kv: (kv[0][0], DELIVERIES.index(kv[0][1])))]
	sources = defaultdict(Counter)
	first_sources = None
	for r in runs:
		data = r.sat_changes_json
		if not data:
			continue
		first_sources = first_sources or r.time
		for e in data.get("satellites") or []:
			for s in set(changes.source_group(s) for s in e.get("sources") or []):
				sources[week_of(r.time)][s] += 1
	source_rows = [{"week": wk, "source": s, "changes": n} for wk in sorted(sources) for s, n in sorted(sources[wk].items())]
	first_net = [generated_time(items[0]["generated"]) for items in networks.values() if items]
	return {
		"format": 1,
		"runs": len(runs),
		"first_run": _iso(runs[0].time) if runs else None,
		"last_run": _iso(runs[-1].time) if runs else None,
		"notes": {
			"transponders": "satellites.xml of the last run of each day (UTC), from the first run on the history branch",
			"positions": "sparse: one row per position on its first day, then only when its number of transponders "
				"changed (0 = no longer listed); fill forward to read a day",
			"changes_per_week": "satellite: from the satellites.xml of every run; cable and terrestrial: from the "
				"changes files, from " + (min(first_net).strftime("%Y-%m-%d") if first_net else "the next run") + " on",
			"sources_at_changes": "per week and source: the satellite changes the source was named at when they were "
				"published (satellites-changes.json), from " + (first_sources.strftime("%Y-%m-%d") if first_sources
				else "the next run") + " on",
		},
		"transponders": transponders,
		"positions": position_rows,
		"changes_per_week": week_rows,
		"sources_at_changes": source_rows,
	}


def to_csv(rows, fields):
	buf = io.StringIO()
	w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
	w.writeheader()
	for row in rows:
		w.writerow({k: row.get(k, "") for k in fields})
	return buf.getvalue()


CSV = {  # file -> (key of series(), columns)
	"transponders.csv": ("transponders", TRANSPONDER_FIELDS),
	"positions.csv": ("positions", ("date", "position", "transponders")),
	"changes-per-week.csv": ("changes_per_week", WEEK_FIELDS),
	"sources-at-changes.csv": ("sources_at_changes", ("week", "source", "changes")),
}
