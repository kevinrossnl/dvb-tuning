"""The search for new channels after an update ("Add new channels automatically", off by default): which transponders wait
for it, when it runs, and whole runs on a stand-in for enigma2 that keeps its channel list in memory and writes it whole, as
enigma2 does. Every run is judged by the files and the memory it leaves behind: the channels, bouquets and favourites of
the user stay byte for byte, whatever stops the search."""
import contextlib
import json
import os
import time
import types
from pathlib import Path

import pytest

from test_full_scan_run import LIVE, box  # noqa: F401  (fixture)
from test_own_changes import sats, tp
from test_lists_selection import ctx
from test_robustness import plugin  # noqa: F401  (fixture)
from test_setup_ux import tv, write_conf  # noqa: F401  (fixture)

A, B, C = 0x00C00000, 0x00822A54, 0x00EB0000  # namespaces: 19.2E, 13.0E, 23.5E
OLD = (A, 1, 1)  # a transponder of the user on 19.2E
FAVOURITES = "#NAME Favourites\n#SERVICE 1:0:19:9:1:1:C00000:0:0:0:\n"
ROWS = [[192, 11229000, 1, 22000000, -1, -1, 0, 1, -1], [192, 12188000, 0, 27500000, -1, -1, 0, 1, -1], [130, 10834000, 1, 27500000, -1, -1, 0, 1, -1]]


class Memory:
	"""enigma2's channel list (eDVBDB). Transponders stay in memory when the list is loaded again; services do not."""

	def __init__(self, etc):
		self.etc, self.transponders, self.services, self.saves = etc, {}, {}, 0

	def getInstance(self):
		return self

	def reloadServicelist(self):
		self.services = {}
		lines = (self.etc / "lamedb").read_bytes().split(b"\n")
		assert lines[:2] == [b"eDVB services /4/", b"transponders"]
		at = 2
		while lines[at] != b"end":
			assert lines[at + 2] == b"/"
			self.transponders[tuple(int(x, 16) for x in lines[at].split(b":"))] = lines[at + 1].strip().decode()
			at += 3
		assert lines[at + 1] == b"services"
		at += 2
		while lines[at] != b"end":
			head = lines[at].split(b":")
			self.services[tuple(int(x, 16) for x in head[:4]) + (int(head[4]),)] = (lines[at + 1], lines[at + 2])
			at += 3

	def reloadBouquets(self):
		pass

	def removeServices(self, a, b, c, pos):
		gone = {ids for ids, t in self.transponders.items() if int(t[2:].split(":")[4]) % 3600 == pos}
		self.transponders = {k: v for k, v in self.transponders.items() if k not in gone}
		self.services = {k: v for k, v in self.services.items() if k[1:4] not in gone}

	def saveServicelist(self):
		self.saves += 1
		four, five = [b"eDVB services /4/", b"transponders"], [b"eDVB services /5/", b"# Transponders: ..."]
		for ids, t in sorted(self.transponders.items()):
			four += [b"%08x:%04x:%04x" % ids, b"\t" + t.encode(), b"/"]
			five.append(b"t:%08x:%04x:%04x," % ids + t.replace(" ", ":").encode())
		four += [b"end", b"services"]
		for ids, (name, rest) in sorted(self.services.items()):
			head = b"%04x:%08x:%04x:%04x:%d:0:0" % ids
			four += [head, name, rest]
			five.append(b"s:" + head + b',"' + name + b'",' + rest)
		(self.etc / "lamedb").write_bytes(b"\n".join(four + [b"end", b"Have a lot of bugs!", b""]))
		(self.etc / "lamedb5").write_bytes(b"\n".join(five + [b"# done. %d channels and %d services" % (len(self.transponders), len(self.services)), b""]))


@pytest.fixture
def e2(plugin, box, monkeypatch, tmp_path):  # noqa: F811
	etc = box.etc
	db = Memory(etc)
	db.transponders = {OLD: "s 11229000:22000000:1:2:192:2:0", (C, 5, 3): "s 11778000:27500000:1:3:235:2:0"}
	db.services = {(9,) + OLD + (25,): (b"My name", b"p:Mine,c:000100,f:8"), (10,) + OLD + (1,): (b"Old \x86bytes\xff", b"p:Mine"),
		(1, C, 5, 3, 1): (b"", b"p:")}
	db.saveServicelist()
	db.saves = 0
	(etc / "userbouquet.favourites.tv").write_text(FAVOURITES)
	(etc / "userbouquet.LastScanned.tv").write_text("#NAME Last Scanned\n#SERVICE 1:0:1:A:1:1:C00000:0:0:0:\n")
	# what the scan of a position finds: transponders and services
	box.air = {192: ({OLD: "s 11229000:22000000:1:2:192:2:0", (A, 7, 1): "s 12188000:27500000:0:3:192:2:0"}, {
			(9,) + OLD + (25,): (b"Provider name", b"p:Other"),  # known: enigma2 gives it another name
			(11,) + OLD + (1,): (b"New One", b"p:Test"), (12, A, 7, 1, 2): (b"New Radio", b"p:Test"), (13, A, 7, 1, 12): (b"data", b"p:Test")}),
		130: ({(B, 0x200, 0x13E): "s 10834000:27500000:1:3:130:2:0"}, {(2, B, 0x200, 0x13E, 1): (b"New Two", b"p:Test")})}

	class Scan:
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
			if not self.getError():
				transponders, services = box.air.get(self.pos, ({}, {}))
				db.transponders.update(transponders)
				for ids, (name, rest) in services.items():
					db.services[ids] = (name, rest) if ids in db.services else (name, rest + b",f:40")
				db.saveServicelist()
				for kind in ("tv", "radio"):
					(etc / ("userbouquet.LastScanned." + kind)).write_text("#NAME Last Scanned\n")
					text = (etc / ("bouquets." + kind)).read_text()
					if "LastScanned" not in text:
						(etc / ("bouquets." + kind)).write_text(text + '#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.LastScanned.tv" ORDER BY bouquet\n')
				(etc / "lcndb").write_text("#VERSION 2\n")
			return 1

		def getError(self):
			return box.errors.get(self.pos, 0)

		getProgress = getNumServices = lambda self: 1

	monkeypatch.setattr(plugin, "eDVBDB", db)
	monkeypatch.setattr(plugin, "eComponentScan", Scan)
	monkeypatch.setattr(plugin.scanlogic, "NEW_CHANNELS_FILE", str(tmp_path / "new-channels.json"))
	monkeypatch.setattr(plugin.scanlogic, "free_space", lambda path: 1 << 30)
	monkeypatch.setattr(plugin.uploader, "satellites_pending", lambda *a: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	monkeypatch.setattr(plugin, "active_job", plugin.ActiveJob())
	monkeypatch.setattr(plugin, "read_conf", lambda: (plugin.uploader.normalize({}), dict(box.conf)))
	box.conf = {"satellites": {"new_channels": "yes"}, "plugin": {"contribute": "no"}}
	box.db, box.plugin = db, plugin
	box.before = files(box)
	box.memory = dict(db.transponders), dict(db.services)
	set_state(box, queue=ROWS)
	box.scheduler = plugin.Scheduler(box.session)
	return box


def files(b):
	return {p.name: p.read_bytes() for p in b.etc.iterdir() if p.is_file()}


def set_state(b, **values):
	Path(b.plugin.STATE_FILE).write_text(json.dumps({"new_channels": values}))


def state(b):
	return json.loads(Path(b.plugin.STATE_FILE).read_text())["new_channels"]


def due(b, now=None):
	"""One check of the scheduler, with the run it starts. -> whether it searched."""
	count = len(b.starts)
	b.scheduler.run_due(time.time() if now is None else now)
	b.run()
	assert b.plugin.active_job.name is None and not b.scheduler.busy and b.nav.record_event == []
	return len(b.starts) > count


def untouched(b):
	assert files(b) == b.before
	assert (b.db.transponders, b.db.services) == b.memory
	assert not b.plugin.scanlogic.restore_pending() and not b.plugin.scanlogic.added_channels()


# --- a search that works ------------------------------------------------------------------------------------------

def test_only_new_channels_are_added_and_nothing_else_changes(e2):
	assert due(e2)
	assert e2.starts == [(0, 0, [10834000]), (0, 0, [11229000, 12188000])]  # no network search, only the new transponders
	after = files(e2)
	assert {n for n in after if after[n] != e2.before.get(n)} == {"lamedb", "lamedb5"} and set(after) == set(e2.before)
	for name in ("lamedb", "lamedb5"):
		assert e2.plugin.scanlogic.only_added(e2.before[name], after[name])
	new = {(11,) + OLD + (1,): (b"New One", b"p:Test,f:40"), (12, A, 7, 1, 2): (b"New Radio", b"p:Test,f:40"),
		(13, A, 7, 1, 12): (b"data", b"p:Test,f:40"), (2, B, 0x200, 0x13E, 1): (b"New Two", b"p:Test,f:40")}
	assert e2.db.services == {**e2.memory[1], **new}
	assert e2.db.services[(9,) + OLD + (25,)][0] == b"My name"
	assert set(e2.db.transponders) == set(e2.memory[0]) | {(A, 7, 1), (B, 0x200, 0x13E)}
	assert not e2.plugin.scanlogic.restore_pending()
	five = after["lamedb5"].decode("latin-1").splitlines()
	assert [x[:2] for x in five] == ["eD", "# "] + ["t:"] * 4 + ["s:"] * 7 + ["# "]
	# what enigma2 writes at the next stop has the same entries
	entries = sorted(after["lamedb5"].splitlines()[2:-1])
	e2.db.saveServicelist()
	assert sorted(files(e2)["lamedb5"].splitlines()[2:-1]) == entries


def test_what_was_searched_is_not_searched_again(e2):
	assert due(e2)
	s = state(e2)
	assert s["queue"] == [] and len(s["searched"]) == 3 and s["tries"] == 0 and s["running"] is False
	assert s["news"]["count"] == 3 and sorted(s["news"]["names"]) == ["New One", "New Radio", "New Two"]  # data is no channel
	assert not due(e2, time.time() + 90000)
	up = e2.plugin.uploader
	old, new = sats(p192=[tp(11000)]), sats(p192=[tp(11000), tp(11229, 1, symbol_rate=22000000, plp_id=1), tp(11300)])
	up.queue_new_transponders(old, new, ctx(tuners={"positions": [192], "rotor": False, "site": None}), e2.plugin.STATE_FILE)
	assert [row[1] for row in state(e2)["queue"]] == [11300000]


def test_a_search_that_finds_nothing_new_writes_nothing(e2):
	e2.air = {192: ({OLD: e2.memory[0][OLD]}, {(9,) + OLD + (25,): (b"Provider name", b"p:Other")})}
	assert due(e2)
	untouched(e2)
	assert state(e2)["queue"] == [] and "news" not in state(e2)


def test_a_transponder_that_moved_is_told_and_left_alone(e2):
	e2.air = {192: ({OLD: "s 12188000:27500000:0:3:192:2:0"}, {(11,) + OLD + (1,): (b"New One", b"p:Test")})}
	assert due(e2)
	untouched(e2)
	assert state(e2)["news"]["moved"] == 1 and state(e2)["news"]["count"] == 0


def test_a_channel_on_another_transponder_is_not_from_this_search(e2):
	e2.air = {192: ({(A, 99, 1): "s 11900000:27500000:0:3:192:2:0"}, {(77, A, 99, 1, 1): (b"Elsewhere", b"p:")})}
	assert due(e2)
	untouched(e2)


def test_choices_that_only_enigma2_has_in_memory_are_kept(e2):
	e2.db.services[(10,) + OLD + (1,)] = (b"Old \x86bytes\xff", b"p:Mine,c:010123")  # the audio track the user chose
	assert due(e2)
	assert e2.db.services[(10,) + OLD + (1,)][1] == b"p:Mine,c:010123" and b"c:010123" in files(e2)["lamedb"]


def test_an_image_without_a_function_to_write_the_list(e2, monkeypatch):
	monkeypatch.delattr(Memory, "saveServicelist")
	e2.plugin.save_channel_list()  # no error: the files as they are
	assert files(e2) == e2.before


def test_an_image_without_lamedb5(e2):
	(e2.etc / "lamedb5").unlink()
	assert due(e2)
	assert b"New One" in files(e2)["lamedb"]


# --- what stops it --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("poll", [1, 2, 3])
def test_a_recording_stops_it_with_the_list_whole(e2, poll):
	e2.during = {poll: e2.start_recording}
	assert due(e2)
	untouched(e2)
	s = state(e2)
	assert s["queue"] == ROWS and s["tries"] == 1 and s["running"] is False and s["next_at"] > time.time() + 800
	e2.recording = False
	assert not due(e2)  # waits
	assert due(e2, s["next_at"] + 1) and state(e2)["queue"] == []


def test_switching_on_the_receiver_stops_it_and_the_service_plays(e2):
	def switched_on():
		handlers = list(e2.standby.inStandby.onClose)
		e2.standby.inStandby = None
		for handler in handlers:
			handler()
	e2.playing = None
	e2.during = {2: switched_on}
	assert due(e2)
	untouched(e2)
	assert e2.playing == LIVE


def test_it_is_given_up_after_some_tries(e2):
	now = time.time()
	for n in range(e2.plugin.scanlogic.NEW_CHANNELS_TRIES):
		e2.recording, e2.during = False, {e2.polls + 1: e2.start_recording}
		assert due(e2, now), n
		set_state(e2, **dict(state(e2), next_at=0))
	untouched(e2)
	assert state(e2)["queue"] == [] and state(e2)["tries"] == 0


@pytest.mark.parametrize("when", ["during the scan", "after the scan"])
def test_a_power_cut_during_the_search(e2, monkeypatch, when):
	class PowerCut(BaseException):
		pass

	def cut():
		raise PowerCut
	restore = e2.plugin.scanlogic.restore_channel_files
	if when == "during the scan":
		e2.during = {2: cut}
	else:
		monkeypatch.setattr(e2.plugin.scanlogic, "restore_channel_files", lambda *a: cut())
	with pytest.raises(PowerCut):
		e2.scheduler.run_due(time.time())
		e2.run()
	monkeypatch.setattr(e2.plugin.scanlogic, "restore_channel_files", restore)
	assert e2.plugin.scanlogic.restore_pending() and state(e2)["running"] is True
	e2.nav.record_event.clear()
	e2.db.transponders, e2.db.services = {}, {}  # enigma2 starts: the files as the power cut left them
	e2.db.reloadServicelist()
	e2.plugin.active_job.end()
	e2.scheduler = e2.plugin.Scheduler(e2.session)
	untouched(e2)
	s = state(e2)
	assert s["running"] is False and s["queue"] == ROWS and s["tries"] == 1 and s["next_at"] > time.time()  # not at once again
	assert "scan" not in json.loads(Path(e2.plugin.STATE_FILE).read_text())  # the contributed scan did not fail


@pytest.mark.parametrize("fails", ["lamedb", "lamedb5"])
def test_a_full_flash_while_adding_leaves_the_old_list(e2, monkeypatch, fails):
	sl = e2.plugin.scanlogic
	real, seen = sl._replace, []

	def replace(path, blocks, like):
		blocks = list(blocks)
		if os.path.basename(path) == fails and b"New One" in b"".join(blocks) and not seen:
			seen.append(1)
			raise OSError(28, "No space left on device")
		return real(path, blocks, like)
	monkeypatch.setattr(sl, "_replace", replace)
	assert due(e2)
	assert seen and files(e2) == e2.before and (e2.db.transponders, e2.db.services) == e2.memory
	assert state(e2)["queue"] == ROWS and "news" not in state(e2) and state(e2)["last"]["ok"] is False


def test_not_enough_free_space_changes_nothing(e2, monkeypatch):
	monkeypatch.setattr(e2.plugin.scanlogic, "free_space", lambda path: 1000)
	assert not due(e2)
	untouched(e2)
	assert e2.db.saves == 0 and state(e2)["queue"] == ROWS


@pytest.mark.parametrize("text", [b"", b"eDVB services /3/\ntransponders\nend\nservices\nend\n", b"eDVB services /4/\ntransponders\n00c00000:0001:0001\n",
	b"eDVB services /4/\ntransponders\nend\nservices\n0009:00c00000:0001:0001:1:0\nend\n"], ids=["empty", "version 3", "cut off", "a line lost"])
def test_a_lamedb_of_another_form_is_not_touched(e2, text):
	found = files(e2)
	(e2.etc / "lamedb").write_bytes(text)
	with pytest.raises(ValueError):
		e2.plugin.scanlogic.add_channels(found, [], str(e2.etc))
	assert files(e2) == dict(e2.before, lamedb=text)


# --- when it runs ---------------------------------------------------------------------------------------------------

def test_off_is_the_default_and_then_nothing_happens(e2, monkeypatch):
	assert e2.plugin.layout.sat_settings({})["new_channels"] is False
	e2.conf = {"plugin": {"contribute": "no"}}
	before = Path(e2.plugin.STATE_FILE).read_text()
	monkeypatch.setattr(e2.plugin, "new_channels_batch", None)
	assert not due(e2)
	untouched(e2)
	assert Path(e2.plugin.STATE_FILE).read_text() == before and e2.db.saves == 0


@pytest.mark.parametrize("on", [False, True])
def test_an_update_only_keeps_the_new_transponders_when_it_is_on(e2, monkeypatch, on):
	calls = []

	deferred = types.SimpleNamespace(addCallback=lambda fn: None, addErrback=lambda fn: None)

	def in_thread(work):
		work()
		return deferred
	monkeypatch.setattr(e2.plugin.threads, "deferToThread", in_thread, raising=False)
	monkeypatch.setattr(e2.plugin.uploader, "update_satellites", lambda s, **k: calls.append(k) or {"action": "unchanged"})
	monkeypatch.setattr(e2.plugin.uploader, "JobLock", contextlib.nullcontext)
	monkeypatch.setattr(e2.plugin, "lists_context", lambda *a: None)
	e2.conf["satellites"] = {"new_channels": "yes" if on else "no"}
	e2.plugin.update_satellites(lambda *a: None)
	assert len(calls) == 1 and calls[0].get("queue_new") is (True if on else None)


@pytest.mark.parametrize("why", ["not in standby", "recording", "timer", "list not loaded", "other job"])
def test_it_waits(e2, monkeypatch, why):
	if why == "not in standby":
		e2.standby.inStandby = None
	elif why == "recording":
		e2.recording = True
	elif why == "timer":
		monkeypatch.setattr(e2.plugin, "timer_begins", lambda session: [time.time() + 120])
	elif why == "list not loaded":
		monkeypatch.setattr(e2.plugin.uploader, "satellites_pending", lambda *a: True)
		monkeypatch.setattr(e2.scheduler, "activate_satellites", lambda now: False)
	else:
		e2.plugin.active_job.start("the quick scan")
	e2.scheduler.run_due(time.time())
	e2.run()
	assert e2.starts == [] and files(e2) == e2.before and state(e2)["queue"] == ROWS


def test_a_positioner_only_when_the_scans_may_use_it(e2):
	e2.plugin.nimmanager.getRotorSatListForNim = lambda slot: [(130, "Hotbird")]
	assert due(e2) and [s[2] for s in e2.starts] == [[11229000, 12188000]]
	assert not any(row[0] == 130 for row in state(e2)["queue"])
	set_state(e2, queue=ROWS[2:])
	e2.conf["scan"] = {"positioner": "yes"}
	assert due(e2) and e2.starts[-1][2] == [10834000]


def test_a_satellite_without_a_tuner_and_a_line_that_is_gone_are_left_out(e2):
	set_state(e2, queue=[[282, 11000000, 0, 27500000, -1, -1, 0, 1, -1], [192, 11999000, 0, 27500000, -1, -1, 0, 1, -1], ROWS[0]])
	assert due(e2) and [s[2] for s in e2.starts] == [[11229000]] and state(e2)["queue"] == []


def test_at_most_so_many_transponders_and_the_rest_the_next_night(e2, monkeypatch):
	sl = e2.plugin.scanlogic
	monkeypatch.setattr(sl.new_channels_batch, "__defaults__", (2,))
	assert due(e2) and e2.starts[-1][2] == [11229000, 12188000]
	s = state(e2)
	assert s["queue"] == ROWS[2:] and s["next_at"] > time.time() + 70000
	assert not due(e2)
	assert due(e2, s["next_at"] + 1) and state(e2)["queue"] == []


def test_no_free_tuner_keeps_what_was_not_searched(e2):
	e2.free = set()
	e2.scheduler.run_due(time.time())
	e2.run()
	untouched(e2)
	assert state(e2)["queue"] == ROWS and state(e2)["tries"] == 1


# --- which transponders wait ---------------------------------------------------------------------------------------

def test_the_new_and_changed_transponders_of_the_own_satellites(plugin):  # noqa: F811
	up = plugin.uploader
	old = sats(p192=[tp(11000), tp(11100), tp(11200)], p130=[tp(11000)])
	new = sats(p192=[tp(11001), tp(11100, symbol_rate=22000000), tp(11300, 1, is_id=4)], p130=[tp(11500)], p235=[tp(11000)])
	dish = ctx(tuners={"positions": [192, 235], "rotor": False, "site": None})
	assert [row[:5] for row in up.new_transponders(old, new, dish)] == [[192, 11100000, 0, 22000000, -1], [192, 11300000, 1, 27500000, 4]]
	assert up.new_transponders(None, new, dish) == [] and up.new_transponders(old, new, ctx(tuners=None)) == []


# --- taking the channels back ----------------------------------------------------------------------------------------

def test_taking_back_removes_only_what_was_added(e2):
	assert due(e2)
	assert e2.plugin.take_channels_back() == 3
	assert e2.db.services == e2.memory[1]
	assert {n: d for n, d in files(e2).items() if not n.startswith("lamedb")} == {n: d for n, d in e2.before.items() if not n.startswith("lamedb")}
	assert e2.plugin.scanlogic.added_channels() == set() and "news" not in state(e2)
	assert e2.plugin.take_channels_back() == 0


def test_a_channel_the_user_put_in_a_bouquet_or_timer_stays(e2):
	assert due(e2)
	(e2.etc / "userbouquet.favourites.tv").write_text(FAVOURITES + "#SERVICE 1:0:1:B:1:1:C00000:0:0:0:\n")
	(e2.etc / "timers.xml").write_text('<timers><timer serviceref="1:0:1:2:200:13E:822A54:0:0:0:"/></timers>')
	assert e2.plugin.take_channels_back() == 1
	assert set(e2.db.services) - set(e2.memory[1]) == {(11,) + OLD + (1,), (2, B, 0x200, 0x13E, 1)}


def test_the_line_to_take_them_back_is_only_there_with_added_channels(plugin):  # noqa: F811
	layout = plugin.layout
	assert layout.restore_choices({}) == []
	assert layout.restore_choices({"channels_added": True}) == [("channels", layout.CHANNELS_BACK)]


@pytest.mark.parametrize("state_of_box", ["free", "scan runs", "recording"])
def test_the_line_restore_on_the_tv(e2, monkeypatch, state_of_box):
	p, opened, shown = e2.plugin, [], []
	assert due(e2)
	monkeypatch.setattr(p, "ask", lambda session, then, text, default=False: then())
	monkeypatch.setattr(p, "open_screen", lambda *a, **k: opened.append(a))
	for name in ("TYPE_INFO", "TYPE_ERROR"):
		monkeypatch.setattr(p.MessageBox, name, name, raising=False)
	screen = types.SimpleNamespace(session=e2.session, build=lambda: None, show_state=shown.append)
	if state_of_box == "scan runs":
		p.active_job.start("the quick scan")
	e2.recording = state_of_box == "recording"
	p.SubScreen.channels_back(screen)
	assert (shown == ["Channels removed: 3"]) is (state_of_box == "free") and bool(opened) is (state_of_box != "free")
	assert bool(p.scanlogic.added_channels()) is (state_of_box != "free")


# --- settings and texts ----------------------------------------------------------------------------------------------

def test_the_setting_on_the_tv(tv):  # noqa: F811
	write_conf(tv, "[upload]\nregion = NL\n")
	settings = tv.Settings()
	assert settings.c.sat_new_channels.value is False
	assert settings.collect()[1]["satellites"]["new_channels"] == "no"
	settings.c.sat_new_channels.value = True
	settings.save()
	assert tv.layout.sat_settings(tv.read_conf()[1])["new_channels"] is True and tv.Settings().c.sat_new_channels.value is True
	keys = lambda satellites: [key for _k, key, _l in tv.layout.rows("advanced", {"satellites": satellites})]
	assert "sat_new_channels" in keys([(192, "Astra")]) and "sat_new_channels" not in keys([])


def test_the_phone_page_has_it_and_asks_on_the_tv(plugin):  # noqa: F811
	web, sats_ = plugin.webconfig, [(192, "Astra")]
	s, off = plugin.uploader.normalize({}), {"satellites": {"new_channels": "no"}}
	form = {"schedule": "off", "sat_schedule": "weekly", "has_new_channels": "1", "new_channels": "yes"}
	new_s, on, problem, _dropped = web.apply_form(form, s, off, sats_)
	assert problem == "" and plugin.layout.sat_settings(on)["new_channels"] is True
	diff = web.sensitive_diff(s, off, new_s, on)
	assert web.has_changes(diff) and web.describe(diff, s, off) == ["Add new channels automatically: on"]
	_s, kept = web.without_sensitive(diff, s, off, new_s, on, "off")
	assert plugin.layout.sat_settings(kept)["new_channels"] is False and kept["satellites"]["schedule"] == "weekly"
	assert plugin.layout.sat_settings(web.with_changes(diff, s, kept)[1])["new_channels"] is True
	# off is applied at once; a page without the line (no satellite set in a tuner) leaves it as it is
	_s, sections, _p, _d = web.apply_form({"schedule": "off", "has_new_channels": "1"}, s, on, sats_)
	assert plugin.layout.sat_settings(sections)["new_channels"] is False and not web.has_changes(web.sensitive_diff(s, on, s, sections))
	_s, sections, _p, _d = web.apply_form({"schedule": "off"}, s, on, [])
	assert plugin.layout.sat_settings(sections)["new_channels"] is True
	assert web.typed_values({"schedule": "off", "has_new_channels": "1", "new_channels": "yes"}, s, off, sats_)[1]["new_channels"] is True
	page = lambda satellites: web.form_html(s, on, satellites, "key", False)
	assert 'name="new_channels" value="yes" checked>' in page(sats_) and 'name="new_channels"' not in page([])


def test_whats_new_and_the_note_name_the_added_channels(plugin):  # noqa: F811
	c, entry = plugin.changes, {}
	assert c.channel_details({}) == [] and c.own_note({}) == ""
	c.keep_channel_news(entry, {"names": [], "moved": 0}, 5)
	assert entry == {}
	c.keep_channel_news(entry, {"names": ["One"], "moved": 0}, 5)
	c.keep_channel_news(entry, {"names": ["Two"] * 45, "moved": 2}, 6)
	s = {"new_channels": entry}
	assert c.own_note(s) == "Channels added: 46"
	lines = c.whats_new_lines(s, None)
	assert lines[:2] == ["Channels added: 46", "  One"] and lines[41:] == ["  and 6 more",
		"Transponders with a new frequency: 2. Run a channel search for them."]
	assert c.whats_new_news(s, None) == ["Channels added: 46"]
	entry["news"]["told"] = True
	assert c.own_note(s) == "" and c.channel_details(s)
	c.keep_channel_news(entry, {"names": ["Three"], "moved": 0}, 7)
	assert entry["news"]["count"] == 1 and entry["news"]["names"] == ["Three"]


def test_the_note_marks_the_channels_as_told(e2):
	assert due(e2)
	e2.plugin.uploader.own_changes_told(e2.plugin.STATE_FILE)
	assert e2.plugin.changes.own_note({"new_channels": state(e2)}) == ""
