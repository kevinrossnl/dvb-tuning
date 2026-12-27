#!/usr/bin/env python3
"""Fetch the lamedb of well-known enigma2 channel lists (settings) as open sources.

Usage: satellites/fetch_settings.py OUT_DIR

Writes OUT_DIR/settings/<maker>.lamedb and OUT_DIR/settings/<maker>.json ({"maker", "url", "commit", "date",
"fetched"} or {"maker", "url", "error"}). A list that can not be fetched is noted in its .json and never fails the run.
Every list is one file of its public repository, fetched with one request (at most once per 24 hours through the cache
of open_sources_cached.py). Which lists take part in the comparison, and with which weight, is decided in
scripts/results/compare.sh; see docs/how-it-works/ for the licences.
"""
import json
import os
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import download as limits  # noqa: E402

AGENT = "dvb-tuning (enigma2 satellites.xml; one request per list, at most once a day)"
MAX_BYTES = 8 * 1024 * 1024

# maker -> where its lamedb lives. The variant with the most positions (the motor/rotating list) is used.
SETTINGS = {
	"openpli-community": {
		"url": "https://gitlab.openpli.org/openpli/hanssettings/-/raw/master/e2_hanssettings_9e_13e_19e_23e_28e_AND_rotating/lamedb",
		"commits": "https://gitlab.openpli.org/api/v4/projects/openpli%2Fhanssettings/repository/commits?per_page=1&path="
			+ urllib.parse.quote("e2_hanssettings_9e_13e_19e_23e_28e_AND_rotating/lamedb", safe=""),
		"kind": "gitlab",
	},
}


def get(url, limit=MAX_BYTES):
	"""Bytes of url: https only, at most limit bytes (dvbgen/download.py)."""
	return limits.get(url, limit, {"User-Agent": AGENT}, 60)


def last_commit(kind, url, getter=get):
	"""(commit, date) of the last change of the file, or ("", "") when the API does not answer."""
	try:
		answer = json.loads(getter(url, 1024 * 1024))
		if not answer:
			return "", ""
		c = answer[0]
		if kind == "gitlab":
			return c.get("short_id", ""), c.get("committed_date", "")
		return c.get("sha", "")[:7], c.get("commit", {}).get("committer", {}).get("date", "")
	except Exception:
		return "", ""


def looks_like_lamedb(data):
	head = data[:64].decode("utf-8", "replace")
	return head.startswith("eDVB services /4/") or head.startswith("eDVB services /5/")


def fetch(maker, info, out, getter=get):
	meta = {"maker": maker, "url": info["url"]}
	try:
		data = getter(info["url"])
		if not looks_like_lamedb(data):
			raise ValueError("not an enigma2 lamedb")
		with open(os.path.join(out, maker + ".lamedb"), "wb") as f:
			f.write(data)
		meta["commit"], meta["date"] = last_commit(info["kind"], info["commits"], getter)
		meta["fetched"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
		print(f"settings {maker}: {len(data) // 1024} KB" + (f", last changed {meta['date']}" if meta["date"] else ""))
	except Exception as e:
		meta["error"] = str(e) or type(e).__name__
		print(f"settings {maker}: not fetched ({meta['error']})")
	with open(os.path.join(out, maker + ".json"), "w") as f:
		json.dump(meta, f, indent="\t")
	return "error" not in meta


def main(argv, getter=get):
	if not argv:
		print(__doc__)
		return 2
	out = os.path.join(argv[0], "settings")
	os.makedirs(out, exist_ok=True)
	for maker, info in SETTINGS.items():
		fetch(maker, info, out, getter)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
