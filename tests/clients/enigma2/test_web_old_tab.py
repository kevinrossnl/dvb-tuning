"""A settings page that was opened before the settings changed elsewhere (the TV, another phone): its form still has the
old values, so it saves nothing and shows the settings as they are now."""
import re

import pytest

from test_receiver import TOKEN
from test_receiver_web import body, box, browser, confirm_box, full_form, up, wc  # noqa: F401  (box: fixture)


def open_tab(box):
	text = body(browser(box).request("GET", {}))[2]
	return {name: re.search(r'name="%s" value="([^"]+)"' % name, text).group(1) for name in ("csrf", "stamp")}


def from_the_tv(box, contribute=False, **upload):
	s, sections = wc.load_settings(str(box["conf"]))
	wc.save_settings(str(box["conf"]), dict(s, **upload), wc.layout.apply_contribute(sections, contribute, "off"))


def send(box, tab, **change):
	form = dict(full_form(box, contribute="yes", schedule="weekly", upload="yes"), **tab)
	form.update(change)
	return body(browser(box).post({k: v if isinstance(v, list) else [v] for k, v in form.items()}))


@pytest.mark.parametrize("auth", [True, False], ids=["login", "without a login"])
def test_an_old_tab_does_not_switch_contributing_on_again(box, auth):
	confirm_box(box, auth=auth)
	tab = open_tab(box)
	from_the_tv(box, contribute=False)
	status, _headers, text = send(box, tab, time="05:00")
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["plugin"]["contribute"] == "no" and sections["scan"]["schedule"] == "off"
	assert sections["scan"].get("time") != "05:00" and not box["web"].pending.waiting()
	assert status == 409 and "Not saved" in text and "Saved." not in text
	assert 'name="contribute" value="yes" checked' not in text  # the page shows the settings as they are now
	fresh = re.search(r'name="stamp" value="([^"]+)"', text).group(1)
	assert fresh != tab["stamp"]
	status, _headers, text = send(box, dict(tab, stamp=fresh), contribute="", time="05:00")  # and from there it saves
	assert status == 200 and "Saved." in text and up.load_config(str(box["conf"]))[1]["scan"]["time"] == "05:00"


def test_an_old_tab_does_not_remove_a_token_or_start_a_sign_in(box):
	confirm_box(box, auth=True)
	started = []
	box["web"].github = type("SignIn", (), {"snapshot": lambda self: {"state": "idle"}, "start": lambda self, *a, **k: started.append(1)})()
	tab = open_tab(box)
	from_the_tv(box, name="from-the-tv")
	assert send(box, tab, action="forget")[0] == 409 and box["token"].read_text() == TOKEN
	assert send(box, tab, action="github")[0] == 409 and not started
	assert up.load_config(str(box["conf"]))[0]["name"] == "from-the-tv"


def test_a_page_that_shows_typed_values_again_stays_an_old_page(box):
	"""After a connection test the page shows what was typed, not what is saved: when the settings changed meanwhile, the
	next save from it is refused as well."""
	confirm_box(box, auth=True)
	tab = open_tab(box)
	from_the_tv(box, contribute=False)
	form = dict(full_form(box, contribute="yes", schedule="weekly", upload="yes", action="test"), **tab)
	answer = browser(box).post({k: v if isinstance(v, list) else [v] for k, v in form.items()})
	answer = answer.then(answer.fn())
	shown = re.search(r'name="stamp" value="([^"]+)"', body(answer)[2]).group(1)
	assert send(box, dict(tab, stamp=shown))[0] == 409
	assert up.load_config(str(box["conf"]))[1]["plugin"]["contribute"] == "no"


def test_the_stamp_tells_nothing_about_the_token(box):
	"""Any device on the network can read the page: the stamp is a keyed hash, not a hash of the token file."""
	other = wc.WebConfig(str(box["conf"]), box["keys"])
	assert box["web"].stamp() == box["web"].stamp() != other.stamp()
	assert TOKEN not in box["web"].stamp()
