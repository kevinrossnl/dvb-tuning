"""New code that makes other lists from the same data waits for a maintainer (scripts/results/approval.py, published_code.sh,
finish.sh and the jobs of results.yml): results keeps the lists of the code published last, results-dev gets the new ones."""
import json
import os
import re
import subprocess
import sys

import pytest

from dvbgen import deliveries, run_info

pytest.importorskip("yaml")
import yaml  # noqa: E402
from workflow_steps import ROOT, calls, job, outputs, run, script, step  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts" / "results"))
import approval  # noqa: E402

WORKFLOW = "results.yml"
MAIN = "github.ref == 'refs/heads/main'"
LIST = "<!-- made {} -->\n<satellites>\n\t<transponder frequency=\"{}\" />\n</satellites>\n"
# A generator in one line: the list says the frequency of the code and the name of the data.
GENERATOR = """#!/bin/sh
set -eu
grep -q good inputs/data.txt || { echo "can not read the data" >&2; exit 1; }
mkdir -p "$2"
printf '<!-- made %s -->\\n<satellites>\\n\\t<transponder frequency="FREQ" name="%s" />\\n</satellites>\\n' "$(date +%N)" "$(cat inputs/data.txt)" > "$2/satellites.xml"
echo "${DVBGEN_CODE:-none}" > "$2/code.txt"
"""


def git(cwd, *args):
	who = ("-c", "user.name=test", "-c", "user.email=test@localhost")
	return subprocess.run(["git", *who, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def launched(work, live=True):
	(work / "curated").mkdir(exist_ok=True)
	(work / "launch.json").write_text(json.dumps({"pre_launch": not live}))


@pytest.fixture
def work(tmp_path):
	"""A checkout of main with a small generator, published once on results of origin."""
	work = tmp_path / "work"
	work.mkdir()
	git(work, "init", "-q", "--bare", "-b", "main", str(tmp_path / "origin.git"))
	git(tmp_path / "origin.git", "config", "uploadpack.allowAnySHA1InWant", "true")  # as GitHub
	git(work, "init", "-q", "-b", "main")
	git(work, "remote", "add", "origin", str(tmp_path / "origin.git"))
	for path in ("scripts/results/approval.py", "scripts/results/published_code.sh", "scripts/checks/previous.py",
			"scripts/checks/push_touches_code.py", "scripts/common/fetch_branch.sh", "scripts/common/git_read_auth.sh"):
		script(work / path, (ROOT / path).read_text(encoding="utf-8"))
	for name in ("dvbgen", "clients"):
		os.symlink(ROOT / name, work / name)
	launched(work)
	(work / ".gitignore").write_text("/open/\n/out/\n/state/\n/tmp/\n/output\n/summary\n/approval/\n/published-code/\n/launch.json\n__pycache__/\n")
	(work / "open").mkdir()
	(work / "curated" / "names.json").write_text("{}\n")
	(work / "inputs").mkdir()
	(work / "inputs" / "data.txt").write_text("good one\n")
	change(work, "11000")
	publish(work, "results")
	return work


def change(work, frequency=None, data=None):
	"""A push to main: other code (another frequency in the lists) or other data."""
	if frequency:
		script(work / "scripts/results/compare.sh", GENERATOR.replace("FREQ", frequency))
	if data:
		(work / "inputs" / "data.txt").write_text(data + "\n")
	git(work, "add", "-A")
	git(work, "commit", "-q", "-m", "change")
	git(work, "push", "-q", "origin", "main")
	return git(work, "rev-parse", "HEAD")


def publish(work, branch, info=None):
	"""A run published on the branch, with this run.json (default: the code and the data of HEAD)."""
	head = git(work, "rev-parse", "HEAD")
	info = {"commit": head, "code": head} if info is None else info
	blob = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=work, input=json.dumps(info), capture_output=True, text=True, check=True).stdout.strip()
	sub = subprocess.run(["git", "mktree"], cwd=work, input=f"100644 blob {blob}\trun.json\n", capture_output=True, text=True, check=True).stdout.strip()
	tree = subprocess.run(["git", "mktree"], cwd=work, input=f"040000 tree {sub}\tmetadata\n", capture_output=True, text=True, check=True).stdout.strip()
	git(work, "push", "-q", "--force", "origin", f"{git(work, 'commit-tree', tree, '-m', 'results')}:refs/heads/{branch}")


def compare(work, approve=False):
	"""The steps of the job compare that decide. -> (their outputs, what they said)"""
	(work / "output").unlink(missing_ok=True)
	(work / "summary").unlink(missing_ok=True)
	first = run(step(WORKFLOW, "compare", "approval.py plan"), work, GH_TOKEN="", APPROVE="--approve" if approve else "")
	assert first.returncode == 0, first.stdout + first.stderr
	subprocess.run(["sh", "scripts/results/compare.sh", "open", "out"], cwd=work, check=True)
	published = outputs(work)["published"]
	if not published:
		return {"published": ""}, first.stderr
	s = step(WORKFLOW, "compare", "published_code.sh")
	r = run(s, work, **{**dict.fromkeys(s["env"], "x"), "PUBLISHED": published, "LAUNCH_FILE": str(work / "launch.json"),
		"GITHUB_STEP_SUMMARY": str(work / "summary")})
	assert r.returncode == 0, r.stdout + r.stderr
	return outputs(work), first.stderr + r.stderr


# --- which runs compare ---------------------------------------------------------------------------------------------------

def test_new_data_alone_is_not_compared(work):
	change(work, data="good two")
	assert compare(work)[0] == {"published": ""}


def test_a_publication_that_does_not_name_its_code_is_nothing_to_compare_with(work):
	"""The first run with this check: the code of before can not say in its output that it is older."""
	publish(work, "results", {"commit": git(work, "rev-parse", "HEAD")})
	change(work, "12000")
	assert compare(work)[0] == {"published": ""}


def test_a_repository_without_results_has_nothing_to_compare_with(work):
	git(work, "push", "-q", "origin", ":results")
	change(work, "12000")
	assert compare(work)[0] == {"published": ""}


def test_code_that_is_gone_stops_the_run_unless_approved(work):
	publish(work, "results", {"commit": "a" * 40, "code": "a" * 40})
	r = run(step(WORKFLOW, "compare", "approval.py plan"), work, GH_TOKEN="", APPROVE="")
	assert r.returncode != 0 and "can not be fetched" in r.stderr
	assert compare(work, approve=True)[0] == {"published": ""}


# --- what the comparison decides ------------------------------------------------------------------------------------------

def test_code_that_makes_the_same_lists_is_approved_by_itself(work):
	old = git(work, "rev-parse", "HEAD")
	(work / "scripts" / "new.py").write_text("# nothing for the lists\n")
	change(work, data="good two")
	found, _ = compare(work)
	assert found == {"published": old, "hold": "false"}  # the comments (the time) differ
	assert not (work / "approval" / "README.md").exists()


def test_other_lists_wait_and_the_published_code_gets_the_new_data(work):
	old = git(work, "rev-parse", "HEAD")
	change(work, "12000", data="good two")
	found, _ = compare(work)
	assert found["hold"] == "true"
	text = (work / "published-code" / "out" / "satellites.xml").read_text()
	assert 'frequency="11000" name="good two"' in text
	assert (work / "published-code" / "out" / "code.txt").read_text().strip() == old  # so run.json names it (DVBGEN_CODE)
	assert 'frequency="12000"' in (work / "out" / "satellites.xml").read_text()
	issue = (work / "approval" / "README.md").read_text()
	assert "| `satellites.xml` | 1 | 1 |" in issue and "*approve*" in issue and (work / "summary").read_text() == issue
	diff = (work / "approval" / "satellites.diff").read_text()
	assert '-\t<transponder frequency="11000"' in diff and '+\t<transponder frequency="12000"' in diff
	assert sorted(p.name for p in (work / "approval").iterdir()) == ["README.md", "satellites.diff"]


def test_they_wait_in_every_later_run_until_the_code_is_repaired(work):
	change(work, "12000")
	assert compare(work)[0]["hold"] == "true"
	# results was published with the old code and the data of then
	publish(work, "results", {"commit": git(work, "rev-parse", "HEAD"), "code": git(work, "rev-parse", "HEAD^")})
	change(work, data="good two")
	assert compare(work)[0]["hold"] == "true"
	change(work, "11000")
	assert compare(work)[0] == {"published": ""}  # the code of before again


def test_code_that_can_not_read_the_new_data_leaves_results_as_it_is(work):
	(work / "scripts" / "results" / "compare.sh").write_text(GENERATOR.replace("FREQ", "11000").replace("good", "new"))
	change(work, data="new format")
	found, said = compare(work)
	assert found["hold"] == "true" and "can not make the lists" in said
	assert (work / "published-code" / "failed").exists() and not (work / "published-code" / "out").exists()
	assert "stays as it is" in (work / "approval" / "README.md").read_text()
	r = run(step(WORKFLOW, "compare", "scripts/results/finish.sh"), work, FORCE="")
	assert r.returncode == 0 and "ok" not in outputs(work)  # green: the job publish-dev and the issue follow


def strict(work, frequency, field):
	"""Code that refuses curated/ without its field, and curated/ with it: what one change of both does."""
	(work / "curated" / "names.json").write_text(json.dumps({field: 1}))
	(work / "scripts" / "results" / "compare.sh").write_text(GENERATOR.replace("FREQ", frequency).replace("mkdir",
		f"grep -q '\"{field}\"' curated/names.json || exit 1\nmkdir", 1))
	git(work, "add", "-A")
	git(work, "commit", "-q", "-m", "change")


def test_code_with_a_new_field_in_curated_does_not_stop_the_new_data(work):
	strict(work, "11000", "old")
	old = git(work, "rev-parse", "HEAD")
	publish(work, "results")
	strict(work, "12000", "new")
	change(work, data="good two")
	found, _ = compare(work)
	assert found == {"published": old, "hold": "true"}
	assert 'frequency="11000" name="good two"' in (work / "published-code" / "out" / "satellites.xml").read_text()
	assert not (work / "published-code" / "failed").exists()
	assert "worked with its own `curated/`" in (work / "approval" / "README.md").read_text()


def test_before_the_launch_the_text_does_not_say_that_something_waits(tmp_path):
	for found in (None, [("satellites.xml", 1, 1)]):
		text = approval.write(tmp_path, found, hold=False, own_curated=True)
		assert "Nothing waits" in text and "To approve" not in text and "stays as it is" not in text and "still gets" not in text
		assert "To approve" in approval.write(tmp_path, found) and "Nothing waits" not in approval.write(tmp_path, found)


def test_before_the_launch_nothing_waits(work):
	launched(work, live=False)
	change(work, "12000")
	found, said = compare(work)
	assert found["hold"] == "false" and "not public yet" in " ".join(said.split())
	assert "| `satellites.xml` | 1 | 1 |" in (work / "summary").read_text()  # but it is shown


# --- the approval ---------------------------------------------------------------------------------------------------------

def test_approve_publishes_exactly_the_code_of_results_dev(work):
	change(work, "12000")
	assert compare(work, approve=True)[0]["hold"] == "true"  # there is no results-dev to have looked at
	publish(work, "results-dev")
	change(work, data="good two")  # a feed that came in since is no reason to look again
	assert compare(work, approve=True)[0] == {"published": ""}
	assert compare(work)[0]["hold"] == "true"  # only a run that says so


def test_approve_does_not_take_code_nobody_saw(work):
	change(work, "12000")
	publish(work, "results-dev")
	change(work, "13000")
	found, said = compare(work, approve=True)
	assert found["hold"] == "true" and "not approved" in said


def test_only_a_person_can_approve():
	data = yaml.safe_load((ROOT / ".github" / "workflows" / WORKFLOW).read_text(encoding="utf-8"))
	on = data[True] if True in data else data["on"]
	assert on["workflow_dispatch"]["inputs"]["approve"]["default"] is False
	assert step(WORKFLOW, "compare", "approval.py plan")["env"]["APPROVE"] == "${{ inputs.approve && '--approve' || '' }}"


# --- the workflow ---------------------------------------------------------------------------------------------------------

def commands(text):
	"""The commands of a script that run Python, without the spelling of the loops around them."""
	return re.findall(r"python3 [^\n;)]*", re.sub(r"^\s*#.*", "", text, flags=re.M))


def test_both_codes_get_the_same_checks():
	"""finish.sh does for the code published last what the steps between compare.sh and the artifacts do for the new code."""
	steps = job(WORKFLOW, "compare")["steps"]
	first = next(i for i, s in enumerate(steps) if "enigma2_parse.py" in s.get("run", ""))
	last = next(i for i, s in enumerate(steps) if "check_published.py" in s.get("run", ""))
	in_steps = [c.strip() for s in steps[first:last + 1] for c in commands(s["run"]) if "dvbgen.deliveries" not in c]
	in_script = [c.strip() for c in commands((ROOT / "scripts/results/finish.sh").read_text()) if "dvbgen.deliveries" not in c]
	assert in_script == in_steps and len(in_steps) > 10


def test_both_codes_get_the_same_settings():
	combine = step(WORKFLOW, "compare", "scripts/results/compare.sh open out")["env"]
	again = dict(step(WORKFLOW, "compare", "published_code.sh")["env"])
	assert again.pop("PUBLISHED") == "${{ steps.code.outputs.published }}"
	assert again == combine


def test_a_big_difference_is_only_forced_for_results_dev():
	"""Held lists go to results-dev, where a big difference is shown; those for results need a person, as always."""
	assert step(WORKFLOW, "compare", "previous.py out/satellites.xml")["env"]["FORCE"] == \
		"${{ (inputs.force || steps.approval.outputs.hold == 'true') && '--force' || '' }}"
	assert step(WORKFLOW, "compare", "scripts/results/finish.sh")["env"]["FORCE"] == "${{ inputs.force && '--force' || '' }}"


def test_the_artifacts_go_to_the_right_branch():
	uploads = {(s["with"]["name"], s["if"]): s["with"]["path"].split() for s in job(WORKFLOW, "compare")["steps"]
		if "upload-artifact" in s.get("uses", "") and s["with"]["name"] in ("publish", "results-dev")}
	assert uploads == {
		("publish", "steps.approval.outputs.hold != 'true'"): ["out/", "state/"],
		("publish", "steps.finish.outputs.ok == 'true'"): ["published-code/out/", "published-code/state/"],
		("results-dev", "steps.approval.outputs.hold == 'true'"): ["out/", "approval/"]}
	assert job(WORKFLOW, "compare")["outputs"] == {"hold": "${{ steps.approval.outputs.hold == 'true' }}",
		"publish": "${{ steps.approval.outputs.hold != 'true' || steps.finish.outputs.ok == 'true' }}"}


def test_a_run_on_another_branch_writes_nothing():
	"""Anyone with write access can start the workflow on a branch of their own: it ends with its artifacts."""
	jobs = yaml.safe_load((ROOT / ".github" / "workflows" / WORKFLOW).read_text(encoding="utf-8"))["jobs"]
	writing = {name: j["if"] for name, j in jobs.items() if "write" in j["permissions"].values()}
	assert set(writing) == {"save-cache", "publish", "publish-dev", "report-failure"}
	for name, condition in writing.items():
		assert condition.startswith(MAIN + " && (") or condition.endswith(" && " + MAIN), name
		assert "||" not in condition or condition.startswith(MAIN + " && ("), name


GH = """#!/bin/sh
echo "$*" >> "$CALLS"
case "$1 $2" in "issue list") printf '%s' "$OPEN" ;; esac
"""


@pytest.mark.parametrize("number, call", [("", "issue create"), ("7", "issue edit 7")])
def test_one_issue_while_lists_wait(tmp_path, number, call):
	script(tmp_path / "bin" / "gh", GH)
	(tmp_path / "results-dev" / "approval").mkdir(parents=True)
	approval.write(tmp_path / "results-dev" / "approval", [("satellites.xml", 1, 2)])
	r = run(step(WORKFLOW, "publish-dev", "gh issue create"), tmp_path, GH_TOKEN="", REPO="o/r", RUN_URL="https://run", RUNNER_TEMP=str(tmp_path), OPEN=number)
	assert r.returncode == 0, r.stderr
	assert call in calls(tmp_path) and "issue comment" not in calls(tmp_path)
	assert (tmp_path / "results-dev" / "approval" / "README.md").read_text().endswith("Run: https://run\n")


def test_results_dev_follows_results_when_nothing_waits(work):
	publish(work, "results-dev")
	change(work, "12000")
	publish(work, "results")
	script(work / "bin" / "gh", GH)
	s = step(WORKFLOW, "publish", "refs/heads/results-dev")
	assert s["if"] == "needs.compare.outputs.hold != 'true'"
	r = run(s, work, GH_TOKEN="", REPO="o/r", OPEN="7")
	assert r.returncode == 0, r.stderr
	heads = dict(reversed(line.split("\t")) for line in git(work, "ls-remote", "origin").splitlines())
	assert heads["refs/heads/results-dev"] == heads["refs/heads/results"]
	assert "issue close 7" in calls(work)


# --- the record -----------------------------------------------------------------------------------------------------------

def test_run_json_names_the_code_when_it_is_older_than_the_data(monkeypatch):
	monkeypatch.delenv(run_info.CODE, raising=False)
	monkeypatch.setattr(run_info, "_commit", lambda: "b" * 40)
	assert run_info.stamp()["code"] == "b" * 40 and "with the code of" not in run_info.made_line(run_info.stamp())
	monkeypatch.setenv(run_info.CODE, "a" * 40)
	stamp = run_info.stamp()
	assert (stamp["commit"], stamp["code"]) == ("b" * 40, "a" * 40)
	assert "with the code of [aaaaaaaa]" in run_info.made_line(stamp)


def test_every_list_is_compared(tmp_path):
	for folder, frequency in (("old", 1), ("new", 2)):
		(tmp_path / folder).mkdir()
		for d in deliveries.DELIVERIES:
			(tmp_path / folder / d.filename).write_text(LIST.format(folder, frequency))
	(tmp_path / "old" / "atsc.xml").unlink()  # a list that is new
	found = approval.differences(tmp_path / "new", tmp_path / "old", tmp_path)
	assert [name for name, _, _ in found] == [d.filename for d in deliveries.DELIVERIES]
	assert dict((name, (gone, new)) for name, gone, new in found)["atsc.xml"] == (0, 3)
