"""The screens with a QR code: the report closes when its link has expired, and linking says that it was cancelled."""
import types

from test_receiver_web import Clock
from test_screen_names import openatv7  # noqa: F401  (fixture)


def report(plugin, monkeypatch, web):
	clock = Clock()
	monkeypatch.setattr(plugin, "web_keys", plugin.webconfig.Keys(clock=clock))
	monkeypatch.setattr(plugin, "web_registered", web)
	monkeypatch.setattr(plugin, "box_ip", lambda: "192.0.2.5")
	screen = plugin.ReportScreen(None, "https://github.com/x/y/issues/new", "## Self-test\n\n```\nOK    image: x\n```\n")
	closed = []
	screen.close = lambda *answer: closed.append(answer)
	return screen, clock, closed


def test_the_report_closes_when_its_link_has_expired(openatv7, monkeypatch):  # noqa: F811
	"""It can appear by itself after an update; it stayed over live TV with a QR code that no longer gave the report."""
	screen, clock, closed = report(openatv7, monkeypatch, web=True)
	screen.tick()
	clock.t += 599
	screen.tick()
	assert not closed
	clock.t += 2
	screen.tick()
	assert closed == [()]


def test_the_report_with_a_link_to_github_stays(openatv7, monkeypatch):  # noqa: F811
	screen, clock, closed = report(openatv7, monkeypatch, web=False)
	clock.t += 3600
	screen.tick()
	assert not closed


def test_the_code_for_the_phone_closes_when_its_link_has_expired(openatv7, monkeypatch):  # noqa: F811
	clock = Clock()
	monkeypatch.setattr(openatv7, "web_keys", openatv7.webconfig.Keys(clock=clock))
	monkeypatch.setattr(openatv7, "box_ip", lambda: "192.0.2.5")
	screen = openatv7.PhoneSetupScreen(None)
	closed = []
	screen.close = lambda *answer: closed.append(answer)
	clock.t += 540
	screen.tick()
	assert not closed and "1:00" in screen["status"].getText()
	clock.t += 60
	screen.tick()
	assert closed == [()]


def test_linking_says_that_the_sign_in_was_cancelled_on_the_page(openatv7, monkeypatch):  # noqa: F811
	screen = openatv7.LinkScreen(None, openatv7.Settings())
	signin = types.SimpleNamespace(snapshot=lambda: {"state": "idle", "message": "", "uri": "", "user_code": "", "login": "", "remaining": 0})
	monkeypatch.setattr(openatv7, "github_signin", signin)
	screen.signing_in = True
	screen["qr"].instance = None
	screen["code"].setText("WDJB-MJHT")
	screen.tick()
	assert screen["status"].getText() == "Sign-in cancelled." and screen["code"].getText() == ""


def test_the_code_for_the_phone_says_that_the_settings_were_saved_and_then_closes(openatv7, monkeypatch):  # noqa: F811
	"""The save ends the link at once; the screen closed in the same second and the text was never seen."""
	clock, now = Clock(), [100.0]
	keys = openatv7.webconfig.Keys(clock=clock)
	monkeypatch.setattr(openatv7, "web_keys", keys)
	monkeypatch.setattr(openatv7, "box_ip", lambda: "192.0.2.5")
	monkeypatch.setattr(openatv7, "conf_stamp", lambda: "before")
	monkeypatch.setattr(openatv7.time, "monotonic", lambda: now[0])
	screen = openatv7.PhoneSetupScreen(None)
	closed = []
	screen.close = lambda *answer: closed.append(answer)
	screen.tick()
	keys.revoke()
	monkeypatch.setattr(openatv7, "conf_stamp", lambda: "saved")
	for _second in range(4):
		screen.tick()
		assert not closed and "Settings saved from the phone" in screen["status"].getText()
		now[0] += 1
	now[0] += 2
	screen.tick()
	assert closed == [()]
