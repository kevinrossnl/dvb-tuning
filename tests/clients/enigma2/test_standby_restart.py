"""The GUI restart in standby: what it waits for (power timers of OpenViX, a paused recording, a later failed download)
and that it leaves the TV alone, also on images without OpenATV's TVinStandby (OpenPLi, OpenViX). The stand-ins for HdmiCec
send the same messages at the same moments as the HdmiCec.py of these images."""
import json
import sys
import time
import types

import pytest

from test_compat import FakeSession, full_enigma, load_plugin, standby_stand_ins
from test_robustness import plugin  # noqa: F401  (fixture)
from test_user_first import selftest, up

WAKE, SOURCE, MENU, STANDBY, AUDIO = 0x04, 0x82, 0x8e, 0x36, 0x7d


def value(v):
	return types.SimpleNamespace(value=v)


class Repeat:
	def __init__(self):
		self.active = False

	def startLongTimer(self, seconds):
		self.active = True

	def stop(self):
		self.active = False

	def isActive(self):
		return self.active


class Image:
	"""An image of the OpenPLi branch: the HDMI-CEC driver, its settings, HdmiCec and the standby screen."""

	def __init__(self, monkeypatch, tmp_path, vix=False, enabled=True, deep="no", interval="0", loaded=False):
		sent = self.sent = []

		class Driver:
			@staticmethod
			def getInstance():
				return Driver()

			def sendMessage(self, address, cmd, data, length):
				sent.append(cmd)

		self.driver = Driver
		self.send = Driver.sendMessage
		self.plugin = load_plugin(monkeypatch, dict(full_enigma(), eHdmiCEC=Driver))
		self.standby, self.notifications, self.calls = standby_stand_ins(monkeypatch, self.plugin, tmp_path)
		del self.standby.TVinStandby
		cec = types.SimpleNamespace(enabled=value(enabled), control_tv_wakeup=value(True), report_active_source=value(True),
			control_receiver_wakeup=value(False), repeat_wakeup_timer=value("3"), handle_deepstandby_events=value(deep))
		monkeypatch.setattr(self.plugin, "config", types.SimpleNamespace(hdmicec=cec))
		module = types.ModuleType("Components.HdmiCec")
		image = self

		class HdmiCec:
			instance = None

			def __init__(self):
				HdmiCec.instance = self
				self.repeat, self.queue = Repeat(), []
				self.message(AUDIO)
				if enabled:
					self.message(MENU)
					if vix or deep == "yes":
						self.onLeaveStandby()

			def message(self, cmd):
				if interval != "0":
					self.queue.append((0, cmd, ""))
				else:
					Driver.getInstance().sendMessage(0, cmd, "", 0)

			def wake(self):
				if enabled:
					self.message(WAKE)
					self.message(SOURCE)

			def onLeaveStandby(self):
				self.wake()
				self.repeat.startLongTimer(3)

			def onEnterStandby(self):
				image.standby.inStandby.onClose.append(self.onLeaveStandby)
				self.repeat.stop()
				self.standbyMessages()

			def standbyMessages(self):
				if enabled:
					self.message(STANDBY)

		if vix:
			HdmiCec.sendWakeupMessages = HdmiCec.wake
		module.HdmiCec = HdmiCec
		self.module = module

		class Standby:
			def __init__(self, session):
				self.onClose = []

			def first_exec(self):
				image.standby.inStandby = self
				if HdmiCec.instance is not None:
					HdmiCec.instance.onEnterStandby()

			def close(self):
				image.standby.inStandby = None
				for f in self.onClose:
					f()
		self.standby.Standby = Standby
		monkeypatch.delitem(sys.modules, "Components.HdmiCec")
		if loaded:
			self.load()
		else:  # imported by the plugin: the module makes the object itself
			real = __import__

			def imported(name, *a, **k):
				if name == "Components.HdmiCec" and name not in sys.modules:
					self.load()
				return real(name, *a, **k)
			monkeypatch.setitem(self.plugin.__dict__, "__import__", imported)
		self.monkeypatch = monkeypatch

	def load(self):
		sys.modules["Components.HdmiCec"] = self.module
		self.module.HdmiCec()

	def restart(self, tmp_path):
		(tmp_path / "restart-to-standby").write_text("1")
		self.plugin.autostart(reason=0)
		session = FakeSession(self.calls)
		self.plugin.return_to_standby(session)
		screen = self.notifications.queue[0](session)
		screen.first_exec()
		return screen


@pytest.fixture(autouse=True)
def no_cec_module_left():
	yield
	sys.modules.pop("Components.HdmiCec", None)


@pytest.mark.parametrize("deep", ["no", "yes"])
@pytest.mark.parametrize("interval", ["0", "250"])
def test_openpli_sends_nothing_to_the_tv(monkeypatch, tmp_path, deep, interval):
	image = Image(monkeypatch, tmp_path, deep=deep, interval=interval)
	screen = image.restart(tmp_path)
	cec = image.module.HdmiCec.instance
	out = image.sent + [m[1] for m in cec.queue]
	assert not {WAKE, SOURCE, STANDBY} & set(out)
	assert AUDIO in out and MENU in out  # the volume keys of an amplifier still work
	assert not cec.repeat.isActive() and image.driver.sendMessage is image.send
	assert not (tmp_path / "powerup_without_waking_tv.txt").exists()
	screen.close()  # switched on by the user: the TV comes on, and the next standby switches it off
	out = image.sent + [m[1] for m in cec.queue]
	assert WAKE in out and STANDBY not in out
	image.standby.Standby(None).first_exec()
	assert (image.sent + [m[1] for m in cec.queue])[-1] == STANDBY


def test_openpli_with_its_hdmicec_plugin_read_first(monkeypatch, tmp_path):
	"""Without "handle deep standby events" (the default) nothing was sent; with it the TV is on already: the standby
	message goes out, so that it does not stay on."""
	image = Image(monkeypatch, tmp_path, loaded=True)
	image.restart(tmp_path)
	assert not {WAKE, STANDBY} & set(image.sent)


@pytest.mark.parametrize("vix,deep", [(True, "no"), (False, "yes")])
def test_a_tv_that_the_image_woke_before_the_plugin_is_switched_off_again(monkeypatch, tmp_path, vix, deep):
	image = Image(monkeypatch, tmp_path, vix=vix, deep=deep, loaded=True)
	image.restart(tmp_path)
	assert image.sent.count(WAKE) == 1 and image.sent[-1] == STANDBY


def test_hdmi_cec_off(monkeypatch, tmp_path):
	image = Image(monkeypatch, tmp_path, enabled=False)
	image.restart(tmp_path)
	assert image.sent == [AUDIO]


def test_openatv_wakes_the_tv_at_the_first_switch_on(monkeypatch, tmp_path):
	"""Without a wake-up at the start nobody read the power-up file, and it stopped the first real one."""
	plugin = load_plugin(monkeypatch, full_enigma())
	_standby, notifications, calls = standby_stand_ins(monkeypatch, plugin, tmp_path)
	(tmp_path / "restart-to-standby").write_text("1")
	plugin.autostart(reason=0)
	plugin.return_to_standby(FakeSession(calls))
	file = tmp_path / "powerup_without_waking_tv.txt"
	assert file.read_text() == "True"
	notifications.queue[0](FakeSession(calls))
	assert file.read_text() == "False"
	file.unlink()
	plugin.wake_tv_again()
	assert not file.exists()


# --- what the restart waits for -----------------------------------------------------------------------------------------

def test_the_power_timers_of_openvix_count(plugin):
	soon = time.time() + 300
	timer = types.SimpleNamespace(getNextRecordingTime=lambda: -1, getNextZapTime=lambda: -1)
	power = types.SimpleNamespace(getNextPowerManagerTime=lambda: soon)
	assert soon in plugin.timer_begins(types.SimpleNamespace(nav=types.SimpleNamespace(RecordTimer=timer, PowerTimer=power)))
	assert soon in plugin.timer_begins(types.SimpleNamespace(nav=types.SimpleNamespace(RecordTimer=timer, Scheduler=power)))
	assert plugin.timer_begins(types.SimpleNamespace(nav=types.SimpleNamespace(RecordTimer=timer))) == [-1, -1]


def waiting(plugin, monkeypatch, **satellites):
	entry = dict({"ok": True, "active": False, "installed_time": time.time(), "time": time.time()}, **satellites)
	with open(plugin.STATE_FILE, "w") as f:
		json.dump({"satellites": entry}, f)
	monkeypatch.setattr(plugin.uploader, "enigma2_started", lambda *a: None)
	monkeypatch.setattr(plugin, "read_conf", lambda: (up.normalize({}), {}))
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	monkeypatch.setattr(plugin, "other_jobs", lambda: [])
	monkeypatch.setattr(plugin.scanlogic, "in_window", lambda *a: True)
	restarts = []
	monkeypatch.setattr(plugin, "restart_gui", lambda *a: restarts.append(a))
	return plugin.Scheduler(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[]))), restarts


@pytest.mark.parametrize("paused,restarted", [(object(), False), (None, True), (False, True)])
def test_no_restart_while_a_recording_is_paused(plugin, monkeypatch, paused, restarted):
	scheduler, restarts = waiting(plugin, monkeypatch)
	standby = types.SimpleNamespace(inStandby=types.SimpleNamespace(paused_service=paused))
	monkeypatch.setitem(sys.modules, "Screens.Standby", standby)
	monkeypatch.setattr(sys.modules["Screens"], "Standby", standby, raising=False)
	assert scheduler.activate_satellites(time.time()) is restarted and bool(restarts) is restarted


def test_a_later_failed_download_keeps_the_restart_waiting(plugin, monkeypatch):
	scheduler, restarts = waiting(plugin, monkeypatch, ok=False, message="could not reach the server")
	assert plugin.uploader.satellites_pending(plugin.STATE_FILE)
	assert any("not active yet" in str(t) for _s, _a, t in selftest.schedules(time.time(), {}, plugin.current_state(),
		plugin.layout.sat_settings({})))
	assert scheduler.activate_satellites(time.time()) is True and restarts
	# a download that failed before anything was installed waits for nothing
	with open(plugin.STATE_FILE, "w") as f:
		json.dump({"satellites": {"ok": False, "time": 1}}, f)
	assert not plugin.uploader.satellites_pending(plugin.STATE_FILE)
