"""The test overview, from docs/maintainers/testing-matrix.json: the short tables in docs/maintainers/testing.md, and the full
tables for the results branch (reports/testing-matrix*.md).

python3 scripts/docs/testing_matrix.py                write testing.md and testing-matrix-versions.json
python3 scripts/docs/testing_matrix.py --check        only check that they are current (tests/workflows/test_testing_matrix.py)
python3 scripts/docs/testing_matrix.py --stale        the cells to test again (🕓), as JSON (--text: one line per cell)
python3 scripts/docs/testing_matrix.py --reports DIR  the full tables in DIR/reports/ (more than one DIR: in each); needs no git

🕓, 📦🕓 and ❔ are never written in the JSON: a cell stays "box" or "rootfs" there. This script works out from git whether a test
ran with a version older than the last commit that changed the code of its row ("sources" of the table or the row, Markdown files
left out). The version of a test is the "commit" of its evidence; an empty commit means not known, which gives ❔. This needs the
full git history (a shallow clone is refused, see --no-git).

testing-matrix-versions.json keeps, per tested commit, the sources that did not change since. --reports reads the ages from it,
as the tests keep it current. It also counts for a commit that is not in the history (a repository that began again with one
commit), for as long as the sources are still those of the first commit. A commit that is in neither is a mistake.

A cell names evidence (B, K, C, S: receiver tests, known problems, automated tests, checks; R: a run in a container
of the image rootfs) and needs (N...: what the test farm lacks, listed in "needs"). 📦 ("rootfs:R1", other evidence
of the cell may stay after it) is a run in the image rootfs; a ✅ cell may name an R run next to its box tests ("box:B5,R3"),
which the page shows only once the box test is 🕓 and the R run is current ("🕓 B5 · 📦 R3", counted as 🕓). 🧰 ("needs:N1") can
not be tested with the test farm as it is; a ❌ or 🧪 cell may also name a need ("untested:N10"): it can be tested once the need
is available.
What was bought or ordered, and when it arrives, is not written here (only in the private notes): until a need is
available its state is "needed".
"""
import argparse
import copy
import json
import posixpath
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "docs" / "maintainers" / "testing-matrix.json"
VERSIONS = Path("docs") / "maintainers" / "testing-matrix-versions.json"  # in the repository
OVERVIEW = ROOT / "docs" / "maintainers" / "testing.md"
BEGIN = "<!-- BEGIN generated: python3 scripts/docs/testing_matrix.py -->"
END = "<!-- END generated -->"
REPOSITORY = "https://github.com/kevinrossnl/dvb-tuning"
ON_MAIN = REPOSITORY + "/blob/main/docs/maintainers/"  # the pages on the results branch link to the docs with full addresses
ON_RESULTS = REPOSITORY + "/blob/results/reports/"
INDEX = "testing-matrix.md"  # the page of reports/ with the counts and the links to the other tables

STATUSES = {
	"box": ("✅", "tested on a real receiver (or a real run on GitHub), with the current code"),
	"noversion": ("❔", "tested on a receiver, but the version was not written down: it may be older than the current code"),
	"stale": ("🕓", "tested on a receiver, but with an older version than the current code: needs a retest"),
	"rootfs": ("📦", "tested in a container of the image rootfs (QEMU): the image's own shell, BusyBox, Python, opkg and OpenSSL, with fixtures of real boxes instead of tuners; no enigma2 screens, tuners or standby"),
	"oldrootfs": ("📦🕓", "tested in such a container, but with an older or unknown version"),
	"ci": ("🧪", "only automated tests: CI with stand-ins, fixtures or a fake root, or a check with the real program without a tuner; where the evidence says so, only a code review"),
	"issue": ("⚠️", "tested, known problem"),
	"needs": ("🧰", "can not be tested with the test farm as it is: something is needed (N..., see \"What is needed\")"),
	"untested": ("❌", "not tested"),
	"na": ("n/a", "does not apply"),
}
ORDER = ["box", "noversion", "stale", "rootfs", "oldrootfs", "ci", "issue", "needs", "untested", "na"]
NEED = re.compile(r"N(\d+|-[A-Z0-9]+)")  # the id of a need: N1, N2, ... or a name such as N-APSK
NEED_STATES = {
	"needed": "needed",
	"waiting": "waiting for a decision",
	"available": "available",
}
CAN_NOT = ("needed", "waiting")  # a 🧰 cell names at least one need in one of these states
WORKED_OUT = ("noversion", "stale", "oldrootfs")  # never written in the JSON
REAL = ("box", "noversion", "stale", "issue")  # it ran on a receiver
JSON_STATUSES = [s for s in ORDER if s not in WORKED_OUT]
NOT_CODE = ":(exclude,glob)**/*.md"  # a change of a README or other Markdown file does not age a test
WORKTREE = "working tree"  # sources changed but not committed yet: newer than any test


class Git:
	"""The git history that ages the receiver tests; None-safe answers, cached (one run asks the same paths often)."""

	def __init__(self, root=ROOT):
		self.root = Path(root)
		self._last = {}
		self._fresh = {}
		self._known = {}
		self._since = {}
		self._first = None
		file = self.root / VERSIONS
		self.recorded = load(file) if file.exists() else {}  # commit -> the sources unchanged since that test

	def run(self, *args, check=True):
		r = subprocess.run(["git", "-C", str(self.root)] + list(args), capture_output=True, text=True)
		if check and r.returncode != 0:
			raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
		return r

	def why_not(self):
		"""Why the history can not be used (empty: it can)."""
		try:
			r = self.run("rev-parse", "--is-inside-work-tree", "--is-shallow-repository", check=False)
		except OSError:
			return "git is not installed"
		if r.returncode != 0:
			return "not a git checkout"
		if r.stdout.split()[-1] == "true":
			return "a shallow clone (git fetch --unshallow, or fetch-depth: 0 in the workflow)"
		return ""

	def head(self):
		return self.run("rev-parse", "HEAD").stdout.strip()

	def resolve(self, commit):
		r = self.run("rev-parse", "--verify", "-q", commit + "^{commit}", check=False)
		return r.stdout.strip() if r.returncode == 0 else None

	def is_ancestor(self, older, newer):
		return self.run("merge-base", "--is-ancestor", older, newer, check=False).returncode == 0

	def known(self, commit):
		"""Is the commit in the history of HEAD? (No: another branch, or from before the first commit.)"""
		if commit not in self._known:
			self._known[commit] = self.resolve(commit) is not None and self.is_ancestor(commit, "HEAD")
		return self._known[commit]

	def first_commits(self):
		if self._first is None:
			self._first = self.run("rev-list", "--max-parents=0", "HEAD").stdout.split()
		return self._first

	def last_change(self, paths):
		"""The last commit that changed the paths (Markdown left out), WORKTREE when they have changes that are not
		committed, None when no commit touched them."""
		key = tuple(paths)
		if key not in self._last:
			spec = ["--"] + list(paths) + [NOT_CODE]
			if self.run("diff", "--quiet", "HEAD", *spec, check=False).returncode != 0:
				self._last[key] = WORKTREE
			else:
				self._last[key] = self.run("log", "-1", "--format=%H", "HEAD", *spec).stdout.strip() or None
		return self._last[key]

	def fresh(self, commit, paths):
		"""Did the test of this commit run with the current code of the paths?"""
		change = self.last_change(paths)
		if change is None:
			return True
		if change == WORKTREE:
			return False
		if not self.known(commit):
			return change in self.first_commits() and " ".join(paths) in self.recorded.get(commit, [])
		key = (change, commit)
		if key not in self._fresh:
			self._fresh[key] = self.is_ancestor(change, commit)
		return self._fresh[key]

	def changed_since(self, commit, paths):
		"""The first commit after the test that changed the paths (WORKTREE when only uncommitted changes did)."""
		key = (commit, tuple(paths))
		if key not in self._since:
			since = f"{commit}..HEAD" if self.known(commit) else "HEAD"
			out = self.run("rev-list", "--reverse", since, "--", *paths, NOT_CODE).stdout.split()
			self._since[key] = out[0] if out else WORKTREE
		return self._since[key]


class Recorded:
	"""The same answer without git: what testing-matrix-versions.json says about a test."""

	def __init__(self, root=ROOT):
		self.recorded = load(Path(root) / VERSIONS)

	def fresh(self, commit, paths):
		return " ".join(paths) in self.recorded.get(commit, [])


def slug(heading):
	"""GitHub's anchor of a heading (as tests/workflows/test_docs.py)."""
	t = re.sub(r"<[^>]+>", "", heading.replace("`", "")).strip().lower()
	t = "".join(c for c in t if c in " -_" or unicodedata.category(c)[0] in "LN")
	return t.replace(" ", "-")


def load(path=DATA):
	return json.loads(Path(path).read_text(encoding="utf-8"))


def evidence_text(item):
	"""An evidence is a text, or (receiver tests, B...) an object with its text and the commit it was tested with."""
	return item["text"] if isinstance(item, dict) else item


def evidence_commit(item):
	"""The commit of a receiver test, "" when not known, None for evidence without a version (CI, checks)."""
	return item.get("commit", "") if isinstance(item, dict) else None


def sources(table, row, column):
	"""The paths a cell depends on: the row's (per column, then for all), else the table's (per column, then for all)."""
	for owner in (row, table):
		per = owner.get("column_sources", {})
		if column in per:
			return per[column]
		if owner.get("sources"):
			return owner["sources"]
	return []


def cell(raw):
	"""'box:B1,B2' -> ('box', ['B1', 'B2']); 'untested' -> ('untested', [])."""
	status, _, refs = (raw or "untested").partition(":")
	return status, [r for r in refs.split(",") if r]


def is_need(ref):
	return bool(NEED.fullmatch(ref))


def is_rootfs(ref):
	return ref.startswith("R")


def evidence_refs(refs):
	"""The evidence of a cell (without its needs)."""
	return [r for r in refs if not is_need(r)]


def need_refs(refs):
	return [r for r in refs if is_need(r)]


def box_refs(refs):
	"""The evidence of a ✅ cell that is not a rootfs run: the receiver tests that decide ✅ or 🕓."""
	return [r for r in evidence_refs(refs) if not is_rootfs(r)]


def problems(data):
	"""Everything that is wrong in the data, as text lines (empty: fine)."""
	out = []
	evidence = data.get("evidence", {})
	used = set()
	for table in data["tables"]:
		columns = data["columns"][table["columns"]] if isinstance(table["columns"], str) else table["columns"]
		ids = [c["id"] for c in columns]
		if len(ids) != len(set(ids)):
			out.append(f"{table['id']}: a column id twice")
		for row in table["rows"]:
			for col, raw in row["cells"].items():
				where = f"{table['id']} / {row['title']} / {col}"
				if col not in ids:
					out.append(f"{where}: no such column")
				status, refs = cell(raw)
				ev, nd = evidence_refs(refs), need_refs(refs)
				if status not in JSON_STATUSES:
					out.append(f"{where}: unknown status {status!r}")
				if status in ("box", "issue", "ci", "rootfs") and not ev:
					out.append(f"{where}: {status} needs evidence (status:ID)")
				if status == "rootfs" and ev and not any(is_rootfs(r) for r in ev):
					out.append(f"{where}: rootfs needs a rootfs run (R...) as evidence")
				if status == "box" and ev and not box_refs(refs):
					out.append(f"{where}: box needs a receiver test, not only rootfs runs")
				if status not in ("box", "rootfs", "issue") and any(is_rootfs(r) for r in ev):
					out.append(f"{where}: a rootfs run (R...) belongs in a rootfs, box or issue cell")
				if status == "needs":
					if not nd:
						out.append(f"{where}: needs names what is needed (needs:N1)")
					elif not any(data.get("needs", {}).get(n, {}).get("state") in CAN_NOT for n in nd):
						out.append(f"{where}: needs, but every need is available: the cell is untested until it is tested")
				for n in nd:
					used.add(n)
					if n not in data.get("needs", {}):
						out.append(f"{where}: no need {n!r}")
				if status == "box":
					paths = sources(table, row, col)
					if not paths:
						out.append(f"{where}: box needs sources (the paths the row depends on) in its table or row")
					for path in paths:
						if not (ROOT / path).exists():
							out.append(f"{where}: no such source path {path!r}")
				for r in ev:
					used.add(r)
					if r not in evidence:
						out.append(f"{where}: no evidence {r!r}")
	for table in data["tables"]:
		if table.get("page") not in data["pages"]:
			out.append(f"{table['id']}: no such page {table.get('page')!r}")
	out += performance_problems(data, used)
	for r in sorted(set(evidence) - used):
		out.append(f"evidence {r!r} is used nowhere")
	for n, item in data.get("needs", {}).items():
		if not is_need(n):
			out.append(f"need {n!r}: the id is N and a number or a name (N1, N-APSK)")
		if not (isinstance(item, dict) and item.get("title") and item.get("why")):
			out.append(f"need {n!r}: needs a title and why")
		elif item.get("state") not in NEED_STATES:
			out.append(f"need {n!r}: state must be one of {', '.join(NEED_STATES)}")
		if n not in used and not (isinstance(item, dict) and item.get("scope")):
			out.append(f"need {n!r} is used nowhere (a need without a cell says what it is for in scope)")
	for r, item in evidence.items():
		if is_need(r):
			out.append(f"evidence {r!r}: an id like a need (N...)")
		if r[0] in "BR" and not (isinstance(item, dict) and "commit" in item and "text" in item):
			what = "a receiver test" if r.startswith("B") else "a rootfs run"
			out.append(f"evidence {r!r}: {what} needs an object with commit (\"\" when not known) and text")
		commit = evidence_commit(item)
		if commit and not re.fullmatch(r"[0-9a-f]{40}", commit):
			out.append(f"evidence {r!r}: commit must be a full commit hash (40 hex digits) or empty")
	return out


def performance_problems(data, used):
	"""The performance section (optional): metrics with an id, a unit and a direction, limits per receiver model for
	known metrics, rows per model and image whose values are numbers with evidence. Adds the evidence to used."""
	perf = data.get("performance")
	if perf is None:
		return []
	out = []
	ids = [m.get("id") for m in perf.get("metrics", [])]
	if len(ids) != len(set(ids)):
		out.append("performance: a metric id twice")
	for m in perf.get("metrics", []):
		if m.get("better") not in ("lower", "higher") or not m.get("unit") or not m.get("title"):
			out.append(f"performance / {m.get('id')}: needs title, unit and better (lower or higher)")
	for model, limits in perf.get("limits", {}).items():
		for metric, value in limits.items():
			if metric not in ids:
				out.append(f"performance / limits / {model}: no such metric {metric!r}")
			if not isinstance(value, (int, float)) or isinstance(value, bool):
				out.append(f"performance / limits / {model} / {metric}: not a number")
	for row in perf.get("rows", []):
		where = f"performance / {row.get('model')} / {row.get('image')}"
		if row.get("model") not in perf.get("limits", {}):
			out.append(f"{where}: no limits for this receiver model")
		for metric, cell in row.get("values", {}).items():
			if metric not in ids:
				out.append(f"{where}: no such metric {metric!r}")
				continue
			if not isinstance(cell.get("value"), (int, float)) or isinstance(cell.get("value"), bool):
				out.append(f"{where} / {metric}: the value must be a number")
			ref = cell.get("evidence")
			if not ref:
				out.append(f"{where} / {metric}: a measured value needs evidence")
			else:
				used.add(ref)
				if ref not in data.get("evidence", {}):
					out.append(f"{where} / {metric}: no evidence {ref!r}")
	return out


def over_limit(metric, value, limit):
	if limit is None or value is None:
		return False
	return value > limit if metric["better"] == "lower" else value < limit


def number(value):
	return f"{value:g}" if isinstance(value, float) else str(value)


def performance_page(data):
	"""The page of the performance section: measured values per receiver model and image, ❌ where nothing was
	measured yet, ⚠️ where a value is past the limit of its receiver model, and the limits per model."""
	perf = data["performance"]
	metrics = perf["metrics"]
	out = [f"# {perf['title']}", "",
		f"Made from [testing-matrix.json]({ON_MAIN}testing-matrix.json). All tables: [{INDEX}]({INDEX}). How the tests are done: "
		f"[testing-register.md]({ON_MAIN}testing-register.md). The budgets of the automated tests: "
		f"[performance.md]({ON_MAIN}performance.md).", "", perf["intro"], "",
		"- a number: measured, with its evidence (listed below the tables)",
		"- ⚠️: measured, past the limit of its receiver model",
		"- ❌: not measured yet", "",
		"## Measured values", "",
		"| Receiver | Image | " + " | ".join(f"{m['title']} ({m['unit']})" for m in metrics) + " |",
		"| --- | --- | " + " | ".join("---:" for _ in metrics) + " |"]
	refs = []
	measured = 0
	for row in perf["rows"]:
		limits = perf["limits"].get(row["model"], {})
		cells = []
		for m in metrics:
			cell = row.get("values", {}).get(m["id"])
			if not cell:
				cells.append("❌")
				continue
			measured += 1
			if cell["evidence"] not in refs:
				refs.append(cell["evidence"])
			warn = "⚠️ " if over_limit(m, cell["value"], limits.get(m["id"])) else ""
			cells.append(f"{warn}{number(cell['value'])} {cell['evidence']}")
		out.append(f"| {row['model']} | {row['image']} | " + " | ".join(cells) + " |")
	total = len(perf["rows"]) * len(metrics)
	out += ["", f"{measured} of {total} values measured.", "", "## Limits per receiver model", "",
		perf.get("limits_intro", ""), "",
		"| Receiver | " + " | ".join(f"{m['title']} ({m['unit']})" for m in metrics) + " |",
		"| --- | " + " | ".join("---:" for _ in metrics) + " |"]
	for model, limits in perf["limits"].items():
		out.append(f"| {model} | " + " | ".join(
			("≥ " if m["better"] == "higher" else "≤ ") + number(limits[m["id"]]) if m["id"] in limits else "–" for m in metrics) + " |")
	out += ["", "## Metrics", ""]
	out += [f"- **{m['title']}** ({m['unit']}, {m['better']} is better): {m['about']}" for m in metrics]
	if refs:
		out += ["", "## Evidence", ""]
		out += [f"- **{r}**: {evidence_text(data['evidence'][r])}{version_note(data['evidence'][r])}"
			for r in sorted(refs, key=lambda x: (x[0], int(x[1:]) if x[1:].isdigit() else 0, x))]
	return "\n".join(out).rstrip() + "\n"


def history_problems(data, git):
	"""Commits of the evidence that are not in this history (or not on the current branch) and were not recorded
	earlier either."""
	out = []
	for r, item in data.get("evidence", {}).items():
		commit = evidence_commit(item)
		if commit and not git.known(commit) and commit not in git.recorded:
			why = "in the git history" if git.resolve(commit) is None else "an ancestor of HEAD"
			out.append(f"evidence {r!r}: commit {commit} is not {why}")
	return out


def versions(data, git):
	"""What testing-matrix-versions.json holds: per tested commit the sources (of the ✅ and 📦 cells) unchanged since."""
	evidence = data["evidence"]
	out = {commit: set() for commit in map(evidence_commit, evidence.values()) if commit}
	for table, row, col, refs, verdict, info in judge(data, git):
		for commit in (evidence_commit(evidence[r]) for r in evidence_refs(refs)):
			if commit and git.fresh(commit, info["paths"]):
				out[commit].add(" ".join(info["paths"]))
	for table, row, col, runs, paths in rootfs_cells(data):
		for commit in (evidence_commit(evidence[r]) for r in runs):
			if commit and git.fresh(commit, paths):
				out[commit].add(" ".join(paths))
	return {commit: sorted(paths) for commit, paths in sorted(out.items())}


def rootfs_cells(data):
	"""Every 📦 cell: (table, row, column, its rootfs runs, the paths it depends on)."""
	for table in data["tables"]:
		for row in table["rows"]:
			for col in columns_of(data, table):
				status, refs = cell(row["cells"].get(col["id"]))
				if status == "rootfs":
					yield table, row, col, [r for r in refs if is_rootfs(r)], sources(table, row, col["id"])


def judge(data, git):
	"""Every ✅ cell, worked out: [(table, row, column, refs, verdict, info)] with verdict "fresh", "stale" or
	"unknown" (no 🕓 because a test of the cell has no known version and no test is fresh)."""
	out = []
	evidence = data["evidence"]
	for table in data["tables"]:
		for row in table["rows"]:
			for col in columns_of(data, table):
				status, refs = cell(row["cells"].get(col["id"]))
				if status != "box":
					continue
				paths = sources(table, row, col["id"])
				boxed = box_refs(refs)
				known = [r for r in boxed if evidence_commit(evidence[r])]
				unknown = [r for r in boxed if evidence_commit(evidence[r]) == ""]
				runs = [r for r in evidence_refs(refs) if is_rootfs(r)]
				if git is None:
					verdict = "unknown"
				elif any(git.fresh(evidence_commit(evidence[r]), paths) for r in known):
					verdict = "fresh"
				elif unknown or not known:
					verdict = "unknown"
				else:
					verdict = "stale"
				fresh_runs = [r for r in runs if git is not None and evidence_commit(evidence[r])
					and git.fresh(evidence_commit(evidence[r]), paths)]
				out.append((table, row, col, refs, verdict, {"paths": paths, "known": known, "unknown": unknown,
					"fresh_runs": fresh_runs}))
	return out


def effective(data, git):
	"""A copy of the data with the age of every test in its cell: "stale", "noversion" and "oldrootfs" (what the pages and the
	counts show). A rootfs run (R) in a ✅ cell is shown only beside a 🕓 and only when it ran with the current code."""
	shown = copy.deepcopy(data)
	where = {(t["id"], r["title"]): r for t in shown["tables"] for r in t["rows"]}
	for table, row, col, refs, verdict, info in judge(data, git):
		keep = [r for r in refs if not is_rootfs(r) or is_need(r) or (verdict == "stale" and r in info["fresh_runs"])]
		status = {"stale": "stale", "fresh": "box", "unknown": "box" if git is None else "noversion"}[verdict]
		where[(table["id"], row["title"])]["cells"][col["id"]] = f"{status}:" + ",".join(keep)
	for table, row, col, runs, paths in rootfs_cells(data) if git is not None else ():
		if not any(paths and git.fresh(evidence_commit(data["evidence"][r]), paths) for r in runs):
			cells = where[(table["id"], row["title"])]["cells"]
			cells[col["id"]] = "oldrootfs:" + cells[col["id"]].partition(":")[2]
	return shown


def stale_list(data, git):
	"""The cells to test again, for people and for an automated test round (JSON-friendly)."""
	cells, unknown = [], []
	evidence = data["evidence"]
	for table, row, col, refs, verdict, info in judge(data, git):
		entry = {"table": table["id"], "table_title": table["title"], "row": row["title"], "column": col["id"],
			"column_title": col["title"], "sources": info["paths"]}
		if verdict == "stale":
			entry["last_change"] = git.last_change(info["paths"])
			entry["evidence"] = [{"id": r, "commit": evidence_commit(evidence[r]),
				"changed_since": git.changed_since(evidence_commit(evidence[r]), info["paths"])} for r in info["known"]]
			cells.append(entry)
		elif verdict == "unknown" and info["unknown"]:
			entry["evidence_without_version"] = info["unknown"]
			unknown.append(entry)
	return {"head": git.head(), "stale": cells, "unknown_version": unknown}


def columns_of(data, table):
	return data["columns"][table["columns"]] if isinstance(table["columns"], str) else table["columns"]


def counts(data, table=None):
	tables = [table] if table else data["tables"]
	n = {s: 0 for s in ORDER}
	for t in tables:
		for row in t["rows"]:
			for col in columns_of(data, t):
				n[cell(row["cells"].get(col["id"]))[0]] += 1
	return n


def sum_counts(data, tables):
	n = {s: 0 for s in ORDER}
	for t in tables:
		for s, v in counts(data, t).items():
			n[s] += v
	return n


def count_line(n):
	total = sum(n.values())
	parts = [f"{STATUSES[s][0]} {n[s]}" for s in ORDER]
	return f"{total} combinations: " + ", ".join(parts)


def total_line(data):
	"""How much of everything ran on a receiver, and with which code."""
	n = counts(data)
	return (f"Of the {sum(n.values()) - n['na']} combinations of a function with an image, tuner, receiver or program, "
		f"{sum(n[s] for s in REAL)} ran on a real receiver or in a real run: {n['box']} with the code of today, {n['stale']} with "
		f"older code, {n['noversion']} with a version that was not written down and {n['issue']} with a known problem. Another "
		f"{n['rootfs'] + n['oldrootfs']} ran only in a container of the image ({n['oldrootfs']} with older or unknown code), "
		f"{n['ci']} only in automated tests, and {n['untested'] + n['needs']} not at all.")


def index_page(data):
	"""The page of reports/ with the counts per table."""
	lines = ["# What is tested: the full tables", "",
		f"Made from [testing-matrix.json]({ON_MAIN}testing-matrix.json) (state of {data['updated']}). The short version, and how "
		f"to help: [testing.md]({ON_MAIN}testing.md).", "", total_line(data), "", legend(), "",
		"| Part | Combinations | " + " | ".join(STATUSES[s][0] for s in ORDER) + " |",
		"| --- | ---: | " + " | ".join("---:" for _ in ORDER) + " |"]
	for t in data["tables"]:
		n = counts(data, t)
		lines.append(f"| [{t['title']}]({data['pages'][t['page']]['file']}#{slug(t['title'])}) | {sum(n.values())} | "
			+ " | ".join(str(n[s]) for s in ORDER) + " |")
	n = counts(data)
	lines.append(f"| **All** | **{sum(n.values())}** | " + " | ".join(f"**{n[s]}**" for s in ORDER) + " |")
	if data.get("needs"):
		lines += ["", "What the test farm needs for the 🧰 cells and some ❌ cells:", "", needs_table(data, tuple(NEED_STATES))]
	perf = data.get("performance")
	if perf:
		done = sum(len(r.get("values", {})) for r in perf["rows"])
		lines += ["", f"Performance on real receivers (not counted here): [{perf['file']}]({perf['file']}), "
			f"{done} of {len(perf['rows']) * len(perf['metrics'])} values measured."]
	return "\n".join(lines) + "\n"


# The short tables of testing.md: (first column, [(part, its tables)], [(row, column id of the first part, of the second, ...)]).
# A column id of None: the part does not run there.
SHORT = (
	("Image", [("Plugin", ("plugin", "cli", "lists-plugin")), ("Script", ("script", "lists-script")), ("Lite plugin", ("lite",))], [
		("OpenATV 8.0", "openatv8", "openatv8", "openatv8"), ("OpenATV 7.x", "openatv7", "openatv7", "openatv7"),
		("OpenPLi 9.2", "openpli9", "openpli9", "openpli9"), ("OpenViX 6.9", "openvix6", "openvix6", "openvix6"),
		("OpenBH", "openbh", "openbh", "openbh"), ("Egami", "egami", "openbh", "openbh"), ("VTi 15/16", None, "vti", "vti"),
		("Another image with Python 2", None, "py2", "py2"), ("Original Vu+ image", None, "vuorig", "vuorig"),
		("DreamOS", None, "dreamos", None)]),
	("Neutrino", [("Neutrino client", ("neutrino", "lists-neutrino"))], None),
	("Tuner", [("Plugin", ("plugin-tuners",))], None),
	("List", [("Read by a program", ("formats",))], None),
)


def last_day(data, refs):
	"""The newest day at the start of the texts of these tests ("2026-12-18/19, ..." is the 19th), "" when none has one."""
	days = [re.match(r"(\d{4}-\d\d-)(\d\d)(?:/(\d\d))?", evidence_text(data["evidence"][r])) for r in refs]
	return max((m[1] + (m[3] or m[2]) for m in days if m), default="")


def short_cell(data, tables, column):
	"""One part on one image, in words: how much of it ran on a receiver, with which code, and when last."""
	n = dict.fromkeys(ORDER, 0)
	refs = []
	for t in tables:
		if column not in [c["id"] for c in columns_of(data, t)]:
			continue
		for row in t["rows"]:
			status, named = cell(row["cells"].get(column))
			n[status] += 1
			if status in REAL:
				refs += box_refs(named)
	real, total = sum(n[s] for s in REAL), sum(n.values()) - n["na"]
	if not total:
		return "-"
	if not real:
		box = n["rootfs"] + n["oldrootfs"]
		return f"Not yet; {box} of {total} in a container" if box else "Not yet"
	kinds = [(n[s], text) for s, text in (("box", "code of today"), ("stale", "older code"), ("noversion", "version unknown"),
		("issue", "known problem")) if n[s]]
	day = last_day(data, refs)
	ages = f", {kinds[0][1]}" if len(kinds) == 1 else ": " + ", ".join(f"{k} {text}" for k, text in kinds)
	return f"{real} of {total}{ages}" + (f"; last {day}" if day else "")


def summary(data):
	"""The generated part of testing.md: per image, tuner and list what ran on a receiver and how old that is, and the needs."""
	by_id = {t["id"]: t for t in data["tables"]}
	lines = [total_line(data)]
	for first, parts, rows in SHORT:
		groups = [[by_id[i] for i in ids if i in by_id] for _, ids in parts]
		if not all(groups):
			continue
		rows = rows or [(c["title"], c["id"]) for c in columns_of(data, groups[0][0]) if c["id"] != "ci"]
		lines += ["", f"| {first} | " + " | ".join(title for title, _ in parts) + " |", "|---" * (len(parts) + 1) + "|"]
		lines += [f"| {row[0]} | " + " | ".join(short_cell(data, tables, col) if col else "Does not run there"
			for tables, col in zip(groups, row[1:])) + " |" for row in rows]
	return "\n".join(lines)


def needs_table(data, states=("needed",)):
	"""What is needed, in these states (the default: what somebody else can help with; a decision is not)."""
	used = need_counts(data)
	lines = ["| What | Cells that wait for it | Name in the full tables |", "|---|---:|---|"]
	for key, item in sorted(data.get("needs", {}).items(), key=lambda kv: need_order(kv[0])):
		if item["state"] in states:
			state = "" if item["state"] == "needed" else f" ({NEED_STATES[item['state']]})"
			lines.append(f"| {item['title']}{state} | {used.get(key) or '-'} | {key} |")
	return "\n".join(lines)


def need_order(key):
	m = re.fullmatch(r"N(\d+)", key)
	return (0, int(m.group(1)), "") if m else (1, 0, key)


def need_counts(data, tables=None):
	"""Per need: the cells that name it (in tables, default all)."""
	n = {}
	for t in tables if tables is not None else data["tables"]:
		for row in t["rows"]:
			for col in columns_of(data, t):
				for r in need_refs(cell(row["cells"].get(col["id"]))[1]):
					n[r] = n.get(r, 0) + 1
	return n


def needs_section(data, tables):
	"""What is needed: per need named on this page, what, why, its state and how many cells."""
	here = need_counts(data, tables)
	everywhere = need_counts(data)
	out = ["## What is needed", ""]
	if not here:
		return out + ["No cell on this page waits for hardware or a decision.", ""]
	out += ["🧰 cells can not be tested with the test farm as it is; ❌ cells that name a need wait for it "
		"or for a decision. Can you help with one of these? "
		f"See [testing.md]({ON_MAIN}testing.md#where-help-is-welcome).", ""]
	for key in sorted(here, key=need_order):
		item = data["needs"][key]
		where = f"{here[key]} {'cell' if here[key] == 1 else 'cells'} on this page" + (
			f", {everywhere[key]} on all pages" if everywhere[key] != here[key] else "")
		out.append(f"- **{key}** ({NEED_STATES[item['state']]}): {item['title']}. {item['why']} *{where}.*")
	return out + [""]


def legend():
	return "\n".join(f"- {sym}: {text}" for sym, text in (STATUSES[s] for s in ORDER))


def render_cell(raw):
	"""'stale:B5,R3' -> '🕓 B5 · 📦 R3'; 'untested:N10' -> '❌ N10'."""
	status, refs = cell(raw)
	sym = STATUSES[status][0]
	ev = evidence_refs(refs)
	runs = [r for r in ev if is_rootfs(r)] if status in ("box", "noversion", "stale") else []
	text = " ".join([sym] + [r for r in ev if r not in runs] + need_refs(refs))
	if runs:
		text += " · " + STATUSES["rootfs"][0] + " " + " ".join(runs)
	return text


def matrix(data, page):
	tables = [t for t in data["tables"] if t["page"] == page]
	others = [p for k, p in data["pages"].items() if k != page]
	out = [f"# {data['pages'][page]['title']}", "",
		f"Made from [testing-matrix.json]({ON_MAIN}testing-matrix.json). How the tests are done: "
		f"[testing-register.md]({ON_MAIN}testing-register.md). Can you help? [testing.md]({ON_MAIN}testing.md). All tables: "
		f"[{INDEX}]({INDEX}); " + ", ".join(f"[{p['title'].partition(': ')[2]}]({p['file']})" for p in others) + ".", "",
		legend(), "",
		"A cell names the evidence (B = a real receiver or run, K = a known problem, C = automated tests, S = a check "
		"with the real program, R = a run in a container of the image rootfs) and what is needed (N, under "
		"[What is needed](#what-is-needed)); the evidence is listed under the first table of this page that uses it. "
		"In the image columns ❌ means: not run on that image yet; the CI column says whether the tests cover the logic. "
		f"`🕓 B5 · 📦 R3`: the box test is older than the code, the rootfs run R3 is current "
		f"([how the age is worked out]({ON_MAIN}testing-register.md#the-age-of-a-test)).", "",
		f"**This page: {count_line(sum_counts(data, tables))}**; all pages: {count_line(counts(data))} (state of "
		f"{data['updated']}).", ""]
	shown = set()
	for t in tables:
		cols = columns_of(data, t)
		out += [f"## {t['title']}", "", t["intro"], "",
			"| " + t.get("row_title", "Function") + " | " + " | ".join(c["title"] for c in cols) + " |",
			"| --- | " + " | ".join(":---:" for _ in cols) + " |"]
		refs = []
		for row in t["rows"]:
			out.append(f"| {row['title']} | " + " | ".join(render_cell(row["cells"].get(c["id"])) for c in cols) + " |")
			for c in cols:
				for r in evidence_refs(cell(row["cells"].get(c["id"]))[1]):
					if r not in refs:
						refs.append(r)
		out += ["", count_line(counts(data, t)) + ".", ""]
		above = []
		for r in sorted(refs, key=lambda x: (x[0], int(x[1:]) if x[1:].isdigit() else 0, x)):
			if r in shown:
				above.append(r)
				continue
			shown.add(r)
			out.append(f"- **{r}**: {evidence_text(data['evidence'][r])}{version_note(data['evidence'][r])}")
		if above:
			out.append(f"- Listed under a table above: {', '.join(above)}.")
		out.append("")
	out += needs_section(data, tables)
	return "\n".join(out).rstrip() + "\n"


def version_note(item):
	"""The version of a receiver test, short (the reason is the commit_note in the JSON)."""
	commit = evidence_commit(item)
	if commit is None:
		return ""
	if not commit:
		return " *Version not known.*"
	older = " or older" if item.get("commit_note", "").startswith("upper bound") else ""
	return f" *Version `{commit[:10]}`{older}.*"


def overview(data, text):
	"""testing.md with its generated parts (the first: the short tables, the second: the needs) made again."""
	blocks = [summary(data), needs_table(data)]
	parts = re.split(f"({re.escape(BEGIN)}).*?({re.escape(END)})", text, flags=re.S)
	if len(parts) != 3 * len(blocks) + 1:
		raise ValueError(f"testing.md: {(len(parts) - 1) // 3} generated parts, not {len(blocks)}")
	for i, block in enumerate(blocks):
		parts[3 * i + 1] += f"\n{block}\n"
	return "".join(parts)


def link_to_main(text):
	"""The relative links in the texts of the JSON are those of docs/maintainers/: a link to another page than a table goes to main."""
	def full(m):
		path, sep, anchor = m[1].partition("#")
		return f"]({REPOSITORY}/blob/main/{posixpath.normpath('docs/maintainers/' + path)}{sep}{anchor})"
	return re.sub(r"\]\((?!https?:|#|testing-matrix[a-z0-9-]*\.md)([^)\s]+)\)", full, text)


def write_reports(data, folder):
	"""The full tables in <folder>/reports/, where the reports of a run are, and a link to them on its first page."""
	reports = Path(folder) / "reports"
	made = {INDEX: index_page(data), **{p["file"]: matrix(data, k) for k, p in data["pages"].items()}}
	if data.get("performance"):
		made[data["performance"]["file"]] = performance_page(data)
	for name, text in made.items():
		(reports / name).write_text(link_to_main(text), encoding="utf-8")
	first = reports / "README.md"
	if first.exists() and f"({INDEX})" not in first.read_text(encoding="utf-8"):
		with open(first, "a", encoding="utf-8") as f:
			f.write(f"\n## Tests\n\n[What is tested on which receiver and image, and how old each test is]({INDEX})\n")
	return sorted(made)


def main(argv=None):
	p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	p.add_argument("--check", action="store_true", help="only check that the pages are current")
	p.add_argument("--stale", action="store_true", help="print the cells to test again (🕓) and the tests without a version")
	p.add_argument("--text", action="store_true", help="with --stale: one line per cell instead of JSON")
	p.add_argument("--no-git", action="store_true", help="without git history: no 🕓 at all (a preview, never to commit)")
	p.add_argument("--reports", nargs="+", metavar="DIR", help="write the full tables in DIR/reports/ (a DIR without reports/ is skipped)")
	args = p.parse_args(argv)
	raw = load()
	bad = problems(raw)
	if args.reports and not bad:
		for folder in args.reports:
			if (Path(folder) / "reports").is_dir():
				print(f"{folder}/reports: {len(write_reports(effective(raw, Recorded()), folder))} pages about the tests")
		return 0
	git = None if args.no_git else Git(ROOT)
	if git is not None:
		why = git.why_not()
		if why:
			print(f"testing_matrix.py needs the full git history to find 🕓 cells: {why}; --no-git shows every ✅ as ✅",
				file=sys.stderr)
			return 2
		bad += history_problems(raw, git)
	else:
		print("warning: --no-git, so no cell is 🕓; do not commit pages written this way", file=sys.stderr)
	if bad:
		print("testing-matrix.json:\n" + "\n".join(bad), file=sys.stderr)
		return 1
	if args.stale:
		if git is None:
			print("--stale needs the git history", file=sys.stderr)
			return 2
		found = stale_list(raw, git)
		if not args.text:
			print(json.dumps(found, ensure_ascii=False, indent=1))
			return 0
		for c in found["stale"]:
			ev = ", ".join(f"{e['id']} ({e['commit'][:10]}, changed since {e['changed_since'][:10]})" for e in c["evidence"])
			print(f"🕓 {c['table']} | {c['row']} | {c['column']} | {ev}")
		for c in found["unknown_version"]:
			print(f"?  {c['table']} | {c['row']} | {c['column']} | no version: {', '.join(c['evidence_without_version'])}")
		return 0
	data = effective(raw, git)
	want = {OVERVIEW: overview(data, OVERVIEW.read_text(encoding="utf-8"))}
	if git is not None:
		want[ROOT / VERSIONS] = json.dumps(versions(raw, git), indent="\t") + "\n"
	stale = [p for p, text in want.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
	if args.check:
		if stale:
			print("not current, run python3 scripts/docs/testing_matrix.py: " + ", ".join(str(p.relative_to(ROOT)) for p in stale),
				file=sys.stderr)
			return 1
		return 0
	for p in stale:
		p.write_text(want[p], encoding="utf-8")
		print(f"wrote {p.relative_to(ROOT)}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
