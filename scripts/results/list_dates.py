#!/usr/bin/env python3
"""Look up since when every list of dtv-scan-tables has its content (dvbgen/list_ages.py).

	scripts/results/list_dates.py PREVIOUS OUT

A step of the workflow cables-terrestrial-sources. PREVIOUS is list-dates.json of the last time, from the cache branch; OUT the
new one for it. Nothing is asked and OUT is not written when the last time, also one that failed, is less than WEEK ago.
Otherwise one download per repository: its whole history is about 6 MB, less than the many requests of a partial one. A
source that can not be downloaded or read keeps the days it had; it is a warning, the exit code is 0.

For every list as it is now it goes back through the versions of its file, read with the reader of the generator, to the first
one with the same lines. That day counts. Another name, order, comment or layout is no change. "or_earlier": the list
was there when the repository began, or an older version can not be read or compared.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import deliveries, list_ages  # noqa: E402
from dvbgen.__main__ import LOADERS  # noqa: E402

ABOUT = "Since when the lists of the open sources have their content (scripts/results/list_dates.py, docs/data/list-ages.md)"
REPOSITORIES = {"dtv-scan-tables": "https://github.com/tvheadend/dtv-scan-tables.git"}
WEEK = timedelta(days=6, hours=12)  # as every source of this workflow (dvbgen/official/feeds.py WEEKLY)
CLONE_TIME = 300  # seconds
START = 30  # days from the first commit of a repository: what came in then was made before, somewhere else
CHANGE = re.compile(r":\d+ \d+ [0-9a-f]+ ([0-9a-f]+) ([A-Z])\d*\t(.+)")


# --- the repository ---

def git(repo, *args):
	return subprocess.run(["git", "-C", repo, *args], check=True, stdout=subprocess.PIPE).stdout


def versions(repo, path):
	"""[(commit, day, {file: blob}, [deleted file])] of every commit that changed something below path, the newest first."""
	out = []
	for line in git(repo, "log", "--date-order", "--raw", "--no-renames", "--no-abbrev", "--format=C %H %cs", "--", path).decode("utf-8", "replace").splitlines():
		if line.startswith("C "):
			out.append((*line.split()[1:], {}, []))
			continue
		m = CHANGE.match(line)
		if m and m.group(2) == "D":
			out[-1][3].append(m.group(3))
		elif m:
			out[-1][2][m.group(3)] = m.group(1)
	return sorted(out, key=lambda v: v[1], reverse=True)


# --- reading a version ---

def load(kind, name, data, folder=None):
	"""{network key: [transponder]} of a file as the generator reads it; {} when it can not."""
	with tempfile.TemporaryDirectory() as tmp:
		path = os.path.join(tmp, *([folder] if folder else []), name)
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "wb") as f:
			f.write(data)
		try:
			found = LOADERS[kind](tmp if folder else path, "x")
		except (ValueError, KeyError, SyntaxError):
			return {}
	return {key: tps for (_, key), tps in list_ages.per_list(found).items()}


def contents(lists):
	return {key: list_ages.content(tps) for key, tps in lists.items()}


# The format of dtv-scan-tables before September 2014, one line per transponder, in the names of the format of now
_QAM = re.compile(r"^QAM_?(?=\d|AUTO)")


def convert(text):
	"""An old file in the format of now, or None when it is in that format already or has a line that is not understood."""
	if re.search(r"^\[", text, re.M):
		return None
	out = []
	for line in filter(None, (one.split("#")[0].strip() for one in text.splitlines())):
		w = line.split()
		if w[0] == "C" and len(w) >= 5:
			values = {"DELIVERY_SYSTEM": "DVBC/ANNEX_A", "FREQUENCY": w[1], "SYMBOL_RATE": w[2], "INNER_FEC": w[3], "MODULATION": _QAM.sub("QAM/", w[4])}
		elif w[0] == "T" and len(w) >= 9:
			mhz = re.fullmatch(r"([\d.]+)MHz", w[2])
			values = {"DELIVERY_SYSTEM": "DVBT", "FREQUENCY": w[1], "CODE_RATE_HP": w[3], "CODE_RATE_LP": w[4], "MODULATION": _QAM.sub("QAM/", w[5]),
				"TRANSMISSION_MODE": w[6].upper(), "GUARD_INTERVAL": w[7], "HIERARCHY": w[8],
				**({"BANDWIDTH_HZ": str(round(float(mhz.group(1)) * 1000000))} if mhz else {})}
		elif w[0] == "A" and len(w) >= 3:
			vsb = re.fullmatch(r"(\d+)VSB", w[2])
			values = {"DELIVERY_SYSTEM": "ATSC" if vsb else "DVBC/ANNEX_B", "FREQUENCY": w[1], "MODULATION": f"VSB/{vsb.group(1)}" if vsb else _QAM.sub("QAM/", w[2])}
		else:
			return None
		out.append("[CHANNEL]\n" + "".join(f"\t{k} = {v}\n" for k, v in values.items()))
	return "\n".join(out) or None


# --- the day of a list ---

def _days(a, b):
	return (date.fromisoformat(b) - date.fromisoformat(a)).days


def lists_of_folder(repo, folder, kind):
	"""{key: (content, Day)} of a folder with a file per list. A key with several files has the day of the newest."""
	history, cache = versions(repo, folder), {}
	first = min(git(repo, "log", "--max-parents=0", "--format=%cs").decode().split())

	def read(path, blob):
		"""(content of the file, whether it is in the old format); None when it can not be read."""
		if (path, blob) not in cache:
			data = git(repo, "cat-file", "blob", blob)
			old = convert(data.decode("utf-8", "replace"))
			found = load(kind, os.path.basename(path), old.encode("utf-8") if old else data, folder)
			cache[(path, blob)] = (list_ages.content([t for tps in found.values() for t in tps]), bool(old)) if found else None
		return cache[(path, blob)]

	def day_of(path, blob):
		now, old_format = read(path, blob)
		day, start, skipped = None, 0, False
		while True:
			for i, (_, when, files, gone) in enumerate(history[start:], start):
				if path not in files:
					continue
				one = read(path, files[path])
				if one is None:
					skipped = True
				elif one[0] != now:
					# a list that only differs since its file got another format: nobody knows which of the two changed it
					return list_ages.Day(day, skipped or one[1] != old_format)
				else:
					day, old_format, skipped = when, one[1], False
				if any(path in v[2] for v in history[i + 1:]):
					continue
				renamed = [p for p in gone if p not in files for blob_ in [_blob_before(history, i, p)] if blob_ and (read(p, blob_) or (None,))[0] == now]
				if len(renamed) == 1:
					path, start = renamed[0], i + 1
					break
				return list_ages.Day(day, skipped or _days(first, day) <= START)
			else:
				return list_ages.Day(day, True)

	lists, days = defaultdict(list), defaultdict(list)
	for line in git(repo, "ls-tree", "-r", "HEAD", "--", folder).decode("utf-8", "replace").splitlines():
		about, path = line.split("\t", 1)
		blob = about.split()[2]
		found = load(kind, os.path.basename(path), git(repo, "cat-file", "blob", blob), folder)
		for key, tps in found.items():
			lists[key] += tps
			days[key].append(day_of(path, blob))
	return {key: (list_ages.content(tps), max(days[key])) for key, tps in lists.items()}


def _blob_before(history, i, path):
	return next((v[2][path] for v in history[i + 1:] if path in v[2]), None)


# --- the file ---

def record(repo):
	"""{"commit", "lists"} of a repository with a folder per kind of list."""
	lists = {}
	for d in deliveries.NETWORKS:
		found = lists_of_folder(repo, d.dvbv5_folder, DVBV5[d.key])
		lists[d.folder] = [{"key": key, "content": now, **day.as_json()} for key, (now, day) in sorted(found.items())]
	return {"commit": git(repo, "rev-parse", "HEAD").decode().strip(), "lists": lists}


DVBV5 = {"cable": "dtv-c", "terrestrial": "dtv-t", "atsc": "dtv-a"}


def dumps(sources, asked):
	"""A list per line, so a difference between two versions can be read."""
	text = json.dumps({"about": ABOUT, "format": list_ages.FORMAT, "asked": asked}, indent="\t")[:-2] + ',\n\t"sources": {'
	for i, (source, about) in enumerate(sorted(sources.items())):
		text += ("," if i else "") + f'\n\t\t"{source}": {{\n\t\t\t"commit": "{about["commit"]}",\n\t\t\t"lists": {{'
		for j, (kind, lists) in enumerate(about["lists"].items()):
			text += ("," if j else "") + f'\n\t\t\t\t"{kind}": [' + ",".join("\n\t\t\t\t\t" + json.dumps(e) for e in lists) + "\n\t\t\t\t]"
		text += "\n\t\t\t}\n\t\t}"
	return text + "\n\t}\n}\n"


def read_previous(path):
	"""(the time it was asked or None, its sources) of the file of the last time."""
	if not os.path.exists(path):
		return None, {}
	try:
		list_ages.read(path)  # its checks
		with open(path, encoding="utf-8") as f:
			data = json.load(f)
		return datetime.strptime(data["asked"], "%Y-%m-%dT%H:%M:%S%z"), data["sources"]
	except (OSError, ValueError, KeyError, TypeError) as e:
		print(f"::warning::the days of the last time can not be read, they are looked up again ({type(e).__name__})")
		return None, {}


def look_up(source, folder):
	repo = os.path.join(folder, source)
	subprocess.run(["git", "clone", "--quiet", "--bare", "--single-branch", REPOSITORIES[source], repo], check=True, timeout=CLONE_TIME,
		env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
	found = record(repo)
	if not all(found["lists"].values()):
		raise ValueError("a kind of list without lists")
	return found


def main(argv, now=None):
	p = argparse.ArgumentParser(prog="list_dates.py", description="look up since when the open lists have their content")
	p.add_argument("previous")
	p.add_argument("out")
	a = p.parse_args(argv)
	now = now or datetime.now(timezone.utc)
	asked, sources = read_previous(a.previous)
	if asked and now - asked < WEEK:
		print(f"not asked: last time {asked:%Y-%m-%d}, at most once a week")
		return 0
	for source in REPOSITORIES:
		with tempfile.TemporaryDirectory() as folder:
			try:
				sources[source] = look_up(source, folder)
			except Exception as e:  # noqa: BLE001 - information for the reports: whatever is wrong, the days of before stay
				print(f"::warning::{source}: the days of its lists are those of before ({type(e).__name__})")
				continue
		print(f"{source}: " + ", ".join(f"{len(found)} {kind}" for kind, found in sources[source]["lists"].items()))
	with open(a.out, "w", encoding="utf-8") as f:
		f.write(dumps(sources, now.strftime("%Y-%m-%dT%H:%M:%SZ")))
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
