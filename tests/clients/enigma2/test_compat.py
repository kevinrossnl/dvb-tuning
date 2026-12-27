"""Other images and other tuner setups: positions behind a positioner are skipped unless allowed, and a missing enigma2
function switches off only the part that needs it (clients/enigma2/plugin/ChannelListsUpdate)."""
import importlib
import os
import sys
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "clients" / "enigma2" / "plugin"
sys.path.insert(0, str(PLUGIN_DIR / "ChannelListsUpdate"))
import scanlogic  # noqa: E402


# --- positioner ---------------------------------------------------------------------------------------------------

def test_a_direct_tuner_is_used_and_the_positioner_tuner_is_not():
	assert scanlogic.choose_slots([0, 1], [1], False) == ([0], "")


def test_a_position_only_behind_a_positioner_is_skipped():
	assert scanlogic.choose_slots([1], [1], False) == ([], scanlogic.SKIPPED_POSITIONER)
	assert scanlogic.SKIPPED_POSITIONER == "skipped (positioner)"


def test_allowed_positioner_comes_after_the_direct_tuners():
	assert scanlogic.choose_slots([1, 0, 2], [1], True) == ([0, 2, 1], "")
	assert scanlogic.choose_slots([1], [1], True) == ([1], "")


def test_no_tuner_is_not_a_positioner_skip():
	assert scanlogic.choose_slots([], [], False) == ([], "")


def test_unknown_positioner_info_means_scan():
	assert scanlogic.choose_slots([0], None, False) == ([0], "")


def test_positioner_setting_default_off_and_round_trip():
	s = scanlogic.scan_settings({})
	assert s["positioner"] is False
	s = scanlogic.scan_settings({"positioner": "yes"})
	assert s["positioner"] is True and scanlogic.scan_section(s)["positioner"] == "yes"


def test_first_transponder_behind_a_positioner_waits_longer():
	s = scanlogic.scan_settings({"lock_timeout": "6"})
	assert scanlogic.lock_timeouts(s, False) == (6, 6)
	assert scanlogic.lock_timeouts(s, True) == (6, scanlogic.POSITIONER_LOCK_TIMEOUT)
	check = scanlogic.TransponderCheck([{"t": 1}, {"t": 2}], 6, 0, first_lock_timeout=60)
	check.start(0)
	assert check.poll("TUNING", 30) == "wait"  # the dish is still turning
	assert check.poll("TUNING", 61) == "tune"  # first transponder given up after 60 s
	assert check.poll("TUNING", 66) == "wait"
	assert check.poll("TUNING", 67) == "done"  # the next ones have the normal 6 s


# --- what the image offers ------------------------------------------------------------------------------------------

ALL = {f: True for f in scanlogic.FEATURES}


def test_everything_present_nothing_unavailable():
	for part in ("scan", "full", "restart"):
		assert scanlogic.unavailable_text(part, ALL) == ""


def test_unknown_counts_as_present():
	assert scanlogic.unavailable_text("scan", {f: None for f in scanlogic.FEATURES}) == ""


def test_missing_component_scan_only_switches_off_the_full_scan():
	f = dict(ALL, component_scan=False)
	assert scanlogic.unavailable_text("scan", f) == ""
	assert "full scan is not available" in scanlogic.unavailable_text("full", f)
	assert "eComponentScan" in scanlogic.unavailable_text("full", f)


def test_missing_tsid_onid_does_not_stop_the_check():
	assert scanlogic.unavailable_text("scan", dict(ALL, tsid_onid=False)) == ""


def test_missing_raw_channel_switches_off_the_check():
	assert "quick scan is not available" in scanlogic.unavailable_text("scan", dict(ALL, raw_channel=False))


# --- the plugin module with stand-ins for enigma2 -------------------------------------------------------------------

class Stub(types.ModuleType):
	"""A module whose unknown names are empty classes, enough to import the plugin without enigma2."""
	def __getattr__(self, name):
		if name.startswith("__"):
			raise AttributeError(name)
		value = type(name, (object,), {"__init__": lambda self, *a, **k: None})
		setattr(self, name, value)
		return value


class FeParams:
	def __init__(self):
		for key in ("frequency", "symbol_rate", "polarisation", "fec", "inversion", "orbital_position", "system",
				"modulation", "rolloff", "pilot", "is_id", "pls_mode", "pls_code", "t2mi_plp_id", "t2mi_pid"):
			setattr(self, key, 0)


class FakeNim:
	def __init__(self, slots, rotor):
		self.slots, self.rotor = slots, rotor

	def getNimListForSat(self, pos):
		return list(self.slots.get(pos, []))

	def getRotorSatListForNim(self, slot):
		return [(pos, "sat", 1) for pos in self.rotor.get(slot, [])]

	def getTransponders(self, pos):
		return []


def load_plugin(monkeypatch, enigma_names, nim=None, classes=None):
	"""classes: {module: {name: class}} put into the stand-in modules before the import (an image's own Screen)."""
	enigma = types.ModuleType("enigma")
	for name in ("eDVBDB", "eTimer", "getDesktop"):
		setattr(enigma, name, type(name, (object,), {}))
	for name, value in enigma_names.items():
		setattr(enigma, name, value)
	stubs = {"enigma": enigma}
	for name in ("twisted", "twisted.internet", "twisted.internet.threads", "Components", "Components.ActionMap",
			"Components.config", "Components.ConfigList", "Components.Label", "Components.NimManager", "Components.Pixmap", "Components.ScrollLabel",
			"Components.Sources", "Components.Sources.StaticText", "Plugins", "Plugins.Plugin", "Screens", "Screens.MessageBox",
			"Screens.Screen"):
		stubs[name] = Stub(name)
	stubs["Components.NimManager"].nimmanager = nim or FakeNim({}, {})
	for module, names in (classes or {}).items():
		for name, value in names.items():
			setattr(stubs[module], name, value)
	for name, module in stubs.items():
		monkeypatch.setitem(sys.modules, name, module)
	monkeypatch.syspath_prepend(str(PLUGIN_DIR))
	monkeypatch.syspath_prepend(str(ROOT / "clients" / "common"))
	for name in [m for m in sys.modules if m.startswith("ChannelListsUpdate")]:
		monkeypatch.delitem(sys.modules, name)
	return importlib.import_module("ChannelListsUpdate.plugin")


def full_enigma():
	class ResourceManager:
		@staticmethod
		def getInstance():
			return None

		def allocateRawChannel(self, slot):
			return None

	class Channel:
		def requestTsidOnid(self):
			return 0

		def reserveDemux(self):
			return 3

	class ComponentScan:
		scanNetworkSearch = 1

		def addInitial(self, p):
			pass

		def start(self, *a):
			return 0

	return {"eDVBResourceManager": ResourceManager, "iDVBChannel": Channel, "eComponentScan": ComponentScan,
		"eDVBFrontendParametersSatellite": FeParams, "eDVBFrontendParameters": object, "quitMainloop": lambda code: None}


def test_plugin_loads_and_finds_everything_on_a_complete_image(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(plugin.si, "demuxes", lambda: [0, 1])
	f = plugin.probe_features()
	assert all(v is True for v in f.values()), f
	assert plugin.unavailable("scan") == "" and plugin.unavailable("full") == "" and plugin.unavailable("restart") == ""


def test_plugin_still_loads_when_enigma2_lacks_names(monkeypatch):
	names = full_enigma()
	for gone in ("eComponentScan", "quitMainloop"):
		del names[gone]
	plugin = load_plugin(monkeypatch, names)
	assert plugin.unavailable("scan") == ""
	assert "eComponentScan" in plugin.unavailable("full")
	assert "quitMainloop" in plugin.unavailable("restart")
	plugin.restart_gui(False)  # does nothing instead of failing


def test_frontend_parameters_without_multistream_fields(monkeypatch):
	class OldFeParams:
		frequency = symbol_rate = 0
	names = dict(full_enigma(), eDVBFrontendParametersSatellite=OldFeParams)
	plugin = load_plugin(monkeypatch, names)
	assert "is_id" in plugin.unavailable("scan")


def test_plugin_skips_positioner_positions(monkeypatch):
	nim = FakeNim({192: [0, 1], 130: [1], 235: [0]}, {1: [192, 130]})
	plugin = load_plugin(monkeypatch, full_enigma(), nim)
	assert plugin.slots_for(192, {"positioner": False}) == ([0], {1}, "")
	assert plugin.slots_for(130, {"positioner": False}) == ([], {1}, "skipped (positioner)")
	assert plugin.slots_for(130, {"positioner": True}) == ([1], {1}, "")
	assert plugin.slots_for(235, {"positioner": False}) == ([0], set(), "")


def test_image_without_rotor_list_scans_normally(monkeypatch):
	class NimWithoutRotor(FakeNim):
		def getRotorSatListForNim(self, slot):
			raise AttributeError("not offered")
	plugin = load_plugin(monkeypatch, full_enigma(), NimWithoutRotor({192: [0]}, {}))
	assert plugin.slots_for(192, {"positioner": False}) == ([0], set(), "")


# --- a GUI restart in standby starts in standby again, without waking the TV --------------------------------------

class FakeTimer:
	def __init__(self):
		self.callback, self.started = [], None

	def start(self, ms, once=False):
		self.started = ms

	def fire(self):
		for f in self.callback:
			f()


def standby_stand_ins(monkeypatch, plugin, tmp_path):
	"""Screens.Standby (with OpenATV's TVinStandby), Tools.Notifications and Components.HdmiCec as enigma2 has them."""
	calls = []

	class TV:
		def skipHdmiCecNow(self, value):
			calls.append(("skip cec", value))

	class Standby:
		def __init__(self, session):
			calls.append("standby opened")
			standby.inStandby = self

	standby = types.ModuleType("Screens.Standby")
	standby.Standby, standby.inStandby, standby.TVinStandby = Standby, None, TV()
	notifications = types.ModuleType("Tools.Notifications")
	notifications.queue = []
	notifications.AddNotification = lambda screen, *a, **k: notifications.queue.append(screen)
	tools = types.ModuleType("Tools")
	tools.Notifications = notifications
	monkeypatch.setattr(sys.modules["Screens"], "Standby", standby, raising=False)
	for name, module in (("Screens.Standby", standby), ("Tools", tools), ("Tools.Notifications", notifications),
			("Components.HdmiCec", types.ModuleType("Components.HdmiCec"))):
		monkeypatch.setitem(sys.modules, name, module)
	monkeypatch.setattr(plugin, "RESTART_MARKER", str(tmp_path / "restart-to-standby"))
	monkeypatch.setattr(plugin, "POWERUP_WITHOUT_TV", str(tmp_path / "powerup_without_waking_tv.txt"))
	monkeypatch.setattr(plugin, "STATE_FILE", str(tmp_path / "state.json"))
	monkeypatch.setattr(plugin, "eTimer", FakeTimer)
	return standby, notifications, calls


class FakeSession:
	def __init__(self, calls):
		self.nav = types.SimpleNamespace(skipWakeup=False)
		self.calls = calls

	def open(self, screen, *args):
		self.calls.append("session.open")
		return screen(self)


def test_restart_in_standby_leaves_a_marker_and_restarts_only_the_gui(monkeypatch, tmp_path):
	codes = []
	plugin = load_plugin(monkeypatch, dict(full_enigma(), quitMainloop=codes.append))
	standby_stand_ins(monkeypatch, plugin, tmp_path)
	plugin.restart_gui(True)
	assert codes == [3] and (tmp_path / "restart-to-standby").exists()
	(tmp_path / "restart-to-standby").unlink()
	plugin.restart_gui(False)  # asked on screen: no standby afterwards
	assert codes == [3, 3] and not (tmp_path / "restart-to-standby").exists()


def test_autostart_after_a_restart_in_standby_keeps_the_tv_off(monkeypatch, tmp_path):
	"""autostart runs before Navigation, which sends the HDMI-CEC wake-up: "power on without TV" must be set then."""
	plugin = load_plugin(monkeypatch, full_enigma())
	standby_stand_ins(monkeypatch, plugin, tmp_path)
	(tmp_path / "restart-to-standby").write_text("1")
	plugin.autostart(reason=0)
	assert plugin.restore_standby and plugin.restoring_standby()
	assert (tmp_path / "powerup_without_waking_tv.txt").read_text() == "True"
	assert not (tmp_path / "restart-to-standby").exists()  # used once
	plugin.autostart(reason=1)  # the GUI stops: nothing


def test_a_normal_start_and_an_old_marker_change_nothing(monkeypatch, tmp_path):
	plugin = load_plugin(monkeypatch, full_enigma())
	standby_stand_ins(monkeypatch, plugin, tmp_path)
	plugin.autostart(reason=0)
	assert not plugin.restore_standby and not (tmp_path / "powerup_without_waking_tv.txt").exists()
	marker = tmp_path / "restart-to-standby"
	marker.write_text("1")
	old = time.time() - 3600
	os.utime(marker, (old, old))
	plugin.autostart(reason=0)
	assert not plugin.restore_standby and not marker.exists() and not (tmp_path / "powerup_without_waking_tv.txt").exists()
	assert plugin.take_restart_marker(str(tmp_path / "missing")) is False


def test_back_to_standby_as_a_notification_without_cec(monkeypatch, tmp_path):
	"""Standby comes as a notification (opened as soon as the InfoBar runs) and skips the HDMI-CEC messages, so a TV
	used with another input is not switched off; the check afterwards does not open it twice."""
	plugin = load_plugin(monkeypatch, full_enigma())
	standby, notifications, calls = standby_stand_ins(monkeypatch, plugin, tmp_path)
	monkeypatch.setattr(plugin, "restore_standby", True)
	session = FakeSession(calls)
	plugin.return_to_standby(session)
	assert session.nav.skipWakeup is True and len(notifications.queue) == 1 and calls == []
	screen = notifications.queue[0]
	assert issubclass(screen, standby.Standby) and screen.__name__ == "Standby"
	screen(session)  # the InfoBar opens it
	assert calls == [("skip cec", True), "standby opened"]  # skipped before the standby sends its messages
	assert not plugin.restoring_standby()
	standby.inStandby = None  # someone switched the box on before the check
	plugin.standby_timer.fire()
	assert calls == [("skip cec", True), "standby opened"]


def test_back_to_standby_when_the_notification_never_ran(monkeypatch, tmp_path):
	plugin = load_plugin(monkeypatch, full_enigma())
	standby, notifications, calls = standby_stand_ins(monkeypatch, plugin, tmp_path)
	session = FakeSession(calls)
	plugin.return_to_standby(session)
	assert plugin.standby_timer.started == 15000
	plugin.standby_timer.fire()
	assert calls == ["session.open", ("skip cec", True), "standby opened"]


def test_back_to_standby_on_an_image_without_tvinstandby(monkeypatch, tmp_path):
	plugin = load_plugin(monkeypatch, full_enigma())
	standby, notifications, calls = standby_stand_ins(monkeypatch, plugin, tmp_path)
	del standby.TVinStandby
	plugin.return_to_standby(FakeSession(calls))
	notifications.queue[0](FakeSession(calls))
	assert calls == ["standby opened"]
