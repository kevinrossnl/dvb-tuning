#!/usr/bin/env python3
"""The channel lists (settings) and dtv-scan-tables (cable, terrestrial and ATSC) for the comparison, every source asked at most once per MAX_AGE.

Usage: open_sources_cached.py OUT_DIR [--cache ZIP] [--new-cache ZIP] [--max-age HOURS]

--cache is raw-cache/open-sources.zip from the GitHub Actions cache of the workflows (never published): index.json,
settings/<maker>.lamedb and .json and
dtv-scan-tables/<dvb-c|dvb-t|atsc>/. index.json has "created" (the last download), "files" and per source (SOURCES)
{"fetched": when its files were downloaded, "attempted" and "error": a later download that failed}.

A source is asked again when its last download, also one that failed, is --max-age (default 24 h) old. Its files in the
cache are used until then and also after a download that failed, however old they are; the other
sources are not affected. A source this version fetches and the cache does not know yet waits until the cache is
that old as well. When something was asked, --new-cache gets a zip in the same layout, also when every download failed: so
the next run does not ask again. A source without a usable copy, in the download and in the cache, is left out; the
lines only it has then stay for a few days (dvbgen/retention.py).

What was downloaded is checked before it is used or cached. Without a usable file the download of that source counts as failed.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))  # the repository root
from dvbgen import download  # noqa: E402

UNPACKED_LIMIT = 256 * 1024 * 1024  # bytes of a cache zip, unpacked


def option(argv, name, default=None):
	if name in argv:
		i = argv.index(name)
		value = argv[i + 1]
		del argv[i:i + 2]
		return value
	return default


# What a cache made by this version holds. A cache of an older version (other files) is used until it is max-age old too:
# a change of this list is no reason to ask every source a second time within a day. What it does not hold is missing
# until then, as a file that could not be fetched.
FOLDERS = ("settings", "dtv-scan-tables")
FILES = [f"{folder}/*" for folder in FOLDERS]
# source (the names fetch_open_sources.sh takes) -> its file or folder
SOURCES = {name: name for name in FOLDERS}


def hours_since(text, now=None):
	"""Hours since an ISO time, None when it is none."""
	try:
		when = datetime.fromisoformat(text.replace("Z", "+00:00"))
	except (AttributeError, ValueError):
		return None
	if when.tzinfo is None:
		when = when.replace(tzinfo=timezone.utc)
	return ((now or datetime.now(timezone.utc)) - when).total_seconds() / 3600


def cache_index(path):
	"""index.json of a cache that can be used, else None."""
	if not path or not os.path.exists(path) or not zipfile.is_zipfile(path):
		return None
	with zipfile.ZipFile(path) as z:
		if "index.json" not in z.namelist():
			return None
		index = json.loads(z.read("index.json"))
	return index if isinstance(index, dict) and hours_since(index.get("created")) is not None else None


def cache_age_hours(path):
	index = cache_index(path)
	return None if index is None else hours_since(index["created"])


def states(index):
	"""{source: {"fetched" [, "attempted", "error"]}} of a cache. A cache from before the times per source, or a source it does
	not know: the time of the cache."""
	known = index.get("sources")
	known = known if isinstance(known, dict) else {}
	return {s: dict(known[s]) if isinstance(known.get(s), dict) else {"fetched": index["created"]} for s in SOURCES}


def due(state, max_age):
	"""Whether a source may be asked: its last download, also one that failed, is max_age hours old."""
	ages = [a for a in (hours_since(state.get(k)) for k in ("fetched", "attempted")) if a is not None]
	return not ages or min(ages) >= max_age


def extract(path, out):
	with zipfile.ZipFile(path) as z:
		infos = [i for i in z.infolist() if i.filename == "index.json" or i.filename.split("/")[0] in FOLDERS]  # nothing of an older version
		size = sum(info.file_size for info in infos)
		if size > UNPACKED_LIMIT:
			raise download.TooLarge(f"{path}: {size} bytes unpacked, more than {UNPACKED_LIMIT}")
		z.extractall(out, members=infos)
		return len([i for i in infos if not i.is_dir()])


def new_index(sources=None):
	index = {"created": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": "results workflow",
		"files": FILES}
	return {**index, "sources": sources} if sources else index


def write_zip(out, path, index=None):
	index = index or new_index()
	with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
		z.writestr("index.json", json.dumps(index, indent="\t"))
		for folder in FOLDERS:
			top = os.path.join(out, folder)
			for root, dirs, files in sorted(os.walk(top)) if os.path.isdir(top) else []:
				dirs.sort()
				for f in sorted(files):
					path = os.path.join(root, f)
					z.write(path, os.path.relpath(path, out).replace(os.sep, "/"))


def fetch(out, sources):
	"""Download these sources into out (fetch_open_sources.sh). -> exit code."""
	return subprocess.call(["sh", os.path.join(HERE, "fetch_open_sources.sh"), out, *sources])


def settings_problem(folder):
	"""Why the downloaded channel lists can not be used, or None."""
	names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
	for name in names:
		if name.endswith(".json"):
			with open(os.path.join(folder, name), encoding="utf-8") as f:
				error = json.load(f).get("error")
			if error:
				return str(error)
	return None if any(n.endswith(".lamedb") for n in names) else "not fetched"


def check_download(out, sources):
	"""Check what fetch() wrote into out. -> {source: why it can not be used}; the file of such a source is removed."""
	failed = {}
	for source in sources:
		path = os.path.join(out, SOURCES[source])
		if source == "settings":
			why = settings_problem(path)
		elif not os.path.exists(path):
			why = "not fetched"
		else:
			why = None if any(files for _, _, files in os.walk(path)) else "no files"
		if why:
			failed[source] = why
			if os.path.isfile(path):
				os.remove(path)
	return failed


def copy(source, src, dst):
	"""Copy the file or folder of a source from the folder src to dst, instead of what is there. -> False when src has none."""
	a, b = os.path.join(src, SOURCES[source]), os.path.join(dst, SOURCES[source])
	if not os.path.exists(a):
		return False
	if os.path.isdir(b):
		shutil.rmtree(b)
	os.makedirs(os.path.dirname(b), exist_ok=True)
	if os.path.isdir(a):
		shutil.copytree(a, b)
	else:
		shutil.copyfile(a, b)
	return True


def update(asked, state, tmp, old):
	"""Download the sources asked into the folder tmp. A source that failed gets its files from the folder old (the cache,
	None without one). state is brought up to date."""
	now = datetime.now(timezone.utc).isoformat(timespec="seconds")
	code = fetch(tmp, asked)
	failed = check_download(tmp, asked) if code == 0 else {s: f"the download stopped (exit code {code})" for s in asked}
	for source in asked:
		if source not in failed:
			state[source] = {"fetched": now}
			continue
		state[source] = {**state.get(source, {}), "attempted": now, "error": failed[source][:200]}
		if old and copy(source, old, tmp):
			print(f"open sources: {source}: {failed[source]}; using the copy of {state[source].get('fetched', 'before')}")
		else:
			print(f"open sources: {SOURCES[source]} left out ({failed[source]})")


def main(argv):  # NOSONAR - always 0: this is the exit code, and a source that failed is no failed step (its copy in the cache is used)
	cache = option(argv, "--cache")
	new_cache = option(argv, "--new-cache")
	max_age = float(option(argv, "--max-age", 24))
	out = argv[0]
	os.makedirs(out, exist_ok=True)
	index = cache_index(cache)
	state = states(index) if index else {}
	asked = [s for s in SOURCES if s not in state or due(state[s], max_age)]
	if not asked:
		n = extract(cache, out)
		print(f"open sources: using the cached download ({n} files, {hours_since(index['created']):.1f} h old; every source is "
			f"asked at most once per {max_age:g} h)")
		return 0
	print(f"open sources: {'cache is ' + format(hours_since(index['created']), '.1f') + ' h old' if index else 'no cache'}, "
		f"downloading {'everything' if len(asked) == len(SOURCES) else ', '.join(asked)}", flush=True)
	with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as old:
		if index:
			extract(cache, old)
		update(asked, state, tmp, old if index else None)
		for source in SOURCES:
			if source not in asked:
				copy(source, old, tmp)
		index = new_index(state)
		with open(os.path.join(tmp, "index.json"), "w", encoding="utf-8") as f:
			json.dump(index, f, indent="\t")
		shutil.copytree(tmp, out, dirs_exist_ok=True)
	if new_cache:
		write_zip(out, new_cache, index)
		print(f"open sources: new cache in {new_cache}")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
