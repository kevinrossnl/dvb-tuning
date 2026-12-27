"""The base branch of the pull requests is the default branch of the project, asked from GitHub (pr_base
out of the screens, empty = derived); a value in the settings file still overrides it."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import test_receiver as tr  # noqa: E402

up = tr.up


class TrunkAPI(tr.FakeAPI):
	"""An upstream whose default branch is trunk; records the base of every pull request."""

	def __init__(self, **kw):
		tr.FakeAPI.__init__(self, user="anna", branches={"main": {"README.md": b"x"}, "trunk": {"README.md": b"x"}}, **kw)
		self.repos["tester/dvbgen"]["default"] = "trunk"
		self.repos["anna/dvbgen"] = {"branches": {"main": {}, "trunk": {}}, "default": "trunk", "fork": True,
			"parent": "tester/dvbgen", "push": True}
		self.bases = []

	def __call__(self, method, url, headers, body, timeout):
		if method == "POST" and url.endswith("/pulls"):
			data = json.loads(body)
			self.bases.append(data["base"])
			body = json.dumps(dict(data, base="main")).encode()  # FakeAPI only knows main
		return tr.FakeAPI.__call__(self, method, url, headers, body, timeout)


def test_the_default_is_empty_and_valid():
	assert up.DEFAULTS["pr_base"] == "" and up.normalize({})["pr_base"] == ""
	assert up.settings_problem(tr.settings(mode="pr", pr_base="")) == ""
	assert "branch name" in up.settings_problem(tr.settings(mode="pr", pr_base="a..b"))


def test_the_pull_request_goes_to_the_default_branch_of_the_project(tmp_path):
	api = TrunkAPI()
	r = up.run(tr.settings(mode="pr", tmp=tmp_path), tr.write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert r["pr_created"] and api.bases == ["trunk"]


def test_a_base_in_the_settings_file_still_counts(tmp_path):
	api = TrunkAPI()
	up.run(tr.settings(mode="pr", tmp=tmp_path, pr_base="main"), tr.write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert api.bases == ["main"]


def test_the_connection_test_names_the_default_branch():
	api = TrunkAPI()
	ok, lines = up.test_connection(tr.settings(mode="pr"), api)
	assert ok and any("pull request to tester/dvbgen trunk" in str(text) for _ok, text in lines), lines


def test_a_dry_run_says_the_default_branch(tmp_path):
	said = []
	up.run(tr.settings(mode="pr", tmp=tmp_path), tr.write(tmp_path), dry_run=True, transport=TrunkAPI(), out=said.append)
	assert any("pull request to tester/dvbgen (its default branch)" in line for line in said), said
