"""What a run was made from: metadata/run.json of the results branch (and of every version on the history branch).

	python3 -m dvbgen run-info start OUT                    first thing of a run (scripts/results/compare.sh): the time, the
	                                                        commit and the run, in OUT/run.json
	python3 -m dvbgen run-info finish OUT --open DIR [--feeds DIR]
	                                                        after the layout step: adds the published lists and the version
	                                                        of every source, in OUT/metadata/run.json

	{"format": 1, "generated": "2026-12-24 00:33 UTC", "commit": "<40 hex digits>", "code": "<40 hex digits>", "run": "20500000000",
	 "lists": {"satellites": {"entries": 210, "lines": 3357, "sha256": "..."}, ...},
	 "sources": [{"name": "lyngsat", "lists": ["satellites"], "read": "2026-12-22", "sha256": "..."},
	  {"name": "settings-openpli-community", "lists": ["satellites"], "read": "2026-12-04", "commit": "f5c0103e"},
	  {"name": "dk-digst", "lists": ["terrestrial"], "state": "not delivered"}]}

commit is the commit of the checkout and run the number of the workflow run; both null for a run by hand outside one.
code is the commit of the generator: the same one, or an earlier one while newer code waits for its approval
(scripts/results/approval.py); the data is always of commit.
A source has the day it was read and what it was: its commit when its files come from a repository that says so, else the SHA-256 of
what this run read (of a folder: of the list of its files with their checksums). "not delivered": known, but not there
in this run. Receivers are not in it: the scans are in inputs/receivers/ at that commit.

Every file of a run that names its time or commit takes them from here: of_run() in any process of compare.sh, read() in
a results folder. The next run reads the commit to see whether its code was published before
(scripts/checks/push_touches_code.py).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone

from . import deliveries, layout

FORMAT = 1
NAME = "run.json"
ENV = "DVBGEN_RUN_INFO"  # the path of run.json while a run is made (compare.sh)
CODE = "DVBGEN_CODE"  # the commit of the generator, when it is not the one of the checkout (scripts/results/published_code.sh)
NOT_DELIVERED = "not delivered"
# The commit of dtv-scan-tables, written next to its folders by whoever downloads them; without it the checksum counts.
DTV_COMMIT = "commit.txt"
COMMIT = re.compile(r"[0-9a-f]{40}")
REPOSITORY = "https://github.com/kevinrossnl/dvb-tuning"  # outside a workflow; there the repository it runs in


def _commit():
	try:
		r = subprocess.run(["git", "rev-parse", "HEAD"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
	except OSError:  # no git here
		return None
	text = r.stdout.decode("ascii", "replace").strip()
	return text if r.returncode == 0 and COMMIT.fullmatch(text) else None


def stamp():
	"""The time, commit and run of a run that starts now."""
	commit, code = _commit(), os.environ.get(CODE) or ""
	return {"format": FORMAT, "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "commit": commit,
		"code": code if COMMIT.fullmatch(code) else commit, "run": os.environ.get("GITHUB_RUN_ID") or None}


def _load(path):
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			data = json.load(f)
	except (OSError, ValueError):
		return {}
	return data if isinstance(data, dict) else {}


def _save(path, data):
	os.makedirs(os.path.dirname(path) or ".", exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		json.dump(data, f, indent=1, ensure_ascii=False)
		f.write("\n")


def of_run():
	"""{"generated", "commit", "run"} of the run this process belongs to (compare.sh started it); a new stamp outside one."""
	found = _load(os.environ.get(ENV) or "")
	return found if found.get("generated") else stamp()


def moment():
	"""(time, commit) for the head of a file: those of the run this process belongs to; outside one now and None, as the
	commit of the folder somebody works in says nothing about a file written by hand."""
	found = _load(os.environ.get(ENV) or "")
	try:
		when = datetime.strptime(found.get("generated") or "", "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
	except ValueError:
		return datetime.now(timezone.utc), None
	return when, found.get("commit")


def repository():
	"""The address of the repository of this run."""
	name = os.environ.get("GITHUB_REPOSITORY")
	return f"{os.environ.get('GITHUB_SERVER_URL') or 'https://github.com'}/{name}" if name else REPOSITORY


def made_line(run=None):
	"""The line at the top of every page a run makes: when, from which commit and in which run."""
	run = run or of_run()
	text = f"Made {run['generated']}"
	if run.get("commit"):
		branch = "main" if os.environ.get("GITHUB_REF_NAME") == "main" else "commit"
		text += f" from {branch} [{run['commit'][:8]}]({repository()}/commit/{run['commit']})"
	if run.get("code") and run["code"] != run.get("commit"):
		text += f" with the code of [{run['code'][:8]}]({repository()}/commit/{run['code']})"
	if run.get("run"):
		text += f", run [{run['run']}]({repository()}/actions/runs/{run['run']})"
	return text + "."


def read(results):
	"""run.json of a results folder, {} without one."""
	return _load(layout.find(results, NAME))


# --- the lists and the sources ---

def _sha256(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		for chunk in iter(lambda: f.read(65536), b""):
			h.update(chunk)
	return h.hexdigest()


def _folder_sha256(folder):
	names = sorted(os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/")
		for root, _, files in os.walk(folder) for n in files)
	text = "".join(f"{_sha256(os.path.join(folder, n))}  {n}\n" for n in names)
	return hashlib.sha256(text.encode("utf-8")).hexdigest()


def lists_of(results):
	"""{kind: {"entries", "lines", "sha256"}} of the published lists."""
	from .outputs import output_for
	out = {}
	for d in deliveries.DELIVERIES:
		path = layout.find(results, d.filename)
		if os.path.exists(path):
			found = output_for(d.key).read(path)
			out[d.folder] = {"entries": len(found), "lines": sum(len(e.transponders) for e in found), "sha256": _sha256(path)}
	return out


def _day(text):
	text = str(text or "")[:10]
	return text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else None


def _entry(name, lists, read=None, **version):
	"""One source; without a version it was not there in this run."""
	version = {k: v for k, v in version.items() if v}
	if not version:
		return {"name": name, "lists": lists, "state": NOT_DELIVERED}
	return {"name": name, "lists": lists, **({"read": read} if read else {}), **version}


def _file(name, lists, path, read):
	return _entry(name, lists, read, sha256=_sha256(path) if os.path.isfile(path) else None)


def _feed(name, lists, path):
	"""A feed: the day its source was read, else the day it was written."""
	from . import feed
	head = {}
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			head = feed.meta(f.read())
	except (OSError, ValueError):
		pass
	return _file(name, lists, path, _day(head.get("source_fetched")) or _day(head.get("generated")))


def sources_of(open_dir, feeds_dir):
	"""The version of every source: the open lists in open_dir (scripts/results/open_sources_cached.py), the satellite
	feeds in feeds_dir, the feeds of official sources in open_dir/network-feeds and the data of the position check."""
	from .official import registry
	index = _load(os.path.join(open_dir, "index.json"))
	fetched = index.get("sources") if isinstance(index.get("sources"), dict) else {}

	def read_on(key):
		return _day((fetched.get(key) or {}).get("fetched")) or _day(index.get("created"))
	out = []
	tables = os.path.join(open_dir, "dtv-scan-tables")
	there = os.path.isdir(tables)
	commit = _text(os.path.join(tables, DTV_COMMIT))
	commit = commit if COMMIT.fullmatch(commit) else None
	out.append(_entry("dtv-scan-tables", list(deliveries.NETWORK_FOLDERS), read_on("dtv-scan-tables"), commit=commit,
		sha256=_folder_sha256(tables) if there and not commit else None))
	settings = os.path.join(open_dir, "settings")
	for n in sorted(os.listdir(settings)) if os.path.isdir(settings) else []:
		if n.endswith(".json"):
			about, lamedb = _load(os.path.join(settings, n)), os.path.join(settings, n[:-5] + ".lamedb")
			has = os.path.isfile(lamedb)
			commit = str(about.get("commit") or "") if has else None
			out.append(_entry(f"settings-{n[:-5]}", ["satellites"], _day(about.get("fetched")) or read_on("settings"), commit=commit,
				sha256=_sha256(lamedb) if has and not commit else None))
	for n in sorted(os.listdir(feeds_dir)) if os.path.isdir(feeds_dir) else []:
		if n.endswith(".json"):
			out.append(_feed(n[:-5], ["satellites"], os.path.join(feeds_dir, n)))
	for s in registry.SOURCES:
		out.append(_feed(s.name, [deliveries.get(s.delivery).folder], os.path.join(open_dir, "network-feeds", s.feed)))
	positions = _load(os.path.join(open_dir, "positions", "index.json"))
	for name, files in (("itu", ("itu.xlsx", "itu-filings.json")), ("celestrak", ("celestrak-geo.json", "geo-objects.json"))):
		paths = [p for p in (os.path.join(open_dir, "positions", n) for n in files) if os.path.isfile(p)]
		about = positions.get(name)
		out.append(_file(name, ["satellites"], paths[0] if paths else "",
			_day(about.get("fetched") if isinstance(about, dict) else None)))
	return out


def _text(path):
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			return f.read().strip()
	except (OSError, ValueError):
		return ""


def finish(results, open_dir, feeds_dir):
	"""Complete run.json of a results folder in the layout of the branch. -> the data."""
	started = read(results)
	data = {**(started if started.get("generated") else stamp()), "lists": lists_of(results),
		"sources": sources_of(open_dir, feeds_dir)}
	_save(layout.find(results, NAME), data)
	return data


def main(argv):  # NOSONAR - always 0: this is the exit code of the command, a mistake is an exception
	parser = argparse.ArgumentParser(prog="dvbgen run-info")
	parser.add_argument("what", choices=("start", "finish"))
	parser.add_argument("out")
	parser.add_argument("--open", default="open")
	parser.add_argument("--feeds", default="inputs/feeds")
	a = parser.parse_args(argv)
	if a.what == "start":
		data = stamp()
		_save(os.path.join(a.out, NAME), data)
		print(f"{data['generated']}, commit {data['commit'] or 'unknown'}, run {data['run'] or 'by hand'}")
		return 0
	data = finish(a.out, a.open, a.feeds)
	missing = sorted({s["name"] for s in data["sources"] if s.get("state") == NOT_DELIVERED})
	print(f"{len(data['lists'])} lists, {len(data['sources']) - len(missing)} sources read"
		+ (f", not delivered: {', '.join(missing)}" if missing else ""))
	return 0
