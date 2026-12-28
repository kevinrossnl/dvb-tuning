"""The test overview: scripts/docs/testing_matrix.py makes the short tables of docs/maintainers/testing.md and the full tables for the
results branch (reports/testing-matrix*.md) from docs/maintainers/testing-matrix.json, with the age of every test."""
import copy
import json
import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "docs" / "testing_matrix.py"


def module():
	spec = importlib.util.spec_from_file_location("testing_matrix", SCRIPT)
	mod = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(mod)
	return mod


def needs_history():
	"""The 🕓 cells come from the git history: outside a git checkout (an unpacked archive) these tests can not run. A
	shallow clone is not skipped: it fails, so a workflow without fetch-depth: 0 is noticed."""
	why = module().Git(ROOT).why_not()
	if why in ("git is not installed", "not a git checkout"):
		pytest.skip(why)


def test_the_pages_are_current():
	needs_history()
	r = subprocess.run([sys.executable, str(SCRIPT), "--check"], cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr


def test_the_data_has_no_problems():
	tm = module()
	assert tm.problems(tm.load()) == []


def test_the_summary_adds_up_to_the_cells():
	needs_history()
	tm = module()
	data = tm.effective(tm.load(), tm.Git(ROOT))  # the counts with the 🕓 cells, as the pages show them
	cells = sum(len(tm.columns_of(data, t)) * len(t["rows"]) for t in data["tables"])
	n = tm.counts(data)
	assert sum(n.values()) == cells
	assert f"| **All** | **{cells}** |" in tm.index_page(data)
	assert f"Of the {cells - n['na']} combinations" in (ROOT / "docs" / "maintainers" / "testing.md").read_text(encoding="utf-8")
	for page in data["pages"]:
		assert f"all pages: {tm.count_line(n)}" in tm.matrix(data, page)


def results(tmp_path):
	(tmp_path / "out" / "reports").mkdir(parents=True)
	(tmp_path / "out" / "reports" / "README.md").write_text("# Reports\n", encoding="utf-8")
	return tmp_path / "out"


def test_the_full_tables_need_no_git_and_have_the_ages_of_the_short_ones(tmp_path):
	"""The results workflow has no history: it reads the ages from testing-matrix-versions.json, which --check keeps current."""
	needs_history()
	tm = module()
	out = results(tmp_path)
	repo = tmp_path / "archive"  # the files without .git
	for name in ("docs/maintainers/testing-matrix.json", "docs/maintainers/testing-matrix-versions.json", "scripts/docs/testing_matrix.py"):
		(repo / name).parent.mkdir(parents=True, exist_ok=True)
		shutil.copyfile(ROOT / name, repo / name)
	data = tm.load()
	for table in data["tables"]:  # the paths a cell depends on must exist
		for path in {p for row in table["rows"] for c in tm.columns_of(data, table) for p in tm.sources(table, row, c["id"])}:
			(repo / path).parent.mkdir(parents=True, exist_ok=True)
			if not (repo / path).exists():
				(repo / path).mkdir() if (ROOT / path).is_dir() else (repo / path).write_text("", encoding="utf-8")
	for _ in range(2):  # a second time changes nothing
		r = subprocess.run([sys.executable, str(repo / "scripts/docs/testing_matrix.py"), "--reports", str(out), str(tmp_path / "no")],
			capture_output=True, text=True)
		assert r.returncode == 0, r.stderr
	assert not (tmp_path / "no").exists()  # a run without lists of the code published last
	shown = tm.effective(data, tm.Git(ROOT))
	assert (out / "reports" / "testing-matrix.md").read_text(encoding="utf-8") == tm.link_to_main(tm.index_page(shown))
	names = {p.name for p in (out / "reports").iterdir()}
	assert names == {"README.md", tm.INDEX, data["performance"]["file"], *(p["file"] for p in data["pages"].values())}
	assert (out / "reports" / "README.md").read_text(encoding="utf-8").count(f"({tm.INDEX})") == 1


def test_the_full_tables_fit_on_the_results_branch(tmp_path):
	"""Names check_published.py accepts, links to pages of the branch that are there and to files and headings of main that exist."""
	from dvbgen import layout, published
	tm = module()
	out = results(tmp_path)
	tm.write_reports(tm.effective(tm.load(), tm.Recorded()), out)
	assert published.check_report(str(out)) == [] and published.check_links(str(out)) == [] and layout.check(str(out)) == []
	main = tm.REPOSITORY + "/blob/main/"
	for page in (out / "reports").iterdir():
		for link in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
			path, _, anchor = link.partition("#")
			if link.startswith(main):
				file = ROOT / path[len(main):]
				assert file.exists(), (page.name, link)
			else:
				assert not link.startswith("http"), (page.name, link)
				file = out / "reports" / path if path else page
			if anchor:
				headings = [re.sub(r"^#+ ", "", h) for h in file.read_text(encoding="utf-8").splitlines() if h.startswith("#")]
				assert anchor in [tm.slug(h) for h in headings], (page.name, link)


def test_the_docs_only_link_to_full_tables_that_are_made():
	tm = module()
	data = tm.load()
	made = {tm.INDEX: tm.index_page(data), data["performance"]["file"]: tm.performance_page(data),
		**{p["file"]: tm.matrix(data, k) for k, p in data["pages"].items()}}
	found = 0
	for md in [ROOT / "README.md", *(ROOT / "docs").rglob("*.md"), *(ROOT / "clients").rglob("*.md")]:
		for name, anchor in re.findall(re.escape(tm.ON_RESULTS) + r"(testing-matrix[^)#]*)#?([^)]*)\)", md.read_text(encoding="utf-8")):
			found += 1
			assert name in made, (md, name)
			assert not anchor or anchor in [tm.slug(h.lstrip("# ")) for h in made[name].splitlines() if h.startswith("#")], (md, anchor)
	assert found > 4


def test_nothing_counts_as_tested_without_a_run_on_a_receiver():
	"""testing.md says of every image and tuner how much ran for real and how old that is; a container or CI is never enough."""
	tm = module()
	table = {"columns": [{"id": "a", "title": "A"}], "rows": [{"title": str(i), "cells": {"a": c}} for i, c in enumerate(
		("box:B1", "stale:B2", "noversion:B3", "issue:K1", "oldrootfs:R1", "ci:C1", "untested", "na"))]}
	data = {"columns": {}, "evidence": {"B1": {"text": "2026-12-18/19, a box"}, "B2": {"text": "2026-12-02, a box"},
		"B3": {"text": "Real runs"}, "K1": "a problem"}}
	assert tm.short_cell(data, [table], "a") == "4 of 7: 1 code of today, 1 older code, 1 version unknown, 1 known problem; last 2026-12-19"
	table["rows"] = table["rows"][1:2] + table["rows"][5:]
	assert tm.short_cell(data, [table], "a") == "1 of 3, older code; last 2026-12-02"
	table["rows"] = table["rows"][1:]
	assert tm.short_cell(data, [table], "a") == "Not yet"
	table["rows"].append({"title": "more", "cells": {"a": "rootfs:R1"}})
	assert tm.short_cell(data, [table], "a") == "Not yet; 1 of 3 in a container"
	table["rows"] = [{"title": "none", "cells": {"a": "na"}}]
	assert tm.short_cell(data, [table], "a") == "-"


def test_every_image_and_tuner_of_the_register_is_on_the_short_page():
	tm = module()
	data = tm.load()
	tables = {t["id"]: t for t in data["tables"]}
	for _, parts, rows in tm.SHORT:
		for i, (_, ids) in enumerate(parts):
			for table in ids:
				columns = {c["id"] for c in tm.columns_of(data, tables[table])} - {"ci"}
				if rows:
					named = {row[i + 1] for row in rows} - {None}
					assert named <= columns, table
					for column in columns - named:  # left out only where nothing applies
						assert all(tm.cell(r["cells"].get(column))[0] == "na" for r in tables[table]["rows"]), (table, column)


def test_the_results_workflow_makes_the_tables_before_the_checksums_and_never_fails_on_them():
	import yaml
	steps = yaml.safe_load((ROOT / ".github/workflows/results.yml").read_text(encoding="utf-8"))["jobs"]["compare"]["steps"]
	at = {word: next(i for i, s in enumerate(steps) if word in s.get("run", "")) for word in
		("published_code.sh", "testing_matrix.py --reports out published-code/out", "version.py sums", "finish.sh")}
	assert list(at.values()) == sorted(at.values())
	assert "|| echo" in steps[at["testing_matrix.py --reports out published-code/out"]]["run"]


def test_a_missing_cell_counts_as_not_tested_and_bad_cells_are_found():
	tm = module()
	data = tm.load()
	before = tm.counts(data)["untested"]
	broken = copy.deepcopy(data)
	row = broken["tables"][0]["rows"][0]
	del row["cells"]["ci"]
	assert tm.counts(broken)["untested"] == before + 1
	row["cells"]["ci"] = "box"
	row["cells"]["nowhere"] = "ci:C1"
	row["cells"]["openatv7"] = "maybe:B1"
	broken["evidence"]["X9"] = "never used"
	found = "\n".join(tm.problems(broken))
	assert "box needs evidence" in found and "no such column" in found and "unknown status 'maybe'" in found
	assert "'X9' is used nowhere" in found


def test_known_problems_say_that_they_are_tested_again_or_name_their_test():
	"""A K item is either a test with an older version (it says what was tested again) or a known problem found in a
	receiver test or a rootfs run, which it names (B... or R...)."""
	data = module().load()
	for key, text in data["evidence"].items():
		if key.startswith("K"):
			named = [b for b in re.findall(r"\b[BR]\d+\b", text) if b in data["evidence"]]
			assert "tested again" in text or named, key


def test_each_evidence_is_written_out_once_per_page():
	tm = module()
	data = tm.load()
	for key in data["pages"]:
		page = tm.matrix(data, key)
		for ref in data["evidence"]:
			assert page.count(f"- **{ref}**: ") <= 1, (key, ref)


# 🕓: a ✅ cell whose receiver tests all ran with a version older than the last change of the row's sources.

def git(repo, *args):
	out = subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
		"-c", "commit.gpgsign=false"] + list(args), capture_output=True, text=True, check=True)
	return out.stdout.strip()


def commit(repo, path, text, message):
	f = repo / path
	f.parent.mkdir(parents=True, exist_ok=True)
	f.write_text(text, encoding="utf-8")
	git(repo, "add", path)
	git(repo, "commit", "-q", "-m", message)
	return git(repo, "rev-parse", "HEAD")


def fixture_data(cells, evidence):
	"""One table with sources src/, a row with its own sources other/, and evidence objects."""
	return {"format": 2, "updated": "2026-12-19", "pages": {"p": {"file": "p.md", "title": "P"}},
		"columns": {}, "evidence": evidence,
		"tables": [{"id": "t", "title": "T", "page": "p", "intro": "", "sources": ["src"],
			"columns": [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
			"rows": [{"title": "row", "cells": cells},
				{"title": "other", "sources": ["other"], "cells": {"a": cells.get("a", "untested")}}]}]}


def statuses(tm, data, git_):
	shown = tm.effective(data, git_)
	return [{k: tm.cell(v)[0] for k, v in r["cells"].items()} for r in shown["tables"][0]["rows"]]


def test_stale_cells_from_the_git_history(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	commit(repo, "other/o.sh", "1", "other")
	tested = commit(repo, "src/a.py", "1", "code")
	data = fixture_data({"a": "box:B1", "b": "ci:B1"}, {"B1": {"commit": tested, "text": "box test"}})
	g = tm.Git(repo)
	assert g.why_not() == ""
	assert statuses(tm, data, g) == [{"a": "box", "b": "ci"}, {"a": "box"}]
	# docs only (also a README inside the sources): no 🕓
	commit(repo, "src/README.md", "x", "readme")
	commit(repo, "docs/x.md", "x", "docs")
	assert statuses(tm, data, tm.Git(repo)) == [{"a": "box", "b": "ci"}, {"a": "box"}]
	# a change of the code: the row with src/ ages, 🧪 does not, the row with its own sources does not
	change = commit(repo, "src/a.py", "2", "code again")
	g = tm.Git(repo)
	assert statuses(tm, data, g) == [{"a": "stale", "b": "ci"}, {"a": "box"}]
	found = tm.stale_list(data, g)
	assert [(c["row"], c["column"]) for c in found["stale"]] == [("row", "a")]
	assert found["stale"][0]["evidence"] == [{"id": "B1", "commit": tested, "changed_since": change}]
	assert found["stale"][0]["last_change"] == change and found["unknown_version"] == []
	# a new test of the current version makes it ✅ again, next to the old one
	data["evidence"]["B2"] = {"commit": change, "text": "again"}
	data["tables"][0]["rows"][0]["cells"]["a"] = "box:B1,B2"
	assert statuses(tm, data, tm.Git(repo))[0]["a"] == "box"


def test_unknown_versions_and_other_statuses_never_age(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	tested = commit(repo, "src/a.py", "1", "code")
	commit(repo, "src/a.py", "2", "code again")
	evidence = {"B1": {"commit": tested, "text": "old"}, "B2": {"commit": "", "text": "date only"}, "K1": "known problem"}
	data = fixture_data({"a": "box:B1,B2", "b": "issue:K1"}, evidence)
	g = tm.Git(repo)
	assert statuses(tm, data, g)[0] == {"a": "noversion", "b": "issue"}
	found = tm.stale_list(data, g)
	assert found["stale"] == [] and found["unknown_version"][0]["evidence_without_version"] == ["B2"]
	data["tables"][0]["rows"][0]["cells"]["a"] = "box:B1"
	assert statuses(tm, data, g)[0]["a"] == "stale"
	assert tm.counts(tm.effective(data, g))["stale"] == 1


def test_uncommitted_changes_count_as_newer_than_every_test(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	tested = commit(repo, "src/a.py", "1", "code")
	data = fixture_data({"a": "box:B1"}, {"B1": {"commit": tested, "text": "box test"}})
	(repo / "src" / "a.py").write_text("changed", encoding="utf-8")
	g = tm.Git(repo)
	assert statuses(tm, data, g)[0]["a"] == "stale"
	assert tm.stale_list(data, g)["stale"][0]["evidence"][0]["changed_since"] == tm.WORKTREE


def test_a_test_on_a_side_branch_is_not_taken_for_newer(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q", "-b", "main")
	commit(repo, "src/a.py", "1", "code")
	git(repo, "checkout", "-q", "-b", "side")
	side = commit(repo, "src/b.py", "1", "side")
	git(repo, "checkout", "-q", "main")
	commit(repo, "src/a.py", "2", "main")  # later in time than the side commit, not in its history
	data = fixture_data({"a": "box:B1"}, {"B1": {"commit": side, "text": "box test"}})
	g = tm.Git(repo)
	assert statuses(tm, data, g)[0]["a"] == "stale"
	assert "not an ancestor of HEAD" in "\n".join(tm.history_problems(data, g))


def record(tm, repo, data):
	"""Writes the versions file of the repository, as the script does with the pages."""
	f = repo / tm.VERSIONS
	f.parent.mkdir(parents=True, exist_ok=True)
	f.write_text(json.dumps(tm.versions(data, tm.Git(repo))), encoding="utf-8")


def begin_again(repo):
	"""The same files in a new history of one commit."""
	shutil.rmtree(repo / ".git")
	git(repo, "init", "-q")
	git(repo, "add", "-A")
	git(repo, "commit", "-q", "-m", "first version")


def test_a_history_that_began_again_keeps_the_state_of_every_cell(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	old = commit(repo, "src/a.py", "1", "code")
	new = commit(repo, "src/a.py", "2", "code again")
	other = commit(repo, "other/o.sh", "1", "other")
	data = fixture_data({"a": "box:B1", "b": "box:B2"}, {"B1": {"commit": old, "text": "old"},
		"B2": {"commit": new, "text": "current"}, "B3": {"commit": other, "text": "newest"}})
	data["tables"][0]["rows"][1]["cells"]["a"] = "box:B3"
	before = statuses(tm, data, tm.Git(repo))
	assert before == [{"a": "stale", "b": "box"}, {"a": "box"}]
	record(tm, repo, data)
	begin_again(repo)
	g = tm.Git(repo)
	assert tm.history_problems(data, g) == []
	assert statuses(tm, data, g) == before
	assert json.loads((repo / tm.VERSIONS).read_text(encoding="utf-8")) == tm.versions(data, g)
	first = git(repo, "rev-parse", "HEAD")
	assert tm.stale_list(data, g)["stale"][0]["evidence"] == [{"id": "B1", "commit": old, "changed_since": first}]
	# a change after the first commit ages the tests from before it, only for the sources that changed
	commit(repo, "src/a.py", "3", "code after the start")
	g = tm.Git(repo)
	assert statuses(tm, data, g) == [{"a": "stale", "b": "stale"}, {"a": "box"}]
	assert tm.versions(data, g) == {old: [], new: [], other: ["other"]}


def test_a_commit_that_was_never_recorded_is_a_mistake(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	tested = commit(repo, "src/a.py", "1", "code")
	data = fixture_data({"a": "box:B1"}, {"B1": {"commit": tested, "text": "box test"}})
	record(tm, repo, data)
	begin_again(repo)
	data["evidence"]["B2"] = {"commit": "0" * 40, "text": "a typing mistake"}
	assert tm.history_problems(data, tm.Git(repo)) == [f"evidence 'B2': commit {'0' * 40} is not in the git history"]


def test_the_pages_stay_current_in_a_new_repository_with_one_commit(tmp_path):
	"""The public repository may begin with one commit: the pages of today must be right there too."""
	needs_history()
	tm = module()
	data = tm.load()
	paths = {p for table, row, col, refs, verdict, info in tm.judge(data, None) for p in info["paths"]}
	files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others",
		"--exclude-standard", "--", "docs/maintainers", "scripts/docs", *sorted(paths)],
		capture_output=True, text=True, check=True).stdout.split("\0")
	repo = tmp_path / "repo"
	for name in filter(None, files):
		if (ROOT / name).is_file():
			(repo / name).parent.mkdir(parents=True, exist_ok=True)
			shutil.copyfile(ROOT / name, repo / name)
	git(repo, "init", "-q")
	git(repo, "add", "-A", "-f")
	git(repo, "commit", "-q", "-m", "first version")
	for option in ("--check", "--stale"):
		r = subprocess.run([sys.executable, str(repo / "scripts" / "docs" / "testing_matrix.py"), option], cwd=repo,
			capture_output=True, text=True)
		assert r.returncode == 0, r.stderr
	found = json.loads(r.stdout)
	assert found["stale"] == [] or found["stale"][0]["last_change"] == found["head"]


def test_a_shallow_clone_is_refused(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	commit(repo, "src/a.py", "1", "one")
	commit(repo, "src/a.py", "2", "two")
	shallow = tmp_path / "shallow"
	subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{repo}", str(shallow)], check=True, capture_output=True)
	assert "shallow" in tm.Git(shallow).why_not()
	assert "not a git checkout" in tm.Git(tmp_path).why_not()


def test_receiver_tests_have_a_version_field_and_every_box_cell_sources():
	tm = module()
	data = tm.load()
	for key, item in data["evidence"].items():
		if key.startswith("B"):
			assert isinstance(item, dict) and set(item) <= {"commit", "commit_note", "text"}, key
	broken = copy.deepcopy(data)
	broken["evidence"]["B1"] = "a text without a version"
	broken["evidence"]["B2"]["commit"] = "abc"
	del broken["tables"][0]["sources"]
	broken["tables"][1]["rows"][0]["cells"]["fbc"] = "stale:B1"
	found = "\n".join(tm.problems(broken))
	assert "'B1': a receiver test needs an object" in found and "'B2': commit must be a full commit hash" in found
	assert "box needs sources" in found and "unknown status 'stale'" in found


@pytest.mark.parametrize("workflow, job", [("tests.yml", "part"), ("results.yml", "fast-tests"), ("release.yml", "release")])
def test_the_jobs_that_run_all_tests_check_out_the_full_history(workflow, job):
	"""--check needs the history for the 🕓 cells: no shallow clone in a job that runs the whole of tests/."""
	import yaml
	data = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))["jobs"][job]
	assert any("pytest -q tests" in str(s.get("run", "")) for s in data["steps"])
	checkout = next(s for s in data["steps"] if "actions/checkout" in str(s.get("uses", "")))
	assert checkout["with"]["fetch-depth"] == 0


def test_stale_prints_json_for_an_automated_round():
	needs_history()
	r = subprocess.run([sys.executable, str(SCRIPT), "--stale"], cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	import json
	found = json.loads(r.stdout)
	assert set(found) == {"head", "stale", "unknown_version"}
	for c in found["stale"]:
		assert {"table", "row", "column", "sources", "evidence", "last_change"} <= set(c)


def perf_data():
	tm = module()
	data = copy.deepcopy(tm.load())
	data["evidence"]["B990"] = {"commit": "", "text": "performance run of the test farm"}
	perf = data["performance"]
	perf["rows"][0]["values"] = {"cli_update_s": {"value": 75.5, "evidence": "B990"},
		"script_update_s": {"value": 12, "evidence": "B990"}, "free_flash_mb": {"value": 40, "evidence": "B990"}}
	return tm, data


def test_the_performance_page_starts_empty_with_limits():
	tm = module()
	data = tm.load()
	page = tm.performance_page(data)
	assert all(not row.get("values") for row in data["performance"]["rows"])  # no value without a measurement
	assert "| VU+ Solo4K | OpenATV 8.0 | ❌ |" in page
	assert "0 of 32 values measured." in page
	assert "| VU+ Solo4K | ≤ 30 | ≤ 60 |" in page and "≥ 50 |" in page


def test_a_value_past_its_limit_is_a_warning():
	tm, data = perf_data()
	assert tm.problems(data) == []  # the evidence counts as used
	page = tm.performance_page(data)
	row = [line for line in page.splitlines() if line.startswith("| VU+ Solo4K | OpenATV 8.0 |")][0]
	cells = [c.strip() for c in row.strip("|").split("|")]
	assert cells[2] == "12 B990"            # script: below its limit of 30 s
	assert cells[3] == "⚠️ 75.5 B990"       # CLI: past its limit of 60 s
	assert cells[-1] == "⚠️ 40 B990"        # free flash: higher is better, below 50 MB
	assert "**B990**: performance run of the test farm *Version not known.*" in page
	assert "3 of 32 values measured." in page
	assert "3 of 32 values measured" in tm.index_page(data)


def test_bad_performance_data_is_found():
	tm, data = perf_data()
	perf = data["performance"]
	perf["rows"][0]["values"]["nope"] = {"value": 1, "evidence": "B990"}
	perf["rows"][1]["values"]["cli_update_s"] = {"value": "fast", "evidence": "B991"}
	perf["rows"][2]["values"]["cli_update_s"] = {"value": 3}
	perf["rows"].append({"model": "Some box", "image": "X", "values": {}})
	perf["limits"]["VU+ Solo4K"]["other"] = 1
	perf["metrics"].append(dict(perf["metrics"][0]))
	found = "\n".join(tm.problems(data))
	for text in ("no such metric 'nope'", "the value must be a number", "no evidence 'B991'", "needs evidence",
			"no limits for this receiver model", "limits / VU+ Solo4K: no such metric 'other'", "a metric id twice"):
		assert text in found, text


# 📦 rootfs runs (R) and 🧰 needs (N)

def test_the_order_of_the_levels():
	tm = module()
	assert tm.ORDER == ["box", "noversion", "stale", "rootfs", "oldrootfs", "ci", "issue", "needs", "untested", "na"]
	assert tm.STATUSES["rootfs"][0] == "📦" and tm.STATUSES["needs"][0] == "🧰"


def test_rootfs_and_need_cells_are_checked():
	tm = module()
	data = fixture_data({"a": "rootfs:R1", "b": "needs:N1"}, {"R1": {"commit": "", "text": "rootfs run"}})
	data["needs"] = {"N1": {"title": "A box", "why": "because", "state": "needed"}}
	found = [p for p in tm.problems(data) if "source" not in p]
	assert found == []
	bad = copy.deepcopy(data)
	bad["evidence"]["B1"] = {"commit": "", "text": "box test"}
	bad["evidence"]["R2"] = "a text without a version"
	bad["needs"]["N2"] = {"title": "Here", "why": "in use", "state": "available"}
	bad["needs"]["N3"] = {"title": "Nobody uses me", "why": "-", "state": "maybe"}
	bad["needs"]["X1"] = {"title": "Not an N", "why": "-", "state": "needed", "scope": "-"}
	rows = bad["tables"][0]["rows"]
	rows[0]["cells"] = {"a": "rootfs:B1", "b": "needs"}
	rows[1]["cells"] = {"a": "ci:R2,N9"}
	rows.append({"title": "more", "cells": {"a": "needs:N2", "b": "box:R1"}})
	found = "\n".join(tm.problems(bad))
	for text in ("rootfs needs a rootfs run", "needs names what is needed", "a rootfs run (R...) belongs in",
			"no need 'N9'", "every need is available", "box needs a receiver test, not only rootfs runs",
			"'R2': a rootfs run needs an object", "need 'N3' is used nowhere", "need 'N3': state must be one of",
			"need 'X1': the id is N"):
		assert text in found, text
	assert "'X1' is used nowhere" not in found  # a need with a scope may have no cell


def test_cells_with_rootfs_runs_and_needs_are_rendered():
	tm = module()
	assert tm.render_cell("rootfs:R1,R2") == "📦 R1 R2"
	assert tm.render_cell("stale:B5,R3") == "🕓 B5 · 📦 R3"
	assert tm.render_cell("untested:N7") == "❌ N7"
	assert tm.render_cell("ci:C3,N7") == "🧪 C3 N7"
	assert tm.render_cell("needs:N1") == "🧰 N1"


def test_a_stale_box_cell_shows_a_current_rootfs_run_beside_it(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	old = commit(repo, "src/a.py", "1", "code")
	new = commit(repo, "src/a.py", "2", "code again")
	evidence = {"B1": {"commit": old, "text": "box test"}, "R1": {"commit": new, "text": "rootfs run, current"},
		"R2": {"commit": old, "text": "rootfs run, old"}}
	data = fixture_data({"a": "box:B1,R1", "b": "box:B1,R2"}, evidence)
	shown = tm.effective(data, tm.Git(repo))["tables"][0]["rows"][0]["cells"]
	assert shown == {"a": "stale:B1,R1", "b": "stale:B1"}
	assert tm.render_cell(shown["a"]) == "🕓 B1 · 📦 R1"
	n = tm.counts(tm.effective(data, tm.Git(repo)))
	assert n["stale"] == 2 and n["rootfs"] == 0  # counted as 🕓, never as 📦
	# a current box test: only ✅, the rootfs run is not shown
	data["evidence"]["B1"]["commit"] = new
	assert tm.effective(data, tm.Git(repo))["tables"][0]["rows"][0]["cells"] == {"a": "box:B1", "b": "box:B1"}


def test_every_page_says_what_is_needed():
	tm = module()
	data = tm.load()
	for key in data["pages"]:
		page = tm.matrix(data, key)
		assert "\n## What is needed\n" in page, key
		for need in tm.need_counts(data, [t for t in data["tables"] if t["page"] == key]):
			assert f"- **{need}** (" in page, (key, need)
	for need, item in data.get("needs", {}).items():
		assert f"| {need} |" in tm.index_page(data), need
		assert (f"| {need} |" in tm.needs_table(data)) == (item["state"] == "needed"), need  # nobody can help with a decision


def test_a_container_run_with_older_code_says_so(tmp_path):
	tm = module()
	repo = tmp_path / "repo"
	repo.mkdir()
	git(repo, "init", "-q")
	old = commit(repo, "src/a.py", "1", "code")
	data = fixture_data({"a": "rootfs:R1,C1"}, {"R1": {"commit": old, "text": "rootfs run"}, "C1": "automated"})
	assert statuses(tm, data, tm.Git(repo))[0]["a"] == "rootfs"
	record(tm, repo, data)
	assert tm.Recorded(repo).fresh(old, ["src"])
	commit(repo, "src/a.py", "2", "code again")
	shown = tm.effective(data, tm.Git(repo))["tables"][0]["rows"][0]["cells"]["a"]
	assert shown == "oldrootfs:R1,C1" and tm.render_cell(shown) == "📦🕓 R1 C1"


def test_neutrino_never_goes_on_a_house_box():
	"""The Uno4K SE, Uno4K and Duo4K are boxes in daily use where Neutrino never goes, so
	their Neutrino cells are n/a (with the reason in the intro); their other open cells stay for a later test."""
	tm = module()
	data = tm.load()
	table = next(t for t in data["tables"] if t["id"] == "receivers")
	rows = {r["title"]: r["cells"] for r in table["rows"]}
	for box in ("VU+ Uno4K SE", "VU+ Uno4K", "VU+ Duo4K"):
		assert rows[box].get("neutrino") == "na", box
	assert "script" not in rows["VU+ Uno4K SE"] and "plugin" not in rows["VU+ Duo4K"] and "script" not in rows["VU+ Duo4K"]
	assert "Neutrino never goes on the boxes in daily use" in table["intro"]


def test_needs_never_say_that_something_was_bought():
	"""Public: whether something was bought or ordered, and when it arrives, is not written; until it is available a
	need is "needed" (docs/maintainers/testing.md)."""
	tm = module()
	data = json.loads(tm.DATA.read_text())
	assert set(tm.NEED_STATES) == {"needed", "waiting", "available"}
	for key, item in data["needs"].items():
		text = " ".join(str(v) for v in item.values()).lower()
		for word in ("bought", "ordered", "on its way", "arrive", "purchase"):
			assert word not in text, (key, word)
	bad = {"title": "x", "why": "y", "state": "bought"}
	assert any("state must be one of" in p for p in tm.problems({**data, "needs": {**data["needs"], "N1": bad}}))
