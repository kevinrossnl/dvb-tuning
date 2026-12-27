"""The setup screens for people: the first question, two status lines, the confirmation before an
upload, actions that use the values on the screen, the deviation question, short labels with a description, concrete
outcomes, one style for switches and dates, the self-test on the TV and the report in one step."""
import json
import os
import types

import pytest

from test_compat import full_enigma, load_plugin
from test_receiver import LAMEDB5, PLUGIN, RECEIVER, load
from test_screen_names import openatv7  # noqa: F401  (fixture)

import layout  # noqa: E402  (path set by test_compat/test_status_lines)

up = load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))


def values(**kw):
	v = {"contribute": True, "mode": "pr", "token_set": False, "sat_schedule": "weekly", "scan_schedule": "weekly",
		"source": "scan", "satellites": [(192, "Astra 19.2E")], "web": True, "previous_exists": True, "ours_exists": True,
		"whats_new": "", "github_signin": True}
	v.update(kw)
	return v


# --- the first question ------------------------------------------------------------------------------------------

def test_first_question_says_what_happens_and_how_to_go_back():
	q = layout.first_question()
	assert q.startswith("Welcome! Should this plugin keep your receiver's lists up to date?")
	assert "(satellites.xml)" in q and "Once a week while the receiver is in standby. The TV stays off." in q
	assert "Your channels and favourites stay as they are." in q and "go back to the list that came with your box" in q
	assert [yes for _text, yes in layout.first_answers()] == [True, False]
	assert layout.first_answers()[0][0] == "Yes, keep up to date"
	v = values()
	assert ("action", "restore", "Restore") in layout.rows("satellites", v)  # the way back exists
	assert ("sat_image", layout.USE_IMAGE) in layout.restore_choices(v)
	assert layout.screen_title("satellites") == "Update lists"
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "MessageBox, layout.first_question(), MessageBox.TYPE_YESNO, default=True," in plugin  # the default stays Yes
	assert "the TV stays off" in layout.descriptions("satellites", values())["sat_schedule"]


def test_first_question_only_when_the_plugin_is_opened(openatv7, monkeypatch):  # noqa: F811
	"""Not 60 seconds after the start over live TV, but when the plugin is opened for the first time."""
	asked = []
	monkeypatch.setattr(openatv7, "ask_first_question", lambda session, answered: asked.append(session))
	monkeypatch.setattr(openatv7.layout, "should_ask", lambda *a: True)
	monkeypatch.setattr(openatv7, "is_recording", lambda session: False)
	for name in ("Scheduler", "watch_whats_new", "selftest_if_pending", "register_web", "return_to_standby", "show_waiting_report_notice",
			"start_region_choice", "save_tuner_positions"):
		monkeypatch.setattr(openatv7, name, lambda *a, **k: None)
	monkeypatch.setattr(openatv7, "scheduler", None)
	openatv7.sessionstart(0, session="tv")
	assert asked == []
	screen = openatv7.MainScreen("tv")
	assert asked == []  # not while the screen is built
	for run in screen.onFirstExecBegin:
		run()
	assert asked == ["tv"]


# --- in use now / after the next GUI restart ---------------------------------------------------------------------

def test_the_state_remembers_what_was_in_use_before(tmp_path):
	from test_channel_lists_update import OE, PLI, paths
	target, work, state, image = paths(tmp_path)
	open(image, "wb").write(OE)
	up.install_satellites(PLI, target, work, state, image=image, force=True, now=1000)
	sat = json.load(open(state))["satellites"]
	assert sat["before"] == {"kind": "image"}
	up.mark_satellites_active(state)
	up.install_satellites(OE, target, work, state, image=image, force=True, now=2000)
	sat = json.load(open(state))["satellites"]
	assert sat["before"]["kind"] == "community" and sat["before"]["time"] == 1000 and sat["before"]["satellites"]
	up.restore_satellites("image", target, work, state, now=3000)  # still waiting: the file in use stays the same
	assert json.load(open(state))["satellites"]["before"]["time"] == 1000
	lines = layout.status_lines(json.load(open(state)), "satellites", False)
	assert lines[0].startswith("In use now: community satellites.xml") and lines[1] == "After the next GUI restart: the satellites.xml that came with the box"


# --- actions do not save, leaving asks -----------------------------------------------------------------------

def test_red_is_close_without_changes():
	assert layout.buttons("satellites", True)["red"] == "Close"
	assert layout.buttons("satellites", True, changed=True)["red"] == "Cancel"
	assert layout.buttons("test", True)["red"] == "Close"


def test_actions_use_the_values_on_the_screen_without_saving(openatv7, monkeypatch):  # noqa: F811
	used, saved = [], []
	monkeypatch.setattr(openatv7, "update_satellites", lambda answer, force=False, source=None, **k: used.append(source))
	monkeypatch.setattr(openatv7, "upload_question", lambda file, s: "sure?")
	monkeypatch.setattr(openatv7, "ask", lambda session, yes, question: yes())
	monkeypatch.setattr(openatv7, "upload", lambda file, answer, s: used.append(s["name"]))
	settings = openatv7.Settings()
	monkeypatch.setattr(settings, "save", lambda *a: saved.append(a))
	before = open(openatv7.CONF).read()
	settings.c.sat_source.value = "https://example.org/other/"
	openatv7.SubScreen(None, settings, "satellites").satellites_now()
	settings.c.contribute.value, settings.c.name.value = True, "typed-just-now"
	openatv7.SubScreen(None, settings, "contribute").upload_now()
	assert used == ["https://example.org/other/", "typed-just-now"] and saved == [] and open(openatv7.CONF).read() == before


# --- confirm the upload ---------------------------------------------------------------------------------------

@pytest.fixture
def plugin(monkeypatch, tmp_path):
	p = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(p, "SCAN_FILE", str(tmp_path / "scan.lamedb5"))
	monkeypatch.setattr(p, "STATE_FILE", str(tmp_path / "state.json"))
	return p


def test_upload_question_names_the_file_the_receiver_and_that_it_is_public(plugin, tmp_path):
	(tmp_path / "scan.lamedb5").write_text(LAMEDB5)
	s = up.normalize({"name": "my-receiver", "upstream": "example/dvb-tuning"})
	q = plugin.upload_question(plugin.SCAN_FILE, s)
	assert q.startswith("Upload the last scan (") and "4 transponders on 30.0W, 19.2E, 23.5E)" in q and "as receiver my-receiver?" in q
	assert "It becomes public in a pull request to example/dvb-tuning." in q
	(tmp_path / "lamedb5").write_text(LAMEDB5)
	assert plugin.upload_question(str(tmp_path / "lamedb5"), s).startswith("Upload the channel list of the box (")
	(tmp_path / "empty").write_text("eDVB services /5/\n")
	with pytest.raises(plugin.uploader.UploadError):
		plugin.upload_question(str(tmp_path / "empty"), s)
	block = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "ask(self.session, lambda: self.upload_confirmed(file, s), question)" in block  # default No


# --- the deviation question --------------------------------------------------------------------------------------

def test_deviation_question_in_plain_words(plugin):
	q = plugin.deviation_question({"lost": 25, "positions": 210, "transponders": 3000, "current_transponders": 3300}, True)
	assert q == ("The new satellites.xml is very different from the one you use now (25 of 210 positions missing). This may be a "
		"mistake in the project's list. Install it anyway? You can always go back with 'Restore the previous satellites.xml'.")
	assert "--force" not in q
	q = plugin.deviation_question({"lost": 0, "positions": 210, "transponders": 1500, "current_transponders": 3300}, False)
	assert "(1500 instead of 3300 transponders)" in q and "'Use the list that came with the box again'" in q
	# the way back named there exists once the file is installed
	assert ("sat_previous", layout.RESTORE_PREVIOUS) in layout.restore_choices(values(previous_exists=True))


def test_deviation_details_of_the_tool(tmp_path):
	from xml.etree import ElementTree
	from test_receiver_security import OE
	root = ElementTree.fromstring(OE)
	for i, sat in enumerate(list(root.findall("sat"))):
		if i % 4 == 0:
			root.remove(sat)
	info = up.validate_satellites(ElementTree.tostring(root))
	d = up.deviation_details(info, OE)
	assert d["lost"] >= 1 and d["positions"] > d["lost"] and d["current_transponders"] > d["transponders"]


# --- the contribute screen, descriptions, no hint line ------------------------------------------------

def test_contribute_screen_has_the_essentials_and_the_rest_one_level_deeper():
	keys = [k for kind, k, label in layout.rows("contribute", values())]
	assert keys == ["contribute", "github", "name", "region", "scan", "services"]
	# the opt-in for cable and terrestrial data: its own screen, only for the tuners of the box
	assert [k for kind, k, label in layout.rows("contribute", values(tuners={"satellite", "cable"}))][-2:] == ["share", "services"]
	assert [k for kind, k, label in layout.rows("share", values(tuners={"satellite", "cable"}))] == ["share_cable"]
	keys = [k for kind, k, label in layout.rows("share", values(tuners={"satellite", "cable", "terrestrial"}, share_terrestrial=True))]
	assert keys == ["share_cable", "share_terrestrial", "terrestrial_region"]
	assert layout.only_satellite_for({"share_cable": True}) == {"only_satellite": False}
	assert layout.only_satellite_for({}) == {"only_satellite": True}
	assert layout.values_of("contribute", values(token_set=True, login="example-user"))["github"] == "example-user \u2713"
	assert layout.values_of("contribute", values())["github"] == "not linked"
	assert "Press OK to link again" in layout.descriptions("contribute", values(token_set=True, token="ghp_x"))["github"]
	assert layout.first_selectable(["info", "header", "field"]) == 2 and layout.next_selectable(["field", "info", "field"], 0, 1) == 2


def test_every_line_has_a_short_label_and_a_description():
	for screen in ("main", "satellites", "contribute", "scan", "advanced", "consent"):
		v = values(whats_new="3 added", whats_new_date="13-12")
		texts = layout.descriptions(screen, v)
		for kind, key, label in layout.rows(screen, v):
			if kind in ("field", "action", "open"):
				assert texts.get(key), (screen, key)
			assert kind == "header" or "press OK" not in label and "(" not in label.replace("(branch:path)", "").replace("(13-12)", "").replace("(optional)", ""), label
	assert ("action", "whats_new", "What's new (13-12)") in layout.rows("satellites", values(whats_new="3 added", whats_new_date="13-12"))
	assert ("field", "source", "Scan type") in layout.rows("scan", values())
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert 'onSelectionChanged.append(screen.selection_changed)' in plugin and 'name="explanation"' in plugin
	assert '"OK: open"' not in plugin and 'name="help"' not in plugin and "MenuActions" not in plugin


def test_every_setting_on_every_screen_has_an_explanation():
	"""Whatever line the cursor stands on, the grey text says what it is ("Show what's new after an update" had none). The
	Test screen has no list: its text names the buttons."""
	kinds = {kind: dict(mode="chosen", proposal=["nl"], chosen=["nl"], neighbours=["be"], available=["be", "gb", "nl"]) for kind in ("cables", "terrestrial")}
	seen = set()
	for mode in ("pr", "direct"):
		v = values(mode=mode, contribute=True, web=True, whats_new="3 added", language_pack="fr", tuners={"satellite", "cable", "terrestrial", "atsc"},
			sat_schedule="weekly", scan_schedule="weekly", share_cable=True, share_terrestrial=True, previous_exists=True, ours_exists=True,
			satellites=[(130, "Hot Bird"), (192, "Astra")], dishes=["130", "192"], dish_positions=[130, 192], lists=kinds)
		for screen in ["main"] + [name for name, _title in layout.SCREENS if name != "test"]:
			texts = layout.descriptions(screen, v)
			lines = [key for kind, key, _label in layout.rows(screen, v) if kind in ("field", "action", "open")]
			assert [key for key in lines if not texts.get(key)] == [], screen
			seen |= set(lines)
	assert {"sat_whats_new", "sat_weekday", "sat_time", "schedule", "weekday", "time", "branch", "fork_owner", "cc:cables:be", "sat_atsc"} <= seen


def test_the_skin_boxes_fit_on_hd_and_full_hd():
	b = layout.SKIN_BOXES
	assert 10 + b["list"] <= b["description_y"] and b["description_y"] + b["description"] <= b["status_y"]
	assert b["status_y"] + b["status"] <= 530  # above the colour buttons
	assert b["list"] >= 10 * layout.LIST_STYLE["item_height"]  # more than the 6 lines of a screen for everyone
	assert layout.DESCRIPTION_FONT >= 20  # the description is easy to read from the couch
	assert b["status"] >= 6 * 17 * 1.25 and b["description"] >= layout.DESCRIPTION_LINES * layout.DESCRIPTION_FONT * 1.25
	assert layout.DESCRIPTION_LINES >= 3


# --- switches on/off, one date format -------------------------------------------------------------------------

def test_switches_are_on_off_and_dates_have_one_format():
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	for name in ("contribute", "upload", "positioner", "sat_whats_new"):
		assert "c.%s = ConfigOnOff(" % name in plugin
	assert "ConfigOnOff(default=False)) for pos, name in configured_satellites()" in plugin
	assert layout.when_text(0).count("-") == 1 and len(layout.when_text(0)) == 11
	assert "scanlogic.chance_text(nxt)" not in plugin and "layout.when_text(*nxt)" in plugin


# --- the self-test on the TV ------------------------------------------------------------------------------------

def test_self_test_screen_puts_what_to_do_first(plugin):
	results = [("INFO", "box", "Vu+ Solo 4K"), ("INFO", "image", "openATV 7.6"), ("OK", "python", "3.13.1"),
		("INFO", "tuners", "BCM7376 (FBC)"), ("INFO", "tuners", "BCM7376 (FBC)"), ("INFO", "tuners", "AVL6222"),
		("OK", "repository", "downloaded"), ("WARN", "feed", "/etc/opkg/channellistsupdate-feed.conf missing"),
		("FAIL", "space", "/tmp: 1 MB free")]
	text = plugin.selftest_screen(results)
	lines = text.split("\n")
	assert lines[0].startswith("FAIL  space:") and lines[1].strip() == "Free some space on the receiver."
	assert lines[2].startswith("WARN  feed:") and "install the plugin again" in lines[3]
	assert "Tuners: 2× BCM7376, 1× AVL6222" in text and "Box: Vu+ Solo 4K" in text
	assert text.index("DETAILS") > text.index("Tuners:")
	ok = plugin.selftest_screen([r for r in results if r[0] not in ("WARN", "FAIL")])
	assert ok.startswith("Everything OK (2 checks)")


def test_self_test_screen_summary_in_singular_and_plural(plugin):
	results = [("OK", "python", "3.13.1"), ("OK", "repository", "downloaded"), ("WARN", "feed", "missing"),
		("FAIL", "space", "/tmp: 1 MB free")]
	assert plugin.selftest_screen(results).split("\n")[-1] == "2 OK, 1 warning, 1 failure"
	assert plugin.selftest_screen(results + results[2:]).split("\n")[-1] == "2 OK, 2 warnings, 2 failures"


def test_tune_test_text_matches_the_count():
	from test_receiver import sl
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "%(count)d transponders of a position, only on a free tuner." in plugin and '{"count": scanlogic.TUNE_TEST_COUNT}' in plugin
	assert sl.TUNE_TEST_COUNT == 3


# --- report in one step -----------------------------------------------------------------------------------------

def test_report_qr_points_to_the_phone_page_with_its_key():
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	block = plugin[plugin.index("class ReportScreen(QrScreen):"):plugin.index("# --- entry points")]
	assert 'webconfig.page_url(box_ip(), openwebif_value("port", 80), self.key) + "&report=1"' in block
	assert "self.onClose.append(web_keys.revoke)" in block


def test_tuner_short_names():
	assert layout.tuner_short("Tuner A: Vuplus DVB-S NIM(7376 FBC) (DVB-S2) (FBC)") == "7376 FBC"
	assert layout.tuner_short("Tuner I: Vuplus DVB-S NIM(AVL6222) (DVB-S2)") == "AVL6222"
	assert layout.tuner_short("BCM45208 (DVB-S2) (positioner, unicable)") == "BCM45208"


def test_the_consent_screen_shows_every_line_without_scrolling(plugin, monkeypatch):
	"""Under the text of the consent screen the list holds CONSENT_ROWS lines (the four of today, room for six), and the
	description and the status still fit above the colour buttons, on HD and full HD skins."""
	import re
	values = dict(dishes=["192"], scan_schedule="weekly", source="scan")
	assert len(layout.rows("consent", values)) <= layout.CONSENT_ROWS == 6
	intro = plugin.ConsentScreen.intro
	b = layout.skin_boxes(intro)
	assert b["list"] - intro >= layout.CONSENT_ROWS * layout.LIST_STYLE["item_height"]
	assert 10 + b["list"] <= b["description_y"] and b["description_y"] + b["description"] <= b["status_y"]
	assert b["description"] >= layout.DESCRIPTION_LINES * layout.DESCRIPTION_FONT * 1.25
	assert b["status"] >= 2 * 17 * 1.25 and b["status_y"] + b["status"] <= 530  # the missing country and dish lines
	assert layout.skin_boxes(0) == layout.SKIN_BOXES
	for factor in (1.0, 1.5):
		monkeypatch.setattr(plugin, "scale", lambda f=factor: f)
		xml = plugin.skin("consent", intro=intro)
		y = lambda name: [int(v) for v in re.search(r'name="%s" position="(\d+),(\d+)" size="(\d+),(\d+)"' % name, xml).groups()]
		_x, iy, _w, ih = y("intro")
		_x, ly, _w, lh = y("config")
		_x, dy, _w, dh = y("explanation")
		_x, sy, _w, sh = y("status")
		_x, ky, _w, _h = y("key_red")
		item = int(layout.LIST_STYLE["item_height"] * factor)
		assert iy + ih <= ly and lh >= layout.CONSENT_ROWS * item, factor
		assert ly + lh <= dy and dy + dh <= sy and sy + sh <= ky, factor
