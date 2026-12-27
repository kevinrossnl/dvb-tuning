"""The settings page on the phone (webconfig.py): crafted digits, a failed report, a form while a change waits, a used
QR link, the names of the settings in the question on the TV and the old free dish field."""
import os
import re

from test_receiver_web import PLUGIN, body, box, browser, confirm_box, full_form, get, post, save_without_key, up, wc  # noqa: F401

PO_DIR = os.path.join(PLUGIN, "locale")


def test_crafted_digits_give_a_field_message_not_an_error(box):
	"""str.isdigit() also accepts superscripts and other digits that int() refuses: the page answered 500."""
	for change in ({"window": "²"}, {"sat_window": "١٢"}, {"positions": ["192", "²"], "time": "25:00"}):
		status, _headers, text = body(post(box, **full_form(box, **change)))
		assert status == 400 and "Not saved" in text, (change, status)
	assert wc.small_number("²") is None and wc.small_number("١٢") is None and wc.small_number("123456") is None
	assert wc.small_number("12") == 12 and wc.small_number(" 7 ") == 7 and wc.small_number("") is None


def test_a_failed_report_does_not_block_the_next_one(box):
	"""An error while reading what the report needs from enigma2 left the report "running" until a GUI
	restart: every later report got "Wait a minute"."""
	calls = []

	def facts():
		calls.append(1)
		if len(calls) == 1:
			raise RuntimeError("tuner setup can not be read")
		return {"ok": True}
	box["web"].facts = facts
	box["web"].report = lambda facts: ("## Self-test\nOK", "https://github.com/a/b/issues/new?body=x")
	answer = post(box, **full_form(box, action="report"))
	if isinstance(answer, wc.Work):  # the error may also come from the thread
		try:
			answer.fn()
		except RuntimeError:
			pass
	else:
		assert body(answer)[0] == 500
	answer = post(box, **full_form(box, action="report"))
	assert isinstance(answer, wc.Work), body(answer)[2]
	assert "Open a GitHub issue with this report" in body(answer.then(answer.fn()))[2]


def test_an_invalid_form_while_a_change_waits_keeps_the_form(box):
	"""While a change waited for Yes on the TV, a form with a mistake showed only the waiting page: the form
	and what was typed were gone."""
	confirm_box(box)
	assert save_without_key(box, upstream="someone/else")[0] == 200
	assert box["web"].pending.status()["state"] == "waiting"
	status, _headers, text = save_without_key(box, time="25:00", name="vuduo2")
	assert status == 400 and "HH:MM" in text
	assert 'name="action" value="save"' in text and 'value="vuduo2"' in text and 'http-equiv="refresh"' not in text


def test_only_a_waiting_change_does_not_say_saved(box):
	"""With only changes that wait for Yes on the TV nothing is saved yet: the page says it waits, not "Saved"."""
	confirm_box(box)
	assert save_without_key(box)[0] == 200  # the page as it is: the file now holds what the form sends
	status, _headers, text = save_without_key(box, upstream="someone/else")
	assert status == 200 and "Saved." not in text
	assert "Waiting for Yes on the TV: " in text and "Upstream repository: tester/dvbgen -&gt; someone/else." in text
	status, _headers, text = save_without_key(box, upstream="someone/other", time="05:00")  # also one at once: saved
	assert "Saved. Waiting for confirmation on the TV: " in text and "someone/other" in text


def test_a_used_qr_link_says_so(box):
	"""The link of the QR code works for one phone and one save; opening it again said nothing about that."""
	key = box["key"]
	assert body(get(box))[0] == 200  # the first phone: the key goes to its session
	other = wc.WebConfig(str(box["conf"]), box["keys"], satellites=lambda: [], transport=None)
	other_phone = type(browser(box))(other)
	text = body(other_phone.request("GET", {"key": [key]}))[2]
	assert "This link was already used." in text and "The link works for one phone and one save." in text
	assert "already used" not in body(other_phone.request("GET", {"key": ["never-issued"]}))[2]
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert '_("The link works for one phone and one save.")' in plugin  # the TV says it next to the QR code


def test_every_name_in_the_question_on_the_tv_is_on_the_page(box):
	"""The question on the TV names each setting as the page does."""
	_s, sections = up.load_config(str(box["conf"]))
	s, _sections = wc.load_settings(str(box["conf"]))
	s = dict(s, dishes="192=85-90")
	off = wc.layout.apply_contribute(sections, False)
	switched_on = wc.sensitive_diff(s, off, dict(s, services=True), wc.layout.apply_contribute(wc._scan_with(off, positioner=True), True, "weekly"))
	changes = {"upload": {"token": "x", "upstream": "a/b", "fork_owner": "b"}, "sat_source": "history:satellites.xml",
		"contribute": None, "schedule": "weekly", "lamedb": True, "services": True, "full": True, "positioner": True, "uploads": True}
	lines = wc.describe(switched_on, s, off)[:-2] + wc.describe(changes, s, sections)  # [-2:]: "Public: ..." and "Never: ..."
	assert len(lines) > 15
	box["web"].dishes = lambda: [{"positions": [192], "motor": False}]
	page = re.sub(r"<[^>]+>", " ", body(get(box))[2]).replace("&amp;", "&")
	missing = [line.split(": ")[0] for line in lines if line.split(": ")[0] not in page]
	assert not missing, missing


def test_the_old_free_dish_field_is_gone(box):
	"""The page asks the size of every dish; the free field "dish" of before is no longer read from the page."""
	assert "dish" not in [k for k, _l, _h in wc.FIELDS]
	before = up.load_config(str(box["conf"]))[0]["dish"]
	assert body(post(box, **full_form(box, dish="9m")))[0] == 200
	assert up.load_config(str(box["conf"]))[0]["dish"] == before
	pot = open(os.path.join(PO_DIR, "ChannelListsUpdate.pot"), encoding="utf-8").read()
	assert 'msgid "Dish (optional)"' not in pot and 'msgid "optional, e.g. 80cm"' not in pot
	layout_src = open(os.path.join(PLUGIN, "layout.py"), encoding="utf-8").read()
	assert layout_src.count("SYNC_FORK_HINT =") == 1
