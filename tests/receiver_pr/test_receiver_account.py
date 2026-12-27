"""The first upload of an account writes inputs/receivers/<account>/account.json with the numeric GitHub account
id (from GET /user) and the login; a folder that has it already is left alone."""
import json
import os
import subprocess
import sys

from test_receiver import FakeAPI, ROOT, settings, up, write

ACCOUNT = "inputs/receivers/{}/account.json"


def account_bytes(user_id, login):
	return (json.dumps({"id": user_id, "login": login}, indent="\t") + "\n").encode()


def test_the_first_upload_of_an_account_writes_account_json(tmp_path):
	api = FakeAPI(user="anna")
	api.user_id = 4242
	up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11",
		sleep=lambda t: None)
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	assert files[ACCOUNT.format("anna")] == account_bytes(4242, "anna")
	assert json.loads(files[ACCOUNT.format("anna")]) == {"id": 4242, "login": "anna"}


def test_direct_mode_writes_it_too(tmp_path):
	api = FakeAPI()
	api.user_id = 7
	up.run(settings(tmp=tmp_path, branch="sources"), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert api.branches["sources"][ACCOUNT.format("tester")] == account_bytes(7, "tester")


def test_an_existing_account_json_is_left_alone(tmp_path):
	"""Folders that have it (the maintainers' folders) are not changed, also when it is formatted otherwise."""
	existing = b'{"id": 4242, "login": "anna"}\n'
	api = FakeAPI(user="anna", branches={"main": {ACCOUNT.format("anna"): existing}})
	api.user_id = 4242
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11",
		sleep=lambda t: None)
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	assert files[ACCOUNT.format("anna")] == existing
	assert not any(ACCOUNT.format("anna") in u for m, u in api.writes())
	assert r["uploaded"] == ["inputs/receivers/anna/vusolo4k.lamedb5", "inputs/receivers/anna/vusolo4k.json"]


def test_without_the_account_id_nothing_is_guessed(tmp_path):
	"""A token that can not read /user (mode pr falls back to the fork owner) has no id: no account.json, a note."""
	api = FakeAPI(user="anna", fail={("GET", "/user"): 403})
	out = []
	up.run(settings(mode="pr", tmp=tmp_path, fork_owner="anna"), write(tmp_path), transport=api, out=out.append,
		date="2026-12-11", sleep=lambda t: None)
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	assert ACCOUNT.format("anna") not in files
	assert any("account.json" in line for line in out)


def test_check_receiver_pr_accepts_the_first_upload_with_account_json(tmp_path, monkeypatch):
	sys.path.insert(0, os.path.join(ROOT, "scripts", "checks"))
	import receiver_pr as check_receiver_pr
	api = FakeAPI(user="anna")
	api.user_id = 4242
	up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11",
		sleep=lambda t: None)
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	repo = tmp_path / "repo"
	repo.mkdir()
	g = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
	g("init", "-q", "-b", "main")
	(repo / "README.md").write_text("x\n")
	g("add", ".")
	g("-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "base")
	g("checkout", "-q", "-b", "pr")
	for path, content in files.items():
		if path.startswith("inputs/receivers/anna/"):
			(repo / path).parent.mkdir(parents=True, exist_ok=True)
			(repo / path).write_bytes(content)
			g("add", path)
	g("-c", "user.name=a", "-c", "user.email=a@a", "commit", "-q", "-m", "scan")
	monkeypatch.chdir(repo)
	assert check_receiver_pr.check("main", "pr", "anna", author_id=4242) == ([], "anna/vusolo4k")
	assert check_receiver_pr.check("main", "pr", "anna", author_id=4243)[0]  # another id is refused
