#!/usr/bin/env python3
"""Open a GitHub issue for every position that had an active object in the previous position check and has none now.

Usage: satellites/position_issues.py PREVIOUS_POSITIONS_JSON CURRENT_POSITIONS_JSON --repo OWNER/REPO [--dry-run]

Information only: nothing in the output changes. One issue per position (label "position-check"); a position that
already has an open issue gets no second one. The token comes from the environment (GH_TOKEN). A missing or broken
file, or a run without CelesTrak data (status "unknown"), opens nothing. Never fails the run: problems are printed.
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from dvbgen.positions import NO_OBJECT, OK, degrees_label  # noqa: E402

LABEL = "position-check"
API = "https://api.github.com"


def marker(position):
	return f"<!-- position-check:{position} -->"


def lost(previous, current):
	"""Rows of the current check whose position had an active object (OK) before and has none now."""
	before = {r["position"]: r["status"] for r in previous.get("positions", [])}
	return [r for r in current.get("positions", []) if r["status"] == NO_OBJECT and before.get(r["position"]) == OK]


def issue_text(row, generated):
	title = f"Position check: no active object at {degrees_label(row['real'])} ({row['band']}) any more"
	itu = row.get("itu") or []
	body = "\n".join([
		marker(row["position"]),
		f"The position check of {generated} finds no active geostationary object within 0.3 degree of "
		f"{degrees_label(row['real'])} ({row['band']}, position {row['position']} in satellites.xml: {row['name']}). "
		"The previous run still found one.",
		"",
		f"- ITU filings within 0.5 degree: {len(itu)}" + (f" ({', '.join(sorted({f['name'] for f in itu})[:5])})" if itu else ""),
		"",
		"Information only: satellites.xml does not change because of this. The satellite may have moved, been retired "
		"or gone into an inclined orbit; CelesTrak may also have renamed or dropped the object for a while. Check the "
		"position in satellites-positions.md of the results branch and close this issue when it is explained.",
	])
	return title, body


def request(method, url, token, data=None, opener=urllib.request.urlopen):
	req = urllib.request.Request(url, method=method, data=json.dumps(data).encode() if data is not None else None,
		headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
			"User-Agent": "dvb-tuning position check"})
	with opener(req) as answer:
		text = answer.read()
		return json.loads(text) if text else None


def open_markers(repo, token, opener):
	found = set()
	for page in range(1, 11):
		issues = request("GET", f"{API}/repos/{repo}/issues?state=open&labels={LABEL}&per_page=100&page={page}", token,
			opener=opener) or []
		for issue in issues:
			body = issue.get("body") or ""
			for line in body.splitlines():
				if line.startswith("<!-- position-check:"):
					found.add(line.strip())
		if len(issues) < 100:
			break
	return found


def run(previous_path, current_path, repo, token, dry_run=False, opener=urllib.request.urlopen, out=print):
	try:
		with open(previous_path, encoding="utf-8") as file:
			previous = json.load(file)
		with open(current_path, encoding="utf-8") as file:
			current = json.load(file)
	except (OSError, ValueError) as error:
		out(f"no issues: positions not readable ({type(error).__name__})")
		return []
	rows = lost(previous, current)
	if not rows:
		out("no position lost its active object")
		return []
	if dry_run or not token:
		for row in rows:
			out("would open: " + issue_text(row, current.get("generated", ""))[0])
		return []
	opened = []
	try:
		existing = open_markers(repo, token, opener)
		try:
			request("POST", f"{API}/repos/{repo}/labels", token, {"name": LABEL, "color": "C5DEF5",
				"description": "Information from the position check"}, opener)
		except urllib.error.HTTPError:
			pass  # the label exists already
		for row in rows:
			if marker(row["position"]) in existing:
				out(f"already open: position {row['position']}")
				continue
			title, body = issue_text(row, current.get("generated", ""))
			request("POST", f"{API}/repos/{repo}/issues", token, {"title": title, "body": body, "labels": [LABEL]}, opener)
			out("opened: " + title)
			opened.append(row["position"])
	except (urllib.error.URLError, OSError, ValueError) as error:
		out(f"issues not (all) opened: {error}")
	return opened


def main(argv):
	args = [a for a in argv if not a.startswith("--")]
	repo = argv[argv.index("--repo") + 1] if "--repo" in argv else None
	if len(args) < 2 or not repo:
		print(__doc__)
		return 2
	args = [a for a in args if a != repo]
	run(args[0], args[1], repo, os.environ.get("GH_TOKEN", ""), "--dry-run" in argv)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
