"""What the check and merge jobs of receiver-uploads.yml do, run with a fake gh (and stand-ins for the check itself,
which has its own tests): only a scan that passed is merged, only the commit that was checked, and a scan that waits
for a maintainer gets its label and comment."""
import json
import shutil
import subprocess

import pytest

pytest.importorskip("yaml")
from workflow_steps import ROOT, calls, job, outputs, run, script, step  # noqa: E402

WORKFLOW = "receiver-uploads.yml"
# A pull request on GitHub: HEAD_NOW is its head at this moment. As the real gh: without --match-head-commit whatever
# is there now is merged, with it only that commit.
GH = r'''#!/bin/bash
echo "$*" >> "$CALLS"
case "$1 $2" in
"pr merge")
	want=$HEAD_NOW
	while [ $# -gt 0 ]; do [ "$1" != --match-head-commit ] || want=$2; shift; done
	[ "$want" = "$HEAD_NOW" ] || { echo "Head branch was modified. Review and try the merge again." >&2; exit 1; }
	echo "$HEAD_NOW" > merged ;;
"pr comment")
	while [ $# -gt 0 ]; do case $1 in --body-file) cat "$2" >> comments ;; --body) echo "$2" >> comments ;; esac; shift; done ;;
"pr list") echo 0 ;;
"api users/anna") echo 2020-01-01T00:00:00Z ;;
"api repos/o/r/pulls/7") case "$*" in *base.ref*) echo main ;; *mergeable_state*) echo "${STATE:-clean}" ;; esac ;;
"api --paginate") case "$*" in *comments*) cat comments 2>/dev/null ;; esac ;;
esac
exit 0
'''


@pytest.fixture
def work(tmp_path):
	script(tmp_path / "bin" / "gh", GH)
	return tmp_path


# --- the check -------------------------------------------------------------------------------------------------------

def check(work, code, gen=0, name="anna/box", what="transponders", log="the log of the generator"):
	"""The step "Check the receiver files": receiver_pr.py ends with code, the generator check with gen."""
	script(work / "scripts" / "checks" / "receiver_pr.py", "import sys\na = sys.argv\n"
		"if '--generator-stops' in a:\n"
		"	open(a[a.index('--summary') + 1], 'w').write(open(a[2]).read() + a[a.index('--run') + 1] + '\\n')\n	sys.exit()\n"
		"for option, text in (('--name-out', %r), ('--what', %r), ('--summary', 'Receiver check: the summary\\n')):\n"
		"	open(a[a.index(option) + 1], 'w').write(text)\nsys.exit(%d)\n" % (name, what, code))
	script(work / "scripts" / "checks" / "receiver_generate.sh",
		'echo "generator ${GH_TOKEN:-without a token}" >> "$CALLS"\ncat log\necho "the error line" > "$4/error"\nexit %d\n' % gen)
	(work / "log").write_text(log + "\n")
	script(work / "bin" / "git", "#!/bin/sh\necho base1\n")
	(work / "tmp" / "gen").mkdir(parents=True)
	s = step(WORKFLOW, "check", "scripts/checks/receiver_pr.py --base")
	env = {k: "" for k in s["env"]}  # the weights: empty here
	env.update(BASE="main", AUTHOR="anna", AUTHOR_ID="1", NUMBER="7", GH_TOKEN="secret", REPO="o/r", RUN_URL="https://github.com/o/r/actions/runs/1", GIT_NO_LAZY_FETCH="1")
	return run(s, work, **env)


@pytest.mark.parametrize("code, gen, result", [
	(0, 0, "pass"), (3, 0, "review"), (0, 2, "review"), (3, 2, "review"), (0, 4, "review"), (3, 4, "review"),
	(1, 0, "fail"), (2, 0, "fail"), (0, 1, "fail"), (3, 1, "fail"),
])
def test_only_a_scan_that_passed_every_check_goes_on_to_the_merge(work, code, gen, result):
	r = check(work, code, gen)
	assert outputs(work)["result"] == result, r.stdout + r.stderr
	assert (r.returncode == 0) is (result != "fail")
	assert ("--add-label needs-review" in calls(work)) is (result == "review")
	assert (work / "comments").exists() is (result != "pass")  # the contributor is told why
	# the merge job starts on this output alone
	assert job(WORKFLOW, "merge")["if"] == "needs.check.outputs.result == 'pass'"
	assert job(WORKFLOW, "merge")["needs"] == "check"
	assert job(WORKFLOW, "check")["outputs"]["result"] == "${{ steps.check.outputs.result }}"


def test_the_generator_runs_without_the_token_and_only_for_a_valid_scan(work):
	check(work, 0)
	assert "generator without a token" in calls(work)
	(work / "calls").unlink()
	shutil.rmtree(work / "tmp" / "gen")
	check(work, 1)
	assert "generator with" not in calls(work)


def test_a_problem_of_main_is_not_blamed_on_the_scan(work):
	check(work, 0, gen=2)
	assert "a problem on main, not caused by this scan" in (work / "comments").read_text()


def test_a_scan_the_generator_could_not_try_is_reviewed_and_keeps_the_other_reasons(work):
	check(work, 3, gen=4)
	text = (work / "comments").read_text()
	assert "the summary" in text and "could not run" in text


def test_a_name_that_is_no_receiver_is_not_passed_on(work):
	check(work, 0, name="anna/box; rm -rf /")
	assert "name" not in outputs(work)  # the merge job then refuses


# --- the fetch of the pull request -------------------------------------------------------------------------------------

def git(cwd, *args):
	who = ("-c", "user.name=test", "-c", "user.email=test@localhost")
	return subprocess.run(["git", *who, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.mark.parametrize("moved", [False, True], ids=["the head of the event", "a newer head"])
def test_the_check_reads_only_the_commit_of_the_event(work, moved):
	"""A push between the event and the fetch: the newer commit is never checked under the name of the older one."""
	(work / "bin" / "gh").unlink()
	origin, checkout = work / "origin", work / "checkout"
	origin.mkdir()
	git(origin, "init", "-q", "-b", "main")
	git(origin, "config", "uploadpack.allowFilter", "true")
	git(origin, "commit", "-q", "--allow-empty", "-m", "main")
	git(work, "clone", "-q", str(origin), str(checkout))
	heads = []
	for text in ("checked", "newer"):
		(origin / "scan").write_text(text)
		git(origin, "add", "scan")
		git(origin, "commit", "-q", "-m", text)
		heads.append(git(origin, "rev-parse", "HEAD"))
	git(origin, "update-ref", "refs/pull/7/head", heads[1] if moved else heads[0])
	script(checkout / "scripts" / "checks" / "receiver_pr.py", "print('blob:limit=640k')\n")
	s = step(WORKFLOW, "check", "refs/pull/$NUMBER/head")
	r = run(s, checkout, GH_TOKEN="x", NUMBER="7", HEAD_SHA=heads[0], REPO="o/r", GIT_CONFIG_COUNT="1",
		GIT_CONFIG_KEY_0=f"url.{origin.as_uri()}.insteadOf", GIT_CONFIG_VALUE_0="https://github.com/o/r.git")
	fetched = subprocess.run(["git", "rev-parse", "-q", "--verify", "refs/remotes/pr/head"], cwd=checkout, capture_output=True, text=True)
	if moved:
		assert r.returncode != 0 and "changed during the check" in r.stdout, r.stdout + r.stderr
		assert fetched.stdout == ""  # nothing for the next steps to check
	else:
		assert r.returncode == 0, r.stdout + r.stderr
		assert fetched.stdout.strip() == heads[0]


# --- the merge ---------------------------------------------------------------------------------------------------------

def merge(work, head_now="abc", state="clean", **env):
	values = dict(GH_TOKEN="x", REPO="o/r", NUMBER="7", HEAD_SHA="abc", WHAT="transponders", NAME="anna/box", BASE_SHA="base1")
	values.update(env)
	return run(step(WORKFLOW, "merge", "gh pr merge"), work, HEAD_NOW=head_now, STATE=state, **values)


def test_the_checked_commit_is_merged(work):
	r = merge(work)
	assert r.returncode == 0, r.stdout + r.stderr
	assert (work / "merged").read_text() == "abc\n"
	assert "--subject receiver: anna/box: transponders (#7) --body" in calls(work)


def test_a_commit_pushed_after_the_check_is_not_merged(work):
	r = merge(work, head_now="def")
	assert r.returncode != 0 and not (work / "merged").exists()
	assert outputs(work) == {}  # no conflict: the new commit has its own check


def test_a_merge_without_a_checked_name_or_base_is_refused(work):
	assert merge(work, NAME="").returncode != 0
	assert merge(work, BASE_SHA="").returncode != 0
	assert not (work / "merged").exists() and "pr merge" not in calls(work)


MOVED = ("Base branch was modified. Review and try the merge again.", "failed to merge: HTTP 405")


@pytest.mark.parametrize("refusal, times, merged, waits", [
	(MOVED[0], 1, True, ["20"]), (MOVED[1], 3, True, ["20", "40", "60"]), (MOVED[0], 4, False, ["20", "40", "60"]),
	("Resource not accessible", 1, False, [])], ids=["once", "three times", "four times", "another reason"])
def test_a_merge_refused_because_main_moved_is_tried_again(work, refusal, times, merged, waits):
	"""Merges at the same moment: GitHub refuses one although nothing conflicts. A few more tries with a growing wait, and no
	word to the contributor, who can not do anything about it. Any other refusal is final."""
	gh = work / "bin" / "gh"
	gh.rename(work / "bin" / "gh-that-merges")
	script(gh, f"""#!/bin/sh
if [ "$1 $2" = "pr merge" ]; then
	echo x >> refused
	[ "$(wc -l < refused)" -gt {times} ] || {{ echo "{refusal}" >&2; exit 1; }}
fi
exec gh-that-merges "$@"
""")
	script(work / "bin" / "sleep", '#!/bin/sh\necho "$1" >> waits\n')
	r = merge(work)
	assert ((work / "merged").exists(), r.returncode == 0) == (merged, merged), r.stdout + r.stderr
	assert ((work / "waits").read_text().split() if (work / "waits").exists() else []) == waits
	assert "conflict" not in outputs(work)
	assert job(WORKFLOW, "merge")["timeout-minutes"] * 60 >= 120 + 300  # the waits and the tries fit in the job


def test_a_conflict_is_told_once(work):
	r = merge(work, head_now="def", state="dirty")
	assert r.returncode != 0 and outputs(work) == {"conflict": "true"}
	tell = step(WORKFLOW, "merge", "receiver-uploads:not-mergeable")
	assert "steps.merge.outputs.conflict == 'true'" in tell["if"]
	for _ in range(2):
		assert run(tell, work, GH_TOKEN="x", REPO="o/r", NUMBER="7").returncode == 0
	assert (work / "comments").read_text().count("receiver-uploads:not-mergeable") == 1


STARTED = ["workflow run tests.yml --repo o/r --ref main", "workflow run results.yml --repo o/r --ref main"]


@pytest.mark.parametrize("merged", ["true", "false"])
def test_the_results_start_on_main_after_a_merge_at_once(work, merged):
	script(work / "bin" / "gh", f'#!/bin/sh\necho "$*" >> "$CALLS"\ncase "$1" in api) echo {merged} ;; esac\n')
	look = next(s for s in job(WORKFLOW, "merge")["steps"] if s.get("id") == "merged")
	assert run(look, work, GH_TOKEN="x", REPO="o/r", NUMBER="7").returncode == 0
	assert outputs(work) == {"merged": merged}
	start = step(WORKFLOW, "merge", "gh workflow run results.yml")
	assert start["if"] == "steps.merged.outputs.merged == 'true'"
	(work / "calls").unlink()
	assert run(start, work, GH_TOKEN="x", REPO="o/r").returncode == 0
	assert calls(work).splitlines() == STARTED


# --- the merge after the tests of the pull request ended ------------------------------------------------------------------

def pull(sha="abc", state="open", merged_at=None, auto_merge=None, number=7):
	return {"number": number, "head": {"sha": sha}, "state": state, "merged_at": merged_at, "auto_merge": auto_merge}


MERGED = pull(state="closed", merged_at="2026-12-23T10:00:00Z")
WAITING = pull(auto_merge={"merge_method": "squash"})


@pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")
@pytest.mark.parametrize("answers, started, asked", [
	([[MERGED]], True, 1),
	([[pull(sha="old", state="closed", merged_at="2026-12-01T10:00:00Z", number=5), MERGED]], True, 1),
	([[WAITING], [WAITING], [MERGED]], True, 3),  # GitHub merges a moment after the last check
	([[WAITING]] * 9, False, 6),  # a required check failed: it stops asking
	([[pull()]], False, 1),  # no auto-merge: a maintainer looks, or it is no scan
	([[pull(sha="old", state="closed", merged_at="2026-12-01T10:00:00Z")]], False, 1),  # another commit of that branch
	([[]], False, 1),
])
def test_the_results_start_on_main_when_the_tests_of_a_merged_scan_end(work, answers, started, asked):
	for n, answer in enumerate(answers, 1):
		(work / f"answer{n}").write_text(json.dumps(answer))
	script(work / "bin" / "gh", """#!/bin/bash
echo "$*" | head -n 1 >> "$CALLS"
[ "$1" = api ] || exit 0
n=$(cat asked 2>/dev/null || echo 0); n=$((n + 1)); echo $n > asked
while [ $# -gt 1 ]; do shift; [ "$1" != --jq ] || { jq -r "$2" "answer$n"; exit; }; done
""")
	script(work / "bin" / "sleep", "#!/bin/sh\n")
	(s,) = job(WORKFLOW, "start")["steps"]
	r = run(s, work, GH_TOKEN="x", REPO="o/r", HEAD_OWNER="anna", HEAD_BRANCH="scan-box", HEAD_SHA="abc",
		TRIES=s["env"]["TRIES"], PAUSE=s["env"]["PAUSE"])
	assert r.returncode == 0, r.stdout + r.stderr
	assert (work / "asked").read_text().strip() == str(asked)
	assert [c for c in calls(work).splitlines() if c.startswith("workflow")] == (STARTED if started else [])
	assert outputs(work) == ({"number": "7"} if started else {})  # for the comment of the job "tell"


# --- auto-merge of an earlier check --------------------------------------------------------------------------------------

@pytest.mark.parametrize("on", ["true", "false"])
def test_a_check_that_does_not_pass_turns_auto_merge_off(work, on):
	script(work / "bin" / "gh", f'#!/bin/sh\necho "$*" >> "$CALLS"\ncase "$1" in api) echo {on} ;; esac\n')
	stop = job(WORKFLOW, "stop")
	assert stop["needs"] == "check" and "needs.check.outputs.result != 'pass'" in stop["if"] and "!cancelled()" in stop["if"]
	assert run(stop["steps"][0], work, GH_TOKEN="x", REPO="o/r", NUMBER="7").returncode == 0
	assert ("pr merge 7 --repo o/r --disable-auto" in calls(work)) is (on == "true")


# --- what the contributor reads --------------------------------------------------------------------------------------------

def test_a_scan_that_stops_the_generator_gets_the_error_line_and_the_run(work):
	check(work, 0, gen=1)
	text = (work / "comments").read_text()
	assert "the error line" in text and "https://github.com/o/r/actions/runs/1" in text


@pytest.mark.parametrize("code, gen", [(1, 0), (0, 1), (2, 0)])
def test_the_step_itself_never_asks_for_other_files(work, code, gen):
	check(work, code, gen=gen)
	assert "update" not in (work / "comments").read_text().lower()


@pytest.mark.parametrize("gen", [0, 1, 2, 4])
def test_text_of_the_scan_in_the_log_is_no_command_for_the_runner(work, gen):
	r = check(work, 0, gen=gen, log="::add-mask::e\n::error::from the scan")
	lines = r.stdout.splitlines()
	stop = next(i for i, line in enumerate(lines) if line.startswith("::stop-commands::"))
	token = lines[stop].split("::")[2]
	assert len(token) >= 32 and stop < lines.index("::error::from the scan") < lines.index(f"::{token}::")


TELL_GH = r"""#!/bin/bash
echo "$*" | head -n 1 >> "$CALLS"
case "$2" in
comment) [ "$1" = pr ] && while [ $# -gt 0 ]; do [ "$1" != --body-file ] || cat "$2" > said; shift; done; exit 0 ;;
esac
for a in "$@"; do case $a in */comments) f=comments.json ;; */files) f=files.json ;; */pulls/7) f=pull.json ;; esac; done
while [ $# -gt 1 ]; do shift; [ "$1" != --jq ] || { jq -r "$2" "$f"; exit; }; done
"""


def tell(work, comments=(), files=("inputs/receivers/anna/box.json",), **pull_request):
	pull_request = dict({"merged": True, "base": {"ref": "main"}, "user": {"id": 4242}}, **pull_request)
	for name, value in (("pull", pull_request), ("files", [{"filename": f} for f in files]),
			("comments", [{"user": {"login": who}, "body": body} for who, body in comments])):
		(work / f"{name}.json").write_text(json.dumps(value))
	script(work / "bin" / "gh", TELL_GH)
	(work / "said").unlink(missing_ok=True)
	(work / "scripts").exists() or (work / "scripts").symlink_to(ROOT / "scripts")
	r = run(step(WORKFLOW, "tell", "--merged"), work, GH_TOKEN="x", REPO="o/r", NUMBER="7", DOCS="https://github.com/o/r/docs")
	assert r.returncode == 0, r.stdout + r.stderr
	return (work / "said").read_text() if (work / "said").exists() else None


needs_jq = pytest.mark.skipif(not shutil.which("jq"), reason="needs jq")


@needs_jq
def test_a_merged_scan_is_told_once(work):
	said = tell(work)
	assert "next run" in said and "only makes proposals" in said and "https://github.com/o/r/docs" in said
	assert tell(work, comments=[("github-actions[bot]", "Receiver check passed"), ("github-actions[bot]", said)]) is None
	assert tell(work, comments=[("mallory", said)]) == said  # someone else can not keep it away


@needs_jq
@pytest.mark.parametrize("change", [dict(merged=False), dict(base={"ref": "results"}), dict(user=None),
	dict(files=["README.md"]), dict(files=["inputs/receivers/anna/box.json\nREADME.md"])])
def test_nothing_is_told_when_there_is_nothing_to_tell(work, change):
	assert tell(work, **change) is None


def test_the_job_that_tells_has_the_rights_of_the_check_and_runs_only_main():
	tells = job(WORKFLOW, "tell")
	assert tells["permissions"] == {"contents": "read", "pull-requests": "write"} == job(WORKFLOW, "check")["permissions"]
	(checkout,) = [s for s in tells["steps"] if "uses" in s]
	assert checkout["with"] == {"ref": "main", "persist-credentials": False}
	assert tells["concurrency"]  # two at the same time would both see no comment
	assert job(WORKFLOW, "merge")["outputs"] == {"merged": "${{ steps.merged.outputs.merged }}"}
	assert job(WORKFLOW, "start")["outputs"] == {"number": "${{ steps.start.outputs.number }}"}
	assert "github.event.action != 'closed'" in job(WORKFLOW, "check")["if"]
