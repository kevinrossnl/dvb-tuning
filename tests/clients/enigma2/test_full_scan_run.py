"""Whole runs of the full scan, the transponder check and the tune test, from start() to done, on a stand-in for
enigma2: the timers fire until none is left, the scan writes its result into the channel files as enigma2 does, and
every answer is judged by what is left behind (the channel list, the last scan, the service that plays), not by which
function was called. Also what must stop a run: no backup, a recording, leaving standby, an exception."""
import sys
import types
from pathlib import Path

import pytest

from test_compat import FakeNim
from test_robustness import plugin  # noqa: F401  (fixture)

LIVE = "1:0:19:283D:3FB:1:C00000:0:0:0:"
GOOD = "eDVB services /5/\n# the last good scan\n"
OLD_T = "t:00c00000:0001:0001,s:11229000:22000000:1:2:192:2:0"
NEW_T = {192: "t:00c02fda:0453:0001,s:12188000:27500000:0:3:192:2:0", 130: "t:00822a54:0200:013e,s:10834000:27500000:1:3:130:2:0"}
NEW_S = {192: 's:0001:00c02fda:0453:0001:1:0,"Found",p:Test', 130: 's:0002:00822a54:0200:013e:1:0,"Found too",p:Test'}
FILES = {
	"lamedb": "eDVB services /4/\ntransponders\nend\nservices\nend\n",
	"lamedb5": "eDVB services /5/\n%s\ns:0009:00c00000:0001:0001:1:0,\"Old\",p:Test\n" % OLD_T,
	"bouquets.tv": "#NAME Bouquets (TV)\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET \"userbouquet.favourites.tv\" ORDER BY bouquet\n",
	"bouquets.radio": "#NAME Bouquets (Radio)\n",
	"userbouquet.favourites.tv": "#NAME Favourites\n#SERVICE 1:0:19:9:1:1:C00000:0:0:0:\n",
}
# NimManager.getTransponders: type, frequency, symbol_rate, polarisation, fec, system, modulation, inversion, rolloff, pilot
TRANSPONDERS = {192: [(0, 11229000, 22000000, 1, 2, 0, 1, 2, 0, 2), (0, 12188000, 27500000, 0, 3, 0, 1, 2, 0, 2)],
	130: [(0, 10834000, 27500000, 1, 3, 0, 1, 2, 0, 2)]}


class Box:
	"""The parts of enigma2 a scan uses. free: the tuners nobody uses; etc: /etc/enigma2."""

	def __init__(self, etc):
		self.etc = etc
		self.free = {0}
		self.timers = []
		self.log = []  # what enigma2 was asked, in order
		self.starts = []  # (tuner, flags, start frequencies) of every eComponentScan
		self.steps = 2  # polls before a scan is done
		self.errors = {}  # position -> getError() of its scan
		self.during = {}  # poll number of the run -> a function called then (a recording starts, ...)
		self.polls = 0
		self.recording = False
		self.playing = LIVE
		self.nav = types.SimpleNamespace(record_event=[], RecordTimer=types.SimpleNamespace(isRecording=lambda: self.recording),
			getRecordings=lambda: [], getCurrentlyPlayingServiceOrGroup=lambda: self.playing, playService=self.play,
			stopService=lambda: self.play(None))
		self.session = types.SimpleNamespace(nav=self.nav)

	def play(self, service):
		self.playing = service
		self.log.append(("play", service))

	def channel_list(self):
		return {p.name: p.read_text() for p in self.etc.iterdir() if p.is_file()}

	def start_recording(self):
		self.recording = True
		for handler in list(self.nav.record_event):
			handler("service", 1)

	def polled(self):
		self.polls += 1
		self.during.pop(self.polls, lambda: None)()

	def run(self, limit=500):
		"""enigma2's main loop: fires the started timers until none is left."""
		for _ in range(limit):
			due = [t for t in self.timers if t.active]
			if not due:
				return
			due[0].active = False
			for callback in list(due[0].callback):
				callback()
		raise AssertionError("the run does not end")


@pytest.fixture
def box(plugin, monkeypatch, tmp_path):
	etc = tmp_path / "etc"
	etc.mkdir()
	for name, text in FILES.items():
		(etc / name).write_text(text)
	box = Box(etc)

	class Timer:
		def __init__(self):
			self.callback, self.active = [], False
			box.timers.append(self)

		def start(self, ms, once=False):
			self.active = True

		def startLongTimer(self, seconds):
			pass  # the scheduler: later than these runs

		def stop(self):
			self.active = False

	class ComponentScan:
		scanNetworkSearch = 1

		def __init__(self):
			self.initial, self.left = [], box.steps

		def addInitial(self, p):
			self.initial.append(p)

		def start(self, slot, flags, network):
			if slot not in box.free:
				return -1
			self.pos = self.initial[0].orbital_position
			box.starts.append((slot, flags, sorted(p.frequency for p in self.initial)))
			return 0

		def isDone(self):
			box.polled()
			self.left -= 1
			if self.left > 0:
				return 0
			if not self.getError():  # enigma2 saves what it found in the channel list, with a LastScanned bouquet
				with open(etc / "lamedb5", "a") as f:
					f.write(NEW_T[self.pos] + "\n" + NEW_S[self.pos] + "\n")
				(etc / "lamedb").write_text("the list of the scan\n")
				(etc / "userbouquet.LastScanned.tv").write_text("#NAME Last Scanned\n")
				if "LastScanned" not in (etc / "bouquets.tv").read_text():
					with open(etc / "bouquets.tv", "a") as f:
						f.write('#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.LastScanned.tv" ORDER BY bouquet\n')
			return 1

		def getError(self):
			return box.errors.get(self.pos, 0)

		def getProgress(self):
			return 50

		def getNumServices(self):
			return 1

	class DB:
		@staticmethod
		def getInstance():
			return DB

		@staticmethod
		def removeServices(a, b, c, pos):
			box.log.append(("remove", pos))

		@staticmethod
		def reloadServicelist():
			# what enigma2 has in memory from now on
			box.log.append(("reload", (etc / "lamedb5").read_text() if (etc / "lamedb5").exists() else ""))

		@staticmethod
		def reloadBouquets():
			box.log.append(("bouquets", (etc / "bouquets.tv").read_text()))

	nim = FakeNim({192: [0, 1], 130: [0, 1]}, {})
	nim.getTransponders = lambda pos: TRANSPONDERS.get(pos, [])
	monkeypatch.setattr(plugin, "eTimer", Timer)
	monkeypatch.setattr(plugin, "eComponentScan", ComponentScan)
	monkeypatch.setattr(plugin, "eDVBDB", DB)
	monkeypatch.setattr(plugin, "nimmanager", nim)
	monkeypatch.setattr(plugin, "SIGNAL_FILE", str(tmp_path / "scan-signal.json"))
	# the real backup and restore of scanlogic.py on the files above
	sl = plugin.scanlogic
	restore = str(tmp_path / "restore")
	monkeypatch.setattr(sl, "ETC", str(etc))
	monkeypatch.setattr(sl, "RESTORE_DIR", restore)
	monkeypatch.setattr(sl.restore_pending, "__defaults__", (restore,))
	monkeypatch.setattr(sl.restore_channel_files, "__defaults__", (str(etc), restore))
	monkeypatch.setattr(sl.positions_to_reload, "__defaults__", (str(etc), restore))
	monkeypatch.setattr(sl.backup_channel_files, "__defaults__", (str(etc), restore, (), lambda path: 1 << 30))
	box.standby = types.SimpleNamespace(inStandby=types.SimpleNamespace(onClose=[], prev_running_service=LIVE))
	screens = sys.modules["Screens"]
	monkeypatch.setitem(sys.modules, "Screens.Standby", box.standby)
	monkeypatch.setattr(screens, "Standby", box.standby, raising=False)
	monkeypatch.setattr(plugin, "in_standby", lambda: box.standby.inStandby is not None)
	Path(plugin.SCAN_FILE).write_text(GOOD)
	return box


def full_scan(plugin, box, positions=(192, 130), **kwargs):
	"""Runs a full scan to its end. -> (ok, message), exactly one answer."""
	calls = []
	settings = plugin.scanlogic.scan_settings({"source": "full"})
	job = plugin.FullScanJob(box.session, list(positions), settings, lambda ok, m: calls.append((ok, m)), **kwargs)
	job.start()
	box.run()
	assert len(calls) == 1, calls
	assert box.nav.record_event == [] and not any(t.active for t in box.timers)
	assert job.scan is None  # the tuner is free
	return calls[0]


def untouched(plugin, box):
	"""The channel list is that of before, also in enigma2's memory, and no backup waits for the next start."""
	assert box.channel_list() == FILES
	assert not plugin.scanlogic.restore_pending()
	assert [x for x in box.log if x[0] == "reload"][-1:] == [("reload", FILES["lamedb5"])]
	assert [x for x in box.log if x[0] == "bouquets"][-1:] == [("bouquets", FILES["bouquets.tv"])]


# --- the full scan -------------------------------------------------------------------------------------------------

def test_a_full_scan_keeps_what_it_found_and_puts_the_channel_list_back(plugin, box):
	ok, message = full_scan(plugin, box)
	assert ok is True, message
	assert message == "full scan: 3 transponders on 19.2E, 13.0E"
	assert box.starts == [(0, 1, [11229000, 12188000]), (0, 1, [10834000])]  # network search, from every known transponder
	scan = Path(plugin.SCAN_FILE).read_text()
	for line in (NEW_T[192], NEW_T[130], NEW_S[192], NEW_S[130]):
		assert line in scan
	untouched(plugin, box)


def test_the_scanned_positions_leave_the_memory_before_the_scan_and_before_the_reload(plugin, box):
	"""Else the result holds transponders of before, and enigma2 writes the found ones into the list of the user."""
	full_scan(plugin, box)
	kinds = [x if x[0] == "remove" else x[0] for x in box.log]
	reload = kinds.index("reload")
	assert kinds[:2] == [("remove", 192), ("remove", 130)]
	assert sorted(kinds[2:reload]) == [("remove", 130), ("remove", 192)]


def test_no_backup_no_full_scan(plugin, box, monkeypatch):
	"""The scan writes into the channel list: without a backup it must not start at all."""
	monkeypatch.setattr(plugin.scanlogic, "backup_channel_files", lambda **k: (_ for _ in ()).throw(RuntimeError("not enough free space")))
	ok, message = full_scan(plugin, box)
	assert ok is False and "no backup of the channel list" in message and "not enough free space" in message
	assert box.starts == [] and box.log == []  # no scan, nothing out of the database, the service plays on
	assert box.channel_list() == FILES and Path(plugin.SCAN_FILE).read_text() == GOOD


def test_a_backup_of_an_interrupted_scan_is_put_back_first(plugin, box):
	plugin.scanlogic.backup_channel_files(positions=[192])
	(box.etc / "lamedb").write_text("left by a scan that crashed\n")
	ok, message = full_scan(plugin, box, positions=[192])
	assert ok is True, message
	untouched(plugin, box)


def test_a_backup_that_can_not_be_put_back_stops_the_next_scan(plugin, box, tmp_path):
	plugin.scanlogic.backup_channel_files(positions=[192])
	(tmp_path / "restore" / "lamedb").write_text("damaged\n")
	(box.etc / "lamedb").write_text("left by a scan that crashed\n")
	ok, message = full_scan(plugin, box)
	assert ok is False and "could not be restored" in message and "lamedb" in message
	assert box.starts == [] and plugin.scanlogic.restore_pending()  # the backup stays for the next try


@pytest.mark.parametrize("poll", [1, 2, 3], ids=["first position", "at its end", "second position"])
def test_a_recording_that_starts_stops_the_full_scan(plugin, box, poll):
	box.during[poll] = box.start_recording
	ok, message = full_scan(plugin, box)
	assert ok is False and message == "aborted: a recording started"
	assert box.polls == poll  # not one poll more
	assert Path(plugin.SCAN_FILE).read_text() == GOOD
	untouched(plugin, box)


def test_the_end_of_a_recording_stops_nothing(plugin, box):
	box.during[1] = lambda: [handler("service", 2) for handler in box.nav.record_event]
	assert full_scan(plugin, box)[0] is True


def test_leaving_standby_stops_a_scheduled_full_scan_and_the_service_plays(plugin, box):
	box.playing = None

	def switched_on():
		handlers = list(box.standby.inStandby.onClose)
		box.standby.inStandby = None
		for handler in handlers:
			handler()
	box.during[1] = switched_on
	ok, message = full_scan(plugin, box)
	assert ok is False and message == "aborted: the receiver left standby"
	untouched(plugin, box)
	assert box.log[-1] == ("play", LIVE)  # after the channel list is back


def test_an_exception_in_the_scan_ends_it_with_the_channel_list_back(plugin, box):
	box.during[2] = lambda: 1 / 0
	ok, message = full_scan(plugin, box)
	assert ok is False and "ZeroDivisionError" in message
	assert box.standby.inStandby.onClose == []
	untouched(plugin, box)


def test_a_manual_full_scan_stops_the_live_service_and_plays_it_again(plugin, box):
	box.standby.inStandby = None
	assert full_scan(plugin, box, positions=[192], manual=True)[0] is True
	assert [x for x in box.log if x[0] == "play"] == [("play", None), ("play", LIVE)]
	assert box.log[-1] == ("play", LIVE)
	untouched(plugin, box)


def test_a_position_that_fails_makes_the_full_scan_incomplete(plugin, box):
	box.errors[130] = 5
	ok, message = full_scan(plugin, box)
	assert ok is False and message.startswith("incomplete: ") and message.endswith("failed: 13.0E")
	assert Path(plugin.SCAN_FILE).read_text() == GOOD
	untouched(plugin, box)


def test_a_full_scan_takes_the_next_tuner_when_the_first_is_in_use(plugin, box):
	box.free = {1}
	assert full_scan(plugin, box, positions=[192])[0] is True
	assert [s[0] for s in box.starts] == [1]


def test_a_full_scan_without_a_free_tuner(plugin, box):
	box.free = set()
	ok, message = full_scan(plugin, box)
	assert ok is False and "no position" in message and "failed: 19.2E, 13.0E" in message
	assert Path(plugin.SCAN_FILE).read_text() == GOOD
	untouched(plugin, box)


def test_a_restore_that_fails_is_no_success_and_is_tried_at_the_next_start(plugin, box, tmp_path):
	box.during[2] = lambda: (tmp_path / "restore" / "lamedb").write_text("damaged\n")
	ok, message = full_scan(plugin, box, positions=[192])
	assert ok is False and "RESTORE FAILED" in message and "lamedb" in message
	assert plugin.scanlogic.restore_pending()


def test_a_restore_that_is_tried_again_leaves_what_the_user_did_meanwhile(plugin, box, tmp_path):
	"""One damaged copy: the rest came back, and the marker stays. The next start must not put the old list over the
	channels the user searched after that."""
	(box.etc / "lcndb").write_text("the numbers\n")
	box.during[2] = lambda: ((tmp_path / "restore" / "lcndb").write_text("damaged\n"), (box.etc / "lcndb").write_text("of the scan\n"))
	assert full_scan(plugin, box, positions=[192])[0] is False
	assert (box.etc / "lamedb").read_text() == FILES["lamedb"] and plugin.scanlogic.restore_pending()
	mine = {"lamedb": "my own search\n", "lamedb5": "eDVB services /5/\nmine\n", "userbouquet.LastScanned.tv": "#NAME Mine\n",
		"bouquets.tv": FILES["bouquets.tv"] + '#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.LastScanned.tv" ORDER BY bouquet\n'}
	for name, text in mine.items():
		(box.etc / name).write_text(text)
	for _start in range(2):
		plugin.Scheduler(box.session)
		assert {name: (box.etc / name).read_text() for name in mine} == mine
		assert plugin.scanlogic.restore_pending()  # still: lcndb is that of the scan


def test_a_file_that_can_not_be_written_does_not_stop_the_restore_of_the_others(plugin, box, monkeypatch):
	real = plugin.scanlogic.os.replace

	def replace(src, dst):
		if dst == str(box.etc / "lamedb"):
			raise OSError(28, "No space left on device")
		real(src, dst)
	monkeypatch.setattr(plugin.scanlogic.os, "replace", replace)
	ok, message = full_scan(plugin, box, positions=[192])
	assert ok is False and "RESTORE FAILED: lamedb" in message and "No space left" in message
	assert (box.etc / "lamedb5").read_text() == FILES["lamedb5"] and not (box.etc / "userbouquet.LastScanned.tv").exists()
	assert [n for n in box.channel_list() if "channellistsupdate-tmp" in n] == []  # nothing half written stays on the full flash
	monkeypatch.setattr(plugin.scanlogic.os, "replace", real)
	plugin.Scheduler(box.session)  # the next start finishes it
	untouched(plugin, box)


@pytest.mark.parametrize("name", ["lamedb5", "lcndb"])
def test_a_file_that_only_the_scan_made_goes(plugin, box, name):
	(box.etc / "lamedb5").unlink()
	box.during[2] = lambda: (box.etc / name).write_text("of the scan\n")
	ok, message = full_scan(plugin, box, positions=[192])
	assert ok is True and "changes of others" not in message, message
	assert box.channel_list() == {k: v for k, v in FILES.items() if k != "lamedb5"}


def test_a_channel_name_with_a_byte_that_is_no_text_does_not_lose_the_scan(plugin, box):
	def broken_name():
		with open(box.etc / "lamedb5", "ab") as f:
			f.write(b's:0003:00c02fda:0453:0001:1:0,"Caf\xe9",p:Test\n')
	box.during[1] = broken_name
	ok, message = full_scan(plugin, box, positions=[192])
	assert ok is True, message
	assert NEW_T[192] in Path(plugin.SCAN_FILE).read_text(encoding="utf-8")


# --- the transponder check and the tune test on real tuning steps ----------------------------------------------------

@pytest.fixture
def tuners(plugin, box, monkeypatch):
	"""Raw channels on the free tuners. .states: frequency -> tuner state (default LOCKED); .tuned: (tuner, frequency)."""
	out = types.SimpleNamespace(states={}, tuned=[])

	class Parameters:
		def setDVBS(self, p, blindscan):
			self.p = p

	class Channel:
		def __init__(self, slot):
			self.slot = slot
			self.frontend = types.SimpleNamespace(tune=self.tune, getFrontendStatus=self.status,
				getTransponderData=lambda data, original: data.update(frequency=self.frequency))

		def getFrontend(self):
			return self.frontend

		def tune(self, parameters):
			self.frequency = parameters.p.frequency
			out.tuned.append((self.slot, self.frequency))

		def status(self, status):
			box.polled()
			status["tuner_state"] = out.states.get(self.frequency, "LOCKED")

		def requestTsidOnid(self):
			return -1  # no SDT asked: the check goes on without tsid/onid

	class Manager:
		@staticmethod
		def getInstance():
			return Manager()

		def allocateRawChannel(self, slot):
			return Channel(slot) if slot in box.free else None

	monkeypatch.setattr(plugin, "eDVBResourceManager", Manager)
	monkeypatch.setattr(plugin, "eDVBFrontendParameters", Parameters)
	return out


def check(plugin, box, positions=(192, 130), **kwargs):
	calls = []
	job = plugin.ScanJob(box.session, list(positions), plugin.scanlogic.scan_settings({}), lambda ok, m: calls.append((ok, m)), **kwargs)
	job.start()
	box.run()
	assert len(calls) == 1 and box.nav.record_event == [], calls
	assert job.channel is None and job.frontend is None
	return calls[0]


def test_the_transponder_check_tunes_every_position_and_keeps_what_locked(plugin, box, tuners):
	tuners.states[11229000] = "FAILED"
	ok, message = check(plugin, box)
	assert ok is True, message
	assert "19.2E: 1 of 2" in message and "13.0E: 1 of 1" in message
	assert tuners.tuned == [(0, 12188000), (0, 11229000), (0, 10834000)]
	scan = Path(plugin.SCAN_FILE).read_text()
	assert "s:12188000:" in scan and "s:10834000:" in scan and "s:11229000:" not in scan
	assert box.channel_list() == FILES


def test_the_transponder_check_skips_a_position_only_a_positioner_reaches(plugin, box, tuners):
	plugin.nimmanager.rotor.update({0: [130], 1: [130]})
	ok, message = check(plugin, box)
	assert ok is True and "13.0E: " + plugin.scanlogic.SKIPPED_POSITIONER in message
	assert {f for _slot, f in tuners.tuned} == {11229000, 12188000}


def test_a_recording_that_starts_stops_the_transponder_check(plugin, box, tuners):
	box.during[1] = box.start_recording
	ok, message = check(plugin, box)
	assert ok is False and message == "aborted: a recording started"
	assert Path(plugin.SCAN_FILE).read_text() == GOOD


LAST = {192: "eDVB services /5/\n%s\n" % NEW_T[192], 130: "eDVB services /5/\n%s\n" % NEW_T[130]}


def silent(tuners, *positions):
	for pos in positions:
		tuners.states.update({tp[1]: "FAILED" for tp in TRANSPONDERS[pos]})


def test_a_check_that_receives_nothing_at_all_keeps_the_last_scan(plugin, box, tuners):
	"""A loose cable, snow, a broken LNB: that is no scan of what is on the air."""
	silent(tuners, 192, 130)
	ok, message = check(plugin, box)
	assert ok is False and message == "incomplete: 19.2E: 0 of 2, 13.0E: 0 of 1"
	assert Path(plugin.SCAN_FILE).read_text() == GOOD and not Path(plugin.SIGNAL_FILE).exists()


def test_a_position_that_was_received_before_and_now_is_not_makes_the_check_incomplete(plugin, box, tuners):
	Path(plugin.SCAN_FILE).write_text(LAST[192])
	silent(tuners, 192)
	ok, message = check(plugin, box)
	assert ok is False and message == "incomplete: 19.2E: 0 of 2, 13.0E: 1 of 1"
	assert Path(plugin.SCAN_FILE).read_text() == LAST[192]


def test_a_position_that_was_never_received_is_a_normal_result(plugin, box, tuners):
	Path(plugin.SCAN_FILE).write_text(LAST[130])
	silent(tuners, 192)
	ok, message = check(plugin, box)
	assert ok is True, message
	scan = Path(plugin.SCAN_FILE).read_text()
	assert "s:10834000:" in scan and "s:11229000:" not in scan


def test_a_position_that_is_no_longer_set_up_does_not_count(plugin, box, tuners):
	Path(plugin.SCAN_FILE).write_text(LAST[192])
	assert check(plugin, box, positions=[130])[0] is True


@pytest.mark.parametrize("last, found, complete", [(None, (), False), (192, (130,), False), (130, (130,), True)],
	ids=["nothing at all", "received before", "never received"])
def test_a_full_scan_without_a_position_that_was_received_before_is_incomplete(plugin, box, monkeypatch, last, found, complete):
	before = LAST.get(last, GOOD)
	Path(plugin.SCAN_FILE).write_text(before)
	monkeypatch.setitem(NEW_T, 192, "")
	if 130 not in found:
		monkeypatch.setitem(NEW_T, 130, "")
	(box.etc / "lamedb5").write_text("eDVB services /5/\n")  # enigma2 took the old transponders of these positions out
	ok, message = full_scan(plugin, box)
	assert ok is complete and message.startswith("full scan: " if complete else "incomplete: full scan: "), message
	assert (Path(plugin.SCAN_FILE).read_text() == before) is not complete


def test_a_western_position_and_a_network_are_known_from_the_last_scan(plugin):
	last = "eDVB services /5/\nt:0ce40000:0001:0001,s:12500000:27500000:1:3:-300:2:0\nt:ffff0000:0001:0001,c:346000:6900000:2:5:0:0:0\n"
	now = "eDVB services /5/\nt:eeee0000:0001:0001,t:474000000:0:5:5:4:2:4:4:2:0:1:0\n"
	assert plugin.scanlogic.silent_positions(["30.0W", "19.2E", "cable", "terrestrial"], now, last) == ["30.0W", "cable"]


def tune_test(plugin, box, monkeypatch, live=None, settings=None):
	monkeypatch.setattr(plugin, "live_frontend", lambda session: live)
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")  # what the image offers: test_compat.py
	calls = []
	job = plugin.TuneTest(192, lambda ok, m: calls.append((ok, m)), {"scan": settings or {}}, box.session)
	job.start()
	box.run()
	assert len(calls) == 1 and plugin.active_job.name is None, calls
	assert job.channel is None and job.frontend is None  # the tuner is free
	return calls[0]


def test_the_tune_test_goes_on_until_a_transponder_locks(plugin, box, tuners, monkeypatch):
	tuners.states[12188000] = "FAILED"
	assert tune_test(plugin, box, monkeypatch)[0] is True
	assert tuners.tuned == [(0, 12188000), (0, 11229000)]


def test_the_tune_test_begins_with_what_locked_in_the_last_scan(plugin, box, tuners, monkeypatch):
	Path(plugin.SCAN_FILE).write_text("eDVB services /5/\n%s\n" % OLD_T)
	assert tune_test(plugin, box, monkeypatch)[0] is True
	assert tuners.tuned == [(0, 11229000)]


def test_the_tune_test_begins_with_what_the_cable_of_live_tv_carries(plugin, box, tuners, monkeypatch):
	live = {"orbital_position": 192, "frequency": 11229000, "polarization": 1, "tuner_number": 1}
	assert tune_test(plugin, box, monkeypatch, live=live)[0] is True
	assert tuners.tuned == [(0, 11229000)]


def test_the_tune_test_turns_a_dish_only_when_the_settings_allow_it(plugin, box, tuners, monkeypatch):
	plugin.nimmanager.rotor.update({0: [192], 1: [192]})
	ok, message = tune_test(plugin, box, monkeypatch)
	assert ok is False and plugin.scanlogic.SKIPPED_POSITIONER in message and tuners.tuned == []
	assert tune_test(plugin, box, monkeypatch, settings={"positioner": "yes"})[0] is True


def test_the_answer_of_the_tune_test_is_in_the_language_of_the_box(plugin, box, tuners, monkeypatch):
	monkeypatch.setattr(plugin, "_", lambda text: "(nl) " + text)
	assert tune_test(plugin, box, monkeypatch)[1].startswith("(nl) tuner A")


def test_the_tune_test_tries_every_free_tuner_and_then_says_that_nothing_locked(plugin, box, tuners, monkeypatch):
	box.free = {0, 1}
	tuners.states.update({12188000: "FAILED", 11229000: "FAILED"})
	assert tune_test(plugin, box, monkeypatch)[0] is False
	assert {slot for slot, _f in tuners.tuned} == {0, 1}


def test_the_tune_test_without_a_free_tuner_takes_none(plugin, box, tuners, monkeypatch):
	box.free = set()
	ok, message = tune_test(plugin, box, monkeypatch)
	assert ok is False and "no free tuner" in message, message
	assert tuners.tuned == []


def test_a_recording_that_starts_stops_the_tune_test(plugin, box, tuners, monkeypatch):
	"""The recording may need the tuner."""
	tuners.states.update({12188000: "TUNING", 11229000: "TUNING"})
	box.during[2] = box.start_recording
	assert tune_test(plugin, box, monkeypatch) == (False, "aborted: a recording started")
	assert box.nav.record_event == [] and box.polls == 2


def test_an_error_at_the_start_of_the_tune_test_ends_it(plugin, box, tuners, monkeypatch):
	"""The screen kept saying "Tuning ..." and started nothing any more."""
	monkeypatch.setattr(plugin, "slots_for", lambda *a: (_ for _ in ()).throw(KeyError("nim")))
	ok, message = tune_test(plugin, box, monkeypatch)
	assert ok is False and "KeyError" in message and box.nav.record_event == []


def test_closing_the_test_screen_stops_the_tune_test(plugin, box, tuners, monkeypatch):
	monkeypatch.setattr(plugin, "live_frontend", lambda session: None)
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	tuners.states.update({12188000: "TUNING", 11229000: "TUNING"})

	class Text(dict):
		def __missing__(self, name):
			self[name] = types.SimpleNamespace(setText=lambda text: shown.append(text))
			return self[name]
	shown = []
	screen = Text()
	screen.session, screen.is_open, screen.busy, screen.job = box.session, True, False, None
	plugin.TestScreen.tune_chosen(screen, ("Astra", 192))
	assert screen.busy and screen.job is not None and tuners.tuned
	plugin.TestScreen.closed(screen)
	assert plugin.active_job.name is None and box.nav.record_event == [] and not any(t.active for t in box.timers)
	assert len(shown) == 1  # nothing for a screen that is gone


# --- the question before a scan started on the TV ---------------------------------------------------------------------

def test_a_recording_that_starts_while_the_question_is_open_stops_the_scan_after_yes(plugin, box, monkeypatch):
	"""The question has no time limit: the recording and the timers were only checked before it."""
	opened, started = [], []
	monkeypatch.setattr(plugin, "MessageBox", types.SimpleNamespace(TYPE_YESNO=0, TYPE_INFO=1, TYPE_ERROR=3))
	monkeypatch.setattr(plugin, "open_screen", lambda session, callback, screen, *args, **kw: opened.append(args[0]))
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	monkeypatch.setattr(plugin, "scan", lambda *a, **kw: started.append(kw) or "job")
	settings = types.SimpleNamespace(collect=lambda: ({}, {"scan": {"source": "full", "positions": "192"}}))
	c = types.SimpleNamespace(contribute=types.SimpleNamespace(value=True), source=types.SimpleNamespace(value="full"))
	screen = types.SimpleNamespace(session=box.session, settings=settings, c=c, busy=False, job=None, scan_confirmed=None,
		scanned=None, show_progress=None)
	plugin.SubScreen.scan_now(screen)
	assert opened[0].startswith("Run a full scan")
	box.recording = True
	plugin.SubScreen.scan_confirmed(screen, True)
	assert not started and not screen.busy and opened[1].startswith("A recording is running")
	box.recording = False
	plugin.active_job.start("the quick scan")
	try:
		plugin.SubScreen.scan_confirmed(screen, True)
	finally:
		plugin.active_job.end()
	assert not started and opened[2].startswith("The scheduled job is running")
	plugin.SubScreen.scan_confirmed(screen, True)
	assert len(started) == 1 and screen.busy and screen.job == "job" and len(opened) == 3
