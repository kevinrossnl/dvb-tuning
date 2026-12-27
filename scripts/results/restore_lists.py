#!/usr/bin/env python3
"""Start a run from lists of the history branch instead of the last published ones (docs/maintainers/runbook.md, "Put a list
of before back"; the input "restore" of the results workflow).

	restore_lists.py "COMMIT [LIST ...]" OPEN_DIR

COMMIT: a commit of the history branch (at least 7 digits); LIST: satellites, cables, terrestrial or atsc (default: all of them).
Run it after the steps that read the previous output into OPEN_DIR. The list of that commit becomes the previous version:

- a line the published list lost, and the list of the commit has, is back. When its sources do not have it any more it leaves after
  its days, as always; the days start again;
- a line that is only in the published list leaves at once, unless enough sources have it: repair the cause first;
- the check "not too different from the previous version" compares with the list of the commit.

The published list stays in OPEN_DIR as published.xml or published-<list>.xml: what changed for users is against that one.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import deliveries, layout  # noqa: E402

BRANCH = "refs/heads/history"


def git(*args):
	return subprocess.run(["git", *args], capture_output=True)  # NOSONAR - fixed arguments and a checked commit; no shell


def parse(text):
	"""-> (commit, [list]); ValueError for anything else."""
	commit, *lists = text.split() or [""]
	if not re.fullmatch(r"[0-9a-f]{7,40}", commit):
		raise ValueError(f"{commit!r} is no commit of the history branch: give at least its first 7 digits")
	unknown = [k for k in lists if k not in deliveries.FOLDERS]
	if unknown:
		raise ValueError(f"no such list: {', '.join(unknown)} (one of {', '.join(deliveries.FOLDERS)})")
	return commit, lists or list(deliveries.FOLDERS)


def names(kind):
	"""(previous, published) list in OPEN_DIR, as the steps of the workflow and compare.sh name them."""
	return ("previous.xml", "published.xml") if kind == "satellites" else (f"previous-{kind}.xml", f"published-{kind}.xml")


def restore(text, folder):
	"""-> what was done, one line per list."""
	commit, lists = parse(text)
	# every commit of the branch: the steps before have fetched only its newest one (fetch_branch.sh)
	if git("fetch", "-q", "--depth=2147483647", "origin", BRANCH).returncode:
		raise ValueError("the history branch can not be read")
	if git("merge-base", "--is-ancestor", commit, "FETCH_HEAD").returncode:
		raise ValueError(f"{commit} is no commit of the history branch")
	found = {}
	for kind in lists:
		got = git("show", f"{commit}:{layout.place(kind + '.xml')}")
		if got.returncode or not got.stdout.strip():
			raise ValueError(f"commit {commit} has no {kind}.xml")
		found[kind] = got.stdout
	for kind, data in found.items():
		previous, published = (os.path.join(folder, n) for n in names(kind))
		if os.path.exists(previous):
			os.replace(previous, published)
		Path(previous).write_bytes(data)
		Path(folder, f"{kind}-retention.json").unlink(missing_ok=True)  # the days of the published list
	return [f"{kind}.xml: this run starts from the list of {commit}" for kind in found]


def main(argv):
	if len(argv) != 2:
		print(__doc__, file=sys.stderr)
		return 2
	try:
		print("\n".join(restore(*argv)))
	except ValueError as e:
		print(f"::error::{e}; nothing is restored and nothing is published")
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
