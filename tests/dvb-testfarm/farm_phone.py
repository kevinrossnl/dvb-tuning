"""The settings page in OpenWebif, as a phone uses it: the forms that are sent are those of the page itself."""
import base64
import html.parser
import json
import re

import pytest
from conftest import QUESTION, part, settings
from dvb_testfarm.report import evidence
from dvb_testfarm.screens import Description
from dvb_testfarm.wait import wait_until
from farm_schedule import standby, wake
from fakegithub import TOKEN

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", "openwebif", impact="reversible")

PAGE = "/channellistsupdate"
TOKEN_FILE = "/etc/enigma2/channellistsupdate.token"
PHONE = Description("phone", shows="PhoneSetupScreen")
OFF = {"schedule": "off"}
# In the container of the test: one request, the whole answer. source: another phone; for 127.0.0.1
# OpenWebif never asks for a login.
CALL = """
import base64, http.client, json, sys, time
method, path, headers, body, source = json.loads(sys.argv[1])
end = time.monotonic() + 60
while True:
    try:
        line = http.client.HTTPConnection(source, 80, timeout=60, source_address=(source, 0))
        line.request(method, path, body, headers)
        break
    except ConnectionRefusedError:  # OpenWebif starts a little later than enigma2
        if time.monotonic() > end:
            raise
        time.sleep(0.5)
answer = line.getresponse()
print(json.dumps([answer.status, answer.getheaders(), base64.b64encode(answer.read()).decode()]))
"""


class Forms(html.parser.HTMLParser):
	"""The forms of a page with the values a browser would send: [{name: [values]}], and the buttons."""

	def __init__(self, text):
		super().__init__()
		self.forms, self.chosen, self.area = [], None, None
		self.feed(text)

	def handle_starttag(self, tag, attributes):
		a = dict(attributes)
		if tag == "form":
			self.forms.append({})
		elif not self.forms or "name" not in a and tag != "option":
			return
		elif tag == "input" and a.get("type") in ("checkbox", "radio"):
			if "checked" in a:
				self.forms[-1].setdefault(a["name"], []).append(a.get("value", "on"))
		elif tag == "input":
			self.forms[-1].setdefault(a["name"], []).append(a.get("value") or "")
		elif tag == "select":
			self.chosen = a["name"]
		elif tag == "option" and self.chosen and (self.chosen not in self.forms[-1] or "selected" in a):
			self.forms[-1][self.chosen] = [a.get("value") or ""]

	def handle_endtag(self, tag):
		if tag == "select":
			self.chosen = None


class Phone:
	"""One browser: it keeps its cookie and follows a redirect."""

	def __init__(self, box, source="127.0.0.1"):
		self.box, self.source, self.cookie = box, source, ""
		self.status, self.headers, self.text, self.location = None, {}, "", ""

	def request(self, method, path, body=None, **headers):
		headers = dict({"Host": "192.0.2.10"}, **{k.replace("_", "-"): v for k, v in headers.items()})
		if self.cookie:
			headers["Cookie"] = self.cookie
		if body is not None:
			headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
		done = self.box.dut.run(["python3", "-I", "-c", CALL, json.dumps([method, path, headers, body, self.source])], timeout=130)
		assert done.code == 0, done.stderr
		self.status, found, data = json.loads(done.stdout)
		self.headers = {k.lower(): v for k, v in found}
		self.text = base64.b64decode(data).decode()
		if self.headers.get("set-cookie", "").startswith("channellistsupdate_session="):
			self.cookie = self.headers["set-cookie"].partition(";")[0]
		self.location = self.headers.get("location", "")
		return self

	def get(self, path=PAGE, **headers):
		self.request("GET", path, **headers)
		if self.status == 303:
			first = self.location
			self.request("GET", self.location, **headers)
			self.location = first
		return self

	def form(self):
		"""The form with the settings."""
		return next(dict(f) for f in Forms(self.text).forms if "sat_schedule" in f)

	def send(self, form, **headers):
		from urllib.parse import urlencode
		headers.setdefault("Origin", "http://192.0.2.10")
		return self.request("POST", PAGE, urlencode(form, doseq=True), **headers)

	def change(self, action="save", **values):
		"""Change fields of the form on the page (None: untick) and press its button."""
		form = self.form()
		for name, value in values.items():
			if value is None:
				form.pop(name, None)
			else:
				form[name] = [value]
		return self.send(dict(form, action=[action]))

	def messages(self):
		return " ".join(re.sub(r"<[^>]+>", " ", m) for m in re.findall(r'<div class="msg[^"]*">(.*?)</div>', self.text, re.S))


@pytest.fixture
def web(start_box):
	def start(conf=None, **more):
		box = start_box(conf=conf or settings(satellites=OFF), **more)
		# OpenWebif makes the place where other plugins add their pages at its first start: a plugin finds it at the next one
		wait_until(lambda: box.dut.run(["test", "-e", "/usr/lib/enigma2/python/Plugins/Extensions/WebInterface/WebChilds/Toplevel.py"]).code == 0, 30, "OpenWebif")
		box.restart_enigma2()
		return box
	return start


def section(box, name):
	found = re.search(r"(?ms)^\[%s\]\n(.*?)(?=^\[|\Z)" % name, box.conf())
	return dict(line.split(" = ", 1) if " = " in line else (line.rstrip(" ="), "") for line in (found[1] if found else "").splitlines() if "=" in line)


def test_the_page_without_the_code(web):
	"""Anybody in the house: ordinary settings at once, the token is not shown, and the page itself changes nothing."""
	box = web(settings(satellites=OFF, plugin={"asked": "yes", "contribute": "yes"}), files={TOKEN_FILE: TOKEN.encode() + b"\n"})
	before = box.conf()
	phone = Phone(box).get()
	evidence.log("the page", phone.text)
	assert phone.status == 200 and "Mode: confirm on the TV" in phone.text
	assert TOKEN not in phone.text and "script" not in phone.text.lower().replace("description", "")
	assert "no-store" in phone.headers.get("cache-control", "") and "default-src 'none'" in phone.headers.get("content-security-policy", "")
	assert box.conf() == before
	phone.change(sat_schedule="daily", sat_time="02:15", lists_terrestrial="nl, be")
	assert phone.status == 200 and "Saved." in phone.messages(), phone.messages()
	assert (section(box, "satellites")["schedule"], section(box, "satellites")["time"]) == ("daily", "02:15")
	assert b"TERRESTRIAL_COUNTRIES=nl,be" in box.read("/etc/channel-lists-update.conf")
	assert box.read(TOKEN_FILE).strip() == TOKEN.encode()
	form = phone.get().form()
	assert (form["sat_schedule"], form["sat_time"], form["lists_terrestrial"]) == (["daily"], ["02:15"], ["nl,be"])


def test_the_code_on_the_tv(web):
	"""The link of the QR code works for one phone and one save, also for what the page otherwise asks on the TV."""
	box = web()
	screen = box.enter(box.enter(box.open(), "Advanced", "advanced"), "Set up from your phone", PHONE)
	screen.picture("the code")
	link = re.search(r"http://\S+?(/channellistsupdate\?key=\S+)", screen.read().texts["text"])[1]
	phone = Phone(box).get(link)
	assert phone.status == 200 and "key=" not in phone.location and "QR code screen is open" in phone.text
	other = Phone(box).get(link)
	assert "already used" in other.messages() and "Mode: confirm on the TV" in other.text
	phone.change(contribute="yes", region="NL", token=TOKEN, name="living")
	assert "Saved." in phone.messages() and "no longer works" in phone.messages(), phone.messages()
	assert TOKEN not in phone.text and TOKEN not in box.conf()
	assert box.read(TOKEN_FILE).strip() == TOKEN.encode()
	assert section(box, "plugin")["contribute"] == "yes" and section(box, "upload")["region"] == "NL"
	assert "Mode: confirm on the TV" in phone.get().text  # one save
	advanced = box.screens.wait_for(part("advanced"))  # the screen with the code closes by itself, with the new settings behind it
	assert dict(map(tuple, box.lines(advanced))).get("Receiver name", "living") == "living"
	assert "already used" in Phone(box).get(link).messages()


@pytest.mark.parametrize("answer", ["no", "yes"])
def test_a_question_on_the_tv(web, answer):
	"""Another source for the lists decides what is installed: only after Yes on the TV, and the rest at once."""
	box = web()
	phone = Phone(box).get()
	phone.change(sat_source="results:mine/satellites.xml", sat_schedule="weekly")
	assert "Waiting for confirmation on the TV" in phone.messages(), phone.messages()
	question = box.screens.wait_for(QUESTION)
	question.picture("a change from the page")
	assert "results:mine/satellites.xml" in question.read().texts["text"]
	assert section(box, "satellites")["schedule"] == "weekly" and "mine" not in section(box, "satellites")["source"]
	assert "Look at the TV" in phone.get().text
	question.press(*(["up", "ok"] if answer == "yes" else ["ok"]))
	wait_until(lambda: "Look at the TV" not in phone.get().text, 15, "the answer on the page")
	assert ("Confirmed on the TV" if answer == "yes" else "Refused on the TV") in phone.messages()
	assert ("mine" in section(box, "satellites")["source"]) == (answer == "yes")


def test_a_question_waits_for_the_end_of_standby(web):
	box = web()
	phone = Phone(box).get()
	standby(box)
	phone.change(sat_source="results:mine/satellites.xml")
	assert "standby" in phone.get().text
	wake(box)
	question = box.screens.wait_for(QUESTION, timeout=20)
	assert "results:mine" in question.read().texts["text"]
	phone.send({"csrf": Forms(phone.text).forms[0]["csrf"], "action": ["confirm_withdraw"]})
	assert "Withdrawn" in phone.messages()
	wait_until(lambda: not question.is_open(), 15, "the question to go")
	assert "mine" not in section(box, "satellites")["source"]


def test_not_from_this_page(web):
	"""Another website, another name for the receiver, a copied form: refused, and nothing changes."""
	box = web()
	before = box.conf()
	phone = Phone(box).get()
	form = dict(phone.form(), sat_schedule=["daily"], action=["save"])
	assert Phone(box).get(Host="evil.example.com").status == 403
	assert phone.send(form, Host="evil.example.com", Origin="http://evil.example.com").status == 403
	assert phone.send(form, Origin="http://evil.example.com").status == 403
	assert phone.request("POST", PAGE, "sat_schedule=daily&action=save", Origin="http://192.0.2.10").status == 403  # without the token of the form
	assert Phone(box).get().send(form).status == 403  # the token of another browser
	assert phone.request("GET", PAGE + "?sat_schedule=daily&action=save&csrf=" + form["csrf"][0]).status == 200
	assert box.conf() == before
	assert phone.send(form).status == 200 and section(box, "satellites")["schedule"] == "daily"  # the control


WRONG = {
	"time": ({"sat_time": "25:99"}, "HH:MM"),
	"country": ({"region": "XX"}, "country"),
	"source": ({"sat_source": "results:../../etc/passwd"}, "branch:path"),
	"lists": ({"lists_terrestrial": "nl;reboot"}, "country codes"),
	"repository": ({"upstream": "https://evil.example.com/x"}, "owner"),
	"markup": ({"name": '"><script>alert(1)</script>', "sat_time": "99"}, "HH:MM"),
}


@pytest.mark.parametrize("name", list(WRONG))
def test_a_wrong_value(web, name):
	"""Nothing is saved, the reason is in sight, what was typed is still there, and it does not become part of the page."""
	values, reason = WRONG[name]
	box = web()
	before = box.conf()
	phone = Phone(box).get().change(sat_schedule="daily", **values)
	assert phone.status == 400 and reason in phone.messages(), phone.messages()
	assert box.conf() == before and box.read("/etc/channel-lists-update.conf") is None
	assert "<script>alert" not in phone.text
	typed = {key: value for key, value in values.items() if key != "region"}  # a list without this country
	assert all(phone.form()[key] == [value] for key, value in typed.items()), phone.form()


def test_the_connection_and_the_report(web):
	"""The two buttons that ask GitHub: they answer, do not block enigma2, and can not be pressed on and on."""
	box = web(settings(satellites=OFF, upload={"region": "NL", "dishes": "100=75-80"}, plugin={"asked": "yes", "contribute": "yes"}),
		files={TOKEN_FILE: TOKEN.encode() + b"\n"})
	phone = Phone(box).get().change("test")
	assert "token accepted" in phone.messages() and TOKEN not in phone.text, phone.messages()
	assert Phone(box).get().change("test").status == 429
	phone.get().change("report")
	evidence.log("the report", phone.text)
	assert phone.status == 200 and TOKEN not in phone.text and "example-user" not in phone.text
	assert "github.com/kevinrossnl/dvb-tuning/issues/new" in phone.text


def test_with_a_password(web):
	"""OpenWebif asks for a login: the page is behind it as well."""
	box = web(enigma={"config.OpenWebif.auth": "true"})
	stranger = Phone(box, "127.0.0.2").get()
	assert stranger.status == 401 and "sat_schedule" not in stranger.text
	screen = box.enter(box.enter(box.open(), "Advanced", "advanced"), "Set up from your phone", PHONE)
	assert "asks for the user name" in screen.read().texts["text"]
	screen.press("exit")
	box.screens.wait_for(part("advanced"))
