"""Every workflow file must be valid YAML with jobs; GitHub silently refuses to start a workflow it cannot parse."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
WORKFLOWS = sorted((Path(__file__).resolve().parents[2] / ".github" / "workflows").glob("*.yml"))


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_is_valid_yaml(path):
	data = yaml.safe_load(path.read_text())
	assert isinstance(data, dict) and data.get("jobs"), f"{path.name} has no jobs"
	assert True in data or "on" in data, f"{path.name} has no triggers"  # YAML 1.1 reads the key on as True


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_every_job_has_a_timeout(path):
	data = yaml.safe_load(path.read_text())
	for name, job in data["jobs"].items():
		assert job.get("timeout-minutes"), f"{path.name}: job {name} has no timeout-minutes"


def test_receiver_pr_has_least_privilege():
	path = next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml")
	data = yaml.safe_load(path.read_text())
	assert data["permissions"] == {}  # nothing by default, every job asks for what it needs
	check, merge = data["jobs"]["check"], data["jobs"]["merge"]
	assert check["permissions"] == {"contents": "read", "pull-requests": "write"}
	assert merge["permissions"] == {"contents": "write", "pull-requests": "write", "actions": "write"}
	assert merge["if"] == "needs.check.outputs.result == 'pass'"
	checkout = next(s for s in check["steps"] if str(s.get("uses", "")).startswith("actions/checkout"))
	assert checkout["with"]["persist-credentials"] is False
	text = path.read_text()
	assert "github.event.pull_request.head.sha" in text and "--author-created" in text
	# Nothing from the pull request is pasted into a script: only via env.
	for step in check["steps"] + merge["steps"]:
		run = step.get("run", "")
		assert "${{ github.event.pull_request" not in run, step.get("name")


def test_receiver_pr_tells_the_contributor_once_when_the_merge_fails():
	path = next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml")
	merge = yaml.safe_load(path.read_text())["jobs"]["merge"]
	steps = merge["steps"]
	names = [s.get("id") for s in steps]
	assert "merge" in names
	merge_step = next(s for s in steps if s.get("id") == "merge")
	assert "gh pr merge" in merge_step["run"] and "gh workflow run" not in merge_step["run"]
	comment = next(s for s in steps if "receiver-uploads:not-mergeable" in s.get("run", ""))
	assert steps.index(comment) > steps.index(merge_step)
	# Only after a merge refused for a real conflict, not after a failed start of the results workflow.
	assert comment["if"] == "failure() && steps.merge.outcome == 'failure' && steps.merge.outputs.conflict == 'true'"
	run = comment["run"]
	marker = "<!-- receiver-uploads:not-mergeable -->"
	assert marker in run and "grep -qF" in run and "issues/$NUMBER/comments" in run and "--paginate" in run
	assert run.index("grep -qF") < run.index("gh pr comment")  # looks for an earlier comment first
	assert "Sync fork" in run and "upload again from the receiver" in run and "resolve the conflict" in run
	assert comment["env"]["GH_TOKEN"] == "${{ github.token }}"
	assert "secrets." not in path.read_text()
	assert not any("checkout" in str(s.get("uses", "")) for s in steps)  # nothing of the pull request is run


def test_tests_can_be_started_and_run_after_an_automatic_merge():
	"""A merge with the workflow token starts no push workflows: the merge job starts tests and results on main
	itself, after the merge (tests.yml must therefore accept workflow_dispatch)."""
	tests = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "tests.yml").read_text())
	trigger = tests[True] if True in tests else tests["on"]
	assert {"push", "pull_request", "workflow_dispatch"} <= set(trigger)
	merge = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())["jobs"]["merge"]
	steps = merge["steps"]
	merge_step = next(s for s in steps if s.get("id") == "merge")
	look = next(s for s in steps if s.get("id") == "merged")
	start = next(s for s in steps if "gh workflow run" in s.get("run", ""))
	# auto-merge: GitHub merges once the required checks pass; the workflows start only after the merge happened
	assert steps.index(merge_step) < steps.index(look) < steps.index(start)
	assert start["if"] == "steps.merged.outputs.merged == 'true'" and "if" not in look
	run = start["run"]
	assert "gh workflow run tests.yml --repo \"$REPO\" --ref main" in run
	assert "gh workflow run results.yml --repo \"$REPO\" --ref main" in run
	assert run.index("tests.yml") < run.index("results.yml") and "set -eu" in run
	assert merge["permissions"]["actions"] == "write"  # needed for gh workflow run
	# merged later: the end of the tests of the pull request starts them, from a job that can do nothing else
	receiver = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())
	assert (receiver[True] if True in receiver else receiver["on"])["workflow_run"] == {"workflows": [tests["name"]], "types": ["completed"]}
	later = receiver["jobs"]["start"]
	assert later["permissions"] == {"actions": "write", "pull-requests": "read"}
	assert "github.event.workflow_run.event == 'pull_request'" in later["if"]  # not after the run it starts itself
	assert [s for s in later["steps"] if "uses" in s] == []


def test_merge_subject_names_the_services():
	"""The subject says "transponders and services" when the scan has s: lines: the check job gives one of two fixed
	values (from scripts/checks/receiver_pr.py --what), the merge job accepts nothing else."""
	path = next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml")
	data = yaml.safe_load(path.read_text())
	check, merge = data["jobs"]["check"], data["jobs"]["merge"]
	assert check["outputs"]["what"] == "${{ steps.check.outputs.what }}"
	run = next(s for s in check["steps"] if s.get("id") == "check")["run"]
	assert "--what /tmp/what" in run
	assert 'echo "what=transponders and services" >> "$GITHUB_OUTPUT"' in run and 'echo "what=transponders" >> "$GITHUB_OUTPUT"' in run
	merge_step = next(s for s in merge["steps"] if s.get("id") == "merge")
	assert merge_step["env"]["WHAT"] == "${{ needs.check.outputs.what }}"
	assert 'case "$WHAT" in "transponders and services") ;; *) WHAT=transponders ;; esac' in merge_step["run"]
	assert '--subject "receiver: $NAME: $WHAT (#$NUMBER)"' in merge_step["run"]


def test_release_workflow_is_least_privilege_and_checks_the_version():
	path = next(p for p in WORKFLOWS if p.name == "release.yml")
	data = yaml.safe_load(path.read_text())
	assert data["permissions"] == {}
	job = data["jobs"]["release"]
	assert job["permissions"] == {"contents": "write"}
	trigger = data[True] if True in data else data["on"]
	assert trigger == {"push": {"tags": ["v*"]}}
	text = path.read_text()
	for needed in ("build_ipk.py --print-version", "opkg_index.py", "release_notes.py", "SHA256SUMS", "gh release create"):
		assert needed in text
	for step in job["steps"]:
		assert "${{" not in step.get("run", ""), step.get("name")  # values only via env


def test_operators_workflow_is_weekly_least_privilege_and_never_merges():
	path = next(p for p in WORKFLOWS if p.name == "satellites-operators.yml")
	data = yaml.safe_load(path.read_text())
	trigger = data[True] if True in data else data["on"]
	assert "workflow_dispatch" in trigger
	(cron,) = [s["cron"] for s in trigger["schedule"]]
	minute, hour, day, month, weekday = cron.split()[:5]
	assert minute.isdigit() and int(minute) != 0 and day == "*" and month == "*" and weekday.isdigit()  # weekly, not on :00
	assert data["permissions"] == {}
	# The job that reads CelesTrak, the SEC and the fleet pages (headless browser) only reads; the job that writes
	# takes its artifacts.
	job, writer = data["jobs"]["propose"], data["jobs"]["pull-request"]
	assert job["permissions"] == {"contents": "read"}
	assert writer["permissions"] == {"contents": "write", "pull-requests": "write", "actions": "write"} and writer["needs"] == "propose"
	text = path.read_text()
	for needed in ("satellites/positions_sources_cached.py", "satellites/check_operators.py", "satellites/operators_update.py", "satellites/operators_md.py",
			"commit_subject.py operators", "gh pr create", "gh pr edit", "gh pr close", "celestrak-geo.json",
			"scripts/common/fetch_branch.sh results", "--tv /tmp/tv --tv inputs/feeds", "--json /tmp/fleet.json",
			"--fleet /tmp/fleet.json", "--fleets inputs/fleets", '--itu "$itu"', "itu=positions/itu.xlsx",
			"satellites/fetch_script_pages.py curated/satellites/operators.json --out /tmp/script-pages.json", "--rendered /tmp/script-pages.json",
			"pip install -q --require-hashes -r requirements-playwright.txt", "playwright install --with-deps --only-shell chromium",
			"scripts/satellites/sec_fleets.py curated/satellites/operators.json --fleets inputs/fleets --cache sources-cache/sec-fleets.json",
			"--sec /tmp/sec-status.json", "operators/sec-fleets.json", "git add curated/satellites/operators.json curated/satellites/operators.md inputs/fleets"):
		assert needed in text, needed
	# The pages built by scripts: Playwright pinned to one version, read before the fleet check uses their text.
	import re
	assert re.fullmatch(r"\d+\.\d+\.\d+", job["env"]["PLAYWRIGHT_VERSION"])
	names = [step.get("name", "") for step in job["steps"]]
	fetch = next(i for i, n in enumerate(names) if n.startswith("Fleet pages built by scripts"))
	assert fetch < names.index("Fleet pages (access and names on the page; nothing changed)") < names.index("Proposals")
	# The reports at the SEC: read before the proposals; the User-Agent override is an optional repository variable.
	sec = next(i for i, n in enumerate(names) if n.startswith("Fleet lists from the reports at the SEC"))
	assert sec < names.index("Proposals")
	# Only the secret (masked in the logs); no fallback to a repository variable, which would show the address
	assert job["steps"][sec]["env"] == {"SEC_USER_AGENT": "${{ secrets.SEC_USER_AGENT }}"}
	assert "vars.SEC_USER_AGENT" not in text
	assert "gh pr merge" not in text and "--auto" not in text
	# the workflow token only, plus the contact address for the SEC (a secret so the address is masked in the logs;
	# the workflow never runs code of a pull request)
	assert text.replace("secrets.SEC_USER_AGENT", "").count("secrets.") == 0
	pushes = [line.strip() for line in text.splitlines() if "git push" in line and not line.strip().startswith("#")]
	assert pushes == ['git push -q --force origin "HEAD:refs/heads/$BRANCH"']  # only the bot branch is force-pushed
	assert writer["env"]["BRANCH"] == "operators-update"
	for step in job["steps"] + writer["steps"]:
		assert "${{" not in step.get("run", ""), step.get("name")  # values only via env


def test_the_operators_pull_request_starts_the_tests_on_its_branch():
	"""A push or pull request made with the workflow token starts no workflows (the
	pull_request run of tests waits for approval and skips its jobs for a branch of this repository anyway), so the job
	pull-request starts tests.yml itself on the bot branch with workflow_dispatch, which the workflow token may do. The
	run tests the head commit of the branch, so its checks show on the pull request. No extra secret: the workflow token
	with actions: write (only in that job; the job that reads third-party data keeps read rights only)."""
	path = next(p for p in WORKFLOWS if p.name == "satellites-operators.yml")
	data = yaml.safe_load(path.read_text())
	trigger = data[True] if True in data else data["on"]
	assert set(trigger) == {"schedule", "workflow_dispatch"}  # never on pull requests: nothing of a fork runs here
	assert data["jobs"]["propose"]["permissions"] == {"contents": "read"}
	(step,) = [s for s in data["jobs"]["pull-request"]["steps"] if s.get("name", "").startswith("Pull request")]
	run = step["run"]
	assert step["env"] == {"GH_TOKEN": "${{ github.token }}"}
	start = 'gh workflow run tests.yml --repo "$GITHUB_REPOSITORY" --ref "$BRANCH"'
	assert run.count(start) == 1
	# after the push and after the pull request is opened or updated; not when nothing is proposed
	assert run.index("git push -q --force") < run.index(start)
	assert run.index("gh pr create") < run.index(start) and run.index("gh pr edit") < run.index(start)
	assert run.index('if [ "$RESULT" != changed ]') < run.index(start)
	# an unchanged branch is only tested again when its head commit has no tests run yet
	assert 'gh run list --repo "$GITHUB_REPOSITORY" --workflow tests.yml --commit "$head"' in run
	tests = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "tests.yml").read_text())
	assert "workflow_dispatch" in (tests[True] if True in tests else tests["on"])

# Steps that download or parse data of third parties (sources, CelesTrak, ITU, SEC, fleet pages, the browser).
THIRD_PARTY = ("open_sources_cached.py", "satellites/positions_sources_cached.py", "cables-terrestrial/check_official.py fetch",
	"cables-terrestrial/sources.py",
	"scripts/results/compare.sh", "satellites/fetch_script_pages.py", "playwright", "satellites/sec_fleets.py", "satellites/check_operators.py",
	"satellites/operators_update.py", "pip install", "curl ")


def test_operators_proposals_are_checked_before_a_pull_request():
	"""The proposals step comes before the check of the proposed file (tests/generator/test_operators_md.py), and a failed proposal
	opens no pull request. No copy under the path of before (operators.json directly in data/) is written any more."""
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "satellites-operators.yml").read_text())
	steps = data["jobs"]["propose"]["steps"]
	names = [step.get("name", "") for step in steps]
	propose, check = names.index("Proposals"), next(i for i, n in enumerate(names) if n.startswith("Check the proposed file"))
	assert propose < check
	assert "data/" "operators.json" not in yaml.safe_dump(data)
	assert "tests/generator/test_operators_md.py" in steps[check]["run"]
	pr = [s for s in data["jobs"]["pull-request"]["steps"] if s.get("name", "").startswith("Pull request")]
	assert pr and all(s["if"].startswith("needs.propose.result == 'success'") for s in pr)

@pytest.mark.parametrize("name", ["results.yml", "satellites-operators.yml", "cables-terrestrial-sources.yml"])
def test_third_party_data_is_read_without_write_rights(name):
	"""No job with a write permission runs a step that downloads or parses data of third parties (or installs
	packages); every job that does has a checkout without stored credentials, and the token reaches git only in the
	steps that read branches of this repository (scripts/common/git_read_auth.sh), never in those steps."""
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == name).read_text())
	assert data["permissions"] == {}
	readers = 0
	for job_name, job in data["jobs"].items():
		perms = job.get("permissions") or {}
		writes = "write" in perms.values()
		third = [s for s in job["steps"] if any(m in s.get("run", "") for m in THIRD_PARTY)]
		if writes:
			assert not third, f"{name}: job {job_name} writes and runs {[s.get('name') for s in third]}"
			continue
		if third:
			readers += 1
			checkout = next(s for s in job["steps"] if "actions/checkout" in str(s.get("uses", "")))
			assert checkout["with"]["persist-credentials"] is False, job_name
			for s in third:
				assert "GH_TOKEN" not in (s.get("env") or {}), s.get("name")
				assert "git_read_auth.sh" not in s.get("run", ""), s.get("name")
	# results: "fast-tests" installs the test tools (pip) next to "compare", also with read rights only
	assert readers == (2 if name == "results.yml" else 1)


def test_a_results_run_that_does_not_publish_gets_an_issue_and_the_caches_are_saved_anyway():
	"""A failed results run after a bot merge is seen, and the caches are written by a job of their own."""
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "results.yml").read_text())
	jobs = data["jobs"]
	assert jobs["report-failure"]["permissions"] == {"issues": "write"}
	assert "results-failed" in jobs["report-failure"]["steps"][0]["run"]
	assert jobs["save-cache"]["if"] == "always() && needs.compare.result != 'skipped' && github.ref == 'refs/heads/main'"
	assert jobs["publish"]["needs"] == ["compare", "save-cache", "fast-tests"]
	assert jobs["publish"]["if"] == ("needs.compare.result == 'success' && needs.compare.outputs.publish == 'true'"
		" && github.ref == 'refs/heads/main'")
	assert jobs["publish-dev"]["needs"] == ["compare", "fast-tests"]  # never code with a red test either
	assert "fast-tests" in jobs["report-failure"]["needs"]
	runs = "\n".join(s.get("run", "") for s in jobs["publish"]["steps"])
	assert "publish_branch.sh latest results" in runs and "monitor.py issue out/state/monitor.json" in runs
	assert "monitor.py collect" in "\n".join(s.get("run", "") for s in jobs["compare"]["steps"])
	# The next run that publishes closes the open results-failed issue again (last step of publish).
	last = jobs["publish"]["steps"][-1]
	assert "results-failed" in last["run"] and "gh issue close" in last["run"]
	assert jobs["publish"]["permissions"]["issues"] == "write"


def _writes(data):
	"""Whether a workflow or one of its jobs gets a write permission."""
	def write(perms):
		return perms == "write-all" or (isinstance(perms, dict) and "write" in perms.values())
	return write(data.get("permissions")) or any(write(job.get("permissions")) for job in data["jobs"].values())


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_actions_are_pinned_to_a_commit(path):
	# A moved tag of an action can not run new code in these workflows: every action, in every workflow (also
	# the ones that only read, such as tests, the only signal that the data on main is still right), is pinned to a
	# full commit SHA, with its version as a comment (`uses: owner/action@<40 hex> # v7`).
	import re
	lines = [l.strip() for l in path.read_text().splitlines() if re.match(r"\s*(- )?uses:", l)]
	assert lines, path.name
	for line in lines:
		assert re.fullmatch(r"(- )?uses: [\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+(\.\d+)*", line), f"{path.name}: {line}"


def test_the_workflows_that_write_are_the_expected_ones():
	writing = {p.name for p in WORKFLOWS if _writes(yaml.safe_load(p.read_text()))}
	assert {"receiver-uploads.yml", "results.yml", "release.yml", "satellites-operators.yml", "cables-terrestrial-sources.yml"} <= writing


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_an_artifact_is_never_unpacked_over_the_checkout_in_a_job_that_writes(path):
	"""download-artifact without a path unpacks into the workspace; in a job with write rights an artifact could
	so replace the scripts of the checkout that then run with the token. Every download in such a job goes below
	runner.temp (or /tmp); what it needs in the workspace it moves there by name."""
	data = yaml.safe_load(path.read_text())
	top = data.get("permissions")
	for name, job in data["jobs"].items():
		perms = job.get("permissions", top)
		writes = perms == "write-all" or (isinstance(perms, dict) and "write" in perms.values())
		if not writes:
			continue
		for step in job.get("steps", []):
			if str(step.get("uses", "")).startswith("actions/download-artifact"):
				where = str((step.get("with") or {}).get("path", ""))
				assert where.startswith(("${{ runner.temp }}", "/tmp/")), f"{path.name}: job {name}: download-artifact to {where!r}"


def test_the_operators_branch_is_pushed_when_any_proposed_file_changed():
	"""The check "branch already has these proposals" compared only data/, so a new fleet list alone was never
	pushed. Every path the commit adds is in the comparison (and the base is compared too)."""
	text = next(p for p in WORKFLOWS if p.name == "satellites-operators.yml").read_text()
	added = re.search(r"git add ([^\n]+)", text).group(1).split()
	compared = re.search(r"git diff --quiet FETCH_HEAD HEAD -- ([^\\\n]+)", text).group(1).split()
	for path in added:
		assert any(path == c.rstrip("/") or path.startswith(c.rstrip("/") + "/") for c in compared), (path, compared)
	assert '"$(git rev-parse FETCH_HEAD^)" = "$(git rev-parse HEAD^)"' in text


def test_open_pull_requests_of_an_account_and_a_receiver_changed_on_main_stop_the_automatic_merge():
	"""The check passes the number of the author's earlier open pull requests (--earlier-open, counted for the
	receiver limit), and the merge job compares main with the base the check saw: when the receiver's files changed
	there (another pull request of the same receiver was merged), it does not merge and asks for a review."""
	path = next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml")
	data = yaml.safe_load(path.read_text())
	check, merge = data["jobs"]["check"], data["jobs"]["merge"]
	assert check["outputs"]["base_sha"] == "${{ steps.check.outputs.base_sha }}"
	run = next(s["run"] for s in check["steps"] if s.get("id") == "check")
	assert '--earlier-open "$earlier"' in run and "gh pr list" in run and "--author \"$AUTHOR\"" in run
	assert 'echo "base_sha=$(git rev-parse "origin/$BASE")" >> "$GITHUB_OUTPUT"' in run
	step = next(s for s in merge["steps"] if s.get("id") == "merge")
	assert step["env"]["BASE_SHA"] == "${{ needs.check.outputs.base_sha }}"
	text = step["run"]
	assert 'compare/$BASE_SHA...main' in text and 'inputs/receivers/$NAME.' in text and "needs-review" in text
	assert text.index("receiver_unchanged\n") < text.index("gh pr merge")


MINIMUM_PYTHON = "3.9"  # The oldest version the generator and the plugin support
NEWEST_PYTHON = "3.14"  # the newest Python release, an extra job of the unit tests


def test_every_workflow_with_python_uses_the_same_fixed_version():
	"""One fixed version everywhere; the tests also run on the oldest supported version (matrix of tests.yml)."""
	versions = set()
	for path in WORKFLOWS:
		data = yaml.safe_load(path.read_text())
		for job in data["jobs"].values():
			matrix = (job.get("strategy") or {}).get("matrix") or {}
			for step in job.get("steps", []):
				if "actions/setup-python" in str(step.get("uses", "")):
					version = str(step["with"]["python-version"])
					if version == "${{ matrix.python }}":
						assert path.name == "tests.yml", path.name
						continue
					versions.add(version)
			if matrix:
				assert path.name == "tests.yml" or list(matrix) == ["part"], path.name  # part: one version, tests divided
	assert len(versions) == 1
	results = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "results.yml").read_text())
	assert any("actions/setup-python" in str(s.get("uses", "")) for s in results["jobs"]["compare"]["steps"])
	tests = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "tests.yml").read_text())
	# and on the newest Python (3.14), so a change of the language shows before an image has it
	assert [x["python"] for x in tests["jobs"]["unit"]["strategy"]["matrix"]["include"]] == [versions.pop(), MINIMUM_PYTHON, NEWEST_PYTHON]
	for name in ("part", "unit"):
		assert tests["jobs"][name]["runs-on"] == FORK_TESTS.replace("FALLBACK", "matrix.os")
		assert tests["jobs"][name]["strategy"]["fail-fast"] is False


def _tests_workflow():
	return yaml.safe_load(next(p for p in WORKFLOWS if p.name == "tests.yml").read_text())


def test_runs_on_main_after_merges_wait_and_join():
	"""Runs of one branch wait for each other (one runs, one waits, a newer one replaces
	the waiting one, nothing running is cancelled), so merges in a row are tested by one run of the newest main; a pull
	request keeps a group of its own."""
	c = _tests_workflow()["concurrency"]
	assert c["cancel-in-progress"] is False
	group = c["group"]
	assert "github.ref" in group and "github.event.pull_request.number" in group
	assert "github.event_name == 'pull_request'" in group
	assert "github.sha" not in group and "github.run_id" not in group  # one group per branch, not per run


def test_a_pull_request_from_a_branch_of_this_repository_is_not_tested_twice():
	"""tests.yml runs on pull_request (every pull request, from a fork or from a branch of this repository) and on
	a push to main only, so a branch with a pull request is tested once. No job is skipped on a pull request: a skipped
	job counts as a passed required check (the main ruleset requires unit and lint)."""
	data = _tests_workflow()
	trigger = data[True] if True in data else data["on"]
	assert trigger["push"] == {"branches": ["main"]} and trigger["pull_request"] is None
	for name, job in data["jobs"].items():
		if name == "sonar":  # no required check; holds the token, so never for a fork (test_sonarcloud.py)
			assert job["if"] == NO_FORK
		elif name == "unit":  # after the parts, also when one of them failed (test_split_tests.py)
			assert job["if"] == "always()"
		else:
			assert "if" not in job, name
		for step in job["steps"]:
			if "actions/checkout" in str(step.get("uses", "")):
				assert step["with"]["persist-credentials"] is False, name


def test_lint_runs_pinned_tools_on_the_generator_and_the_workflows():
	"""Pyflakes on the generator and its scripts, actionlint on the workflows (a pinned release, checked against
	its SHA-256 before it runs)."""
	lint = _tests_workflow()["jobs"]["lint"]
	runs = "\n".join(str(step.get("run", "")) for step in lint["steps"])
	assert "pip install -q --require-hashes -r requirements-dev.txt" in runs and "python3 -m pyflakes dvbgen scripts" in runs
	assert "/shellcheck\" -x -s sh -e SC2100 scripts/*/*.sh" in runs
	# The clients too
	assert "python3 -m pyflakes clients/common clients/enigma2 clients/enigma2-lite clients/tvheadend" in runs
	step = next(s for s in lint["steps"] if "actionlint" in str(s.get("run", "")))
	assert re.fullmatch(r"\d+\.\d+\.\d+", step["env"]["VERSION"]) and re.fullmatch(r"[0-9a-f]{64}", step["env"]["SHA256"])
	assert 'sha256sum -c -' in step["run"] and step["run"].index("sha256sum") < step["run"].index("./actionlint")
	assert "--proto =https" in step["run"]


def test_the_release_runs_every_test():
	"""The release left out the check and publish tests, the two with the most consequences; they are marked slow
	instead (tests/conftest.py) and run in every CI run and in the release."""
	release = next(p for p in WORKFLOWS if p.name == "release.yml").read_text()
	assert "--ignore" not in release and '-m "not slow"' not in release
	assert "--ignore" not in next(p for p in WORKFLOWS if p.name == "tests.yml").read_text()
	root = Path(__file__).resolve().parents[1]  # tests/
	for name in ("test_check_receiver_pr.py", "test_publish_branch.py"):
		assert "pytestmark = pytest.mark.slow" in next(root.rglob(name)).read_text(), name
	assert '"slow:' in (root / "conftest.py").read_text()


def test_the_release_has_more_time_than_its_tests_alone():
	"""The release runs all tests in one job and then builds and publishes, on the same runners."""
	def limit(workflow, job):
		return yaml.safe_load(next(p for p in WORKFLOWS if p.name == workflow).read_text())["jobs"][job]["timeout-minutes"]
	assert limit("release.yml", "release") >= limit("tests.yml", "part") + 10


@pytest.mark.parametrize("workflow, job, select, divided", [("tests.yml", "part", "", ' --part "$PART" --part-report tests-part.json'),
	("results.yml", "fast-tests", ' -m "not slow"', ' --part "$PART/3"'), ("release.yml", "release", "", "")], ids=["part", "fast-tests", "release"])
def test_the_ci_tests_run_in_parallel_with_a_capped_number_of_workers(workflow, job, select, divided):
	"""The unit tests, the fast tests of the results run and the tests of a release use pytest-xdist: one worker per core (`-n auto`),
	at most TEST_WORKERS (repository variable, default 6). Up to four self-hosted runners share one host of 24 cores,
	so 6 per job fills it without overcommitting; GitHub's runners have fewer cores and get one worker per core.
	`-n auto` alone would start one worker per core of the host in every job."""
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == workflow).read_text())
	steps = [s for s in data["jobs"][job]["steps"] if "pytest" in s.get("run", "")]
	assert len(steps) == 1, [s.get("name") for s in steps]
	step = steps[0]
	assert step["run"] == 'python3 -m pytest -q tests%s -n auto --maxprocesses "$TEST_WORKERS"%s' % (select, divided)
	assert step["env"]["TEST_WORKERS"] == "${{ vars.TEST_WORKERS || '6' }}"
	assert set(step["env"]) <= {"TEST_WORKERS", "PYTEST_ADDOPTS", "COVERAGE_DIR", "COVERAGE_CORE", "NEEDS_EXTRA_MODULES", "PART"}  # the job part: coverage, twisted and opencv
	assert any("pip install -q --require-hashes -r requirements-dev.txt" in s.get("run", "") for s in data["jobs"][job]["steps"])
	# with --require-hashes every dependency of the plugin is pinned too; no environment marker, so 3.9 gets it as well
	assert {"pytest-xdist", "execnet"} <= set(requirement_names("requirements-dev.txt"))
	text = (Path(__file__).resolve().parents[2] / "requirements-dev.txt").read_text()
	assert re.search(r"^pytest-xdist==[0-9.]+ \\$", text, re.M) and re.search(r"^execnet==[0-9.]+ \\$", text, re.M)


def test_the_merge_always_sets_its_own_subject_and_an_empty_body():
	"""The squash commit on main never takes text from the contributor: not the PR title as subject (there is no
	merge without --subject any more) and not the commit messages or description (with Co-authored-by trailers) as body.
	The name comes from the check job, which validated it, not from the list of changed files."""
	path = next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml")
	data = yaml.safe_load(path.read_text())
	check, merge = data["jobs"]["check"], data["jobs"]["merge"]
	assert check["outputs"]["name"] == "${{ steps.check.outputs.name }}"
	run = next(s for s in check["steps"] if s.get("id") == "check")["run"]
	assert "--name-out /tmp/name" in run
	merge_step = next(s for s in merge["steps"] if s.get("id") == "merge")
	assert merge_step["env"]["NAME"] == "${{ needs.check.outputs.name }}"
	calls = [line for line in merge_step["run"].splitlines() if "gh pr merge" in line]
	assert len(calls) == 1
	command = merge_step["run"][merge_step["run"].index("gh pr merge"):]
	assert '--subject "receiver: $NAME: $WHAT (#$NUMBER)"' in command and '--body ""' in command
	assert "gh pr view" not in merge_step["run"]


def test_the_fetch_of_a_receiver_pull_request_uses_the_size_limit_of_the_check():
	"""One limit. The fetch filter comes from scripts/checks/receiver_pr.py (MAX_BYTES), not a number of its own, and
	the check step fetches nothing later (GIT_NO_LAZY_FETCH)."""
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())
	steps = data["jobs"]["check"]["steps"]
	fetch = next(s for s in steps if "refs/pull/$NUMBER/head" in s.get("run", ""))["run"]
	assert 'filter=$(python3 scripts/checks/receiver_pr.py --print-filter)' in fetch and '--filter="$filter"' in fetch
	assert not re.search(r"blob:limit=\d", fetch)
	check = next(s for s in steps if s.get("id") == "check")
	assert check["env"]["GIT_NO_LAZY_FETCH"] == "1"


def test_the_generator_runs_with_the_scan_before_the_merge():
	"""The check job runs the generator (base code, cached open sources, the previous output) with the scan before
	pass or review; a failure fails the pull request. The generator gets no token in its environment."""
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())
	steps = data["jobs"]["check"]["steps"]
	names = [s.get("name", "") for s in steps]
	inputs = next(i for i, n in enumerate(names) if n.startswith("Inputs of the generator check"))
	check = next(i for i, s in enumerate(steps) if s.get("id") == "check")
	assert inputs < check
	assert "raw-cache/open-sources.zip" in steps[inputs]["run"] and "satellites.xml results" in steps[inputs]["run"]
	restore = next(i for i, s in enumerate(steps) if s.get("uses", "").startswith("actions/cache/restore@"))
	assert restore < inputs and steps[restore]["with"]["path"] == "raw-cache/open-sources.zip"
	run = steps[check]["run"]
	gen = run.index("env -u GH_TOKEN sh scripts/checks/receiver_generate.sh")
	assert run.index("scripts/checks/receiver_pr.py") < gen < run.index('case $code in')
	assert "code=1" in run[gen:run.index('case $code in')]
	# Exit code 2 of the generator check (it stops without the scan too) is a review, not a refusal
	block = run[gen:run.index('case $code in')]
	assert "gen=$?" in block and "2) " in block and "code=3" in block and "not caused by this scan" in block
	assert "previous-$f.xml" in steps[inputs]["run"] and "state/satellites-retention.json results" in steps[inputs]["run"]


def test_the_generator_check_gets_the_official_feeds_and_the_state_of_the_results_run():
	"""The feeds of the official sources vote in the results run. The check of a scan did not have them: its terrestrial.xml had
	other regions than the published one, so every scan went to review."""
	steps = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())["jobs"]["check"]["steps"]
	run = next(s["run"] for s in steps if s.get("name", "").startswith("Inputs of the generator check"))
	script = (Path(__file__).resolve().parents[2] / "scripts" / "checks" / "receiver_generate.sh").read_text()
	for source, name in (("cables-terrestrial/cables-terrestrial-feeds.zip cache", "cables-terrestrial-feeds.zip"),
			("cables-terrestrial/list-dates.json cache", "list-dates.json")):
		assert f"get {source} /tmp/gen/{name}\n" in run and f'"$W/{name}"' in script, name
	assert 'get "state/$f-retention.json" results "/tmp/gen/$f-retention.json"' in run
	assert 'get "metadata/$f-$n.json" results "/tmp/gen/previous-$f-$n.json"' in run and "for n in regions region-map" in run
	assert 'sources.py unpack "$FEEDS" "$W/open/network-feeds" --maintainers inputs/feeds' in script


def test_a_merge_refused_because_main_moved_is_tried_again():
	"""A merge refused with "Base branch was modified" / HTTP 405 is tried again up to 3 times with a growing
	wait; only a real conflict (mergeable_state "dirty") sets the output for the comment to the contributor."""
	merge = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())["jobs"]["merge"]
	run = next(s for s in merge["steps"] if s.get("id") == "merge")["run"]
	assert "until base_is_main && gh pr merge" in run and "base branch was modified|HTTP 405" in run
	assert '[ "$tries" -gt 3 ]' in run and "sleep $((tries * 20))" in run
	assert '--jq .mergeable_state)" = dirty' in run and 'echo "conflict=true" >> "$GITHUB_OUTPUT"' in run
	assert merge["timeout-minutes"] * 60 >= 120 + 300  # 20 + 40 + 60 s of retries; it does not wait for the tests


def requirement_names(name):
	"""The pinned requirements of a requirements file: every entry has an exact version and at least one hash."""
	text = (Path(__file__).resolve().parents[2] / name).read_text()
	entries = re.split(r"\n(?=[A-Za-z])", text[text.index("\n\n") + 2:].strip())
	pins = {}
	for entry in entries:
		first = entry.splitlines()[0]
		assert re.match(r"^[A-Za-z0-9_.-]+==[0-9][^ ;]*", first), first
		assert "--hash=sha256:" in entry, first
		pins[first.split("==")[0].lower()] = first.split("==")[1].split()[0]
	return pins


def test_python_tools_are_installed_with_pinned_versions_and_hashes():
	"""Every pip install of the workflows uses a requirements file with --require-hashes:
	requirements-dev.txt, requirements-tests-extra.txt (the Python 3.12 tests), or requirements-playwright.txt for the fleet pages built by scripts (its browser comes from
	Playwright's own download, cached under PLAYWRIGHT_VERSION, which must be the pinned version); every requirement
	has an exact version and at least one hash. Only wheels (--only-binary ':all:'): no setup script of a package runs
	while it is installed."""
	for path in WORKFLOWS:
		for line in path.read_text().splitlines():
			if "pip install" in line and not line.strip().startswith("#"):
				assert re.search(r"pip install -q --require-hashes -r requirements-(dev|playwright|tests-extra)\.txt --only-binary ':all:'(\s|$)", line), f"{path.name}: {line}"
	assert {"pytest", "pyyaml", "pyflakes"} <= set(requirement_names("requirements-dev.txt"))
	playwright = requirement_names("requirements-playwright.txt")
	assert set(playwright) == {"playwright", "greenlet"}  # with --require-hashes pip needs every dependency listed
	env = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "satellites-operators.yml").read_text())["jobs"]["propose"]["env"]
	assert env["PLAYWRIGHT_VERSION"] == playwright["playwright"]


def test_lua_is_installed_where_its_tests_must_run():
	"""The Python 3.12 job installs Lua 5.2 too; the tests of the Neutrino menu and checksum fail there without it."""
	steps = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "tests.yml").read_text())["jobs"]["part"]["steps"]
	install = next(s for s in steps if "lua5.2" in s.get("run", ""))
	run = next(s for s in steps if "pytest -q tests" in s.get("run", ""))
	assert install["if"] == "matrix.python == '3.12'" and steps.index(install) < steps.index(run)


def test_twisted_and_opencv_are_installed_where_their_tests_must_run():
	"""The Python 3.12 job installs them and sets NEEDS_EXTRA_MODULES, so a missing module fails the tests of
	tests/clients/enigma2/test_receiver_web.py instead of skipping them; no test file skips on them in its own way."""
	steps = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "tests.yml").read_text())["jobs"]["part"]["steps"]
	install = next(s for s in steps if "requirements-tests-extra.txt" in s.get("run", ""))
	run = next(s for s in steps if "pytest -q tests" in s.get("run", ""))
	assert install["if"] == "matrix.python == '3.12'" and steps.index(install) < steps.index(run)
	assert run["env"]["NEEDS_EXTRA_MODULES"] == "${{ matrix.python == '3.12' && '1' || '' }}"
	extra = requirement_names("requirements-tests-extra.txt")
	assert {"twisted", "opencv-python-headless", "numpy"} <= set(extra)
	dev = requirement_names("requirements-dev.txt")
	assert all(dev[n].rstrip(";") == extra[n] for n in set(dev) & set(extra))  # one version where both files pin a package
	tests = Path(__file__).resolve().parents[1]
	assert not [p.name for p in tests.rglob("test_*.py") if re.search(r'importorskip\("(cv2|numpy|twisted)', p.read_text(encoding="utf-8"))]


def test_cables_terrestrial_sources_weekly_split_and_saved_in_the_cache_branch():
	"""The feeds of official sources are fetched weekly by a job without write rights; the job that writes
	only saves the zip in the cache branch; the official-sources workflow is gone."""
	assert not any(p.name == "official-sources.yml" for p in WORKFLOWS)
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "cables-terrestrial-sources.yml").read_text())
	on = data[True] if True in data else data["on"]
	assert on["schedule"] == [{"cron": "23 4 * * 2"}] and set(on["workflow_dispatch"]["inputs"]) == {"force", "only"}
	build, save = data["jobs"]["build"], data["jobs"]["save"]
	assert build["permissions"] == {"contents": "read"} and save["permissions"] == {"contents": "write"}
	runs = "\n".join(s.get("run", "") for s in save["steps"])
	assert "save_cache.sh" in runs and "cables-terrestrial/cables-terrestrial-feeds.zip" in runs
	fetch = next(s for s in build["steps"] if "sources.py fetch raw" in s.get("run", ""))
	export = next(s for s in build["steps"] if "sources.py export raw" in s.get("run", ""))
	# the feeds are made also when the download was stopped, and the downloads stop by themselves before the step does
	from dvbgen.official import feeds
	assert export["if"].startswith("always()") and "raw/index.json" in export["if"]
	assert feeds.RUN_TIME + feeds.SOURCE_TIME < fetch["timeout-minutes"] * 60 < build["timeout-minutes"] * 60


def test_the_release_only_publishes_a_tag_on_main(tmp_path):
	"""A tag on a commit that is not on main (a branch, a fork's commit) fails before anything is built; the check of
	the runbook is done by the workflow itself."""
	import subprocess
	job = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "release.yml").read_text())["jobs"]["release"]
	checkout = next(s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout"))
	assert checkout["with"]["fetch-depth"] == 0 and checkout["with"]["persist-credentials"] is False
	names = [s.get("name", "") for s in job["steps"]]
	step = next(s for s in job["steps"] if "merge-base --is-ancestor" in s.get("run", ""))
	assert names.index(step["name"]) < min(i for i, s in enumerate(job["steps"]) if "pytest" in s.get("run", ""))
	git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]

	def run(*args):
		subprocess.run(git + list(args), cwd=tmp_path, check=True, capture_output=True)
	run("init", "-q", "-b", "main")
	run("commit", "-q", "--allow-empty", "-m", "one")
	run("update-ref", "refs/remotes/origin/main", "HEAD")
	on_main = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path, capture_output=True, text=True).stdout.strip()
	run("checkout", "-q", "-b", "side")
	run("commit", "-q", "--allow-empty", "-m", "two")
	off_main = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path, capture_output=True, text=True).stdout.strip()
	for sha, ok in ((on_main, True), (off_main, False)):
		env = dict(os.environ, GITHUB_SHA=sha, TAG="v9.9", **{k: v for k, v in step.get("env", {}).items() if "${{" not in str(v)})
		r = subprocess.run(["bash", "-c", step["run"]], cwd=tmp_path, env=env, capture_output=True, text=True)
		assert (r.returncode == 0) == ok, r.stdout + r.stderr
	assert "not on main" in r.stdout + r.stderr


def test_receiver_pr_merges_only_into_main():
	"""The pull request's base can be changed after the check (to a data branch such as results or history).
	A change of the base starts the workflow again (edited, for any base branch), which cancels the running one (the
	concurrency group of the pull request); the check only runs for base main; and the merge job reads the base from
	the API right before every merge attempt and stops unless it is still main."""
	path = next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml")
	data = yaml.safe_load(path.read_text())
	on = data[True] if True in data else data["on"]
	trigger = on["pull_request_target"]
	assert "edited" in trigger["types"] and "branches" not in trigger
	assert data["concurrency"]["cancel-in-progress"] is True
	check_if = data["jobs"]["check"]["if"]
	assert "github.event.pull_request.base.ref == 'main'" in check_if
	assert "github.event.action != 'edited' || github.event.changes.base" in check_if
	run = next(s["run"] for s in data["jobs"]["merge"]["steps"] if s.get("id") == "merge")
	lines = run.splitlines()
	merge = next(i for i, line in enumerate(lines) if "gh pr merge" in line)
	guard = next(i for i, line in enumerate(lines) if "base_is_main" in line and "gh pr merge" in line)
	assert guard == merge  # the base is read in the same condition, right before each attempt
	assert 'gh api "repos/$REPO/pulls/$NUMBER" --jq .base.ref' in run and '= main' in run
	assert '--match-head-commit "$HEAD_SHA"' in run


def _receiver_uploads_group(event):
	"""The concurrency group receiver-uploads.yml gives an event: && and || of GitHub's expressions return one of their
	values, as "and" and "or" of Python do."""
	group = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())["concurrency"]["group"]

	def value(match):
		out = event
		for key in match.group(1).split("."):
			out = (out or {}).get(key)
		return repr(out)

	def expression(match):
		text = re.sub(r"github\.event\.([a-z_.]+)", value, match.group(1))
		text = re.sub(r"!(?!=)", " not ", text).replace("&&", " and ").replace("||", " or ")
		return str(eval(text, {"__builtins__": {}}))  # only the text of our own workflow
	return re.sub(r"\$\{\{(.*?)\}\}", expression, group)


def test_an_edit_of_the_text_does_not_cancel_the_receiver_check():
	"""A review bot edits the description within a minute. That run checks nothing (the condition of the job check), so
	in the group of the check it cancelled the waiting check and the pull request stayed open without a word."""
	def group(action, number=7, **more):
		return _receiver_uploads_group({"action": action, "pull_request": {"number": number}, **more})
	check = group("opened")
	for changes in ({"body": {"from": "old"}}, {"title": {"from": "old"}}):
		assert group("edited", changes=changes) not in (check, group("closed"))
	# a new scan, and a change of the base (alone or with the text), do cancel the running check
	assert group("synchronize") == group("reopened") == check
	for more in ({}, {"body": {"from": "old"}}):
		assert group("edited", changes={"base": {"ref": {"from": "main"}}, **more}) == check
	assert group("closed") != check
	assert group("opened", number=8) != check
	assert _receiver_uploads_group({"action": "completed", "workflow_run": {"id": 99}}) not in (check, group("closed"))


@pytest.mark.parametrize("base, merged, files", [("main", True, ""), ("history", False, ""), ("results", False, ""),
	("main", True, "inputs/receivers/anna/other.lamedb5\\nREADME.md"), ("main", False, "inputs/receivers/Anna/box.lamedb5")])
def test_the_merge_step_stops_when_the_base_is_no_longer_main(tmp_path, base, merged, files):
	"""The merge step's script with a fake gh: the base the API gives now decides, not the one of the event; and the
	files of the receiver must be unchanged on main since the base of the check."""
	import subprocess
	merge = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())["jobs"]["merge"]
	run = next(s for s in merge["steps"] if s.get("id") == "merge")["run"]
	fake = tmp_path / "bin" / "gh"
	fake.parent.mkdir()
	fake.write_text("#!/bin/sh\necho \"$*\" >> \"$CALLS\"\n"
		"case \"$1 $2\" in \"api repos/o/r/pulls/7\") echo \"$BASE\" ;; esac\n"
		"case \"$*\" in *compare/base1...main*) printf \"$FILES\" ;; esac\nexit 0\n")
	fake.chmod(0o755)
	calls, out = tmp_path / "calls", tmp_path / "out"
	env = dict(os.environ, PATH=f"{fake.parent}:{os.environ['PATH']}", CALLS=str(calls), BASE=base, REPO="o/r",
		NUMBER="7", HEAD_SHA="abc", WHAT="transponders", NAME="anna/box", GITHUB_OUTPUT=str(out), BASE_SHA="base1",
		FILES=files)
	r = subprocess.run(["bash", "-e", "-c", run], env=env, capture_output=True, text=True, cwd=tmp_path)
	made = calls.read_text() if calls.exists() else ""
	assert ("pr merge 7" in made) is merged and (r.returncode == 0) is merged, (r.stdout, r.stderr, made)
	if not merged:
		assert ("changed on main since the check" if files else "no longer main") in r.stdout, r.stdout
		assert ("needs-review" in made) is bool(files)


@pytest.mark.parametrize("prs, expected", [
	([], ""),
	([{"number": 5, "isCrossRepository": False}], "5"),
	([{"number": 9, "isCrossRepository": True}], ""),
	([{"number": 9, "isCrossRepository": True}, {"number": 5, "isCrossRepository": False}], "5"),
])
def test_the_operators_job_only_takes_over_its_own_pull_request(tmp_path, prs, expected):
	"""A pull request from a fork whose branch is also called operators-update is never closed or given the
	bot's title and text: only a pull request with its head in this repository (isCrossRepository false) is used.
	The line of the workflow runs with a fake gh that gives only the fields asked for with --json and applies --jq."""
	import shutil
	import subprocess
	if not shutil.which("jq"):
		pytest.skip("jq is not installed")
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "satellites-operators.yml").read_text())
	runs = "\n".join(s.get("run", "") for job in data["jobs"].values() for s in job.get("steps", []))
	line = next(x.strip() for x in runs.splitlines() if x.strip().startswith("pr=$(gh pr list"))
	assert '--head "$BRANCH"' in line
	fake = tmp_path / "bin" / "gh"
	fake.parent.mkdir()
	fake.write_text(f"""#!{sys.executable}
import json, os, subprocess, sys
args = sys.argv[1:]
fields = args[args.index("--json") + 1].split(",")
rows = [{{k: v for k, v in pr.items() if k in fields}} for pr in json.loads(os.environ["PRS"])]
expr = args[args.index("--jq") + 1]
sys.stdout.write(subprocess.run(["jq", "-r", expr], input=json.dumps(rows), capture_output=True, text=True, check=True).stdout)
""")
	fake.chmod(0o755)
	env = dict(os.environ, PATH=f"{fake.parent}:{os.environ['PATH']}", PRS=json.dumps(prs), BRANCH="operators-update")
	r = subprocess.run(["bash", "-e", "-c", line + '\nprintf %s "$pr"'], env=env, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert r.stdout == expected

def test_the_generator_check_uses_the_repository_variables_of_the_results_run():
	"""The generator check of a receiver pull request computes with the same weights and switches as the results
	run (every repository variable of the step "Combine and report", same default), so a scan is not judged with other
	settings than the run that publishes it."""
	results = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "results.yml").read_text())
	combine = next(s for job in results["jobs"].values() for s in job.get("steps", [])
		if s.get("run", "").startswith("scripts/results/compare.sh"))
	variables = {k: v for k, v in combine["env"].items() if "vars." in str(v)}
	assert {"CABLES_TERRESTRIAL_FEEDS_VOTE", "SETTINGS_WEIGHT_OPENPLI_COMMUNITY"} <= set(variables)
	receiver = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())
	check = next(s for s in receiver["jobs"]["check"]["steps"] if s.get("id") == "check")
	assert "checks/receiver_generate.sh" in check["run"]
	for name, value in variables.items():
		assert check["env"].get(name) == value, name
	# the generator gets them through the environment of the step (only GH_TOKEN is taken out)
	assert "env -u GH_TOKEN sh scripts/checks/receiver_generate.sh" in check["run"]


def test_the_security_lines_of_the_receiver_workflow_stay():
	"""The lines that make the automatic merge safe are asserted one by one, so removing one turns the tests red:
	the merge only takes the head commit that was checked (--match-head-commit), the fetched commit is the head of the
	event (else the check stops), the checkout keeps no credentials, the generator runs without the token."""
	receiver = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())
	check, merge = receiver["jobs"]["check"], receiver["jobs"]["merge"]
	merge_step = next(s for s in merge["steps"] if s.get("id") == "merge")
	assert merge_step["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
	assert re.search(r'gh pr merge "\$NUMBER" --repo "\$REPO" --auto --squash --match-head-commit "\$HEAD_SHA"', merge_step["run"])
	fetch = next(s for s in check["steps"] if "refs/pull/$NUMBER/head" in s.get("run", ""))
	assert fetch["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
	run = fetch["run"]
	compare = '[ "$(git rev-parse FETCH_HEAD)" = "$HEAD_SHA" ] || {'
	assert compare in run and "exit 1" in run[run.index(compare):].split("\n")[0]
	assert run.index(compare) < run.index('git update-ref refs/remotes/pr/head "$HEAD_SHA"')
	checkout = next(s for s in check["steps"] if str(s.get("uses", "")).startswith("actions/checkout"))
	assert checkout["with"]["persist-credentials"] is False
	step = next(s for s in check["steps"] if s.get("id") == "check")
	assert "env -u GH_TOKEN sh scripts/checks/receiver_generate.sh" in step["run"]
	assert "sh scripts/checks/receiver_generate.sh" not in step["run"].replace("env -u GH_TOKEN sh scripts/checks/receiver_generate.sh", "")


FIXED_IPK = "enigma2-plugin-extensions-channellistsupdate_all.ipk"


def test_the_install_url_of_the_documentation_works_after_every_release(tmp_path):
	"""The documentation installs releases/latest/download/<name without version>; the release publishes the
	package under that name too (a copy made after the opkg index, so the feed lists one package; in SHA256SUMS)."""
	import subprocess
	root = Path(__file__).resolve().parents[2]
	job = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "release.yml").read_text())["jobs"]["release"]
	build = next(s for s in job["steps"] if "opkg_index.py" in s.get("run", ""))
	run = build["run"]
	assert run.index("opkg_index.py") < run.index(FIXED_IPK) < run.index("sha256sum")
	publish = next(s for s in job["steps"] if "gh release create" in s.get("run", ""))
	assert "dist/*.ipk" in publish["run"]
	# run the copy and the checksums of the step in a stand-in dist/ (the build and the index are not run here)
	dist = tmp_path / "dist"
	dist.mkdir()
	(dist / "enigma2-plugin-extensions-channellistsupdate_9.9_all.ipk").write_bytes(b"ipk")
	(dist / "enigma2-plugin-extensions-channellistsupdate-lite_9.9_all.ipk").write_bytes(b"lite")
	for name in ("Packages", "Packages.gz"):
		(dist / name).write_text("x")
	(dist / "channel-lists-update.sh").write_text("#!/bin/sh\n")  # the bundle step (bundle.sh) is not run here
	(dist / "channel-lists-update-neutrino.tar.gz").write_bytes(b"tgz")  # the tar step is not run here
	lines = [l for l in run.splitlines() if l.strip().startswith(("cp ", "(cd dist"))]
	r = subprocess.run(["bash", "-euc", "\n".join(lines)], cwd=tmp_path, env=dict(os.environ, VERSION="9.9"), capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert (dist / FIXED_IPK).read_bytes() == b"ipk"
	assert f"  {FIXED_IPK}" in (dist / "SHA256SUMS").read_text()
	assert f"releases/latest/download/{FIXED_IPK}" in (root / "docs" / "users" / "install.md").read_text()
	for doc in ["README.md", "clients/README.md", *sorted(str(p.relative_to(root)) for p in (root / "docs").rglob("*.md"))]:
		text = (root / doc).read_text()
		assert not re.search(r"releases/latest/download/enigma2-plugin-extensions-channellistsupdate_[0-9]", text), doc


@pytest.mark.slow
def test_the_release_has_the_lite_package_with_the_version_of_the_tag(tmp_path):
	"""The step that builds the release, run whole: the lite package is there under its own and its fixed name, in
	SHA256SUMS, and not in the opkg index (the feed of the full plugin: a box that has it does not need the lite one)."""
	import subprocess
	from workflow_steps import ROOT, run, step
	for name in ("clients", "scripts", "docs", "dvbgen", "LICENSE"):
		os.symlink(ROOT / name, tmp_path / name)
	version = subprocess.run([sys.executable, str(ROOT / "clients/enigma2/build_ipk.py"), "--print-version"],
		capture_output=True, text=True, check=True).stdout.strip()
	r = run(step("release.yml", "release", "opkg_index.py"), tmp_path, FEED_REPO="o/r", VERSION=version)
	assert r.returncode == 0, r.stdout + r.stderr
	dist, lite = tmp_path / "dist", "enigma2-plugin-extensions-channellistsupdate-lite"
	assert (dist / f"{lite}_all.ipk").read_bytes() == (dist / f"{lite}_{version}_all.ipk").read_bytes()
	assert f"Version: {version}\n" in subprocess.run([sys.executable, str(ROOT / "scripts/release/opkg_index.py"), str(tmp_path / "index"),
		str(dist / f"{lite}_all.ipk")], capture_output=True, text=True, check=True).stdout
	sums = [line.split("  ")[1] for line in (dist / "SHA256SUMS").read_text().splitlines()]
	assert {f"{lite}_all.ipk", f"{lite}_{version}_all.ipk"} <= set(sums)
	assert subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=dist, capture_output=True).returncode == 0
	index = (dist / "Packages").read_text()
	assert "Package: enigma2-plugin-extensions-channellistsupdate\n" in index and lite not in index


# A self-hosted runner of this repository, chosen with the repository variable RUNNER: only the general labels, as a label
# of its own would put the name of a machine in the workflows. A runner matches when it has every label named here.
SELF_HOSTED_LABELS = """fromJSON('["self-hosted","linux","x64"]')"""
SELF_HOSTED = "${{ vars.RUNNER == 'self-hosted' && " + SELF_HOSTED_LABELS + " || 'ubuntu-latest' }}"
# Jobs that read a fork (the pull_request runs of tests.yml, the jobs of the pull_request_target workflow receiver-uploads)
# use the self-hosted runner only while the repository is private: a public repository runs them on GitHub's runners,
# whatever its variables say (it never gets them).
PRIVATE = "github.event.repository.private"
FORK_TESTS = ("${{ vars.RUNNER == 'self-hosted' && (github.event_name != 'pull_request' || " + PRIVATE + ") && "
	+ SELF_HOSTED_LABELS + " || FALLBACK }}")
FORK_PUBLISH = ("${{ vars.PUBLISH_RUNNER == 'self-hosted' && " + PRIVATE + " && " + SELF_HOSTED_LABELS
	+ " || 'ubuntu-latest' }}")
# Jobs that can write (a write permission of the workflow token) or hold a credential follow the variable
# PUBLISH_RUNNER: they go back to GitHub's runners on their own once it is removed, while the rest stays on RUNNER.
PUBLISH = "${{ vars.PUBLISH_RUNNER == 'self-hosted' && " + SELF_HOSTED_LABELS + " || 'ubuntu-latest' }}"
# Secrets that are no credential: SEC_USER_AGENT is the contact address of the SEC's user agent (a secret only so the
# public logs do not show it).
NOT_CREDENTIALS = {"SEC_USER_AGENT"}
# The condition of the one job of tests.yml that holds a credential (the SonarQube Cloud analysis): main, or a pull
# request from a branch of this repository; never the code of a fork.
NO_FORK = ("(github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository)"
	" || (github.event_name != 'pull_request' && github.ref == 'refs/heads/main')")


def _triggers(data):
	on = data.get(True, data.get("on"))
	return set([on] if isinstance(on, str) else on)


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_jobs_use_the_self_hosted_runner_only_when_chosen_and_for_a_fork_only_in_a_private_repository(path):
	"""RUNNER=self-hosted moves the jobs to the maintainer's runner; GitHub's runner otherwise. A job that can write or
	holds a credential follows PUBLISH_RUNNER. Whatever reads a fork (every job of a pull_request_target workflow, the
	pull_request runs of tests.yml) also needs a private repository, so a public one keeps them on GitHub's runners."""
	data = yaml.safe_load(path.read_text())
	triggers = _triggers(data)
	for name, job in data["jobs"].items():
		runs_on = job["runs-on"]
		if "pull_request_target" in triggers:
			assert runs_on == (FORK_PUBLISH if _publishes(data, job) else SELF_HOSTED.replace(
				"&& fromJSON", "&& " + PRIVATE + " && fromJSON")), f"{path.name}: {name}"
		elif "pull_request" in triggers and job.get("if") == NO_FORK:
			# a job that never runs for a pull request from a fork (the SonarQube Cloud analysis of tests.yml)
			assert runs_on == (PUBLISH if _publishes(data, job) else SELF_HOSTED), f"{path.name}: {name}"
		elif "pull_request" in triggers:
			assert not _publishes(data, job), f"{path.name}: {name}"
			fallback = "matrix.os" if "matrix" in str(runs_on) else "'ubuntu-latest'"
			assert runs_on == FORK_TESTS.replace("FALLBACK", fallback), f"{path.name}: {name}"
		elif _publishes(data, job):
			assert runs_on == PUBLISH, f"{path.name}: {name}"
		else:
			assert runs_on == SELF_HOSTED, f"{path.name}: {name}"
		assert "ubuntu-latest" in runs_on or "matrix.os" in runs_on, f"{path.name}: {name}: no GitHub fallback"


def _publishes(data, job):
	"""A write permission of the workflow token (the job's own, else the workflow's), or a secret that is a credential."""
	permissions = job.get("permissions", data.get("permissions")) or {}
	writes = permissions == "write-all" or (isinstance(permissions, dict) and "write" in permissions.values())
	secrets = set(re.findall(r"secrets\.([A-Za-z0-9_]+)", yaml.safe_dump(job)))
	return writes or bool(secrets - NOT_CREDENTIALS)


def test_the_jobs_that_write_or_hold_credentials_follow_publish_runner():
	"""The list the maintainers move back to GitHub's runners by removing PUBLISH_RUNNER (docs/maintainers/)."""
	publish = set()
	for path in WORKFLOWS:
		data = yaml.safe_load(path.read_text())
		publish |= {f"{path.name}:{name}" for name, job in data["jobs"].items()
			if job["runs-on"] in (PUBLISH, FORK_PUBLISH)}
	assert publish == {"cables-terrestrial-sources.yml:build", "cables-terrestrial-sources.yml:save", "release.yml:release", "results.yml:save-cache",
		"results.yml:publish", "results.yml:publish-dev", "results.yml:report-failure", "satellites-operators.yml:pull-request",
		"receiver-uploads.yml:check", "receiver-uploads.yml:merge", "receiver-uploads.yml:stop", "receiver-uploads.yml:start",
		"receiver-uploads.yml:tell", "tests.yml:sonar", "site.yml:deploy"}


def test_the_receiver_jobs_and_the_fork_tests_use_the_self_hosted_runner_only_in_a_private_repository():
	"""While this repository is private the receiver check and merge
	and the pull_request tests may run on the self-hosted runner; a public repository never runs code or data of a
	fork there, also not when someone sets the variables by mistake."""
	receiver = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())
	assert {"check", "merge"} <= set(receiver["jobs"])
	assert all(job["runs-on"] == FORK_PUBLISH for job in receiver["jobs"].values())
	tests = _tests_workflow()
	assert "pull_request" in _triggers(tests)
	assert all(PRIVATE in job["runs-on"] for job in tests["jobs"].values() if job.get("if") != NO_FORK)
	assert {"push", "pull_request", "workflow_dispatch"} >= _triggers(tests)  # no other event that could carry a fork
	# The check reads the pull request's files without running them; the generator check runs without the token, and
	# every checkout keeps no credentials (the runner cleans its work folder and /tmp before every job).
	check = receiver["jobs"]["check"]
	run = next(s for s in check["steps"] if s.get("id") == "check")["run"]
	assert "env -u GH_TOKEN sh scripts/checks/receiver_generate.sh" in run
	for workflow in (receiver, tests):
		for job in workflow["jobs"].values():
			for step in job.get("steps", []):
				if "actions/checkout" in str(step.get("uses", "")):
					assert step["with"]["persist-credentials"] is False


def test_the_docs_warn_never_to_set_the_runner_variables_in_a_public_repository():
	"""The public repository never gets the variables (the migration does not copy them); the docs say why."""
	root = Path(__file__).resolve().parents[2]
	for doc in ("docs/maintainers/self-hosted-runner.md", "docs/maintainers/configuration.md", ".github/workflows/receiver-uploads.yml"):
		text = " ".join((root / doc).read_text().replace("#", " ").split()).lower()
		assert "never set runner or publish_runner in a public repository" in text.replace("`", ""), doc


def test_publish_waits_for_the_fast_tests_of_code_that_was_not_published_before():
	"""Publish waits for the job fast-tests (read rights only, no credentials, no secrets), which runs the tests in every
	run whose code differs from the code published last; what the decision says is in test_results_steps.py."""
	data = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "results.yml").read_text())
	job = data["jobs"]["fast-tests"]
	assert job["permissions"] == {"contents": "read"} and "needs" not in job and "if" not in job
	assert job["runs-on"] == SELF_HOSTED
	assert "secrets." not in yaml.safe_dump(job) and "github.token" not in yaml.safe_dump(job)
	checkout = next(s for s in job["steps"] if "actions/checkout" in str(s.get("uses", "")))
	assert checkout["with"]["persist-credentials"] is False
	assert checkout["with"]["fetch-depth"] == 0  # every branch: the decision reads origin/results without a token
	decide = next(s for s in job["steps"] if s.get("id") == "code")
	assert "if" not in decide
	install = next(s for s in job["steps"] if "pip install" in s.get("run", ""))
	assert "--require-hashes -r requirements-dev.txt" in install["run"] and install["if"] == "steps.code.outputs.code == 'true'"
	tests = next(s for s in job["steps"] if "pytest" in s.get("run", ""))
	assert tests["run"].startswith('python3 -m pytest -q tests -m "not slow"') and tests["if"] == "steps.code.outputs.code == 'true'"
	assert job["steps"].index(decide) < job["steps"].index(install) < job["steps"].index(tests)
	assert "fast-tests" in data["jobs"]["publish"]["needs"]


def test_no_checkout_keeps_credentials():
	"""Every checkout of every workflow has persist-credentials: false, also in the jobs that push: the token is never
	stored in .git/config, where every later step of the job (and anything it runs) could read it."""
	for path in WORKFLOWS:
		data = yaml.safe_load(path.read_text())
		for job_name, job in data["jobs"].items():
			for step in job.get("steps", []):
				if str(step.get("uses", "")).startswith("actions/checkout"):
					assert (step.get("with") or {}).get("persist-credentials") is False, (path.name, job_name)


def test_the_receiver_merge_uses_auto_merge():
	"""The merge job does not merge itself while the required checks of the main ruleset (unit
	and lint of tests.yml) still run: it turns on GitHub's auto-merge (squash, only the checked head commit), and GitHub
	merges once every required check passed. A pull request that is already mergeable is merged at once (gh does that
	for --auto). A pull request of a first-time contributor waits until a maintainer approves its workflow runs."""
	merge = yaml.safe_load(next(p for p in WORKFLOWS if p.name == "receiver-uploads.yml").read_text())["jobs"]["merge"]
	run = next(s for s in merge["steps"] if s.get("id") == "merge")["run"]
	command = run[run.index("gh pr merge"):].split("2>")[0]
	assert "--auto" in command and "--squash" in command and "--admin" not in run
	assert "--merge " not in command and "--rebase" not in command
