#!/usr/bin/env python3
"""The sources of the position check (dvbgen/positions.py), downloaded at most once per MAX_AGE each.

Usage: satellites/positions_sources_cached.py OUT_DIR [--cache ZIP] [--new-cache ZIP] [--reference JSON] [--new-reference JSON]

- itu.xlsx: the annexes of the ITU BR report to UN-COPUOS STSC (sheet "Annex 1A GSO"), at most once per 30 days. The
  newest year that exists is taken (this year, else the two years before).
- celestrak-geo.json: CelesTrak GP data of the active geosynchronous objects, at most once per 24 hours (CelesTrak
  updates every 2 hours and asks to download only what is needed). Any answer but HTTP 200 is not retried.
- index.json: per source the download date, the file name and any error.

--cache is the zip of the downloaded files (raw-cache/positions-sources.zip, kept in the GitHub Actions cache of the
workflows, never in a branch; same layout). Fresh files come from it; a stale or missing source is downloaded; when
that fails the older cached file is used (its date stays in index.json) or the source is left out. --new-cache gets a
zip when something was downloaded or a download failed (a failed source is not tried again within 24 hours).

--reference is positions/positions-reference.json of the public cache branch: only the derived lists
(dvbgen/positions.py derive_reference: the ITU filings and the geostationary objects, no downloaded file) with the
download dates. When the Actions cache lost a file, the dates of the reference still hold (ITU is not asked again
within 30 days, CelesTrak not within 24 hours) and its derived list is written instead (itu-filings.json,
geo-objects.json); it is also the fallback when a download fails. --new-reference gets the reference of this run when
it differs from --reference.

Never fails the run: the position check is information only.
"""
import json
import os
import sys
import urllib.error
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import download as limits  # noqa: E402
from dvbgen import positions  # noqa: E402

USER_AGENT = "dvb-tuning position check (https://github.com/kevinrossnl/dvb-tuning)"
ITU_URL = "https://www.itu.int/en/ITU-R/space/snl/SNLReport/SNS-ref-list-{year}-annexes.xlsx"
CELESTRAK_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=geo&FORMAT=json"
MAX_AGE_HOURS = {"itu": 30 * 24, "celestrak": 24}
RETRY_HOURS = 24  # after a failed download (CelesTrak: do not retry a refusal)
FILES = {"itu": "itu.xlsx", "celestrak": "celestrak-geo.json"}
DERIVED = {"itu": "itu-filings.json", "celestrak": "geo-objects.json"}  # from the reference, when the raw file is missing
MIN_GEO_OBJECTS = 200  # CelesTrak's GROUP=geo has about 600 active objects; fewer than this is a broken answer
MAX_BYTES = 64 * 1024 * 1024  # per download (the ITU annexes are a few MB, CelesTrak about 1 MB)


def option(argv, name, default=None):
	if name in argv:
		i = argv.index(name)
		value = argv[i + 1]
		del argv[i:i + 2]
		return value
	return default


def download(url, timeout=60):
	"""Bytes of url (https only, at most MAX_BYTES: dvbgen/download.py); raises on anything but HTTP 200."""
	return limits.get(url, MAX_BYTES, {"User-Agent": USER_AGENT}, timeout)


def fetch_itu(now, get):
	errors = []
	for year in (now.year, now.year - 1, now.year - 2):
		url = ITU_URL.format(year=year)
		try:
			data = get(url)
		except (urllib.error.URLError, OSError) as error:
			errors.append(f"{year}: {getattr(error, 'code', None) or type(error).__name__}")
			continue
		if data[:2] == b"PK":
			return data, f"SNS-ref-list-{year}-annexes.xlsx"
		errors.append(f"{year}: not an xlsx")
	raise OSError("no ITU annexes found (" + ", ".join(errors) + ")")


def fetch_celestrak(now, get):
	data = get(CELESTRAK_URL)
	objects = json.loads(data)
	if not isinstance(objects, list):
		raise ValueError("unexpected answer")
	# An empty (or nearly empty) answer is no valid list of the geostationary belt; the copy of before is kept
	if len(objects) < MIN_GEO_OBJECTS:
		raise ValueError(f"only {len(objects)} objects, at least {MIN_GEO_OBJECTS} expected")
	return data, "GROUP=geo"


FETCH = {"itu": fetch_itu, "celestrak": fetch_celestrak}


def age_hours(entry, now):
	try:
		when = datetime.fromisoformat(entry["fetched"].replace("Z", "+00:00"))
	except (AttributeError, KeyError, TypeError, ValueError):
		return None
	return (now - (when if when.tzinfo else when.replace(tzinfo=timezone.utc))).total_seconds() / 3600


def read_cache(path):
	"""(index, {file name: bytes}) of a cache zip; empty when missing or broken."""
	if not path or not os.path.exists(path) or not zipfile.is_zipfile(path):
		return {}, {}
	with zipfile.ZipFile(path) as z:
		names = set(z.namelist())
		index = json.loads(z.read("index.json")) if "index.json" in names else {}
		return index, {n: z.read(n) for n in FILES.values() if n in names}


def read_reference(path):
	"""The reference of the cache branch, or {} when missing or not readable."""
	if not path or not os.path.exists(path):
		return {}
	try:
		with open(path, encoding="utf-8") as file:
			ref = json.load(file)
	except (OSError, ValueError):
		return {}
	return ref if isinstance(ref, dict) and ref.get("format") == positions.REFERENCE_FORMAT else {}


def _later(a, b):
	"""The later of two ISO times (either may be None)."""
	return max((t for t in (a, b) if t), default=None)


def run(out, cache=None, new_cache=None, now=None, get=download, reference=None, new_reference=None):
	now = now or datetime.now(timezone.utc)
	os.makedirs(out, exist_ok=True)
	index, files = read_cache(cache)
	old_ref = read_reference(reference)
	ref_index = old_ref.get("index", {}) if isinstance(old_ref.get("index"), dict) else {}
	derived = {}  # key -> derived list of the reference, for a source whose downloaded file is not in the Actions cache
	changed = False
	for key, name in FILES.items():
		entry = dict(index.get(key, {}))
		if name not in files and isinstance(old_ref.get(key), dict):
			entry, derived[key] = dict(ref_index.get(key, {})), old_ref[key]  # the dates of the reference hold
		attempted = _later(entry.get("attempted"), ref_index.get(key, {}).get("attempted"))
		if attempted and attempted != entry.get("attempted"):
			entry["attempted"] = attempted
			entry.setdefault("last_error", ref_index.get(key, {}).get("last_error", "not downloaded"))
		entry.pop("error", None)
		entry.pop("note", None)
		have = name in files or key in derived
		age = age_hours(entry, now) if have else None
		tried = age_hours({"fetched": entry.get("attempted")}, now)
		if age is not None and age < MAX_AGE_HOURS[key]:
			if name not in files:
				entry["note"] = f"derived list of {entry['fetched'][:10]} (the downloaded file is not in the cache)"
			print(f"{key}: {'cache' if name in files else entry['note']}, {age:.0f} h old (downloaded at most once per {MAX_AGE_HOURS[key]} h)")
		elif tried is not None and tried < RETRY_HOURS:
			entry["error"] = entry.get("last_error", "not downloaded") + f"; not tried again within {RETRY_HOURS} h"
			print(f"{key}: {entry['error']}")
		else:
			try:
				files[name], label = FETCH[key](now, get)
				derived.pop(key, None)
				entry = {"fetched": now.isoformat(timespec="seconds"), "file": label}
				changed = True
				print(f"{key}: downloaded ({len(files[name])} bytes)")
			except Exception as error:  # information only: never stop the run
				reason = f"not downloaded: {getattr(error, 'code', None) or error}"
				if name in files:
					reason += f"; using the copy of {entry['fetched'][:10]}"
				elif key in derived and entry.get("fetched"):
					reason += f"; using the derived list of {entry['fetched'][:10]}"
				entry["error"] = reason
				entry["last_error"], entry["attempted"] = entry["error"], now.isoformat(timespec="seconds")
				changed = True  # the attempt is saved, so a refusing server is not asked again on every run
				print(f"{key}: {entry['error']}")
		index[key] = entry
		if name in files:
			with open(os.path.join(out, name), "wb") as file:
				file.write(files[name])
		elif key in derived:
			with open(os.path.join(out, DERIVED[key]), "w", encoding="utf-8") as file:
				json.dump(derived[key], file, indent="\t")
	with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as file:
		json.dump(index, file, indent="\t")
	if changed and new_cache and files:
		with zipfile.ZipFile(new_cache, "w", zipfile.ZIP_DEFLATED) as z:
			z.writestr("index.json", json.dumps(index, indent="\t"))
			for name, data in files.items():
				z.writestr(name, data)
	if new_reference:
		write_reference(out, files, derived, index, old_ref, new_reference)
	return index


def write_reference(out, files, derived, index, old_ref, path):
	"""The derived lists of this run (from the downloaded files, else carried over from the old reference) with the
	dates, into path when they differ from the old reference. A file that can not be read keeps the old list."""
	ref = positions.derive_reference(index={k: {f: v for f, v in e.items() if f != "note"} for k, e in index.items()})
	for key, name in FILES.items():
		try:
			if name in files:
				ref[key] = (positions.derive_itu if key == "itu" else positions.derive_objects)(os.path.join(out, name))
				continue
		except Exception as error:  # a broken download never stops the run
			print(f"{key}: no derived list ({type(error).__name__})")
		if key in derived:
			ref[key] = derived[key]
		elif isinstance(old_ref.get(key), dict):
			ref[key] = old_ref[key]
	if ref == old_ref:
		print("positions reference unchanged")
		return
	with open(path, "w", encoding="utf-8") as file:
		json.dump(ref, file, indent="\t", ensure_ascii=False)
		file.write("\n")
	print(f"positions reference: {path}")


def main(argv):
	cache = option(argv, "--cache")
	new_cache = option(argv, "--new-cache")
	reference = option(argv, "--reference")
	new_reference = option(argv, "--new-reference")
	run(argv[0] if argv else "positions", cache, new_cache, reference=reference, new_reference=new_reference)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
