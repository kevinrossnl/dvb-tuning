#!/usr/bin/env python3
"""Whether a results run has code that no published run had, so publishing waits for the fast tests.

	push_touches_code.py check [REF]     -> prints code=true or code=false (for $GITHUB_OUTPUT)

A run publishes only after its tests passed, or without tests when its code is the code of the last publication. So
the commit whose code metadata/run.json (dvbgen/run_info.py) of the results branch names always has tested code. check compares the files
of HEAD with that commit (REF: the results branch, default origin/results) and does not look at what started the run:
code with a red test is tested again by every later run, also by one that a feed, a merged scan or the schedule starts,
until it passes. Code is every path outside inputs/ and curated/ (the generator, the scripts, the workflows, the
tests). Without an answer (no results branch yet, no commit in it, a commit that is gone) it is true: test rather than
guess.
"""
import json
import re
import subprocess
import sys

DATA = ("inputs/", "curated/")
RUN = "metadata/run.json"


def _git(*args):
	"""The output of a git command, None when it fails."""
	r = subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)  # NOSONAR - the branch comes from the workflow, the commit is checked to be 40 hex digits; no shell
	return r.stdout.decode("utf-8", "surrogateescape") if r.returncode == 0 else None


def _commit(ref, field):
	try:
		commit = json.loads(_git("show", f"{ref}:{RUN}") or "")[field]
	except (ValueError, KeyError, TypeError):
		return None
	return commit if isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit) else None


def published_code(ref):
	"""The commit whose code made the results on ref, None when they do not say (a run of before the field "code")."""
	return _commit(ref, "code")


def published_commit(ref):
	"""The same, for a run without the field its commit of main: then the code was of that commit too."""
	return published_code(ref) or _commit(ref, "commit")


def code_files(commit):
	"""The files of the code that differ between the commit and HEAD, None when they can not be compared."""
	# the files of both, not the commits between them; no renames: both names of a moved file count
	changed = _git("diff", "--name-only", "--no-renames", "-z", commit, "HEAD", "--")
	return None if changed is None else [path for path in changed.split("\0") if path and not path.startswith(DATA)]


def untested(ref):
	"""-> (whether HEAD has code that was not published before, the reason)."""
	commit = published_commit(ref)
	if commit is None:
		return True, f"{ref} does not say which commit was published"
	code = code_files(commit)
	if code is None:
		return True, f"the published commit {commit} can not be compared"
	if code:
		return True, f"{len(code)} files of the code differ from the published commit {commit}"
	return False, f"the same code as the published commit {commit}"


def main(argv):
	if argv[:1] == ["check"] and len(argv) <= 2:
		answer, why = untested(argv[1] if len(argv) == 2 else "origin/results")
		print("code=" + ("true" if answer else "false"))
		print(why, file=sys.stderr)
	else:
		sys.exit(__doc__)


if __name__ == "__main__":
	main(sys.argv[1:])
