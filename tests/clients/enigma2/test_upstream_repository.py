"""The upstream repository is checked when it is saved, on the phone page and on the TV, also while contributing is off:
the page said "Saved." for "not a repository" and it only went wrong at the next download or upload."""
import types

import pytest

from test_compat import full_enigma, load_plugin
from test_receiver_web import body, box, full_form, post, up, wc  # noqa: F401
from test_setup_ux import tv, write_conf  # noqa: F401

WRONG = ["not a repository", "x", "", "a/b/c", "https://github.com/a/b", "a b/c", "a/b?c", "-a/b", "a/.."]
RIGHT = ["a/b", "some-org/dvb-tuning", "user_company/dvb.xml", "/a/b/"]


@pytest.mark.parametrize("contribute", ["yes", None])
@pytest.mark.parametrize("value", WRONG)
def test_the_page_refuses_it_and_marks_the_field(box, value, contribute):
	before = box["conf"].read_bytes()
	status, _headers, text = body(post(box, **full_form(box, upstream=value, contribute=contribute)))
	assert status == 400 and "Not saved" in text and 'aria-invalid="true"' in text
	assert box["conf"].read_bytes() == before


@pytest.mark.parametrize("value", RIGHT)
def test_the_page_saves_a_repository(box, value):
	status, _headers, text = body(post(box, **full_form(box, upstream=value, contribute=None)))
	assert status == 200, text
	assert up.upstream(up.load_config(str(box["conf"]))[0]) == value.strip("/")


def test_the_problem_is_about_the_right_field():
	s = up.normalize({"upstream": "a/b", "fork_owner": "x/y"})
	assert up.upstream_problem(s) == "" and up.settings_problem(s).field == "fork_owner"
	assert up.settings_problem(up.normalize({"upstream": "a/b/c"})).field == "upstream"


def screen_of(plugin, settings, monkeypatch):
	monkeypatch.setattr(plugin.MessageBox, "TYPE_ERROR", 3, raising=False)
	shown, closed = [], []
	return types.SimpleNamespace(c=settings.c, settings=settings, close=lambda *a: closed.append(True),
		session=types.SimpleNamespace(open=lambda *a, **k: shown.append(a), openWithCallback=lambda *a, **k: shown.append(a))), shown, closed


@pytest.mark.parametrize("value", WRONG)
def test_the_tv_refuses_it_and_keeps_the_screen(tv, monkeypatch, value):
	write_conf(tv, "[upload]\nregion = NL\nupstream = tester/dvbgen\n")
	settings = tv.Settings()
	settings.c.upstream.value = value
	screen, shown, closed = screen_of(tv, settings, monkeypatch)
	tv.SubScreen.keySave(screen)
	assert not closed and len(shown) == 1 and shown[0][1].startswith("Not saved: ")
	assert "tester/dvbgen" in open(tv.CONF).read()
	assert tv.save_for_phone(settings) is False and "tester/dvbgen" in open(tv.CONF).read()
	settings.c.upstream.value = "other/dvbgen"
	tv.SubScreen.keySave(screen)
	assert closed and "other/dvbgen" in open(tv.CONF).read()


def test_a_wrong_one_in_the_file_does_not_stop_another_change_on_the_tv(tv, monkeypatch):
	write_conf(tv, "[upload]\nregion = NL\nupstream = not a repository\n")
	settings = tv.Settings()
	settings.c.sat_whats_new.value = not settings.c.sat_whats_new.value
	screen, shown, closed = screen_of(tv, settings, monkeypatch)
	tv.SubScreen.keySave(screen)
	assert closed and not shown


def test_the_module_loads_with_the_check(monkeypatch):
	assert load_plugin(monkeypatch, full_enigma()).upstream_mistake(types.SimpleNamespace()) == ""
