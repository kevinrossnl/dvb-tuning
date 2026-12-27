"""A box whose tuners have no satellite set (seen on a Uno4K with OpenATV 8.0.1: no config.Nims line in
/etc/enigma2/settings): the scheduled scan did nothing at all. Nothing was saved in the state ("last scan: never"
on the status screen and in the self-test), and the self-test did not say that the scan can not work."""
import json
import time
import types

import pytest

from test_receiver import load  # noqa: F401  (sets the path)
from test_robustness import plugin  # noqa: F401  (fixture)
from test_user_first import selftest, up

NO_SATS = "no satellites configured for the tuners"


def day_at(hour, minute=0, day=0):
	t = time.localtime(time.time() - 86400 * 3)
	return time.mktime((t.tm_year, t.tm_mon, t.tm_mday + day, hour, minute, 0, 0, 0, -1))


def scheduled(plugin, monkeypatch, conf, positions=()):
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, conf))
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [(p, "sat %d" % p) for p in positions])
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	monkeypatch.setattr(plugin.Scheduler, "activate_satellites", lambda self, now: False)
	monkeypatch.setattr(plugin.Scheduler, "satellites_due", lambda self, now, sections, state: False)
	return plugin.Scheduler(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[])))


def state_of(plugin):
	with open(plugin.STATE_FILE) as f:
		return json.load(f)


def test_a_scan_without_satellites_on_the_tuners_is_saved_as_failed(plugin, monkeypatch):
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [])
	calls = []
	assert plugin.scan(types.SimpleNamespace(), lambda ok, m: calls.append((ok, str(m))), sections={"scan": {"source": "scan"}}) is None
	assert calls == [(False, NO_SATS)]
	scan = state_of(plugin)["scan"]
	assert scan["ok"] is False and NO_SATS in scan["message"]
	assert plugin.active_job.name is None
	# the status screen and the self-test show it, translated like the other scan messages
	assert plugin.layout.failure_reason(scan["message"]) == NO_SATS
	assert any(NO_SATS in str(line[2]) and line[0] == selftest.WARN for line in selftest.last_runs(state_of(plugin)))


def test_the_scheduled_scan_without_satellites_is_not_tried_every_minute(plugin, monkeypatch):
	"""The failed run counts for its scheduled time: no retry loop, the next scheduled time runs as usual."""
	conf = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "daily", "time": "03:00", "source": "scan", "upload": "yes"}}
	s = scheduled(plugin, monkeypatch, conf)
	started = []
	real_scan = plugin.scan
	monkeypatch.setattr(plugin, "scan", lambda *a, **k: started.append(1) or real_scan(*a, **k))
	first = day_at(3, 5)
	s.run_due(first)
	assert started == [1] and not s.busy and s.job is None
	state = state_of(plugin)
	assert state["scan"]["ok"] is False and NO_SATS in state["scan"]["message"]
	assert not state.get("scheduled_retry_at")
	for minutes in (1, 2, 10, 60, 600):
		s.run_due(first + 60 * minutes)
	assert started == [1]
	s.run_due(day_at(3, 5, day=1))  # the next scheduled time
	assert started == [1, 1]


def facts(plugin, monkeypatch, conf, positions):
	monkeypatch.setattr(plugin, "read_conf", lambda: (up.normalize({}), conf))
	monkeypatch.setattr(plugin, "feature_results", lambda: [])
	monkeypatch.setattr(plugin, "tuner_results", lambda: [])
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [(p, "sat") for p in positions])
	return [line for line in plugin.selftest_facts() if line[1] == "tuners"]


def warned(lines):
	return [line for line in lines if line[0] == selftest.WARN and "Tuner configuration" in str(line[2])]


def test_the_self_test_warns_when_the_scan_is_on_and_no_tuner_has_a_satellite(plugin, monkeypatch):
	on = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "weekly", "source": "scan"}}
	lines = warned(facts(plugin, monkeypatch, on, []))
	assert len(lines) == 1
	text = str(lines[0][2])
	assert "Menu > Setup > Service searching > Tuner configuration" in text and "the box's channel list" in text
	assert warned(facts(plugin, monkeypatch, dict(on, scan={"schedule": "daily", "source": "full"}), []))
	# satellites set, the box's channel list as source, or the scan off: nothing to warn about
	assert not warned(facts(plugin, monkeypatch, on, [192]))
	assert not warned(facts(plugin, monkeypatch, dict(on, scan={"schedule": "weekly", "source": "lamedb"}), []))
	assert not warned(facts(plugin, monkeypatch, {"plugin": {"contribute": "no"}, "scan": {"schedule": "off"}}, []))


def test_the_self_test_of_the_plugin_warns_once(plugin, monkeypatch, tmp_path):
	"""The plugin knows the tuners (enigma2); the part without enigma2 must not add a second warning."""
	conf = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "weekly", "source": "scan"}}
	lines = facts(plugin, monkeypatch, conf, [])
	monkeypatch.setattr(plugin, "current_state", lambda: {"scan": {"time": 1797000000, "ok": False, "message": NO_SATS}})
	monkeypatch.setattr(plugin.uploader, "urllib_transport", lambda *a, **k: (404, b""))
	real_run = plugin.selftest.run
	monkeypatch.setattr(plugin.selftest, "run", lambda *a, **k: real_run(*a, **dict(k, transport=lambda *x, **y: (404, b""),
		space_paths=(str(tmp_path),), feed_conf=str(tmp_path / "none"), wget_path=str(tmp_path / "none"))))
	results, _unused = plugin.run_selftest(lines)
	assert len(warned(results)) == 1


def test_the_command_line_self_test_warns_after_such_a_scan():
	"""Without enigma2 the tuners are not known: the self-test goes by the last scan."""
	sections = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "weekly", "source": "scan"}}
	state = {"scan": {"time": 1797000000, "ok": False, "message": NO_SATS}}
	assert warned(selftest.satellite_tuners(sections, None, state))
	assert not warned(selftest.satellite_tuners(sections, None, {"scan": {"time": 1, "ok": True, "message": "26 locked"}}))
	assert not warned(selftest.satellite_tuners(sections, None, {}))
	assert not warned(selftest.satellite_tuners({"scan": {"schedule": "weekly", "source": "lamedb"}}, None, state))
	out = selftest.run(up.normalize({}), sections, state, lambda *a: (404, b""), enigma_info="/nonexistent",
		feed_conf="/nonexistent", space_paths=("/tmp",), cmdline="/nonexistent", startup_dirs=(), wget_path="/nonexistent")
	assert len(warned(out)) == 1


def test_the_plugin_saves_the_tuner_positions_for_the_command_line(plugin, monkeypatch):
	"""The command line can not ask enigma2; the plugin saves the positions of the tuners in state.json at the start,
	at every check of the schedule and before an upload, so that the command line refuses to upload the channel list of
	a box on which no tuner has a satellite."""
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [])
	plugin.save_tuner_positions()
	assert state_of(plugin)["tuners"]["positions"] == []
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [(192, "Astra 1"), (235, "Astra 3")])
	s = scheduled(plugin, monkeypatch, {"scan": {"schedule": "off"}}, positions=(192, 235))
	s.check()
	assert state_of(plugin)["tuners"]["positions"] == [192, 235]
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [])
	monkeypatch.setattr(plugin, "box_dishes", lambda: [])
	plugin.upload_settings({"dishes": ""})
	assert state_of(plugin)["tuners"]["positions"] == []
	assert "no tuner of this box has a satellite set" in up.channel_list_problem(up.LAMEDB, state_of(plugin))


def test_when_and_what_says_that_no_satellites_are_set(tmp_path):
	"""The line Satellites of "When and what" showed "all 0" on a box without satellites on its tuners; it says
	what the settings page says, also in Dutch."""
	from test_i18n import mo_dir
	from test_setup_ux import i18n, layout
	i18n.set_language(None)
	assert layout.satlist_value({"satellites": [], "ticked": []}) == "no satellites configured for the tuners"
	assert layout.satlist_value({"satellites": [(192, "a"), (235, "b")], "ticked": []}) == "all 2"
	assert layout.satlist_value({"satellites": [(192, "a"), (235, "b")], "ticked": [192]}) == "1 of 2"
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	try:
		assert layout.satlist_value({"satellites": [], "ticked": []}) == "geen satellieten ingesteld voor de tuners"
	finally:
		i18n.set_language(None)


def test_the_warning_names_what_is_on():
	"""With the scan off and only "Contribute scans" on, the warning said "the scan is on"; it names the setting."""
	scheduled = selftest.satellite_tuners({"plugin": {"contribute": "no"}, "scan": {"schedule": "weekly"}}, [])
	assert str(warned(scheduled)[0][2]).startswith("the scan is on, but no tuner has a satellite set")
	only = selftest.satellite_tuners({"plugin": {"contribute": "yes"}, "scan": {"schedule": "off"}}, [])
	text = str(warned(only)[0][2])
	assert text.startswith('"Contribute scans" is on, but no tuner has a satellite set') and "the scan is on" not in text
	assert not selftest.satellite_tuners({"plugin": {"contribute": "no"}, "scan": {"schedule": "off"}}, [])


def test_the_command_line_self_test_knows_the_tuners_from_the_plugin():
	"""The plugin saves the tuner positions in state.json; the self-test of the command line then warns as the
	plugin does, without a failed scan first, and not when a satellite is set."""
	sections = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "weekly", "source": "scan"}}
	assert warned(selftest.satellite_tuners(sections, None, {"tuners": {"positions": [], "time": 1}}))
	failed = {"scan": {"time": 1, "ok": False, "message": NO_SATS}, "tuners": {"positions": [192], "time": 2}}
	assert not warned(selftest.satellite_tuners(sections, None, failed))  # set up since that scan
	out = selftest.run(up.normalize({}), sections, {"tuners": {"positions": [], "time": 1}}, lambda *a: (404, b""),
		enigma_info="/nonexistent", feed_conf="/nonexistent", space_paths=("/tmp",), cmdline="/nonexistent",
		startup_dirs=(), wget_path="/nonexistent")
	assert len(warned(out)) == 1


@pytest.mark.parametrize("conf", [{}, {"plugin": {"contribute": "no"}}, {"plugin": {"contribute": "no"}, "scan": {"schedule": "daily", "time": "03:00"}}],
	ids=["no-file", "no-scan-section", "schedule-on"])
def test_no_scheduled_scan_while_contributing_is_off(plugin, monkeypatch, conf):
	"""A settings file that broke or lost [scan] while enigma2 runs has the default schedule: a scan every week."""
	s = scheduled(plugin, monkeypatch, conf)
	started = []
	monkeypatch.setattr(plugin, "scan", lambda *a, **k: started.append(1))
	for day in range(8):
		s.run_due(day_at(3, 5, day=day))
		s.run_due(day_at(4, 20, day=day))
	assert started == [] and not s.busy
