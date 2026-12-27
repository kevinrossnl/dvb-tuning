"""Sharing cable or terrestrial data: before it is switched on, every way in (the TV, the phone page, the command line, a settings file)
tells what becomes public, and nothing is sent without a Yes on this box. Satellite needs none of it."""
import json
import textwrap

import pytest

from test_i18n import LANGUAGES, mo_dir
from test_network_scan import networks, plugin  # noqa: F401  (fixtures)
from test_plugin_stable import StackSession
from test_receiver_web import body, box, browser, confirm_box, get, post, full_form, save_without_key, up, wc  # noqa: F401  (box: fixture)
from test_screen_names import openatv7  # noqa: F401  (fixture)
from test_web_confirm import Question

import i18n
import layout

TUNERS = {"satellite", "cable", "terrestrial"}


def wanted(tmp_path, **kw):
	return up.normalize(dict({"region": "NL", "name": "vusolo4k", "only_satellite": False, "share_cable": True,
		"state_file": str(tmp_path / "upload-state.json")}, **kw))


def test_the_warning_names_what_becomes_public_and_that_it_stays():
	for words in ("public on GitHub", "your account", "your country", "cable provider", "transmitter region", "where you live", "history", "stop later"):
		assert words in up.SHARE_WARNING, words
	assert up.normalize({})["share_cable"] is False and up.normalize({})["share_terrestrial"] is False


# --- what is sent ---

def test_the_settings_alone_share_nothing(tmp_path):
	s = wanted(tmp_path, share_terrestrial=True)
	shared, notes = up.shared_deliveries(s, TUNERS)
	assert shared == [] and len([n for n in notes if "not agreed" in n]) == 2
	up.agree_sharing(s, "cable")
	assert up.shared_deliveries(s, TUNERS)[0] == ["cable"]  # each on its own
	up.agree_sharing(s, "cable", False)
	assert up.shared_deliveries(s, TUNERS)[0] == []
	assert up.shared_deliveries(up.normalize({"state_file": s["state_file"]}), TUNERS) == ([], [])  # satellite: not a word


def test_an_agreement_of_another_box_or_another_text_does_not_count(tmp_path, monkeypatch):
	s = wanted(tmp_path)
	up.agree_sharing(s, "cable")
	assert up.share_agreed(s, "cable")
	with monkeypatch.context() as m:  # all files of the box copied to another one
		m.setattr(up, "mac_address", lambda net_dir=None: "00:11:22:33:44:55")
		assert not up.share_agreed(s, "cable")
	monkeypatch.setattr(up, "SHARE_VERSION", up.SHARE_VERSION + 1)
	assert not up.share_agreed(s, "cable")


@pytest.mark.parametrize("content", ["", "[]", "{", '{"agreed": ["cable"]}'])
def test_a_broken_file_is_no_agreement(tmp_path, content):
	(tmp_path / up.SHARE_AGREED).write_text(content)
	assert not up.share_agreed(wanted(tmp_path), "cable")


# --- the command line ---

def cli(tmp_path, monkeypatch, answer, *args):
	monkeypatch.setattr(up, "tuner_deliveries", lambda *a: TUNERS)
	asked, sent, out = [], [], []
	monkeypatch.setattr(up, "terminal_answer", lambda text: asked.append(text) or answer)
	monkeypatch.setattr(up, "run", lambda s, *a, **k: sent.append(up.shared_deliveries(s)[0]) or {"unchanged": True, "count": 1})
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nregion = NL\nonly_satellite = no\nstate_file = %s\n" % (tmp_path / "upload-state.json"))
	assert up.main(["--config", str(conf), *args], out=out.append) == 0
	return sent[0], asked, "\n".join(out)


def test_the_command_line_warns_and_asks_once(tmp_path, monkeypatch):
	sent, asked, out = cli(tmp_path, monkeypatch, "yes", "--share-cable")
	assert sent == ["cable"] and len(asked) == 1 and up.SHARE_WARNING in out
	sent, asked, out = cli(tmp_path, monkeypatch, "no", "--share-cable")
	assert sent == ["cable"] and asked == [] and up.SHARE_WARNING not in out


@pytest.mark.parametrize("answer", ["", "y", "no", None])  # None: cron, nobody to ask
def test_the_command_line_without_a_yes_sends_only_satellites(tmp_path, monkeypatch, answer):
	sent, _asked, out = cli(tmp_path, monkeypatch, answer, "--share-cable", "--share-terrestrial")
	assert sent == [] and not (tmp_path / up.SHARE_AGREED).exists()


def test_the_command_line_does_not_ask_about_satellites(tmp_path, monkeypatch):
	assert cli(tmp_path, monkeypatch, "yes")[1] == []


# --- the TV ---

@pytest.fixture
def screen(openatv7, monkeypatch):  # noqa: F811
	monkeypatch.setattr(openatv7.uploader, "tuner_deliveries", lambda *a: TUNERS)
	monkeypatch.setattr(openatv7, "MessageBox", Question)

	def make(part, share="no", contribute="yes", state=None):
		with open(openatv7.CONF, "w") as f:
			f.write("[upload]\nregion = NL\nonly_satellite = %s\nshare_cable = %s\nstate_file = %s/upload-state.json\n\n[plugin]\ncontribute = %s\n"
				% ("no" if share == "yes" else "yes", share, openatv7.WORKDIR, contribute))
		out = openatv7.SubScreen(StackSession(), openatv7.Settings(), part)
		out.session.current_dialog = out
		out.build()
		return out
	make.agreed = lambda s, delivery="cable": openatv7.uploader.share_agreed(s.settings.loaded, delivery)
	return make


def question(s):
	shown = s.session.current_dialog
	return shown if isinstance(shown, Question) else None


def test_the_tv_warns_before_sharing_and_no_is_the_default(screen):
	s = screen("share")
	assert not question(s)
	s.c.share_cable.value = True
	s.build()
	assert question(s).default is False and up.SHARE_WARNING in question(s).text
	question(s).close(False)
	assert s.c.share_cable.value is False and not screen.agreed(s)
	s.c.share_cable.value = True
	s.build()
	question(s).close(True)
	assert s.c.share_cable.value is True and screen.agreed(s) and not question(s)
	s.build()
	assert not question(s)
	s.c.share_cable.value = False
	s.build()
	assert not question(s) and not screen.agreed(s)  # off: the next time it asks again


@pytest.mark.parametrize("part", ["share", "contribute"])
def test_switched_on_in_the_settings_file_the_tv_asks_once(screen, part):
	s = screen(part, share="yes")
	assert up.SHARE_WARNING in question(s).text
	question(s).close(True)
	assert screen.agreed(s) and not question(s)
	assert not question(screen(part, share="yes"))


def test_a_no_to_the_settings_file_switches_it_off_on_the_screen(screen):
	s = screen("contribute", share="yes")
	question(s).close(False)
	assert s.c.share_cable.value is False and not screen.agreed(s) and not question(s)


def test_without_contributing_the_contribute_screen_does_not_ask(screen):
	assert not question(screen("contribute", share="yes", contribute="no"))


def test_the_quick_scan_does_not_look_at_cable_without_the_agreement(plugin, networks, tmp_path):  # noqa: F811
	s = wanted(tmp_path)
	assert plugin.shared_networks(s) == []
	plugin.uploader.agree_sharing(s, "cable")
	assert [n.name for n in plugin.shared_networks(s)] == ["cable"]


# --- the phone page ---

@pytest.fixture
def page(box, tmp_path, monkeypatch):  # noqa: F811
	monkeypatch.setattr(up, "tuner_deliveries", lambda *a: TUNERS)
	box["conf"].write_text(box["conf"].read_text().replace("[upload]\n", "[upload]\nstate_file = %s\n" % (tmp_path / "upload-state.json")))
	box["web"].tuners = lambda: TUNERS
	return box


def saved(page):
	return up.load_config(str(page["conf"]))[0]


SHARE = dict(has_share_cable="1", share_cable="yes", cable_provider="Cablenet")


def test_the_page_shows_the_warning_above_the_switches(page):
	text = body(get(page))[2]
	assert text.index(up.SHARE_WARNING) < text.index('name="share_cable"') < text.index('name="agree_share"')


def test_the_page_shares_nothing_without_the_tick(page):
	status, _headers, text = body(post(page, **full_form(page, **SHARE)))
	assert status == 400 and up.SHARE_WARNING in text and saved(page)["share_cable"] is False
	status, _headers, _text = body(post(page, **full_form(page, agree_share="yes", **SHARE)))
	s = saved(page)
	assert status == 200 and s["share_cable"] and up.share_agreed(s, "cable") and not up.share_agreed(s, "terrestrial")
	status, _headers, _text = body(post(page, **full_form(page, **SHARE)))  # agreed: no second tick
	assert status == 200
	post(page, **full_form(page, has_share_cable="1"))
	assert not saved(page)["share_cable"] and not up.share_agreed(s, "cable")  # off: asked again the next time


@pytest.mark.parametrize("yes", [True, False])
def test_without_a_login_the_tv_shows_the_warning_too(page, yes):
	confirm_box(page)
	save_without_key(page, agree_share="yes", **SHARE)
	item = page["web"].pending.waiting()
	assert layout._(up.SHARE_WARNING) in item["lines"] and not up.share_agreed(saved(page), "cable")
	page["web"].confirm(item["id"], yes)
	assert saved(page)["share_cable"] is yes and up.share_agreed(saved(page), "cable") is yes


def test_switched_on_in_the_settings_file_the_page_wants_the_tick(page):
	page["conf"].write_text(page["conf"].read_text().replace("[upload]\n", "[upload]\nshare_cable = yes\nonly_satellite = no\n"))
	assert body(post(page, **full_form(page, **SHARE)))[0] == 400
	confirm_box(page)
	save_without_key(page, agree_share="yes", **SHARE)  # a tick of any device on the network is no agreement
	assert not up.share_agreed(saved(page), "cable") and page["web"].pending.waiting()


# --- the languages ---

@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_warning_is_short_enough_in_every_language(lang, tmp_path):
	"""The question on the TV: 70 characters fill a line of a MessageBox. The tick on the page: two lines of 360 pixels."""
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	try:
		warning, agree = i18n._(up.SHARE_WARNING), i18n._(layout.SHARE_AGREE)
		assert warning != up.SHARE_WARNING or lang == "en"
		assert len(textwrap.wrap(warning, 70)) <= 5 and len(agree) <= 70, (warning, agree)
		assert "GitHub" in warning
	finally:
		i18n.set_language(None)


def test_the_state_of_the_agreement_is_not_uploaded(tmp_path):
	s = wanted(tmp_path)
	up.agree_sharing(s, "cable")
	data = json.loads((tmp_path / up.SHARE_AGREED).read_text())
	assert set(data) == {"box", "version", "agreed"} and list(data["agreed"]) == ["cable"]
