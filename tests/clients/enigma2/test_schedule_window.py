"""Time window of the schedules ([scan] and [satellites] "window"): a job starts only within that many minutes after
its scheduled time, a missed window waits for the next one, and the GUI restart for a new satellites.xml follows the
window of [satellites]. window = 0 keeps the old behaviour (a missed time is caught up whenever possible)."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"))
sys.path.insert(0, str(ROOT / "clients" / "common"))
import layout  # noqa: E402
import scanlogic  # noqa: E402
import webconfig  # noqa: E402

from test_compat import full_enigma, load_plugin  # noqa: E402


def local(y, mo, d, h, mi):
	return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))


def weekly(day, at, window):
	return scanlogic.scan_settings({"schedule": "weekly", "weekday": str(day), "time": at, "window": str(window)})


def daily(at, window):
	return scanlogic.scan_settings({"schedule": "daily", "time": at, "window": str(window)})


# --- settings ---------------------------------------------------------------------------------------------------

def test_window_default_zero_and_round_trip():
	assert scanlogic.scan_settings({})["window"] == 0
	assert layout.sat_settings({"satellites": {}})["window"] == 0
	s = scanlogic.scan_settings({"window": "55"})
	assert s["window"] == 55 and scanlogic.scan_settings(scanlogic.scan_section(s)) == s
	sat = layout.sat_settings({"satellites": {"schedule": "weekly", "weekday": "3", "time": "11:05", "window": "55"}})
	assert sat["window"] == 55 and layout.sat_settings({"satellites": layout.sat_section(sat)}) == sat
	for bad in ("-5", "abc", "721", ""):
		assert scanlogic.scan_settings({"window": bad})["window"] == 0
		assert layout.sat_settings({"satellites": {"window": bad}})["window"] == 0


def test_older_settings_without_window_keep_catching_up():
	"""A settings file of an earlier version has no "window": nothing changes for those boxes."""
	sections, _changed = layout.fill_in({"satellites": {"schedule": "weekly", "weekday": "6", "time": "04:15"}, "plugin": {"asked": "yes", "contribute": "no"}})
	assert layout.sat_settings(sections)["window"] == 0


# --- when a job may start ---------------------------------------------------------------------------------------

def test_window_zero_behaves_as_before():
	s = weekly(3, "11:05", 0)  # Thursday
	slot = local(2026, 12, 17, 11, 5)
	assert scanlogic.is_due(slot + 60, s, 0)
	assert scanlogic.is_due(slot + 3 * 86400, s, slot - 86400)  # days later, still caught up
	assert not scanlogic.is_due(slot + 3 * 86400, s, slot + 60)
	assert scanlogic.in_window(slot - 3600, s)  # no window: always
	assert scanlogic.next_chance(slot + 60, s, 0) == (local(2026, 12, 24, 11, 5), None)
	assert scanlogic.restart_chance(slot + 60, s) is None


def test_job_starts_only_within_the_window():
	s = weekly(3, "11:05", 55)
	slot = local(2026, 12, 17, 11, 5)
	assert not scanlogic.is_due(slot - 60, s, 0)
	assert scanlogic.is_due(slot, s, 0) and scanlogic.is_due(slot + 54 * 60, s, 0)
	assert not scanlogic.is_due(slot + 55 * 60, s, 0)  # the end of the window is outside
	assert not scanlogic.is_due(slot + 10 * 3600, s, 0)  # no catch-up in the night


def test_a_missed_window_waits_for_the_next_one():
	s = weekly(3, "11:05", 55)
	slot = local(2026, 12, 17, 11, 5)
	last_week = slot - 7 * 86400
	# within the window but the box was on: still due, the next chance is the current window
	assert scanlogic.next_chance(slot + 600, s, last_week) == (slot, slot + 55 * 60)
	assert scanlogic.chance_text(scanlogic.next_chance(slot + 600, s, last_week), day=True) == "Thu 11:05–12:00"
	# missed: nothing until the next Thursday
	for later in (slot + 3600, slot + 86400, slot + 6 * 86400):
		assert not scanlogic.is_due(later, s, last_week)
		assert scanlogic.next_chance(later, s, last_week) == (slot + 7 * 86400, slot + 7 * 86400 + 55 * 60)
	assert scanlogic.is_due(local(2026, 12, 24, 11, 30), s, last_week)


def test_window_across_midnight_and_the_end_of_the_week():
	d = daily("23:30", 60)
	assert scanlogic.is_due(local(2026, 12, 18, 0, 15), d, local(2026, 12, 17, 0, 0))  # window of the day before
	assert not scanlogic.is_due(local(2026, 12, 18, 0, 31), d, 0)
	assert scanlogic.next_chance(local(2026, 12, 18, 0, 31), d, 0) == (local(2026, 12, 18, 23, 30), local(2026, 12, 19, 0, 30))
	w = weekly(6, "23:40", 50)  # Sunday 23:40 until Monday 00:30
	monday = local(2026, 12, 21, 0, 20)
	assert scanlogic.in_window(monday, w) and scanlogic.is_due(monday, w, local(2026, 12, 14, 0, 0))
	assert not scanlogic.in_window(local(2026, 12, 21, 0, 31), w)
	assert scanlogic.restart_chance(monday, w) == (local(2026, 12, 20, 23, 40), local(2026, 12, 21, 0, 30))
	assert scanlogic.restart_chance(local(2026, 12, 21, 1, 0), w) == (local(2026, 12, 27, 23, 40), local(2026, 12, 28, 0, 30))


def test_late_scheduled_times_find_the_right_day():
	"""Before: the day before was found by going back 24 hours plus 2, which for a time from 22:00 gave the same day,
	so a slot in the future counted as passed and a daily job at 23:30 ran again at every check after midnight."""
	d = daily("23:30", 0)
	after_midnight = local(2026, 12, 18, 0, 15)
	assert scanlogic.last_slot(after_midnight, d) == local(2026, 12, 17, 23, 30)
	assert not scanlogic.is_due(after_midnight, d, local(2026, 12, 17, 23, 31))
	assert scanlogic.next_slot(local(2026, 12, 17, 23, 45), d) == local(2026, 12, 18, 23, 30)
	w = weekly(6, "23:50", 0)
	assert scanlogic.last_slot(local(2026, 12, 21, 0, 5), w) == local(2026, 12, 20, 23, 50)
	assert scanlogic.next_slot(local(2026, 12, 21, 0, 5), w) == local(2026, 12, 27, 23, 50)
	# across the change to and from summer time (Europe: last Sunday of March and October)
	assert scanlogic.next_slot(local(2027, 3, 27, 12, 0), daily("03:30", 0)) == local(2027, 3, 28, 3, 30)
	assert scanlogic.last_slot(local(2026, 10, 26, 1, 0), daily("23:30", 0)) == local(2026, 10, 25, 23, 30)


def test_an_off_schedule_has_no_window():
	off = scanlogic.scan_settings({"schedule": "off", "window": "30"})
	assert scanlogic.in_window(0, off) and scanlogic.restart_chance(0, off) is None and not scanlogic.is_due(1e9, off, 0)


def test_self_test_line():
	s = weekly(3, "11:05", 55)
	line = scanlogic.schedule_report(local(2026, 12, 17, 12, 30), "satellites.xml update", s, 0)
	assert line == "satellites.xml update: weekly on Thursday at 11:05, only within 55 minutes after the time; next chance: Thu 11:05–12:00"
	assert "caught up whenever possible" in scanlogic.schedule_report(0, "scan", weekly(3, "11:05", 0))
	assert scanlogic.schedule_report(0, "scan", scanlogic.scan_settings({"schedule": "off"})) == "scan: off"


# --- screens, phone page, status --------------------------------------------------------------------------------

def test_window_field_on_the_screens():
	"""One "Catch up a missed time" in Advanced for both windows."""
	v = dict(contribute=True, sat_schedule="weekly", scan_schedule="weekly", source="scan")
	assert ("field", "catch_up", "Catch up a missed time") in layout.rows("advanced", v)
	for screen in ("satellites", "scan"):
		assert not [r for r in layout.rows(screen, v) if r[1] in ("window", "sat_window", "catch_up")]
	assert "caught up later" in layout.descriptions("advanced", v)["catch_up"]
	assert layout.window_value({"window": 55, "sat_window": 55}) == "55" and layout.window_value({"window": 5, "sat_window": 55}) == "own"


def test_phone_page_window_fields():
	sections = {"satellites": {"schedule": "weekly", "window": "55"}, "scan": {"window": "0"}, "plugin": {"contribute": "no", "asked": "yes"}}
	html = webconfig.form_html({}, sections, [], "", False)
	assert '<option value="own" selected>' in html and 'name="sat_window"' not in html  # the two differ: own setting
	html = webconfig.form_html({}, dict(sections, scan={"window": "55"}), [], "", False)
	assert '<option value="55" selected>only within 55 min</option>' in html
	out, new, problem, _d = webconfig.apply_form({"catch_up": "90"}, {}, sections, [])
	assert not problem and new["satellites"]["window"] == "90" and new["scan"]["window"] == "90"
	assert webconfig.apply_form({"catch_up": "x"}, {}, sections, [])[2] == webconfig.window_error(None)
	out, new, problem, _d = webconfig.apply_form({"sat_window": "50", "window": "30"}, {}, sections, [])
	assert not problem and new["satellites"]["window"] == "50" and new["scan"]["window"] == "30"
	out, new, problem, _d = webconfig.apply_form({}, {}, sections, [])
	assert new["satellites"]["window"] == "55"  # a form without the field keeps it
	for bad in ("-1", "721", "x"):
		assert webconfig.apply_form({"sat_window": bad}, {}, sections, [])[2] == webconfig.window_error(None)
		assert webconfig.apply_form({"window": bad}, {}, sections, [])[2] == webconfig.window_error(None)


def test_status_shows_a_file_that_is_not_active_yet():
	state = {"satellites": {"time": 1, "ok": True, "active": False, "satellites": 212}}
	lines = layout.status_lines(state, "satellites", True, restart_when="17-12 11:05–12:00")
	assert lines[1] == "After the next GUI restart: community satellites.xml, 212 satellites (01-01 01:00) (GUI restart 17-12 11:05\u201312:00 or by you)".replace(
		"01-01 01:00", layout.when_text(1))
	assert layout.status_lines(state, "satellites", True)[1].startswith("After the next GUI restart: community satellites.xml")
	state["satellites"]["active"] = True
	assert layout.status_lines(state, "satellites", True, restart_when="x") == ["In use now: community satellites.xml, 212 satellites (%s)" % layout.when_text(1)]


def test_status_after_going_back_to_the_image_file():
	# "Use the satellites.xml of the image again": our file is gone, the image's file is used after the restart.
	state = {"satellites": {"time": 1, "ok": True, "active": False, "message": "removed /etc/enigma2/satellites.xml"}}
	lines = layout.status_lines(state, "satellites", False, restart_when="17-12 11:05–12:00")
	assert lines[1] == "After the next GUI restart: the satellites.xml that came with the box (GUI restart 17-12 11:05–12:00 or by you)"
	assert layout.status_lines(state, "satellites", False)[1] == "After the next GUI restart: the satellites.xml that came with the box"


def test_status_after_going_back_in_dutch(tmp_path):
	import i18n
	from test_i18n import mo_dir
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	try:
		state = {"satellites": {"time": 1, "ok": True, "active": False, "before": {"kind": "community"}}}
		assert layout.status_lines(state, "satellites", False, restart_when="x") == ["Nu in gebruik: community-satellites.xml",
			"Na de volgende GUI-herstart: de satellites.xml die bij de box hoort (GUI-herstart x of door jou)"]
	finally:
		i18n.set_language(None)


# --- the GUI restart after an update ----------------------------------------------------------------------------

def scheduler(monkeypatch, tmp_path, window, standby=True, recording=False, timers=(), started=None):
	plugin = load_plugin(monkeypatch, full_enigma())
	state = tmp_path / "state.json"
	json.dump({"satellites": {"time": 100, "installed_time": 100, "ok": True, "active": False}}, open(state, "w"))
	sections = {"satellites": {"schedule": "weekly", "weekday": "3", "time": "11:05", "window": str(window)}}
	restarts = []
	monkeypatch.setattr(plugin, "STATE_FILE", str(state))
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, sections))
	monkeypatch.setattr(plugin, "in_standby", lambda: standby)
	monkeypatch.setattr(plugin, "is_recording", lambda session: recording)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: list(timers))
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "restart_gui", lambda to_standby: restarts.append(to_standby))
	monkeypatch.setattr(plugin.uploader, "enigma2_started", lambda *a, **k: started)
	s = object.__new__(plugin.Scheduler)
	s.session = None
	return plugin, s, restarts, state


def test_restart_within_the_window_in_standby(monkeypatch, tmp_path):
	plugin, s, restarts, _state = scheduler(monkeypatch, tmp_path, 55)
	assert s.activate_satellites(local(2026, 12, 17, 11, 20)) and restarts == [True]


def test_restart_outside_the_window_waits_for_the_next_one(monkeypatch, tmp_path):
	plugin, s, restarts, state = scheduler(monkeypatch, tmp_path, 55)
	for now in (local(2026, 12, 17, 12, 0), local(2026, 12, 18, 3, 0), local(2026, 12, 24, 11, 4)):
		assert not s.activate_satellites(now)
	assert restarts == [] and json.load(open(state))["satellites"]["active"] is False  # the file stays ready
	assert plugin.restart_when(layout.sat_settings({"satellites": {"schedule": "weekly", "weekday": "3", "time": "11:05", "window": "55"}}),
		local(2026, 12, 17, 12, 0)) == "24-12 11:05–12:00"
	assert s.activate_satellites(local(2026, 12, 24, 11, 6)) and restarts == [True]


def test_restart_in_the_window_still_needs_standby_and_no_recording(monkeypatch, tmp_path):
	now = local(2026, 12, 17, 11, 20)
	for kw in ({"standby": False}, {"recording": True}, {"timers": [now + 90]}):
		_p, s, restarts, _st = scheduler(monkeypatch, tmp_path, 55, **kw)
		assert not s.activate_satellites(now) and restarts == []


def test_window_zero_restarts_whenever_the_receiver_allows_it(monkeypatch, tmp_path):
	_p, s, restarts, _st = scheduler(monkeypatch, tmp_path, 0)
	assert s.activate_satellites(local(2026, 12, 19, 3, 0)) and restarts == [True]


def test_a_restart_by_the_user_activates_the_file(monkeypatch, tmp_path):
	"""The user restarted the GUI (menu, reboot) after the installation: the new file is used, nothing waits."""
	_p, s, restarts, state = scheduler(monkeypatch, tmp_path, 55, started=500.0)
	assert not s.activate_satellites(local(2026, 12, 17, 11, 20)) and restarts == []
	assert json.load(open(state))["satellites"]["active"] is True


# --- a job that was aborted ------------------------------------------------------------------------------

def test_aborted_job_is_due_again():
	"""A scheduled scan aborted by a recording or by switching the box on is tried again in the same slot (within its
	window), at most scanlogic.MAX_TRIES_PER_SLOT times; before, a weekly job then waited a whole week."""
	s = weekly(3, "11:05", 120)
	slot = local(2026, 12, 17, 11, 5)
	state = {"scheduled": slot - 7 * 86400}
	for n in range(scanlogic.MAX_TRIES_PER_SLOT):
		start = slot + 60 + n * 600
		assert scanlogic.is_due(start, s, state.get("scheduled", 0)), n
		scanlogic.job_started(state, start, s)
		assert not scanlogic.is_due(start + 300, s, state["scheduled"])  # not twice at the same time
		again = scanlogic.job_aborted(state)
		assert again is (n + 1 < scanlogic.MAX_TRIES_PER_SLOT)
	assert not scanlogic.is_due(slot + 3600, s, state["scheduled"])  # the last try counts: next week
	# The next slot starts counting again.
	nxt = slot + 7 * 86400 + 60
	assert scanlogic.is_due(nxt, s, state["scheduled"])
	scanlogic.job_started(state, nxt, s)
	assert scanlogic.job_aborted(state) is True and scanlogic.is_due(nxt + 600, s, state["scheduled"])


def test_a_job_that_ended_normally_is_not_repeated():
	s = daily("03:00", 0)
	slot = local(2026, 12, 17, 3, 0)
	state = {}
	scanlogic.job_started(state, slot + 60, s)
	assert not scanlogic.is_due(slot + 3600, s, state["scheduled"])
