"""The TV and the phone page show the same settings. Seen on a test box: "Contribute scans" was switched on and a dish
size chosen on the TV (the consent screen, which saves nothing itself), then the phone page was opened from the link
step ("Token via phone"): it showed contributing off and no dish size, because only the TV knew them. Opening the phone
page from the TV now saves the values of the TV first, coming back from it loads what the phone saved, and an open
TV screen notices a save on the phone page."""
import types

from test_setup_ux import tv, write_conf  # noqa: F401  (tv: fixture)

import layout  # noqa: E402  (path set by test_setup_ux)

DISH = [{"positions": [130, 192, 235, 282], "motor": False}]


def settings_with_dish(tv, monkeypatch, conf="[upload]\nregion = NL\n"):
	monkeypatch.setattr(tv, "box_dishes", lambda: DISH)
	write_conf(tv, conf)
	return tv.Settings()


def screen(settings, opened):
	return types.SimpleNamespace(settings=settings, c=settings.c, is_open=True, part="contribute",
		token_back=lambda *a: None, phone_done=lambda *a: None,
		session=types.SimpleNamespace(openWithCallback=lambda *a, **k: opened.append(a), open=lambda *a, **k: opened.append(a)))


def saved(tv):
	s, sections = tv.read_conf()
	return layout.plugin_settings(sections)["contribute"], s["dishes"]


def agreed_on_the_tv(settings):
	settings.c.contribute.value = True  # the consent screen agreed, step 2 (linking) is open: nothing saved yet
	settings.dishes[0][1].value = "85-90"


def test_the_phone_page_opened_from_the_link_step_shows_what_was_agreed_on_the_tv(tv, monkeypatch):
	settings = settings_with_dish(tv, monkeypatch)
	agreed_on_the_tv(settings)
	assert saved(tv) == (False, "")
	monkeypatch.setattr(tv, "web_registered", True)
	opened = []
	tv.LinkScreen.token_phone(screen(settings, opened))
	assert opened and opened[-1][1] is tv.PhoneSetupScreen
	assert saved(tv) == (True, "130,192,235,282=85-90")
	assert not settings.changed() and not tv.changed_elsewhere(settings.stamp)


def test_the_phone_page_opened_from_a_setup_screen_shows_its_unsaved_values(tv, monkeypatch):
	settings = settings_with_dish(tv, monkeypatch)
	agreed_on_the_tv(settings)
	monkeypatch.setattr(tv, "web_registered", True)
	opened = []
	tv.SubScreen.phone_setup(screen(settings, opened))
	assert opened[-1][1] is tv.PhoneSetupScreen
	assert saved(tv) == (True, "130,192,235,282=85-90")


def test_the_page_reads_the_settings_file_for_every_request(tv, monkeypatch):
	import webconfig
	settings = settings_with_dish(tv, monkeypatch)
	page = webconfig.WebConfig(tv.CONF, webconfig.Keys(), dishes=lambda: DISH)
	before = page.show({"session": "s" * 24, "cookie": None, "csrf": "x", "key": "", "mode": "key", "claimed": False, "sent_csrf": ""})[2].decode()
	assert 'name="contribute" value="yes">' in before
	agreed_on_the_tv(settings)
	settings.save()
	after = page.show({"session": "s" * 24, "cookie": None, "csrf": "x", "key": "", "mode": "key", "claimed": False, "sent_csrf": ""})[2].decode()
	assert 'name="contribute" value="yes" checked>' in after and '<option value="85-90" selected>' in after


def test_back_from_the_phone_the_tv_shows_what_the_phone_saved(tv, monkeypatch):
	settings = settings_with_dish(tv, monkeypatch)
	agreed_on_the_tv(settings)
	settings.save()
	# on the phone: a token, another dish size and contributing off again
	s, sections = tv.read_conf()
	tv.webconfig.save_settings(tv.CONF, dict(s, token="ghp_" + "a" * 36, token_file=tv.uploader.TOKEN_FILE, dishes="130,192,235,282=100"),
		layout.apply_contribute(sections, False))
	closed = []
	link = types.SimpleNamespace(settings=settings, close=lambda *a: closed.append(a))
	tv.LinkScreen.token_back(link)
	assert closed and settings.c.token.value
	assert settings.c.contribute.value is False and settings.dishes[0][1].value == "100"
	assert not settings.changed()


def test_an_open_tv_screen_takes_over_a_save_on_the_phone(tv, monkeypatch):
	settings = settings_with_dish(tv, monkeypatch)
	shown, built = [], []
	tv_screen = screen(settings, [])
	tv_screen.build = lambda: built.append(True)
	tv_screen.show_state = lambda text=None: shown.append(text)
	tv.SubScreen.watch_conf(tv_screen)
	assert not built and not shown  # nothing saved elsewhere
	s, sections = tv.read_conf()
	tv.webconfig.save_settings(tv.CONF, dict(s, dishes="130,192,235,282=60"), layout.apply_contribute(sections, True))
	tv.SubScreen.watch_conf(tv_screen)
	assert settings.c.contribute.value is True and settings.dishes[0][1].value == "60" and built
	assert shown[-1] == "Settings saved from the phone (taken over)."


def test_with_unsaved_values_the_tv_screen_warns_instead_of_overwriting_them(tv, monkeypatch):
	settings = settings_with_dish(tv, monkeypatch)
	shown = []
	tv_screen = screen(settings, [])
	tv_screen.build = lambda: None
	tv_screen.show_state = lambda text=None: shown.append(text)
	settings.c.name.value = "typed-on-the-tv"
	s, sections = tv.read_conf()
	tv.webconfig.save_settings(tv.CONF, dict(s, dishes="130,192,235,282=60"), sections)
	tv.SubScreen.watch_conf(tv_screen)
	tv.SubScreen.watch_conf(tv_screen)
	assert settings.c.name.value == "typed-on-the-tv"
	assert shown == ["The settings were changed on the phone page meanwhile. GREEN asks before it overwrites them."]


def test_contributing_saved_for_the_phone_is_switched_off_again_without_a_link(tv, monkeypatch):
	settings = settings_with_dish(tv, monkeypatch)
	agreed_on_the_tv(settings)
	monkeypatch.setattr(tv, "web_registered", True)
	link = screen(settings, [])
	tv.LinkScreen.token_phone(link)
	assert saved(tv)[0] is True
	sub = screen(settings, [])
	sub.stamp = tv.conf_stamp()
	sub.shown_contribute = True
	sub.build = lambda: None
	sub.show_state = lambda text=None: None
	tv.SubScreen.linked(sub)  # back without a token
	assert settings.c.contribute.value is False and saved(tv)[0] is False


# --- after the sign-in GREEN still asks when more than the token changed elsewhere ------------------------------------

def signed_in_screen(tv, settings):
	built = []
	return types.SimpleNamespace(settings=settings, c=settings.c, is_open=True, stamp=None, build=lambda: built.append(1))


def test_the_sign_in_alone_keeps_the_settings_in_step(tv, monkeypatch):
	settings = settings_with_dish(tv, monkeypatch)
	s, sections = tv.read_conf()
	tv.webconfig.save_settings(tv.CONF, dict(s, token="ghp_" + "a" * 36, token_file=tv.uploader.TOKEN_FILE, fork_owner="anna"), sections)
	tv.SubScreen.signed_in(signed_in_screen(tv, settings))
	assert settings.c.token.value == "ghp_" + "a" * 36 and not tv.changed_elsewhere(settings.stamp)


def test_other_changes_saved_meanwhile_still_ask_before_green_overwrites_them(tv, monkeypatch):
	"""The phone page saved another dish size besides the token: taking over only the token and resetting the stamp
	made GREEN overwrite the dish size without the question."""
	settings = settings_with_dish(tv, monkeypatch)
	s, sections = tv.read_conf()
	tv.webconfig.save_settings(tv.CONF, dict(s, token="ghp_" + "b" * 36, token_file=tv.uploader.TOKEN_FILE, dishes="130,192,235,282=100"), sections)
	tv.SubScreen.signed_in(signed_in_screen(tv, settings))
	assert settings.c.token.value == "ghp_" + "b" * 36
	assert tv.changed_elsewhere(settings.stamp)  # GREEN asks before it overwrites
