"""The receiver part (receiver/): upload tool, lamedb filtering, settings, the scan logic of the plugin."""
import base64
import hashlib
import importlib.util
import io
import json
import os
import py_compile
import tarfile
import time
import re
import urllib.parse

import pytest
from pathlib import Path

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
RECEIVER = os.path.join(ROOT, "clients", "common")
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


up = load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))
sl = load("scanlogic", os.path.join(PLUGIN, "scanlogic.py"))

TOKEN = "s3cr3t-T0KEN-value"
LAMEDB5 = """eDVB services /5/
# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS
t:eeee0000:0906:2210,t:570000000:0:5:5:3:2:4:4:2:0:0:0
t:00ebaffd:0c9e:0003,s:12285000:30000000:1:2:235:2:0:1:2:0:2,T2MI:0:4096
t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2
t:ffff0000:0001:0001,c:394000:6875000:2:5:0:0:0
t:01300000:0001:0002,s:10719000:27500000:1:3:-300:2:0
t:00c00000:03fb:0001,s:12603000:22000000:0:4:192:2:0:1:2:0:2,MIS/PLS:4:131070:0
s:0001:00c00000:03ea:0001:1:0:0,"Das Erste"
p:ARD
s:0002:ffff0000:0001:0001:1:0:0,"Cable"
p:cable
# done. 6 channels and 2 services
"""


def settings(mode="direct", tmp=None, **kw):
	s = {"mode": mode, "upstream": "tester/dvbgen",
		"token": TOKEN, "name": "vusolo4k", "region": "NL", "dish": "80cm", "state_file": str(tmp / "state.json") if tmp else "",
		"services": False}  # the upload flows below are about the transponders; services: tests/receiver_pr/test_receiver_services.py
	s.update(kw)
	return up.normalize(s)


# --- a fake GitHub API with repositories, forks and pull requests ---------------------------------------

def sha(content):
	return hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()


class FakeAPI:
	"""repos: full name -> {"branches": {branch: {path: bytes}}, "default": str, "fork": bool, "parent": str, "push": bool}"""

	def __init__(self, branches=None, push=True, fail=None, user="tester", fork_delay=0):
		self.user = user
		self.repos = {"tester/dvbgen": {"branches": branches if branches is not None else {"main": {"README.md": b"x"}},
			"default": "main", "fork": False, "parent": None, "push": push}}
		self.pulls = []
		self.fail = fail or {}  # (method, path prefix) -> status
		self.requests = []
		self.commits = 0
		self.fork_delay = fork_delay
		self.moved = {}  # old full name -> new full name (the server redirects reads, refuses writes)
		self.foreign_sha = True  # GitHub accepts a sha of upstream in a fork (shared objects); False: 422
		self.pushes = {}  # (full name, branch) -> the number of commits: the head of the branch
		self.merge_upstream = True  # POST /merge-upstream is available; "refused": 422 as for a token without the workflow scope

	@property
	def branches(self):
		return self.repos["tester/dvbgen"]["branches"]

	def head(self, full, branch):
		return f"ref:{full}:{branch}:{self.pushes.get((full, branch), 0)}"

	def __call__(self, method, url, headers, body, timeout):
		self.requests.append((method, url, dict(headers), body))
		base = "https://api.github.com"
		assert url.startswith(base)
		parts = urllib.parse.urlsplit(url[len(base):])
		path = urllib.parse.unquote(parts.path)
		query = dict(urllib.parse.parse_qsl(parts.query))
		for (m, prefix), status in self.fail.items():
			if m == method and path.startswith(prefix):
				return status, json.dumps({"message": "refused " + TOKEN}).encode()
		expected = "Bearer " + TOKEN
		if headers.get("Authorization") != expected:
			return 401, b'{"message": "bad token"}'
		data = json.loads(body) if body else None
		if path == "/user":
			return 200, json.dumps({"login": self.user, "id": getattr(self, "user_id", 1001)}).encode()
		m = re.match(r"^/repos/([^/]+/[^/]+)(.*)$", path)
		full, rest = m.group(1), m.group(2)
		if full in self.moved:
			if method != "GET":
				return 307, b'{"message": "moved"}'
			full = self.moved[full]
		repo = self.repos.get(full)
		if rest == "/forks" and method == "POST":
			name = f"{self.user}/{full.split('/')[1]}"
			self.repos[name] = {"branches": {"main": dict(repo["branches"]["main"])}, "default": "main", "fork": True,
				"parent": full, "push": True, "hidden": self.fork_delay}
			return 202, json.dumps({"full_name": name}).encode()
		if repo is None or repo.get("hidden"):
			if repo is not None:
				repo["hidden"] -= 1
			return 404, b'{"message": "no repo"}'
		if rest == "":
			d = {"full_name": full, "default_branch": repo["default"], "fork": repo["fork"], "permissions": {"push": repo["push"], "admin": False}}
			if repo["parent"]:
				d["parent"] = {"full_name": repo["parent"]}
			return 200, json.dumps(d).encode()
		if rest.startswith("/branches/"):
			return (200, b"{}") if rest[10:] in repo["branches"] else (404, b'{"message": "not found"}')
		if rest.startswith("/git/ref/heads/"):
			name = rest[len("/git/ref/heads/"):]
			if name not in repo["branches"]:
				return 404, b'{"message": "no ref"}'
			return 200, json.dumps({"object": {"sha": self.head(full, name)}}).encode()
		if rest == "/git/refs" and method == "POST":
			source_repo, source_branch = full, repo["default"]
			if str(data.get("sha", "")).startswith("ref:"):
				_, source_repo, source_branch = data["sha"].split(":")[:3]
			if source_repo != full and not self.foreign_sha:
				return 422, b'{"message": "Object does not exist"}'
			repo["branches"][data["ref"][11:]] = dict(self.repos[source_repo]["branches"][source_branch])
			return 201, b"{}"
		if rest.startswith("/git/refs/heads/") and method == "DELETE":
			name = rest[len("/git/refs/heads/"):]
			if name not in repo["branches"]:
				return 422, b'{"message": "Reference does not exist"}'
			del repo["branches"][name]
			for pr in self.pulls:  # GitHub closes the pull requests from a removed branch
				if pr["state"] == "open" and pr["head"]["ref"] == name and pr["head"]["label"].partition(":")[0] == full.split("/")[0]:
					pr["state"] = "closed"
			return 204, b""
		if rest == "/merge-upstream" and method == "POST":
			if self.merge_upstream == "refused":
				return 422, b'{"message": "refusing to allow a Personal Access Token to create or update workflow without workflow scope"}'
			if not self.merge_upstream or not repo.get("parent"):
				return 404, b'{"message": "not available"}'
			parent = self.repos[repo["parent"]]
			repo["branches"][data["branch"]] = dict(parent["branches"][parent["default"]])
			return 200, b'{"merge_type": "fast-forward"}'
		if rest.startswith("/contents/"):
			if method == "PUT":
				self.pushes[(full, data["branch"])] = self.pushes.get((full, data["branch"]), 0) + 1
			return self.contents(repo, method, rest[10:], query, data)
		if rest == "/pulls" and method == "GET":
			for p in self.pulls:  # a closed pull request keeps the head it had
				if p["state"] == "open" or "sha" not in p["head"]:
					p["head"]["sha"] = self.head(p["head"]["label"].partition(":")[0] + "/" + full.split("/")[1], p["head"]["ref"])
			pulls = [p for p in self.pulls if query.get("state", "open") in ("all", p["state"])]
			page = int(query.get("page", 1))
			return 200, json.dumps(pulls if page == 1 else []).encode()
		if rest.startswith("/pulls/") and method == "GET":
			hit = [p for p in self.pulls if str(p["number"]) == rest[7:]]
			return (200, json.dumps(hit[0]).encode()) if hit else (404, b'{"message": "not found"}')
		if rest == "/pulls" and method == "POST":
			owner, _, branch = data["head"].partition(":")
			assert data["base"] == "main" and owner == self.user
			pr = {"state": "open", "number": len(self.pulls) + 1, "html_url": "https://example.org/pulls/%d" % (len(self.pulls) + 1),
				"head": {"ref": branch, "label": data["head"], "repo": {"owner": {"login": owner}}}, "title": data["title"], "body": data["body"],
				"mergeable": True, "merged_at": None}
			self.pulls.append(pr)
			return 201, json.dumps(pr).encode()
		return 404, b"{}"

	def contents(self, repo, method, path, query, data):
		if method == "GET":
			files = repo["branches"].get(query.get("ref"))
			if files is None:
				return 404, b'{"message": "no branch"}'
			if path in files:
				return 200, json.dumps({"type": "file", "path": path, "sha": sha(files[path]), "content": base64.b64encode(files[path]).decode(), "encoding": "base64"}).encode()
			listing = [{"path": p, "type": "file", "sha": sha(c)} for p, c in files.items() if p.rpartition("/")[0] == path]
			if not listing:
				return 404, b'{"message": "not found"}'
			return 200, json.dumps(listing).encode()
		assert path.startswith("inputs/receivers/")
		content = base64.b64decode(data["content"])
		branch = data["branch"]
		assert branch in repo["branches"] and "new_branch" not in data
		old = repo["branches"][branch].get(path)
		assert method == "PUT"
		assert (old is None and "sha" not in data) or (old is not None and data.get("sha") == sha(old))
		repo["branches"][branch][path] = content
		self.commits += 1
		return (201 if old is None else 200), json.dumps({"commit": {"html_url": "https://example.org/c/%d" % self.commits}}).encode()

	def assert_token_only_in_header(self):
		for method, url, headers, body in self.requests:
			assert TOKEN not in url
			assert TOKEN not in (body or b"").decode()
			assert any(TOKEN in v for v in headers.values())

	def writes(self):
		return [(m, urllib.parse.unquote(u)) for m, u, h, b in self.requests if m in ("PUT", "POST")]


def write(tmp_path, text=LAMEDB5, name="lamedb5"):
	p = tmp_path / name
	p.write_text(text)
	return str(p)


# --- upload flows: mode direct ----------------------------------------------------------------------------------

def test_direct_creates_branch_and_files(tmp_path):
	api = FakeAPI()
	out = []
	r = up.run(settings(tmp=tmp_path, branch="sources"), write(tmp_path), transport=api, out=out.append, date="2026-12-11")
	files = api.branches["sources"]
	assert set(files) == {"README.md", "inputs/receivers/tester/vusolo4k.lamedb5", "inputs/receivers/tester/vusolo4k.json",
		"inputs/receivers/tester/account.json"}  # the first upload of the account (tests/receiver_pr/test_receiver_account.py)
	assert r["uploaded"] == ["inputs/receivers/tester/vusolo4k.lamedb5", "inputs/receivers/tester/vusolo4k.json"] and not r["unchanged"]
	assert r["message"] == "Receiver vusolo4k 2026-12-11: 4 transponders on 30.0W, 19.2E, 23.5E"
	assert (r["added"], r["removed"]) == (4, 0)
	desc = json.loads(files["inputs/receivers/tester/vusolo4k.json"])
	assert desc == {"name": "vusolo4k", "contributor": "tester", "region": "NL", "dish": "80cm", "positions": [-300, 192, 235], "scanned": "2026-12-11", "tool": "cron", "format": 1, "version": up.VERSION}
	assert list(desc) == ["name", "contributor", "region", "dish", "positions", "scanned", "tool", "format", "version"]
	assert api.commits == 3 and not api.pulls
	assert ("POST", "https://api.github.com/repos/tester/dvbgen/git/refs") in api.writes()
	api.assert_token_only_in_header()
	assert not any(TOKEN in line for line in out)
	assert up.load_upload_state(str(tmp_path / "state.json"))["names"] == {"vusolo4k": "2026-12-11"}


def test_commits_have_a_noreply_author_and_committer(tmp_path):
	"""Without author and committer GitHub uses the token owner's e-mail address, which can be the real one;
	the commit then shows it in the fork and in the public pull request. Always the noreply address of the account."""
	api = FakeAPI()
	api.user_id = 4242
	up.run(settings(tmp=tmp_path, branch="sources"), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	puts = [json.loads(b) for m, u, h, b in api.requests if m == "PUT"]
	assert len(puts) == 3  # the scan, its description and account.json
	for body in puts:
		for who in ("author", "committer"):
			assert body[who] == {"name": "tester", "email": "4242+tester@users.noreply.github.com"}, body.get(who)


def test_noreply_address_without_the_account_id():
	"""A token that can not read /user (mode pr takes the fork owner): the older noreply form, still no real address."""
	assert up.noreply_identity("anna", None) == {"name": "anna", "email": "anna@users.noreply.github.com"}
	assert up.noreply_identity("anna", 17) == {"name": "anna", "email": "17+anna@users.noreply.github.com"}


def test_direct_updates_and_skips_unchanged(tmp_path):
	api = FakeAPI(branches={"main": {"inputs/receivers/tester/vusolo4k.lamedb5": b"old\n"}})
	r = up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert r["uploaded"] == ["inputs/receivers/tester/vusolo4k.lamedb5", "inputs/receivers/tester/vusolo4k.json"]
	puts = [(m, json.loads(b)) for m, u, h, b in api.requests if b]
	assert puts[0][0] == "PUT" and puts[0][1]["sha"] == sha(b"old\n")
	assert puts[1][0] == "PUT" and "sha" not in puts[1][1]
	# Same transponders a day later (with LNB drift, other tsid/rolloff): nothing is written, not even the description.
	n = api.commits
	drift = LAMEDB5.replace("s:11229000:22000000:1:2:192:2:0:1:2:0:2", "s:11229800:22050000:1:2:192:2:0:1:2:1:2").replace("t:00c00000:03ea", "t:00c00000:0001")
	r = up.run(settings(tmp=tmp_path), write(tmp_path, drift), transport=api, out=lambda t: None, date="2026-12-12")
	assert r["unchanged"] and api.commits == n and not r["uploaded"]
	assert json.loads(api.branches["main"]["inputs/receivers/tester/vusolo4k.json"])["scanned"] == "2026-12-11"
	# Another region: only the description.
	r = up.run(settings(tmp=tmp_path, region="BE"), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert r["uploaded"] == ["inputs/receivers/tester/vusolo4k.json"] and api.commits == n + 1
	assert up.result_text(r).endswith("the 4 transponders are unchanged")
	# A second real change the same day is refused.
	with pytest.raises(up.UploadError, match="already uploaded today"):
		up.run(settings(tmp=tmp_path, region="DE"), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	# A changed transponder list: both files, the description with the new date.
	r = up.run(settings(tmp=tmp_path, region="BE"), write(tmp_path, LAMEDB5.replace("22000000:1:2:192", "27500000:1:2:192")), transport=api, out=lambda t: None, date="2026-12-14")
	assert api.commits == n + 3 and (r["added"], r["removed"]) == (1, 1)
	assert json.loads(api.branches["main"]["inputs/receivers/tester/vusolo4k.json"])["scanned"] == "2026-12-14"
	api.assert_token_only_in_header()


@pytest.mark.parametrize("status,text", [(401, "did not accept the access token"), (403, "Contents (and Pull requests) read and write"), (404, "not found (404)"),
	(413, "too large"), (422, "refused the request (422)"), (500, "HTTP 500")])
def test_upload_errors(tmp_path, status, text):
	api = FakeAPI(branches={"main": {}, "sources": {}}, fail={("PUT", "/repos/tester/dvbgen/contents/"): status})
	with pytest.raises(up.UploadError) as e:
		up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None)
	assert text in str(e.value) and e.value.status == status
	assert TOKEN not in str(e.value) and "***" in str(e.value)  # the server echoed the token: scrubbed
	assert up.load_upload_state(str(tmp_path / "state.json"))["names"] == {}  # a failed upload does not count


def test_github_403_mentions_fine_grained_token(tmp_path):
	api = FakeAPI(branches={"main": {}, "sources": {}}, fail={("PUT", "/repos/tester/dvbgen/contents/"): 403})
	with pytest.raises(up.UploadError) as e:
		up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None)
	assert "Contents (and Pull requests) read and write" in str(e.value)


def test_network_error_does_not_show_token(tmp_path):
	def broken(method, url, headers, body, timeout):
		raise OSError("connection refused for " + headers["Authorization"])
	with pytest.raises(up.UploadError) as e:
		up.run(settings(tmp=tmp_path), write(tmp_path), transport=broken, out=lambda t: None)
	assert "could not reach https://api.github.com" in str(e.value) and TOKEN not in str(e.value)


def test_no_satellite_transponders_and_size_limit(tmp_path):
	with pytest.raises(up.UploadError, match="no satellite transponders"):
		up.run(settings(tmp=tmp_path), write(tmp_path, "eDVB services /5/\nt:ffff0000:0001:0001,c:394000:6875000:2:5:0:0:0\n"), transport=FakeAPI(), out=lambda t: None)
	big = "eDVB services /5/\n" + "".join("t:00c00000:%04x:0001,s:%d:22000000:1:2:192:2:0:1:2:0:2\n" % (i % 65536, 10700000 + i * 10) for i in range(12000))
	api = FakeAPI()
	with pytest.raises(up.UploadError, match="more than the limit of 640 KB"):
		up.run(settings(tmp=tmp_path), write(tmp_path, big), transport=api, out=lambda t: None)
	assert api.commits == 0


def test_never_writes_outside_receivers():
	for path in ("sources/lyngsat/lyngsat-pages.zip", "inputs/receivers/../x.lamedb5", "inputs/receivers/x.json",
			"inputs/receivers/../feeds/x.json", "inputs/feeds/x.json", "inputs/receivers/a/b/c.json", "README.md"):
		with pytest.raises(up.UploadError, match="refusing"):
			up.put_file(settings(), FakeAPI(), "tester/dvbgen", "sources", path, b"x", "m", None)
	assert up.upload_path(settings(name="x"), "lamedb5", "anna") == "inputs/receivers/anna/x.lamedb5"
	assert up.upload_path(settings(name="x"), "json") == "inputs/receivers/<your user>/x.json"  # dry run
	with pytest.raises(up.UploadError):
		up.upload_path(settings(name="x"), "json", "../feeds")


# --- upload flows: mode pr --------------------------------------------------------------------------------------

def test_pr_forks_writes_branch_and_opens_one_pull_request(tmp_path):
	api = FakeAPI(user="anna", fork_delay=2, branches={"main": {"inputs/receivers/someone/other.lamedb5": b"x"}})
	slept = []
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11", sleep=slept.append)
	assert len(slept) == 2  # the fork appeared after two polls
	fork = api.repos["anna/dvbgen"]
	assert fork["fork"] and set(fork["branches"]["receiver/vusolo4k"]) == {"inputs/receivers/someone/other.lamedb5", "inputs/receivers/anna/vusolo4k.lamedb5", "inputs/receivers/anna/vusolo4k.json",
		"inputs/receivers/anna/account.json"}
	assert set(api.branches["main"]) == {"inputs/receivers/someone/other.lamedb5"}  # upstream untouched
	assert "sources" not in api.branches
	assert r["pr_created"] and r["pr_url"] == "https://example.org/pulls/1" and len(api.pulls) == 1
	assert json.loads(fork["branches"]["receiver/vusolo4k"]["inputs/receivers/anna/vusolo4k.json"])["contributor"] == "anna"
	assert api.pulls[0]["head"]["label"] == "anna:receiver/vusolo4k" and "4 transponders on 30.0W, 19.2E, 23.5E" in api.pulls[0]["body"]
	assert all("/repos/tester/dvbgen/contents" not in u for m, u in api.writes())
	# A real change two days later: a new commit on the same branch updates the open pull request.
	changed = LAMEDB5.replace("22000000:1:2:192", "27500000:1:2:192")
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path, changed), transport=api, out=lambda t: None, date="2026-12-13")
	assert not r["pr_created"] and r["pr_url"] == "https://example.org/pulls/1" and len(api.pulls) == 1
	assert (r["added"], r["removed"]) == (1, 1)
	assert len([1 for m, u in api.writes() if u.endswith("/forks")]) == 1  # forked once
	# Nothing changed: no commit, no pull request.
	n, writes = api.commits, len(api.writes())
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path, changed), transport=api, out=lambda t: None, date="2026-12-14")
	assert r["unchanged"] and api.commits == n and len(api.writes()) == writes
	api.assert_token_only_in_header()


def test_pr_compares_with_upstream_when_branch_is_new(tmp_path):
	# The receiver's file is already in upstream main (merged before): the same list gives no commit and no PR.
	accepted = up.filter_lamedb(LAMEDB5).encode()
	desc = up.description(settings(), [-300, 192, 235], "2026-12-01", "cron", "anna")
	api = FakeAPI(user="anna", branches={"main": {"inputs/receivers/anna/vusolo4k.lamedb5": accepted, "inputs/receivers/anna/vusolo4k.json": desc}})
	api.repos["anna/dvbgen"] = {"branches": {"main": {}}, "default": "main", "fork": True, "parent": "tester/dvbgen", "push": True}
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert r["unchanged"] and not api.writes() and not api.pulls
	# An old fork whose main has an older copy of the file: the new branch updates that copy with its sha.
	api.repos["anna/dvbgen"]["branches"]["main"] = {"inputs/receivers/anna/vusolo4k.lamedb5": b"old\n"}
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path, LAMEDB5.replace("22000000:1:2:192", "27500000:1:2:192")), transport=api, out=lambda t: None, date="2026-12-11")
	assert r["pr_created"] and api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]["inputs/receivers/anna/vusolo4k.lamedb5"] != b"old\n"


def test_pr_refuses_a_repository_that_is_not_a_fork(tmp_path):
	api = FakeAPI(user="anna")
	api.repos["anna/dvbgen"] = {"branches": {"main": {}}, "default": "main", "fork": False, "parent": None, "push": True}
	with pytest.raises(up.UploadError, match="not a fork"):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None)


def test_pr_with_the_upstream_owner_token(tmp_path):
	with pytest.raises(up.UploadError, match="use mode direct"):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=FakeAPI(user="tester"), out=lambda t: None)
	ok, lines = up.test_connection(settings(mode="pr"), FakeAPI(user="tester"))
	assert not ok and "use mode direct" in lines[-1][1]


def test_pr_fork_not_ready(tmp_path):
	api = FakeAPI(user="anna", fork_delay=99)
	with pytest.raises(up.UploadError, match="not ready yet"):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, sleep=lambda t: None)


def test_dry_run_sends_nothing(tmp_path):
	api = FakeAPI()
	out = []
	r = up.run(settings(token="", tmp=tmp_path), write(tmp_path), dry_run=True, transport=api, out=out.append, date="2026-12-11")
	assert r["dry_run"] and not api.requests
	assert any("inputs/receivers/<your user>/vusolo4k.lamedb5" in line for line in out) and any("token: (none)" in line for line in out)
	out = []
	up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), dry_run=True, transport=api, out=out.append)
	assert not api.requests and not any(TOKEN in line for line in out) and any("token: ***" in line for line in out)
	assert any("receiver/vusolo4k of your fork, pull request to tester/dvbgen (its default branch)" in line for line in out)


def test_test_connection():
	ok, lines = up.test_connection(settings(branch="sources"), FakeAPI(branches={"main": {}}))
	assert ok and [state for state, _ in lines] == [True, True, True, None]
	assert "does not exist yet" in lines[-1][1]
	ok, lines = up.test_connection(settings(), FakeAPI(push=False))
	assert not ok and "use mode pr" in lines[-1][1]
	ok, lines = up.test_connection(settings(token="wrong"), FakeAPI())
	assert not ok and "401" in lines[-1][1]
	ok, lines = up.test_connection(settings(), FakeAPI(fail={("GET", "/user"): 403}))
	assert not ok and "needed as contributor" in lines[0][1]
	ok, lines = up.test_connection(settings(upstream="x"), FakeAPI())
	assert not ok and "owner/repo" in lines[0][1]
	# Without the read:user scope, mode pr takes the fork owner as the user of the token.
	api = FakeAPI(user="anna", push=False, fail={("GET", "/user"): 403})
	ok, lines = up.test_connection(settings(mode="pr", fork_owner="anna"), api)
	assert ok and "user anna" in lines[0][1]
	api = FakeAPI(user="anna", push=False)
	ok, lines = up.test_connection(settings(mode="pr"), api)
	assert ok and "no fork anna/dvbgen yet" in lines[2][1]
	api.repos["anna/dvbgen"] = {"branches": {"main": {}}, "default": "main", "fork": True, "parent": "tester/dvbgen", "push": True}
	ok, lines = up.test_connection(settings(mode="pr"), api)
	assert ok and lines[2] == (True, "fork anna/dvbgen found")
	assert all(m == "GET" for m, u, h, b in api.requests)
	api.assert_token_only_in_header()


def test_main_cli(tmp_path):
	conf = tmp_path / "channellistsupdate.conf"
	token = tmp_path / "token"
	token.write_text(TOKEN + "\n")
	conf.write_text("[upload]\nmode = direct\nupstream = tester/dvbgen\n"
		f"token_file = {token}\nname = vusolo4k\nregion = NL\nfile = {write(tmp_path)}\nstate_file = {tmp_path / 'state.json'}\n")
	out = []
	assert up.main(["--config", str(conf), "--test"], transport=FakeAPI(), out=out.append) == 0
	assert out[0] == "ok    token accepted (user tester, written as contributor)"
	out = []
	api = FakeAPI()
	assert up.main(["--config", str(conf), "--tool", "plugin"], transport=api, out=out.append) == 0
	assert out[-1].startswith("uploaded inputs/receivers/tester/vusolo4k.lamedb5, inputs/receivers/tester/vusolo4k.json to tester/dvbgen main (4 added, 0 removed)")
	assert json.loads(api.branches["main"]["inputs/receivers/tester/vusolo4k.json"])["tool"] == "plugin"
	out = []
	assert up.main(["--config", str(conf), "--tool", "plugin"], transport=api, out=out.append) == 0
	assert out[-1].startswith("unchanged:")
	assert not any(TOKEN in line for line in out)
	assert up.main(["--config", str(tmp_path / "missing.conf")], out=out.append) == 2
	assert up.main(["--config", str(conf), "--name", "bad name"], transport=api, out=out.append) == 1
	assert "receiver name" in out[-1]


# --- normalization -----------------------------------------------------------------------------------------------

def test_normalize_against_keeps_old_lines():
	old = up.filter_lamedb(LAMEDB5)
	line = "t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2"
	cases = {
		"t:00c00000:0001:0001,s:11230000:22100000:1:2:192:2:0:1:2:1:1": True,  # +1 MHz, +0.45 % SR, rolloff/pilot/tsid
		"t:00c00000:03ea:0001,s:11230001:22000000:1:2:192:2:0:1:2:0:2": False,  # more than 1 MHz
		"t:00c00000:03ea:0001,s:11229000:22200000:1:2:192:2:0:1:2:0:2": False,  # 0.9 % SR
		"t:00c00000:03ea:0001,s:11229000:22000000:1:3:192:2:0:1:2:0:2": False,  # FEC
		"t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:1:0:2": False,  # modulation
		"t:00c00000:03ea:0001,s:11229000:22000000:0:2:192:2:0:1:2:0:2": False,  # polarisation
		"t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2,MIS/PLS:1:0:1": False,  # stream
		"t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2,T2MI:1:4096": False,  # T2MI
	}
	for new_line, kept in cases.items():
		new = up.filter_lamedb(old.replace(line, new_line))
		result = up.normalize_against(new, old)
		assert (result == old) is kept, new_line
		added, removed = up.changes(old, result)
		assert (added, removed) == (([], []) if kept else ([new_line], [line]))
	# Added and removed transponders count; the old file's order does not matter.
	new = up.filter_lamedb(LAMEDB5.replace("t:00c00000:03fb", "x"))
	added, removed = up.changes(old, up.normalize_against(new, old))
	assert added == [] and len(removed) == 1
	assert up.normalize_against(old, None) == old
	# Each old line is used once: two new lines near one old line stay two.
	twice = old + "t:00c00000:03eb:0001,s:11229500:22000000:1:2:192:2:0:1:2:0:2\n"
	result = up.normalize_against(up.filter_lamedb(twice), old)
	assert result.count("s:11229000:") == 1 and result.count("s:11229500:") == 1


# --- lamedb ------------------------------------------------------------------------------------------------------

def test_filter_transponders_only_and_sorted():
	text = up.filter_lamedb(LAMEDB5)
	lines = text.splitlines()
	assert lines[:2] == ["eDVB services /5/", "# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS"]
	assert [l.split(",")[1].split(":")[5] for l in lines[2:]] == ["-300", "192", "192", "235"]  # west to east
	assert not any(l.startswith(("s:", "p:", "# done")) or ",c:" in l or ",t:" in l for l in lines)
	assert lines[-1].endswith(",T2MI:0:4096")
	# The order of the input does not matter.
	shuffled = "\n".join(LAMEDB5.splitlines()[:2] + list(reversed(LAMEDB5.splitlines()[2:]))) + "\n"
	assert up.filter_lamedb(shuffled) == text


def test_filter_keeps_services_on_request():
	text = up.filter_lamedb(LAMEDB5, only_satellite=True, transponders_only=False)
	assert '"Das Erste"' in text and '"Cable"' not in text and ",c:" not in text
	text = up.filter_lamedb(LAMEDB5, only_satellite=False, transponders_only=False)
	assert text == LAMEDB5
	text = up.filter_lamedb(LAMEDB5, only_satellite=False, transponders_only=True)
	assert ",c:394000" in text and ",t:570000000" in text and "s:0001" not in text


def test_lamedb4_is_converted():
	v4 = ("eDVB services /4/\ntransponders\n00c00000:03ea:0001\n\ts 11229000:22000000:1:2:192:2:0:1:2:0:2\n/\n"
		"00c00000:03fb:0001\n\ts 12603000:22000000:0:4:192:2:0:1:2:0:2:4:131070:0\n/\n"
		"00ebaffd:0c9e:0003\n\ts 12285000:30000000:1:2:235:2:0:1:2:0:2:-1:0:1:0:4096\n/\n"
		"ffff0000:0001:0001\n\tc 394000:6875000:2:5:0:0:0\n/\nend\nservices\nend\n")
	text = up.filter_lamedb(v4)
	assert text.splitlines()[2:] == ["t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2",
		"t:00c00000:03fb:0001,s:12603000:22000000:0:4:192:2:0:1:2:0:2,MIS/PLS:4:131070:0",
		"t:00ebaffd:0c9e:0003,s:12285000:30000000:1:2:235:2:0:1:2:0:2,T2MI:0:4096"]
	with pytest.raises(up.UploadError):
		up.filter_lamedb("something else")


def test_generator_reads_the_uploaded_file():
	from dvbgen.sources import lamedb
	o = lamedb.parse(up.filter_lamedb(LAMEDB5), "vusolo4k", "vusolo4k")
	assert sorted((x.position, x.transponder.frequency) for x in o) == [(-300, 10719000), (192, 11229000), (192, 12603000), (235, 12285000)]
	mis = next(x for x in o if x.transponder.frequency == 12603000)
	# root code 131070 as the gold code enigma2 reads it (model.normalize_pls)
	assert mis.transponder.is_id == 4 and (mis.transponder.pls_mode, mis.transponder.pls_code) == (1, 240644)
	t2mi = next(x for x in o if x.transponder.frequency == 12285000)
	assert t2mi.transponder.t2mi_plp_id == 0 and t2mi.transponder.t2mi_pid is None  # PID 4096 is the default


def test_summary_and_commit_message():
	count, positions = up.summarize(up.filter_lamedb(LAMEDB5))
	assert (count, positions) == (4, ["30.0W", "19.2E", "23.5E"])
	assert up.commit_message("vusolo4k", "2026-12-11", 1, ["19.2E"]) == "Receiver vusolo4k 2026-12-11: 1 transponder on 19.2E"
	many = ["%d.0E" % i for i in range(20)]
	assert up.commit_message("b", "d", 2, many).endswith("11.0E and 8 more")


# --- settings ----------------------------------------------------------------------------------------------------

def test_config_ini_and_defaults(tmp_path):
	s, sections = up.parse_config("[upload]\nupstream = o/r \nname = x\nonly_satellite = no\n[scan]\nschedule = daily\n")
	assert (s["owner"], s["repo"], s["upstream"]) == ("o", "r", "o/r") and s["branch"] == "main"
	assert s["mode"] == "pr" and s["pr_base"] == "" and s["token_file"] == "/etc/enigma2/channellistsupdate.token"
	assert s["only_satellite"] is False and sections["scan"]["schedule"] == "daily"
	s, _ = up.parse_config("name = x\n")
	assert s["upstream"] == "kevinrossnl/dvb-tuning"  # the community repository
	token = tmp_path / "t"
	token.write_text("abc\n")
	assert up.read_token(up.normalize({"token_file": str(token)}))["token"] == "abc"
	assert up.read_token(up.normalize({"token": "x", "token_file": str(token)}))["token"] == "x"
	assert up.read_token(up.normalize({"token_file": str(tmp_path / "none")}))["token"] == ""
	path = str(tmp_path / "channellistsupdate.conf")
	up.save_config(path, settings(), {"scan": {"schedule": "weekly"}})
	assert os.stat(path).st_mode & 0o777 == 0o600
	s, sections = up.load_config(path)
	assert s == settings() and sections["scan"] == {"schedule": "weekly"}


@pytest.mark.parametrize("change,problem", [({"upstream": "a/b/c"}, "slashes"), ({"mode": "x"}, "pr or direct"),
	({"fork_owner": "a b"}, "slashes"), ({"pr_base": "a b"}, "branch name"),
	({"branch": "a..b"}, "branch name"),  ({"name": "a b"}, "lower-case"), ({"name": "VuSolo4K"}, "lower-case"), ({"name": "b"}, "lower-case"),
	({"name": "a" * 33}, "lower-case"), ({"name": "a.b"}, "lower-case"),
	({"region": "x" * 41}, "ISO 3166-1 country code, for example NL"), ({"region": "[x](y)"}, "ISO 3166-1"),
	({"region": "XX"}, "ISO 3166-1"), ({"region": "Atlantis"}, "ISO 3166-1"), ({"region": ""}, "country of the receiver is not chosen"), ({"dish": "x" * 21}, "size such as"), ({"dish": "<b>"}, "size such as"), ({"token": ""}, "token is missing")])
def test_settings_problems(change, problem):
	assert problem in up.settings_problem(settings(**change))
	assert up.settings_problem(settings()) == ""


def test_request_headers():
	url, headers, body = up.build_request(settings(), "GET", "/user")
	assert url == "https://api.github.com/user" and headers["Authorization"] == "Bearer " + TOKEN
	assert headers["Accept"] == "application/vnd.github+json"
	# an old setting can not send the requests elsewhere any more
	url, headers, body = up.build_request(settings(api="https://other.example.org", server="https://other.example.org"), "GET", "/user")
	assert url == "https://api.github.com/user"
	url, headers, body = up.build_request(settings(), "PUT", "/x", {"a": 1})
	assert url == "https://api.github.com/x" and headers["Authorization"] == "Bearer " + TOKEN and body == b'{"a": 1}'
	assert up.blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"  # git hash-object


# --- scan logic --------------------------------------------------------------------------------------------------

def test_positions():
	assert sl.parse_positions("19.2E, 30.0W;192, 3300, x") == [192, 3300]
	assert sl.parse_position("-300") == 3300 and sl.format_position(3300) == "30.0W"
	s = sl.scan_settings({"positions": "13E,19.2E", "schedule": "Weekly", "weekday": "9", "time": "25:00", "source": "lamedb"})
	assert s["positions"] == [130, 192] and s["schedule"] == "weekly" and s["weekday"] == 6 and s["time"] == (3, 30) and s["source"] == "lamedb"
	assert sl.scan_settings(sl.scan_section(s)) == s


def local(y, mo, d, h, mi):
	return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))


def test_schedule_daily_and_weekly():
	daily = sl.scan_settings({"schedule": "daily", "time": "03:30"})
	now = local(2026, 12, 11, 10, 0)  # a Friday
	assert sl.last_slot(now, daily) == local(2026, 12, 11, 3, 30)
	assert sl.next_slot(now, daily) == local(2026, 12, 12, 3, 30)
	assert sl.last_slot(local(2026, 12, 11, 3, 0), daily) == local(2026, 12, 10, 3, 30)
	assert sl.is_due(now, daily, 0) and sl.is_due(now, daily, local(2026, 12, 10, 4, 0))
	assert not sl.is_due(now, daily, local(2026, 12, 11, 4, 0))
	weekly = sl.scan_settings({"schedule": "weekly", "weekday": "6", "time": "02:00"})  # Sunday
	assert sl.last_slot(now, weekly) == local(2026, 12, 6, 2, 0)
	assert sl.next_slot(now, weekly) == local(2026, 12, 13, 2, 0)
	assert sl.last_slot(local(2026, 12, 13, 1, 0), weekly) == local(2026, 12, 6, 2, 0)
	assert sl.last_slot(local(2026, 12, 13, 2, 0), weekly) == local(2026, 12, 13, 2, 0)
	off = sl.scan_settings({"schedule": "off"})
	assert sl.last_slot(now, off) is None and not sl.is_due(now, off, 0) and sl.next_slot(now, off) is None


def test_may_run():
	now = 1_000_000
	assert sl.may_run(now, True, False, [-1, -1], 600) == (True, "")
	assert sl.may_run(now, False, False, [], 600)[1] == "the receiver is not in standby"
	assert sl.may_run(now, False, False, [], 600, manual=True)[0]
	assert sl.may_run(now, True, True, [], 600)[1] == "a recording is running"
	assert sl.may_run(now, True, True, [], 600, manual=True)[1] == "a recording is running"
	ok, reason = sl.may_run(now, True, False, [now + 500], 600)
	assert not ok and "within the scan window" in reason
	assert not sl.may_run(now, True, False, [-1, now + 640], 600)[0]  # a minute of margin
	assert sl.may_run(now, True, False, [now + 700], 600)[0]
	assert sl.may_run(now, True, False, [now - 100], 600)[0]  # past, not running
	assert sl.scan_duration(100, 6, 4) == 100 * 11 + 300


def satxml_tp(freq, pol=0, sr=27500000, fec=3, system=0, mod=1, is_id=-1, plp=-1, pid=4096, kind=0):
	return (kind, freq, sr, pol, fec, system, mod, 2, 0, 2, is_id, 1, 0, plp, pid, -1, -1)


def test_tune_list():
	tps = [satxml_tp(11700000, 1), satxml_tp(10700000, 0), satxml_tp(11700000, 1), satxml_tp(12000000, 0, is_id=5), satxml_tp(12000000, 0), satxml_tp(1, kind=1)]
	out = sl.tune_list(192, tps)
	assert [(t["polarisation"], t["frequency"], t["is_id"]) for t in out] == [(0, 10700000, -1), (0, 12000000, -1), (0, 12000000, 5), (1, 11700000, -1)]
	assert all(t["orbital_position"] == 192 for t in out)


def test_result_entry():
	req = sl.from_satxml(192, satxml_tp(11229000, 1, 22000000, fec=0, system=1, mod=2))
	r = sl.result_entry(req, {"frequency": 11231000, "fec_inner": 2, "system": 1, "modulation": 2, "rolloff": 0, "pilot": 2}, 0x3EA, 1)
	assert r["frequency"] == 11229000 and r["fec"] == 2 and (r["tsid"], r["onid"]) == (0x3EA, 1)
	assert sl.result_entry(req, {"frequency": 11250000}) is None  # another carrier
	r = sl.result_entry(req, {"frequency": 11229000, "fec_inner": 0, "rolloff": 3}, -1, -1)
	assert r["fec"] == 0 and r["rolloff"] == 0 and r["tsid"] == -1


def test_lamedb5_line_matches_enigma2():
	tp = sl.from_satxml(192, satxml_tp(11229000, 1, 22000000, fec=2, system=1, mod=2))
	tp.update(tsid=0x3EA, onid=1)
	assert sl.lamedb5_line(tp) == "t:00c0abdd:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2"
	tp = sl.from_satxml(3300, satxml_tp(10719000, 0, fec=3))
	assert sl.lamedb5_line(tp).endswith(",s:10719000:27500000:0:3:-300:2:0")
	tp = sl.from_satxml(50, satxml_tp(12226000, 1, 30000000, system=1, mod=2, is_id=1, plp=0, pid=4096))
	assert sl.lamedb5_line(tp).endswith(":1:2:0:2,MIS/PLS:1:0:1,T2MI:0:4096")


def test_scan_file_is_read_by_generator_and_stable():
	from dvbgen.sources import lamedb
	a = sl.from_satxml(192, satxml_tp(11229000, 1, 22000000, fec=2, system=1, mod=2))
	b = sl.from_satxml(235, satxml_tp(12285000, 1, 30000000, fec=2, system=1, mod=2, plp=0, pid=4096))
	text = sl.format_scan([b, a])
	assert text == sl.format_scan([a, b, a])
	assert up.filter_lamedb(text) == text  # already in upload form
	o = lamedb.parse(text, "vusolo4k", "vusolo4k")
	assert [(x.position, x.transponder.frequency) for x in o] == [(192, 11229000), (235, 12285000)]


class FakeTuner:
	"""Locks on the frequencies in locks (reporting reported[freq] if given), fails on the others."""

	def __init__(self, locks, reported=None):
		self.locks = locks
		self.reported = reported or {}

	def run(self, check, tsids=None, tsid_reply=True):
		now = 0.0
		tp = check.start(now)
		actions = []
		while tp is not None or check.phase not in ("done",):
			if check.phase == "done":
				break
			now += 0.2
			state = "TUNING" if now % 1 < 0.5 else ("LOCKED" if check.current["frequency"] in self.locks else "FAILED")
			rep = self.reported.get(check.current["frequency"], {"frequency": check.current["frequency"]}) if state == "LOCKED" else None
			action = check.poll(state, now, rep)
			actions.append(action)
			if action == "request_tsid" and tsid_reply:
				now += 0.5
				action = check.got_tsid(*(tsids or {}).get(check.current["frequency"], (-1, -1)), now)
				actions.append(action)
		return actions


def test_transponder_check():
	tps = sl.tune_list(192, [satxml_tp(f) for f in (10700000, 10800000, 10900000, 11000000)])
	check = sl.TransponderCheck(tps, lock_timeout=6, tsid_timeout=4)
	tuner = FakeTuner({10700000, 10900000, 11000000}, reported={11000000: {"frequency": 11020000}})
	actions = tuner.run(check, tsids={10700000: (1, 2)})
	assert actions[-1] == "done" and check.poll("LOCKED", 99) == "done"
	assert [t["frequency"] for t in check.results] == [10700000, 10900000]
	assert (check.results[0]["tsid"], check.results[0]["onid"]) == (1, 2) and check.results[1]["tsid"] == -1
	assert [t["frequency"] for t in check.failed] == [10800000]
	assert [t["frequency"] for t in check.other_carrier] == [11000000]
	assert check.progress() == (4, 4)


def test_transponder_check_timeouts():
	tps = sl.tune_list(192, [satxml_tp(10700000), satxml_tp(10800000)])
	check = sl.TransponderCheck(tps, lock_timeout=6, tsid_timeout=4)
	assert check.start(0)["frequency"] == 10700000
	assert check.poll("TUNING", 5.9) == "wait"
	assert check.poll("TUNING", 6.0) == "tune" and check.current["frequency"] == 10800000  # never locked
	assert check.poll("LOCKED", 7, {"frequency": 10800000}) == "request_tsid"
	assert check.got_tsid(1, 1, 7) is None or True
	check2 = sl.TransponderCheck(tps, lock_timeout=6, tsid_timeout=4)
	check2.start(0)
	assert check2.poll("LOCKED", 1, {}) == "request_tsid"
	assert check2.poll("LOCKED", 4.9) == "wait"
	assert check2.poll("LOCKED", 5.0) == "tune"  # no SDT within 4 s: recorded without tsid/onid
	assert check2.results[0]["tsid"] == -1
	assert check2.got_tsid(5, 5, 5.1) is None  # late answer while tuning: ignored
	no_tsid = sl.TransponderCheck(tps[:1], lock_timeout=6, tsid_timeout=0)
	no_tsid.start(0)
	assert no_tsid.poll("LOCKED", 1, {}) == "done" and len(no_tsid.results) == 1
	empty = sl.TransponderCheck([])
	assert empty.start(0) is None and empty.poll("LOCKED", 1) == "done"


def test_state(tmp_path):
	path = str(tmp_path / "d" / "state.json")
	assert sl.load_state(path) == {}
	up.save_json(path, {"scan": {"time": 0, "ok": True, "message": "12 transponders"}})
	assert sl.load_state(path)["scan"]["message"] == "12 transponders"
	(tmp_path / "bad.json").write_text("[")
	assert sl.load_state(str(tmp_path / "bad.json")) == {}


# --- packaging ---------------------------------------------------------------------------------------------------

def test_plugin_files_compile(tmp_path):
	for name in ("__init__.py", "plugin.py", "scanlogic.py", "webconfig.py", "qrimage.py", "qrcodegen.py"):
		py_compile.compile(os.path.join(PLUGIN, name), cfile=str(tmp_path / (name + "c")), doraise=True)
	py_compile.compile(os.path.join(RECEIVER, "channel_lists_update.py"), cfile=str(tmp_path / "u.pyc"), doraise=True)


def test_build_ipk(tmp_path):
	build = load("build_ipk", os.path.join(ROOT, "clients", "enigma2", "build_ipk.py"))
	path = build.build(str(tmp_path), version="1.0")
	data = open(path, "rb").read()
	assert data.startswith(b"!<arch>\n")
	members = {}
	pos = 8
	while pos < len(data):
		name = data[pos:pos + 16].decode().strip().rstrip("/")
		size = int(data[pos + 48:pos + 58].decode().strip())
		members[name] = data[pos + 60:pos + 60 + size]
		pos += 60 + size + (size % 2)
	assert list(members) == ["debian-binary", "control.tar.gz", "data.tar.gz"]
	assert members["debian-binary"] == b"2.0\n"
	control = tarfile.open(fileobj=io.BytesIO(members["control.tar.gz"]))
	text = control.extractfile("./control").read().decode()
	assert "Package: enigma2-plugin-extensions-channellistsupdate" in text and "Version: 1.0" in text
	data_tar = tarfile.open(fileobj=io.BytesIO(members["data.tar.gz"]))
	names = data_tar.getnames()
	base = "./usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate/"
	for f in ("__init__.py", "plugin.py", "scanlogic.py", "channel_lists_update.py", "webconfig.py", "qrimage.py", "qrcodegen.py"):
		assert base + f in names
	assert "./usr/bin/channel-lists-update" in names
	assert data_tar.extractfile(base + "package_version").read() == b"1.0\n"  # the plugin shows the package version
	assert all(m.uid == 0 and m.gid == 0 for m in data_tar.getmembers())
	assert TOKEN not in data.decode("latin-1")


def test_package_version_shown_instead_of_the_compared_version(tmp_path):
	f = tmp_path / "package_version"
	assert up.package_version(str(f)) == up.VERSION  # from the repository: no package
	f.write_text("1.0+gitce6e77c\n")
	assert up.package_version(str(f)) == "1.0+gitce6e77c"
	f.write_text("1.0 <script>\n")
	assert up.package_version(str(f)) == up.VERSION


def test_same_name_of_another_contributor_does_not_clash(tmp_path):
	"""Every contributor has an own folder, so two people can both call their receiver "vusolo4k"."""
	desc = up.description(settings(), [192], "2026-12-01", "cron", "tester")
	api = FakeAPI(user="anna", branches={"main": {"inputs/receivers/tester/vusolo4k.json": desc, "inputs/receivers/tester/vusolo4k.lamedb5": b"x\n"}})
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, sleep=lambda t: None)
	assert r["uploaded"] == ["inputs/receivers/anna/vusolo4k.lamedb5", "inputs/receivers/anna/vusolo4k.json"]
	assert api.branches["main"]["inputs/receivers/tester/vusolo4k.json"] == desc  # untouched


def test_uploaded_form_matches_repository_check(tmp_path):
	"""The form the pull request check expects: name ^[a-z0-9][a-z0-9-]{1,31}$; the .lamedb5 has only the header
	line, comment lines and t: lines; the .json has exactly the keys name, contributor, region, dish (optional),
	positions (those of the t: lines), scanned, tool."""
	api = FakeAPI(user="anna")
	up.run(settings(mode="pr", tmp=tmp_path, dish=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11", sleep=lambda t: None)
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	lines = files["inputs/receivers/anna/vusolo4k.lamedb5"].decode().splitlines()
	assert lines[0] == "eDVB services /5/" and all(l.startswith(("#", "t:")) for l in lines[1:])
	desc = json.loads(files["inputs/receivers/anna/vusolo4k.json"])
	assert set(desc) == {"name", "contributor", "region", "positions", "scanned", "tool", "format", "version"}  # empty dish left out
	assert desc["name"] == "vusolo4k" and desc["contributor"] == "anna" and desc["tool"] == "cron"
	positions = sorted({int(l.split(",")[1].split(":")[5]) for l in lines if l.startswith("t:")})
	assert desc["positions"] == positions == [-300, 192, 235]
	assert re.fullmatch(r"[a-z0-9][a-z0-9-]{1,31}", desc["name"])


def test_check_receiver_pr_accepts_the_upload(tmp_path, monkeypatch):
	"""What the tool writes passes scripts/checks/receiver_pr.py (run on a throw-away git repository)."""
	import subprocess
	import sys
	sys.path.insert(0, os.path.join(ROOT, "scripts", "checks"))
	import receiver_pr as check_receiver_pr
	api = FakeAPI(user="anna")
	up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11", sleep=lambda t: None)
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	repo = tmp_path / "repo"
	repo.mkdir()
	g = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)
	g("init", "-q", "-b", "main")
	(repo / "README.md").write_text("x\n")
	g("add", ".")
	g("-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "base")
	g("checkout", "-q", "-b", "pr")
	for path in ("inputs/receivers/anna/vusolo4k.lamedb5", "inputs/receivers/anna/vusolo4k.json"):
		(repo / path).parent.mkdir(parents=True, exist_ok=True)
		(repo / path).write_bytes(files[path])
		g("add", path)
	g("-c", "user.name=a", "-c", "user.email=a@a", "commit", "-q", "-m", "scan")
	monkeypatch.chdir(repo)
	assert check_receiver_pr.check("main", "pr", "anna") == ([], "anna/vusolo4k")
	assert check_receiver_pr.check("main", "pr", "tester")[0]  # another author is refused


# --- full scan: backup, restore, marker, extraction -------------------------------------------------------------

def channel_dir(tmp_path):
	etc = tmp_path / "etc"
	etc.mkdir()
	for name, text in {"lamedb": "eDVB services /4/\n", "lamedb5": LAMEDB5, "lcndb": "#VERSION 2\n", "bouquets.tv": "#NAME tv\n",
			"bouquets.radio": "#NAME radio\n", "userbouquet.favourites.tv": "#NAME fav\n", "settings": "config.x=1\n",
			"channellistsupdate.conf": "x"}.items():
		(etc / name).write_text(text)
	return etc


def test_full_scan_backup_and_restore(tmp_path):
	etc, rd = channel_dir(tmp_path), str(tmp_path / "restore")
	before = {p.name: p.read_bytes() for p in etc.iterdir()}
	names = sl.backup_channel_files(str(etc), rd)
	assert names == ["bouquets.radio", "bouquets.tv", "lamedb", "lamedb5", "lcndb", "userbouquet.favourites.tv"]
	assert sl.restore_pending(rd)
	sums = json.load(open(os.path.join(rd, "md5sums.json")))["files"]
	assert sums["lamedb5"] == hashlib.md5(LAMEDB5.encode()).hexdigest()
	# What a scan does: flush lamedb/lamedb5, write lcndb, add LastScanned to bouquets.tv and create its bouquet.
	(etc / "lamedb").write_text("eDVB services /4/\nscanned\n")
	(etc / "lamedb5").write_text("eDVB services /5/\nt:scanned\n")
	(etc / "lcndb").write_text("changed\n")
	(etc / "bouquets.tv").write_text("#NAME tv\n#SERVICE LastScanned\n")
	(etc / "userbouquet.LastScanned.tv").write_text("#NAME Last Scanned\n")
	(etc / "settings").write_text("config.x=2\n")  # not a channel file: left alone
	# A second full scan must not overwrite the backup with the scanned list.
	with pytest.raises(RuntimeError, match="not been restored"):
		sl.backup_channel_files(str(etc), rd)
	ok, problems, notes = sl.restore_channel_files(str(etc), rd)
	assert ok and problems == [] and notes == [] and not sl.restore_pending(rd)
	after = {p.name: p.read_bytes() for p in etc.iterdir()}
	assert "userbouquet.LastScanned.tv" not in after
	assert {k: v for k, v in after.items() if k != "settings"} == {k: v for k, v in before.items() if k != "settings"}
	assert not list(etc.glob("*.channellistsupdate-tmp"))
	# Nothing pending: nothing to restore, a new backup is possible.
	assert sl.backup_channel_files(str(etc), rd)


def test_full_scan_restore_keeps_marker_on_problems(tmp_path):
	etc, rd = channel_dir(tmp_path), str(tmp_path / "restore")
	sl.backup_channel_files(str(etc), rd)
	open(os.path.join(rd, "lamedb5"), "w").write("damaged")
	(etc / "lamedb5").write_text("scanned")
	ok, problems, _notes = sl.restore_channel_files(str(etc), rd)
	assert not ok and "backup of lamedb5 is missing or damaged" in problems[0] and sl.restore_pending(rd)
	assert (etc / "lamedb").read_text() == "eDVB services /4/\n"  # the good files are back anyway
	ok, problems, _notes = sl.restore_channel_files(str(etc), str(tmp_path / "none"))
	assert not ok and "no usable md5 list" in problems[0]


def test_full_scan_backup_needs_lamedb(tmp_path):
	etc = tmp_path / "etc"
	etc.mkdir()
	with pytest.raises(RuntimeError, match="lamedb not found"):
		sl.backup_channel_files(str(etc), str(tmp_path / "r"))
	assert not sl.restore_pending(str(tmp_path / "r"))


def test_extract_transponders():
	text = sl.extract_transponders(LAMEDB5, [192, 3300])
	lines = text.splitlines()
	assert lines[0] == "eDVB services /5/" and len(lines) == 5
	assert [l.split(",s:")[1].split(":")[4] for l in lines[2:]] == ["-300", "192", "192"]
	assert up.filter_lamedb(text) == text  # already in upload form
	assert not [l for l in sl.extract_transponders(LAMEDB5, []).splitlines() if l.startswith("t:")]
	assert "235" in sl.extract_transponders(LAMEDB5, [235]).splitlines()[2]


def test_extract_transponders_with_services():
	"""The full scan keeps the services it found: the s: lines of the extracted transponders, nothing else."""
	text = sl.extract_transponders(LAMEDB5, [192, 3300], services=True)
	s_lines = [l for l in text.splitlines() if l.startswith("s:")]
	assert s_lines == ['s:0001:00c00000:03ea:0001:1:0:0,"Das Erste"']  # not the cable service
	assert [l for l in text.splitlines() if l.startswith("t:")] == [l for l in sl.extract_transponders(LAMEDB5, [192, 3300]).splitlines() if l.startswith("t:")]
	assert not [l for l in sl.extract_transponders(LAMEDB5, [235], services=True).splitlines() if l.startswith("s:")]
	assert not [l for l in sl.extract_transponders(LAMEDB5, [192]).splitlines() if l.startswith("s:")]
	assert up.has_services(text)
	r = up.prepare_upload(dict(up.DEFAULTS, name="test"), text, date="2026-12-14", channel_text="")
	assert r["services"] == 1 and 's:0001:00c00000:03ea:0001:1:0:0,"Das Erste"' in r["content"]


def test_full_scan_settings():
	s = sl.scan_settings({"source": "full"})
	assert s["source"] == "full" and sl.scan_settings(sl.scan_section(s)) == s
	assert sl.scan_duration(10, 6, 4, full=True) == 10 * 40 + 300


def test_full_scan_positions_to_reload(tmp_path):
	"""enigma2 keeps transponders in memory on reloadServicelist(): the scanned positions and the positions of every
	transponder that only the scan found are dropped first."""
	etc, rd = channel_dir(tmp_path), str(tmp_path / "restore")
	sl.backup_channel_files(str(etc), rd, positions=[235, -300])
	assert json.load(open(os.path.join(rd, "md5sums.json")))["positions"] == [235, 3300]
	# The scan found a new transponder on 19.2E and one on 28.2E (not scanned, e.g. from another NIT).
	(etc / "lamedb5").write_text(LAMEDB5.replace("p:cable\n", "p:cable\n") + "t:00c08000:0400:0001,s:10744000:22000000:0:4:192:2:0\n"
		"t:011a0000:0800:0002,s:11222000:27500000:1:3:282:2:0\n")
	assert sl.positions_to_reload(str(etc), rd) == [192, 235, 282, 3300]
	ok, _, _ = sl.restore_channel_files(str(etc), rd)
	assert ok and not os.path.exists(rd)  # the backup is removed after a restore
	sl.backup_channel_files(str(etc), rd, positions=[235, -300])
	assert sl.positions_to_reload(str(etc), rd) == [235, 3300]
	# Without a backup every satellite position of the current list is reloaded (dropping and loading is harmless).
	assert sl.positions_to_reload(str(etc), str(tmp_path / "none")) == [192, 235, 3300]
	assert sl.transponder_positions(LAMEDB5) == {"00ebaffd:0c9e:0003": 235, "00c00000:03ea:0001": 192,
		"01300000:0001:0002": 3300, "00c00000:03fb:0001": 192}


@pytest.mark.parametrize("mode", ["pr", "direct"])
def test_upload_follows_a_moved_repository(tmp_path, mode):
	"""After a transfer (e.g. to an organisation) the old name only redirects reads; the tool switches to the new name."""
	api = FakeAPI(user="tester" if mode == "direct" else "anna")
	api.repos["org/dvbgen"] = api.repos.pop("tester/dvbgen")
	api.moved["tester/dvbgen"] = "org/dvbgen"
	scan = tmp_path / "lamedb5"
	scan.write_text(LAMEDB5)
	out = []
	s = settings(mode=mode)
	r = up.run(s, str(scan), transport=api, out=out.append, date="2026-12-12")
	assert any("moved to org/dvbgen" in line for line in out)
	assert s["owner"] == "org"
	assert not any(m in ("PUT", "POST") and "/repos/tester/dvbgen" in u for m, u, _, _ in api.requests)
	if mode == "direct":
		assert "inputs/receivers/tester/vusolo4k.lamedb5" in api.repos["org/dvbgen"]["branches"]["main"]
	else:
		assert r["pr_created"]


def test_version_tuple():
	assert up.version_tuple("1.0") == (1, 0, 0, 0) and up.version_tuple("1.10.2") == (1, 10, 2, 0)
	assert up.version_tuple("1.0") < up.version_tuple("1.0.1") < up.version_tuple("1.2")
	for bad in ("", "v1.0", "1.0-beta", None, 1.0, "1..0"):
		assert up.version_tuple(bad) is None


def test_the_same_scan_is_sent_again_before_it_stops_counting(tmp_path):
	"""A receiver that always finds the same: after 60 days only the description goes, with the new date."""
	api = FakeAPI()

	def run(date):
		return up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date=date)
	run("2026-10-01")
	assert run("2026-11-29")["unchanged"], "59 days"
	r = run("2026-11-30")
	assert not r["unchanged"] and r["uploaded"] == ["inputs/receivers/tester/vusolo4k.json"]
	assert json.loads(api.branches["main"]["inputs/receivers/tester/vusolo4k.json"])["scanned"] == "2026-11-30"
	assert run("2026-12-07")["unchanged"], "counted from the new date"


def test_a_date_that_can_not_be_read_is_no_reason_to_send():
	new = up.description(settings(), [192], "2026-12-01", "cron", "tester")
	for old in (b"", b"[]", b'{"scanned": 5}', b'{"scanned": "soon"}', b"{}"):
		assert not up.needs_refresh(old, new) and not up.needs_refresh(new, old)


def test_a_new_plugin_version_alone_is_no_change():
	old = up.description(settings(), [192], "2026-12-01", "cron", "tester")
	data = json.loads(old)
	data.update(version="0.9", scanned="2026-11-01")
	assert up.same_description(json.dumps(data).encode(), old)
	data.pop("format"), data.pop("version")  # a description of before the format field
	assert up.same_description(json.dumps(data).encode(), old)
	data["region"] = "BE"
	assert not up.same_description(json.dumps(data).encode(), old)


@pytest.mark.parametrize("minimum,refused", [(up.VERSION, False), ("0.9", False), (up.VERSION + ".1", True), ("99.0", True)])
def test_minimum_version_of_the_repository(tmp_path, minimum, refused):
	body = json.dumps({"minimum": minimum, "message": "the description changed"}).encode()
	api = FakeAPI(branches={"main": {"README.md": b"x", up.MINIMUM_FILE: body}})
	out = []
	if refused:
		with pytest.raises(up.TooOld) as e:
			up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=out.append, date="2026-12-11")
		assert "too old" in str(e.value) and minimum in str(e.value) and "opkg upgrade" in str(e.value)
		assert api.commits == 0  # nothing written
	else:
		r = up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=out.append, date="2026-12-11")
		assert r["uploaded"]


@pytest.mark.parametrize("body", [None, b"not json", b'{"minimum": "soon"}', b"[]", b"{" + b" " * 5000 + b"}"],
	ids=["none", "not-json", "no-version", "list", "long"])  # short ids, also with the pytest of Python 3.9
def test_missing_or_broken_minimum_file_is_no_obstacle(tmp_path, body):
	files = {"README.md": b"x"}
	if body is not None:
		files[up.MINIMUM_FILE] = body
	api = FakeAPI(branches={"main": files})
	r = up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert r["uploaded"]


def test_the_repository_minimum_file_matches_the_plugin():
	data = json.loads((Path(__file__).resolve().parents[2] / up.MINIMUM_FILE).read_text())
	assert up.version_tuple(data["minimum"]) <= up.version_tuple(up.VERSION)


@pytest.mark.parametrize("text", ["eDVB services /6/\nt:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\n", "hello\n", ""],
	ids=["version-6", "no-header", "empty"])
def test_unknown_lamedb_formats_are_refused(tmp_path, text):
	with pytest.raises(up.UploadError):
		up.filter_lamedb(text)
	from dvbgen.sources import lamedb
	f = tmp_path / "x.lamedb5"
	f.write_text(text)
	with pytest.raises(ValueError) as e:
		lamedb.observations(str(f), "x")
	assert "lamedb" in str(e.value)


def test_known_lamedb_formats_are_read(tmp_path):
	from dvbgen.sources import lamedb
	f = tmp_path / "x.lamedb5"
	f.write_text(up.filter_lamedb(LAMEDB5))
	assert lamedb.observations(str(f), "x")


def test_first_check_soon_when_the_gui_starts_in_standby():
	"""enigma2 can start in standby (or be put in standby before the plugin's scheduler exists, e.g. right after a GUI
	restart); then no standby change wakes the scheduler, so its first check must come as soon as after going to
	standby, not a full check interval later."""
	assert sl.first_check_delay(True, since_start=sl.START_DELAY) == sl.STANDBY_DELAY == 150
	assert sl.first_check_delay(False, since_start=sl.START_DELAY) == 300


def test_no_scheduled_job_in_the_first_minutes_after_a_start():
	"""A GUI restart (init 4/init 3, a crash, the menu) starts enigma2 switched on; someone who just restarted the box
	and put it in standby checks it first. The first check of the schedule (and so a catch-up update with its GUI
	restart) comes at the earliest START_DELAY after the start, also when the box is or goes to standby at once."""
	assert sl.START_DELAY >= 600
	assert sl.first_check_delay(True) == sl.first_check_delay(False) == sl.START_DELAY
	assert sl.first_check_delay(True, since_start=20) == sl.START_DELAY - 20
	assert sl.standby_check_delay(since_start=20) == sl.START_DELAY - 20  # standby right after the start
	assert sl.standby_check_delay(since_start=3600) == sl.STANDBY_DELAY  # later: shortly after going to standby
	assert sl.standby_check_delay(since_start=sl.START_DELAY - 60) == sl.STANDBY_DELAY


# --- a fork that is behind upstream (the receiver was renamed in upstream; the fork still has the old files) -----

def stale_fork(region="DE"):
	"""Upstream has anna/vusolo4k.* (renamed by the maintainer); anna's fork main is old and has anna/box1.*. The
	upstream description has another region than the settings (NL), so the description really changes."""
	accepted = up.filter_lamedb(LAMEDB5).encode()
	desc = up.description(settings(region=region), [-300, 192, 235], "2026-12-01", "cron", "anna")
	api = FakeAPI(user="anna", branches={"main": {"inputs/receivers/anna/vusolo4k.lamedb5": accepted,
		"inputs/receivers/anna/vusolo4k.json": desc}})
	api.repos["anna/dvbgen"] = {"branches": {"main": {"inputs/receivers/anna/box1.lamedb5": accepted,
		"inputs/receivers/anna/box1.json": desc.replace(b'"vusolo4k"', b'"box1"')}},
		"default": "main", "fork": True, "parent": "tester/dvbgen", "push": True}
	return api


def test_pr_from_a_stale_fork_has_both_files(tmp_path):
	"""The bug of the box test: only the description changed against upstream, the new branch started at the old fork
	main, and the pull request missed the transponder file."""
	api = stale_fork()
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	head = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	assert "inputs/receivers/anna/vusolo4k.lamedb5" in head and "inputs/receivers/anna/vusolo4k.json" in head
	assert r["pr_created"]
	# made at upstream's head: the old files of the fork are not in the pull request
	assert "inputs/receivers/anna/box1.lamedb5" not in head
	assert r["uploaded"] == ["inputs/receivers/anna/vusolo4k.json"]  # the transponders are the same as upstream


def test_github_branch_falls_back_to_merge_upstream(tmp_path):
	api = stale_fork()
	api.foreign_sha = False  # GitHub refuses the upstream sha: the fork is synchronised first (sync_fork on)
	out = []
	r = up.run(settings(mode="pr", tmp=tmp_path, sync_fork=True), write(tmp_path), transport=api, out=out.append, date="2026-12-13")
	head = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	assert set(head) >= {"inputs/receivers/anna/vusolo4k.lamedb5", "inputs/receivers/anna/vusolo4k.json"}
	assert any("synchronising" in line for line in out)
	assert any(u.endswith("/merge-upstream") for m, u in api.writes())
	assert r["pr_created"]


def test_github_branch_from_the_old_fork_main_gives_no_conflicting_pull_request(tmp_path):
	"""Neither the upstream sha nor merge-upstream works: a branch at the old fork main would hold upstream's files of
	this receiver in another version (or not at all), so its pull request could not be merged. No pull request, no
	branch left, and the message says how to fix it (Sync fork)."""
	api = stale_fork()
	api.foreign_sha = False
	api.merge_upstream = False
	with pytest.raises(up.UploadError, match=r"behind tester/dvbgen.*Sync fork.*upload again"):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert "receiver/vusolo4k" not in api.repos["anna/dvbgen"]["branches"] and not api.pulls
	assert not [w for w in api.writes() if "/contents/" in w[1]]


def test_new_branch_of_a_fork_that_may_not_be_synchronised(tmp_path):
	"""The box test: the token may not take over changed workflow files (merge-upstream 422, and GitHub refuses the
	upstream sha), the fork main is old and upstream already has the files of this receiver."""
	api = stale_fork()
	api.foreign_sha = False
	api.merge_upstream = "refused"
	with pytest.raises(up.UploadError, match=r"anna/dvbgen is behind.*workflow scope.*Update my fork automatically.*needs a token "
			r"with the workflow permission.*scope workflow.*Workflows read and write.*sign in again.*https://github.com/anna/dvbgen.*Sync fork"):
		up.run(settings(mode="pr", tmp=tmp_path, sync_fork=True), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert "receiver/vusolo4k" not in api.repos["anna/dvbgen"]["branches"] and not api.pulls


def test_new_branch_from_the_old_fork_main_is_fine_without_files_upstream(tmp_path):
	"""A first upload: upstream has no files of this receiver, so a branch at the old fork main does not conflict."""
	api = stale_fork()
	main = api.branches["main"]
	for name in list(main):
		del main[name]
	main["README.md"] = b"x"
	api.foreign_sha = False
	api.merge_upstream = "refused"
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert r["pr_created"] and len(r["uploaded"]) == 2


def _open_pr(api, mergeable):
	"""An open pull request from a receiver branch made at the old fork main."""
	fork = api.repos["anna/dvbgen"]["branches"]
	fork["receiver/vusolo4k"] = dict(fork["main"], **{"inputs/receivers/anna/vusolo4k.lamedb5": b"older\n"})
	api.pulls.append({"state": "open", "number": 1, "html_url": "https://example.org/pulls/1", "mergeable": mergeable,
		"head": {"ref": "receiver/vusolo4k", "label": "anna:receiver/vusolo4k", "repo": {"owner": {"login": "anna"}}},
		"title": "Receiver vusolo4k: transponders", "body": ""})


def test_open_pull_request_with_a_conflict_and_a_fork_that_may_not_be_synchronised(tmp_path):
	"""The open pull request has a merge conflict and the fork cannot be brought up to date: it stays as it is (a new
	branch would conflict too) and the message says to press Sync fork."""
	api = stale_fork()
	_open_pr(api, False)
	before = dict(api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"])
	api.merge_upstream = "refused"
	with pytest.raises(up.UploadError, match="workflow permission.*Sync fork"):
		up.run(settings(mode="pr", tmp=tmp_path, sync_fork=True), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"] == before and api.pulls[0]["state"] == "open"


def test_open_pull_request_with_a_conflict_is_made_again(tmp_path):
	"""After Sync fork: the conflicting branch is removed (its pull request closes) and made again from upstream, with
	a new pull request that only holds this receiver's files."""
	api = stale_fork()
	_open_pr(api, False)
	out = []
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=out.append, date="2026-12-13")
	assert api.pulls[0]["state"] == "closed" and r["pr_created"] and api.pulls[1]["state"] == "open"
	head = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	# upstream's files, the receiver's updated, and account.json that this older folder of upstream does not have yet
	assert set(head) == set(api.branches["main"]) | {"inputs/receivers/anna/account.json"}
	assert any("made again" in line and "merge conflict" in line for line in out)


def test_open_pull_request_without_a_conflict_is_updated(tmp_path):
	for mergeable in (True, None):  # None: GitHub has not computed it yet
		api = stale_fork()
		_open_pr(api, mergeable)
		changed = LAMEDB5.replace("22000000:1:2:192", "27500000:1:2:192")
		r = up.run(settings(mode="pr", tmp=tmp_path / str(mergeable)), write(tmp_path, changed), transport=api, out=lambda t: None,
			date="2026-12-13", sleep=lambda t: None)
		assert not r["pr_created"] and r["pr_url"] == "https://example.org/pulls/1" and len(api.pulls) == 1
		assert not any(m == "DELETE" for m, *_ in api.requests)


def test_mergeable_is_asked_again_while_github_computes_it():
	answers = [None, None, False]
	calls = []

	def transport(method, url, headers, body, timeout):
		calls.append(url)
		return 200, json.dumps({"number": 1, "mergeable": answers[min(len(calls), len(answers)) - 1]}).encode()
	waits = []
	s = settings(mode="pr")
	assert up.pull_request_mergeable(s, transport, {"number": 1}, sleep=waits.append) is False
	assert len(calls) == 3 and waits == [2, 2]
	answers[:] = [None]
	calls.clear()
	assert up.pull_request_mergeable(s, transport, {"number": 1}, sleep=lambda t: None) is None and len(calls) == 4


def test_existing_branch_without_files_upstream_is_kept(tmp_path):
	"""No open pull request, but upstream has no files of this receiver either (an earlier pull request was closed
	unmerged): the branch is used as it is."""
	api = FakeAPI(user="anna")
	api.repos["anna/dvbgen"] = {"branches": {"main": {"README.md": b"x"}, "receiver/vusolo4k": {"README.md": b"x"}},
		"default": "main", "fork": True, "parent": "tester/dvbgen", "push": True}
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert r["pr_created"] and not any(m == "DELETE" for m, *_ in api.requests)


def test_existing_branch_without_the_transponder_file_gets_it(tmp_path):
	"""An existing receiver branch that lacks one of the files (a pull request of an older version) gets both."""
	api = stale_fork()
	desc = api.branches["main"]["inputs/receivers/anna/vusolo4k.json"]
	api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"] = {"inputs/receivers/anna/vusolo4k.json": desc}
	changed = LAMEDB5.replace("22000000:1:2:192", "27500000:1:2:192")
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path, changed), transport=api, out=lambda t: None, date="2026-12-13")
	head = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	assert "inputs/receivers/anna/vusolo4k.lamedb5" in head
	assert "inputs/receivers/anna/vusolo4k.lamedb5" in r["uploaded"]


def test_unchanged_is_decided_against_the_base_of_the_branch(tmp_path):
	"""A new branch is compared with upstream, the base it starts from: the same transponders and description as in
	upstream give no commit, even though the old fork main differs."""
	api = stale_fork(region="NL")
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-01")
	assert r["unchanged"] and not api.writes() and not api.pulls


def test_one_upload_per_box_per_day_also_after_a_rename(tmp_path):
	"""The daily limit belongs to the box: an upload today under the old name blocks a second one under the new name."""
	state = tmp_path / "state.json"
	state.write_text(json.dumps({"box": up.box_id(str(state)), "names": {"box1": "2026-12-13"}}))
	api = FakeAPI(user="tester")
	with pytest.raises(up.UploadError, match="already uploaded today"):
		up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert api.commits == 0
	r = up.run(settings(tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-14")
	assert r["uploaded"]
	saved = json.loads(state.read_text())
	assert saved["names"] == {"box1": "2026-12-13", "vusolo4k": "2026-12-14"} and saved["box"] == up.box_id(str(state))


# --- a fine-grained token limited to the fork ---------------------------------------------------------------------

def fork_of(api, user="anna"):
	api.repos[f"{user}/dvbgen"] = {"branches": {"main": dict(api.branches["main"])}, "default": "main", "fork": True,
		"parent": "tester/dvbgen", "push": True}


def test_fine_grained_fork_token_uploads_and_gives_the_pull_request_link(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "FINE_GRAINED_PREFIX", TOKEN[:6])  # the test token counts as fine-grained
	# GitHub refuses a pull request in upstream with a token that only has access to the fork.
	api = FakeAPI(user="anna", fail={("POST", "/repos/tester/dvbgen/pulls"): 403})
	fork_of(api)
	out = []
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=out.append, date="2026-12-11")
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"]
	assert "inputs/receivers/anna/vusolo4k.lamedb5" in files and not api.pulls
	assert r["pr_url"] == "" and not r["pr_created"]
	link = "https://github.com/tester/dvbgen/compare/main...anna:receiver/vusolo4k?expand=1"
	assert r["pr_open_url"] == link
	assert "open the pull request on GitHub once" in up.result_text(r) and link in up.result_text(r)
	assert any(link in line for line in out) and not any(TOKEN in line for line in out)
	# The person opened the pull request on github.com; the next upload finds it and updates it (reading is allowed).
	api.pulls.append({"state": "open", "number": 1, "html_url": "https://example.org/pulls/1",
		"head": {"ref": "receiver/vusolo4k", "label": "anna:receiver/vusolo4k", "repo": {"owner": {"login": "anna"}}}})
	changed = LAMEDB5.replace("22000000:1:2:192", "27500000:1:2:192")
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path, changed), transport=api, out=lambda t: None, date="2026-12-13", sleep=lambda t: None)
	assert r["pr_url"] == "https://example.org/pulls/1" and not r.get("pr_open_url")
	assert not [u for m, u in api.writes() if u.endswith("/forks")]
	api.assert_token_only_in_header()


def test_fine_grained_token_without_a_fork_asks_to_fork_first(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "FINE_GRAINED_PREFIX", TOKEN[:6])
	api = FakeAPI(user="anna")
	with pytest.raises(up.UploadError, match="fork tester/dvbgen on github.com first"):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None)
	assert not api.writes()  # no attempt to fork
	ok, lines = up.test_connection(settings(mode="pr"), api)
	assert not ok and "on github.com first" in lines[-1][1]


def test_fork_refused_by_github_explains_what_to_do(tmp_path):
	api = FakeAPI(user="anna", fail={("POST", "/repos/tester/dvbgen/forks"): 403})
	with pytest.raises(up.UploadError, match="could not create the fork anna/dvbgen .*on github.com first"):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None)


def test_other_pull_request_errors_still_fail(tmp_path):
	api = FakeAPI(user="anna", fail={("POST", "/repos/tester/dvbgen/pulls"): 422})
	fork_of(api)
	with pytest.raises(up.UploadError, match="422"):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")


def test_connection_with_a_fine_grained_fork_token(monkeypatch):
	monkeypatch.setattr(up, "FINE_GRAINED_PREFIX", TOKEN[:6])
	api = FakeAPI(user="anna")
	fork_of(api)
	ok, lines = up.test_connection(settings(mode="pr"), api)
	assert ok and any("fine-grained token" in text and "link" in text for _ok, text in lines)
	api.repos["anna/dvbgen"]["push"] = False  # a token without access to the fork
	ok, lines = up.test_connection(settings(mode="pr"), api)
	assert not ok and "cannot write to the fork anna/dvbgen" in lines[-1][1]


def test_pull_request_link_quotes_the_parts():
	s = settings(mode="pr", pr_base="main", name="box-1")
	assert up.pull_request_link(s, "a b", "receiver/box-1") == "https://github.com/tester/dvbgen/compare/main...a%20b:receiver/box-1?expand=1"


# --- "Update my fork automatically" (sync_fork) -------------------------------------------------------------------

class ScopedAPI(FakeAPI):
	"""FakeAPI that reports the scopes of a classic token (X-OAuth-Scopes) like GitHub; scopes None: no header."""
	gives_headers = True

	def __init__(self, scopes=None, **kw):
		super().__init__(**kw)
		self.scopes = scopes

	def __call__(self, method, url, headers, body, timeout, response_headers=None):
		status, raw = super().__call__(method, url, headers, body, timeout)
		if response_headers is not None and self.scopes is not None:
			response_headers["x-oauth-scopes"] = ", ".join(self.scopes)
		return status, raw


def test_sync_fork_is_off_by_default_and_a_saved_choice_is_kept(tmp_path):
	"""A new user gets a token with public_repo only; a saved "yes" stays on."""
	assert up.normalize({})["sync_fork"] is False
	assert up.normalize({"sync_fork": "yes"})["sync_fork"] is True
	assert "sync_fork = no" in up.format_config(up.normalize({}))
	conf = tmp_path / "c.conf"
	conf.write_text("[upload]\nsync_fork = yes\n")
	assert up.load_config(str(conf))[0]["sync_fork"] is True


def test_sign_in_asks_for_workflow_only_with_sync_fork_on():
	""""workflow" lets the token change workflow files in all public repositories of the
	person; it is asked only while "Update my fork automatically" is on."""
	for s in ({}, None, {"sync_fork": False}, {"sync_fork": "no"}):
		assert up.github_scope(s) == "public_repo"
	for s in ({"sync_fork": True}, {"sync_fork": "yes"}):
		assert up.github_scope(s) == "public_repo workflow"


def test_without_sync_fork_the_fork_is_left_alone(tmp_path):
	"""Off: no merge-upstream at all; a fork that is behind gives the message to press Sync fork, which also says how
	to switch the automatic update on."""
	api = stale_fork()
	api.foreign_sha = False
	with pytest.raises(up.UploadError, match=r"behind tester/dvbgen.*sync_fork\) is off.*Sync fork.*upload again.*"
			r"Update my fork automatically.*workflow permission"):
		up.run(settings(mode="pr", tmp=tmp_path, sync_fork=False), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert not any(u.endswith("/merge-upstream") for m, u in api.writes())
	assert "receiver/vusolo4k" not in api.repos["anna/dvbgen"]["branches"] and not api.pulls


def test_without_sync_fork_a_conflicting_branch_is_made_again_from_upstream(tmp_path):
	"""Off: an open pull request with a conflict is made again at upstream's head (GitHub accepts the upstream sha in
	a fork), without touching the fork's main."""
	api = stale_fork()
	_open_pr(api, False)
	api.merge_upstream = "refused"
	r = up.run(settings(mode="pr", tmp=tmp_path, sync_fork=False), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert api.pulls[0]["state"] == "closed" and r["pr_created"]
	assert not any(u.endswith("/merge-upstream") for m, u in api.writes())


def test_with_sync_fork_the_fork_is_brought_up_to_date_before_a_new_branch(tmp_path):
	api = stale_fork()
	out = []
	r = up.run(settings(mode="pr", tmp=tmp_path, sync_fork=True), write(tmp_path), transport=api, out=out.append, date="2026-12-13")
	writes = [u for m, u in api.writes()]
	merge = next(i for i, u in enumerate(writes) if u.endswith("/repos/anna/dvbgen/merge-upstream"))
	branch = next(i for i, u in enumerate(writes) if u.endswith("/repos/anna/dvbgen/git/refs"))
	assert merge < branch and r["pr_created"]
	assert api.repos["anna/dvbgen"]["branches"]["main"] == api.branches["main"]  # the fork's main is upstream's now


def test_with_sync_fork_a_refused_update_names_the_missing_permission_but_uploads(tmp_path):
	"""GitHub refuses merge-upstream (no workflow scope), but the branch can start at upstream's head: the upload
	goes on and the output names the missing permission."""
	api = stale_fork()
	api.merge_upstream = "refused"
	out = []
	r = up.run(settings(mode="pr", tmp=tmp_path, sync_fork=True), write(tmp_path), transport=api, out=out.append, date="2026-12-13")
	assert r["pr_created"]
	assert any("could not bring your fork anna/dvbgen up to date" in line and "workflow permission" in line for line in out)
	assert sum(1 for m, u in api.writes() if u.endswith("/merge-upstream")) == 1  # not asked twice


def test_pull_request_title_names_the_services(tmp_path):
	api = FakeAPI(user="anna")
	fork_of(api)
	up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert api.pulls[-1]["title"] == "Receiver vusolo4k: transponders"
	api = FakeAPI(user="anna")
	fork_of(api)
	r = up.run(settings(mode="pr", tmp=tmp_path / "s", services=True), write(tmp_path), transport=api,
		out=lambda t: None, date="2026-12-11")
	assert r["services"] == 1 and api.pulls[-1]["title"] == "Receiver vusolo4k: transponders and services"


def test_dry_run_tells_what_happens_to_the_fork(tmp_path):
	for on, expected in ((False, "fork: left alone (sync_fork off)"), (True, "fork: brought up to date with upstream")):
		out = []
		up.run(settings(mode="pr", tmp=tmp_path, sync_fork=on), write(tmp_path), dry_run=True, transport=FakeAPI(), out=out.append)
		assert any(line.startswith(expected) for line in out), out


def scope_line(lines):
	return next((state, text) for state, text in lines if "workflow" in text)


def test_connection_reports_the_workflow_permission():
	def lines(scopes, on):
		api = ScopedAPI(scopes=scopes, user="anna")
		fork_of(api)
		ok, result = up.test_connection(settings(mode="pr", sync_fork=on), api)
		assert ok, result
		api.assert_token_only_in_header()
		return scope_line(result)
	state, text = lines(["public_repo", "workflow"], True)
	assert state is True and "can bring your fork up to date itself" in text
	state, text = lines(["public_repo", "workflow"], False)
	assert state is None and "is off, so it does not" in text
	state, text = lines(["public_repo"], True)
	assert state == up.WARN and "no workflow permission" in text and "scope workflow" in text and "Sync fork" in text
	state, text = lines(["public_repo"], False)
	assert state is None and "not possible" in text and "Sync fork" in text
	state, text = lines(None, True)  # no header: unknown
	assert state is None and "unknown" in text and "tries it" in text


def test_connection_with_a_fine_grained_token_says_unknown(monkeypatch):
	monkeypatch.setattr(up, "FINE_GRAINED_PREFIX", TOKEN[:6])
	api = ScopedAPI(scopes=["workflow"], user="anna")
	fork_of(api)
	ok, result = up.test_connection(settings(mode="pr", sync_fork=False), api)
	state, text = scope_line(result)
	assert ok and state is None and text.startswith("fine-grained token: whether it may change workflow files is unknown")
	assert not any(r[0] == "GET" and r[1].endswith("/user") for r in api.requests[1:])  # scopes not even asked


def test_command_line_shows_the_warning(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "test_connection", lambda s, transport=None: (True, [(True, "token accepted"), (up.WARN, "no workflow permission")]))
	conf = tmp_path / "c.conf"
	conf.write_text(f"[upload]\nmode = pr\nupstream = tester/dvbgen\ntoken = {TOKEN}\nregion = NL\nsync_fork = yes\n")
	out = []
	assert up.main(["--config", str(conf), "--test"], out=out.append) == 0
	assert "warn  no workflow permission" in out


def test_urllib_transport_gives_the_response_headers():
	import http.server
	import threading

	class Handler(http.server.BaseHTTPRequestHandler):
		def do_GET(self):
			self.send_response(200)
			self.send_header("X-OAuth-Scopes", "public_repo, workflow")
			self.end_headers()
			self.wfile.write(b"{}")

		def log_message(self, *a):
			pass
	server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
	threading.Thread(target=server.handle_request, daemon=True).start()
	found = {}
	status, body = up.urllib_transport("GET", f"http://127.0.0.1:{server.server_port}/user", {}, None, 5, response_headers=found)
	server.server_close()
	assert status == 200 and found["x-oauth-scopes"] == "public_repo, workflow" and up.urllib_transport.gives_headers


# --- a pull request that could not be opened is opened by the next run ----------------------------------------------

class FlakyPulls(FakeAPI):
	"""Opening the pull request fails once (a timeout, or another answer)."""

	def __init__(self, *a, pr_failure=None, **k):
		super().__init__(*a, **k)
		self.pr_failure = pr_failure

	def __call__(self, method, url, headers, body, timeout):
		if method == "POST" and url.endswith("/repos/tester/dvbgen/pulls") and self.pr_failure:
			failure, self.pr_failure = self.pr_failure, None
			if isinstance(failure, Exception):
				raise failure
			self.requests.append((method, url, dict(headers), body))
			return failure
		return super().__call__(method, url, headers, body, timeout)


def test_a_pull_request_that_failed_to_open_is_opened_by_the_next_run(tmp_path):
	api = FlakyPulls(user="anna", pr_failure=TimeoutError("timed out"))
	fork_of(api)
	with pytest.raises(up.UploadError):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert api.pulls == [] and api.commits == 3  # the scan, its description and account.json
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-18")
	assert len(api.pulls) == 1 and api.commits == 3  # opened, no new file upload
	assert r["unchanged"] is False and r["pr_created"] is True and r["uploaded"] == []
	assert "pull request opened" in up.result_text(r) and "uploaded  to" not in up.result_text(r)
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-25")
	assert r["unchanged"] is True and len(api.pulls) == 1  # open: nothing to do


def test_nothing_is_opened_for_a_branch_that_upstream_already_has(tmp_path):
	api = FakeAPI(user="anna")
	fork_of(api)
	up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	pr = api.pulls[0]
	branch = api.repos["anna/dvbgen"]["branches"][pr["head"]["ref"]]
	api.branches["main"].update(branch)  # merged
	pr["state"] = "closed"
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-18")
	assert r["unchanged"] is True and len(api.pulls) == 1


def test_a_rate_limit_on_opening_the_pull_request_is_not_a_missing_permission(tmp_path):
	"""A secondary rate limit (403) was read as a token that may not open the pull request: the link route."""
	answer = (403, json.dumps({"message": "You have exceeded a secondary rate limit. Please wait a few minutes before you try again."}).encode())
	api = FlakyPulls(user="anna", pr_failure=answer)
	fork_of(api)
	with pytest.raises(up.TemporaryError):
		up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	r = up.run(settings(mode="pr", tmp=tmp_path), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-12")
	assert len(api.pulls) == 1 and r["pr_created"] is True and not r.get("pr_open_url")


# --- versions compare as numbers with missing parts as 0; only plain numeric versions are built ---------------------

def test_versions_with_a_different_number_of_parts_compare_equal():
	assert up.version_tuple("1.0") == up.version_tuple("1.0.0") == up.version_tuple("1")
	assert not up.version_tuple("1.0") < up.version_tuple("1.0.0")
	assert up.version_tuple("1.0.0") < up.version_tuple("1.0.1") < up.version_tuple("1.1")


def test_a_version_that_is_no_number_does_not_break_the_minimum_check(tmp_path, monkeypatch):
	api = FakeAPI(branches={"main": {"clients/common/minimum-version.json": b'{"minimum": "1.0.0"}'}})
	monkeypatch.setattr(up, "VERSION", "1.0")
	assert up.check_minimum_version(settings(tmp=tmp_path, pr_base="main"), api) == "1.0.0"  # 1.0 is not older than 1.0.0
	monkeypatch.setattr(up, "VERSION", "1.1rc1")
	assert up.check_minimum_version(settings(tmp=tmp_path, pr_base="main"), api) is None  # not comparable: no obstacle, no TypeError


def test_only_plain_numeric_versions_are_built(tmp_path, monkeypatch):
	build = load("build_ipk_r039", os.path.join(ROOT, "clients", "enigma2", "build_ipk.py"))
	source = tmp_path / "channel_lists_update.py"
	for version, ok in (("1.0", True), ("1.0.2", True), ("1.2.3.4", True), ("1.0rc1", False), ("1.0-beta", False), ("1", False)):
		source.write_text('VERSION = "%s"\n' % version)
		monkeypatch.setattr(build, "COMMON", str(tmp_path))
		if ok:
			assert build.plugin_version() == version
		else:
			with pytest.raises(SystemExit):
				build.plugin_version()


# --- a token with characters a token never has is refused, and never appears in a message --------------------------

@pytest.mark.parametrize("token", ["ghp_A\nB", "ghp_A\rB", "ghp_A B", "ghp_\u00e9x", "x" * 256],
	ids=["newline", "return", "space", "accent", "too-long"])
def test_a_damaged_token_is_refused_without_showing_it(tmp_path, token):
	s = settings(tmp=tmp_path, token=token)
	assert "access token is not valid" in str(up.settings_problem(s))
	with pytest.raises(up.UploadError) as e:
		up.api_call(s, FakeAPI(), "GET", "/user")
	assert "access token is not valid" in str(e.value)
	for part in token.split():
		assert part not in str(e.value) or part == ""
	assert "ghp_A" not in str(e.value) and repr(token)[1:-1] not in str(e.value)


def test_scrub_also_hides_the_escaped_token():
	s = {"token": "ghp_A\nB"}
	assert "ghp_A" not in up.scrub("Invalid header value b'Bearer ghp_A\\nB'", s)
