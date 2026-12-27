"""A branch that can not be read (network error, rate limit, outage at GitHub) is never taken for a branch that
does not exist. Otherwise a run looks like the first one: no comparison with the previous output, retention starts
empty, positions count as new, first_seen of services is reset, and that result is published.

The steps of the workflows that read the previous state run here with a fake git: "ls-remote" answers with the exit
status of FAKE_LS_<branch> (0 = exists, 2 = does not exist, 128 = error), "fetch" with FAKE_FETCH (default 0)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
FAKE_GIT = r'''#!/bin/bash
echo "git $*" >> "$FAKE_LOG"
case $1 in
ls-remote)
	ref=${@: -1}; b=${ref#refs/heads/}; v="FAKE_LS_$b"; exit "${!v:-2}" ;;
fetch) exit "${FAKE_FETCH:-0}" ;;
show|cat-file)
	case "$*" in *satellites.xml*) [ "${FAKE_HAS_SATXML:-0}" = 1 ] && { echo "<satellites/>"; exit 0; } ;; esac
	exit 1 ;;
archive) exit 1 ;;
config|log|rev-parse) exit 0 ;;
*) exit 0 ;;
esac
'''


@pytest.fixture
def sandbox(tmp_path):
	bin_ = tmp_path / "bin"
	bin_.mkdir()
	(bin_ / "git").write_text(FAKE_GIT)
	(bin_ / "git").chmod(0o755)
	work = tmp_path / "work"
	shutil.copytree(ROOT / "scripts", work / "scripts")
	(work / "open").mkdir()
	env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", FAKE_LOG=str(tmp_path / "git.log"))
	return work, env


def step(workflow, name):
	data = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text())
	for job in data["jobs"].values():
		for s in job["steps"]:
			if s.get("name", "").startswith(name):
				return s["run"]
	raise KeyError(name)


def run_step(sandbox, workflow, name, **fake):
	work, env = sandbox
	env = dict(env, **{k: str(v) for k, v in fake.items()})
	# GitHub runs a step with "bash -e" when no shell is given.
	return subprocess.run(["bash", "-e", "-c", step(workflow, name)], cwd=work, env=env, capture_output=True, text=True)


STEPS = [
	("results.yml", "Previous position check", "results"),
	("results.yml", "Previous cables.xml and terrestrial.xml", "results"),
	("results.yml", "Previous services", "results"),
	("results.yml", "Previous output", "results"),
	("results.yml", "Previous output", "history"),
	("satellites-operators.yml", "TV data", "results"),
]


@pytest.mark.parametrize("workflow,name,branch", STEPS, ids=[f"{s[1]} ({s[2]})" for s in STEPS])
def test_a_branch_that_can_not_be_read_fails_the_step(sandbox, workflow, name, branch):
	r = run_step(sandbox, workflow, name, **{f"FAKE_LS_{branch}": 128})
	assert r.returncode != 0, r.stdout + r.stderr


@pytest.mark.parametrize("workflow,name,branch", STEPS, ids=[f"{s[1]} ({s[2]})" for s in STEPS])
def test_a_fetch_that_fails_after_ls_remote_fails_the_step(sandbox, workflow, name, branch):
	r = run_step(sandbox, workflow, name, **{f"FAKE_LS_{branch}": 0, "FAKE_FETCH": 128})
	assert r.returncode != 0, r.stdout + r.stderr


@pytest.mark.parametrize("workflow,name,branch", STEPS, ids=[f"{s[1]} ({s[2]})" for s in STEPS])
def test_a_branch_that_does_not_exist_is_a_first_run(sandbox, workflow, name, branch):
	r = run_step(sandbox, workflow, name, FAKE_LS_results=2, FAKE_LS_history=2)
	assert r.returncode == 0, r.stdout + r.stderr


def test_no_list_on_results_while_history_has_one_refuses_to_publish(sandbox):
	"""The results branch is gone but the lists were published before: not a first run, so no output without previous."""
	r = run_step(sandbox, "results.yml", "Previous output", FAKE_LS_history=0, FAKE_LS_results=2, FAKE_HAS_SATXML=1)
	assert r.returncode != 0 and "the results branch has no satellites.xml" in r.stdout, r.stdout + r.stderr
	# A run started by hand with "force" may publish anyway.
	r = run_step(sandbox, "results.yml", "Previous output", FAKE_LS_history=0, FAKE_LS_results=2, FAKE_HAS_SATXML=1,
		FORCE="--force")
	assert r.returncode == 0, r.stdout + r.stderr


def test_an_empty_history_is_no_reason_to_stop(sandbox):
	"""The list of before and its state come from results, so the history branch can start again."""
	r = run_step(sandbox, "results.yml", "Previous output", FAKE_LS_history=2, FAKE_LS_results=0, FAKE_HAS_SATXML=1)
	assert r.returncode == 0 and "no previous output" not in r.stdout, r.stdout + r.stderr
	assert (sandbox[0] / "open" / "previous.xml").read_text() == "<satellites/>\n"
	assert not (sandbox[0] / "open" / "satellites-retention.json").exists()  # no state: the days start again


def test_previous_output_step_gets_force_from_the_input():
	data = yaml.safe_load((ROOT / ".github" / "workflows" / "results.yml").read_text())
	s = next(s for s in data["jobs"]["compare"]["steps"] if s.get("name", "").startswith("Previous output"))
	assert s["env"]["FORCE"] == "${{ inputs.force && '--force' || '' }}"


@pytest.mark.parametrize("ls,expect", [(128, None), (2, "absent")])
def test_fetch_cache_tells_an_error_from_no_branch(sandbox, ls, expect):
	work, env = sandbox
	r = subprocess.run(["sh", "scripts/common/fetch_cache.sh", "c"], cwd=work, capture_output=True, text=True,
		env=dict(env, FAKE_LS_cache=str(ls)))
	if expect is None:
		assert r.returncode != 0, r.stdout + r.stderr
	else:
		assert r.returncode == 0 and "no cache branch yet" in r.stdout, r.stdout + r.stderr


def test_fetch_branch_against_a_real_repository(tmp_path):
	def git(cwd, *a):
		return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
	origin = tmp_path / "o.git"
	git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
	work = tmp_path / "w"
	git(tmp_path, "clone", "-q", str(origin), str(work))
	(work / "f").write_text("x")
	git(work, "add", "f")
	git(work, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c")
	git(work, "push", "-q", "origin", "HEAD:refs/heads/results")
	script = str(ROOT / "scripts" / "common" / "fetch_branch.sh")
	r = subprocess.run(["sh", script, "results"], cwd=work, capture_output=True, text=True)
	assert (r.returncode, r.stdout.strip()) == (0, "found")
	assert git(work, "show", "FETCH_HEAD:f") == "x"
	r = subprocess.run(["sh", script, "history"], cwd=work, capture_output=True, text=True)
	assert (r.returncode, r.stdout.strip()) == (0, "absent")
	git(work, "remote", "set-url", "origin", str(tmp_path / "missing.git"))
	r = subprocess.run(["sh", script, "results"], cwd=work, capture_output=True, text=True)
	assert r.returncode != 0 and r.stdout.strip() == ""


def _results_branch(tmp_path, files):
	"""A clone whose origin has a results branch with these files ({path: text}); scripts/ copied next to it."""
	def git(cwd, *a):
		subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True)
	origin, seed, work = tmp_path / "o.git", tmp_path / "seed", tmp_path / "w"
	git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
	git(tmp_path, "init", "-q", "-b", "results", str(seed))
	for path, text in files.items():
		(seed / path).parent.mkdir(parents=True, exist_ok=True)
		(seed / path).write_text(text)
	git(seed, "add", "-A")
	git(seed, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "r")
	git(seed, "push", "-q", str(origin), "results")
	git(tmp_path, "clone", "-q", str(origin), str(work))
	shutil.copytree(ROOT / "scripts", work / "scripts")
	return work


BEFORE = {"formats/enigma2/satellites.xml": "<satellites/>", "formats/enigma2/cables.xml": "<cables/>",
	"metadata/cables-regions.json": '{"regions": []}', "metadata/cables-changes.json": '{"n": 1}', "metadata/cables-changes-full.json": '{"n": 2}',
	"metadata/satellites-positions.json": "{}", "metadata/terrestrial-official.json": "{}", "CHANGES.md": "c", "sources/cables/oe-alliance.xml": "<cables/>"}


@pytest.mark.parametrize("states", [
	{"state/satellites-retention.json": '{"missing": 1}', "state/cables-retention.json": '{"missing": 2}', "state/sources-quality.json": "{}",
		"provenance/cables/nl.json": "{}"},
	{"metadata/satellites-retention.json": '{"missing": 1}', "metadata/cables-retention.json": '{"missing": 2}',
		"metadata/sources-quality-state.json": "{}", "metadata/cables-provenance.json": "[]"},
], ids=["with state/", "a branch without state/"])
def test_a_run_reads_the_lists_of_before_and_their_state_from_results(tmp_path, states):
	"""The steps on a real branch. Without state/ the lists of before are there all the same, so nothing is new or gone at
	once, and no state is taken from another place: the days of the missing lines start again."""
	work = _results_branch(tmp_path, {**BEFORE, **states})
	os.symlink(ROOT / "dvbgen", work / "dvbgen")
	(work / "open").mkdir()
	for name in ("Previous position check", "Previous cables.xml and terrestrial.xml", "Previous services", "Previous results per source",
			"Previous output"):
		r = subprocess.run(["bash", "-e", "-c", step("results.yml", name)], cwd=work, capture_output=True, text=True,
			env=dict(os.environ, GH_TOKEN="", FORCE=""))
		assert r.returncode == 0, name + r.stdout + r.stderr
	found = {str(p.relative_to(work)) for folder in ("open", "state") for p in (work / folder).rglob("*") if p.is_file()}
	assert (work / "open" / "previous.xml").read_text() == "<satellites/>" and (work / "open" / "previous-cables.xml").read_text() == "<cables/>"
	assert (work / "open" / "previous-cables-changes-full.json").read_text() == '{"n": 2}'
	assert {"open/previous-terrestrial-official.json", "open/previous-cables-regions.json", "open/previous-CHANGES.md", "state/previous-positions.json"} <= found
	assert "open/previous-terrestrial.xml" not in found  # the branch has none
	has_state = "state/cables-retention.json" in states
	assert ({"open/satellites-retention.json", "open/cables-retention.json", "open/previous-results/state/sources-quality.json"} <= found) is has_state
	assert any("retention" in n for n in found) is has_state


def test_tv_data_reads_the_satellite_files_per_source(tmp_path):
	"""Never the cable or terrestrial files next to them."""
	work = _results_branch(tmp_path, {"formats/enigma2/satellites.xml": "<satellites/>", "sources/satellites/lyngsat.xml": "L",
		"sources/satellites/openpli.xml": "P", "sources/cables/oe-alliance.xml": "C", "sources/terrestrial/oe-alliance.xml": "T",
		"sources/README.md": "r"})
	tv = tmp_path / "tv"
	script = step("satellites-operators.yml", "TV data").replace("/tmp/tv", str(tv))
	r = subprocess.run(["bash", "-e", "-c", script], cwd=work, capture_output=True, text=True, env=dict(os.environ, GH_TOKEN=""))
	assert r.returncode == 0, r.stdout + r.stderr
	assert sorted(p.name for p in tv.iterdir()) == ["lyngsat.xml", "openpli.xml", "results.xml"]
	assert (tv / "lyngsat.xml").read_text() == "L"


@pytest.mark.parametrize("workflow", ["results.yml", "satellites-operators.yml"])
def test_previous_state_is_only_read_through_fetch_branch(workflow):
	"""No step reads results, history or cache with a bare "git fetch ... ||/&&" that hides an error any more."""
	text = (ROOT / ".github" / "workflows" / workflow).read_text()
	for branch in ("results", "history", "cache"):
		assert f"origin {branch}" not in text, branch
	for line in text.splitlines():
		if "scripts/common/fetch_branch.sh" in line and not line.strip().startswith("#"):
			assert "=$(scripts/common/fetch_branch.sh" in line, line  # an assignment: bash -e stops the step on an error
