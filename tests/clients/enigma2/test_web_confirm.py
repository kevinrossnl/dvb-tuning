"""The settings page inside the plugin: the question on the TV for a change that waits (WebConfirm), and the answer to a
request (render_page), also when something fails after the work in a thread."""
import types

import pytest

from test_plugin_stable import StackSession
from test_receiver_web import body, box, browser, confirm_box, full_form, post, save_without_key, up  # noqa: F401  (box: fixture)
from test_robustness import SyncDeferred, plugin  # noqa: F401  (plugin: fixture)


class Question:
	"""enigma2's MessageBox: closed by the plugin or by an answer."""
	TYPE_YESNO, TYPE_INFO, TYPE_ERROR = 0, 1, 3

	def __init__(self, session, text, kind, default=True, timeout=-1):
		self.session, self.text, self.default, self.timeout, self.closed = session, text, default, timeout, 0

	def close(self, *answer):
		self.closed += 1
		self.session.close_current()
		self.callback(*answer)


@pytest.fixture
def tv(plugin, box, monkeypatch):  # noqa: F811
	clock, _pokes = confirm_box(box)
	monkeypatch.setattr(plugin, "MessageBox", Question)
	monkeypatch.setattr(plugin, "web", box["web"])
	monkeypatch.setattr(plugin.time, "monotonic", clock)
	standby = [False]
	monkeypatch.setattr(plugin, "in_standby", lambda: standby[0])
	confirm = plugin.WebConfirm()
	session = StackSession()
	confirm.start(session)
	box["web"].on_pending = confirm.poke

	def save(**change):
		save_without_key(box, **change)
		confirm.check()  # what the timer of poke() does
		return session.current_dialog if isinstance(session.current_dialog, Question) else None
	return types.SimpleNamespace(save=save, confirm=confirm, session=session, clock=clock, standby=standby, web=box["web"],
		upstream=lambda: up.load_config(str(box["conf"]))[0]["upstream"], page=lambda: body(browser(box).request("GET", {}))[2])


def test_yes_on_the_tv_applies_the_change(tv):
	question = tv.save(upstream="someone/else")
	assert "Upstream repository: tester/dvbgen -> someone/else" in question.text
	assert question.default is False and question.timeout == 300
	assert tv.upstream() == "tester/dvbgen"
	question.close(True)
	assert tv.upstream() == "someone/else" and tv.confirm.dialog is None
	tv.confirm.check()
	assert tv.session.current_dialog is tv.session.previous  # asked once


def test_no_on_the_tv_changes_nothing(tv):
	tv.save(upstream="someone/else").close(False)
	assert tv.upstream() == "tester/dvbgen" and "Refused on the TV; nothing was changed." in tv.page()


def test_a_question_that_nobody_answers_expires(tv):
	question = tv.save(upstream="someone/else")
	tv.clock.t += 299.5
	question.close(False)  # its timeout: the default
	assert tv.upstream() == "tester/dvbgen"
	page = tv.page()
	assert "Not confirmed in time" in page and "Refused" not in page


def test_a_question_about_a_change_that_expired_is_closed(tv):
	question = tv.save(upstream="someone/else")
	tv.clock.t += 301
	tv.confirm.check()
	assert question.closed == 1 and tv.session.current_dialog is tv.session.previous and tv.upstream() == "tester/dvbgen"
	assert "Not confirmed in time" in tv.page()


def test_a_newer_change_replaces_the_question(tv):
	first = tv.save(upstream="one/else")
	second = tv.save(upstream="two/else")
	assert first.closed == 1 and second is not first and "two/else" in second.text
	second.close(True)
	assert tv.upstream() == "two/else"


def test_the_question_waits_until_the_receiver_leaves_standby(tv):
	tv.standby[0] = True
	assert tv.save(upstream="someone/else") is None
	tv.clock.t += 60
	tv.standby[0] = False
	tv.confirm.check()
	question = tv.session.current_dialog
	assert isinstance(question, Question) and question.timeout == 240
	question.close(True)
	assert tv.upstream() == "someone/else"


def test_a_save_that_fails_after_yes_does_not_reach_enigma2(tv, monkeypatch, capsys):
	question = tv.save(upstream="someone/else")
	monkeypatch.setattr(up, "write_private", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device")))
	question.close(True)
	assert "No space left on device" in capsys.readouterr().out and tv.upstream() == "tester/dvbgen"


# --- the outcome of the last change on the page --------------------------------------------------------------------

def test_the_outcome_of_a_change_goes_with_the_next_save(tv):
	"""The page showed "Saved." and "Refused on the TV; nothing was changed." together, until enigma2 restarted."""
	tv.save(upstream="someone/else").close(False)
	assert "Refused on the TV" in tv.page()
	tv.save(time="05:10")
	assert "Refused on the TV" not in tv.page()


@pytest.mark.parametrize("action", ["forget", "github"])
def test_the_outcome_of_a_change_goes_with_every_other_save(tv, box, action):  # noqa: F811
	"""Also with "The token was removed." and with what a sign-in saves first."""
	tv.save(upstream="someone/else").close(False)
	assert "Refused on the TV" in tv.page()
	if action == "github":
		box["web"].github = types.SimpleNamespace(start=lambda *a, **k: None, snapshot=lambda: {"state": "idle"})
	page = body(post(box, **full_form(box, action=action)))[2]
	assert "Refused on the TV" not in page and ("The token was removed." in page) == (action == "forget")
	assert "Refused on the TV" not in tv.page()


def test_the_outcome_of_a_change_goes_after_a_while(tv):
	tv.save(upstream="someone/else").close(True)
	assert "Confirmed on the TV and applied." in tv.page()
	tv.clock.t += 301
	assert "Confirmed on the TV" not in tv.page()


# --- a request ------------------------------------------------------------------------------------------------------

class Request:
	def __init__(self, method="GET", args=None, host="10.20.30.2"):
		self.method, self.args, self.host = method.encode(), args or {}, host
		self.cookies, self.headers, self.written, self.status, self.finished = [], {}, b"", None, 0

	def getHeader(self, name):
		return self.host if name == "host" else None

	def isSecure(self):
		return False

	def notifyFinish(self):
		return types.SimpleNamespace(addErrback=lambda fn: setattr(self, "gone", fn))

	def setResponseCode(self, status):
		self.status = status

	def setHeader(self, name, value):
		self.headers[name] = value

	def write(self, data):
		self.written += data

	def finish(self):
		self.finished += 1


@pytest.fixture
def render(plugin, monkeypatch):
	def run(work, request):
		web = types.SimpleNamespace(handle=lambda *a: work, respond=lambda status, text: (status, [], text.encode()))
		monkeypatch.setattr(plugin, "web", web)
		monkeypatch.setattr(plugin.threads, "deferToThread", lambda fn: SyncDeferred(fn), raising=False)
		return plugin.render_page(request, "later")
	return run


def test_an_error_after_the_work_in_the_thread_still_answers_the_browser(plugin, render):
	"""The browser waited for ever: only an error of the work itself was answered."""
	for work in (plugin.webconfig.Work(lambda: 1, lambda result: 1 / 0), plugin.webconfig.Work(lambda: 1 / 0, None)):
		request = Request()
		assert render(work, request) == "later"
		assert request.finished == 1 and request.status == 500 and b"division by zero" in request.written


def test_the_answer_of_the_work_goes_to_the_browser(plugin, render):
	request = Request()
	render(plugin.webconfig.Work(lambda: 41, lambda result: (200, [("X-Test", "1")], b"%d" % (result + 1))), request)
	assert (request.status, request.written, request.finished, request.headers) == (200, b"42", 1, {"X-Test": "1"})


def test_a_page_without_work_is_the_answer_itself(plugin, box, monkeypatch):  # noqa: F811
	monkeypatch.setattr(plugin, "web", box["web"])
	request = Request()
	page = plugin.render_page(request, "later")
	assert request.status == 200 and b"Channel Lists Update" in page and request.cookies and not request.finished
	request = Request(host="evil.example")
	plugin.render_page(request, "later")
	assert request.status == 403


def test_the_page_is_registered_in_openwebif_with_its_title(plugin, monkeypatch):
	"""OpenWebif puts a child with a title and a version in its menu Extras."""
	import sys
	children = []
	name = "Plugins.Extensions.WebInterface.WebChilds.Toplevel"
	for module in ("Plugins.Extensions", "Plugins.Extensions.WebInterface", "Plugins.Extensions.WebInterface.WebChilds"):
		monkeypatch.setitem(sys.modules, module, types.ModuleType(module))
	monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(addExternalChild=lambda child: children.append(child) or True))
	web = types.ModuleType("twisted.web")
	web.resource, web.server = types.SimpleNamespace(Resource=object), types.SimpleNamespace(NOT_DONE_YET=1)
	monkeypatch.setitem(sys.modules, "twisted.web", web)
	assert plugin.register_web() is True
	path, page, title, version, in_menu = children[0]
	assert (path, title, version, in_menu) == ("channellistsupdate", "Channel Lists Update", up.package_version(), True)
	monkeypatch.setattr(plugin, "render_page", lambda request, later: (request, later))
	assert page.render("request") == ("request", 1) and page.isLeaf
