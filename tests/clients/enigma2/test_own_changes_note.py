"""The note about what an update changed for this box: once after switching on, only for the user's own satellites and
regions, without a button and without taking a key, never over anything else than live TV."""
import json
import types

import pytest

from test_compat import full_enigma, load_plugin
from test_i18n import LANGUAGES, mo_dir


def entry(short="19.2E", kind="satellites", told=False, **kw):
	return dict({"kind": kind, "name": short + " Astra", "short": short, "added": 0, "removed": 0, "changed": 0, "lines": [], "told": told}, **kw)


STATE = {"own_changes": {"satellites": [entry(added=2, removed=1, lines=["+ 11100 H 27500", "- 12188 V 27500"])],
	"terrestrial": [entry("Gelderland", "terrestrial", changed=1, lines=["~ 474 MHz"])]}}


class Timer:
	made = []

	def __init__(self):
		self.callback, self.started = [], []
		Timer.made.append(self)

	def start(self, ms, once=False):
		self.started.append((ms, once))

	def stop(self):
		pass

	def fire(self):
		for fn in list(self.callback):
			fn()


@pytest.fixture
def box(monkeypatch, tmp_path):
	"""The plugin, with a session that shows the InfoBar."""
	Timer.made = []
	plugin = load_plugin(monkeypatch, dict(full_enigma(), eTimer=Timer))
	monkeypatch.setattr(plugin, "STATE_FILE", str(tmp_path / "state.json"))
	monkeypatch.setattr(plugin, "read_conf", lambda *a, **k: ({}, {"satellites": dict(b.conf)}))
	monkeypatch.setattr(plugin, "in_standby", lambda: b.standby)
	infobar = object()
	monkeypatch.setattr(plugin, "live_tv_in_front", lambda session: session.current_dialog is infobar)
	b = types.SimpleNamespace(plugin=plugin, conf={}, standby=False, shown=[], deleted=[], infobar=infobar)

	class Session:
		current_dialog = infobar

		def instantiateDialog(self, screen, *args, **kw):
			dialog = types.SimpleNamespace(screen=screen, args=args, visible=False)
			dialog.show = lambda: b.shown.append(dialog)
			return dialog

		def deleteDialog(self, dialog):
			b.deleted.append(dialog)

		def open(self, *a, **k):
			raise AssertionError("a screen that takes the keys")
		openWithCallback = open
	b.session = Session()
	plugin.uploader.save_json(plugin.STATE_FILE, STATE)
	return b


def switch_on(b):
	n = len(Timer.made)
	b.plugin.show_own_changes_later(b.session)
	for t in Timer.made[n:]:
		t.fire()


def told(b):
	return [e["told"] for v in b.plugin.uploader.load_json(b.plugin.STATE_FILE)["own_changes"].values() for e in v]


def test_the_note_comes_once_and_goes_by_itself(box):
	switch_on(box)
	(dialog,) = box.shown
	assert dialog.args[0] == ("Changed for your satellites and regions:\n19.2E: 2 added, 1 removed\nGelderland: 1 changed")
	assert told(box) == [True, True]
	hide = Timer.made[-1]
	assert hide.started == [(box.plugin.OWN_NOTE_SECONDS * 1000, True)]
	hide.fire()
	assert box.deleted == [dialog]
	switch_on(box)
	assert len(box.shown) == 1


def test_nothing_for_this_box_no_note(box):
	for state in ({}, {"own_changes": {}}, {"own_changes": {"satellites": []}}, {"own_changes": "x"}, {"own_changes": {"satellites": [entry(added=1, told=True)]}}):
		box.plugin.uploader.save_json(box.plugin.STATE_FILE, state)
		switch_on(box)
	assert box.shown == [] and Timer.made == []  # not even a timer


def test_the_setting_switches_it_off_and_the_news_stays(box):
	box.conf["whats_new"] = "no"
	switch_on(box)
	assert box.shown == [] and told(box) == [False, False]


@pytest.mark.parametrize("what", ["menu", "standby"])
def test_only_over_live_tv_else_the_next_time(box, what):
	if what == "menu":
		box.session.current_dialog = object()  # a menu, a recording that plays, a question of enigma2
	else:
		box.standby = True
	switch_on(box)
	assert box.shown == [] and told(box) == [False, False]
	box.session.current_dialog, box.standby = box.infobar, False
	switch_on(box)
	assert len(box.shown) == 1


def test_the_note_names_at_most_three(box):
	state = {"own_changes": {"satellites": [entry("%d.0E" % n, added=1) for n in range(5)]}}
	lines = box.plugin.changes.own_note(state).split("\n")
	assert lines[1:] == ["0.0E: 1 added", "1.0E: 1 added", "2.0E: 1 added", "and 2 more"]


def test_a_long_name_is_cut(box):
	state = {"own_changes": {"terrestrial": [entry("x" * 90, "terrestrial", added=1)]}}
	assert len(box.plugin.changes.own_note(state).split("\n")[1]) <= 60


def test_whats_new_starts_with_the_own_changes(box):
	lines = box.plugin.changes.own_details(STATE)
	assert lines == ["Changed for your satellites and regions:", "19.2E Astra: 2 added, 1 removed", "  + 11100 H 27500", "  - 12188 V 27500",
		"Gelderland Astra: 1 changed", "  ~ 474 MHz"]
	assert box.plugin.changes.own_details({}) == []


ZERO = {"satellites": 0, "new_transponders": 0, "removed_transponders": 0, "changed_transponders": 0, "new_satellites": 0, "removed_satellites": 0}
RUN_NOTHING = {"generated": "2026-12-22 03:00 UTC", "summary": "No changes.", "counts": ZERO, "satellites": []}
RUN = {"generated": "2026-12-22 03:00 UTC", "summary": "1 satellite changed", "counts": dict(ZERO, satellites=1, changed_transponders=1),
	"satellites": [{"position": 130, "name": "Hotbird 13.0E", "changed": 1, "lines": ["Changed: 11039 H"]}]}
FIRST = {"generated": "2026-12-22", "summary": "x", "satellites": [], "replaces_image": True, "total_satellites": 2, "total_transponders": 9}
OWN = {"own_changes": {"satellites": [entry(added=1, lines=["+ 11100 H 27500"])]}}
OWN_LINES = ["Changed for your satellites and regions:", "19.2E Astra: 1 added", "  + 11100 H 27500"]
LIST = "Newest version of the satellite list: "


def parsed(box, run):
	return box.plugin.changes.parse(json.dumps(run).encode())


def test_no_changes_of_the_project_is_not_shown_under_a_change_of_this_box(box):
	"""Seen on a receiver: "no changes (22-12)" under "19.2E: 1 added". It was about the last run of the project."""
	c = box.plugin.changes
	for run in (RUN_NOTHING, {k: v for k, v in RUN_NOTHING.items() if k != "counts"}, None):  # also a file without numbers
		assert c.whats_new_lines(OWN, parsed(box, run) if run else None) == OWN_LINES
		assert c.whats_new_news(OWN, parsed(box, run) if run else None) == ["19.2E: 1 added"]


def test_the_line_about_the_list_says_so(box):
	c = box.plugin.changes
	assert c.whats_new_lines({}, parsed(box, RUN_NOTHING)) == [LIST + "no changes (22-12)", ""]
	assert c.whats_new_news({}, parsed(box, RUN_NOTHING)) == [LIST + "no changes"]
	summary = LIST + "transponders: 0 new, 0 removed, 1 changed on 1 satellite"
	assert c.whats_new_lines(OWN, parsed(box, RUN)) == OWN_LINES + ["", summary + " (22-12)", "", "Hotbird 13.0E: 1 changed", "  Changed: 11039 H"]
	assert c.whats_new_news(OWN, parsed(box, RUN)) == ["19.2E: 1 added", summary]
	# the first installation is about this box
	assert c.whats_new_lines({}, parsed(box, FIRST))[0] == "replaces the satellites.xml that came with the box (2 satellites, 9 transponders) (22-12)"
	assert c.whats_new_lines({}, None) == ["Nothing is known about the changes of this version."]


def test_a_list_of_chosen_satellites_counts_its_changes(box):
	"""The tool saves the changes of the chosen satellites with empty counts: that is not "no changes"."""
	run = box.plugin.uploader.changes_of_positions(RUN, [130])
	assert run["counts"] == {}
	assert box.plugin.changes.whats_new_news({}, parsed(box, run)) == [LIST + "transponders: 0 new, 0 removed, 1 changed on 1 satellite"]


@pytest.fixture
def screen(box, monkeypatch, tmp_path):
	"""Opens "What's new" -> (its title, its text)."""
	plugin, titles, texts = box.plugin, [], []
	monkeypatch.setattr(plugin, "CHANGES_FILE", str(tmp_path / "changes.json"))
	monkeypatch.setattr(plugin, "ScrollLabel", lambda text: texts.append(text) or types.SimpleNamespace(pageUp=None, pageDown=None))
	monkeypatch.setattr(plugin, "scale", lambda: 1.0)
	for name, stub in {"setTitle": lambda self, title: titles.append(title), "close": None, "__getitem__": lambda self, k: vars(self)[k],
			"__setitem__": lambda self, k, v: vars(self).update({k: v})}.items():
		monkeypatch.setattr(plugin.WhatsNewScreen, name, stub, raising=False)
	monkeypatch.setattr(plugin.uploader, "network_target", lambda kind: str(tmp_path / "none"))
	plugin.uploader.save_json(plugin.CHANGES_FILE, RUN_NOTHING)
	plugin.uploader.save_json(plugin.STATE_FILE, OWN)

	def opened():
		made = plugin.WhatsNewScreen(box.session)
		return titles[-1], texts[-1], made.skin
	return opened


def test_the_screen_shows_these_lines(box, screen):
	assert screen()[1] == "\n".join(OWN_LINES) and told(box) == [True]


@pytest.mark.parametrize("lang", [None] + LANGUAGES)
def test_the_title_is_not_about_one_file_and_the_phone_page_has_the_same(box, screen, tmp_path, lang):
	"""cables.xml, terrestrial.xml and atsc.xml stand on this screen too: "What's new in satellites.xml" was wrong for them."""
	import html
	import i18n
	import webconfig
	plugin = box.plugin
	if lang:
		folder = mo_dir(tmp_path, lang)
		assert plugin.set_language(lang, folder) and i18n.set_language(lang, folder)
	try:
		title, _text, skin = screen()
		page = webconfig.form_html(webconfig.uploader.normalize({}), {}, [], "key", False, whats_new=["x"])
	finally:
		plugin.set_language(None)
		i18n.set_language(None)
	assert title and ".xml" not in title and "satellites.xml" not in skin.split("\n")[0]
	assert "<label>%s</label><pre>x</pre>" % html.escape(title, quote=True) in page
	assert (title == "What's new") is (lang is None)


def test_the_phone_page_shows_the_same(box, tmp_path):
	import webconfig
	box.plugin.uploader.save_json(str(tmp_path / "changes.json"), RUN_NOTHING)
	web = webconfig.WebConfig(str(tmp_path / "x.conf"), None, changes_file=str(tmp_path / "changes.json"), changes_state=lambda: OWN)
	assert web.whats_new() == OWN_LINES
	web.changes_state = lambda: {}
	assert web.whats_new() == [LIST + "no changes (22-12)", ""]
	web.changes_file = str(tmp_path / "none")
	assert web.whats_new() == []


def test_the_old_popup_is_gone(box):
	assert not hasattr(box.plugin, "show_whats_new_notice")


def test_live_tv_is_the_infobar_without_anything_on_it(monkeypatch):
	import sys
	plugin = load_plugin(monkeypatch, full_enigma())
	bar = object()
	module = types.ModuleType("Screens.InfoBar")
	module.InfoBar = types.SimpleNamespace(instance=bar)
	monkeypatch.setitem(sys.modules, "Screens.InfoBar", module)
	assert plugin.live_tv_in_front(types.SimpleNamespace(current_dialog=bar)) is True
	assert plugin.live_tv_in_front(types.SimpleNamespace(current_dialog=object())) is False
	module.InfoBar.instance = None
	assert plugin.live_tv_in_front(types.SimpleNamespace(current_dialog=None)) is False
