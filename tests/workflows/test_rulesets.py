"""The rulesets for the public repository (.github/rulesets/*.json, applied with the API by the maintainer, see
docs/maintainers/when-public.md "When the repository becomes public"): main only through pull requests, with the jobs
unit and lint of tests.yml as required status checks (not strict; not receiver-uploads, which runs on pull_request_target and
hangs its check on main, not on the pull request; no code analysis), admins bypass only through a pull request (no
direct pushes, also not by the maintainers), the deploy key of the feeds pushes straight to main; no signed commits
required; release tags only for admins (not the deploy key); the data branches results, results-dev, history and cache only for
the workflows (GitHub Actions) and admins."""
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RULESETS = ROOT / ".github" / "rulesets"
ADMIN = [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}]  # 5: the role Repository admin
# On main an admin bypasses the rules only when merging a pull request (for instance a required check that hangs),
# never with a direct push.
ADMIN_THROUGH_PULL_REQUEST = [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}]
DEPLOY_KEY = [{"actor_id": None, "actor_type": "DeployKey", "bypass_mode": "always"}]  # every deploy key with write access
GITHUB_ACTIONS = [{"actor_id": 15368, "actor_type": "Integration", "bypass_mode": "always"}]  # the GitHub Actions app
DATA_BRANCHES = ["results", "results-dev", "history", "cache"]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))


def load(name):
	return json.loads((RULESETS / name).read_text())


def _required_checks():
	"""The check names of the jobs unit (one per matrix entry, "unit (<python>, <os>)") and lint of tests.yml."""
	jobs = yaml.safe_load((ROOT / ".github" / "workflows" / "tests.yml").read_text())["jobs"]
	unit = [f"unit ({entry['python']}, {entry['os']})" for entry in jobs["unit"]["strategy"]["matrix"]["include"]]
	assert "name" not in jobs["unit"] and "name" not in jobs["lint"]  # the check names follow the job ids
	return unit + ["lint"]


def test_main_needs_a_pull_request_without_approvals():
	r = load("main.json")
	assert (r["target"], r["enforcement"]) == ("branch", "active")
	assert r["conditions"]["ref_name"]["include"] == ["~DEFAULT_BRANCH"]
	# No direct pushes to main by admins, also the maintainers work through pull requests; an
	# admin may only bypass the rules when merging a pull request. The feed commits (pushed with a deploy key) still go
	# straight to main.
	assert r["bypass_actors"] == ADMIN_THROUGH_PULL_REQUEST + DEPLOY_KEY
	assert not any(a["actor_type"] == "RepositoryRole" and a["bypass_mode"] == "always" for a in r["bypass_actors"])
	rules = {rule["type"]: rule.get("parameters") for rule in r["rules"]}
	assert set(rules) == {"deletion", "non_fast_forward", "pull_request", "required_status_checks"}
	assert "required_signatures" not in rules  # signed commits are not required
	pr = rules["pull_request"]
	assert pr["required_approving_review_count"] == 0 and not pr["require_code_owner_review"]
	assert not pr["require_last_push_approval"] and not pr["dismiss_stale_reviews_on_push"]
	assert "squash" in pr["allowed_merge_methods"]  # receiver-uploads merges with --squash
	# No merge commits on main. After a merge commit a receiver pull request could revert other files; the
	# receiver check already refuses such a head, and without merge commits it cannot arise.
	assert pr["allowed_merge_methods"] == ["squash", "rebase"]


def test_main_requires_the_tests_and_lint_but_not_strict():
	"""Required are only checks that always run, also for a pull request from a fork without
	secrets: unit (every matrix entry) and lint (with the privacy check) of tests.yml, set by GitHub Actions only. Not
	strict (a pull request need not be up to date with main). Not receiver-uploads (pull_request_target: its check hangs on
	main and it only runs for forks), no code analysis (SonarQube Cloud, CodeRabbit)."""
	rules = {rule["type"]: rule.get("parameters") for rule in load("main.json")["rules"]}
	checks = rules["required_status_checks"]
	assert checks["strict_required_status_checks_policy"] is False
	assert checks["required_status_checks"] == [{"context": c, "integration_id": 15368} for c in _required_checks()]
	names = " ".join(c["context"] for c in checks["required_status_checks"]).lower()
	for never in ("receiver", "check", "sonar", "coderabbit", "py2"):
		assert never not in names, never


def test_the_required_checks_run_on_every_pull_request_without_secrets():
	"""A required check that is skipped counts as passed: the jobs unit and lint must run (not be skipped) on every
	pull request, from a fork and from a branch of this repository, and need no secret. A push tests main only, so a
	branch with a pull request is not tested twice."""
	path = ROOT / ".github" / "workflows" / "tests.yml"
	data = yaml.safe_load(path.read_text())
	trigger = data[True] if True in data else data["on"]
	assert trigger["pull_request"] is None  # every pull request, every path
	assert trigger["push"] == {"branches": ["main"]}
	assert "workflow_dispatch" in trigger  # receiver-uploads and satellites-operators start it
	for name in ("unit", "lint"):
		assert "if" not in data["jobs"][name], name
		assert "secrets." not in yaml.safe_dump(data["jobs"][name]), name
	# the only secret of the workflow is the token of the code analysis, in its own job (no required check)
	assert set(data["jobs"]) - {"unit", "lint"} <= {"py2", "sonar"}
	assert "secrets." not in yaml.safe_dump(data["jobs"].get("py2", {}))
	top_level = {key: value for key, value in data.items() if key != "jobs"}  # env, concurrency, ...: no secret either
	assert "secrets." not in yaml.safe_dump(top_level)


def test_release_tags_only_for_admins():
	r = load("release-tags.json")
	assert (r["target"], r["enforcement"]) == ("tag", "active")
	assert r["conditions"]["ref_name"]["include"] == ["refs/tags/v*"]
	assert r["bypass_actors"] == ADMIN  # not the deploy key of the feeds and not the workflows: a release needs an admin
	assert {rule["type"] for rule in r["rules"]} >= {"creation", "update", "deletion"}
	release = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text())
	trigger = release[True] if True in release else release["on"]
	assert trigger["push"]["tags"] == ["v*"]  # the tags the ruleset protects start the release


def test_maintaining_describes_the_rulesets_and_the_required_checks():
	section = (ROOT / "docs" / "maintainers" / "when-public.md").read_text()
	assert "receiver-uploads / check" not in section.replace("no required status check `receiver-uploads / check`", "")
	for needed in (".github/rulesets/main.json", ".github/rulesets/release-tags.json", ".github/rulesets/data-branches.json",
			"--input", "pull_request_target", "Repository admin", "deploy key", "15368", "Allow auto-merge",
			"`pull_request`", "admins do not push to `main`", "Not strict", "signed commits", "lint", "unit ("):
		assert needed in section, needed
	receiver = yaml.safe_load((ROOT / ".github" / "workflows" / "receiver-uploads.yml").read_text())
	assert "pull_request_target" in (receiver[True] if True in receiver else receiver["on"])


def test_when_public_records_the_residual_risk_of_the_deploy_key():
	"""The deploy key may push to main, so a leaked key reaches the data branches and the next release through code on
	main: the accepted risk is written down, with the check before a release tag."""
	section = (ROOT / "docs" / "maintainers" / "when-public.md").read_text()
	start = section.index("**Residual risk of the deploy key (accepted).**")
	text = " ".join(section[start:].split("\n\n**")[0].split())
	for needed in ("change code and workflows on `main`", "`results`, `history` and `cache`", "next release tag",
			"<previous tag>..origin/main", "only touches `inputs/feeds/`", "Rotate the key"):
		assert needed in text, needed


def test_data_branches_only_for_the_workflows_and_admins():
	r = load("data-branches.json")
	assert (r["target"], r["enforcement"]) == ("branch", "active")
	assert r["conditions"]["ref_name"]["include"] == [f"refs/heads/{b}" for b in DATA_BRANCHES]
	assert r["bypass_actors"] == GITHUB_ACTIONS + ADMIN  # no deploy key, no other role (a contributor account has write access)
	rules = {rule["type"]: rule.get("parameters") for rule in r["rules"]}
	assert set(rules) == {"creation", "update", "deletion"}  # nobody else may create, push to or delete them
	assert rules["update"] == {"update_allows_fetch_and_merge": False}


def _jobs():
	for path in WORKFLOWS:
		data = yaml.safe_load(path.read_text())
		for name, job in data["jobs"].items():
			yield path.name, name, job, yaml.safe_dump(job)


def test_the_data_branches_are_written_only_with_the_workflow_token():
	"""The ruleset lets only GitHub Actions (and admins) write the data branches: every job that writes one must push with
	the workflow token (no token: input, no secret), so publish_branch.sh and save_cache.sh (force push with lease) keep
	working once the ruleset is applied. The checkout keeps no credentials in .git/config: the token reaches git only
	in the steps that push, through scripts/common/git_read_auth.sh (GH_TOKEN of the step)."""
	writers = []
	for workflow, name, job, text in _jobs():
		if "publish_branch.sh" not in text and "save_cache.sh" not in text:
			continue
		writers.append((workflow, name))
		assert job["permissions"].get("contents") == "write", (workflow, name)
		assert "secrets." not in text, (workflow, name)
		checkouts = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout")]
		assert checkouts, (workflow, name)
		for step in checkouts:
			options = step.get("with") or {}
			assert "token" not in options and options.get("persist-credentials") is False, (workflow, name)
		branches = set()
		for step in job["steps"]:
			run = step.get("run", "")
			if re.search(r"publish_branch\.sh|save_cache\.sh|git push", run):
				assert (step.get("env") or {}).get("GH_TOKEN") == "${{ github.token }}", (workflow, name, step.get("name"))
				assert ". scripts/common/git_read_auth.sh" in run, (workflow, name, step.get("name"))
			branches |= set(re.findall(r"publish_branch\.sh (?:latest|history) ([\w-]+)", run))
			if "save_cache.sh" in run:
				branches.add("cache")  # scripts/common/save_cache.sh: CACHE_BRANCH, default cache
		assert branches and branches <= set(DATA_BRANCHES), (workflow, name, branches)
	assert sorted(writers) == [("cables-terrestrial-sources.yml", "save"), ("results.yml", "publish"), ("results.yml", "publish-dev"), ("results.yml", "save-cache"),
		("satellites-operators.yml", "pull-request")]
	script = (ROOT / "scripts" / "common" / "save_cache.sh").read_text()
	assert '"${CACHE_BRANCH:-cache}"' in script
	publish = (ROOT / "scripts" / "common" / "publish_branch.sh").read_text()
	assert "git push -q --force-with-lease" in publish and " origin " in publish  # the checkout's credentials
