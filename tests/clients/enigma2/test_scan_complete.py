"""A scan that could not check every position is no success: "no free tuner" for one or all positions, or a
failed position of the full scan, keeps the last good scan and uploads nothing, and the scheduler tries again later.
Switching the receiver on during a scheduled scan gives a picture again, and a manual scan that ends in
standby leaves its service for the next switch-on."""
import sys
import types

import pytest

from test_robustness import plugin  # noqa: F401  (fixture)

GOOD = "eDVB services /5/\n# the last good scan\n"


class Nav:
	def __init__(self, playing=None):
		self.record_event = []
		self.played = []
		self.playing = playing

	def getCurrentlyPlayingServiceOrGroup(self):
		return self.playing

	def playService(self, service):
		self.played.append(service)
		self.playing = service

	def stopService(self):
		self.playing = None


@pytest.fixture(autouse=True)
def signal_file(plugin, monkeypatch, tmp_path):
	monkeypatch.setattr(plugin, "SIGNAL_FILE", str(tmp_path / "scan-signal.json"))


@pytest.fixture
def standby(monkeypatch):
	"""Screens.Standby with inStandby set (the receiver in standby); set .inStandby = None to switch it on."""
	module = types.SimpleNamespace(inStandby=types.SimpleNamespace(onClose=[], prev_running_service="1:0:19:283D:3FB:1:C00000:0:0:0:"))
	screens = sys.modules.get("Screens") or types.ModuleType("Screens")
	monkeypatch.setitem(sys.modules, "Screens", screens)
	monkeypatch.setitem(sys.modules, "Screens.Standby", module)
	monkeypatch.setattr(screens, "Standby", module, raising=False)
	return module


def scan_job(plugin, monkeypatch, positions, free, manual=False, nav=None):
	"""A ScanJob of positions; free: the positions that get a tuner (each checks one transponder that locks)."""
	monkeypatch.setattr(plugin, "slots_for", lambda pos, settings: ([0], set(), None))
	monkeypatch.setattr(plugin, "nimmanager", types.SimpleNamespace(getTransponders=lambda pos: []), raising=False)
	calls = []
	job = plugin.ScanJob(types.SimpleNamespace(nav=nav or Nav()), positions, {"tsid_timeout": 0, "lock_timeout": 6}, lambda ok, m: calls.append((ok, m)), manual=manual)

	def allocate(slots):
		return 0 if job.positions_tried[-1] in free else None
	job.positions_tried = []
	real_next = job.next_position

	def next_position():
		if job.positions:
			job.positions_tried.append(job.positions[0])
		return real_next()
	job.next_position = next_position
	job.allocate = allocate
	return job, calls


def write_good(plugin):
	with open(plugin.SCAN_FILE, "w") as f:
		f.write(GOOD)


def test_no_free_tuner_for_any_position_is_no_success_and_keeps_the_last_scan(plugin, monkeypatch, standby):
	write_good(plugin)
	job, calls = scan_job(plugin, monkeypatch, [192, 130], free=())
	job.next_position()
	assert len(calls) == 1 and calls[0][0] is False and "no free tuner" in calls[0][1]
	assert open(plugin.SCAN_FILE).read() == GOOD
	assert plugin.layout.failure_reason(calls[0][1]) == "no free tuner"


def test_a_partial_scan_is_not_success_and_not_uploaded(plugin, monkeypatch, standby):
	write_good(plugin)
	job, calls = scan_job(plugin, monkeypatch, [192, 130], free=(192,))
	monkeypatch.setattr(plugin.scanlogic, "TransponderCheck", lambda *a: types.SimpleNamespace(start=lambda now: None,
		results=[], signal=[], transponders=[1], failed=[], other_carrier=[]))
	job.next_position()
	assert len(calls) == 1 and calls[0][0] is False
	assert calls[0][1].startswith("incomplete: ") and "13.0E: no free tuner" in calls[0][1] and "19.2E: 0 of 1" in calls[0][1]
	assert open(plugin.SCAN_FILE).read() == GOOD
	assert plugin.layout.failure_reason(calls[0][1]) == plugin.layout.SCAN_INCOMPLETE


def test_a_complete_scan_still_replaces_the_scan(plugin, monkeypatch, standby):
	write_good(plugin)
	job, calls = scan_job(plugin, monkeypatch, [192], free=(192,))
	monkeypatch.setattr(plugin.scanlogic, "TransponderCheck", lambda *a: types.SimpleNamespace(start=lambda now: None,
		results=[dict(plugin.scanlogic.from_satxml(192, (0, 11229000, 22000000, 1, 2, 0, 1, 2, 0, 2)), tsid=1, onid=1)], signal=[],
		transponders=[1], failed=[], other_carrier=[]))
	job.next_position()
	assert calls[0][0] is True and open(plugin.SCAN_FILE).read() != GOOD


def full_job(plugin, monkeypatch, tmp_path, scanned, failed, nav=None, manual=False):
	(tmp_path / "lamedb5").write_text("eDVB services /5/\nt:00c00000:0001:0001,s:11229000:22000000:1:2:192:2:0\n")
	monkeypatch.setattr(plugin.scanlogic, "ETC", str(tmp_path))
	monkeypatch.setattr(plugin.scanlogic, "restore_pending", lambda *a: False)
	calls = []
	job = plugin.FullScanJob(types.SimpleNamespace(nav=nav or Nav()), scanned + failed, {}, lambda ok, m: calls.append((ok, m)), manual=manual)
	job.scanned, job.failed = list(scanned), list(failed)
	return job, calls


def test_a_full_scan_with_a_failed_position_is_not_success(plugin, monkeypatch, tmp_path, standby):
	write_good(plugin)
	job, calls = full_job(plugin, monkeypatch, tmp_path, [192], [130])
	job.finish()
	assert calls[0][0] is False and calls[0][1].startswith("incomplete: ") and "failed: 13.0E" in calls[0][1]
	assert open(plugin.SCAN_FILE).read() == GOOD
	job, calls = full_job(plugin, monkeypatch, tmp_path, [192], [])
	job.finish()
	assert calls[0][0] is True and open(plugin.SCAN_FILE).read() != GOOD


def test_the_scheduler_tries_an_incomplete_scan_again_later_and_uploads_nothing(plugin, monkeypatch):
	s = plugin.Scheduler(types.SimpleNamespace())
	uploads, state = [], {"scheduled": 100, "scheduled_before": 50, "scheduled_tries": 1}
	monkeypatch.setattr(plugin, "upload", lambda *a, **k: uploads.append(a))
	monkeypatch.setattr(plugin.uploader, "update_json", lambda path, fn: fn(state))
	gen = s.start_busy(60)
	s.scanned(False, "incomplete: 19.2E: 3 of 3, 13.0E: no free tuner", {"upload": True}, gen)
	assert uploads == [] and not s.busy
	assert state["scheduled"] == 50 and state["scheduled_retry_at"] > plugin.time.time()
	assert plugin.scanlogic.waits_for_retry(state, plugin.time.time())


def test_switching_on_during_a_scheduled_scan_plays_the_service_of_before(plugin, monkeypatch, standby):
	"""enigma2's Standby plays its service in its own close handler while the scan still holds the tuner;
	that fails, and nothing played it again."""
	nav = Nav()
	job, calls = scan_job(plugin, monkeypatch, [192], free=(192,), nav=nav)
	job.next_position = lambda: None
	job.start()
	assert job.standby_service == standby.inStandby.prev_running_service
	service = standby.inStandby.prev_running_service
	standby.inStandby = None  # switched on: Standby tried to play the service, the tuner was busy
	job.left_standby()
	job.poll()
	assert calls[0][0] is False and nav.played == [service]


def test_a_service_the_user_chose_meanwhile_is_kept(plugin, monkeypatch, standby):
	nav = Nav()
	job, calls = scan_job(plugin, monkeypatch, [192], free=(192,), nav=nav)
	job.next_position = lambda: None
	job.start()
	standby.inStandby = None
	nav.playing = "1:0:1:other"  # zapped meanwhile
	job.left_standby()
	job.poll()
	assert nav.played == []


def test_switching_on_during_a_scheduled_full_scan_plays_the_service_after_the_restore(plugin, monkeypatch, tmp_path, standby):
	nav = Nav()
	job, calls = full_job(plugin, monkeypatch, tmp_path, [], [], nav=nav)
	restored = []
	monkeypatch.setattr(plugin, "restore_channel_list", lambda: (restored.append(nav.played[:]), (True, [], []))[1])
	job.standby_service = standby.inStandby.prev_running_service
	service = job.standby_service
	standby.inStandby = None
	job.end(False, "aborted: the receiver left standby")
	assert restored == [[]] and nav.played == [service]


def test_a_manual_scan_that_ends_in_standby_leaves_its_service_for_the_switch_on(plugin, monkeypatch, standby):
	"""The scan stopped the live service; Standby, opened meanwhile, kept prev_running_service None."""
	standby.inStandby.prev_running_service = None
	job, calls = scan_job(plugin, monkeypatch, [], free=(), manual=True)
	job.old_service = "1:0:19:live"
	job.finish(True)
	assert standby.inStandby.prev_running_service == "1:0:19:live"


def test_a_retry_time_far_in_the_future_does_not_block(plugin):
	"""A retry time saved while the clock was far ahead blocked every later scheduled job of that kind."""
	sl = plugin.scanlogic
	now = 1800000000
	assert sl.waits_for_retry({"scheduled_retry_at": now + 600}, now)
	assert not sl.waits_for_retry({"scheduled_retry_at": now + 30 * 86400}, now)
	assert not sl.waits_for_retry({"satellites_scheduled_retry_at": now + 30 * 86400}, now, key="satellites_scheduled")


def test_a_clock_that_is_set_back_does_not_keep_the_scheduler_busy(plugin, monkeypatch):
	clock = {"time": 1800000000.0, "monotonic": 5000.0}
	monkeypatch.setattr(plugin.time, "time", lambda: clock["time"])
	monkeypatch.setattr(plugin.time, "monotonic", lambda: clock["monotonic"])
	s = plugin.Scheduler(types.SimpleNamespace())
	due = []
	monkeypatch.setattr(s, "run_due", due.append)
	s.start_busy(60)
	clock["time"] -= 86400
	clock["monotonic"] += s.BUSY_MIN - 1
	s.check()
	assert s.busy and due == []
	clock["monotonic"] += 2
	s.check()
	assert not s.busy and due == [clock["time"]]  # the schedule itself follows the clock of the box
