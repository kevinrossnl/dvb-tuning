#!/usr/bin/env python3
"""The code coverage of main, to compare a run of tests.yml with (tests/README.md "Coverage").

	coverage_baseline.py OUT.json

Writes the total of the newest successful run of tests.yml on main (the artifact coverage-total, saved by the Python
3.14 job of every main run that passed, 90 days) to OUT.json. Uses GITHUB_TOKEN (actions: read), GITHUB_REPOSITORY,
GITHUB_API_URL and GITHUB_RUN_ID (the run itself is skipped). Never fails a run: without a token, without such an
artifact or when GitHub can not be reached it writes nothing, says why on stderr and exits 0; coverage_summary.py
--baseline then says there is nothing to compare with.

Why an artifact and not a file in git: a file in git has to be committed after every main run (a bot commit per push,
a race with other pushes) and goes stale when that commit fails; the artifact is written by the run that measured it,
only when its tests passed, and needs no write rights.
"""
import io
import json
import os
import sys
import urllib.request
import zipfile

NAME = "coverage-total"


def request(url, token):
	"""A request with the token as an unredirected header: urllib copies normal headers to a redirect, and the zip of an
	artifact is a redirect to a storage host that must not get the token."""
	req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "dvb-tuning-tests"})
	req.add_unredirected_header("Authorization", f"Bearer {token}")
	return req


def api(url, token):
	with urllib.request.urlopen(request(url, token), timeout=30) as r:
		return r.read()


def pick(artifacts, current_run=None):
	"""The newest artifact that has not expired, of a run on main of this repository (not a fork's branch called main),
	other than the current run."""
	ok = []
	for a in artifacts:
		run = a.get("workflow_run") or {}
		if a.get("expired") or a.get("name", NAME) != NAME or run.get("head_branch") != "main":
			continue
		if run.get("head_repository_id") != run.get("repository_id"):
			continue
		if current_run is not None and str(run.get("id")) == str(current_run):
			continue
		ok.append(a)
	return max(ok, key=lambda a: a.get("created_at", "")) if ok else None


def main(argv):
	if len(argv) != 1 or argv[0].startswith("-"):
		print(__doc__)
		return 2
	token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
	if not token or not repo:
		print("no coverage baseline: GITHUB_TOKEN or GITHUB_REPOSITORY is not set", file=sys.stderr)
		return 0
	base = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
	try:
		listing = json.loads(api(f"{base}/repos/{repo}/actions/artifacts?name={NAME}&per_page=100", token))
		found = pick(listing.get("artifacts") or [], os.environ.get("GITHUB_RUN_ID"))
		if found is None:
			print("no coverage baseline: no artifact coverage-total of a main run", file=sys.stderr)
			return 0
		with zipfile.ZipFile(io.BytesIO(api(found["archive_download_url"], token))) as z:
			data = json.loads(z.read(f"{NAME}.json"))
		float(data["percent_covered"])
	except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
		print(f"no coverage baseline: {e}", file=sys.stderr)
		return 0
	with open(argv[0], "w", encoding="utf-8") as f:
		json.dump(data, f)
	print(f"coverage baseline: {data['percent_covered']:.1f}% of main {str(data.get('sha', ''))[:7]}", file=sys.stderr)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
