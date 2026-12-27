"""What a provider broadcasts about a transponder (si.py): the tables, the reader, the quick and the full scan, the frequencies
that are not in the list, the upload and the check of the pull request."""
import json
import os
import socket
import struct
import sys
import types
from pathlib import Path

import pytest

from dvbgen import receiver_si
from test_compat import load_plugin, full_enigma
from test_robustness import plugin  # noqa: F401  (fixture)
from test_scan_complete import Nav, full_job, signal_file, standby  # noqa: F401  (fixtures)
from test_signal_plugin import ROOT, SCAN, settings, sl, up

sys.path.insert(0, os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate"))
import si  # noqa: E402

SECTIONS = {k: bytes.fromhex(v) for k, v in json.loads(Path(ROOT, "tests", "data", "si", "sections.json").read_text()).items()}


def section(table, ext, body, current=1):
	head = bytes((table,)) + struct.pack(">H", 0xB000 | (5 + len(body) + 4)) + struct.pack(">H", ext) + bytes((0xC0 | current, 0, 0)) + body
	return head + struct.pack(">I", si.crc32(head))


def pat(tsid):
	return section(si.PAT, tsid, b"")


def sat(freq, pol, sr, pos=192, fec=3, sys2=1, mod=2):
	flags = 0x80 | pol << 5 | sys2 << 2 | mod
	return bytes((0x43, 11)) + bytes.fromhex("%08d%04d" % (freq // 10, pos)) + bytes((flags,)) + bytes.fromhex("%07d%x" % (sr // 100, fec))


def nit(nid, *rows):
	"""rows: (tsid, onid, descriptors)."""
	loop = b"".join(struct.pack(">HHH", t, o, 0xF000 | len(d)) + d for t, o, d in rows)
	name = bytes((0x40, 4)) + b"Name"
	return section(si.NIT_ACTUAL, nid, struct.pack(">H", 0xF000 | len(name)) + name + struct.pack(">H", 0xF000 | len(loop)) + loop)


def tuned(freq, pol=0, pos=192, sr=22000000, **kw):
	return dict({"frequency": freq, "polarisation": pol, "symbol_rate": sr, "orbital_position": pos, "is_id": -1}, **kw)


# --- the tables --------------------------------------------------------------------------------------------------------

def test_a_recorded_nit():
	assert si.section_ok(SECTIONS["nit_actual_192"])
	rows = si.network_rows(SECTIONS["nit_actual_192"])
	assert rows == [{"type": "s", "pos": 192, "freq": 12515250, "pol": 0, "sr": 22000000, "fec": 4, "sys": 0, "mod": 1, "tsid": 1105, "onid": 53, "nid": 53}]
	assert receiver_si.valid(rows[0])  # no name, nothing else than the numbers


def test_a_damaged_row_costs_only_itself():
	assert len(si.network_rows(SECTIONS["nit_other_bad_bcd_235"])) == 35


def test_damaged_sections():
	good = SECTIONS["nit_actual_192"]
	for bad in (good[:-1], good[:20] + bytes((good[20] ^ 1,)) + good[21:], b"\x40", b"", section(si.NIT_ACTUAL, 1, b"", current=0)):
		assert not si.section_ok(bad)
	for cut in range(12, len(good)):  # whatever the lengths in it say, it never raises
		si.network_rows(good[:cut])


def test_west_and_streams():
	d = bytes((0x43, 11)) + bytes.fromhex("0112345600082602750003") + bytes((0x79, 5, 0xC0, 0x01, 0x00, 0x05, 7))
	row = si.network_rows(nit(1, (2, 3, d)))[0]
	assert (row["pos"], row["pol"], row["sys"], row["fec"], row["freq"], row["sr"], row["isid"], row["pls"]) == (-8, 1, 1, 3, 11234560, 27500000, 7, 65541)


def test_cable():
	d = bytes((0x44, 11)) + bytes.fromhex("03460000") + b"\xff\xf0" + bytes((5,)) + bytes.fromhex("0069000f")
	row = si.network_rows(nit(9, (1, 2, d)))[0]
	assert row == {"type": "c", "freq": 346000, "sr": 6900000, "fec": 0, "mod": 5, "tsid": 1, "onid": 2, "nid": 9} and receiver_si.valid(row)


def test_terrestrial():
	d = bytes((0x5A, 11)) + struct.pack(">I", 47400000) + bytes((0x1F, 0b10000010, 0b01001010)) + b"\xff" * 4
	row = si.network_rows(nit(9, (1, 2, d)))[0]
	assert receiver_si.valid(row) and (row["freq"], row["bw"], row["con"], row["hp"], row["lp"], row["gi"], row["tm"], row["sys"]) == (474000000, 0, 2, 2, 2, 1, 1, 0)
	open_frequency = d[:2] + b"\xff" * 4 + d[6:]
	row = si.network_rows(nit(9, (1, 2, open_frequency)))[0]
	assert "freq" not in row and receiver_si.valid(row)


def test_terrestrial_t2():
	def t2(payload):
		return bytes((0x7F, 1 + len(payload), 0x04)) + payload
	short = si.network_rows(nit(9, (1, 2, t2(bytes((0, 0x12, 0x34))))))[0]
	assert short == {"type": "t", "sys": 1, "plp": 0, "t2id": 0x1234, "tsid": 1, "onid": 2, "nid": 9} and receiver_si.valid(short)
	head = bytes((1, 0, 5, 0b00000000, 0b01110100))
	one = head + b"\x00\x07" + struct.pack(">I", 49000000) + b"\x00"
	row = si.network_rows(nit(9, (1, 2, t2(one))))[0]
	assert (row["freq"], row["bw"], row["gi"], row["tm"], row["plp"]) == (490000000, 0, 3, 6, 1) and receiver_si.valid(row)
	two = one + b"\x00\x08" + struct.pack(">I", 50600000) + b"\x00"  # two cells: no frequency, and never the cells
	row = si.network_rows(nit(9, (1, 2, t2(two))))[0]
	assert "freq" not in row and not any("cell" in k for k in row)


def test_the_own_row():
	rows = si.network_rows(nit(1, (10, 1, sat(11229000, 1, 22000000)), (11, 1, sat(11244000, 0, 22000000)), (12, 1, sat(11258000, 0, 22000000, pos=130))))
	assert si.own_row(rows, 10, tuned(11229500, 1))["freq"] == 11229000
	assert si.own_row(rows, 10, tuned(11229500, 0)) is None  # another polarisation: an old or wrong row
	assert si.own_row(rows, 10, tuned(11329500, 1)) is None
	assert si.own_row(rows, 11, tuned(11229500, 1)) is None  # another TSID
	assert si.own_row(rows, 12, tuned(11258000)) is None  # another position
	west = si.network_rows(nit(1, (5, 1, bytes((0x43, 11)) + bytes.fromhex("0112345600082602750003"))))
	assert si.own_row(west, 5, tuned(11234560, 1, pos=3592, sr=27500000))["pos"] == -8


# --- the reader ---------------------------------------------------------------------------------------------------------

class Air:
	"""The demux devices as sockets that keep the borders of the sections, as a demux does."""

	def __init__(self):
		self.send = {}
		self.opened = 0

	def open(self, path, pid, table, size):
		if path in self.missing:
			raise OSError(16, "busy")
		mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
		theirs.setblocking(False)
		self.send[path[-1], pid] = mine
		self.opened += 1
		return theirs.detach()

	missing = ()

	def on(self, demux, pid, *sections):
		for s in sections:
			self.send[str(demux), pid].send(s)


class Now:
	t = 100.0

	def __call__(self):
		return self.t


def reader(numbers=(3,), air=None, **kw):
	air, clock = air or Air(), Now()
	return si.Reader(numbers, folder="/x", opener=air.open, clock=clock, **kw), air, clock


OWN = nit(1, (10, 1, sat(11229000, 1, 22000000)), (11, 1, sat(12000000, 0, 27500000)))


def test_the_reader_of_a_tuned_channel():
	r, air, _clock = reader()
	assert r.ok and not r.poll() and r.own_row(tuned(11229000, 1)) is None
	air.on(3, 16, OWN)
	r.poll()
	assert r.own_row(tuned(11229000, 1)) is None  # which transponder it is comes with the PAT
	air.on(3, 0, pat(10))
	assert r.poll() and r.own_row(tuned(11229000, 1))["tsid"] == 10
	air.on(3, 16, OWN, OWN[:-1], b"\x40")
	assert not r.poll() and len(r.announced()) == 2
	r.close()
	r.close()


def test_a_demux_that_can_not_be_opened():
	air = Air()
	air.missing = ("/x/demux3",)
	r, _air, _clock = reader(air=air)
	assert not r.ok and "busy" in r.error and not r.poll() and r.own_row(tuned(1)) is None and r.announced() == []
	assert si.Reader([7], folder="/nonexistent").ok is False
	assert si.demuxes("/nonexistent") == []


def test_listening_along_with_a_scan():
	r, air, clock = reader((0, 1, 2), single=False)
	air.on(1, 16, OWN)
	r.poll()
	assert r.rows == {}  # not known which transponder it is
	air.on(1, 0, pat(10))
	air.on(1, 16, OWN)
	assert r.poll() and set(r.rows) == {10}
	clock.t += 6  # the scan uses demux 1: the filters on the others go
	air.on(1, 0, pat(10), pat(11))  # moved on within one poll: unclear, not kept
	air.on(1, 16, OWN)
	r.poll()
	assert set(r.rows) == {10} and len(r.demuxes) == 1
	air.on(1, 0, pat(11))
	r.poll()
	clock.t += 1  # no PAT for a while: tuning
	air.on(1, 16, OWN)
	r.poll()
	assert set(r.rows) == {10}
	r.close()


def test_the_ioctl_numbers(monkeypatch):
	monkeypatch.setattr(si.platform, "machine", lambda: "armv7l")
	assert (si._request(True, 43, 60), si._request(False, 45, 0)) == (0x403C6F2B, 0x6F2D)
	monkeypatch.setattr(si.platform, "machine", lambda: "mips")
	assert (si._request(True, 43, 60), si._request(False, 45, 0)) == (0x803C6F2B, 0x20006F2D)
	block = si.filter_block(16, 0x40)
	assert len(block) == 60 and block[:3] == struct.pack("=HB", 16, 0x40) and block[18] == 0xFF and block[-4:] == struct.pack("=I", 5)


# --- the quick scan -----------------------------------------------------------------------------------------------------

LIST = [(0, 11229000, 22000000, 1, 3, 1, 2, 2, 0, 2), (0, 11244000, 22000000, 0, 3, 1, 2, 2, 0, 2)]
NEW = nit(1, (10, 1, sat(11229000, 1, 22000000)), (77, 1, sat(12000000, 0, 27500000)), (78, 1, sat(12100000, 0, 27500000)))


class Box:
	"""A tuner on which on_air locks: {(MHz, pol): (tsid, [sections])}."""

	def __init__(self, plugin, monkeypatch, on_air, demux=3, positions=(192,), transponders=LIST):
		self.plugin, self.on_air, self.air, self.now, self.tuned = plugin, on_air, Air(), 1000.0, []
		self.wall = 1800000000.0  # what the clock of the box is ahead of the time since the start
		box = self

		class Signal:
			def get(self):
				return []

		class Frontend:
			def tune(self, p):
				box.tuned.append((p.tp["frequency"] // 1000, p.tp["polarisation"]))

			def getFrontendStatus(self, out):
				out["tuner_state"] = "LOCKED" if box.tuned[-1] in on_air else "FAILED"

			def getTransponderData(self, out, _original):
				out["frequency"] = box.tuned[-1][0] * 1000

		class Channel:
			receivedTsidOnid = Signal()

			def getFrontend(self):
				return Frontend()

			def requestTsidOnid(self):
				box.asked = True
				return 0

			def reserveDemux(self):
				if isinstance(demux, Exception):
					raise demux
				return demux
		monkeypatch.setattr(plugin, "features", {"provider_text": True})
		monkeypatch.setattr(plugin, "TRIED_FILE", str(Path(plugin.STATE_FILE).parent / "tried.json"))
		monkeypatch.setattr(plugin, "slots_for", lambda pos, s: ([0], set(), None))
		monkeypatch.setattr(plugin, "tuner_name", lambda slot: "Tuner (X1)")
		monkeypatch.setattr(plugin, "nimmanager", types.SimpleNamespace(getTransponders=lambda pos: list(transponders)))
		monkeypatch.setattr(plugin.time, "time", lambda: box.now + box.wall)
		monkeypatch.setattr(plugin.time, "monotonic", lambda: box.now)
		monkeypatch.setattr(plugin, "eDVBResourceManager", types.SimpleNamespace(getInstance=lambda: types.SimpleNamespace(allocateRawChannel=lambda slot: Channel())))
		monkeypatch.setattr(plugin, "eDVBFrontendParametersSatellite", Parameters)
		monkeypatch.setattr(plugin, "eDVBFrontendParameters", Parameters)
		real = si.Reader
		monkeypatch.setattr(plugin.si, "Reader", lambda numbers, **kw: real(numbers, folder="/x", opener=self.air.open, clock=lambda: box.now, **kw))
		self.asked = False
		self.calls = []
		self.job = plugin.ScanJob(types.SimpleNamespace(nav=Nav()), list(positions), {"tsid_timeout": 4, "lock_timeout": 6},
			lambda ok, m: self.calls.append((ok, m)))

	def run(self, steps=2000):
		self.job.next_position()
		sent = None
		for _unused in range(steps):
			if self.calls:
				break
			self.job.poll()
			self.now += 0.2
			here = len(self.tuned), self.tuned[-1]
			if self.tuned[-1] in self.on_air and self.job.reader is not None and sent != here:
				tsid, sections = self.on_air[self.tuned[-1]]
				if tsid is not None:
					self.air.on(3, 0, pat(tsid))
				self.air.on(3, 16, *sections)
				sent = here
			if self.asked:
				self.asked = False
				tsid = self.on_air[self.tuned[-1]][0]
				if tsid is not None:
					self.job.got_tsid(tsid, 1)
		assert self.calls, "the scan did not end"
		return json.load(open(self.plugin.SIGNAL_FILE))


class Parameters:
	def __init__(self):
		self.__dict__["tp"] = {}

	def __setattr__(self, key, value):
		self.tp[key] = value

	def setDVBS(self, p, _unused):
		self.__dict__["tp"] = p.tp


def test_the_quick_scan_keeps_the_own_rows_and_tries_new_frequencies(plugin, monkeypatch, standby):
	box = Box(plugin, monkeypatch, {(11229, 1): (10, [NEW]), (11244, 0): (11, []), (12000, 0): (77, [NEW])})
	data = box.run()
	assert box.calls[0][0] is True and box.calls[0][1].startswith("3 transponders locked (19.2E: 2 of 2)") and box.calls[0][1].endswith(", 1 new")
	assert box.tuned == [(11244, 0), (11229, 1), (12000, 0), (12100, 0)]
	assert [(r["tsid"], r["freq"]) for r in data["si"]] == [(10, 11229000), (77, 12000000)] and all(map(receiver_si.valid, data["si"]))
	text = open(plugin.SCAN_FILE).read()
	assert ",s:12000000:27500000:0:" in text and "12100000" not in text
	assert {e["freq"]: e.get("tuner") for e in data["signal"]} == {11229000: "Tuner (X1)", 11244000: "Tuner (X1)", 12000000: "Tuner (X1)"}
	assert set(json.load(open(plugin.TRIED_FILE))) == {"192:12000:0", "192:12100:0"}


def test_a_lock_without_an_sdt_is_no_new_transponder(plugin, monkeypatch, standby):
	box = Box(plugin, monkeypatch, {(11229, 1): (10, [NEW]), (12000, 0): (None, [])})
	data = box.run()
	assert "12000000" not in open(plugin.SCAN_FILE).read() and "new" not in box.calls[0][1] and len(data["si"]) == 1


def test_a_row_of_another_stream_is_not_kept(plugin, monkeypatch, standby):
	"""The demux gave the stream of something else: enigma2's own TSID says so."""
	box = Box(plugin, monkeypatch, {(11229, 1): (10, [NEW])})
	real = plugin.ScanJob.got_tsid
	monkeypatch.setattr(plugin.ScanJob, "got_tsid", lambda self, tsid, onid: real(self, 99, 1))
	assert "si" not in box.run() and box.calls[0][0] is True


@pytest.mark.parametrize("demux", [-1, None, RuntimeError("not here"), "busy", "broken"])
def test_the_scan_goes_on_without_the_text(plugin, monkeypatch, standby, demux):
	box = Box(plugin, monkeypatch, {(11229, 1): (10, [NEW]), (11244, 0): (11, [])}, demux=3 if isinstance(demux, str) else demux)
	if demux == "busy":
		box.air.missing = ("/x/demux3",)
	if demux == "broken":
		monkeypatch.setattr(si.Reader, "poll", lambda self: 1 / 0)
	data = box.run()
	assert box.calls[0][0] is True and "si" not in data and "19.2E: 2 of 2" in box.calls[0][1]


def test_an_image_without_reserve_demux(plugin, monkeypatch, standby):
	box = Box(plugin, monkeypatch, {(11229, 1): (10, [NEW]), (11244, 0): (11, [])})
	monkeypatch.setattr(plugin, "features", {"provider_text": False})
	data = box.run()
	assert box.calls[0][0] is True and "si" not in data and box.air.opened == 0
	assert [x[0] for x in plugin.feature_results() if "provider_text" in str(x[2])] == [plugin.selftest.INFO]


def test_the_self_test_knows_it_after_a_scan(plugin, monkeypatch, standby):
	"""Python sees the channel of enigma2 only when there is one: "unknown" before the first scan, known after it."""
	box = Box(plugin, monkeypatch, {(11229, 1): (10, [NEW]), (11244, 0): (11, [])})
	monkeypatch.setattr(plugin, "features", {"provider_text": None})
	assert [x[0] for x in plugin.feature_results() if "provider_text" in str(x[2])] == [plugin.selftest.INFO]
	box.run()
	assert plugin.features["provider_text"] is True
	assert not [x for x in plugin.feature_results() if "provider_text" in str(x[2]) and x[0] == plugin.selftest.INFO]


def test_waiting_for_the_text_ends(plugin, monkeypatch, standby):
	"""Nothing heard: until SLOW_REPEAT (a network that repeats slowly); the network without the own row: until REPEAT."""
	other = nit(1, (99, 1, sat(11230000, 1, 22000000)))
	for sections, seconds in (([], si.SLOW_REPEAT), ([other], si.REPEAT)):
		box = Box(plugin, monkeypatch, {(11229, 1): (10, sections), (11244, 0): (11, sections)})
		start = box.now
		assert "si" not in box.run()
		assert box.calls[0][0] is True and 2 * seconds <= box.now - start < 2 * (seconds + 2), (seconds, box.now - start)


def test_an_abort_closes_the_filters(plugin, monkeypatch, standby):
	box = Box(plugin, monkeypatch, {(11229, 1): (10, []), (11244, 0): (11, [])})
	box.job.next_position()
	box.job.poll()
	assert box.job.reader is not None
	box.job.abort("a recording started")
	box.job.poll()
	assert box.calls == [(False, "aborted: a recording started")] and box.job.reader is None


def test_which_frequencies_are_tried():
	listed = sl.tune_list(192, LIST)
	rows = si.network_rows(nit(1, *[(i, 1, sat(f, p, sr, pos)) for i, (f, p, sr, pos) in enumerate((
		(11230000, 1, 22000000, 192),  # on a carrier of the list
		(12000000, 0, 27500000, 192), (12050000, 1, 27500000, 192), (12100000, 0, 27500000, 192),
		(12200000, 0, 27500000, 130),  # another position
		(12300000, 2, 27500000, 192),  # a polarisation this dish has nothing on
		(4000000, 0, 27500000, 192), (12400000, 0, 200000, 192)))]))
	names = lambda limit, tried=(): [t["frequency"] // 1000 for t in sl.new_frequencies(192, listed, rows, dict(tried), limit)]
	assert names(10) == [12000, 12100, 12050] and names(1) == [12000] and names(0) == []
	assert names(2, {"192:12000:0": 5, "192:12100:0": 3}) == [12050, 12100]  # never tried, then the longest ago
	assert set(sl.tried_now({"a": 1, "b": 400 * 86400}, sl.new_frequencies(192, listed, rows, {}, 1), 401 * 86400)) == {"b", "192:12000:0"}


def test_the_expected_time_counts_the_reading():
	assert sl.scan_duration(100, 6, 4) == 100 * 11 + 300
	assert sl.scan_duration(100, 6, 4, si_timeout=sl.SI_EXPECTED) == 120 * 17.5 + 300


# --- the full scan ------------------------------------------------------------------------------------------------------

def test_the_full_scan_keeps_the_rows_of_what_it_found(plugin, monkeypatch, tmp_path, standby):
	job, calls = full_job(plugin, monkeypatch, tmp_path, [192], [])
	r, air, _clock = reader((0, 1), single=False)
	job.reader, job.todo = r, []
	air.on(1, 0, pat(1))
	air.on(1, 16, nit(1, (1, 1, sat(11229000, 1, 22000000)), (2, 1, sat(12000000, 0, 27500000))))
	job.listen()
	job.next_position()
	assert job.reader is None and calls[0][0] is True
	assert [(x["tsid"], x["freq"]) for x in json.load(open(plugin.SIGNAL_FILE))["si"]] == [(1, 11229000)]


def test_the_full_scan_without_a_demux(plugin, monkeypatch, tmp_path, standby):
	job, calls = full_job(plugin, monkeypatch, tmp_path, [192], [])
	monkeypatch.setattr(plugin, "features", {"provider_text": True})
	monkeypatch.setattr(plugin.si, "demuxes", lambda: 1 / 0)
	job.start_listening()
	assert job.reader is None
	job.finish()
	assert calls[0][0] is True and "si" not in json.load(open(plugin.SIGNAL_FILE))


# --- the upload and its check ---------------------------------------------------------------------------------------------

ROW = {"type": "s", "pos": 192, "tsid": 1002, "onid": 1, "nid": 1, "freq": 11229000, "pol": 1, "sr": 22000000, "fec": 2, "sys": 1, "mod": 2}


def prepared(rows, **kw):
	return up.prepare_upload(settings(**dict({"dishes": "192,282=75-80"}, **kw)), SCAN, date="2026-12-22", contributor="anna", si=rows)


def checked(r):
	sys.path.insert(0, os.path.join(ROOT, "scripts", "checks"))
	import receiver_pr as check
	problems = []
	meta = check.check_json(r["description"].decode(), "vusolo4k", "anna", problems)
	check.check_signal(meta, r["content"], problems)
	check.check_si(meta, r["content"], problems)
	return problems


@pytest.mark.parametrize("dishes", ["192,282=75-80", ""])
def test_the_upload_passes_the_check(dishes):
	r = prepared([ROW, ROW, dict(ROW, freq=12000000), dict(ROW, name="x"), {"type": "x"}, None, dict(ROW, tsid="1")], dishes=dishes)
	assert json.loads(r["description"])["si"] == [ROW] and checked(r) == []
	assert "si" not in json.loads(prepared([])["description"]) and checked(prepared([])) == []


@pytest.mark.parametrize("sr", [0, 99900, 100000100, 999999900])
def test_a_symbol_rate_the_check_refuses_does_not_cost_the_upload(sr):
	"""The provider broadcasts it, the plugin takes the row of the own transponder: one such row must not refuse all."""
	r = prepared([dict(ROW, sr=sr), dict(ROW, tsid=1003)])
	assert json.loads(r["description"])["si"] == [dict(ROW, tsid=1003)] and checked(r) == []


def test_the_plugin_and_the_check_know_the_same_symbol_rates():
	assert up.SI_SYMBOL_RATE == {k: receiver_si.KEYS[k][0]["sr"] for k in ("s", "c")}


def test_only_a_new_text_is_a_reason_to_upload():
	old, same, none, other = (prepared(x)["description"] for x in ([ROW], [ROW], [], [dict(ROW, fec=3)]))
	assert up.same_description(old, same) and up.same_description(old, none)
	assert not up.same_description(old, other) and not up.same_description(none, old)


def test_the_signal_file_carries_the_rows(tmp_path):
	(tmp_path / up.SIGNAL_FILE).write_text(sl.format_signal([], SCAN, si=[ROW]))
	assert up.read_si(str(tmp_path / "scan.lamedb5"), SCAN) == [ROW] and up.read_si(str(tmp_path / "scan.lamedb5"), SCAN + "x") == []


def test_the_plugin_and_the_check_know_the_same_keys():
	for kind, (required, optional) in receiver_si.KEYS.items():
		assert set(up.SI_KEYS[kind]) == set(required) | set(optional) | set(receiver_si.IDS)
		assert set(up.SI_KEYS[kind][:up.SI_REQUIRED[kind]]) == set(required) | set(receiver_si.IDS)


LINES = [("s", 192, 1, 11229000), ("c", 346000), ("t", 474000000)]
CABLE = {"type": "c", "tsid": 1, "onid": 2, "nid": 3, "freq": 346000, "sr": 6900000, "fec": 0, "mod": 5}
TERRESTRIAL = {"type": "t", "tsid": 1, "onid": 2, "nid": 3, "sys": 1, "plp": 0}


@pytest.mark.parametrize("rows,opted,word", [
	([ROW], (), None), ([ROW, CABLE, TERRESTRIAL], ("cable", "terrestrial"), None), ([dict(TERRESTRIAL, freq=474166000)], ("terrestrial",), None),
	([CABLE], (), "opt_in"), ([TERRESTRIAL], ("cable",), "opt_in"), ([ROW, ROW], (), "twice"), ([], (), "list of 1"), ("x", (), "list of 1"),
	([dict(ROW, freq=11329000)], (), "no transponder"), ([dict(ROW, pol=0)], (), "no transponder"), ([dict(CABLE, freq=354000)], ("cable",), "no transponder"),
	([dict(ROW, name="My street 1")], (), "not a row"), ([dict(ROW, fec=99)], (), "not a row"), ([dict(ROW, mod=True)], (), "not a row"),
	([dict(ROW, type=["s"])], (), "not a row"), ([{"type": "s"}], (), "not a row"), ([None], (), "not a row")])
def test_the_check_of_the_pull_request(rows, opted, word):
	problems = receiver_si.problems(rows, LINES, set(opted))
	assert (problems == []) if word is None else (len(problems) == 1 and word in problems[0]), problems


def test_the_plugin_module_has_the_reader(monkeypatch):
	assert load_plugin(monkeypatch, full_enigma()).si.Reader


def test_a_clock_that_is_set_back_does_not_hold_up_the_scan(plugin, monkeypatch, standby):
	box = Box(plugin, monkeypatch, {(11229, 1): (None, [])})  # no SDT: the check waits for it
	act = box.job.act

	def acts(action):
		act(action)
		if action == "request_tsid":
			box.wall -= 3600
	box.job.act = acts
	box.run(steps=300)  # a minute
	assert box.calls[0][0] is True and box.calls[0][1].startswith("1 transponders locked")
