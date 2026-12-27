"""The settings as designed in December 2026: four parts on the main screen, the first question when the plugin is
opened, one consent screen, linking in one step (the token never readable on the TV), honest texts while the project is
not public, "Catch up a missed time" for both windows, the workflow permission asked by default, and times and dates
in the notation of the box."""
import os
import types

import pytest

from test_compat import full_enigma, load_plugin
from test_receiver import PLUGIN
from test_setup_ux import Element, MODEL, tv, write_conf  # noqa: F401  (tv: fixture)
from test_screen_names import openatv7  # noqa: F401  (fixture)

import layout  # noqa: E402  (path set by test_setup_ux)
import scanlogic  # noqa: E402

TOKEN_VALUE = "ghp_secretTokenValue123"


@pytest.fixture(autouse=True)
def default_clock():
	before = dict(scanlogic.CLOCK)
	yield
	scanlogic.CLOCK.update(before)


# --- the token on the TV ------------------------------------------------------------------------------------------

class FakeText:
	"""enigma2's ConfigText as far as the list uses it."""

	def __init__(self, default="", fixed_size=False):
		self.value = default

	def getMulti(self, selected):
		return ("mtext"[1 - selected:], self.value + ("\u00a0" if selected else ""), [len(self.value)])

	def onSelect(self, session):
		pass


class FakePassword(FakeText):
	"""enigma2's ConfigPassword: shows the text while the field is selected."""

	def __init__(self, default="", fixed_size=False):
		FakeText.__init__(self, default, fixed_size)
		self.hidden = True

	def getMulti(self, selected):
		mtext, text, mark = FakeText.getMulti(self, selected)
		return (mtext, "*" * len(text) if self.hidden else text, mark)

	def onSelect(self, session):
		self.hidden = False


def test_the_token_is_never_shown_readable_on_the_tv(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	element = plugin.masked_token_class(FakePassword, FakeText)(default=TOKEN_VALUE)
	for selected in (False, True):
		assert TOKEN_VALUE[:4] not in element.getMulti(selected)[1]
	element.onSelect(None)  # selecting the line: enigma2's own password field shows the text then
	for selected in (False, True):
		shown = element.getMulti(selected)[1]
		assert set(shown) <= {"\u2022", "\u00a0"} and shown.count("\u2022") == len(TOKEN_VALUE), shown
	assert TOKEN_VALUE not in element.getHTML("token")
	assert element.value == TOKEN_VALUE  # saved as it is


def test_the_token_field_never_opens_the_virtual_keyboard():
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	sub = plugin[plugin.index("class SubScreen("):plugin.index("class ConsentScreen(")]
	assert sub.count('if self.current_key() == "token":') == 2  # OK and the TEXT key
	assert "c.token = masked_token_class(ConfigPassword, ConfigText)(" in plugin
	assert layout.rows("token", {}) == [("field", "token", "Access token")]
	assert "never shown" in layout.descriptions("token", {})["token"]


def test_settings_use_the_masked_token(tv):
	write_conf(tv, "[upload]\nregion = NL\n")
	settings = tv.Settings()
	assert type(settings.c.token).__name__ == "MaskedToken"


# --- consent and linking -------------------------------------------------------------------------------------------

def screen_with(plugin, contribute, shown, token=""):
	opened = []
	c = types.SimpleNamespace(contribute=types.SimpleNamespace(value=contribute), token=types.SimpleNamespace(value=token))
	screen = types.SimpleNamespace(c=c, shown_contribute=shown, is_open=True, part="contribute", settings="settings",
		session=types.SimpleNamespace(openWithCallback=lambda *a, **k: opened.append(a)))
	return screen, opened


def test_switching_contribute_on_opens_the_consent_first_and_stays_off_until_agreed(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	screen, opened = screen_with(plugin, True, False)
	screen.consented = "answer"
	assert plugin.SubScreen.ask_consent(screen) is True
	assert screen.c.contribute.value is False and opened[0][1] is plugin.ConsentScreen
	# already on when the screen opened: no consent again
	screen, opened = screen_with(plugin, True, True)
	screen.consented = "answer"
	assert plugin.SubScreen.ask_consent(screen) is False and not opened


def test_agreeing_links_when_not_linked_and_cancel_leaves_it_off(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	screen, opened = screen_with(plugin, False, False)
	linked, built = [], []
	screen.build = lambda: built.append(True)
	screen.link = lambda step=False: linked.append(step)
	plugin.SubScreen.consented(screen, False)
	assert screen.c.contribute.value is False and not linked
	plugin.SubScreen.consented(screen, plugin.CONSENT_ACCEPTED)
	assert screen.c.contribute.value is True and linked == [True]
	screen, opened = screen_with(plugin, False, False, token=TOKEN_VALUE)
	screen.build, screen.link = (lambda: None), (lambda step=False: linked.append("again"))
	plugin.SubScreen.consented(screen, plugin.CONSENT_ACCEPTED)
	assert linked == [True]  # a saved token is used again: no second step


def test_a_long_exit_on_the_consent_screen_is_never_consent(monkeypatch):
	"""ConfigListScreen maps a long EXIT to closeRecursive, which closes with True: consented(True) switched
	contributing on without GREEN (and without the dish sizes)."""
	plugin = load_plugin(monkeypatch, full_enigma())
	closed = []
	consent = types.SimpleNamespace(close=lambda *a: closed.append(a))
	consent.cancel = lambda: plugin.ConsentScreen.cancel(consent)
	plugin.ConsentScreen.closeRecursive(consent)
	assert closed == [(False,)]
	screen, opened = screen_with(plugin, False, False)
	linked = []
	screen.build, screen.link = (lambda: None), (lambda step=False: linked.append(step))
	plugin.SubScreen.consented(screen, True)  # what closeRecursive of ConfigListScreen sends
	assert screen.c.contribute.value is False and not linked
	plugin.SubScreen.consented(screen, plugin.CONSENT_ACCEPTED)
	assert screen.c.contribute.value is True and linked == [True]


def test_consent_text_says_when_what_is_public_and_what_never():
	text = layout.consent_text({"scan_schedule": "weekly", "source": "scan"}, 6, (3, 30))
	assert text.startswith("Every Sunday around 03:30, in standby:")
	assert "the receiver checks the known transponders (about 25 min)" in text
	assert "Public: your GitHub name, the name and country of the receiver" in text
	assert "Never: what you watch, recordings, favourites, your IP address." in text
	assert layout.QUICK_NEW_POINT in text and layout.CONSENT_PROVIDERS in text.split("\n")[-2]
	full = layout.consent_text({"scan_schedule": "weekly", "source": "full"}, 6, (3, 30))
	assert layout.QUICK_NEW_POINT not in full and layout.CONSENT_PROVIDERS in full
	none = layout.consent_text({"scan_schedule": "off", "source": "lamedb"}, 0, (1, 0))
	assert none.startswith("Only when you start it:") and layout.CONSENT_PROVIDERS not in none


@pytest.mark.parametrize("total,ticked,minutes", [(0, 0, 25), (1, 0, 10), (2, 0, 15), (4, 0, 25), (4, 1, 10), (8, 0, 50)])
def test_the_time_of_the_quick_scan_goes_by_the_satellites_it_checks(total, ticked, minutes):
	v = {"source": "scan", "satellites": [(i, "S") for i in range(total)], "ticked": list(range(ticked))}
	assert "(about %d min)" % minutes in layout.consent_text(v, 6, (3, 30))
	assert "Quick: about %d minutes" % minutes in layout.descriptions("scan", v)["source"]


def test_consent_shows_the_box_model_as_name(tv):
	write_conf(tv, "[upload]\nregion = NL\n")
	settings = tv.Settings()
	assert settings.c.name.value == MODEL  # never a person's name


def test_without_a_link_contributing_stays_off(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	screen, _opened = screen_with(plugin, True, True)
	shown = []
	screen.build = lambda: None
	screen.show_state = lambda text=None: shown.append(text)
	monkeypatch.setattr(plugin, "conf_stamp", lambda: 1)
	screen.stamp = 1
	plugin.SubScreen.linked(screen)
	assert screen.c.contribute.value is False and shown == ["Not linked: contributing stays off."]


def test_the_workflow_permission_is_asked_only_with_updating_the_fork_on(monkeypatch):
	"""A new user links with public_repo only; "workflow" only with sync_fork on."""
	from test_setup_ux import up
	assert up.github_scope({}) == "public_repo" == up.github_scope({"sync_fork": False})
	assert up.github_scope({"sync_fork": True}) == "public_repo workflow"
	assert up.DEFAULTS["sync_fork"] is False and up.normalize({})["sync_fork"] is False
	assert up.normalize({"sync_fork": "yes"})["sync_fork"] is True  # a saved choice stays


def test_a_saved_choice_for_updating_the_fork_is_kept(tv):
	write_conf(tv, "[upload]\nregion = NL\nsync_fork = yes\n")
	settings = tv.Settings()
	assert settings.c.sync_fork.value is True and settings.collect()[0]["sync_fork"] is True
	write_conf(tv, "[upload]\nregion = NL\n")
	assert tv.Settings().c.sync_fork.value is False


def test_switching_on_updating_the_fork_asks_to_link_again(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(plugin.MessageBox, "TYPE_YESNO", 0, raising=False)
	opened, closed = [], []
	c = types.SimpleNamespace(sync_fork=types.SimpleNamespace(value=True), token=types.SimpleNamespace(value=TOKEN_VALUE))
	settings = types.SimpleNamespace(loaded={"sync_fork": False}, save=lambda force=False: None)
	screen = types.SimpleNamespace(c=c, settings=settings, keep=False, is_open=True, close=lambda *a: closed.append(a),
		session=types.SimpleNamespace(openWithCallback=lambda cb, *a, **k: opened.append((cb, a))))
	screen.ask_relink = lambda: plugin.SubScreen.ask_relink(screen)
	plugin.SubScreen.keySave(screen)
	assert opened and "link again now?" in opened[0][1][1] and not closed
	opened[0][0](True)
	assert opened[1][1][0] is plugin.LinkScreen and opened[1][1][3] is True  # sync_fork: the sign-in asks for workflow
	# already on, or not linked: no question
	settings.loaded = {"sync_fork": True}
	opened.clear()
	plugin.SubScreen.keySave(screen)
	assert not opened and closed


def test_the_link_note_names_workflow_only_with_updating_the_fork_on():
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "_(LINK_NOTE if workflow else LINK_NOTE_PLAIN)" in plugin
	assert "workflow" not in plugin[plugin.index("LINK_NOTE_PLAIN = "):plugin.index("LINK_NOTE = ")]


# --- a list that can not be found --------------------------------------------------------------------------------

def test_the_advice_fits_the_error():
	assert "No automatic update planned" in layout.status_lines({}, "main", False, next_update=None)
	text = ("alice/x: satellites.xml: not found (404) (without a token only a public repository can be read)")
	assert layout.advice("FAIL", "repository", text) == "The project's list may be wrong for now; wait for the next version."
	assert layout.advice("FAIL", "repository", "could not reach api.github.com") == "Check the network connection of the receiver."
	assert "link again" in layout.advice("FAIL", "repository", "owner/repo: the server did not accept the access token (401)")


def test_the_self_test_screen_explains_a_list_that_is_not_there(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	text = plugin.selftest_screen([("FAIL", "repository", "owner/repo: satellites.xml: not found (404)"
		" (without a token only a public repository can be read)")])
	assert "wait for the next version" in text and "Check the network connection" not in text
	assert "repository not found or private" in text.split("\n")[0]  # the reason in words of the box, not the tool's


def test_the_honest_line_after_an_update():
	state = {"satellites": {"installed_sha": "x", "satellites": 200, "time": 1}}
	assert layout.next_update_line(state, True, "21-12 04:15") == "Next automatic update: 21-12 04:15"
	assert layout.next_update_line({}, False, "21-12 04:15") == "Not updated yet; next check: 21-12 04:15"
	failed = {"satellites": {"ok": False, "time": 1}}  # tried, but nothing was installed (the project is private)
	assert layout.next_update_line(failed, False, "21-12 04:15") == "Not updated yet; next check: 21-12 04:15"


# --- one "Catch up a missed time" ----------------------------------------------------------------------------------

def test_catch_up_writes_both_windows_and_keeps_an_own_setting(tv):
	write_conf(tv, "[upload]\nregion = NL\n\n[scan]\nwindow = 60\n\n[satellites]\nwindow = 60\n")
	settings = tv.Settings()
	assert settings.c.catch_up.value == "60" and "own" not in settings.c.catch_up.choices
	settings.c.catch_up.value = "120"
	_s, sections = settings.collect()
	assert sections["scan"]["window"] == "120" and sections["satellites"]["window"] == "120"
	write_conf(tv, "[upload]\nregion = NL\n\n[scan]\nwindow = 30\n\n[satellites]\nwindow = 60\n")
	settings = tv.Settings()
	assert settings.c.catch_up.value == "own" and "own" in settings.c.catch_up.choices
	_s, sections = settings.collect()
	assert sections["scan"]["window"] == "30" and sections["satellites"]["window"] == "60"
	assert layout.window_label(0) == "Always" and layout.window_label(60) == "only within 60 min"


# --- the notation of the box ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("time_format, date_format, hm, when", [
	("%H:%M", "%d.%m.%Y", "03:30", "%d.%m %H:%M"),
	("%-I:%M%p", "%m/%d/%Y", "3:30 AM", "%m/%d %-I:%M %p"),
	("%H:%M", "%d-%m-%Y", "03:30", "%d-%m %H:%M"),
])
def test_times_and_dates_follow_the_box(time_format, date_format, hm, when):
	import time as t
	scanlogic.set_clock(*scanlogic.clock_from_formats(time_format, date_format))
	assert scanlogic.clock_hm((3, 30)) == hm
	stamp = t.mktime((2026, 12, 21, 4, 15, 0, 0, 0, -1))
	assert layout.when_text(stamp) == t.strftime(when, t.localtime(stamp))
	assert hm in layout.consent_text({"scan_schedule": "daily", "source": "scan"}, 0, (3, 30))
	assert scanlogic.chance_text((stamp, stamp + 3600)).endswith(t.strftime(when.split(" ", 1)[1], t.localtime(stamp + 3600)))


def test_the_box_notation_comes_from_enigma2(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	usage = types.SimpleNamespace(time=types.SimpleNamespace(short=types.SimpleNamespace(value="%-I:%M%p")),
		date=types.SimpleNamespace(short=types.SimpleNamespace(value="%m/%d/%Y")))
	monkeypatch.setattr(plugin, "config", types.SimpleNamespace(usage=usage), raising=False)
	plugin.box_clock()
	assert plugin.scanlogic.CLOCK == {"time": "%-I:%M %p", "date": "%m/%d", "year": "last"}  # the plugin's own copy of the module


# --- leftovers seen on the box (design chapter 7) ------------------------------------------------------------------

def test_no_empty_colour_buttons_and_the_number_help_out_of_the_list(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())

	class Widget:
		def __init__(self):
			self.text, self.visible = "", True

		def setText(self, text):
			self.text = text

		def show(self):
			self.visible = True

		def hide(self):
			self.visible = False
	screen = {"key_" + c: Widget() for c in layout.COLORS}
	plugin.set_buttons(screen, layout.buttons("contribute", False))
	assert [screen["key_" + c].visible for c in layout.COLORS] == [True, True, False, False]
	monkeypatch.setattr(plugin, "scale", lambda: 1.0)
	assert '<widget name="HelpWindow"' in plugin.skin()
	assert 'name="key_yellow"' in plugin.skin() and "#7a6200" in plugin.skin()


def test_layout_hooks_are_bound_methods():
	"""enigma2 exec()s an onLayoutFinish entry that is not a bound method (Screen.createGUIScreen): a lambda or a
	guarded() function there made the main screen fail to open on the box."""
	import re
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	hooks = re.findall(r"onLayoutFinish\.append\(([^)]*)\)", plugin)
	assert hooks and all(re.fullmatch(r"self\.\w+", h) for h in hooks), hooks


def test_without_an_own_date_format_the_language_of_the_box_decides(monkeypatch):
	"""OpenATV's default date format is the US order for most languages (also Dutch); while the user did not choose
	one, the plugin takes the date order of the language of the box (Dutch: day-month)."""
	plugin = load_plugin(monkeypatch, full_enigma())
	usage = types.SimpleNamespace(time=types.SimpleNamespace(short=types.SimpleNamespace(value="%H:%M")),
		date=types.SimpleNamespace(layout=types.SimpleNamespace(value="%A+%m=%d#%Y", saved_value=None),
		noDayNoYear=types.SimpleNamespace(value="%m/%d")))
	monkeypatch.setattr(plugin, "config", types.SimpleNamespace(usage=usage), raising=False)
	monkeypatch.setattr(plugin, "locale_formats", lambda language: ("%T", "%d-%m-%y") if language == "nl_NL" else ("", ""))
	monkeypatch.setattr(plugin, "box_language", lambda: "nl_NL")
	plugin.box_clock()
	assert plugin.scanlogic.CLOCK == {"time": "%H:%M", "date": "%d-%m", "year": "last"}
	usage.date.layout.saved_value = "%A+%m=%d#%Y"  # chosen in the settings of the image: that one
	plugin.box_clock()
	assert plugin.scanlogic.CLOCK["date"] == "%m/%d"


def test_leaving_a_screen_opened_from_a_line_only_undoes_its_own_values(tv):
	write_conf(tv, "[upload]\nregion = NL\n")
	settings = tv.Settings()
	settings.c.contribute.value = True  # switched on in Contribute scans, not saved yet
	settings.c.token.value = "typed"
	assert settings.changed("token") and settings.changed("contribute")
	settings.revert("token")  # No in the token screen
	assert settings.c.token.value == "" and settings.c.contribute.value is True
	assert not settings.changed("token") and settings.changed("contribute")


def test_typing_in_a_text_field_does_not_rebuild_the_list(openatv7, monkeypatch):  # noqa: F811
	"""Each key in a text field called the rebuild of the list; the field was then selected anew and the next key
	replaced the whole text (seen on the box with the token: one character left)."""
	class Text(type(openatv7.Settings().c.name)):
		pass
	monkeypatch.setattr(openatv7, "ConfigText", Text)
	settings = openatv7.Settings()
	screen = openatv7.SubScreen(None, settings, "contribute")
	built = []
	monkeypatch.setattr(screen, "build", lambda *a: built.append(a))
	for element, times in ((settings.c.name, 0), (settings.c.services, 1)):
		monkeypatch.setattr(screen["config"], "getCurrent", lambda element=element: ("label", element))
		screen.entry_changed()
		assert len(built) == times
