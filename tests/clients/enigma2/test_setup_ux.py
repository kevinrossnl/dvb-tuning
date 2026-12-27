"""Setting the plugin up, on the TV and on the phone page: the satellites to scan are ticked by default (all of the
tuner setup), the receiver name shows the box model, every message is in the language of the box, and an error on
the phone page keeps "Advanced" open with the wrong field marked and nothing typed lost."""
import os
import re
import sys
import time
import types

import pytest

from test_compat import full_enigma, load_plugin
from test_i18n import mo_dir
from test_receiver import FakeAPI, PLUGIN, RECEIVER, TOKEN
from test_receiver_web import SATS, body, box, full_form, post, up, wc  # noqa: F401  (box: fixture)

sys.path[:0] = [PLUGIN, RECEIVER]
import i18n  # noqa: E402
import layout  # noqa: E402

MODEL = "vusolo4k"


@pytest.fixture(autouse=True)
def english_and_model(monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a, **k: MODEL)
	yield
	i18n.set_language(None)
	wc.i18n.set_language(None)


def dutch(tmp_path):
	path = mo_dir(tmp_path, "nl")
	i18n.set_language("nl", path)
	wc.i18n.set_language("nl", path)  # webconfig's own copy of the module (loaded by path in the tests)


def without_positions(box):
	text = box["conf"].read_text().replace("positions = 192\n", "")
	box["conf"].write_text(text)


def ticked(text):
	return sorted(int(v) for v in re.findall(r'name="positions" value="(\d+)" checked', text))


# --- 1. the satellites to scan --------------------------------------------------------------------------------------

def test_without_a_choice_every_satellite_of_the_tuner_setup_is_ticked():
	available = [p for p, _n in SATS]
	assert layout.shown_positions([], available) == available
	assert layout.shown_positions([192], available) == [192]  # a choice of the user stays
	assert layout.shown_positions([130], available) == available  # none of the chosen is set up any more: all are scanned
	assert layout.saved_positions(available, available) == []  # all ticked: saved as "all", so new ones count too
	assert layout.saved_positions([], available) == []
	assert layout.saved_positions([235, 192], available) == [192, 235]


def test_phone_page_ticks_all_satellites_without_a_choice_and_keeps_a_choice(box):
	assert ticked(body(box["web"].handle("GET", {}))[2]) == [192]
	without_positions(box)
	assert ticked(body(box["web"].handle("GET", {}))[2]) == [192, 235, 3300]


def test_phone_page_saves_all_ticked_as_all(box):
	assert body(post(box, **full_form(box, positions=["192", "235", "3300"])))[0] == 200
	assert up.load_config(str(box["conf"]))[1]["scan"]["positions"] == ""
	assert body(post(box, **full_form(box, positions=["235"])))[0] == 200
	assert up.load_config(str(box["conf"]))[1]["scan"]["positions"] == "235"


# --- the setup screens on the TV, with stand-ins for enigma2's config elements ------------------------------------

class Element:
	def __init__(self, default=None, choices=None, **_k):
		if isinstance(default, float):  # ConfigClock
			t = time.localtime(default)
			default = [t.tm_hour, t.tm_min]
		self.value = self.saved = default
		self.choices = [c[0] if isinstance(c, tuple) else c for c in (choices or [])]

	def save(self):
		self.saved = self.value

	def cancel(self):
		self.value = self.saved

	def isChanged(self):
		return self.value != self.saved

	def setChoices(self, choices, default=None):
		self.choices = [c[0] if isinstance(c, tuple) else c for c in choices]


@pytest.fixture
def tv(monkeypatch, tmp_path):
	p = load_plugin(monkeypatch, full_enigma())
	for name in ("ConfigSelection", "ConfigText", "ConfigPassword", "ConfigOnOff", "ConfigClock", "ConfigYesNo"):
		monkeypatch.setattr(p, name, Element)
	monkeypatch.setattr(p, "ConfigSubsection", types.SimpleNamespace)
	monkeypatch.setattr(p, "CONF", str(tmp_path / "channellistsupdate.conf"))
	monkeypatch.setattr(p, "WORKDIR", str(tmp_path))
	monkeypatch.setattr(p, "configured_satellites", lambda: list(SATS))
	monkeypatch.setattr(p, "box_spread", lambda *a: None)
	monkeypatch.setattr(p, "box_language", lambda: "nl_NL")
	monkeypatch.setattr(p, "box_timezone", lambda: "Europe/Amsterdam")
	monkeypatch.setattr(p.uploader, "tuner_deliveries", lambda *a: {"satellite"})
	monkeypatch.setattr(p.uploader, "box_model", lambda *a, **k: MODEL)
	monkeypatch.setattr(p.uploader, "TOKEN_FILE", str(tmp_path / "channellistsupdate.token"))
	return p


def write_conf(p, text):
	with open(p.CONF, "w") as f:
		f.write(text)


def test_tv_ticks_all_satellites_without_a_choice_and_saves_them_as_all(tv):
	write_conf(tv, "[upload]\nregion = NL\n\n[scan]\nschedule = off\n")
	settings = tv.Settings()
	assert [e.value for _p, _n, e in settings.sats] == [True, True, True]
	assert not settings.changed()  # what is shown counts as saved: leaving does not ask
	assert settings.collect()[1]["scan"]["positions"] == ""
	write_conf(tv, "[upload]\nregion = NL\n\n[scan]\npositions = 235\nschedule = off\n")
	settings = tv.Settings()
	assert [e.value for _p, _n, e in settings.sats] == [False, True, False]
	assert settings.collect()[1]["scan"]["positions"] == "235"


# --- 2. the receiver name -------------------------------------------------------------------------------------------

def test_tv_shows_the_box_model_as_receiver_name_and_keeps_it_the_default(tv):
	write_conf(tv, "[upload]\nregion = NL\n")
	settings = tv.Settings()
	assert settings.c.name.value == MODEL and not settings.changed()
	assert settings.collect()[0]["name"] == ""  # still the default: made unique in the account's folder at the upload
	settings.c.name.value = "box-two"
	assert settings.collect()[0]["name"] == "box-two"
	write_conf(tv, "[upload]\nregion = NL\nname = box-two\n")
	assert tv.Settings().c.name.value == "box-two"


def test_phone_page_shows_the_box_model_as_receiver_name(box):
	box["conf"].write_text(box["conf"].read_text().replace("name = vusolo4k\n", ""))
	text = body(box["web"].handle("GET", {}))[2]
	assert 'name="name" id="name" value="%s"' % MODEL in text
	assert body(post(box, **full_form(box, name=MODEL)))[0] == 200
	assert up.load_config(str(box["conf"]))[0]["name"] == ""
	assert body(post(box, **full_form(box, name="box-two")))[0] == 200
	assert up.load_config(str(box["conf"]))[0]["name"] == "box-two"
	assert 'value="box-two"' in body(box["web"].handle("GET", {}))[2]


# --- 3. messages in the language of the box -------------------------------------------------------------------------

VALIDATION = [{"region": "XX"}, {"name": "VuSolo4K"}, {"time": "25:00"}, {"upstream": "x"}, {"name": "box\n[upload]"},
	{"token": "two words"}, {"schedule": "hourly"}, {"time": "25:00"}, {"source": "x"}, {"weekday": "7"},
	{"window": "9999"}, {"sat_window": "x"}, {"sat_source": "no colon"},
	{"sat_schedule": "hourly"}, {"sat_time": "7"}, {"sat_weekday": "9"}, {"pr_base": "a b"}, {"cable_provider": "_x"}]


@pytest.mark.parametrize("change", VALIDATION)
def test_every_problem_of_the_phone_page_is_translatable(box, change):
	s, sections = wc.load_settings(str(box["conf"]))
	form = full_form(box, **change)
	_s, _sections, problem, _warning = wc.apply_form(form, s, sections, SATS)
	assert problem and isinstance(problem, up.Message), problem


@pytest.mark.parametrize("change", VALIDATION)
def test_problems_of_the_phone_page_are_dutch_on_a_dutch_box(box, change, tmp_path):
	s, sections = wc.load_settings(str(box["conf"]))
	english = wc.apply_form(full_form(box, **change), s, sections, SATS)[2]
	dutch(tmp_path)
	status, _headers, text = body(post(box, **full_form(box, **change)))
	assert status == 400 and "Niet opgeslagen" in text
	assert wc.esc(str(english)) not in text, english


def scenario_transports():
	"""Answers of GitHub for the connection test: each gives other lines."""
	from test_receiver import ScopedAPI
	yield FakeAPI(user="anna")
	yield ScopedAPI(scopes=["public_repo"], user="anna")
	yield ScopedAPI(scopes=["public_repo", "workflow"], user="anna")
	yield FakeAPI(user="tester")  # the owner of upstream
	yield FakeAPI(user="anna", fail={("GET", "/repos/tester/dvbgen"): 404})


def test_every_line_of_the_connection_test_is_translatable():
	s = up.normalize({"upstream": "tester/dvbgen", "region": "NL", "token": TOKEN, "name": "box-two"})
	lines = up.test_connection(dict(s, token=""), FakeAPI(user="anna"))[1]
	lines += up.test_connection(dict(s, region=""), FakeAPI(user="anna"))[1]
	for transport in scenario_transports():
		for sync in (False, True):
			lines += up.test_connection(dict(s, sync_fork=sync), transport)[1]
	untranslatable = [t for _state, t in lines if not isinstance(t, up.Message)]
	assert not untranslatable


def test_an_empty_token_is_reported_in_dutch_on_the_tv_and_the_phone(box, tmp_path):
	box["token"].write_text("")
	dutch(tmp_path)
	s = up.normalize({"upstream": "tester/dvbgen", "region": "NL", "name": "box-two"})
	ok, lines = up.test_connection(s, FakeAPI(user="anna"))
	text = layout.translated(lines[0][1])
	assert not ok and "token" in text and "missing" not in text and "toegangstoken" in text.lower()
	answer = post(box, **full_form(box, action="test"))
	status, _headers, page_text = body(answer.then(answer.fn()) if isinstance(answer, wc.Work) else answer)
	assert "the access token is missing" not in page_text and "settings not complete" not in page_text


def test_the_command_line_stays_english():
	s = up.normalize({"upstream": "tester/dvbgen", "region": "NL", "name": "box-two"})
	assert up.settings_problem(s).startswith("the access token is missing")
	assert up.test_connection(s, FakeAPI(user="anna"))[1][0][1].startswith("settings not complete: the access token is missing")


def test_failures_of_jobs_are_translated_on_the_tv(tmp_path):
	dutch(tmp_path)
	for message in ("the quick scan is running; try again later", "the quick scan is not available on this image (missing: x)",
			"the full scan is not available on this image (missing: eComponentScan)"):
		line = layout.result_line(False, message)
		assert "try again later" not in line and "not available" not in line, line


# --- 4. an error on the phone page ----------------------------------------------------------------------------------

def test_an_error_keeps_the_developer_fields_open_marks_the_field_and_keeps_what_was_typed(box):
	status, _headers, text = body(post(box, **full_form(box, upstream="x", time="04:45", schedule="daily", positions=["235"])))
	assert status == 400
	assert '<details class="developers" open>' in text
	assert re.search(r'<input[^>]*name="upstream"[^>]*aria-invalid="true"', text)
	assert 'name="upstream" id="upstream" value="x"' in text and 'value="04:45"' in text
	assert '<option value="daily" selected>' in text and ticked(text) == [235]


def test_an_error_outside_the_developer_fields_keeps_the_values_and_marks_that_field(box):
	status, _headers, text = body(post(box, **full_form(box, time="25:00", fork_owner="octo-bob")))
	assert status == 400 and '<details class="developers" open>' in text
	assert re.search(r'<input[^>]*name="time"[^>]*aria-invalid="true"', text)
	assert 'value="25:00"' in text and 'value="octo-bob"' in text


def test_a_typed_token_is_not_shown_again_after_an_error_but_asked_again(box):
	status, _headers, text = body(post(box, **full_form(box, region="XX", token="new-token-value")))
	assert status == 400 and "new-token-value" not in text and TOKEN not in text
	assert "enter the access token again" in text


def test_without_an_error_the_developer_fields_stay_folded(box):
	text = body(box["web"].handle("GET", {}))[2]
	assert '<details class="developers">' in text and "<details class=\"developers\" open>" not in text


def test_phone_page_has_the_four_parts_of_the_tv_in_the_same_order_each_with_save(box):
	text = body(box["web"].handle("GET", {}))[2]
	order = [text.index('<fieldset class="%s">' % part) for part in ("lists", "contribute", "test", "advanced")]
	assert order == sorted(order)
	for part in ("lists", "contribute", "advanced"):
		card = text[text.index('<fieldset class="%s">' % part):]
		card = card[:card.index("</fieldset>", card.index("<legend>") + 1 if part != "contribute" else card.rindex("</div>", 0, card.index('value="test"')))]
		assert '<button name="action" value="save">' in card, part
	assert 'type="time" name="time"' in text and 'type="time" name="sat_time"' in text  # no free text for a time
	assert 'name="catch_up"' in text and 'name="window"' not in text and 'name="sat_window"' not in text
	assert '<span class="badge">' in text
	names = re.findall(r'<(?:input|select)[^>]* name="([a-z_]+)"', text)
	single = [n for n in names if n not in ("positions", "csrf", "key") and not n.startswith("has_")]
	assert len(single) == len(set(single)), sorted(n for n in single if single.count(n) > 1)  # every field once


def test_catch_up_sets_both_windows_and_own_keeps_them(box):
	assert body(post(box, **dict(full_form(box), catch_up="60")))[0] == 200
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["scan"]["window"] == "60" and sections["satellites"]["window"] == "60"
	s, sections = wc.load_settings(str(box["conf"]))
	sections["scan"]["window"] = "30"
	up.save_config(str(box["conf"]), s, sections)
	text = body(box["web"].handle("GET", {}))[2]
	assert '<option value="own" selected>' in text
	form = dict(full_form(box), catch_up="own")
	form.pop("window", None), form.pop("sat_window", None)
	assert body(post(box, **form))[0] == 200
	sections = up.load_config(str(box["conf"]))[1]
	assert sections["scan"]["window"] == "30" and sections["satellites"]["window"] == "60"


# --- 5. linking in one step: sign in with the code, or a token via the phone or masked on the TV --------------------

TV_VALUES = dict(contribute=True, github_signin=True, mode="pr", token_set=False, sat_schedule="off", scan_schedule="weekly",
	source="scan", previous_exists=False, ours_exists=False, satellites=[(192, "Astra")], web=True, whats_new="",
	tuners={"satellite"})


def test_the_built_in_client_id_makes_sign_in_the_default():
	assert up.GITHUB_CLIENT_ID == "Ov23lifFxq1WLk6HaOpr"
	assert up.github_client_id(up.normalize({})) == up.GITHUB_CLIENT_ID
	assert up.github_client_id(up.normalize({"github_client_id": "Ov23own"})) == "Ov23own"  # an own OAuth App


def test_tv_links_in_one_step_from_the_line_github():
	rows = layout.rows("contribute", TV_VALUES)
	assert ("open", "github", "GitHub") in rows and layout.values_of("contribute", TV_VALUES)["github"] == "not linked"
	assert layout.descriptions("contribute", TV_VALUES)["github"] == layout.GITHUB_NOT_LINKED
	assert not [key for _kind, key, _label in rows if key in ("token", "link_missing", "link", "phone", "github_client_id")]
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	link = plugin[plugin.index("class LinkScreen("):plugin.index("LINK_STEP_TITLE = ")]
	assert '"yellow": self.token_tv, "blue": self.token_phone' in link  # the token on the TV or via the phone
	assert "layout.TOKEN_HINT" in link and "github_signin.start(spawn" in link


def test_tv_and_phone_say_how_the_receiver_is_linked():
	assert layout.linked_text("gho_abc", "anna") == "Linked as anna via sign-in"
	assert layout.linked_text("github_pat_abc", "anna") == "Linked as anna via access token"
	v = dict(TV_VALUES, token_set=True, token="ghp_x", login="anna")
	assert layout.values_of("contribute", v)["github"] == "anna \u2713"
	assert layout.descriptions("contribute", v)["github"] == layout.GITHUB_LINKED_TOKEN
	assert layout.descriptions("contribute", dict(v, token="gho_x"))["github"] == layout.GITHUB_LINKED_SIGNIN


def test_phone_page_offers_sign_in_or_a_token_and_says_what_is_missing(box):
	box["token"].write_text("")
	text = body(post(box, **full_form(box, name="vuduo2")))[2]
	assert layout.LINK_MISSING in text and layout.TOKEN_LABEL in text
	assert "docs/users/tokens.md#which-token" in text
	assert layout.SIGNIN_LABEL in text  # the key of the QR code: sign-in may start from the page


def test_phone_page_shows_the_link(box):
	box["web"].login = lambda token: "anna"
	text = body(box["web"].handle("GET", {}))[2]
	assert "Linked as anna via access token" in text and layout.LINK_MISSING not in text


def test_enter_in_a_field_saves_and_never_starts_the_sign_in(box):
	box["token"].write_text("")
	text = body(post(box, **full_form(box, name="vuduo2")))[2]
	first = re.search(r'<button name="action" value="(\w+)"', text).group(1)
	assert first == "save"


# --- 6. what contributing needs is never folded away or out of sight ---------------------------------------------

def test_tv_needs_nothing_deeper_than_the_contribute_screen():
	"""The receiver name, the country and the link are on the screen Contribute scans itself, never only in Advanced
	or a screen one level deeper (the old test: never only in a folded group)."""
	for token_set in (False, True):
		v = dict(TV_VALUES, token_set=token_set)
		shown = [key for _kind, key, _label in layout.rows("contribute", v)]
		for needed in ("name", "region", "github"):
			assert needed in shown
			for deeper in ("advanced", "scan", "share", "satlist"):
				assert needed not in [key for _kind, key, _label in layout.rows(deeper, v)], (needed, deeper)
		assert "github_client_id" not in shown  # only in the settings file (an own OAuth App)
	consent = [key for _kind, key, _label in layout.rows("consent", TV_VALUES)]
	assert consent == ["region", "name", "services"]  # confirmed in the consent screen too


def test_phone_page_needs_nothing_under_the_developer_fields(box):
	box["token"].write_text("")
	text = body(box["web"].handle("GET", {}))[2]
	contribute = text[text.index('<fieldset class="contribute">'):text.index('<fieldset class="test">')]
	for needed in ('name="name"', 'name="region"', 'name="token"', layout.SIGNIN_LABEL):
		assert needed in contribute, needed
	assert "<details" not in contribute
	developers = text[text.index('<details class="developers"'):text.index("</details>", text.index('<details class="developers"'))]
	for advanced in ('name="upstream"', 'name="pr_base"', 'name="fork_owner"', 'name="sat_source"'):
		assert advanced in developers and advanced not in contribute
	assert 'name="github_client_id"' not in text and "OAuth" not in text


# --- the help texts never show the upload mode (pr/direct); the OAuth client ID is only in the settings file ---------

MODE_JARGON = re.compile(r"\bmode (pr|direct)\b|\bpr = |, optional\)")


def test_tv_help_texts_have_no_mode_jargon():
	for v in (TV_VALUES, dict(TV_VALUES, mode="direct")):
		for screen in ("contribute", "advanced", "scan", "consent"):
			texts = layout.descriptions(screen, v)
			assert not [t for t in texts.values() if MODE_JARGON.search(t)], texts
	texts = layout.descriptions("advanced", TV_VALUES)
	assert texts["fork_owner"] == layout.FORK_OWNER_HINT
	assert texts["pr_base"] == layout.PR_BASE_HINT
	assert layout.descriptions("advanced", dict(TV_VALUES, mode="direct"))["branch"] == layout.BRANCH_HINT


FORBIDDEN_IN_LABELS = re.compile(r"\b(branch|upstream|OAuth|lamedb|GUI|image)\b", re.I)


def test_labels_for_everyone_have_no_jargon():
	v = dict(TV_VALUES, tuners={"satellite", "cable"}, whats_new="3 added", previous_exists=True)
	for screen in ("main", "satellites", "contribute", "scan", "consent", "share"):
		labels = [label for _kind, _key, label in layout.rows(screen, v)]
		assert not [l for l in labels if FORBIDDEN_IN_LABELS.search(l)], (screen, labels)
	assert not [t for _k, t in layout.schedule_choices() + layout.source_choices() if FORBIDDEN_IN_LABELS.search(t)]


def test_phone_help_texts_have_no_mode_jargon(box):
	text = body(box["web"].handle("GET", {}))[2]
	assert not MODE_JARGON.search(text)
	assert layout.FORK_OWNER_HINT in text and layout.PR_BASE_HINT in text
	assert not [hint for _key, _label, hint in wc.FIELDS if MODE_JARGON.search(hint)]


def test_dutch_help_text_of_the_fork_owner(tmp_path):
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	try:
		assert i18n._(layout.FORK_OWNER_HINT) == ("Wordt automatisch ingevuld na het koppelen; alleen nodig als je fork "
			"onder een ander account staat.")
	finally:
		i18n.set_language(None)


def test_client_id_only_from_the_settings_file(box, monkeypatch):
	monkeypatch.setattr(wc.uploader, "GITHUB_CLIENT_ID", "")
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, github_client_id="Iv1.own"), sections)
	box["token"].write_text("")
	html = wc.form_html(up.load_config(str(box["conf"]))[0], {}, [], "k", False)
	assert 'name="github_client_id"' not in html and 'name="action" value="github"' in html
	# saving the page keeps the client ID of the file
	assert body(post(box, **full_form(box, name="vuduo2")))[0] == 200
	assert up.load_config(str(box["conf"]))[0]["github_client_id"] == "Iv1.own"
	source = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "c.github_client_id" not in source
