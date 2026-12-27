"""The switch "Send the channels too" on the TV: on the screen Contribute scans, where someone looks for it later, and with
a question when it is switched on there (the channels become public), as on the settings page without a login."""
import pytest

from test_plugin_stable import StackSession
from test_screen_names import openatv7  # noqa: F401  (fixture)
from test_web_confirm import Question

import layout


def keys(**v):
	return [key for _kind, key, _label in layout.rows("contribute", v)]


def test_the_switch_is_on_the_screen_contribute_scans():
	assert "services" in keys(contribute=True) and "services" not in keys(contribute=False)
	assert layout.descriptions("contribute", {"contribute": True})["services"] == layout.SERVICES_HINT


@pytest.fixture
def screen(openatv7, monkeypatch):  # noqa: F811
	def make(services, contribute="yes"):
		with open(openatv7.CONF, "w") as f:
			f.write("[upload]\nregion = NL\nservices = %s\n\n[plugin]\ncontribute = %s\n" % (services, contribute))
		out = openatv7.SubScreen(StackSession(), openatv7.Settings(), "contribute")
		out.session.current_dialog = out
		return out
	monkeypatch.setattr(openatv7, "MessageBox", Question)
	return make


def question(screen):
	shown = screen.session.current_dialog
	return shown if isinstance(shown, Question) else None


def test_switching_the_channels_on_asks_first(screen):
	s = screen("no")
	assert not question(s)
	s.c.services.value = True
	s.build()  # what a changed value does
	assert question(s).default is False and layout.SERVICES_HINT in question(s).text
	question(s).close(False)
	assert s.c.services.value is False and not question(s)
	s.c.services.value = True
	s.build()
	question(s).close(True)
	assert s.c.services.value is True and not question(s)
	s.build()
	assert not question(s)  # asked once
	s.c.services.value = False
	s.build()
	assert not question(s)  # switching off never asks


def test_what_was_chosen_on_the_consent_screen_or_the_phone_is_not_asked_again(openatv7, screen):  # noqa: F811
	s = screen("no", contribute="no")
	s.c.services.value = True  # on the consent screen, under the text that says what becomes public
	s.c.token.value = "x"
	s.consented(openatv7.CONSENT_ACCEPTED)
	assert s.c.contribute.value and not question(s)
	s = screen("no")
	with open(openatv7.CONF, "a") as f:  # saved on the phone while this screen is open
		f.write("scan_schedule = weekly\n")
	text = open(openatv7.CONF).read().replace("services = no", "services = yes")
	open(openatv7.CONF, "w").write(text)
	s.watch_conf()
	assert s.c.services.value and not question(s)
