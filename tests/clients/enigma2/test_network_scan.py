"""The quick scan of cable and terrestrial: only with "Share cable and terrestrial", only the provider or region set in a tuner."""
import json
import os
import struct
import sys
import types

import pytest

from dvbgen import receiver_si
from test_provider_text import ROOT, Box, Parameters, nit, si, sl, up
from test_robustness import plugin  # noqa: F401  (fixture)
from test_scan_complete import signal_file, standby  # noqa: F401  (fixtures)

CABLES = [(1, 346000, 6900000, 5, 0, 2, 0), (1, 354000, 6900000, 5, 0, 2, 0), (1, 346000, 6900000, 5, 0, 2, 0)]
TERRESTRIAL = [(2, 474000000, 8000000, 3, 5, 5, 4, 2, 4, 2, 1, 0), (2, 490000000, 0, 3, 5, 5, 4, 2, 4, 2, -1, 0)]


def cable(khz, sr=6900000, qam=5):
	return bytes((0x44, 11)) + bytes.fromhex("%08d" % (khz * 10)) + b"\xff\xf0" + bytes((qam,)) + bytes.fromhex("%07df" % (sr // 100))


def t2(hertz=None, plp=0, system=7):
	body = bytes((0x04, plp)) + struct.pack(">H", system)
	if hertz:
		body += bytes((0, 0b01110100)) + b"\x00\x01" + struct.pack(">I", hertz // 10) + b"\x00"
	return bytes((0x7F, len(body))) + body


@pytest.fixture
def networks(plugin, monkeypatch):
	"""A box with a satellite tuner (0), two cable tuners (1, 2) and a terrestrial one (3)."""
	monkeypatch.setattr(plugin.uploader, "tuner_deliveries", lambda *a: {"satellite", "cable", "terrestrial"})
	monkeypatch.setattr(plugin.enigma, "eDVBFrontendParametersCable", Parameters, raising=False)
	monkeypatch.setattr(plugin.enigma, "eDVBFrontendParametersTerrestrial", Parameters, raising=False)
	monkeypatch.setattr(Parameters, "setDVBC", lambda self, p: self.setDVBS(p, False), raising=False)
	monkeypatch.setattr(Parameters, "setDVBT", lambda self, p: self.setDVBS(p, False), raising=False)
	nim = types.SimpleNamespace(getNimListOfType=lambda kind: {"DVB-C": [1, 2], "DVB-T": [3]}.get(kind, []),
		getCableDescription=lambda slot: "Cable One", getTranspondersCable=lambda slot: CABLES,
		getTerrestrialDescription=lambda slot: "Region", getTranspondersTerrestrial=lambda name: TERRESTRIAL if name == "Region" else [])
	monkeypatch.setattr(plugin, "nimmanager", nim)
	nim.region_in_use = plugin.region_in_use
	monkeypatch.setattr(plugin, "region_in_use", lambda slot, kind: True)
	monkeypatch.setattr(plugin.config, "Nims", {1: 1, 2: 2, 3: 3}, raising=False)
	return nim


@pytest.fixture(autouse=True)
def agreed(plugin, monkeypatch):
	"""Somebody said Yes to the warning about sharing (tests/clients/enigma2/test_share_warning.py)."""
	for module in (plugin.uploader, up):
		monkeypatch.setattr(module, "share_agreed", lambda s, delivery: True)


def sharing(**kw):
	return up.normalize(dict({"only_satellite": False}, **kw))


def test_nothing_without_the_switch(plugin, networks):
	assert plugin.shared_networks(up.normalize({})) == []
	assert plugin.shared_networks(sharing()) == []
	assert plugin.shared_networks(sharing(share_cable=True, only_satellite=True)) == []
	assert [n.name for n in plugin.shared_networks(sharing(share_cable=True))] == ["cable"]


def test_the_provider_and_region_of_the_tuners(plugin, networks, monkeypatch):
	cables, terrestrial = plugin.shared_networks(sharing(share_cable=True, share_terrestrial=True))
	assert cables.slots == [1, 2] and [t["frequency"] for t in cables.transponders] == [346000, 354000]
	assert terrestrial.slots == [3] and [t["system"] for t in terrestrial.transponders] == [1, -1]
	networks.getCableDescription = lambda slot: "Provider %d" % slot  # another provider on the second tuner: only the first
	assert plugin.shared_networks(sharing(share_cable=True))[0].slots == [1]
	monkeypatch.setattr(plugin, "region_in_use", lambda slot, kind: False)
	assert plugin.shared_networks(sharing(share_cable=True)) == []
	networks.getNimListOfType = lambda kind: 1 / 0
	assert plugin.shared_networks(sharing(share_cable=True)) == []


def run(plugin, monkeypatch, on_air, **share):
	"""A quick scan without satellites. on_air: {frequency // 1000: (tsid, sections)}."""
	nim, targets = plugin.nimmanager, plugin.shared_networks(sharing(**share))
	box = Box(plugin, monkeypatch, {(k, None): v for k, v in on_air.items()}, positions=())
	monkeypatch.setattr(plugin, "nimmanager", nim)
	box.job.positions = targets

	class Frontend:
		def tune(self, p):
			box.tuned.append((p.tp["frequency"] // 1000, None))

		def getFrontendStatus(self, out):
			out["tuner_state"] = "LOCKED" if box.tuned[-1] in box.on_air else "FAILED"

		def getTransponderData(self, out, _original):
			out.update(frequency=box.tuned[-1][0] * 1000 if box.tuned[-1][0] > 400000 else box.tuned[-1][0] * 1000, modulation=5, constellation=4,
				bandwidth=8000000, system=1)
	channel = plugin.eDVBResourceManager.getInstance().allocateRawChannel(0)
	type(channel).getFrontend = lambda self: Frontend()
	return box, box.run()


def test_cable(plugin, monkeypatch, networks, standby):
	network = nit(5, (1, 1, cable(346000)), (2, 1, cable(354000)), (3, 1, cable(362000)), (4, 1, cable(370000)))
	box, data = run(plugin, monkeypatch, {346: (1, [network]), 362: (3, [network])}, share_cable=True)
	assert box.calls == [(True, "2 transponders locked (cable: 1 of 2), 1 new")]
	assert [f for f, _p in box.tuned] == [346, 354, 362, 370]
	text = open(plugin.SCAN_FILE).read()
	assert "t:ffff0000:0001:0001,c:346000:6900000:2:5:0:0:0\n" in text and "c:362000:" in text and "370000" not in text
	assert [(r["type"], r["tsid"], r["freq"], r["mod"]) for r in data["si"]] == [("c", 1, 346000, 5), ("c", 3, 362000, 5)]
	assert set(json.load(open(plugin.TRIED_FILE))) == {"c:362", "c:370"}
	checked(plugin, text, data["si"], "cable")


def test_terrestrial(plugin, monkeypatch, networks, standby):
	"""The network names the frequency of another transmitter for the first one and none for the second: both rows go
	without, the frequency is the one of the lock."""
	network = nit(5, (1, 1, t2(690000000)), (2, 1, t2()))
	box, data = run(plugin, monkeypatch, {474000: (1, [network]), 490000: (2, [network])}, share_terrestrial=True)
	assert box.calls[0][0] is True and "terrestrial: 2 of 2" in box.calls[0][1]
	assert [f for f, _p in box.tuned] == [474000, 490000, 690000]  # the named frequency is tried, nothing is there
	text = open(plugin.SCAN_FILE).read()
	assert "t:eeee0000:0001:0001,t:474000000:0:5:5:4:2:4:4:2:0:1:0\n" in text
	assert [(r["tsid"], "freq" in r, r["sys"]) for r in data["si"]] == [(1, False, 1), (2, False, 1)]
	checked(plugin, text, data["si"], "terrestrial")


def checked(plugin, text, rows, delivery):
	"""The upload of this scan passes the pull request check with the opt-in, and holds nothing of it without."""
	sys.path.insert(0, os.path.join(ROOT, "scripts", "checks"))
	import receiver_pr as check
	key = {"cable": "cable_provider", "terrestrial": "terrestrial_region"}[delivery]
	s = sharing(**{"share_" + delivery: True, key: "Provider", "name": "vusolo4k", "region": "NL", "services": False})
	channels = "eDVB services /5/\n"
	r = up.prepare_upload(s, text, date="2026-12-22", contributor="anna", channel_text=channels, tuners={delivery}, si=rows, satellite=False)
	d = json.loads(r["description"])
	assert d["opt_in"] == [delivery] and len(d["si"]) == len(rows) and "Region" not in str(d["si"])
	problems = []
	meta = check.check_json(r["description"].decode(), "vusolo4k", "anna", problems)
	check.check_lamedb(r["content"].encode(), problems, allowed={"satellite", delivery})
	check.check_si(meta, r["content"], problems)
	assert problems == []
	without = up.prepare_upload(up.normalize({"name": "vusolo4k", "region": "NL", "services": False}), text, contributor="anna", tuners={delivery}, si=rows)
	assert "si" not in json.loads(without["description"]) and delivery not in str(json.loads(without["description"]))


def test_a_busy_tuner_makes_the_scan_incomplete(plugin, monkeypatch, networks, standby):
	targets = plugin.shared_networks(sharing(share_cable=True))
	calls = []
	job = plugin.ScanJob(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[])), targets, {"tsid_timeout": 4, "lock_timeout": 6},
		lambda ok, m: calls.append((ok, m)))
	job.allocate = lambda slots: None
	job.next_position()
	assert calls == [(False, "no free tuner: cable: no free tuner")]


def receives(plugin, monkeypatch, *slots):
	"""The driver says for every tuner whether it can receive DVB-T2 (slots: the ones that can)."""
	manager = types.SimpleNamespace(frontendIsCompatible=lambda slot, kind: kind != "DVB-T2" or slot in slots)
	monkeypatch.setattr(plugin, "eDVBResourceManager", types.SimpleNamespace(getInstance=lambda: manager))


def test_a_tuner_without_t2_does_not_try_t2(plugin, monkeypatch, networks):
	"""A DVB-T tuner refuses every DVB-T2 frequency, and each one costs the time of a lock. "DVB-T or T2" (-1) stays."""
	receives(plugin, monkeypatch)
	network, = plugin.shared_networks(sharing(share_terrestrial=True))
	assert [t["system"] for t in network.transponders] == [-1] and network.no_t2 == 1
	receives(plugin, monkeypatch, 3)
	network, = plugin.shared_networks(sharing(share_terrestrial=True))
	assert [t["system"] for t in network.transponders] == [1, -1] and network.no_t2 == 0


def test_the_tuner_with_t2_gets_the_list(plugin, monkeypatch, networks):
	networks.getNimListOfType = lambda kind: {"DVB-T": [2, 3]}.get(kind, [])
	receives(plugin, monkeypatch, 3)
	network, = plugin.shared_networks(sharing(share_terrestrial=True))
	assert network.slots == [3] and len(network.transponders) == 2 and network.no_t2 == 0


def test_an_image_that_does_not_tell_tries_everything(plugin, monkeypatch, networks):
	for manager in (None, types.SimpleNamespace()):
		monkeypatch.setattr(plugin, "eDVBResourceManager", types.SimpleNamespace(getInstance=lambda manager=manager: manager))
		network, = plugin.shared_networks(sharing(share_terrestrial=True))
		assert len(network.transponders) == 2 and network.no_t2 == 0


def test_a_region_with_only_t2_is_named_and_not_tuned(plugin, monkeypatch, networks, standby):
	networks.getTranspondersTerrestrial = lambda name: TERRESTRIAL[:1]
	receives(plugin, monkeypatch)
	targets = plugin.shared_networks(sharing(share_terrestrial=True))
	calls = []
	job = plugin.ScanJob(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[])), targets, {"tsid_timeout": 4, "lock_timeout": 6},
		lambda ok, m: calls.append((ok, m)))
	job.allocate = lambda slots: pytest.fail("no tuner is needed")
	job.next_position()
	assert calls == [(True, "0 transponders locked (terrestrial: 1 not checked, the tuner has no DVB-T2)")]


# --- a tuner with cable and terrestrial on one socket ---------------------------------------------------------------------

class Nim:
	"""A tuner as enigma2 describes it: types is its multi type ({"0": "DVB-C", ...}, empty for a tuner with one). As it is: an
	image without "combined" and without a setting per reception; with hybrid(per_reception=True): OpenATV."""

	def __init__(self, slot, types, set_to):
		self.slot = self.frontend_id = slot
		self.types, self.set_to = types, set_to

	def isMultiType(self):
		return len(self.types) > 1

	def isFBCTuner(self):
		return False

	def getType(self):
		return self.types[self.set_to]

	def getMultiTypeList(self):
		return self.types

	def canBeCompatible(self, kind):
		return any(t.startswith(kind) for t in self.types.values())


class PliNim(Nim):
	"""OpenPLi and OpenViX: a tuner whose receptions work side by side is "combined" and no multi type."""

	def __init__(self, slot, types, set_to, combined=()):
		Nim.__init__(self, slot, types, set_to)
		self.combined = combined

	def isCombined(self):
		return bool(self.combined)

	def isMultiType(self):
		return not self.combined and len(self.types) > 1

	def isCompatible(self, kind):
		return any(t.startswith(kind) for t in self.combined or [self.getType()])


HYBRID = {"0": "DVB-C", "1": "DVB-T"}


def reception_settings(cable, terrestrial):
	"""The settings of a tuner on OpenATV: a switch per reception."""
	part = lambda mode: types.SimpleNamespace(configMode=types.SimpleNamespace(value=mode))
	return types.SimpleNamespace(dvbc=part(cable), dvbt=part(terrestrial))


@pytest.fixture
def hybrid(plugin, monkeypatch, networks, tmp_path):
	"""hybrid(nims, files, per_reception): the tuners of the box, the slots whose driver has a file with the mode, and whether
	every reception of a tuner has its own switch in the settings (OpenATV)."""
	def tuners(nims, files=(0, 1, 2, 3), per_reception=False):
		for slot in files:
			(tmp_path / ("mode%d" % slot)).write_text("0")
		monkeypatch.setattr(plugin, "FRONTEND_MODE", str(tmp_path / "mode%d"), raising=False)
		monkeypatch.setattr(plugin.config, "Nims", {n.slot: reception_settings("enabled", "enabled") if per_reception else n.slot for n in nims},
			raising=False)
		networks.nim_slots = nims
		networks.getNimListOfType = lambda kind: [n.slot for n in nims if getattr(n, "isCompatible", n.canBeCompatible)(kind)]
		return plugin.shared_networks(sharing(share_cable=True, share_terrestrial=True))
	return tuners


@pytest.mark.parametrize("nim", [Nim, PliNim], ids=["an older image", "OpenPLi and OpenViX"])
@pytest.mark.parametrize("set_to, checked_now, other", [("0", "cable", ("terrestrial", 2, "DVB-C")), ("1", "terrestrial", ("cable", 2, "DVB-T"))],
	ids=["set to DVB-C", "set to DVB-T"])
def test_only_the_reception_the_tuner_is_set_to(hybrid, nim, set_to, checked_now, other):
	"""Cable and antenna both on: the tuner has one of them at a time, and tuning the other would switch it over."""
	found = {n.name: n for n in hybrid([nim(0, HYBRID, set_to)])}
	assert found[checked_now].slots == [0] and len(found[checked_now].transponders) == 2 and not found[checked_now].set_to
	name, count, tuner = other
	assert (found[name].slots, found[name].transponders, found[name].left_out, found[name].set_to) == ([], [], count, tuner)


@pytest.mark.parametrize("set_to", ["0", "1"], ids=["set to DVB-C", "set to DVB-T"])
def test_an_image_that_switches_the_tuner_itself_checks_both(hybrid, set_to):
	"""OpenATV switches the tuner to the reception of the transponder it tunes, whatever the setting says; its tuner setup does
	not show that setting, and a new one is the first reception. So nothing is skipped because of it."""
	cable, terrestrial = hybrid([Nim(0, HYBRID, set_to)], per_reception=True)
	assert (cable.slots, len(cable.transponders), cable.left_out) == ([0], 2, 0)
	assert (terrestrial.slots, len(terrestrial.transponders), terrestrial.left_out) == ([0], 2, 0)


def test_every_reception_goes_to_the_tuner_that_is_set_to_it(hybrid):
	for nim in (Nim, PliNim):
		cable, terrestrial = hybrid([nim(0, HYBRID, "1"), nim(1, HYBRID, "0")])
		assert (cable.name, cable.slots, cable.left_out) == ("cable", [1], 0)
		assert (terrestrial.name, terrestrial.slots, terrestrial.left_out) == ("terrestrial", [0], 0)


def test_the_provider_of_the_tuner_that_is_set_to_cable_counts(hybrid, networks):
	networks.getCableDescription = lambda slot: "Provider %d" % slot
	cable, _terrestrial = hybrid([Nim(0, HYBRID, "1"), Nim(1, HYBRID, "0")])
	assert cable.slots == [1]


def test_a_tuner_that_receives_both_side_by_side_checks_both(hybrid):
	"""No file with the mode, or "combined" (OpenPLi, OpenViX): the driver takes every reception that is on."""
	for nim in (Nim(0, HYBRID, "0"), PliNim(0, HYBRID, "0", combined=("DVB-C", "DVB-T"))):
		cable, terrestrial = hybrid([nim], files=())
		assert cable.slots == terrestrial.slots == [0] and not cable.left_out and not terrestrial.left_out


def test_a_reception_that_is_switched_off_is_not_named(plugin, monkeypatch, networks, hybrid):
	"""Off in the tuner setup: nothing to check and nothing skipped, in the form of the settings of either image."""
	monkeypatch.setattr(plugin, "region_in_use", networks.region_in_use)
	off, on = types.SimpleNamespace(value="nothing"), types.SimpleNamespace(value="enabled")
	part = lambda mode: types.SimpleNamespace(configMode=mode)
	nims = [Nim(0, HYBRID, "1")]
	hybrid(nims)
	for slot, names in ((types.SimpleNamespace(dvbc=part(off), dvbt=part(on)), ["terrestrial"]), (types.SimpleNamespace(configMode=off), [])):
		monkeypatch.setattr(plugin.config, "Nims", {0: slot})
		assert [n.name for n in plugin.shared_networks(sharing(share_cable=True, share_terrestrial=True))] == names


def test_a_setting_left_on_a_reception_that_is_off_says_nothing(plugin, monkeypatch, hybrid, networks):
	"""OpenATV keeps "DVB-C" in the setting of a tuner whose cable was switched off elsewhere: the antenna is still checked."""
	nims = [Nim(0, HYBRID, "0")]
	hybrid(nims)
	monkeypatch.setattr(plugin, "region_in_use", networks.region_in_use)
	monkeypatch.setattr(plugin.config, "Nims", {0: reception_settings("nothing", "enabled")})
	network, = plugin.shared_networks(sharing(share_cable=True, share_terrestrial=True))
	assert (network.name, network.slots, network.left_out) == ("terrestrial", [0], 0)


def test_an_image_that_does_not_tell_the_reception_checks_both(hybrid, networks):
	class Old:
		slot = 0

		def canBeCompatible(self, kind):
			return True
	cable, terrestrial = hybrid([Old()])
	assert cable.slots == terrestrial.slots == [0]


def test_the_result_names_what_was_skipped(plugin, monkeypatch, hybrid, standby):
	"""The other reception is not tuned; the log, the saved state and the line on the TV say how many and why. The setting of
	the tuner is only read."""
	receives(plugin, monkeypatch)
	nim = PliNim(0, HYBRID, "1")
	targets = hybrid([nim])
	calls, tuned = [], []
	job = plugin.ScanJob(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[])), targets, {"tsid_timeout": 4, "lock_timeout": 6},
		lambda ok, m: calls.append((ok, m)))
	job.allocate = lambda slots: slots[0]
	job.start_check = lambda where, transponders, *a: (tuned.append((where, len(transponders))), job.next_position())
	job.next_position()
	assert tuned == [("terrestrial", 1)] and nim.set_to == "1"
	assert calls == [(True, "0 transponders locked (cable: 2 not checked, the tuner is set to DVB-T, "
		"terrestrial: 1 not checked, the tuner has no DVB-T2)")]
	assert job.summary["skipped"] == [["DVB-C", 2, "DVB-T"], ["DVB-T2", 1, ""]]
	lines = plugin.layout.status_lines({"scan": dict(job.summary, ok=True, time=0, message=calls[0][1])}, "scan", contribute=True)
	assert lines[1:] == ["Quick scan: 2 DVB-C frequencies skipped, the tuner is set to DVB-T",
		"Quick scan: 1 DVB-T2 frequency skipped, the tuner has no DVB-T2"]


class SwitchingTuner:
	"""The tuner of OpenATV: tuning switches the driver over (the file with the mode), at the next run of the timer."""

	def __init__(self, plugin, monkeypatch, tmp_path, mode="0", free=True):
		self.file, self.free, self.held, self.tuned, self.timers = tmp_path / "mode0", free, 0, [], []
		tuner = self

		class Timer:
			def __init__(self):
				self.callback, self.running = [], False
				tuner.timers.append(self)

			def start(self, ms, once=False):
				self.running = True

			def stop(self):
				self.running = False

		class Channel:
			def __init__(self):
				tuner.held += 1

			def __del__(self):
				tuner.held -= 1

			def getFrontend(self):
				return self

			def tune(self, parameters):
				tuner.tuned.append(parameters)
		manager = types.SimpleNamespace(allocateRawChannel=lambda slot: Channel() if self.free else None)
		monkeypatch.setattr(plugin, "eDVBResourceManager", types.SimpleNamespace(getInstance=lambda: manager))
		monkeypatch.setattr(plugin, "eTimer", Timer)
		monkeypatch.setattr(plugin, "frontend_parameters", lambda tp: tp["type"])
		self.file.write_text(mode + "\n")

	def run(self):
		for timer in [t for t in self.timers if t.running]:
			timer.running = False
			for f in list(timer.callback):
				f()

	def settle(self, plugin):
		for _i in range(plugin.TUNER_BACK_SETTLE):
			self.run()


def quick_scan(plugin, targets, scanned):
	"""A quick scan of these networks; scanned: what the check of each does (the tuner is held meanwhile)."""
	calls = []
	job = plugin.ScanJob(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[], RecordTimer=types.SimpleNamespace(isRecording=lambda: False),
		getRecordings=lambda: [])), targets, {"tsid_timeout": 4, "lock_timeout": 6}, lambda ok, m: calls.append(ok))
	job.start_check = lambda where, transponders, *a: (scanned(where), job.next_position())
	job.next_position()
	return job, calls


def test_the_tuner_is_put_back_after_the_scan(plugin, monkeypatch, hybrid, standby, tmp_path):
	"""Cable, then antenna: the tuner would stay on the antenna. One transponder of the first reception switches it back, and
	then it is free again. The setting is not touched."""
	nim = Nim(0, HYBRID, "0")
	targets = hybrid([nim], per_reception=True)
	tuner = SwitchingTuner(plugin, monkeypatch, tmp_path)
	_job, calls = quick_scan(plugin, targets, lambda where: tuner.file.write_text({"cable": "0", "terrestrial": "1"}[where]))
	assert calls == [True] and tuner.tuned == [], "the driver gets time to settle"
	tuner.settle(plugin)
	assert tuner.tuned == [plugin.scanlogic.CABLE_TYPE] and tuner.held == 1
	tuner.run()
	assert tuner.held == 1, "not before the driver has switched"
	tuner.file.write_text("0\n")
	tuner.run()
	assert tuner.held == 0 and not any(t.running for t in tuner.timers) and nim.set_to == "0"


def test_a_tuner_that_does_not_switch_back_is_let_go(plugin, monkeypatch, hybrid, standby, tmp_path):
	targets = hybrid([Nim(0, HYBRID, "0")], per_reception=True)
	tuner = SwitchingTuner(plugin, monkeypatch, tmp_path)
	quick_scan(plugin, targets, lambda where: tuner.file.write_text("1"))
	for _i in range(100):
		tuner.run()
	assert tuner.held == 0 and not any(t.running for t in tuner.timers)


@pytest.mark.parametrize("why", ["not switched", "in use", "that reception is off", "recording"])
def test_when_the_tuner_is_not_put_back(plugin, monkeypatch, hybrid, networks, standby, tmp_path, why):
	"""Nothing to do, or a tuner somebody needs: it switches by itself for whatever is tuned next."""
	targets = hybrid([Nim(0, HYBRID, "0")], per_reception=True)
	tuner = SwitchingTuner(plugin, monkeypatch, tmp_path)
	if why == "that reception is off":
		monkeypatch.setattr(plugin, "region_in_use", networks.region_in_use)
		monkeypatch.setattr(plugin.config, "Nims", {0: reception_settings("nothing", "enabled")})
	if why == "recording":
		monkeypatch.setattr(plugin, "is_recording", lambda session: True)

	def scanned(where):
		if why != "not switched":
			tuner.file.write_text("1")
		if why == "in use" and where == "terrestrial":
			tuner.free = False
	_job, calls = quick_scan(plugin, targets, scanned)
	tuner.settle(plugin)
	assert calls == [True] and tuner.tuned == [] and tuner.held == 0 and not any(t.running for t in tuner.timers)


def test_a_driver_that_switches_after_the_last_frequency(plugin, monkeypatch, hybrid, standby, tmp_path):
	"""The driver holds enigma2 up while it tries: the switch for the last frequency can come when the scan is over."""
	targets = hybrid([Nim(0, HYBRID, "0")], per_reception=True)
	tuner = SwitchingTuner(plugin, monkeypatch, tmp_path)
	quick_scan(plugin, targets, lambda where: None)
	tuner.run()
	tuner.file.write_text("1")
	tuner.settle(plugin)
	assert tuner.tuned == [plugin.scanlogic.CABLE_TYPE]


def test_only_the_quick_scan_checks_them(plugin, monkeypatch, networks):
	started = []

	class Job:
		def __init__(self, session, positions, *a):
			started.append([getattr(p, "name", p) for p in positions])

		def start(self):
			plugin.active_job.end()
	for name in ("ScanJob", "FullScanJob"):
		monkeypatch.setattr(plugin, name, Job)
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [(192, "Astra")])
	monkeypatch.setattr(plugin, "read_conf", lambda: (sharing(share_cable=True), {}))
	for source in ("scan", "full"):
		plugin.scan(None, lambda ok, m: None, sections={"scan": {"source": source}})
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [])  # a box with only a cable tuner
	plugin.scan(None, lambda ok, m: None, sections={"scan": {"source": "scan"}})
	assert started == [[192, "cable"], [192], ["cable"]]


def test_the_rows_of_a_network():
	rows = si.network_rows(nit(5, (1, 1, t2(474000000)), (1, 9, bytes((0x5A, 11)) + struct.pack(">I", 47400000) + bytes((0x1F, 0x82, 0x4A)) + b"\xff" * 4)))
	tp = sl.network_list(TERRESTRIAL)[0]
	assert si.own_row(rows, 1, tp)["sys"] == 1 and si.own_row(rows, 1, dict(tp, system=0))["sys"] == 0
	assert si.own_row(rows, 1, dict(tp, system=-1, frequency=474166000))["freq"] == 474000000
	assert si.own_row(rows, 2, tp) is None and all(map(receiver_si.valid, rows))
	assert sl.new_networks([], rows, {}, 5) == []


# --- "DVB-T or T2" -------------------------------------------------------------------------------------------------

OPEN = (2, 490000000, 8000000, 3, 5, 5, 4, 2, 4, 2, -1, 0)
SIGNAL = {"tuner_signal_quality_db": 2100, "tuner_signal_quality": 40000, "tuner_signal_power": 30000}


def line(system=-1, plp=0, mhz=490, bandwidth=8000000):
	return OPEN[:1] + (mhz * 1000000, bandwidth) + OPEN[3:10] + (system, plp)


def checked_on(on_air, *lines, t2=True, status=SIGNAL, tsid=5, listed=None, **kw):
	"""TransponderCheck on these lines. on_air: {(MHz, system tuned, PLP): system the tuner reports}; enigma2 tunes system -1 as
	DVB-T. -> (the check, [(MHz, system, PLP) tuned], [progress at every tuning])."""
	check = sl.TransponderCheck(sl.network_list(lines) if listed is None else listed, 6, 4, t2=t2, **kw)
	now, tuned, progress = 1000.0, [], []
	action = "tune" if check.start(now) else "done"
	while action != "done":
		tp = check.current
		if action == "tune":
			tuned.append((tp["frequency"] // 1000000, tp["system"], tp["plp_id"]))
			progress.append(check.progress())
		found = on_air.get((tp["frequency"] // 1000000, max(tp["system"], 0), tp["plp_id"]))
		reported = {"system": found, "plp_id": tp["plp_id"], "frequency": tp["frequency"]}
		now += 0.2
		assert now < 2000, "the check did not end"
		action = check.poll("FAILED" if found is None else "LOCKED", now, reported, dict(status) if found is not None else {})
		if action == "request_tsid":
			action = check.got_tsid(tsid, 1 if tsid >= 0 else -1, now) if tsid is not None else "wait"
	return check, tuned, progress


def got(check):
	return [(r["frequency"] // 1000000, r["system"], r["plp_id"]) for r in check.results]


def test_an_open_system_that_locks_as_dvb_t_is_tried_once():
	check, tuned, _p = checked_on({(490, 0, 0): 0}, line())
	assert tuned == [(490, -1, 0)] and got(check) == [(490, 0, 0)] and check.failed == []


def test_an_open_system_is_tried_with_dvb_t2_once_dvb_t_fails():
	"""The scan file, and so the upload, has the system the tuner measured. One frequency, however many tries."""
	check, tuned, progress = checked_on({(490, 1, 0): 1, (498, 0, 0): 0}, line(), line(mhz=498))
	assert tuned == [(490, -1, 0), (490, 1, 0), (498, -1, 0)] and progress == [(0, 2), (0, 2), (1, 2)]
	assert got(check) == [(490, 1, 0), (498, 0, 0)] and check.failed == []
	text = sl.format_scan(check.results)
	assert ",t:490000000:0:5:5:3:2:4:4:2:0:1:0\n" in text and ",t:498000000:0:5:5:3:2:4:4:2:0:0:0\n" in text


def test_an_open_system_that_fails_twice_is_one_failure():
	check, tuned, progress = checked_on({}, line())
	assert tuned == [(490, -1, 0), (490, 1, 0)] and progress == [(0, 1), (0, 1)]
	assert check.results == [] and [t["system"] for t in check.failed] == [-1], "the line of the list, once"


def test_a_tuner_without_dvb_t2_gets_no_second_try():
	check, tuned, _p = checked_on({(490, 1, 0): 1}, line(), t2=False)
	assert tuned == [(490, -1, 0)] and len(check.failed) == 1


@pytest.mark.parametrize("system", (0, 1))
def test_a_known_system_gets_no_second_try(system):
	check, tuned, _p = checked_on({(490, 1 - system, 0): 1 - system}, line(system))
	assert tuned == [(490, system, 0)] and len(check.failed) == 1


def test_the_second_try_keeps_the_plp():
	check, tuned, _p = checked_on({(490, 1, 3): 1}, line(plp=3))
	assert tuned == [(490, -1, 3), (490, 1, 3)] and got(check) == [(490, 1, 3)]


def test_an_open_line_next_to_a_dvb_t2_line_costs_nothing_twice():
	"""The line with a PLP goes first. When it locks the frequency is DVB-T2, so the open line is not tried as DVB-T any more."""
	lines = [line(), line(1, 3)]
	assert [(t["system"], t["plp_id"]) for t in sl.network_list(lines)] == [(1, 3), (-1, 0)]
	check, tuned, _p = checked_on({(490, 1, 3): 1, (490, 1, 0): 1}, *lines)
	assert tuned == [(490, 1, 3), (490, 1, 0)] and got(check) == [(490, 1, 3), (490, 1, 0)]
	check, tuned, _p = checked_on({(490, 1, 3): 1}, *lines)
	assert tuned == [(490, 1, 3), (490, 1, 0)] and len(check.failed) == 1
	check, tuned, _p = checked_on({(490, 0, 0): 0}, *lines)
	assert tuned == [(490, 1, 3), (490, -1, 0)] and got(check) == [(490, 0, 0)]
	check, tuned, _p = checked_on({}, *lines)
	assert tuned == [(490, 1, 3), (490, -1, 0), (490, 1, 0)], "no tuning twice"


def test_an_open_line_stands_for_the_lines_with_the_same_frequency_and_plp():
	assert [t["system"] for t in sl.network_list([line(0), line(1), line()])] == [-1]
	assert [t["system"] for t in sl.network_list([line(0), line(1)])] == [0, 1], "nothing is open"
	assert len(sl.network_list([line(1, bandwidth=7000000), line()])) == 2, "another channel width is another line"


def test_the_quick_scan_reports_the_measured_dvb_t2(plugin, monkeypatch, networks, standby):
	"""The whole way: tune, the row of the provider, the scan file and the upload."""
	monkeypatch.setattr(networks, "getTranspondersTerrestrial", lambda name: [line(), line(mhz=498)])
	targets = plugin.shared_networks(sharing(share_terrestrial=True))
	assert targets[0].second_tries == 2
	box = Box(plugin, monkeypatch, {(490, None): (5, [nit(5, (5, 1, t2()))])}, positions=())
	monkeypatch.setattr(plugin, "nimmanager", networks)
	box.job.positions = targets
	shown, systems = [], []
	box.job.progress = lambda text, percent=None: shown.append((text.split("\n")[0], percent))

	class Frontend:
		def tune(self, p):
			systems.append((p.tp["frequency"] // 1000000, p.tp["system"]))
			box.tuned.append((p.tp["frequency"] // 1000000, None) if p.tp["system"] == 1 else (0, None))

		def getFrontendStatus(self, out):
			out["tuner_state"] = "LOCKED" if box.tuned[-1] in box.on_air else "FAILED"

		def getTransponderData(self, out, _original):
			out.update(frequency=490000000, bandwidth=8000000, system=1, plp_id=0)
	channel = plugin.eDVBResourceManager.getInstance().allocateRawChannel(0)
	type(channel).getFrontend = lambda self: Frontend()
	data = box.run()
	assert systems == [(490, -1), (490, 1), (498, -1), (498, 1)]
	assert box.calls == [(True, "1 transponders locked (terrestrial: 1 of 2)")]
	assert shown[0] == shown[1] and shown[2] == shown[3] and shown[0] != shown[2]
	text = open(plugin.SCAN_FILE).read()
	assert "t:eeee0000:0005:0001,t:490000000:0:5:5:3:2:4:4:2:0:1:0\n" in text
	assert [(r["tsid"], r["sys"]) for r in data["si"]] == [(5, 1)]
	checked(plugin, text, data["si"], "terrestrial")


def test_the_time_counts_the_second_tries(plugin, monkeypatch, networks):
	"""Also: a tuner that has DVB-T2 goes first when the system is open, the others can still do DVB-T."""
	monkeypatch.setattr(networks, "getTranspondersTerrestrial", lambda name: [line(), line(0, mhz=498), line(mhz=506)])
	networks.getNimListOfType = lambda kind: {"DVB-T": [3, 4]}.get(kind, [])
	monkeypatch.setattr(plugin.config, "Nims", {3: 3, 4: 4}, raising=False)
	receives(plugin, monkeypatch, 4)
	(terrestrial,) = plugin.shared_networks(sharing(share_terrestrial=True))
	assert terrestrial.slots == [4, 3] and terrestrial.second_tries == 2
	receives(plugin, monkeypatch)
	(terrestrial,) = plugin.shared_networks(sharing(share_terrestrial=True))
	assert terrestrial.slots == [3, 4] and terrestrial.second_tries == 0
	assert sl.scan_duration(3, 6, 4, second_tries=2) == sl.scan_duration(3, 6, 4) + 2 * 7
	check, _tuned, _p = checked_on({}, line(), line(0, mhz=498), line(mhz=506))
	check.start(0)
	assert check.second_tries_left() == 0, "all done"
	check = sl.TransponderCheck(sl.network_list([line(), line(0, mhz=498), line(mhz=506)]), t2=True)
	check.start(0)
	left = [check.second_tries_left()]
	for now in range(1, 6):
		check.poll("FAILED", now)
		left.append(check.second_tries_left())
	assert left == [2, 1, 1, 1, 0, 0]
	text = plugin.layout.check_progress("terrestrial", 0, 1, 3, 0, 0, 17.5, 70)[0]
	assert text != plugin.layout.check_progress("terrestrial", 0, 1, 3, 0, 0, 17.5)[0]


# --- a lock on nothing ---------------------------------------------------------------------------------------------

NOTHING = {"tuner_signal_quality_db": 0x12345678, "tuner_signal_quality": 0, "tuner_signal_power": 0, "tuner_bit_error_rate": 0}
CABLE_LINE = (1, 73000, 6900000, 5, 0, 2, 0)


def locked(line, status, tsid=-1, row=None, sends=0, t2=False, tsid_timeout=4):
	"""One transponder that stays locked. status: what the tuner measures; tsid None: the image has no answer; row: the row of
	the provider, heard after a second; sends: seconds until the tuner measures anything. -> the check."""
	check = sl.TransponderCheck(sl.network_list([line]), 6, tsid_timeout, None, sl.SI_TIMEOUT, t2=t2)
	check.start(0)
	now, action = 0, "tune"
	while action != "done":
		now += 0.25
		assert now < 60, "the check did not end"
		if row is not None and now == 0.25:
			check.si_wait = True
		if row is not None and now == 1.25:
			check.got_si(row)
		action = check.poll("LOCKED", now, {}, dict(status if now >= sends else NOTHING))
		if action == "request_tsid" and tsid is not None:
			action = check.got_tsid(tsid, tsid, now)
	return check


@pytest.mark.parametrize("line", (CABLE_LINE, OPEN))
@pytest.mark.parametrize("tsid", (-1, None))
def test_a_lock_without_ids_and_signal_is_not_received(line, tsid):
	"""A driver can say "locked" without a signal, for example right after the tuner was switched to another reception."""
	for status in (NOTHING, {}, {"tuner_bit_error_rate": 0}):
		check = locked(line, status, tsid)
		assert check.results == [] and len(check.failed) == 1 and len(check.unproven) == 1


@pytest.mark.parametrize("line", (CABLE_LINE, OPEN))
def test_a_driver_without_signal_values_counts_with_ids(line):
	for status in (NOTHING, {}):
		(tp,) = locked(line, status, 7).results
		assert (tp["tsid"], tp["onid"]) == (7, 7)


@pytest.mark.parametrize("status", ({"tuner_signal_quality_db": 1200}, {"tuner_signal_quality": 30000}, {"tuner_signal_power": 20000}))
def test_a_signal_counts_without_ids(status):
	(tp,) = locked(CABLE_LINE, dict(NOTHING, **status)).results
	assert tp["tsid"] == -1
	assert len(locked(CABLE_LINE, dict(NOTHING, **status), tsid_timeout=0, sends=2).results) == 1, "the driver gets time to measure"


T2_ROW = {"type": "t", "sys": 1, "plp": 2, "t2id": 0, "tsid": 7, "onid": 7, "nid": 7}


def test_the_provider_corrects_a_tuner_that_repeats_the_question():
	"""Seen on a receiver: DVB-T is asked, the tuner locks the DVB-T2 signal, and reports DVB-T with every other value "auto"."""
	check = locked(OPEN, SIGNAL, 7, T2_ROW, t2=True)
	(tp,) = check.results
	assert (tp["system"], tp["plp_id"]) == (1, 2) and check.si == [T2_ROW]
	assert ",t:490000000:0:5:5:3:2:4:4:2:0:1:2\n" in sl.format_scan(check.results)
	(tp,) = locked(OPEN, SIGNAL, 8, T2_ROW, t2=True).results
	assert tp["system"] <= 0, "the row of another transponder says nothing"


def test_a_measured_system_stays():
	requested = sl.network_list([OPEN])[0]
	entry = dict(requested, system=0)
	assert sl.with_provider_system(entry, requested, {"system": 0, "constellation": 2}, T2_ROW) == entry
	assert sl.with_provider_system(entry, requested, {"system": 0, "constellation": requested["constellation"]}, T2_ROW)["system"] == 1
	assert sl.with_provider_system(entry, requested, None, None) == entry


def test_the_row_of_the_provider_gives_the_ids():
	row = {"type": "c", "tsid": 9, "onid": 8, "nid": 8, "freq": 73000, "sr": 6900000, "fec": 0, "mod": 5}
	check = locked(CABLE_LINE, NOTHING, row=row)
	assert [(t["tsid"], t["onid"]) for t in check.results] == [(9, 8)] and check.si == [row]


def test_a_dvb_t_lock_on_nothing_is_followed_by_dvb_t2():
	check = sl.TransponderCheck(sl.network_list([OPEN]), 6, 4, t2=True)
	check.start(0)
	assert check.poll("LOCKED", 1, {}, NOTHING) == "request_tsid" and check.got_tsid(-1, -1, 1.5) == "wait"
	assert check.poll("LOCKED", 6, {}, NOTHING) == "tune" and check.current["system"] == 1
	assert check.poll("LOCKED", 7, {"system": 1}, SIGNAL) == "request_tsid" and check.got_tsid(3, 1, 8) == "done"
	assert [(t["system"], t["tsid"]) for t in check.results] == [(1, 3)] and check.failed == []


def test_a_satellite_lock_counts_as_before():
	satellite = sl.tune_list(192, [(0, 11229000, 22000000, 1, 2, 1, 2, 2, 0, 2)])
	check = sl.TransponderCheck(satellite, 6, 0)
	check.start(0)
	assert check.poll("LOCKED", 1, {}, NOTHING) == "done" and len(check.results) == 1


def test_the_quick_scan_does_not_send_a_lock_on_nothing(plugin, monkeypatch, networks, standby):
	box, data = run(plugin, monkeypatch, {346: (None, []), 354: (2, [])}, share_cable=True)
	assert box.calls == [(True, "1 transponders locked (cable: 1 of 2)")] and "si" not in data
	text = open(plugin.SCAN_FILE).read()
	assert "c:354000:" in text and "c:346000:" not in text


# --- new frequencies and a tuner without DVB-T2 ------------------------------------------------------------------------------

def t(hertz):
	return bytes((0x5A, 11)) + struct.pack(">I", hertz // 10) + bytes((0x1F, 0x82, 0x4A)) + b"\xff" * 4


@pytest.mark.parametrize("has_t2", [False, True])
def test_new_dvb_t2_frequencies_only_go_to_a_tuner_with_dvb_t2(plugin, monkeypatch, networks, standby, has_t2):
	"""As for the list itself: what the network names as DVB-T2 is skipped and counted, also a frequency the list has as DVB-T2.
	Not tried is not remembered as tried: another tuner can still try it."""
	networks.getTranspondersTerrestrial = lambda name: [line(0, mhz=474), line(1, mhz=490)]
	monkeypatch.setattr(plugin, "lacks_t2", lambda slot: not has_t2)
	network = nit(5, (1, 1, t(474000000)), (2, 1, t2(490000000)), (3, 1, t2(690000000)), (4, 1, t(498000000)), (5, 1, t2(682000000)))
	box, _data = run(plugin, monkeypatch, {474000: (1, [network])}, share_terrestrial=True)
	new = [682000, 690000] if has_t2 else []
	assert [f for f, _p in box.tuned] == [474000] + [490000] * has_t2 + [498000] + new
	assert set(json.load(open(plugin.TRIED_FILE))) == {"t:498"} | {"t:%d" % (f // 1000) for f in new}
	assert box.job.summary.get("skipped", []) == ([] if has_t2 else [["DVB-T2", 3, ""]])  # 490 once: it is in the list
	assert ("2 new not checked, the tuner has no DVB-T2" in box.calls[0][1]) is not has_t2


def test_a_region_without_dvb_t2_counts_the_new_ones_too(plugin, monkeypatch, networks, standby):
	networks.getTranspondersTerrestrial = lambda name: [line(0, mhz=474)]
	monkeypatch.setattr(plugin, "lacks_t2", lambda slot: True)
	box, _data = run(plugin, monkeypatch, {474000: (1, [nit(5, (1, 1, t(474000000)), (3, 1, t2(690000000)))])}, share_terrestrial=True)
	assert [f for f, _p in box.tuned] == [474000] and box.job.summary["skipped"] == [["DVB-T2", 1, ""]]


def test_a_tuner_with_dvb_t2_goes_first_for_what_the_network_may_name(plugin, monkeypatch, networks):
	networks.getTranspondersTerrestrial = lambda name: [line(0, mhz=474)]
	networks.getNimListOfType = lambda kind: {"DVB-T": [2, 3]}.get(kind, [])
	receives(plugin, monkeypatch, 3)
	(terrestrial,) = plugin.shared_networks(sharing(share_terrestrial=True))
	assert terrestrial.slots == [3, 2]


# --- frequencies that can not be right ------------------------------------------------------------------------------

@pytest.mark.parametrize("hertz", [10, 39000000, 901000000, 0xFFFFFFF0 * 10])
def test_a_terrestrial_frequency_that_can_not_be_is_not_tried(hertz):
	"""A network that names nonsense: enigma2 has no room for such a value, and the scan ended with an error every time."""
	listed = sl.network_list([(2, 474000000, 8000000, 3, 5, 5, 4, 2, 4, 2, 1, 0)])
	row = {"type": "t", "freq": hertz, "sys": 1, "tsid": 9, "onid": 1}
	assert sl.new_networks(listed, [row], {}, 20) == [] and sl.new_t2(listed, [row]) == 0
	assert [t["frequency"] for t in sl.new_networks(listed, [row, dict(row, freq=690000000)], {}, 20)] == [690000000]


@pytest.mark.parametrize("khz, sr", [(1000, 6900000), (1200000, 6900000), (362000, 0), (362000, 90000000)])
def test_a_cable_frequency_or_symbol_rate_that_can_not_be_is_not_tried(khz, sr):
	row = {"type": "c", "freq": khz, "sr": sr, "mod": 5, "fec": 0, "tsid": 9, "onid": 1}
	assert sl.new_networks(sl.network_list(CABLES), [row], {}, 20) == []
	assert len(sl.new_networks(sl.network_list(CABLES), [dict(row, freq=362000, sr=6900000)], {}, 20)) == 1


# --- the ID and the lock at the end of a transponder ---------------------------------------------------------------------

def satellite_check():
	check = sl.TransponderCheck(sl.tune_list(192, [(0, 11229000, 22000000, 1, 2, 1, 2, 2, 0, 2)]), 6, 4, None, sl.SI_TIMEOUT)
	check.start(0)
	assert check.poll("LOCKED", 1, {}, SIGNAL) == "request_tsid"
	check.si_wait = True
	return check


ROW = {"type": "s", "tsid": 1019, "onid": 1, "nid": 1, "pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "sys": 1, "fec": 2, "mod": 2}


def test_an_sdt_that_comes_late_still_gives_the_id():
	"""After the wait for the SDT the check goes on for the text of the provider: the SDT can come meanwhile."""
	check = satellite_check()
	assert check.poll("LOCKED", 5.5, {}, SIGNAL) == "wait"
	assert check.got_tsid(-1, -1, 5.7) == "wait"
	assert check.got_tsid(1019, 1, 6) == "wait", "the text of the provider can still come"
	assert check.got_tsid(-1, -1, 6.2) == "wait"
	check.got_si(None)
	assert check.poll("LOCKED", 6.4, {}, SIGNAL) == "done"
	assert [(t["tsid"], t["onid"]) for t in check.results] == [(1019, 1)]


def test_the_row_of_the_provider_gives_the_ids_of_a_satellite_transponder_too():
	check = satellite_check()
	assert check.poll("LOCKED", 5.5, {}, SIGNAL) == "wait"
	check.got_si(ROW)
	assert check.poll("LOCKED", 6, {}, SIGNAL) == "done"
	assert [(t["tsid"], t["onid"]) for t in check.results] == [(1019, 1)] and check.si == [ROW]


def test_a_lock_that_is_gone_at_the_end_is_not_received():
	check = satellite_check()
	now = 1.2
	while check.phase != "done":
		check.poll("LOSTLOCK", now, None, {})
		now += 0.2
	assert check.results == [] and len(check.failed) == 1 and check.signal[0][0]["lock"] == 0


def test_a_lock_that_comes_back_or_gave_an_id_is_received():
	check = satellite_check()
	check.poll("LOSTLOCK", 2, None, {})
	check.poll("LOCKED", 5.5, {}, SIGNAL)
	assert check.poll("LOCKED", 30, {}, SIGNAL) == "done" and len(check.results) == 1
	check = satellite_check()
	assert check.got_tsid(1019, 1, 2) == "wait"
	assert check.poll("LOSTLOCK", 30, None, {}) == "done" and len(check.results) == 1
