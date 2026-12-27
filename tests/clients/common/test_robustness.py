"""Robustness of the receiver tool and plugin: a faster normalization with the same result, readable errors
for damaged lamedb lines, one run at a time (lock), unique temporary files, the restore of a full scan that keeps
changes of others, and a scheduler that never stays busy."""
import json
import os
import random
import threading
import time

import pytest

from test_receiver import LAMEDB5, PLUGIN, RECEIVER, load

up = load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))


# --- normalize_against: the index gives exactly the result of comparing every old line in turn ----------------------

def old_normalize_against(new_text, old_text):
	"""The implementation before the index (reference)."""
	old = [(line, up._values_or_none(line)) for line in (old_text or "").splitlines() if up.T5.match(line)]
	used = set()
	out = []
	for line in (x for x in new_text.splitlines() if x.startswith("t:")):
		values = up.sat_values(line)
		replacement = line
		for i, (old_line, old_values) in enumerate(old):
			if i in used:
				continue
			if old_line == line or (values and old_values and up.same_transponder(values, old_values)):
				used.add(i)
				replacement = old_line
				break
		out.append(replacement)
	return up.HEADER + "".join(x + "\n" for x in sorted(set(out), key=up.sort_key))


def random_line(rng, near=None):
	if near and rng.random() < 0.7:
		f = near.split(",s:")[1].split(",")[0].split(":")
		f[0] = str(int(f[0]) + rng.choice((-1500, -1000, -999, -400, 0, 0, 1, 500, 1000, 1001)))
		f[1] = str(int(int(f[1]) * rng.choice((1, 1, 1.004, 0.996, 1.01))))
		if rng.random() < 0.1:
			f[3] = str(rng.randint(0, 9))
		tail = near.split(",s:")[1].split(",")[1:]
		if rng.random() < 0.05:
			tail = ["MIS/PLS:%d:0:1" % rng.randint(0, 3)]
		tsid = "%04x" % rng.randint(0, 0xffff)
		return "t:%s:%s:0001,s:%s" % (near[2:10], tsid, ":".join(f)) + "".join("," + t for t in tail)
	pos = rng.choice((192, 130, 235, 282, 3550, 3592, 70, 160))
	freq = rng.randint(10700, 12750) * 1000 + rng.choice((0, 0, 0, 250, 500, 999))
	line = "t:%08x:%04x:%04x,s:%d:%d:%d:%d:%d:2:0:%d:%d:0:2" % (pos << 16, rng.randint(0, 0xffff), rng.randint(1, 99), freq,
		rng.choice((22000000, 27500000, 29900000, 30000000)), rng.randint(0, 1), rng.randint(0, 9), pos, rng.randint(0, 1), rng.randint(1, 2))
	r = rng.random()
	if r < 0.05:
		line += ",MIS/PLS:%d:0:1" % rng.randint(0, 3)
	elif r < 0.08:
		line += ",T2MI:%d:4096" % rng.randint(0, 2)
	return line


@pytest.mark.parametrize("seed", range(6))
def test_index_gives_the_same_result_as_the_old_comparison(seed):
	rng = random.Random(seed)
	old_lines = [random_line(rng) for _ in range(1500)]
	new_lines = [random_line(rng, rng.choice(old_lines)) for _ in range(1500)] + old_lines[:200] + old_lines[:20]
	rng.shuffle(new_lines)
	old_text = up.HEADER + "".join(x + "\n" for x in old_lines)
	new_text = up.HEADER + "".join(x + "\n" for x in new_lines)
	assert up.normalize_against(new_text, old_text) == old_normalize_against(new_text, old_text)


def test_index_is_much_faster():
	rng = random.Random(42)
	old_lines = [random_line(rng) for _ in range(3000)]
	new_lines = [random_line(rng, rng.choice(old_lines)) for _ in range(3000)]
	old_text, new_text = up.HEADER + "\n".join(old_lines) + "\n", up.HEADER + "\n".join(new_lines) + "\n"
	t0 = time.perf_counter()
	reference = old_normalize_against(new_text, old_text)
	t1 = time.perf_counter()
	result = up.normalize_against(new_text, old_text)
	t2 = time.perf_counter()
	print("normalize_against, 3000 against 3000 lines: before %.3f s, with the index %.3f s" % (t1 - t0, t2 - t1))
	assert result == reference
	assert (t2 - t1) * 5 < (t1 - t0)


# --- damaged lamedb lines: UploadError with the line number ---------------------------------------------------------

@pytest.mark.parametrize("bad", ["t:00c00000:0001:0001,s:11229000:22000000:1:x:192:2:0",
	"t:00c00000:0001:0001,s:11229000:22000000:1:2:192:2:0,MIS/PLS:1:x:1",
	"t:00c00000:0001:0001,s:11229000:22000000:1:2:192:2:0,T2MI:1",
	"t:00c00000:0001:0001,s:11229000:22000000:1:2"], ids=["value", "mis", "t2mi", "short"])
def test_damaged_lamedb5_line_names_its_line(bad):
	text = LAMEDB5.rstrip("\n").split("\n")
	text.insert(3, bad)
	with pytest.raises(up.UploadError, match=r"^line 4: "):
		up.filter_lamedb("\n".join(text) + "\n")


def test_damaged_lamedb4_line_names_its_line():
	text = ("eDVB services /4/\ntransponders\n00c00000:0001:0001\n\ts 11229000:22000000:1:2:192:2:0\n/\n"
		"00c00000:0002:0001\n\ts 11303000:22000000:1:2:192:2:0:1:2:0:2:x:0:1\n/\nend\n")
	with pytest.raises(up.UploadError, match=r"^line 7: "):
		up.filter_lamedb(text)
	assert up.filter_lamedb(text.replace(":x:", ":-1:")).count("\nt:") == 2


def test_a_damaged_line_in_the_repository_file_is_only_not_matched():
	old = up.filter_lamedb(LAMEDB5) + "t:00c00000:0009:0001,s:11229000:22000000:1:2:192:2:0,MIS/PLS:x\n"
	new = up.filter_lamedb(LAMEDB5)
	assert up.normalize_against(new, old) == new
	assert up.transponder_overlap(old, new) == 1.0


# --- one run at a time and unique temporary files --------------------------------------------------------------------

def test_the_lock_refuses_a_second_run(tmp_path):
	path = str(tmp_path / "lock")
	with up.JobLock(path):
		with pytest.raises(up.Busy, match="busy"):
			up.JobLock(path).acquire()
		errors = []

		def second_run():
			with pytest.raises(up.Busy) as refused:
				up.JobLock(path).acquire()
			errors.append(refused.value)

		t = threading.Thread(target=second_run)
		t.start()
		t.join()
		assert errors  # also from another thread (the plugin's work threads)
	with up.JobLock(path):  # free again
		pass


def test_the_command_line_says_busy(tmp_path, monkeypatch):
	monkeypatch.setenv("CHANNELLISTSUPDATE_LOCK", str(tmp_path / "lock"))
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nupstream = org/dvbgen\n")
	out = []
	with up.JobLock():
		assert up.main(["--config", str(conf), "--update-satellites"], transport=lambda *a: (500, b""), out=out.append) == 1
	assert out[-1].startswith("error: busy: another channel-lists-update run is active")


def test_write_atomic_uses_a_unique_temporary_file(tmp_path, monkeypatch):
	target = tmp_path / "satellites.xml"
	names = []
	real = up.tempfile.mkstemp

	def spy(*a, **k):
		fd, name = real(*a, **k)
		names.append(name)
		return fd, name
	monkeypatch.setattr(up.tempfile, "mkstemp", spy)
	up.write_atomic(str(target), b"one")
	up.write_atomic(str(target), b"two")
	assert target.read_bytes() == b"two" and len(set(names)) == 2
	assert all(os.path.dirname(n) == str(tmp_path) for n in names)
	assert sorted(os.listdir(tmp_path)) == ["satellites.xml"]  # nothing left over


def test_write_atomic_leaves_nothing_behind_on_an_error(tmp_path, monkeypatch):
	monkeypatch.setattr(up.os, "replace", lambda a, b: (_ for _ in ()).throw(OSError("disk full")))
	with pytest.raises(OSError):
		up.write_atomic(str(tmp_path / "x"), b"data")
	assert os.listdir(tmp_path) == []


def test_self_test_reads_the_state_with_a_context_manager():
	source = open(os.path.join(RECEIVER, "channel_lists_update.py"), encoding="utf-8").read()
	assert "json.load(open(" not in source


# --- the restore after a full scan undoes only what the scan did ------------------------------------------------------

sl = load("scanlogic", os.path.join(PLUGIN, "scanlogic.py"))
LAST = '#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.LastScanned.tv" ORDER BY bouquet\n'


def etc_dir(tmp_path):
	etc = tmp_path / "etc"
	etc.mkdir()
	files = {"lamedb": "eDVB services /4/\n", "lamedb5": LAMEDB5, "lcndb": "#VERSION 2\n",
		"bouquets.tv": '#NAME tv\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.favourites.tv" ORDER BY bouquet\n',
		"bouquets.radio": "#NAME radio\n", "userbouquet.favourites.tv": "#NAME fav\n", "userbouquet.news.tv": "#NAME news\n"}
	for name, text in files.items():
		(etc / name).write_text(text)
	return etc, str(tmp_path / "restore")


def scan_writes(etc):
	(etc / "lamedb").write_text("eDVB services /4/\nscanned\n")
	(etc / "lamedb5").write_text("eDVB services /5/\nt:scanned\n")
	(etc / "lcndb").write_text("scanned\n")
	(etc / "bouquets.tv").write_text((etc / "bouquets.tv").read_text() + LAST)
	(etc / "userbouquet.LastScanned.tv").write_text("#NAME Last Scanned\n")


def test_changes_of_others_during_the_scan_are_kept_and_reported(tmp_path):
	etc, rd = etc_dir(tmp_path)
	before = {p.name: p.read_text() for p in etc.iterdir()}
	sl.backup_channel_files(str(etc), rd)
	scan_writes(etc)
	# Meanwhile someone edits a bouquet, adds one (with its entry in bouquets.tv) and removes one (OpenWebif).
	(etc / "userbouquet.favourites.tv").write_text("#NAME fav\n#SERVICE 1:0:1:1:1:1:C00000:0:0:0:\n")
	(etc / "userbouquet.sport.tv").write_text("#NAME sport\n")
	(etc / "bouquets.tv").write_text((etc / "bouquets.tv").read_text() + '#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.sport.tv" ORDER BY bouquet\n')
	(etc / "userbouquet.news.tv").unlink()
	ok, problems, notes = sl.restore_channel_files(str(etc), rd)
	assert ok and problems == [] and not sl.restore_pending(rd)
	for name in ("lamedb", "lamedb5", "lcndb"):
		assert (etc / name).read_text() == before[name]  # the scan's files are back
	assert not (etc / "userbouquet.LastScanned.tv").exists()
	assert "#SERVICE 1:0:1:1:1:1:C00000" in (etc / "userbouquet.favourites.tv").read_text()  # kept
	assert (etc / "userbouquet.sport.tv").exists() and not (etc / "userbouquet.news.tv").exists()
	tv = (etc / "bouquets.tv").read_text()
	assert "LastScanned" not in tv and "userbouquet.sport.tv" in tv and "userbouquet.favourites.tv" in tv
	assert sorted(n.split(" ")[0] for n in notes) == ["bouquets.tv", "userbouquet.favourites.tv", "userbouquet.news.tv", "userbouquet.sport.tv"]


def test_a_lastscanned_bouquet_of_the_user_comes_back(tmp_path):
	etc, rd = etc_dir(tmp_path)
	(etc / "bouquets.tv").write_text((etc / "bouquets.tv").read_text() + LAST)
	(etc / "userbouquet.LastScanned.tv").write_text("#NAME Last Scanned\n#SERVICE mine\n")
	before = {p.name: p.read_text() for p in etc.iterdir()}
	sl.backup_channel_files(str(etc), rd)
	scan_writes(etc)
	(etc / "userbouquet.LastScanned.tv").write_text("#NAME Last Scanned\n#SERVICE scanned\n")
	ok, problems, notes = sl.restore_channel_files(str(etc), rd)
	assert ok and notes == []
	assert {p.name: p.read_text() for p in etc.iterdir()} == before


# --- the scheduler never stays busy, a full scan always ends ---------------------------------------------------------

import types  # noqa: E402

from test_compat import full_enigma, load_plugin  # noqa: E402


class Failure:
	def __init__(self, value):
		self.value = value


class SyncDeferred:
	"""twisted's Deferred, run at once: enough for addCallback/addErrback chains."""

	def __init__(self, fn):
		self.failure, self.result = None, None
		try:
			self.result = fn()
		except Exception as e:
			self.failure = Failure(e)

	def addCallback(self, cb):
		if self.failure is None:
			try:
				self.result = cb(self.result)
			except Exception as e:
				self.failure = Failure(e)
		return self

	def addErrback(self, eb):
		if self.failure is not None:
			f, self.failure = self.failure, None
			try:
				self.result = eb(f)
			except Exception as e:
				self.failure = Failure(e)
		return self


class Timer:
	def __init__(self):
		self.callback = []

	def start(self, *a):
		pass

	def stop(self):
		pass

	def startLongTimer(self, *a):
		pass


@pytest.fixture
def plugin(monkeypatch, tmp_path):
	p = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(p, "eTimer", Timer)
	monkeypatch.setattr(p, "STATE_FILE", str(tmp_path / "state.json"))
	monkeypatch.setattr(p, "SCAN_FILE", str(tmp_path / "scan.lamedb5"))
	monkeypatch.setattr(p, "WORKDIR", str(tmp_path))
	monkeypatch.setattr(p, "CONF", str(tmp_path / "channellistsupdate.conf"))
	monkeypatch.setattr(p.threads, "deferToThread", lambda fn, *a: SyncDeferred(lambda: fn(*a)), raising=False)
	monkeypatch.setattr(p, "config", types.SimpleNamespace(misc=types.SimpleNamespace(standbyCounter=types.SimpleNamespace(addNotifier=lambda *a, **k: None))))
	monkeypatch.setattr(p, "in_standby", lambda: True)
	return p


def state_of(p):
	return json.load(open(p.STATE_FILE))


def test_a_failing_restore_at_the_start_does_not_stop_the_gui(plugin, monkeypatch):
	monkeypatch.setattr(plugin.scanlogic, "restore_pending", lambda *a: True)
	monkeypatch.setattr(plugin.scanlogic, "positions_to_reload", lambda *a: [])
	monkeypatch.setattr(plugin.scanlogic, "restore_channel_files", lambda *a: (_ for _ in ()).throw(OSError("read-only file system")))
	plugin.Scheduler(types.SimpleNamespace())
	scan = state_of(plugin)["scan"]
	assert scan["ok"] is False and "RESTORE FAILED" in scan["message"] and "read-only" in scan["message"]


def test_a_full_scan_always_calls_done(plugin, monkeypatch):
	monkeypatch.setattr(plugin.scanlogic, "restore_pending", lambda *a: True)
	monkeypatch.setattr(plugin.scanlogic, "positions_to_reload", lambda *a: (_ for _ in ()).throw(ValueError("broken md5 list")))
	calls = []
	nav = types.SimpleNamespace(record_event=[])
	job = plugin.FullScanJob(types.SimpleNamespace(nav=nav), [192], {}, lambda ok, m: calls.append((ok, m)))
	monkeypatch.setitem(__import__("sys").modules, "Screens.Standby", types.SimpleNamespace(inStandby=None))
	monkeypatch.setattr(__import__("sys").modules["Screens"], "Standby", types.SimpleNamespace(inStandby=None), raising=False)
	job.end(True, "full scan: 10 transponders on 19.2E")
	job.end(True, "again")  # a second end changes nothing
	assert len(calls) == 1 and calls[0][0] is False and "RESTORE FAILED" in calls[0][1] and "broken md5 list" in calls[0][1]


def test_an_error_in_done_is_logged_not_raised(plugin, capsys):
	plugin.call_done(lambda *a: 1 / 0, True, "x")
	assert "ZeroDivisionError" in capsys.readouterr().out


def test_the_watchdog_frees_the_scheduler_and_ignores_late_answers(plugin):
	s = plugin.Scheduler(types.SimpleNamespace())
	aborted = []
	gen = s.start_busy(600, now=1000)
	s.job = types.SimpleNamespace(abort=aborted.append)
	assert s.watchdog(1000 + 3600) is True and s.busy  # within its time
	assert s.watchdog(1000 + plugin.Scheduler.BUSY_MIN + 1) is False and not s.busy
	assert aborted == ["did not end in time"]
	s.scanned(True, "late", {"upload": True}, gen)  # the late answer starts nothing
	assert not s.busy
	# a long full scan gets twice its duration
	s.start_busy(4 * 3600, now=0)
	assert s.busy_until == 8 * 3600


def test_every_end_of_a_scheduled_job_frees_the_scheduler(plugin, monkeypatch):
	s = plugin.Scheduler(types.SimpleNamespace())
	gen = s.start_busy(60)
	monkeypatch.setattr(plugin, "read_conf", lambda: (_ for _ in ()).throw(RuntimeError("settings broken")))
	s.scanned(True, "10 transponders locked", {"upload": True}, gen)
	assert not s.busy
	gen = s.start_busy(60)
	s.satellites_done(True, "installed", True, None, gen=gen)  # read_conf fails inside: still free
	assert not s.busy


def test_a_failing_check_does_not_leave_the_scheduler_busy(plugin, monkeypatch):
	s = plugin.Scheduler(types.SimpleNamespace())
	monkeypatch.setattr(s, "run_due", lambda now: (s.start_busy(60), 1 / 0))
	s.check()
	assert not s.busy


def test_upload_callbacks_always_call_done(plugin, monkeypatch):
	calls = []
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, {}))
	monkeypatch.setattr(plugin.uploader, "run", lambda *a, **k: {"unchanged": True, "count": 3})
	monkeypatch.setattr(plugin, "record", lambda *a, **k: 1 / 0)  # the state can not be written
	plugin.upload("x", lambda ok, m: calls.append((ok, m)))
	assert calls == [(False, "ZeroDivisionError: division by zero")]
	calls.clear()
	monkeypatch.setattr(plugin, "record", lambda *a, **k: None)
	monkeypatch.setattr(plugin.uploader, "run", lambda *a, **k: (_ for _ in ()).throw(plugin.uploader.UploadError("network down")))
	plugin.upload("x", lambda ok, m: calls.append((ok, m)) or 1 / 0)  # and an error in done itself
	assert calls == [(False, "network down")]


def test_the_plugin_takes_the_lock_for_upload_and_update(plugin, monkeypatch, tmp_path):
	calls = []
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, {}))
	monkeypatch.setattr(plugin.uploader, "run", lambda *a, **k: {"unchanged": True, "count": 3})
	with plugin.uploader.JobLock():
		plugin.upload("x", lambda ok, m: calls.append((ok, m)))
		plugin.update_satellites(lambda *a: calls.append(a))
	assert calls[0][0] is False and calls[0][1].startswith("busy:")
	assert calls[1][0] is False and calls[1][1].startswith("busy:")


def test_scan_job_finish_always_calls_done(plugin, monkeypatch):
	calls = []
	nav = types.SimpleNamespace(record_event=[])
	job = plugin.ScanJob(types.SimpleNamespace(nav=nav), [192], {}, lambda ok, m: calls.append((ok, m)))
	monkeypatch.setattr(__import__("sys").modules["Screens"], "Standby", types.SimpleNamespace(inStandby=None), raising=False)
	monkeypatch.setattr(plugin, "WORKDIR", "/proc/no-such-dir/x")  # the result can not be written
	job.finish(True)
	assert calls and calls[0][0] is False and "finishing the scan failed" in calls[0][1]


def test_a_stream_to_a_client_counts_as_a_recording(plugin, monkeypatch):
	"""On images whose getRecordings() does not count streams (port 8001), the stream server is asked as well."""
	nav = types.SimpleNamespace(RecordTimer=types.SimpleNamespace(isRecording=lambda: False), getRecordings=lambda: [])
	session = types.SimpleNamespace(nav=nav)
	assert plugin.is_recording(session) is False

	class Server:
		clients = []

		@classmethod
		def getInstance(cls):
			return cls

		@classmethod
		def getConnectedClients(cls):
			return cls.clients
	monkeypatch.setattr(plugin.enigma, "eStreamServer", Server, raising=False)
	assert plugin.is_recording(session) is False
	Server.clients = [("192.0.2.10", "1:0:19:283D:3FB:1:C00000:0:0:0:", 0)]
	assert plugin.is_recording(session) is True
	monkeypatch.setattr(Server, "getConnectedClients", classmethod(lambda cls: 1 / 0))
	assert plugin.is_recording(session) is False  # an image that can not tell: getRecordings decides


def test_an_aborted_scheduled_scan_is_tried_again(plugin, monkeypatch):
	""""scan aborted: a recording started" -> the job is due again in the same slot; a failure of another kind
	(no lock, upload refused) is not repeated."""
	s = plugin.Scheduler(types.SimpleNamespace())
	settings = plugin.scanlogic.scan_settings({"schedule": "daily", "time": "03:00"})
	now = time.time()
	state = {"scheduled": 0}
	plugin.scanlogic.job_started(state, now, settings)
	plugin.uploader.save_json(plugin.STATE_FILE, state)
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, {}))
	gen = s.start_busy(60)
	s.scanned(False, "aborted: a recording started", settings, gen)
	assert state_of(plugin)["scheduled"] == 0 and not s.busy
	plugin.scanlogic.job_started(state, now, settings)
	plugin.uploader.save_json(plugin.STATE_FILE, state)
	gen = s.start_busy(60)
	s.scanned(False, "no transponder locked", settings, gen)
	assert state_of(plugin)["scheduled"] == int(now)


def test_the_scheduler_waits_after_the_start_also_when_standby_follows_at_once(plugin, monkeypatch):
	"""Issue of a box that left standby after an update right after a GUI restart: the scheduler's first check, and
	the one after going to standby right after the start, come at the earliest START_DELAY after the start."""
	timers = []

	class Recording(Timer):
		def startLongTimer(self, seconds):
			timers.append(seconds)
	monkeypatch.setattr(plugin, "eTimer", Recording)
	clock = [10000.0]
	monkeypatch.setattr(plugin.time, "time", lambda: clock[0])
	s = plugin.Scheduler(types.SimpleNamespace())
	assert timers == [plugin.scanlogic.START_DELAY]
	clock[0] += 20  # put in standby 20 s after the start
	s.standby_changed(None)
	assert timers[-1] == plugin.scanlogic.START_DELAY - 20
	clock[0] += 3600  # an hour later: shortly after going to standby, as before
	s.standby_changed(None)
	assert timers[-1] == plugin.scanlogic.STANDBY_DELAY


def test_leftovers_of_a_power_cut_are_cleaned_up_when_the_lock_is_taken(tmp_path):
	"""Temporary files of a run that was cut off (power cut) and the swap file of an interrupted restore stay
	behind for ever. Taking the job lock removes the own temporary files older than an hour (younger ones may belong to
	a writer outside the lock), finishes an interrupted swap so that .previous is right, and leaves other files alone."""

	etc = tmp_path / "enigma2"
	work = etc / "channellistsupdate"
	work.mkdir(parents=True)
	old = time.time() - 2 * 3600
	stale = [work / ".state.json.ab12cd.channellistsupdate-tmp", etc / ".satellites.xml.x9y8z7.channellistsupdate-tmp"]
	fresh = etc / ".cables.xml.q1w2e3.channellistsupdate-tmp"
	other = [etc / "satellites.xml.bak", work / "notes.channellistsupdate-tmp.txt"]
	for f in stale + [fresh] + other:
		f.write_bytes(b"x")
	for f in stale + other:
		os.utime(f, (old, old))
	# restore of satellites.xml cut off after the new file was in place, before the swap: .previous must become the
	# list that was in use (kept in .tmpswap)
	(etc / "satellites.xml").write_bytes(b"restored")
	(work / "satellites.xml.previous").write_bytes(b"restored")
	(work / "satellites.xml.previous.tmpswap").write_bytes(b"was in use")
	# restore of cables.xml cut off before the new file was written: the swap file is a copy of the file in use
	(etc / "cables.xml").write_bytes(b"in use")
	(work / "cables.xml.previous").write_bytes(b"older")
	(work / "cables.xml.previous.tmpswap").write_bytes(b"in use")
	lock = up.JobLock(str(work / "lock"))
	with lock:
		pass
	assert not any(f.exists() for f in stale)
	assert fresh.exists() and all(f.exists() for f in other)
	assert (work / "satellites.xml.previous").read_bytes() == b"was in use"
	assert (etc / "satellites.xml").read_bytes() == b"restored"
	assert (work / "cables.xml.previous").read_bytes() == b"older" and (etc / "cables.xml").read_bytes() == b"in use"
	assert not list(work.glob("*.tmpswap"))
