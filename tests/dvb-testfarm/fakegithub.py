"""GitHub as the plugin sees it, inside the container of one test. Standard library only.

	fakegithub.py FOLDER     (needs FOLDER/server.pem; the lists are in FOLDER/results/...)

It answers for raw.githubusercontent.com, api.github.com and github.com on 127.0.0.1:443, with a certificate of the test
itself. FOLDER/control.json says what goes wrong; it is read again for every request. FOLDER/requests.jsonl gets a line per
request. Nothing here reaches the internet, and the only token is the one this file makes up.
"""
import base64
import hashlib
import http.server
import json
import os
import re
import socket
import ssl
import sys
import threading
import time
import urllib.parse

FOLDER = sys.argv[1] if len(sys.argv) > 1 else "."
TOKEN = "gho_" + "madeUpByTheTestFarm" * 2  # given out by this server only; it opens nothing
LOGIN = "example-user"
UPSTREAM = "kevinrossnl/dvb-tuning"
lock = threading.Lock()
used = {}  # how often a fault was used


class Repositories:
	"""What the plugin does with the repository of the project and with a fork of it: branches, files and pull requests.
	Kept in FOLDER/repositories.json, so a test can look at it: {"repos": {name: {"parent", "branches": {branch: {path:
	base64}}}}, "pulls": [...], "commits": [...]}."""

	def __init__(self):
		self.path = os.path.join(FOLDER, "repositories.json")

	def __enter__(self):
		lock.acquire()
		try:
			with open(self.path, encoding="utf-8") as f:
				self.data = json.load(f)
		except (OSError, ValueError):
			self.data = {"repos": {UPSTREAM: {"parent": None, "branches": {"main": {}}}}, "pulls": [], "commits": []}
		return self

	def __exit__(self, *exc):
		with open(self.path + ".new", "w", encoding="utf-8") as f:
			json.dump(self.data, f)
		os.replace(self.path + ".new", self.path)
		lock.release()

	@staticmethod
	def sha(content):
		data = base64.b64decode(content)
		return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

	def answer(self, method, name, rest, query, data):
		"""-> (status, body) for /repos/<name><rest>."""
		missing = (404, {"message": "Not Found"})
		repos, pulls = self.data["repos"], self.data["pulls"]
		repo = repos.get(name)
		if repo is None:
			return missing
		branches = repo["branches"]
		if rest == "" and method == "GET":
			return 200, dict({"full_name": name, "private": False, "default_branch": "main", "fork": bool(repo["parent"]),
				"permissions": {"push": bool(repo["parent"])}}, **({"parent": {"full_name": repo["parent"]}} if repo["parent"] else {}))
		if rest == "/forks" and method == "POST":
			fork = LOGIN + "/" + name.split("/")[1]
			repos.setdefault(fork, {"parent": name, "branches": {"main": dict(branches["main"])}})
			return 202, {"full_name": fork}
		if rest.startswith("/branches/"):
			return (200, {"name": rest[10:]}) if rest[10:] in branches else missing
		if rest.startswith("/git/ref/heads/"):
			return (200, {"object": {"sha": "%s:%s" % (name, rest[15:])}}) if rest[15:] in branches else missing
		if rest == "/git/refs" and method == "POST":
			source, _, branch = data["sha"].rpartition(":")
			branches[data["ref"][len("refs/heads/"):]] = dict(repos[source]["branches"][branch])
			return 201, {}
		if rest.startswith("/git/refs/heads/") and method == "DELETE":
			return (204, None) if branches.pop(rest[16:], None) is not None else (422, {"message": "Reference does not exist"})
		if rest == "/merge-upstream" and method == "POST":
			branches[data["branch"]] = dict(repos[repo["parent"]]["branches"]["main"])
			return 200, {"merge_type": "fast-forward"}
		if rest.startswith("/contents/"):
			path = rest[10:]
			files = branches.get(data["branch"] if method == "PUT" else query.get("ref", "main"))
			if files is None:
				return missing
			if method == "PUT":
				old = files.get(path)
				if repo["parent"] is None:
					return 403, {"message": "Resource not accessible"}
				if data.get("sha") != (self.sha(old) if old is not None else None):
					return 409, {"message": "does not match"}
				files[path] = data["content"]
				self.data["commits"].append({"repo": name, "branch": data["branch"], "path": path, "message": data["message"], "author": data.get("author")})
				return 200 if old is not None else 201, {"commit": {"html_url": "https://github.com/%s/commit/%d" % (name, len(self.data["commits"]))}}
			if path in files:
				return 200, {"type": "file", "path": path, "sha": self.sha(files[path]), "content": files[path], "encoding": "base64"}
			found = [{"type": "file", "path": p, "sha": self.sha(c)} for p, c in files.items() if p.rpartition("/")[0] == path]
			return (200, found) if found else missing
		if rest == "/pulls" and method == "GET":
			return 200, [p for p in pulls if p["state"] == "open"] if query.get("page", "1") == "1" else []
		if rest == "/pulls" and method == "POST":
			owner, _, branch = data["head"].partition(":")
			pulls.append({"number": len(pulls) + 1, "state": "open", "html_url": "https://github.com/%s/pull/%d" % (name, len(pulls) + 1), "title": data["title"],
				"body": data["body"], "base": data["base"], "mergeable": True, "head": {"ref": branch, "label": data["head"], "repo": {"owner": {"login": owner}}}})
			return 201, pulls[-1]
		if rest.startswith("/pulls/"):
			return next(((200, p) for p in pulls if str(p["number"]) == rest[7:]), missing)
		return missing


def control():
	try:
		with open(os.path.join(FOLDER, "control.json"), encoding="utf-8") as f:
			return json.load(f)
	except (OSError, ValueError):
		return {}


class Handler(http.server.BaseHTTPRequestHandler):
	protocol_version = "HTTP/1.1"

	def log_message(self, *args):
		pass

	def answer(self, status, body=b"", headers=None):
		if isinstance(body, (dict, list)):
			body = json.dumps(body).encode()
		self.send_response(status)
		for name, value in dict({"Content-Length": str(len(body))}, **(headers or {})).items():
			self.send_header(name, value)
		self.end_headers()
		self.wfile.write(body)

	def fault(self, path, c):
		"""The first fault that fits: {"match": regex, "do": ..., "times": how often (default always)}."""
		for number, each in enumerate(c.get("faults") or []):
			if not re.search(each["match"], path):
				continue
			with lock:
				key = "%s:%d" % (c.get("id"), number)
				if each.get("times") and used.get(key, 0) >= each["times"]:
					continue
				used[key] = used.get(key, 0) + 1
			return each
		return None

	def handle_any(self):
		host = (self.headers.get("Host") or "").split(":")[0]
		length = int(self.headers.get("Content-Length") or 0)
		body = self.rfile.read(length) if length else b""
		path = urllib.parse.unquote(self.path)
		with lock, open(os.path.join(FOLDER, "requests.jsonl"), "a", encoding="utf-8") as f:
			f.write(json.dumps({"method": self.command, "host": host, "path": path, "token": bool(self.headers.get("Authorization"))}) + "\n")
		c = control()
		fault = self.fault(host + path, c) or {}
		do = fault.get("do")
		if do == "status":
			return self.answer(fault["status"], fault.get("body", "").encode(), fault.get("headers"))
		if do == "silent":
			time.sleep(3600)
			return None
		if do == "slow":  # the right answer, but late
			time.sleep(fault["seconds"])
		if host == "raw.githubusercontent.com":
			return self.raw(path, c, fault)
		if host == "api.github.com":
			return self.api(path, c, body)
		if host == "github.com":
			return self.site(path, c, body)
		return self.answer(404)

	do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = handle_any

	def raw(self, path, c, fault):
		m = re.fullmatch(r"/([^/]+/[^/]+)/(?:refs/heads/)?([^/]+)/(.+)", path)
		if not m or c.get("private"):
			return self.answer(404, b"404: Not Found")
		file = os.path.realpath(os.path.join(FOLDER, m[2], m[3]))
		if not file.startswith(os.path.realpath(FOLDER) + os.sep) or not os.path.isfile(file):
			return self.answer(404, b"404: Not Found")
		with open(file, "rb") as f:
			data = f.read()
		if fault.get("do") in ("cut", "stall"):  # half of the file, then the line goes, or nothing comes any more
			self.send_response(200)
			self.send_header("Content-Length", str(len(data)))
			self.end_headers()
			self.wfile.write(data[:len(data) // 2])
			self.wfile.flush()
			if fault["do"] == "stall":
				time.sleep(3600)
			self.close_connection = True
			self.connection.shutdown(socket.SHUT_RDWR)
			return None
		return self.answer(200, data)

	def api(self, path, c, body):
		token = self.headers.get("Authorization") == "Bearer " + TOKEN
		if self.headers.get("Authorization") and not token:
			return self.answer(401, {"message": "Bad credentials"})
		if path == "/user":
			return self.answer(200, {"login": LOGIN, "id": 1001}, {"X-OAuth-Scopes": "public_repo"}) if token else self.answer(401, {"message": "Requires authentication"})
		path, _, query = path.partition("?")
		m = re.fullmatch(r"/repos/([^/]+/[^/]+)(.*)", path)
		if not m or c.get("private"):
			return self.answer(404, {"message": "Not Found"})
		if self.command != "GET" and not token:
			return self.answer(401, {"message": "Requires authentication"})
		with Repositories() as repositories:
			status, found = repositories.answer(self.command, m[1], m[2], dict(urllib.parse.parse_qsl(query)), json.loads(body) if body else {})
		return self.answer(status, b"" if found is None else found)

	def site(self, path, c, body):
		if path == "/login/device/code":
			return self.answer(200, {"device_code": "example-device", "user_code": "ABCD-1234", "interval": 1, "expires_in": 900,
				"verification_uri": "https://github.com/login/device"})
		if path == "/login/oauth/access_token":
			state = c.get("signin", "waiting")
			if state == "accepted":
				return self.answer(200, {"access_token": TOKEN, "token_type": "bearer", "scope": "public_repo"})
			return self.answer(200, {"error": "access_denied" if state == "denied" else "authorization_pending"})
		return self.answer(404)


class Server(http.server.ThreadingHTTPServer):
	daemon_threads = True

	def handle_error(self, request, client_address):
		pass  # a client that went away: that is what some tests are about


def main():
	context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
	context.minimum_version = ssl.TLSVersion.TLSv1_2
	context.load_cert_chain(os.path.join(FOLDER, "server.pem"))
	server = Server(("127.0.0.1", 443), Handler)
	server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
	server.serve_forever()


if __name__ == "__main__":
	main()
