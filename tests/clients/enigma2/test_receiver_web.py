"""The settings page of the plugin (clients/enigma2/plugin/ChannelListsUpdate/webconfig.py), its QR code and the GitHub
sign-in (OAuth device flow) of clients/common/channel_lists_update.py. No enigma2, twisted or network needed."""
import importlib
import json
import os
import re
import struct
import types
import sys
import urllib.parse
import zlib

import pytest

from test_receiver import FakeAPI, PLUGIN, RECEIVER, TOKEN, load

sys.path[:0] = [PLUGIN, RECEIVER]
up = load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))
wc = load("webconfig", os.path.join(PLUGIN, "webconfig.py"))
qi = load("qrimage", os.path.join(PLUGIN, "qrimage.py"))
wc.uploader = up  # the same module object as up, so up.GITHUB_CLIENT_ID etc. apply

SATS = [(192, "Astra 1 (19.2E)"), (235, "Astra 3 (23.5E)"), (3300, "Hispasat (30.0W)")]
CONF_TEXT = """[upload]
mode = pr
upstream = tester/dvbgen
fork_owner = anna
name = vusolo4k
region = NL
dish = 80cm
token_file = {token}

[scan]
positions = 192
schedule = off
source = scan
lock_timeout = 7

[plugin]
contribute = yes
"""


class Clock:
	def __init__(self, t=1000.0):
		self.t = t

	def __call__(self):
		return self.t


@pytest.fixture
def box(tmp_path):
	token = tmp_path / "channellistsupdate.token"
	token.write_text(TOKEN)  # without a newline at the end, as "echo -n" writes it
	os.chmod(token, 0o600)
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text(CONF_TEXT.format(token=token))
	os.chmod(conf, 0o600)
	keys = wc.Keys(clock=Clock())
	web = wc.WebConfig(str(conf), keys, satellites=lambda: SATS, transport=FakeAPI(user="anna"))
	return {"conf": conf, "token": token, "keys": keys, "web": web, "key": keys.issue()}


def body(answer):
	status, headers, data = answer
	return status, dict(headers), data.decode("utf-8")


HOST = "10.20.30.2"


class Browser:
	"""Keeps the session cookie of the page and reads the form token from it, like a browser on the network."""

	def __init__(self, web, follow=True):
		self.web = web
		self.cookie = ""
		self.follow = follow

	def request(self, method, args, origin="http://" + HOST, csrf=True, headers=None):
		h = {"Host": HOST}
		if origin:
			h["Origin"] = origin
		if self.cookie:
			h["Cookie"] = self.cookie
		h.update(headers or {})
		answer = self.web.handle(method, args, h)
		if not isinstance(answer, wc.Work):
			for name, value in answer[1]:
				if name == "Set-Cookie":
					self.cookie = value.split(";")[0]
			location = dict(answer[1]).get("Location")
			if answer[0] == 303 and location and self.follow:  # the first GET with a key: the browser follows the redirect
				query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
				return self.request("GET", query, origin, csrf, headers)
		return answer

	def token(self, args=None):
		text = body(self.request("GET", dict(args or {})))[2]
		return re.search(r'name="csrf" value="([^"]+)"', text).group(1)

	def post(self, args, origin="http://" + HOST):
		args = dict(args)
		if "csrf" not in args:
			args["csrf"] = [self.token({"key": args["key"]} if "key" in args else {})]
		return self.request("POST", args, origin)


def browser(box):
	if "browser" not in box:
		box["browser"] = Browser(box["web"])
	return box["browser"]


def post(box, **fields):
	"""A form post from the page, with the current key of the QR code (mode "key": applied at once). A Save revokes the
	key; like a person scanning the QR code again, the next post gets a new one (tests of the revocation pass the key
	themselves, key=None posts without a key)."""
	if "key" not in fields and box["keys"].key is None:
		box["key"] = box["keys"].issue()
	args = {k: (v if isinstance(v, list) else [v]) for k, v in fields.items() if v is not None}
	if "key" not in fields:
		args["key"] = [box["key"]]
	return browser(box).post(args)


def get(box):
	if box["keys"].key is None:
		box["key"] = box["keys"].issue()
	return browser(box).request("GET", {"key": [box["key"]]})


def full_form(box, **change):
	"""Every field of the page, as a browser sends it (the token field empty)."""
	s, sections = wc.load_settings(str(box["conf"]))
	form = {k: s[k] for k, _, _ in wc.FIELDS}
	form.update(token="", schedule="off", weekday="6", time="03:30", source="scan", upload="yes", positions=["192"], action="save",
		contribute="yes", sat_schedule="off", sat_weekday="6", sat_time="04:15")
	form.update(change)
	return form


# --- QR code ------------------------------------------------------------------------------------------------------

def png_pixels(data):
	"""Minimal reader for the greyscale PNGs of qrimage (filter 0 only). -> (width, rows of bytes)"""
	assert data[:8] == b"\x89PNG\r\n\x1a\n"
	pos, idat, width = 8, b"", 0
	while pos < len(data):
		length, kind = struct.unpack(">I4s", data[pos:pos + 8])
		chunk = data[pos + 8:pos + 8 + length]
		assert struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])[0] == zlib.crc32(kind + chunk) & 0xffffffff
		if kind == b"IHDR":
			width, height, depth, colour = struct.unpack(">IIBB", chunk[:10])
			assert width == height and depth == 8 and colour == 0
		elif kind == b"IDAT":
			idat += chunk
		pos += 12 + length
	raw = zlib.decompress(idat)
	rows = [raw[i * (width + 1):(i + 1) * (width + 1)] for i in range(width)]
	assert all(r[0] == 0 for r in rows)
	return width, [r[1:] for r in rows]


def extra(name):
	"""A module of requirements-tests-extra.txt: without it the test is skipped, except in the CI job that installs them
	(NEEDS_EXTRA_MODULES=1): there it fails, so these tests are never skipped everywhere without anyone seeing it."""
	if os.environ.get("NEEDS_EXTRA_MODULES") == "1":
		return importlib.import_module(name)
	return pytest.importorskip(name)


def test_a_missing_extra_module_fails_where_ci_installs_it(monkeypatch):
	monkeypatch.setenv("NEEDS_EXTRA_MODULES", "1")
	with pytest.raises(ImportError):
		extra("no_such_module_here")
	monkeypatch.delenv("NEEDS_EXTRA_MODULES")
	with pytest.raises(pytest.skip.Exception):
		extra("no_such_module_here")


def test_qr_png_structure():
	data = qi.png("http://10.20.30.2/channellistsupdate?key=abc", size=380)
	width, rows = png_pixels(data)
	modules = len(qi.matrix("http://10.20.30.2/channellistsupdate?key=abc")) + 8
	assert width <= 380 and width % modules == 0 and width // modules >= 2
	assert set(rows[0]) == {255}  # quiet zone
	assert rows[width // modules * 4][width // modules * 4] == 0  # top left finder pattern


@pytest.mark.parametrize("text", ["http://10.20.30.23/channellistsupdate?key=" + "A1b2-C3d4_E5f6G7h8I9j0", "http://10.20.30.5:8080/channellistsupdate?key=x",
	"https://github.com/login/device"])
def test_qr_png_is_readable(tmp_path, text):
	cv2, np = extra("cv2"), extra("numpy")
	image = cv2.imdecode(np.frombuffer(qi.png(text, size=380), np.uint8), cv2.IMREAD_GRAYSCALE)
	decoded, points, _ = cv2.QRCodeDetector().detectAndDecode(image)
	assert decoded == text
	path = qi.write_png(str(tmp_path / "qr.png"), text, size=200)
	assert open(path, "rb").read() == qi.png(text, size=200)


def test_page_url():
	assert wc.page_url("10.20.30.2", 80, "k") == "http://10.20.30.2/channellistsupdate?key=k"
	assert wc.page_url("10.20.30.2", "8080", "k") == "http://10.20.30.2:8080/channellistsupdate?key=k"
	assert wc.page_url("fd00::1", None, "k") == "http://[fd00::1]/channellistsupdate?key=k"


# --- the key ------------------------------------------------------------------------------------------------------

def test_keys():
	clock = Clock()
	keys = wc.Keys(ttl=600, clock=clock)
	assert not keys.valid(None) and not keys.valid("")
	key = keys.issue()
	assert len(key) >= 20 and keys.valid(key) and not keys.valid(key + "x") and not keys.valid("")
	assert keys.remaining() == 600
	clock.t += 599
	assert keys.valid(key)
	clock.t += 1
	assert not keys.valid(key) and keys.remaining() == 0
	key = keys.issue()
	other = keys.issue()
	assert other != key and not keys.valid(key) and keys.valid(other)
	keys.revoke()
	assert not keys.valid(other) and keys.remaining() == 0


# --- the page -----------------------------------------------------------------------------------------------------

def test_page_opens_without_a_key_and_changes_nothing_on_get(box):
	"""The page can always be opened (from a phone or a computer); GET never changes anything."""
	before = box["conf"].read_bytes()
	for args in ({}, {"key": ["wrong"]}, {"key": [""]}, {"name": ["vuduo2"], "action": ["save"]}):
		status, headers, text = body(box["web"].handle("GET", args, {"Host": HOST}))
		assert status == 200 and 'value="vusolo4k"' in text and TOKEN not in text
		assert "Mode: confirm on the TV" in text
	assert box["conf"].read_bytes() == before


def test_page_shows_settings_but_never_the_token(box):
	status, headers, text = body(get(box))
	assert status == 200
	assert headers["Cache-Control"] == "no-store" and headers["Referrer-Policy"] == "same-origin" and "frame-ancestors 'none'" in headers["Content-Security-Policy"]
	assert 'value="tester/dvbgen"' in text and 'value="vusolo4k"' in text and "Access token set" in text
	assert 'name="token"' not in text  # with a token: "Signed in as" and "Forget the token" instead of the field
	developers = text.index('<details class="developers">')
	assert text.index('name="name"') < text.index('<fieldset class="advanced">') < developers < text.index('name="upstream"')
	assert 'name="provider"' not in text and 'name="server"' not in text and "Forgejo" not in text
	assert TOKEN not in text
	assert 'value="192" checked' in text and 'value="235">' in text
	box["token"].write_text("")
	text = body(get(box))[2]
	assert wc.layout.LINK_MISSING in text and 'name="token"' in text and "Access token set" not in text


def test_page_shows_the_github_user_of_the_token(box):
	box["web"].login = lambda token: "anna" if token == TOKEN else ""
	text = body(get(box))[2]
	assert "Linked as anna via access token" in text and TOKEN not in text


def test_page_escapes_values(box):
	box["conf"].write_text(box["conf"].read_text().replace("upstream = tester/dvbgen", 'upstream = a"><script>x</script>/b'))
	text = body(get(box))[2]
	assert "<script>" not in text and "&lt;script&gt;" in text


def test_save_keeps_token_when_empty(box):
	token_before = box["token"].read_bytes()
	status, headers, text = body(post(box, **full_form(box, name="vuduo12")))
	assert status == 200 and "Saved." in text
	s, sections = up.load_config(str(box["conf"]))
	assert s["name"] == "vuduo12" and s["token"] == "" and s["upstream"] == "tester/dvbgen"
	assert box["token"].read_bytes() == token_before  # not rewritten (no newline added)
	assert os.stat(box["conf"]).st_mode & 0o777 == 0o600 and os.stat(box["token"]).st_mode & 0o777 == 0o600
	assert sections["scan"]["lock_timeout"] == "7"  # values the page does not show are kept
	# a new token replaces the old one, and is not shown afterwards
	status, headers, text = body(post(box, **full_form(box, token=" new-token-123 ")))
	assert status == 200 and box["token"].read_text() == "new-token-123\n" and "new-token-123" not in text


def test_save_scan_settings(box):
	form = full_form(box, schedule="weekly", weekday="2", time="4:05", source="full", positions=["235", "3300", "999", "x", "235"])
	del form["upload"]  # an unticked checkbox is not sent
	assert body(post(box, **form))[0] == 200
	_, sections = up.load_config(str(box["conf"]))
	assert sections["scan"]["positions"] == "235,3300" and sections["scan"]["schedule"] == "weekly"
	assert sections["scan"]["weekday"] == "2" and sections["scan"]["time"] == "04:05" and sections["scan"]["source"] == "full"
	assert sections["scan"]["upload"] == "no"
	form = full_form(box, positions=[])
	assert body(post(box, **form))[0] == 200
	assert up.load_config(str(box["conf"]))[1]["scan"]["positions"] == ""


def test_save_satellites_update_schedule(box):
	text = body(get(box))[2]
	assert '<fieldset class="lists"><legend>Update lists' in text and '<option value="off" selected>' in text
	assert body(post(box, **full_form(box, sat_schedule="weekly", sat_weekday="0", sat_time="5:10", whats_new="yes")))[0] == 200
	_, sections = up.load_config(str(box["conf"]))
	assert sections["satellites"]["schedule"] == "weekly" and sections["satellites"]["weekday"] == "0"
	assert sections["satellites"]["time"] == "05:10" and sections["satellites"]["source"] == "results:formats/enigma2/satellites.xml"
	assert sections["satellites"]["whats_new"] == "yes" and "satellites" not in sections["scan"]
	assert body(post(box, **full_form(box)))[0] == 200  # what's new unticked: not sent
	assert up.load_config(str(box["conf"]))[1]["satellites"]["whats_new"] == "no"
	for bad in ({"sat_schedule": "hourly"}, {"sat_time": "x"}, {"sat_source": "../x"}):
		assert body(post(box, **full_form(box, **bad)))[0] == 400


def test_save_report_problems(box):
	""""Report problems" (off by default) on the phone page, saved in [satellites] report_problems."""
	text = body(get(box))[2]
	assert 'name="report_problems" value="yes">' in text and "Report problems" in text
	assert body(post(box, **full_form(box, report_problems="yes")))[0] == 200
	assert up.load_config(str(box["conf"]))[1]["satellites"]["report_problems"] == "yes"
	assert 'name="report_problems" value="yes" checked>' in body(get(box))[2]
	assert body(post(box, **full_form(box)))[0] == 200  # unticked: not sent
	assert up.load_config(str(box["conf"]))[1]["satellites"]["report_problems"] == "no"


def test_page_has_the_groups_of_the_tv(box):
	text = body(get(box))[2]
	groups = ["Update lists", "Contribute scans", "Test and report a problem", "Advanced"]
	positions = [text.index("<legend>%s" % g) for g in groups]
	assert positions == sorted(positions)


def test_contributing_off_saves_without_upload_settings(box):
	form = full_form(box, region="", name="", schedule="weekly")
	del form["contribute"]  # unticked
	assert body(post(box, **form))[0] == 200
	_, sections = up.load_config(str(box["conf"]))
	assert sections["plugin"]["contribute"] == "no"
	assert sections["scan"]["schedule"] == "off" and sections["plugin"]["scan_schedule"] == "weekly"


def test_report_from_the_page(box):
	box["web"].report = lambda: ("## Self-test\nOK", "https://github.com/a/b/issues/new?body=x")
	answer = post(box, **full_form(box, action="report"))
	status, headers, text = body(answer.then(answer.fn()))
	assert status == 200 and '<textarea id="report" readonly' in text and "Open a GitHub issue with this report" in text
	assert "https://github.com/a/b/issues/new?body=x" in text and "Copy report" in text and "too long for the link" not in text
	nonce = re.search(r'<script nonce="([^"]+)">', text).group(1)
	assert "script-src 'nonce-%s'" % nonce in headers["Content-Security-Policy"]
	box["web"].report = lambda: ("## Self-test\nOK", "https://github.com/a/b/issues/new?body=x%0A%0A%28shortened%3A+copy")
	answer = post(box, **full_form(box, action="report"))
	assert "The report is too long for the link: copy it first" in body(answer.then(answer.fn()))[2]


def test_the_qr_code_of_report_opens_the_report_with_its_key(box):
	box["web"].report = lambda: ("## Self-test\nOK", "https://github.com/a/b/issues/new?body=x")
	answer = browser(box).request("GET", {"key": [box["keys"].issue()], "report": ["1"]})  # follows the redirect to ?report=1
	assert isinstance(answer, wc.Work)
	status, headers, text = body(answer.then(answer.fn()))
	assert "Open a GitHub issue with this report" in text and "Copy report" in text
	# without a valid key: the normal page, no report
	assert not isinstance(box["web"].handle("GET", {"key": ["wrong"], "report": ["1"]}), wc.Work)
	assert "script-src" not in body(box["web"].handle("GET", {}))[1]["Content-Security-Policy"]


@pytest.mark.parametrize("change,problem", [({"region": "<b>"}, "ISO 3166-1 country code, for example NL"), ({"region": "XX"}, "ISO 3166-1"),
	({"name": "VuSolo4K"}, "lower-case"), ({"region": "nl-be"}, "ISO 3166-1"), ({"upstream": "x"}, "owner/repo"),
	({"name": "box\n[upload]"}, "line breaks"), ({"token": "two words"}, "one line"), ({"schedule": "hourly"}, "schedule"),
	({"time": "25:00"}, "HH:MM"), ({"source": "x"}, "scan type"), ({"weekday": "7"}, "day")])
def test_save_validation(box, change, problem):
	before, token_before = box["conf"].read_bytes(), box["token"].read_bytes()
	status, headers, text = body(post(box, **full_form(box, **change)))
	assert status == 400 and "Not saved" in text and problem in text
	assert box["conf"].read_bytes() == before and box["token"].read_bytes() == token_before
	assert TOKEN not in text


def test_save_without_token_warns(box):
	box["token"].write_text("")
	status, headers, text = body(post(box, **full_form(box, name="vuduo2")))
	assert status == 200 and "access token is still missing" in text
	assert up.load_config(str(box["conf"]))[0]["name"] == "vuduo2"


def test_test_connection_from_the_page(box):
	answer = post(box, **full_form(box, action="test"))
	assert isinstance(answer, wc.Work)
	status, headers, text = body(answer.then(answer.fn()))
	assert status == 200 and "OK: token accepted (user anna" in text and TOKEN not in text
	# the test uses the values of the form without saving them
	before = box["conf"].read_bytes()
	answer = post(box, **full_form(box, action="test", upstream="tester/other", token=TOKEN))
	status, headers, text = body(answer.then(answer.fn()))
	assert "ERROR: not found (404)" in text and box["conf"].read_bytes() == before
	# another upstream without a new token: the saved token is not sent there
	answer = post(box, **full_form(box, action="test", upstream="tester/other"))
	status, headers, text = body(answer.then(answer.fn()))
	assert "access token" in text and box["conf"].read_bytes() == before
	assert body(post(box, **full_form(box, action="test", region="")))[2].count("Not tested") == 1


def test_unknown_method_and_action(box):
	assert body(box["web"].handle("PUT", {"key": [box["key"]]}))[0] == 405
	assert body(post(box, **full_form(box, action="drop")))[0] == 400


# --- GitHub device flow -------------------------------------------------------------------------------------------

class FakeGitHub:
	"""github.com/login/device/code, /login/oauth/access_token (answers taken from polls) and api.github.com/user."""

	def __init__(self, polls=("authorization_pending", "slow_down", "authorization_pending", None), code_error=None, interval=5):
		self.polls = list(polls)
		self.code_error = code_error
		self.interval = interval
		self.requests = []
		self.scope = "public_repo"  # the scopes the sign-in must ask for (workflow only with sync_fork on, see github_scope)

	def __call__(self, method, url, headers, body, timeout):
		self.requests.append((method, url, dict(headers), body))
		if url == "https://github.com/login/device/code":
			assert method == "POST" and headers["Accept"] == "application/json"
			form = dict(urllib.parse.parse_qsl(body.decode()))
			assert form == {"client_id": "Iv1.test", "scope": self.scope}
			if self.code_error:
				return 200, json.dumps({"error": self.code_error}).encode()
			return 200, json.dumps({"device_code": "DEV123", "user_code": "WDJB-MJHT", "verification_uri": "https://github.com/login/device",
				"expires_in": 900, "interval": self.interval}).encode()
		if url == "https://github.com/login/oauth/access_token":
			form = dict(urllib.parse.parse_qsl(body.decode()))
			assert form == {"client_id": "Iv1.test", "device_code": "DEV123", "grant_type": "urn:ietf:params:oauth:grant-type:device_code"}
			error = self.polls.pop(0)
			if error is None:
				return 200, json.dumps({"access_token": "gho_newtoken", "token_type": "bearer", "scope": "public_repo"}).encode()
			answer = {"error": error}
			if error == "slow_down":
				answer["interval"] = 10
			return 200, json.dumps(answer).encode()
		if url == "https://api.github.com/user":
			assert headers["Authorization"] == "Bearer gho_newtoken"
			return 200, json.dumps({"login": "octo-anna"}).encode()
		raise AssertionError(url)


class SleepClock:
	def __init__(self):
		self.t = 0.0
		self.sleeps = []

	def sleep(self, seconds):
		self.sleeps.append(seconds)
		self.t += seconds

	def clock(self):
		return self.t


def test_device_flow_intervals():
	gh, sc = FakeGitHub(), SleepClock()
	code = up.device_code("Iv1.test", gh)
	assert code["user_code"] == "WDJB-MJHT" and code["interval"] == 5
	assert up.poll_device_token("Iv1.test", code, gh, sc.sleep, sc.clock) == "gho_newtoken"
	assert sc.sleeps == [5, 5, 10, 10]  # slow_down: +5 s (GitHub's new interval) from then on
	assert up.github_user("gho_newtoken", gh) == "octo-anna"
	assert all("gho_newtoken" not in r[1] for r in gh.requests)


@pytest.mark.parametrize("polls,message", [(["authorization_pending", "expired_token"], "expired"), (["access_denied"], "denied"),
	(["device_flow_disabled"], "not enabled"), (["incorrect_device_code"], "incorrect_device_code")])
def test_device_flow_errors(polls, message):
	gh, sc = FakeGitHub(polls), SleepClock()
	with pytest.raises(up.UploadError, match=message):
		up.poll_device_token("Iv1.test", up.device_code("Iv1.test", gh), gh, sc.sleep, sc.clock)


def test_device_flow_deadline_and_cancel():
	gh, sc = FakeGitHub(["authorization_pending"] * 1000), SleepClock()
	code = dict(up.device_code("Iv1.test", gh), expires_in=60)
	with pytest.raises(up.UploadError, match="expired"):
		up.poll_device_token("Iv1.test", code, gh, sc.sleep, sc.clock)
	assert len(gh.requests) <= 13
	with pytest.raises(up.UploadError, match="cancelled"):
		up.poll_device_token("Iv1.test", code, gh, sc.sleep, sc.clock, cancelled=lambda: True)


def test_device_code_problems():
	with pytest.raises(up.UploadError, match="client_id"):
		up.device_code("", FakeGitHub())
	with pytest.raises(up.UploadError, match="Enable Device Flow"):
		up.device_code("Iv1.test", FakeGitHub(code_error="device_flow_disabled"))
	with pytest.raises(up.UploadError, match="HTTP 404"):
		up.device_code("Iv1.test", lambda *a: (404, b"Not Found"))
	with pytest.raises(up.UploadError, match="could not reach"):
		up.device_code("Iv1.test", lambda *a: (_ for _ in ()).throw(OSError("offline")))


def test_client_id_setting_and_default(monkeypatch):
	assert up.GITHUB_CLIENT_ID == "Ov23lifFxq1WLk6HaOpr"  # the registered OAuth App "Channel Lists Update"
	assert up.github_client_id(up.normalize({})) == "Ov23lifFxq1WLk6HaOpr"
	monkeypatch.setattr(up, "GITHUB_CLIENT_ID", "Iv1.default")
	assert up.github_client_id(up.normalize({})) == "Iv1.default"
	assert up.github_client_id(up.normalize({"github_client_id": " Iv1.own "})) == "Iv1.own"
	text = up.format_config(up.normalize({"github_client_id": "Iv1.own"}))
	assert up.parse_config(text)[0]["github_client_id"] == "Iv1.own"


def test_sign_in_without_client_id(box, monkeypatch):
	monkeypatch.setattr(up, "GITHUB_CLIENT_ID", "")
	signin = wc.GitHubSignIn(str(box["conf"]), transport=FakeGitHub())
	started = []
	assert signin.start(lambda fn, *a: started.append(a)) is False and not started
	state = signin.snapshot()
	assert state["state"] == "error" and "client_id" in state["message"]
	box["web"].github = signin
	status, headers, text = body(post(box, action="github"))
	assert status == 200 and "client_id" in text


def test_sign_in_saves_token_and_fork_owner(box):
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.test"), sections)
	sc = SleepClock()
	signin = wc.GitHubSignIn(str(box["conf"]), transport=FakeGitHub(), sleep=sc.sleep, clock=sc.clock)
	box["web"].github = signin
	box["web"].spawn = lambda fn, *a: fn(*a)  # the thread, run at once
	status, headers, text = body(post(box, action="github"))
	state = signin.snapshot()
	assert state["state"] == "done" and state["login"] == "octo-anna", state
	assert box["token"].read_text() == "gho_newtoken\n" and os.stat(box["token"]).st_mode & 0o777 == 0o600
	s, _ = up.load_config(str(box["conf"]))
	assert s["fork_owner"] == "octo-anna" and s["token"] == "" and s["github_client_id"] == "Iv1.test"
	assert s["name"] == "vusolo4k" and s["region"] == "NL"
	assert "signed in as octo-anna" in text and "gho_newtoken" not in text


def test_sign_in_page_shows_code_while_waiting(box):
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.test"), sections)
	signin = wc.GitHubSignIn(str(box["conf"]), transport=FakeGitHub(["authorization_pending"] * 5), sleep=lambda s: None)
	pending = []
	assert signin.start(lambda fn, *a: pending.append((fn, a))) is True
	assert signin.snapshot()["state"] == "starting"
	assert signin.start(lambda fn, *a: pending.append((fn, a))) is True and len(pending) == 1  # one at a time
	# run only the first step: device code, then cancel at the first poll
	signin.sleep = lambda seconds: signin.cancel()
	box["web"].github = signin
	code = up.device_code("Iv1.test", signin.transport)
	with signin.lock:
		signin.state, signin.user_code, signin.uri, signin.expires = "waiting", code["user_code"], code["verification_uri"], signin.clock() + 900
	status, headers, text = body(get(box))
	assert "WDJB-MJHT" in text and 'href="https://github.com/login/device"' in text and 'http-equiv="refresh"' in text
	fn, args = pending[0]
	fn(*args)
	assert signin.snapshot()["state"] == "idle"
	assert box["token"].read_text() == TOKEN


# --- protections of the page ----------------------------------------------------------------------------------------

def test_the_key_stops_working_after_a_save(box):
	"""One save per key: afterwards the same link is an ordinary visit (mode confirm), a sensitive change waits."""
	key = box["key"]
	status, headers, text = body(post(box, **full_form(box, name="vuduo2")))
	assert status == 200 and "This link no longer works" in text
	status, headers, text = body(browser(box).request("GET", {"key": [key]}))
	assert status == 200 and "Mode: confirm on the TV" in text
	status, headers, text = body(post(box, **full_form(box, upstream="someone/else"), key=key))
	assert "Waiting for Yes on the TV: " in text and up.load_config(str(box["conf"]))[0]["upstream"] == "tester/dvbgen"
	assert up.load_config(str(box["conf"]))[0]["name"] == "vuduo2"


@pytest.mark.parametrize("change", [{"upstream": "someone/else"}, {"upstream": "tester/other"}])
def test_changing_where_the_token_goes_without_a_new_token_drops_it(box, change):
	assert box["token"].exists()
	status, headers, text = body(post(box, **full_form(box, **change)))
	assert status == 200 and "the saved access token was removed" in text
	assert not box["token"].exists() and up.read_token(up.load_config(str(box["conf"]))[0])["token"] == ""


def test_changing_the_target_with_a_new_token_keeps_the_new_token(box):
	status, headers, text = body(post(box, **full_form(box, upstream="someone/else", token="fresh-token-1")))
	assert status == 200 and "removed" not in text
	assert box["token"].read_text() == "fresh-token-1\n"


def test_other_changes_keep_the_token(box):
	before = box["token"].read_bytes()
	assert body(post(box, **full_form(box, region="DE")))[0] == 200
	assert box["token"].read_bytes() == before


def test_forget_the_token_from_the_page(box):
	text = body(get(box))[2]
	assert 'value="forget"' in text
	assert text.index('value="save"') < text.index('value="forget"')  # Enter in a field never presses Forget
	status, headers, text = body(post(box, action="forget"))
	assert status == 200 and "The token was removed" in text and not box["token"].exists()
	assert 'value="forget"' not in body(get(box))[2]


def test_the_page_says_it_is_not_encrypted_and_where_the_token_is(box):
	text = body(get(box))[2]
	assert "not encrypted" in text
	box["token"].write_text("")
	assert "root access to the receiver" in body(get(box))[2]  # next to the token field


def test_page_hides_the_upload_mode_and_sign_in_without_a_client_id(monkeypatch):
	up = sys.modules.get("channel_lists_update") or load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))
	monkeypatch.setattr(up, "GITHUB_CLIENT_ID", "")
	monkeypatch.setattr(wc.uploader, "GITHUB_CLIENT_ID", "")
	s = up.normalize({"mode": "direct", "branch": "main"})
	html = wc.form_html(s, {}, [], "k", False)
	assert 'name="mode"' not in html and 'name="branch"' not in html
	assert 'name="action" value="github"' not in html
	assert "Sign in with GitHub is not available yet. Use an access token instead: a fine-grained token" in html
	html = wc.form_html(up.normalize({"github_client_id": "Iv1.abc"}), {}, [], "k", False)
	assert 'name="action" value="github"' in html and "not available yet" not in html
	# a form without the hidden fields keeps their saved values
	out, _, problem, _ = wc.apply_form({"region": "NL"}, s, {}, [])
	assert not problem and out["mode"] == "direct" and out["branch"] == "main"


# --- modes, cross-site protection and the confirmation on the TV ---------------------------------------------------

class Owif:
	"""Stand-in for config.OpenWebif (the same names in the OpenWebif of OpenATV and OpenPLi)."""

	class V:
		def __init__(self, value):
			self.value = value

	def __init__(self, **values):
		for name, value in values.items():
			setattr(self, name, self.V(value))


def test_openwebif_authentication_is_detected_for_http_and_https():
	assert wc.openwebif_auth(None) is False  # no OpenWebif
	assert wc.openwebif_auth(Owif(auth=True, https_auth=False)) is True
	assert wc.openwebif_auth(Owif(auth=True, https_auth=False), secure=True) is False
	assert wc.openwebif_auth(Owif(auth=False, https_auth=True), secure=True) is True
	assert wc.openwebif_auth(Owif(auth=False)) is False
	assert wc.openwebif_auth(Owif(auth=True), secure=True) is True  # an OpenWebif without https_auth
	assert wc.openwebif_auth(object()) is False
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "webconfig.openwebif_auth(openwebif_config(), secure)" in plugin and "request.isSecure()" in plugin


def confirm_box(box, auth=False, standby=False):
	clock = Clock()
	pokes = []
	box["web"] = wc.WebConfig(str(box["conf"]), box["keys"], satellites=lambda: SATS,
		transport=FakeAPI(user="anna"), auth=lambda secure: auth, standby=lambda: standby, on_pending=lambda: pokes.append(1),
		pending=wc.Pending(ttl=300, clock=clock))
	box.pop("browser", None)
	box["keys"].revoke()
	return clock, pokes


def save_without_key(box, **change):
	return body(post(box, key=None, **full_form(box, **change)))


def test_without_authentication_sensitive_changes_wait_for_yes_on_the_tv(box):
	clock, pokes = confirm_box(box)
	status, headers, text = save_without_key(box, upstream="someone/else", token="ghp_newtoken123", name="vuduo2",
		sat_source="history:satellites.xml", time="05:00")
	assert status == 200 and pokes == [1]
	assert ("Saved. Waiting for confirmation on the TV: Access token: new token; Upstream repository: tester/dvbgen -&gt; "
		"someone/else; Source (branch:path): results:formats/enigma2/satellites.xml -&gt; history:satellites.xml.") in text
	s, sections = up.load_config(str(box["conf"]))
	assert s["name"] == "vuduo2" and sections["scan"]["time"] == "05:00"  # not sensitive: at once
	assert s["upstream"] == "tester/dvbgen" and box["token"].read_text() == TOKEN  # sensitive: waits
	assert sections["satellites"]["source"] != "history:satellites.xml"
	item = box["web"].pending.waiting()
	assert item["lines"] == ["Access token: new token", "Upstream repository: tester/dvbgen -> someone/else",
		"Source (branch:path): results:formats/enigma2/satellites.xml -> history:satellites.xml"]
	assert not any("ghp_newtoken123" in line for line in item["lines"])
	text = body(browser(box).request("GET", {}))[2]
	assert "Waiting for Yes on the TV (5 min left)" in text and 'http-equiv="refresh"' in text
	assert box["web"].confirm(item["id"], True)
	s, sections = up.load_config(str(box["conf"]))
	assert s["upstream"] == "someone/else" and box["token"].read_text() == "ghp_newtoken123\n"
	assert sections["satellites"]["source"] == "history:satellites.xml" and s["name"] == "vuduo2"
	assert "Confirmed on the TV and applied" in body(browser(box).request("GET", {}))[2]
	assert not box["web"].confirm(item["id"], True)  # once


def test_refused_expired_and_replaced_changes_are_not_applied(box):
	clock, pokes = confirm_box(box)
	save_without_key(box, upstream="someone/else")
	first = box["web"].pending.waiting()
	assert not box["web"].confirm(first["id"], False)
	assert "Refused on the TV" in body(browser(box).request("GET", {}))[2]
	save_without_key(box, upstream="someone/else")
	second = box["web"].pending.waiting()
	clock.t += 301
	assert box["web"].pending.waiting() is None and not box["web"].confirm(second["id"], True)
	assert "Not confirmed in time" in body(browser(box).request("GET", {}))[2]
	save_without_key(box, upstream="one/else")
	third = box["web"].pending.waiting()
	save_without_key(box, upstream="two/else")  # one waiting change at a time: the new one replaces it
	fourth = box["web"].pending.waiting()
	assert fourth["id"] != third["id"] and not box["web"].confirm(third["id"], True)
	assert up.load_config(str(box["conf"]))[0]["upstream"] == "tester/dvbgen"
	assert box["web"].confirm(fourth["id"], True) and up.load_config(str(box["conf"]))[0]["upstream"] == "two/else"


def test_switching_contributing_on_waits_but_off_is_at_once(box):
	clock, pokes = confirm_box(box)
	save_without_key(box, contribute="")  # off: at once
	s, sections = up.load_config(str(box["conf"]))
	assert sections["plugin"]["contribute"] == "no" and not box["web"].pending.waiting()
	save_without_key(box, contribute="yes", schedule="weekly")
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["plugin"]["contribute"] == "no" and sections["scan"]["schedule"] == "off"
	item = box["web"].pending.waiting()
	assert item["lines"][:3] == ["Contribute scans: on", "Automatic scan: Weekly, Sunday 03:30", "Scan type: Quick: known transponders"]
	assert box["web"].confirm(item["id"], True)
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["plugin"]["contribute"] == "yes" and sections["scan"]["schedule"] == "weekly"


@pytest.mark.parametrize("change", [{"fork_owner": "mallory"}, {"pr_base": "other"},
	{"mode": "direct"}, {"branch": "other"}, {"token": "ghp_other"}])
def test_every_setting_that_decides_where_data_goes_waits(box, change):
	confirm_box(box)
	before = up.load_config(str(box["conf"]))[0]
	save_without_key(box, **change)
	after = up.load_config(str(box["conf"]))[0]
	assert all(after[k] == before[k] for k in wc.SENSITIVE_UPLOAD if k != "token") and box["token"].read_text() == TOKEN
	assert box["web"].pending.waiting()


def test_full_scan_and_positioner_wait_for_yes_on_the_tv(box):
	confirm_box(box)
	save_without_key(box, source="full", positioner="yes", name="vuduo90")
	s, sections = up.load_config(str(box["conf"]))
	assert sections["scan"]["source"] != "full" and sections["scan"].get("positioner", "no") == "no" and s["name"] == "vuduo90"
	item = box["web"].pending.waiting()
	assert item["lines"] == ["Scan type: full scan, channel list restored afterwards", "Also scan behind a positioner: on"]
	assert box["web"].confirm(item["id"], True)
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["scan"]["source"] == "full" and sections["scan"]["positioner"] == "yes"
	# switching them off again is not sensitive
	save_without_key(box, source="scan", positioner="")
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["scan"]["source"] == "scan" and sections["scan"]["positioner"] == "no" and not box["web"].pending.waiting()


def test_not_sensitive_changes_are_applied_at_once(box):
	confirm_box(box)
	status, headers, text = save_without_key(box, region="DE", name="box2", time="05:10", source="full",
		sat_schedule="weekly", whats_new="", positions=["235"])
	box["web"].pending.withdraw()  # the full scan waits (tested above), the rest is saved at once
	s, sections = up.load_config(str(box["conf"]))
	assert (s["region"], s["name"]) == ("DE", "box2") and sections["scan"]["positions"] == "235"
	assert sections["satellites"]["schedule"] == "weekly"
	status, headers, text = save_without_key(box, region="DE", name="box3", schedule="off", source="scan", upload="")
	assert "Saved." in text and "waits" not in text and not box["web"].pending.waiting()
	s, sections = up.load_config(str(box["conf"]))
	assert s["name"] == "box3" and sections["scan"]["upload"] == "no"


# --- everything that makes data leave the box automatically waits for Yes on the TV ----------------------------------

def test_an_automatic_schedule_the_channel_list_and_the_channels_wait_for_yes_on_the_tv(box):
	"""Contributing on and linked, nothing automatic yet: a POST with schedule daily and source "No scan: the box's
	channel list" saved both at once, and the scheduler then uploaded the channel list every day."""
	confirm_box(box)
	save_without_key(box)  # the channels off (switching off is at once)
	before = up.load_config(str(box["conf"]))[1]["scan"]
	assert up.load_config(str(box["conf"]))[0]["services"] is False and not box["web"].pending.waiting()
	status, headers, text = save_without_key(box, schedule="daily", source="lamedb", services="yes")
	s, sections = up.load_config(str(box["conf"]))
	assert sections["scan"]["schedule"] == before["schedule"] == "off" and sections["scan"]["source"] == "scan"
	item = box["web"].pending.waiting()
	assert item and item["lines"] == ["Automatic scan: Daily", "Scan type: No scan: the box's channel list",
		"Send the channels too: on"]
	assert box["web"].confirm(item["id"], True)
	s, sections = up.load_config(str(box["conf"]))
	assert sections["scan"]["schedule"] == "daily" and sections["scan"]["source"] == "lamedb" and s["services"] is True
	# switching them off again is not sensitive
	save_without_key(box, schedule="off", source="scan")
	s, sections = up.load_config(str(box["conf"]))
	assert sections["scan"]["schedule"] == "off" and s["services"] is False and not box["web"].pending.waiting()


def test_while_contributing_is_off_the_schedule_is_only_remembered(box):
	"""With contributing off the schedule is only the choice for later: switching contributing on asks anyway."""
	confirm_box(box)
	save_without_key(box, contribute="")
	save_without_key(box, contribute="", schedule="daily", source="lamedb")
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["scan"]["schedule"] == "off" and not box["web"].pending.waiting()


def test_with_openwebif_authentication_everything_is_applied_at_once(box):
	confirm_box(box, auth=True)
	status, headers, text = save_without_key(box, upstream="someone/else", token="ghp_newtoken123")
	assert "Mode: changes are applied at once (OpenWebif authentication is on)" in text and "Saved." in text
	assert up.load_config(str(box["conf"]))[0]["upstream"] == "someone/else" and box["token"].read_text() == "ghp_newtoken123\n"
	assert not box["web"].pending.waiting()


def test_with_the_key_of_the_qr_code_everything_is_applied_at_once(box):
	confirm_box(box)
	box["key"] = box["keys"].issue()
	status, headers, text = body(post(box, **full_form(box, upstream="someone/else")))
	assert "Saved." in text and up.load_config(str(box["conf"]))[0]["upstream"] == "someone/else"
	assert not box["web"].pending.waiting()


def test_the_page_says_how_to_avoid_the_confirmation_and_when_the_box_is_in_standby(box):
	confirm_box(box, standby=True)
	text = body(browser(box).request("GET", {}))[2]
	assert "Turn on OpenWebif authentication to apply these changes without confirming on the TV." in text
	save_without_key(box, upstream="someone/else")
	assert "the question appears when the TV is switched on" in body(browser(box).request("GET", {}))[2]


def test_cross_site_posts_are_refused(box):
	"""A form token of the session and a request from a page of this receiver are needed for every change, also
	in mode "auth" and with the key of the QR code."""
	confirm_box(box, auth=True)
	before = box["conf"].read_bytes()
	b = browser(box)
	token = b.token()
	form = {k: [v] if not isinstance(v, list) else v for k, v in full_form(box, name="vuduo9").items()}
	refused = [
		b.request("POST", form),  # no form token
		b.request("POST", dict(form, csrf=["0" * 40])),  # a wrong one
		b.request("POST", dict(form, csrf=[token]), origin="http://evil.example.org"),  # another site
		b.request("POST", dict(form, csrf=[token]), origin="null"),
		b.request("POST", dict(form, csrf=[token]), origin=None),  # neither Origin nor Referer
		b.request("POST", dict(form, csrf=[token]), origin=None, headers={"Referer": "http://evil.example.org/x"}),
		Browser(box["web"]).request("POST", dict(form, csrf=[token])),  # the token of another session (no cookie)
		box["web"].handle("POST", dict(form, csrf=[token]), {"Origin": "http://" + HOST}),  # no Host
	]
	for answer in refused:
		status, headers, text = body(answer)
		assert status == 403 and "This form has expired or comes from another page" in text
	box["key"] = box["keys"].issue()
	status, headers, text = body(b.request("POST", dict(form, key=[box["key"]]), origin="http://evil.example.org"))
	assert status == 403
	assert box["conf"].read_bytes() == before
	status, headers, text = body(b.request("POST", dict(form, csrf=[token]), origin=None, headers={"Referer": "http://%s/channellistsupdate" % HOST}))
	assert status == 200 and up.load_config(str(box["conf"]))[0]["name"] == "vuduo9"


def test_session_cookie_is_strict_and_http_only(box):
	status, headers, text = body(box["web"].handle("GET", {}, {"Host": HOST}))
	cookie = headers["Set-Cookie"]
	assert cookie.startswith(wc.COOKIE + "=") and "SameSite=Strict" in cookie and "HttpOnly" in cookie and "Path=/channellistsupdate" in cookie
	assert headers["Referrer-Policy"] == "same-origin"  # keeps the Origin header of the form post
	b = Browser(box["web"])
	b.request("GET", {})
	status, headers, text = body(b.request("GET", {}))
	assert "Set-Cookie" not in headers  # the session is kept


def test_sign_in_from_the_page_needs_authentication_or_the_key(box):
	"""Its token would otherwise be saved without Yes on the TV."""
	confirm_box(box)
	box["token"].write_text("")  # not linked yet: the page offers the sign-in
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.test"), sections)
	text = body(browser(box).request("GET", {}))[2]
	assert 'value="github"' not in text and "start it on the TV instead" in text
	status, headers, text = body(post(box, key=None, action="github"))
	assert status == 403 and "start it on the TV instead" in text
	confirm_box(box, auth=True)
	assert 'value="github"' in body(browser(box).request("GET", {}))[2]


def test_connection_test_without_authentication_uses_the_saved_account(box):
	confirm_box(box)
	answer = post(box, key=None, **full_form(box, upstream="someone/else", token="ghp_x", action="test"))
	assert isinstance(answer, wc.Work)
	ok, lines = answer.fn()  # the fake GitHub only accepts the saved token for the saved repository
	assert ok, lines


# --- cookies on a twisted request (plugin.py) ----------------------------------------------------------------------

class TwistedLikeRequest:
	"""The parts of twisted.web.http.Request that the page uses. Like twisted 23 and later, write() puts the cookies of
	request.cookies in the Set-Cookie header and so replaces a Set-Cookie that was set with setHeader."""

	def __init__(self):
		self.cookies = []
		self.headers = {}

	def addCookie(self, name, value, path=None):  # what OpenWebif does on the first visit (TWISTED_SESSION)
		self.cookies.append(("%s=%s; Path=%s" % (name, value, path or "/")).encode())

	def setHeader(self, name, value):
		self.headers[name.lower()] = [value]

	def sent(self):
		headers = dict(self.headers)
		if self.cookies:
			headers["set-cookie"] = [c.decode() for c in self.cookies]
		return headers


def session_cookie(values):
	return next((v.split(";")[0] for v in values if v.startswith(wc.COOKIE + "=")), None)


def test_first_form_works_when_openwebif_sets_its_session_cookie(box):
	"""The first form after opening the page was always refused: OpenWebif's session cookie replaced ours."""
	confirm_box(box)
	answer = box["web"].handle("GET", {}, {"Host": HOST})
	request = TwistedLikeRequest()
	request.addCookie("TWISTED_SESSION", "abc123")
	wc.apply_headers(request, answer[1])
	sent = request.sent()
	cookie = session_cookie(sent["set-cookie"])
	assert cookie and any(v.startswith("TWISTED_SESSION=") for v in sent["set-cookie"])
	assert sent["content-type"] == [dict(answer[1])["Content-Type"]]
	csrf = re.search(r'name="csrf" value="([^"]+)"', answer[2].decode()).group(1)
	form = {k: [v] if not isinstance(v, list) else v for k, v in full_form(box, name="vuduo2").items()}
	form["csrf"] = [csrf]
	status, _h, text = body(box["web"].handle("POST", form, {"Host": HOST, "Origin": "http://" + HOST,
		"Cookie": "TWISTED_SESSION=abc123; " + cookie}))
	assert status == 200 and "Saved." in text and up.load_config(str(box["conf"]))[0]["name"] == "vuduo2"
	# the old way (setHeader) loses the cookie of the page as soon as OpenWebif adds one
	old = TwistedLikeRequest()
	old.addCookie("TWISTED_SESSION", "abc123")
	for name, value in answer[1]:
		old.setHeader(name, value)
	assert session_cookie(old.sent()["set-cookie"]) is None


def test_cookies_with_a_real_twisted_request(box):
	"""The same with twisted's own Request (when twisted is installed): both cookies are in the response headers."""
	http = extra("twisted.web.http")

	class Channel:
		transport = None

		def __init__(self):
			self.headers = []

		def writeHeaders(self, version, code, reason, headers):
			self.headers = list(headers.getAllRawHeaders()) if hasattr(headers, "getAllRawHeaders") else [(n, [v]) for n, v in headers]

		def write(self, data):
			pass

		def writeSequence(self, data):
			pass

		def requestDone(self, request):
			pass

		def getPeer(self):
			return None

		def getHost(self):
			return None

	channel = Channel()
	request = http.Request(channel, False)
	request.method, request.clientproto, request.uri, request.path = b"GET", b"HTTP/1.1", b"/channellistsupdate", b"/channellistsupdate"
	request.addCookie("TWISTED_SESSION", "abc123", path="/")
	answer = box["web"].handle("GET", {}, {"Host": HOST})
	request.setResponseCode(answer[0])
	wc.apply_headers(request, answer[1])
	request.write(answer[2])
	cookies = [v.decode() for name, values in channel.headers if name.lower() == b"set-cookie" for v in values]
	assert any(c.startswith("TWISTED_SESSION=abc123") for c in cookies) and session_cookie(cookies)


# --- the message of a waiting change, expiry ------------------------------------------------------------------------

def test_a_waiting_change_that_drops_the_token_says_it_is_removed_after_yes(box):
	"""Mode confirm, another upstream without a new token: nothing is removed yet, the message says what happens after
	Yes on the TV (it said "the saved access token was removed", in English, while the token was still there)."""
	confirm_box(box)
	status, headers, text = save_without_key(box, upstream="someone/else")
	assert status == 200 and box["token"].read_text() == TOKEN
	assert "Waiting for confirmation on the TV: Access token: will be removed; Upstream repository: tester/dvbgen -&gt; someone/else." in text
	assert "was removed" not in text and "Note:" not in text
	item = box["web"].pending.waiting()
	assert box["web"].confirm(item["id"], True) and not box["token"].exists()


def test_the_message_of_a_waiting_change_is_translated(box, tmp_path):
	import po_tools
	import i18n
	path = tmp_path / "nl" / "LC_MESSAGES"
	path.mkdir(parents=True)
	with open(po_tools.po_path("nl"), encoding="utf-8") as f:
		(path / (po_tools.DOMAIN + ".mo")).write_bytes(po_tools.compile_mo(po_tools.parse_po(f.read())))
	try:
		assert i18n.set_language("nl_NL", str(tmp_path))
		confirm_box(box)
		text = save_without_key(box, upstream="someone/else")[2]
		assert "Opgeslagen. Wacht op bevestiging op de tv: Toegangstoken: wordt verwijderd; Upstream-repository:" in text
		assert not re.search(r"\b(the|was|removed|waits)\b", text.split("Opgeslagen.", 1)[1].split("</div>", 1)[0])
		# the warnings of the form are translated too
		box["keys"].revoke()
		box["web"].auth = lambda secure: True
		text = save_without_key(box, upstream="other/repo")[2]
		assert "Let op: het opgeslagen toegangstoken is verwijderd" in text
	finally:
		i18n.set_language(None)


def test_tv_answer():
	assert wc.tv_answer(None, 1300, 1000) is None  # closed by the plugin
	assert wc.tv_answer(True, 1300, 1299.5) == "yes"
	assert wc.tv_answer(False, 1300, 1000) == "no"
	assert wc.tv_answer(False, 1300, 1299.2) == "timeout"  # the MessageBox timeout: up to a second early
	assert wc.tv_answer(False, 1300, 1301) == "timeout"


def test_a_question_that_runs_out_shows_expired_not_refused(box):
	clock, pokes = confirm_box(box)
	save_without_key(box, upstream="someone/else")
	item = box["web"].pending.waiting()
	clock.t = item["expires"] - 0.6  # the MessageBox ran out and answered its default, No
	assert wc.tv_answer(False, item["expires"], clock.t) == "timeout"
	box["web"].pending.expire(item["id"])
	text = body(browser(box).request("GET", {}))[2]
	assert "Not confirmed in time" in text and "Refused" not in text
	assert not box["web"].confirm(item["id"], True)
	assert up.load_config(str(box["conf"]))[0]["upstream"] == "tester/dvbgen"
	box["web"].pending.expire(item["id"])  # again, or for another change: nothing happens
	assert box["web"].pending.status()["state"] == "expired"


# --- services and the opt-in for cable and terrestrial ---------------------------------------------------------

def services_form(**over):
	form = {"schedule": "weekly", "source": "scan", "weekday": "6", "time": "03:30", "window": "0", "positions": [],
		"contribute": "yes", "region": "NL", "services": "yes"}
	form.update(over)
	return {k: v for k, v in form.items() if v is not None}


def test_services_switch_is_under_advanced_and_the_opt_in_only_with_a_tuner():
	s = up.normalize({"region": "NL"})
	html = wc.form_html(s, {}, [], "k", False)
	assert 'name="services" value="yes" checked' in html
	assert html.index('name="services"') < html.index("</details>", html.index('class="contribute"'))  # under Advanced
	assert 'name="share_cable"' not in html and 'name="cable_provider"' not in html
	html = wc.form_html(s, {}, [], "k", False, tuners={"satellite", "cable"})
	assert 'name="share_cable" value="yes">' in html and 'name="cable_provider"' in html  # off by default
	assert 'name="share_terrestrial"' not in html
	assert wc.layout.SHARE_WARNING in html


def test_the_page_switches_services_and_the_opt_in():
	s = up.normalize({"region": "NL", "token": "t"})
	out, _, problem, _ = wc.apply_form(services_form(services=None), s, {}, [])
	assert not problem and out["services"] is False and out["only_satellite"] is True
	out, _, problem, _ = wc.apply_form(services_form(share_cable="yes", has_share_cable="1", agree_share="yes", cable_provider="Cablenet"), s, {}, [])
	assert not problem and out["share_cable"] and out["only_satellite"] is False and out["cable_provider"] == "Cablenet"
	out2, _, problem, _ = wc.apply_form(services_form(has_share_cable="1"), out, {}, [])
	assert not problem and not out2["share_cable"] and out2["only_satellite"] is True
	# a page without the opt-in (no tuner) keeps it as it is
	out3, _, _, _ = wc.apply_form(services_form(), out, {}, [])
	assert out3["share_cable"]
	_, _, problem, _ = wc.apply_form(services_form(cable_provider="<b>x</b>"), s, {}, [])
	assert problem.startswith("Cable provider must be")


def test_switching_on_the_opt_in_waits_for_yes_on_the_tv_switching_off_does_not():
	old = up.normalize({"region": "NL"})
	new = up.normalize({"region": "NL", "share_terrestrial": True, "only_satellite": False})
	diff = wc.sensitive_diff(old, {}, new, {})
	assert diff["upload"] == {"share_terrestrial": True} and wc.has_changes(diff)
	now, _ = wc.without_sensitive(diff, old, {}, new, {}, "weekly")
	assert not now["share_terrestrial"] and now["only_satellite"]
	later, _ = wc.with_changes(diff, now, {})
	assert later["share_terrestrial"] and not later["only_satellite"]
	assert wc.describe(diff, old, {}) == ["Share terrestrial transponders and channels: on", wc.layout.SHARE_WARNING]
	assert not wc.has_changes(wc.sensitive_diff(new, {}, old, {}))


# --- "Update my fork automatically" (sync_fork) -------------------------------------------------------------------

def test_sync_fork_switch_on_the_page_with_its_explanation():
	s = up.normalize({"region": "NL"})
	html = wc.form_html(s, {}, [], "k", False)
	assert 'name="has_sync_fork" value="1"' in html and 'name="sync_fork" value="yes">' in html  # off by default
	assert html.index('<fieldset class="advanced">') < html.index('name="sync_fork"') < html.index('<details class="developers"')
	assert "Update my fork automatically" in html and "workflow" in html and "Sync fork" in html
	html = wc.form_html(up.normalize({"region": "NL", "sync_fork": True}), {}, [], "k", False)
	assert 'name="sync_fork" value="yes" checked>' in html  # a saved "yes" stays on


def test_the_page_switches_sync_fork_and_asks_to_sign_in_again():
	s = up.normalize({"region": "NL", "token": "t", "sync_fork": False})
	out, _, problem, warning = wc.apply_form(services_form(has_sync_fork="1", sync_fork="yes"), s, {}, [])
	assert not problem and out["sync_fork"] is True and warning == wc.layout.SYNC_FORK_AGAIN
	out2, _, problem, warning = wc.apply_form(services_form(has_sync_fork="1", sync_fork="yes"), out, {}, [])
	assert out2["sync_fork"] is True and not warning  # already on: nothing to say
	out3, _, _, warning = wc.apply_form(services_form(has_sync_fork="1"), out, {}, [])
	assert out3["sync_fork"] is False and not warning
	out4, _, _, _ = wc.apply_form(services_form(), out, {}, [])  # a form without the switch keeps it
	assert out4["sync_fork"] is True
	# without a token there is nothing to sign in again
	_, _, _, warning = wc.apply_form(services_form(has_sync_fork="1", sync_fork="yes"), up.normalize({"region": "NL", "sync_fork": False}), {}, [])
	assert warning != wc.layout.SYNC_FORK_AGAIN


def test_sign_in_asks_for_workflow_only_with_updating_the_fork_on(box):
	"""Linking asks for "workflow" only with "Update my fork automatically" on (the saved
	value, or the one on the screen)."""
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.test"), sections)
	sc = SleepClock()
	for sync_fork, scope in ((None, "public_repo"), (False, "public_repo"), (True, "public_repo workflow")):
		gh = FakeGitHub()
		gh.scope = scope
		signin = wc.GitHubSignIn(str(box["conf"]), transport=gh, sleep=sc.sleep, clock=sc.clock)
		assert signin.start(lambda fn, *a: fn(*a), sync_fork=sync_fork) and signin.snapshot()["state"] == "done", signin.snapshot()


def test_connection_warning_is_shown_as_a_note_on_the_page(box, monkeypatch):
	monkeypatch.setattr(up, "test_connection", lambda s, transport=None: (True, [(True, "token accepted"), (up.WARN, "no workflow permission")]))
	answer = post(box, **full_form(box, action="test"))
	status, headers, text = body(answer.then(answer.fn()))
	assert "Note: no workflow permission." in text and "OK: token accepted" in text


# --- the page shows what becomes public, like the consent screen on the TV -------------------------------------------

def test_the_page_shows_no_unfilled_texts_and_the_time_of_the_quick_scan(box):
	text = body(browser(box).request("GET", {}))[2]
	assert not re.findall(r"%\(\w+\)[ds]", text)
	assert len(set(re.findall(r"about (\d+) min", text))) == 1  # the consent text and the scan type say the same


def test_the_page_shows_what_contributing_makes_public(box):
	text = body(browser(box).request("GET", {}))[2]
	needs = text[text.index('<div class="needs">'):]
	consent = needs[needs.index('<div class="consent">'):]
	consent = consent[:consent.index("</div>")]
	assert "Only when you start it:" in consent and "the receiver checks the known transponders (about 10 min)" in consent  # one satellite
	assert "Public: your GitHub name, the name and country of the receiver, the dish sizes" in consent
	assert "Never: what you watch, recordings, favourites, your IP address." in consent
	confirm_box(box)
	save_without_key(box, contribute="")
	sections = up.load_config(str(box["conf"]))[1]
	sections["plugin"]["scan_schedule"] = "weekly"
	sections["scan"].update(weekday="2", time="04:10")
	up.save_config(str(box["conf"]), up.load_config(str(box["conf"]))[0], sections)
	text = body(browser(box).request("GET", {}))[2]
	assert "Every Wednesday around 04:10, in standby:" in text


def test_the_question_on_the_tv_says_what_becomes_public(box):
	confirm_box(box)
	save_without_key(box, contribute="")
	save_without_key(box, contribute="yes", schedule="weekly")
	lines = box["web"].pending.waiting()["lines"]
	assert lines[0] == "Contribute scans: on"
	assert lines[-2].startswith("Public: your GitHub name") and lines[-1].startswith("Never: what you watch")


def test_a_wrong_day_or_time_in_the_form_does_not_break_the_consent_text(box):
	status, headers, text = body(post(box, **full_form(box, weekday="x", time="25:99")))
	assert status in (200, 400) and "Public: your GitHub name" in text


# --- Sign in with GitHub keeps what was entered; a test says that nothing is saved ----------------------------------

def test_sign_in_from_the_page_saves_the_form_first(box):
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.test"), sections)
	box["token"].write_text("")
	started = []
	box["web"].github = types.SimpleNamespace(start=lambda spawn, sync_fork=None: started.append(sync_fork) or True,
		snapshot=lambda: {"state": "waiting", "user_code": "ABCD-1234", "uri": "https://github.com/login/device", "remaining": 600}, running=lambda: True)
	post(box, **full_form(box, action="github", name="kitchenbox", region="DE"))
	s = up.load_config(str(box["conf"]))[0]
	assert started and (s["name"], s["region"]) == ("kitchenbox", "DE")


def test_sign_in_with_a_wrong_value_in_the_form_shows_it_and_does_not_start(box):
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.test"), sections)
	started = []
	box["web"].github = types.SimpleNamespace(start=lambda spawn, sync_fork=None: started.append(1) or True,
		snapshot=lambda: {"state": "idle"}, running=lambda: False)
	status, headers, text = body(post(box, **full_form(box, action="github", name="Bad Name!")))
	assert status == 400 and not started and "Bad Name!" in text


def test_a_connection_test_says_that_nothing_is_saved(box):
	answer = post(box, **full_form(box, action="test"))
	status, headers, text = body(answer.then(answer.fn()))
	assert "Nothing is saved yet: press Save to keep these settings." in text
	confirm_box(box)
	answer = post(box, key=None, **full_form(box, action="test"))
	status, headers, text = body(answer.then(answer.fn()))
	assert "Tested with the saved account and repository" in text
