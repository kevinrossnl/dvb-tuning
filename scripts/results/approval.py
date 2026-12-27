#!/usr/bin/env python3
"""New code changes the published lists only after a maintainer approved it (docs/how-it-works/results-and-branches.md,
"New code and results-dev").

	approval.py plan [--approve]            -> published=<commit> or published= (for $GITHUB_OUTPUT)
	approval.py compare NEW OLD OUT [--own-curated]
	                                        -> hold=true or hold=false (for $GITHUB_OUTPUT)
	approval.py failed OUT                  -> the same, when the code published last could not make its lists

plan names the commit whose code the results branch was made with, when this checkout has other code: the workflow then
makes the lists a second time with that code and the data of now (published_code.sh). Empty: nothing to compare, because the code
is the same, there is no publication that says its code yet, or --approve: a maintainer approved the code of results-dev and
this checkout still has exactly that code. Code that came after it was seen by nobody, so it is compared again.
It reads refs/approval/results and refs/approval/results-dev, which the workflow fetched.

compare reads the four lists of enigma2 in both folders, without their comments (time, commit). Different lists are held
back: the new ones go to results-dev, the ones of the code published last to results. OUT gets README.md (the text of the
issue) and a <list>.diff per list. --own-curated: the code published last could only work with its own curated/, so the
differences are also those of curated/; the text says so. Before the launch (curated/launch.json "pre_launch": true) nothing is held back,
the differences are only shown.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts" / "checks")]
import previous  # noqa: E402
import push_touches_code  # noqa: E402
from dvbgen import deliveries  # noqa: E402

RESULTS, DEV = "refs/approval/results", "refs/approval/results-dev"
COMMENT = re.compile(r"<!--.*?-->\n?", re.S)


def _git(*args):
	return subprocess.run(["git", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)


def _there(commit):
	"""Whether the commit is in this checkout, after fetching it when it is not (the checkout has only the newest)."""
	return any(_git(*args).returncode == 0 and _git("cat-file", "-e", f"{commit}^{{commit}}").returncode == 0
		for args in (("cat-file", "-e", f"{commit}^{{commit}}"), ("fetch", "-q", "--depth", "1", "origin", commit)))


def plan(approve):
	"""-> (the commit to compare with or "", the reason)."""
	commit = push_touches_code.published_code(RESULTS)
	if commit is None:
		return "", "no publication that says its code yet: nothing to compare with"
	if not _there(commit):
		if approve:
			return "", f"approved; the code published last ({commit}) is gone"
		raise SystemExit(f"::error::the code published last ({commit}) can not be fetched; start the run by hand with "
			"approve to publish without the comparison")
	if not push_touches_code.code_files(commit):
		return "", f"the same code as published last ({commit})"
	if approve:
		dev = push_touches_code.published_code(DEV)
		if dev and _there(dev) and push_touches_code.code_files(dev) == []:
			return "", f"approved: the code of results-dev ({dev})"
		print("::warning::not approved: main has other code than results-dev was made with. Look at the new results-dev "
			"and approve again", file=sys.stderr)
	return commit, f"other code than published last ({commit})"


def _text(path):
	"""A list without its comments; "" when this run has none."""
	return COMMENT.sub("", path.read_text(encoding="utf-8")) if path.is_file() else ""


def differences(new, old, out):
	"""[(name of the list, lines gone, lines new)] of the lists that differ; a .diff of each in out."""
	found = []
	for d in deliveries.DELIVERIES:
		texts = [_text(Path(folder) / d.filename) for folder in (old, new)]
		if texts[0] == texts[1]:
			continue
		names = [out / f"{d.folder}.{which}" for which in ("published", "new")]
		for name, text in zip(names, texts):
			name.write_text(text, encoding="utf-8")
		r = subprocess.run(["diff", "-u", "--label", "published code", "--label", "new code", *map(str, names)],
			stdout=subprocess.PIPE, check=False)
		for name in names:
			name.unlink()
		(out / f"{d.folder}.diff").write_bytes(r.stdout)
		lines = r.stdout.decode("utf-8", "replace").splitlines()[2:]
		found.append((d.filename, sum(x.startswith("-") for x in lines), sum(x.startswith("+") for x in lines)))
	return found


HOW = """
**To approve:** look at the branch `results-dev`, then start the workflow `results` by hand on `main` with *approve*. Did a list
change a lot, then tick *force* as well. **Not right:** repair or revert the code on `main`; the next run compares again.

The run has the differences line by line in its artifact `results-dev`, folder `approval/`.
"""


def write(out, found, hold=True, own_curated=False):
	"""README.md in out: the text of the issue, or before the launch (hold False) of the summary only. found: differences(),
	None when the published code failed."""
	if found is None:
		text = "The code published last can not read the data of now, so there is nothing to compare the new code with."
		if hold:
			text += (" The branch `results` **stays as it is, also without the new data**, until the new code is approved or "
				"repaired.")
		text += "\n"
	else:
		text = "With the same data the new code on `main` makes other lists than the code published last."
		if hold:
			text += " `results` still gets the lists of the code published last, with the new data."
		if own_curated:
			text += ("\n\nThe code published last can not read `curated/` of now. It worked with its own `curated/`, so the changes "
				"of `curated/` are among the differences" + (" and wait as well." if hold else "."))
		text += ("\n\n| List | Lines gone | Lines new |\n|---|---|---|\n"
			+ "".join(f"| `{name}` | {gone} | {new} |\n" for name, gone, new in found))
	text += HOW if hold else "\nNothing waits: the project is not public yet, so this run publishes the lists of the new code.\n"
	(out / "README.md").write_text(text, encoding="utf-8")
	return text


def decide(out, found, own_curated=False):
	"""The outputs of the step: whether the new lists are held back."""
	out.mkdir(parents=True, exist_ok=True)
	if found == []:
		print("hold=false")
		print("the new code makes the same lists: approved", file=sys.stderr)
		return
	hold = not previous.pre_launch()
	text = write(out, found, hold, own_curated)
	print(f"hold={'true' if hold else 'false'}")
	print(text, file=sys.stderr)
	if not hold:
		print("::notice::the new code makes other lists than the code published last; published, because the project is not "
			"public yet (curated/launch.json pre_launch)", file=sys.stderr)


def main(argv):
	if argv in (["plan"], ["plan", "--approve"]):
		commit, why = plan(len(argv) == 2)
		print(f"published={commit}")
		print(why, file=sys.stderr)
	elif argv[:1] == ["compare"] and (len(argv) == 4 or argv[4:] == ["--own-curated"]):
		out = Path(argv[3])
		out.mkdir(parents=True, exist_ok=True)
		decide(out, differences(argv[1], argv[2], out), len(argv) == 5)
	elif argv[:1] == ["failed"] and len(argv) == 2:
		decide(Path(argv[1]), None)
	else:
		sys.exit(__doc__)


if __name__ == "__main__":
	main(sys.argv[1:])
