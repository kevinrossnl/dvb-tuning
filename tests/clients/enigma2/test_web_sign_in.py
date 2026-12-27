"""Sign in with GitHub from the TV or the settings page: cancelling, starting again, and settings that are saved while a
sign-in ends."""
import threading
import types

import pytest

from test_receiver import TOKEN
from test_receiver_web import FakeGitHub, body, box, browser, confirm_box, full_form, up, wc  # noqa: F401  (box: fixture)


@pytest.fixture
def signin(box):
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.test"), sections)
	box["web"].github = wc.GitHubSignIn(str(box["conf"]), transport=FakeGitHub([None, None]), sleep=lambda seconds: None)
	return box["web"].github


def start(signin):
	threads = []
	assert signin.start(lambda fn, *args: threads.append(lambda: fn(*args)))
	return threads


def test_a_new_sign_in_right_after_cancelling_gets_its_own_code(box, signin):
	"""GitHub is asked every 5 seconds or more, and only then the cancelled sign-in ended: until then the screen showed the
	old code again, and after it "sign-in cancelled"."""
	first = start(signin)[0]
	second = []

	def closed_and_opened_again(_seconds):
		signin.sleep = lambda seconds: None
		signin.cancel()
		assert signin.snapshot()["state"] == "idle" and signin.snapshot()["user_code"] == ""
		second.extend(start(signin))
	signin.sleep = closed_and_opened_again
	first()
	assert len(second) == 1 and signin.snapshot()["state"] == "starting"  # the first one ended without a word
	assert box["token"].read_text() == TOKEN
	second[0]()
	assert signin.snapshot()["state"] == "done" and box["token"].read_text() == "gho_newtoken\n"


def test_a_sign_in_that_is_cancelled_while_github_answers_saves_no_token(box, signin, monkeypatch):
	real = up.github_user

	def cancelled_meanwhile(token, transport):
		signin.cancel()
		return real(token, transport)
	monkeypatch.setattr(up, "github_user", cancelled_meanwhile)
	start(signin)[0]()
	assert signin.snapshot()["state"] == "idle" and box["token"].read_text() == TOKEN


def test_a_failure_after_cancelling_is_not_shown(signin):
	signin.transport = FakeGitHub(["access_denied"])
	run = start(signin)[0]
	signin.cancel()
	run()
	assert signin.snapshot()["state"] == "idle"


def test_a_sign_in_does_not_undo_a_save_at_the_same_moment(box, signin, monkeypatch):
	"""The thread read all settings and wrote them back: a save of the TV or the page in between was lost."""
	real = wc.load_settings
	saving = []

	def slow_load(conf):
		out = real(conf)
		if threading.current_thread() is not threading.main_thread() and not saving:
			def save():  # the TV saves between reading and writing of the sign-in
				with wc.SETTINGS_LOCK:
					s, sections = real(conf)
					wc.save_settings(conf, dict(s, name="from-the-tv"), sections)
			saving.append(threading.Timer(0, save))
			saving[0].start()
			saving[0].join(0.3)
		return out
	run = start(signin)[0]
	monkeypatch.setattr(wc, "load_settings", slow_load)
	thread = threading.Thread(target=run)
	thread.start()
	thread.join(10)
	saving[0].join(10)
	s, _sections = up.load_config(str(box["conf"]))
	assert s["name"] == "from-the-tv" and s["fork_owner"] == "octo-anna" and box["token"].read_text() == "gho_newtoken\n"


def test_without_a_login_the_code_of_a_running_sign_in_stays_on_the_tv(box, signin):
	"""Any device on the network can open the page then: the first who enters the code links the receiver to an account of
	their own, and anyone could cancel it."""
	confirm_box(box)
	box["web"].github = signin
	start(signin)
	with signin.lock:
		signin.state, signin.user_code, signin.uri, signin.expires = "waiting", "WDJB-MJHT", "https://github.com/login/device", signin.clock() + 900
	text = body(browser(box).request("GET", {}))[2]
	assert "WDJB-MJHT" not in text and "github_cancel" not in text and "Sign in with GitHub" in text
	csrf = browser(box).web.form_token(browser(box).cookie.split("=", 1)[1])
	status, _headers, text = body(browser(box).request("POST", {"action": ["github_cancel"], "csrf": [csrf]}))
	assert status == 403 and signin.snapshot()["state"] == "waiting" and "start it on the TV instead" in text
	box["web"].auth = lambda secure: True  # with a login: as before
	assert "WDJB-MJHT" in body(browser(box).request("GET", {}))[2]
	assert body(browser(box).request("POST", {"action": ["github_cancel"], "csrf": [csrf]}))[0] == 200
	assert signin.snapshot()["state"] == "idle"
