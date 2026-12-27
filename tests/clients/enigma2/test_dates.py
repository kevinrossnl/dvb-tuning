"""Dates on the TV and on the phone page: one notation per language (scanlogic.clock_day and clock_date), also for the
days that a file writes as 2026-12-23, and also on an image without the locale of the language."""
import locale
import time
import types

import pytest

from test_compat import full_enigma, load_plugin
from test_i18n import LANGUAGES  # finds the modules of the plugin

import changes
import layout
import scanlogic
import selftest

NOON = time.mktime((2026, 12, 23, 12, 34, 0, 0, 0, -1))
DOTS = "bg cs de et fi hr is lv mk nb nn no pl ro ru sk sl sq sr uk".split()  # lv: month first
DASHES = "ar da fy hu lt nl sv tr".split()  # hu, lt, sv: month first
MONTH_FIRST = "fa hu lt lv sv zh_CN zh_HK".split()


def expected(lang):
	"""(23 December, the same with the year) in a language."""
	sep = "." if lang in DOTS else "-" if lang in DASHES else "/"
	return (sep.join(("12", "23")), sep.join(("2026", "12", "23"))) if lang in MONTH_FIRST else (
		sep.join(("23", "12")), sep.join(("23", "12", "2026")))


@pytest.fixture(autouse=True)
def clock():
	before = dict(scanlogic.CLOCK)
	yield
	scanlogic.CLOCK.clear()
	scanlogic.CLOCK.update(before)


@pytest.fixture
def plugin(monkeypatch):
	"""The plugin on a box without a date format of its own; language(code) sets the language of the box."""
	made = load_plugin(monkeypatch, full_enigma())
	usage = types.SimpleNamespace(time=types.SimpleNamespace(short=types.SimpleNamespace(value="%H:%M")))
	monkeypatch.setattr(made, "config", types.SimpleNamespace(usage=usage), raising=False)

	def language(code):
		monkeypatch.setattr(made, "box_language", lambda: code)
		made.box_clock()
		scanlogic.CLOCK.clear()
		scanlogic.CLOCK.update(made.scanlogic.CLOCK)  # the modules of this test are other copies
	made.language = language
	return made


@pytest.fixture
def no_locales(monkeypatch):
	"""An image that has only the locale C."""
	real = locale.setlocale

	def only_c(category, name=None):
		if name not in (None, "C", ("C", None)):
			raise locale.Error("unsupported locale setting")
		return real(category, name)
	monkeypatch.setattr(locale, "setlocale", only_c)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_every_date_has_the_notation_of_the_language(plugin, no_locales, monkeypatch, tmp_path, lang):
	plugin.language(lang if "_" in lang else "%s_XX" % lang)
	day, with_year = expected(lang)
	c = {"generated": "2026-12-23", "summary": "x", "satellites": []}
	# the line What's new, its text (the phone page has the same) and the status lines
	assert plugin.whats_new_date(c) == day
	assert changes.summary_line(c) == "x (%s)" % day
	assert layout.list_date("2026-12-23") == layout.date_text(NOON) == day
	assert layout.when_text(NOON) == day + " 12:34"
	# the self-test: with the year, because the list of an image can be years old
	line = selftest.reads("/x", False, types.SimpleNamespace(isoformat=lambda: "2026-12-23"), "")
	assert layout.selftest_text(line).endswith("created " + with_year) and str(line).endswith("created 2026-12-23")
	run = selftest.last_runs({"scan": {"time": NOON, "ok": True, "message": "x"}})[0][2]
	assert layout.selftest_text(run) == "last scan: %s 12:34 OK - x" % with_year
	assert str(run) == "last scan: 2026-12-23 12:34 OK - x"


@pytest.mark.parametrize("code, day", [("en_US", "12/23"), ("en_GB", "23/12"), ("en_AU", "23/12"), ("", "23-12"), ("xx_XX", "23-12")],
	ids=["us", "gb", "au", "none", "unknown"])
def test_english_and_an_unknown_language(plugin, no_locales, code, day):
	plugin.language("de_DE")
	plugin.language(code)  # nothing of the language of before stays
	assert layout.date_text(NOON) == day


@pytest.mark.parametrize("date_format, day, with_year", [
	("%d.%m.%Y", "23.12", "23.12.2026"), ("%-d.%-m.%Y", "23.12", "23.12.2026"), ("%e.%m.%Y", "23.12", "23.12.2026"),
	("%a %e.%b %Y", "23.12", "23.12.2026"), ("%d. %b %Y", "23.12", "23.12.2026"), ("%d. %m. %Y", "23.12", "23.12.2026"),
	("%d/%m/%y", "23/12", "23/12/2026"), ("%m/%d/%Y", "12/23", "12/23/2026"), ("%Oy/%Om/%Od", "12/23", "2026/12/23"),
	("%Y-%m-%d", "12-23", "2026-12-23"), ("%Y.%m.%d.", "12.23", "2026.12.23"), ("%Y年%m月%d日", "12/23", "2026/12/23"),
	("%m-%d", "12-23", "12-23-2026")])
def test_the_formats_of_the_locales(date_format, day, with_year):
	scanlogic.set_clock(*scanlogic.clock_from_formats("%H:%M", date_format))
	assert scanlogic.clock_day("2026-12-23") == day == scanlogic.clock_date(NOON)
	assert scanlogic.clock_day("2026-12-23", year=True) == with_year


@pytest.mark.parametrize("text", ["", None, 5, "x", "2026-13-01", "2026-12", "2026-02-30"])
def test_a_text_that_is_no_date(text):
	assert scanlogic.clock_day(text) == "" == layout.list_date(text)


def test_a_change_of_the_language_changes_the_dates(monkeypatch):
	"""The texts follow at once; the dates on the phone page did only after the plugin was opened on the TV."""
	callbacks = []
	monkeypatch.setitem(__import__("sys").modules, "Components.Language", types.SimpleNamespace(
		language=types.SimpleNamespace(addCallback=callbacks.append, getLanguage=lambda: None)))
	import i18n
	seen = []
	i18n.follow_enigma2(lambda: seen.append(True))
	callbacks[0]()
	assert seen == [True]


def test_without_a_language_the_locale_of_the_process_counts(plugin, monkeypatch):
	monkeypatch.setattr(locale, "setlocale", lambda category, name=None: name or "de_DE.UTF-8")
	monkeypatch.setattr(locale, "nl_langinfo", lambda item: "%d.%m.%Y" if item == locale.D_FMT else "%T")
	plugin.language("")
	assert layout.date_text(NOON) == "23.12"
