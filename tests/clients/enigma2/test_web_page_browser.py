"""The settings page of the plugin (webconfig.py) in a real browser: a phone, a small phone, an iPhone and a desktop. A local
server plays OpenWebif, the test itself plays the receiver and the TV. What the other tests of the page can not see: that
it fits on the screen, that its buttons work, that the browser accepts its security headers, and that it asks nobody else.

Skipped without the package playwright (requirements-playwright.txt) or without its browser (playwright install chromium
webkit). Chromium plays the phones and the desktop, WebKit the iPhone."""
import http.server
import os
import threading
import urllib.parse

import pytest

from test_receiver_web import up, wc

sync_api = pytest.importorskip("playwright.sync_api", reason="needs playwright: pip install -r requirements-playwright.txt")

SATS = [(130, "Hotbird (13.0E)"), (192, "Astra 1 (19.2E)"), (235, "Astra 3 (23.5E)"), (282, "Astra 2 (28.2E)")]
CONF = """[upload]
config_version = 1
mode = pr
upstream = kevinrossnl/dvb-tuning
name = example
region = NL
dishes = 130,192,235,282=75-80

[plugin]
contribute = %s
asked = yes

[satellites]
schedule = weekly
weekday = 2
time = 05:12

[scan]
schedule = weekly
weekday = 1
time = 05:30
"""
# name: (engine, how it is set up)
DEVICES = {
	"phone": ("chromium", {"viewport": {"width": 412, "height": 900}, "is_mobile": True, "has_touch": True}),
	"small": ("chromium", {"viewport": {"width": 360, "height": 640}, "is_mobile": True, "has_touch": True}),
	"iphone": ("webkit", {"viewport": {"width": 390, "height": 664}, "is_mobile": True, "has_touch": True}),
	"desktop": ("chromium", {"viewport": {"width": 1280, "height": 720}}),
}
CONTRIBUTE = "fieldset.contribute button[value=save]"
expect = sync_api.expect
expect.set_options(timeout=15000)  # a busy computer


class Receiver:
	"""The plugin's side of the page: how the browser may change settings, and the answers on the TV."""

	def __init__(self, folder, monkeypatch):
		self.conf = folder / "channellistsupdate.conf"
		self.password = self.standby = False
		self.saves = 0
		self.lock = threading.Lock()
		save = wc.save_settings

		def counted(*args, **kwargs):
			save(*args, **kwargs)
			self.saves += 1
		monkeypatch.setattr(wc, "save_settings", counted)
		self.contribute(False)
		self.keys = wc.Keys()
		self.web = wc.WebConfig(str(self.conf), self.keys, satellites=lambda: SATS, transport=self.offline, auth=lambda secure: self.password,
			standby=lambda: self.standby, tuners=lambda: {"satellite"}, country=lambda: "NL")

	def offline(self, *_args, **_kwargs):
		raise up.UploadError("a test has no network")

	def contribute(self, on):
		self.conf.write_text(CONF % ("yes" if on else "no"), encoding="utf-8")

	def settings(self):
		return self.conf.read_text(encoding="utf-8")

	def question(self):
		"""What the TV asks now, None when it asks nothing."""
		with self.lock:
			return None if self.standby else self.web.pending.waiting()

	def answer(self, yes):
		question = self.question()
		with self.lock:
			self.web.confirm(question["id"], yes)


def openwebif(receiver):
	"""What OpenWebif and plugin.py do around the page: a server on a free port of this computer."""
	class Handler(http.server.BaseHTTPRequestHandler):
		def log_message(self, *args):
			pass

		def answer(self):
			url = urllib.parse.urlsplit(self.path)
			args = urllib.parse.parse_qs(url.query, keep_blank_values=True)
			if self.command == "POST":
				form = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
				for name, values in urllib.parse.parse_qs(form, keep_blank_values=True).items():
					args.setdefault(name, []).extend(values)
			status, headers, body = 404, [], b""
			if url.path.strip("/") == wc.PATH:
				given = {name: self.headers[name] for name in ("Host", "Origin", "Referer", "Cookie") if self.headers.get(name)}
				with receiver.lock:
					answer = receiver.web.handle(self.command, args, given, False)
					if isinstance(answer, wc.Work):  # the plugin does this in a thread
						answer = answer.then(answer.fn())
				status, headers, body = answer
			self.send_response(status)
			for name, value in headers:
				self.send_header(name, value)
			self.send_header("Content-Length", str(len(body)))
			self.end_headers()
			self.wfile.write(body)

		do_GET = do_POST = answer
	return http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)


@pytest.fixture
def receiver(tmp_path, monkeypatch):
	made = Receiver(tmp_path, monkeypatch)
	server = openwebif(made)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	made.base = "http://127.0.0.1:%d" % server.server_port
	made.page = "%s/%s" % (made.base, wc.PATH)
	yield made
	server.shutdown()
	server.server_close()


@pytest.fixture(scope="module")
def engines():
	"""engines(name) -> the browser, started once."""
	started = {}
	with sync_api.sync_playwright() as playwright:
		def engine(name):
			if name not in started:
				kind = getattr(playwright, name)
				if not os.path.exists(kind.executable_path):
					pytest.skip("needs the browser: playwright install " + name)
				started[name] = kind.launch()
			return started[name]
		yield engine
		for each in started.values():
			each.close()


@pytest.fixture(params=DEVICES)
def browser(request, engines):
	"""One phone or computer. Every error of the page and every request to somebody else fails the test."""
	engine, options = DEVICES[request.param]
	context = engines(engine).new_context(locale="en-GB", **options)
	yield context
	context.close()


@pytest.fixture
def page(browser, receiver):
	problems = []
	found = browser.new_page()
	found.on("pageerror", lambda error: problems.append("script: %s" % error))
	found.on("console", lambda said: problems.append(said.text) if said.type == "error" else None)
	found.on("request", lambda asked: None if asked.url.startswith(receiver.base) else problems.append("asks " + asked.url))
	yield found
	assert problems == []


def assert_it_fits(page):
	assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0, "the page is wider than the screen"


def switch_contributing_on(page, receiver):
	page.goto(receiver.page)
	page.locator("input[name=contribute]").check()
	page.locator(CONTRIBUTE).click()


def test_the_link_of_the_qr_code_opens_once_and_saves_once(page, browser, receiver):
	receiver.contribute(True)
	link = "%s?key=%s" % (receiver.page, receiver.keys.issue())
	page.goto(link)
	expect(page).to_have_url(receiver.page)  # the key leaves the address bar
	expect(page.get_by_text("the QR code screen is open on the TV")).to_be_visible()
	assert_it_fits(page)

	stranger = browser.browser.new_context()
	other = stranger.new_page()
	other.goto(link)
	expect(other.get_by_text("This link was already used.")).to_be_visible()
	stranger.close()

	page.locator("[name=region]").select_option("DE")
	page.locator("[name=name]").fill("other-name")
	page.locator(CONTRIBUTE).click()
	expect(page.locator(".msg").first).to_contain_text("Saved.")
	expect(page.get_by_text("This link no longer works")).to_be_visible()
	assert "region = DE" in receiver.settings() and "name = other-name" in receiver.settings()
	assert receiver.saves == 1


def test_yes_on_the_tv_applies_the_change_and_the_page_shows_it_by_itself(page, receiver):
	switch_contributing_on(page, receiver)
	expect(page.get_by_text("Look at the TV and choose Yes.")).to_be_visible()
	assert_it_fits(page)
	assert receiver.question()["lines"] and "contribute = no" in receiver.settings()
	receiver.answer(True)
	assert "contribute = yes" in receiver.settings()
	expect(page.get_by_text("Confirmed on the TV and applied.")).to_be_visible()  # nobody touches the page


def test_no_on_the_tv_changes_nothing(page, receiver):
	switch_contributing_on(page, receiver)
	expect(page.get_by_text("Look at the TV and choose Yes.")).to_be_visible()
	receiver.answer(False)
	page.goto(receiver.page)
	expect(page.get_by_text("Refused on the TV; nothing was changed.")).to_be_visible()
	assert "contribute = no" in receiver.settings()


def test_in_standby_the_question_waits_and_can_be_withdrawn(page, receiver):
	receiver.standby = True
	switch_contributing_on(page, receiver)
	expect(page.get_by_text("The receiver is in standby")).to_be_visible()
	assert receiver.question() is None
	page.locator("button[value=confirm_withdraw]").click()
	expect(page.get_by_text("Withdrawn; nothing was changed.")).to_be_visible()
	receiver.standby = False
	assert receiver.question() is None and "contribute = no" in receiver.settings()


def test_with_a_password_on_openwebif_a_change_is_saved_at_once(page, receiver):
	receiver.password = True
	switch_contributing_on(page, receiver)
	expect(page.locator(".msg").first).to_contain_text("Saved.")
	expect(page.get_by_text("OpenWebif authentication is on")).to_be_visible()
	assert "contribute = yes" in receiver.settings()


def test_a_wrong_value_is_marked_and_what_was_typed_stays(browser, receiver):
	"""Not through `page`: the answer is a 400, which a browser writes in its console as an error."""
	receiver.password = True
	page = browser.new_page()
	page.goto(receiver.page)
	page.locator("details.developers summary").click()
	field = page.locator("[name=sat_source]")
	field.fill("no source")
	page.locator("fieldset.advanced > button[value=save]").click()
	expect(page.get_by_text("Not saved:")).to_be_visible()
	expect(field).to_have_value("no source")
	expect(field).to_have_attribute("aria-invalid", "true")
	assert receiver.saves == 0


def test_a_form_of_another_site_is_refused(browser, receiver):
	"""A real browser sends the Origin itself: a page of somebody else that posts to the receiver changes nothing."""
	receiver.password = True
	page = browser.new_page()
	page.goto(receiver.page)
	page.route("http://elsewhere.example/", lambda route: route.fulfill(content_type="text/html", body=(
		'<form method="post" action="%s"><input name="action" value="save"><input name="region" value="DE"><button>Go</button></form>' % receiver.page)))
	page.goto("http://elsewhere.example/")
	with page.expect_response(receiver.page) as answer:
		page.get_by_role("button").click()
	assert answer.value.status == 403
	assert receiver.saves == 0 and "region = NL" in receiver.settings()


def test_another_host_name_is_refused(browser, receiver):
	"""A name on the internet that points at the receiver (DNS rebinding) does not get the page."""
	answer = browser.request.get(receiver.page, headers={"Host": "elsewhere.example"})
	assert answer.status == 403 and "Hotbird" not in answer.text()
