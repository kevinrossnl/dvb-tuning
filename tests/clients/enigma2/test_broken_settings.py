"""A settings file that can not be read (damaged, or written by a newer version): the plugin goes on with the default
settings, but the file and the token stay on the receiver, and the plugin says so."""
import os

import pytest

from test_language_packs import Session, box  # noqa: F401 (fixture)
from test_screen_names import openatv7  # noqa: F401 (fixture)
from test_setup_ux import tv  # noqa: F401 (fixture)

BROKEN = {
	"half-a-line": b"[upload]\nregion = NL\nname = example\n[satellites\nschedule = daily\n",
	"no-text": b"[satellites]\nschedule = daily\n\xff\xfe\x00\n",
	"newer-version": b"[upload]\nconfig_version = 2\nregion = NL\n[satellites]\nschedule = daily\n",
}
TOKEN = "example-no-token\n"


def broken_box(p, content):
	with open(p.CONF, "wb") as f:
		f.write(content)
	with open(p.uploader.TOKEN_FILE, "w") as f:
		f.write(TOKEN)


def read(path):
	with open(path, "rb") as f:
		return f.read()


@pytest.fixture
def token_in_place(tv, monkeypatch):  # noqa: F811
	"""The default of token_file is the token file of the test."""
	monkeypatch.setitem(tv.uploader.DEFAULTS, "token_file", tv.uploader.TOKEN_FILE)
	return tv


@pytest.mark.parametrize("name", BROKEN)
def test_the_start_keeps_the_file_and_the_token(token_in_place, name):
	p = token_in_place
	broken_box(p, BROKEN[name])
	p.fill_in_conf()
	assert read(p.uploader.TOKEN_FILE).decode() == TOKEN
	assert read(p.CONF + ".broken") == BROKEN[name]
	assert os.stat(p.CONF + ".broken").st_mode & 0o777 == 0o600
	p.uploader.load_config(p.CONF)  # and the settings can be read again


@pytest.mark.parametrize("name", BROKEN)
def test_a_save_of_the_settings_page_keeps_the_file_and_the_token(token_in_place, name):
	p = token_in_place
	broken_box(p, BROKEN[name])
	s, sections = p.webconfig.load_settings(p.CONF)
	p.webconfig.save_settings(p.CONF, s, sections)
	assert read(p.uploader.TOKEN_FILE).decode() == TOKEN
	assert read(p.CONF + ".broken") == BROKEN[name]


def test_settings_that_can_be_read_are_not_set_aside(token_in_place):
	p = token_in_place
	broken_box(p, b"[upload]\nregion = NL\n")
	p.fill_in_conf()
	s, sections = p.read_conf()
	p.webconfig.save_settings(p.CONF, s, sections)
	assert not os.path.exists(p.CONF + ".broken")


def test_the_file_is_not_replaced_when_it_can_not_be_kept(token_in_place, monkeypatch):
	p = token_in_place
	broken_box(p, BROKEN["half-a-line"])

	def full(*args):
		raise OSError(28, "No space left on device")
	monkeypatch.setattr(p.uploader, "write_private", full)
	p.fill_in_conf()
	assert read(p.CONF) == BROKEN["half-a-line"] and read(p.uploader.TOKEN_FILE).decode() == TOKEN


def test_the_plugin_says_it_once_before_the_first_question(box):  # noqa: F811
	p = box.p
	with open(p.CONF, "wb") as f:
		f.write(BROKEN["half-a-line"])
	p.fill_in_conf()
	screen = p.MainScreen(box.session)
	screen.first_question()
	assert box.session.texts() == [p._(p.layout.SETTINGS_BROKEN) % {"file": p.CONF + ".broken"}]
	box.session.answer(True)
	assert box.session.texts()[1:] == [p.layout.first_question()]
	session = Session()
	p.MainScreen(session).first_question()
	assert session.texts() == [p.layout.first_question()]
	with open(p.CONF, "wb") as f:  # another time: said again
		f.write(BROKEN["newer-version"])
	os.utime(p.CONF + ".broken", (1, 1))
	p.fill_in_conf()
	session = Session()
	p.MainScreen(session).first_question()
	assert session.texts() == [p._(p.layout.SETTINGS_BROKEN) % {"file": p.CONF + ".broken"}]


def test_forgetting_the_token_empties_it_in_the_file_kept_too(token_in_place):
	p = token_in_place
	broken_box(p, b"[upload]\ntoken = ghp_inline\nname = example\n[satellites\n")
	p.fill_in_conf()
	before = os.stat(p.CONF + ".broken").st_mtime_ns
	assert "ghp_inline" not in p.uploader.forget_token(p.CONF, p.uploader.TOKEN_FILE)
	assert read(p.CONF + ".broken") == b"[upload]\ntoken =\nname = example\n[satellites\n"
	assert not os.path.exists(p.uploader.TOKEN_FILE)
	assert os.stat(p.CONF + ".broken").st_mtime_ns == before  # the plugin does not tell about it a second time
