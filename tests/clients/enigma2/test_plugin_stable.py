"""The plugin stable enough for a live TV: one definition per function, every enigma2 callback
behind a safety net, the state file under one lock, a full scan that backs up only what it puts back and cleans up,
enigma2 objects read on the main thread only, downloads without a token and spread per box, the settings page that
refuses foreign host names, a GUI restart through enigma2's own checks and a wrong clock explained."""
import ast
import os

from test_receiver import PLUGIN, RECEIVER, ROOT

PLUGIN_PY = os.path.join(PLUGIN, "plugin.py")


def module_functions(path):
	with open(path, encoding="utf-8") as f:
		tree = ast.parse(f.read())
	return [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]


# --- one definition per name ---------------------------------------------------------------------------------------

def test_every_top_level_function_of_the_plugin_is_defined_once():
	names = module_functions(PLUGIN_PY)
	twice = sorted({n for n in names if names.count(n) > 1})
	assert twice == [], "defined more than once (the second silently replaces the first): %s" % twice


# --- one writer for the state file, a lock, and one job at a time --------------------------------------------------

import json  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import types  # noqa: E402

import pytest  # noqa: E402

from test_receiver import load  # noqa: E402
from test_robustness import plugin  # noqa: E402,F401  (fixture)

up = load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))


def test_state_updates_from_two_threads_lose_nothing(tmp_path):
	path = str(tmp_path / "state.json")

	def work(prefix):
		for i in range(200):
			up.update_json(path, lambda st, k="%s%d" % (prefix, i), v=i: st.__setitem__(k, v))
	threads = [threading.Thread(target=work, args=(p,)) for p in ("a", "b")]
	for t in threads:
		t.start()
	for t in threads:
		t.join()
	state = up.load_json(path)
	assert len(state) == 400 and state["a199"] == 199 and state["b0"] == 0


def test_an_installation_keeps_what_another_writer_saved_meanwhile(tmp_path, monkeypatch):
	"""install_satellites read the state, then wrote it back whole: a scan result saved in between was lost (and with
	it the box could forget that a GUI restart is needed). Only its own entry is written now."""
	state_path = str(tmp_path / "state.json")
	data = open(os.path.join(os.path.dirname(__file__), "..", "..", "data", "oe-alliance-satellites.xml"), "rb").read()
	real = up.in_use_entry

	def meanwhile(state, existed):
		up.save_json(state_path, dict(up.load_json(state_path), scan={"ok": True, "message": "saved meanwhile"}))
		return real(state, existed)
	monkeypatch.setattr(up, "in_use_entry", meanwhile)
	monkeypatch.setattr(up, "validate_satellites", lambda d, **kw: {"sha": "x", "created": "", "satellites": 60, "transponders": 900, "positions": []})
	monkeypatch.setattr(up, "deviation", lambda info, ref: "")
	up.install_satellites(data, target=str(tmp_path / "satellites.xml"), workdir=str(tmp_path), state_path=state_path, image=str(tmp_path / "none"))
	state = up.load_json(state_path)
	assert state["scan"]["message"] == "saved meanwhile" and state["satellites"]["active"] is False


def test_only_one_writer_for_the_state_file():
	"""The plugin writes state.json only through uploader.update_json (lock, unique temporary file, fsync)."""
	with open(PLUGIN_PY, encoding="utf-8") as f:
		text = f.read()
	assert "save_state(" not in text and "scanlogic.save_state" not in text
	with open(os.path.join(PLUGIN, "scanlogic.py"), encoding="utf-8") as f:
		assert "def save_state" not in f.read()


def test_the_settings_and_token_files_use_a_unique_temporary_file(tmp_path):
	"""write_private wrote through the fixed name <file>.tmp: two writers (the sign-in thread, the web page, the TV)
	could cut each other's file, and a link on that name was followed."""
	target = tmp_path / "channellistsupdate.conf"
	other = tmp_path / "elsewhere"
	other.write_text("keep")
	os.symlink(str(other), str(target) + ".tmp")
	up.write_private(str(target), "[upload]\n")
	assert other.read_text() == "keep" and target.read_text() == "[upload]\n"
	assert oct(os.stat(target).st_mode & 0o777) == "0o600"
	assert sorted(p.name for p in tmp_path.iterdir()) == ["channellistsupdate.conf", "channellistsupdate.conf.tmp", "elsewhere"]


def test_the_scheduler_waits_for_a_manual_job(plugin, monkeypatch):
	"""A scan started on the TV, the box put in standby, the scheduled time passed: the scheduler started a second
	job (two full scans: the second restored the channel list while the first still scanned)."""
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, {"plugin": {"contribute": "yes"}, "scan": {"schedule": "daily", "time": "00:00", "source": "lamedb"}}))
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	monkeypatch.setattr(plugin.Scheduler, "activate_satellites", lambda self, now: False)
	monkeypatch.setattr(plugin.Scheduler, "satellites_due", lambda self, now, sections, state: False)
	started = []
	monkeypatch.setattr(plugin, "upload", lambda *a, **k: started.append(a))
	s = plugin.Scheduler(types.SimpleNamespace())
	plugin.active_job.start("manual scan")
	try:
		s.run_due(time.time())
		assert started == [] and not s.busy
	finally:
		plugin.active_job.end()
	s.run_due(time.time())
	assert len(started) == 1


def test_the_scheduler_sends_the_channel_list_only_when_sending_after_the_scan_is_on(plugin, monkeypatch):
	"""With the source "No scan: the box's channel list" the scheduler uploaded /etc/enigma2/lamedb5 without
	looking at "Send right after the scan"."""
	conf = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "daily", "time": "00:00", "source": "lamedb", "upload": "no"}}
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, conf))
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	monkeypatch.setattr(plugin, "in_standby", lambda: True)
	monkeypatch.setattr(plugin.Scheduler, "activate_satellites", lambda self, now: False)
	monkeypatch.setattr(plugin.Scheduler, "satellites_due", lambda self, now, sections, state: False)
	started, logged, state = [], [], {}
	monkeypatch.setattr(plugin.uploader, "update_json", lambda path, fn: fn(state))
	monkeypatch.setattr(plugin, "upload", lambda *a, **k: started.append(a))
	monkeypatch.setattr(plugin, "log", logged.append)
	s = plugin.Scheduler(types.SimpleNamespace())
	s.run_due(time.time())
	assert started == [] and not s.busy
	assert state.get("scheduled") and any("Send right after the scan" in line for line in logged)
	state.clear()
	conf["scan"]["upload"] = "yes"
	s.run_due(time.time())
	assert len(started) == 1


@pytest.mark.parametrize("source", ["lamedb", "scan"])
def test_the_end_of_a_scheduled_job_raises_nothing_and_leaves_satellites_xml_to_its_own_schedule(plugin, monkeypatch, source):
	"""Scheduler.finished() still read the removed [scan] setting "update satellites.xml after the scheduled job":
	every scheduled job ended with "after the scheduled job: KeyError: 'satellites'" in the log. The update of
	satellites.xml has its own schedule ([satellites], satellites_due); the end of a scan job does not start it."""
	conf = {"plugin": {"contribute": "yes"}, "scan": {"schedule": "daily", "time": "00:00", "source": source, "upload": "yes"},
		"satellites": {"schedule": "daily", "time": "00:00"}}
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, conf))
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	monkeypatch.setattr(plugin, "in_standby", lambda: True)
	monkeypatch.setattr(plugin, "expected_duration", lambda settings: 60)
	monkeypatch.setattr(plugin, "upload_settings", lambda s: {})
	monkeypatch.setattr(plugin.uploader, "settings_problem", lambda s: "")
	monkeypatch.setattr(plugin.Scheduler, "activate_satellites", lambda self, now: False)
	monkeypatch.setattr(plugin.Scheduler, "satellites_due", lambda self, now, sections, state: False)
	state, logged, updates = {}, [], []
	monkeypatch.setattr(plugin.uploader, "update_json", lambda path, fn: fn(state))
	monkeypatch.setattr(plugin, "log", logged.append)
	monkeypatch.setattr(plugin, "upload", lambda path, done: done(True, "sent"))
	monkeypatch.setattr(plugin, "scan", lambda session, done: done(True, "scanned"))
	monkeypatch.setattr(plugin, "update_satellites", lambda *a, **k: updates.append(a))
	s = plugin.Scheduler(types.SimpleNamespace())
	s.run_due(time.time())
	assert any(line == "scheduled job done: sent" for line in logged), logged
	assert not [line for line in logged if "after the scheduled job" in line or "Error" in line], logged
	assert updates == [] and not s.busy and s.job is None


def test_a_manual_scan_waits_for_another_manual_job(plugin):
	assert plugin.active_job.start("tune test")
	assert plugin.active_job.start("scan") is False and plugin.active_job.name == "tune test"
	plugin.active_job.end()
	assert plugin.active_job.name is None


def test_tv_save_does_not_overwrite_phone_save(plugin, monkeypatch, tmp_path):
	"""The TV screen kept its own copy: Save over settings that the phone page saved meanwhile threw them away."""
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nname = before\n")
	settings = types.SimpleNamespace(stamp=plugin.conf_stamp())
	time.sleep(0.01)
	conf.write_text("[upload]\nname = from-the-phone\n")
	os.utime(conf, None)
	assert plugin.changed_elsewhere(settings.stamp)
	assert not plugin.changed_elsewhere(plugin.conf_stamp())
	s, sections = plugin.uploader.normalize({"name": "from-the-tv"}), {}
	screen = types.SimpleNamespace(stamp=settings.stamp, collect=lambda: (s, sections), elements=lambda: [], loaded={}, sections={})
	with pytest.raises(plugin.SettingsChanged):
		plugin.Settings.save(screen)
	assert "from-the-phone" in conf.read_text()  # not overwritten without asking
	plugin.Settings.save(screen, force=True)  # Yes on the question
	assert "from-the-tv" in conf.read_text() and screen.stamp == plugin.conf_stamp()


# --- an exception in an enigma2 callback never reaches enigma2 -----------------------------------------------------

# Methods of enigma2 itself that may be handed over as they are.
ENIGMA2_OWN = {"close", "pageUp", "pageDown", "revoke"}


def callback_names(path=PLUGIN_PY):
	"""Every callable the plugin hands to enigma2: eTimer callbacks, ActionMap handlers, notifiers, onClose /
	onLayoutFinish / onFirstExecBegin hooks, openWithCallback answers, the plugin entries and the record and standby
	hooks. -> [(line, description, node)]"""
	with open(path, encoding="utf-8") as f:
		tree = ast.parse(f.read())
	out = []
	hooks = ("callback", "onClose", "onLayoutFinish", "onFirstExecBegin", "record_event", "onSelectionChanged")
	# open_screen hands its callback on as it got it: the callers' callbacks are checked instead
	helper = {id(n) for d in tree.body if isinstance(d, ast.FunctionDef) and d.name == "open_screen" for n in ast.walk(d)}

	def inside(node):
		return id(node) in helper
	for node in ast.walk(tree):
		if not isinstance(node, ast.Call):
			continue
		f = node.func
		if isinstance(f, ast.Attribute) and f.attr == "append" and isinstance(f.value, ast.Attribute) and f.value.attr in hooks and node.args:
			out.append((node.lineno, f.value.attr, node.args[0]))
		elif isinstance(f, ast.Attribute) and f.attr == "addNotifier" and node.args:
			out.append((node.lineno, "addNotifier", node.args[0]))
		elif isinstance(f, ast.Attribute) and f.attr == "openWithCallback" and node.args and not inside(node):
			out.append((node.lineno, "openWithCallback", node.args[0]))
		elif isinstance(f, ast.Name) and f.id == "open_screen" and len(node.args) > 1:
			if not (isinstance(node.args[1], ast.Constant) and node.args[1].value is None):
				out.append((node.lineno, "open_screen", node.args[1]))
		elif isinstance(f, ast.Name) and f.id == "ActionMap" and len(node.args) > 1 and isinstance(node.args[1], ast.Dict):
			out += [(node.lineno, "ActionMap", v) for v in node.args[1].values]
		elif isinstance(f, ast.Name) and f.id == "PluginDescriptor":
			out += [(node.lineno, "PluginDescriptor", k.value) for k in node.keywords if k.arg == "fnc"]
		out += [(node.lineno, "on_change", k.value) for k in node.keywords if k.arg == "on_change"]
	return tree, out


def is_guarded(function):
	decorators = [d.func if isinstance(d, ast.Call) else d for d in function.decorator_list]
	return any(isinstance(d, ast.Name) and d.id == "guarded" for d in decorators)


def guarded_names(tree):
	"""Names of the functions and methods with the decorator @guarded (or @guarded(...))."""
	out = set()
	for node in ast.walk(tree):
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
			for d in node.decorator_list:
				d = d.func if isinstance(d, ast.Call) else d
				if isinstance(d, ast.Name) and d.id == "guarded":
					out.add(node.name)
	return out


def test_every_callback_handed_to_enigma2_is_guarded():
	tree, callbacks = callback_names()
	assert len(callbacks) > 30
	guarded = guarded_names(tree)
	missing = []
	for line, kind, node in callbacks:
		if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "guarded":
			continue  # guarded(lambda: ...)
		name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else None
		if name in ENIGMA2_OWN or (name is not None and name in guarded):
			continue
		missing.append("line %d (%s): %s" % (line, kind, ast.unparse(node)[:60]))
	assert missing == [], "not behind @guarded:\n" + "\n".join(missing)


def test_every_key_method_of_enigma2_that_a_screen_replaces_is_guarded():
	"""ConfigListScreen calls keySelect, keyOK, keyText ... of the screen itself, not through an ActionMap of the plugin."""
	with open(PLUGIN_PY, encoding="utf-8") as f:
		tree = ast.parse(f.read())
	seen, missing = 0, []
	for screen in (n for n in tree.body if isinstance(n, ast.ClassDef) and n.name.endswith("Screen")):
		for f in (n for n in screen.body if isinstance(n, ast.FunctionDef)):
			if f.name.startswith("key") or f.name in ("KeyText", "closeRecursive"):
				seen += 1
				if not is_guarded(f):
					missing.append("%s.%s" % (screen.name, f.name))
	assert seen > 5 and missing == []


def test_an_error_while_a_value_changes_or_ok_is_pressed_does_not_reach_enigma2(plugin, capsys):
	"""LEFT/RIGHT and OK on a line of a settings screen: a full /tmp when OK opens "Set up from your phone", a file that
	can not be read when a value changes."""
	def full(*args):
		raise OSError(28, "No space left on device")
	line = ("label", object())

	class Lines(types.SimpleNamespace):
		def __getitem__(self, name):
			return types.SimpleNamespace(getCurrent=lambda: line)
	screen = Lines(build=full, open_current=full, current_key=full,
		actions={id(line[1]): "phone"}, opens={}, phone_setup=full, satellites_now=full, restore=full, all_lists_now=full, session=None)
	screen.keySelect = lambda: plugin.SubScreen.keySelect(screen)
	for method in (plugin.SubScreen.entry_changed, plugin.SubScreen.keySelect, plugin.SubScreen.keyOK, plugin.SubScreen.keyText,
			plugin.MainScreen.keySelect):
		assert method(screen) is None
		assert "No space left on device" in capsys.readouterr().out


def test_guarded_logs_and_never_raises(plugin, capsys):
	@plugin.guarded
	def broken():
		raise KeyError("missing setting")
	assert broken() is None
	out = capsys.readouterr().out
	assert "broken" in out and "KeyError" in out and "missing setting" in out


class StackSession:
	"""The dialog stack of enigma2's Session as OpenATV has it (lib/python/StartEnigma.py: open, pushCurrent,
	popCurrent, execBegin/execEnd): open ends the exec of the current screen before the new one is built; only with
	config.crash.bsodpython on (bsod) does open put the previous screen back itself when building raises."""

	def __init__(self, bsod=False):
		self.previous = object()
		self.current_dialog, self.dialog_stack, self.in_exec, self.bsod = self.previous, [], True, bsod

	def execBegin(self):
		assert not self.in_exec, "Already in exec!"
		self.in_exec = True

	def pushCurrent(self):
		if self.current_dialog is not None:
			self.dialog_stack.append(self.current_dialog)
			self.in_exec = False

	def popCurrent(self):
		if self.dialog_stack:
			self.current_dialog = self.dialog_stack.pop()
			self.execBegin()
		else:
			self.current_dialog = None

	def open(self, screen, *args, **kwargs):
		if self.dialog_stack and not self.in_exec:
			raise RuntimeError("Modal open are allowed only from a screen which is modal!")
		self.pushCurrent()
		try:
			dialog = screen(self, *args, **kwargs)
		except Exception:
			if self.bsod:
				self.popCurrent()
			raise
		self.current_dialog = dialog
		dialog.callback = None
		self.execBegin()
		return dialog

	def openWithCallback(self, callback, screen, *args, **kwargs):
		dialog = self.open(screen, *args, **kwargs)
		dialog.callback = callback
		return dialog

	def close_current(self):
		"""The open screen closes (OK on the message): the one below it is in front again."""
		self.in_exec = False
		self.popCurrent()


@pytest.mark.parametrize("bsod", [False, True], ids=["default", "bsodpython"])
def test_a_screen_that_fails_to_open_gives_the_keys_back(plugin, monkeypatch, bsod):
	"""Session.open ends the exec of the current screen before it builds the new one. When the constructor (or
	its skin) raised, @guarded swallowed the error and no screen had the keys any more, the power key included. The
	previous screen is put back (unless enigma2 did that itself), an error message is shown, and after it the
	previous screen handles the keys again."""
	monkeypatch.setattr(plugin.MessageBox, "TYPE_ERROR", 3, raising=False)
	monkeypatch.setattr(plugin, "box_clock", lambda: None)

	class Broken:
		def __init__(self, session, *args):
			raise KeyError("skin element missing")
	monkeypatch.setattr(plugin, "MainScreen", Broken)
	session = StackSession(bsod)
	plugin.main(session)
	assert session.in_exec and isinstance(session.current_dialog, plugin.MessageBox)
	assert session.dialog_stack == [session.previous]
	session.close_current()
	assert session.in_exec and session.current_dialog is session.previous and session.dialog_stack == []


def test_a_message_that_fails_to_open_is_not_tried_again(plugin, monkeypatch):
	class Broken:
		def __init__(self, session, *args):
			raise KeyError("skin element missing")
	monkeypatch.setattr(plugin, "MessageBox", Broken)
	session = StackSession()
	with pytest.raises(KeyError):  # the caller (under @guarded) stops as before
		plugin.open_screen(session, None, Broken, "text")
	assert session.in_exec and session.current_dialog is session.previous and session.dialog_stack == []


def test_an_open_refused_while_a_screen_closes_changes_nothing(plugin):
	"""enigma2 refuses an open outside a modal screen (for example from an onClose hook) before it takes anything away:
	the helper must not put a screen back then, or enigma2's own close would find the wrong one."""
	session = StackSession()
	session.dialog_stack, session.in_exec = [session.previous], False  # a screen is closing
	closing = session.current_dialog = object()
	with pytest.raises(RuntimeError, match="Modal open"):
		plugin.open_screen(session, None, plugin.MainScreen)
	assert session.current_dialog is closing and session.dialog_stack == [session.previous] and not session.in_exec


def test_the_plugin_opens_every_screen_through_open_screen():
	"""No session.open or openWithCallback outside the helper."""
	with open(PLUGIN_PY, encoding="utf-8") as f:
		tree = ast.parse(f.read())
	helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "open_screen")
	inside = {id(n) for n in ast.walk(helper)}
	direct = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in ("open", "openWithCallback")
		and isinstance(n.value, (ast.Name, ast.Attribute)) and (getattr(n.value, "id", None) or getattr(n.value, "attr", None)) == "session"
		and id(n) not in inside]
	assert direct == []


def test_sessionstart_never_raises(plugin, monkeypatch):
	"""A failing part of the start (an API difference of an image, a strange value in the settings) is logged; the rest
	of the start still runs, and the GUI does not crash at every start."""
	registered = []
	monkeypatch.setattr(plugin, "Scheduler", lambda session: (_ for _ in ()).throw(AttributeError("no standbyCounter")))
	monkeypatch.setattr(plugin, "register_web", lambda: registered.append(True) or True)
	monkeypatch.setattr(plugin, "watch_whats_new", lambda session: 1 / 0)
	monkeypatch.setattr(plugin, "scheduler", None)
	plugin.sessionstart(0, session=types.SimpleNamespace(nav=types.SimpleNamespace()))
	assert registered == [True] and plugin.web_registered is True


def test_save_on_full_flash_shows_message(plugin, monkeypatch):
	import errno
	monkeypatch.setattr(plugin.MessageBox, "TYPE_ERROR", 3, raising=False)
	monkeypatch.setattr(plugin.MessageBox, "TYPE_YESNO", 0, raising=False)
	shown, closed = [], []

	def full(force=False):
		raise OSError(errno.ENOSPC, "No space left on device")
	screen = types.SimpleNamespace(settings=types.SimpleNamespace(save=full), close=lambda: closed.append(True),
		session=types.SimpleNamespace(open=lambda *a, **k: shown.append(a), openWithCallback=lambda *a, **k: shown.append(a)))
	plugin.SubScreen.keySave(screen)
	assert closed == [] and len(shown) == 1
	text = shown[0][1]
	assert text == "Not saved: no space left on the flash of the receiver"


def test_poll_exception_ends_job_and_restores(plugin, monkeypatch):
	"""An exception in the poll of a full scan ends it at once: the tuner is freed and the channel list restored now,
	not at the next start."""
	import sys as _sys
	restored, calls = [], []
	monkeypatch.setattr(plugin, "restore_channel_list", lambda: restored.append(True) or (True, [], []))
	monkeypatch.setattr(_sys.modules["Screens"], "Standby", types.SimpleNamespace(inStandby=None), raising=False)
	job = plugin.FullScanJob(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[])), [192], {}, lambda ok, m: calls.append((ok, m)))

	class BrokenScan:
		def isDone(self):
			raise RuntimeError("frontend gone")
	job.scan, job.pos = BrokenScan(), 192
	job.poll()
	assert restored == [True] and len(calls) == 1 and calls[0][0] is False and "frontend gone" in calls[0][1]
	calls.clear()
	check = plugin.ScanJob(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[])), [192], {}, lambda ok, m: calls.append((ok, m)))
	check.frontend = types.SimpleNamespace(getFrontendStatus=lambda status: 1 / 0)
	check.poll()
	assert len(calls) == 1 and calls[0][0] is False and "ZeroDivisionError" in calls[0][1]


def test_the_phone_page_on_a_full_flash_gives_an_error_not_a_crash(tmp_path, monkeypatch):
	import errno
	wc = load("webconfig", os.path.join(PLUGIN, "webconfig.py"))
	web = wc.WebConfig(str(tmp_path / "channellistsupdate.conf"), wc.Keys())
	monkeypatch.setattr(wc, "save_settings", lambda *a: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
	page = web.handle("GET", {}, {"host": "192.0.2.5"})
	cookie = dict(page[1])["Set-Cookie"].split(";")[0]
	csrf = page[2].decode().split('name="csrf" value="')[1].split('"')[0]
	status, _headers, body = web.handle("POST", {"csrf": [csrf], "name": ["box"]}, {"host": "192.0.2.5", "origin": "http://192.0.2.5", "cookie": cookie})
	assert status == 500 and "no space left on the flash" in body.decode()


def test_a_scan_that_fails_to_start_still_ends(plugin, monkeypatch):
	calls = []
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [(192, "Astra")])
	monkeypatch.setattr(plugin.ScanJob, "start", lambda self: 1 / 0)
	monkeypatch.setattr(__import__("sys").modules["Screens"], "Standby", types.SimpleNamespace(inStandby=None), raising=False)
	plugin.scan(types.SimpleNamespace(nav=types.SimpleNamespace(record_event=[])), lambda ok, m: calls.append((ok, m)),
		sections={"scan": {"source": "scan"}})
	assert calls and calls[0][0] is False and "ZeroDivisionError" in calls[0][1]
	assert plugin.active_job.name is None


# --- the full scan backs up only what it puts back, checks the space, and cleans up --------------------------------

sl = load("scanlogic", os.path.join(PLUGIN, "scanlogic.py"))


def channel_etc(tmp_path, bouquets=40):
	etc = tmp_path / "etc"
	etc.mkdir()
	files = {"lamedb": "eDVB services /4/\n", "lamedb5": "eDVB services /5/\n", "lcndb": "#VERSION 2\n",
		"bouquets.tv": "#NAME tv\n", "bouquets.radio": "#NAME radio\n"}
	files.update({"userbouquet.b%02d.tv" % i: "#NAME b%d\n" % i + "#SERVICE 1:0:1:%x:1:1:C00000:0:0:0:\n" % i * 50 for i in range(bouquets)})
	for name, text in files.items():
		(etc / name).write_text(text)
	return etc, str(tmp_path / "restore")


def test_backup_copies_only_scan_files(tmp_path):
	"""The backup copied every userbouquet (7.6 MB in 499 files on a test box), while only lamedb, lamedb5, lcndb, the
	bouquet lists and LastScanned bouquets are ever put back; of the other bouquets the md5 is enough."""
	etc, rd = channel_etc(tmp_path)
	(etc / "userbouquet.LastScanned.tv").write_text("#NAME Last Scanned\n#SERVICE mine\n")
	names = sl.backup_channel_files(str(etc), rd)
	assert "userbouquet.b07.tv" in names  # still checked (md5) ...
	copied = sorted(n for n in os.listdir(rd) if n not in (sl.MARKER, sl.MD5_LIST))
	assert copied == ["bouquets.radio", "bouquets.tv", "lamedb", "lamedb5", "lcndb", "userbouquet.LastScanned.tv"]
	sums = json.load(open(os.path.join(rd, sl.MD5_LIST)))
	assert "userbouquet.b07.tv" in sums["files"] and "userbouquet.b07.tv" not in sums["copied"]
	# a bouquet changed by someone else during the scan is kept and reported, as before
	(etc / "lamedb").write_text("scanned\n")
	(etc / "userbouquet.b07.tv").write_text("#NAME b7 edited\n")
	ok, problems, notes = sl.restore_channel_files(str(etc), rd)
	assert ok and problems == [] and (etc / "lamedb").read_text() == "eDVB services /4/\n"
	assert notes == ["userbouquet.b07.tv was changed after the backup (not by the scan): kept"]


def test_backup_removed_after_restore(tmp_path):
	etc, rd = channel_etc(tmp_path)
	sl.backup_channel_files(str(etc), rd)
	(etc / "lamedb5").write_text("eDVB services /5/\nt:scanned\n")
	ok, problems, _notes = sl.restore_channel_files(str(etc), rd)
	assert ok and (not os.path.exists(rd) or os.listdir(rd) == [])


def test_a_backup_left_over_without_a_marker_is_cleaned_up(tmp_path):
	"""A backup without a marker is of a restore that worked: removed when no restore is pending."""
	rd = tmp_path / "restore"
	rd.mkdir()
	(rd / "lamedb").write_text("old")
	(rd / "userbouquet.x.tv").write_text("old")
	assert sl.clean_backup(str(rd)) == 2 and not rd.exists()
	rd.mkdir()
	(rd / sl.MARKER).write_text("1")
	(rd / "lamedb").write_text("needed")
	assert sl.clean_backup(str(rd)) == 0 and (rd / "lamedb").exists()  # a pending restore is never touched


def test_full_scan_refuses_without_space(tmp_path):
	etc, rd = channel_etc(tmp_path)
	need = sl.backup_space(str(etc))
	assert need > 2 * os.path.getsize(etc / "lamedb5")
	with pytest.raises(RuntimeError, match="not enough free space"):
		sl.backup_channel_files(str(etc), rd, free=lambda path: need - 1)
	assert not sl.restore_pending(rd) and (not os.path.exists(rd) or os.listdir(rd) == [])  # nothing changed
	assert sl.backup_channel_files(str(etc), rd, free=lambda path: need)
	pl = load("layout", os.path.join(PLUGIN, "layout.py"))  # the status line on the TV names the reason (seen on a box)
	assert pl.failure_reason("no backup of the channel list, full scan not started: not enough free space on the flash "
		"for the backup of the channel list (0 KB free, 2561 KB needed)") == "no space left on the flash of the receiver"


def test_the_marker_and_md5_list_are_synced(tmp_path, monkeypatch):
	etc, rd = channel_etc(tmp_path, bouquets=1)
	synced = []
	real = os.fsync
	monkeypatch.setattr(sl.os, "fsync", lambda fd: synced.append(fd) or real(fd))
	sl.backup_channel_files(str(etc), rd)
	assert len(synced) >= 5 + 2 + 1  # 5 copies, md5 list, marker, folder


def test_manual_full_scan_waits_for_timer(plugin, monkeypatch):
	"""The scheduled scan checks the timers within its expected duration; a scan started on the TV only checked for a
	running recording, so a timer starting during a full scan found its channel missing."""
	soon = time.time() + 600
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [soon])
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin.nimmanager, "getTransponders", lambda pos: [0] * 40, raising=False)
	monkeypatch.setattr(plugin, "configured_satellites", lambda: [(192, "Astra")])
	reason = plugin.manual_scan_problem(types.SimpleNamespace(), plugin.scanlogic.scan_settings({"source": "full", "positions": "192"}))
	assert reason.startswith("a timer starts at ") and time.strftime("%H:%M", time.localtime(soon)) in reason
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [soon + 6 * 3600])
	assert plugin.manual_scan_problem(types.SimpleNamespace(), plugin.scanlogic.scan_settings({"source": "full"})) == ""


def test_removing_the_package_restores_a_pending_channel_list(tmp_path):
	"""A box whose plugin is removed after a crash during a full scan kept the scanned list: prerm restores it."""
	import subprocess
	import sys as _sys
	ipk = load("build_ipk", os.path.join(ROOT, "clients", "enigma2", "build_ipk.py"))
	assert "restore-pending" in ipk.PRERM and "scanlogic.py" in ipk.PRERM and "upgrade" in ipk.PRERM
	etc, rd = channel_etc(tmp_path, bouquets=2)
	sl.backup_channel_files(str(etc), rd)
	(etc / "lamedb").write_text("scanned\n")
	r = subprocess.run([_sys.executable, os.path.join(PLUGIN, "scanlogic.py"), "restore", "--etc", str(etc), "--restore-dir", rd],
		capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert (etc / "lamedb").read_text() == "eDVB services /4/\n" and not sl.restore_pending(rd)


# --- enigma2 objects only on the main thread -----------------------------------------------------------------------

def test_the_self_test_touches_enigma2_only_on_the_main_thread(plugin, monkeypatch, tmp_path):
	"""The self-test ran in a worker thread and read nimmanager and made SWIG objects there; enigma2 is not thread-safe.
	The enigma2 facts are collected on the main thread now and handed to the thread."""
	touched = []

	def main_only(what):
		if threading.current_thread() is not threading.main_thread():
			touched.append(what)
			raise RuntimeError("%s touched outside the main thread" % what)

	class Nim:
		nim_slots = []

		def __getattribute__(self, name):
			main_only("nimmanager." + name)
			return object.__getattribute__(self, name)

		def getRotorSatListForNim(self, slot):
			return []

	class FeParams:
		def __init__(self):
			main_only("eDVBFrontendParametersSatellite")
	monkeypatch.setattr(plugin, "nimmanager", Nim())
	monkeypatch.setattr(plugin, "eDVBFrontendParametersSatellite", FeParams)
	monkeypatch.setattr(plugin, "features", {})
	monkeypatch.setattr(plugin.selftest, "run", lambda s, sections, state, extra=(), **k: list(extra))
	monkeypatch.setattr(plugin, "read_conf", lambda: (plugin.uploader.normalize({}), {}))
	monkeypatch.setenv("CHANNELLISTSUPDATE_RUN", str(tmp_path / "run"))
	facts = plugin.selftest_facts()  # on the main thread, as the screen and the page do
	out = []
	t = threading.Thread(target=lambda: out.append(plugin.run_selftest(facts)))
	t.start()
	t.join()
	assert touched == [] and out and any(area == "image" for _st, area, _t in out[0][0])
	report = []
	t = threading.Thread(target=lambda: report.append(plugin.web_report(facts)))
	t.start()
	t.join()
	assert touched == [] and report and "title=Receiver+problem" in report[0][1]


def test_the_screen_and_the_page_collect_the_facts_first():
	with open(PLUGIN_PY, encoding="utf-8") as f:
		text = f.read()
	assert "threads.deferToThread(run_selftest, selftest_facts())" in text
	assert "facts=lambda: selftest_facts()" in text and "report=lambda facts=None: web_report(facts)" in text


# --- downloads without a token, the rate limit explained, another try the same night ---------------------------------

def answer(status, body=b"", headers=None):
	def transport(method, url, h, data, timeout, response_headers=None):
		if response_headers is not None:
			response_headers.update(headers or {})
		return status, body
	transport.gives_headers = True
	return transport


def test_rate_limit_message():
	"""A 403 of the rate limit was explained as "the token needs read access ... (a fine-grained token ...)": wrong,
	and of no use to someone without a token."""
	s = up.normalize({"token": ""})
	reset = str(int(time.time()) + 600)
	with pytest.raises(up.TemporaryError) as e:
		up.download_file(s, answer(403, b'{"message": "API rate limit exceeded"}', {"x-ratelimit-remaining": "0", "x-ratelimit-reset": reset}),
			"results", "satellites.xml", 1000)
	text = str(e.value)
	assert "rate limit" in text and "60 per hour" in text and "in about 10 minutes" in text and "token" not in text
	with pytest.raises(up.TemporaryError, match="rate limit.*in about 2 minutes"):
		up.download_file(s, answer(429, b"", {"retry-after": "90"}), "results", "satellites.xml", 1000)
	with pytest.raises(up.TemporaryError, match="server error"):
		up.download_file(s, answer(502), "results", "satellites.xml", 1000)
	with pytest.raises(up.TemporaryError, match="could not reach https://raw.githubusercontent.com"):
		up.download_file(s, lambda *a: (_ for _ in ()).throw(OSError("Network is unreachable")), "results", "satellites.xml", 1000)
	with pytest.raises(up.UploadError) as e:
		up.download_file(s, answer(403, b"{}"), "results", "satellites.xml", 1000)  # a real refusal: not temporary
	assert not isinstance(e.value, up.TemporaryError)
	pl = load("layout", os.path.join(PLUGIN, "layout.py"))
	assert "limit" in pl.failure_reason(text)


def test_failed_download_is_retried_same_week(plugin, monkeypatch):
	"""satellites_scheduled was set before the download: router off or GitHub down meant the next try a week later. A
	temporary failure is tried again after 15, 30 and 60 minutes (within the window); the time is kept only after a
	success or a real refusal."""
	now = time.time()
	sections = {"satellites": {"schedule": "daily", "time": time.strftime("%H:%M", time.localtime(now - 120)), "window": "0"}}
	monkeypatch.setattr(plugin, "read_conf", lambda: (plugin.uploader.normalize({}), sections))
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	runs = []
	result = {"temporary": True}

	def update(done, force=False, source=None):
		runs.append(1)
		r = dict(kind="satellites", ok=False, message="could not reach https://raw.githubusercontent.com: down", action="", **result)
		done(False, r["message"], False, None, [r])
	monkeypatch.setattr(plugin, "update_satellites", update)
	s = plugin.Scheduler(types.SimpleNamespace())
	state = lambda: plugin.uploader.load_json(plugin.STATE_FILE)
	assert s.satellites_due(now, sections, state()) is True and len(runs) == 1 and not s.busy
	assert state().get("satellites_scheduled", 0) == 0  # not done: due again ...
	assert s.satellites_due(now + 60, sections, state()) is False  # ... but not before the wait
	assert s.satellites_due(now + 15 * 60 + 1, sections, state()) is True and len(runs) == 2
	assert s.satellites_due(now + 46 * 60, sections, state()) is True and len(runs) == 3
	assert s.satellites_due(now + 105 * 60, sections, state()) is False and len(runs) == 3  # the third wait: 60 minutes
	assert s.satellites_due(now + 107 * 60, sections, state()) is True and len(runs) == 4  # The 60 minutes are used
	assert s.satellites_due(now + 300 * 60, sections, state()) is False and len(runs) == 4  # four tries per slot
	assert state()["satellites_scheduled"] > 0
	# a refusal (not temporary) is final at once
	monkeypatch.setattr(plugin.uploader, "save_json", plugin.uploader.save_json)
	plugin.uploader.save_json(plugin.STATE_FILE, {})
	result["temporary"] = False
	assert s.satellites_due(now, sections, state()) is True and state()["satellites_scheduled"] == int(now)


def test_a_temporary_failure_of_any_file_or_a_busy_lock_is_retried(plugin, monkeypatch):
	"""satellites.xml installed but cables.xml failed for a reason that may pass, or another run held the lock
	(Busy): the scheduled update is tried again; a refusal of a file is not."""
	now = time.time()
	sections = {"satellites": {"schedule": "daily", "time": time.strftime("%H:%M", time.localtime(now - 120)), "window": "0"}}
	monkeypatch.setattr(plugin, "read_conf", lambda: (plugin.uploader.normalize({}), sections))
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	real_update = plugin.update_satellites
	case = {}

	def update(done, force=False, source=None):
		sat = dict(kind="satellites", ok=True, message="unchanged", action="unchanged")
		cable = dict(kind="cables", ok=False, message="cables.xml: SHA256SUMS of the results could not be read", action="",
			temporary=case["temporary"])
		done(True, sat["message"], False, None, [sat, cable])
	monkeypatch.setattr(plugin, "update_satellites", update)
	s = plugin.Scheduler(types.SimpleNamespace())
	state = lambda: plugin.uploader.load_json(plugin.STATE_FILE)
	case["temporary"] = True
	assert s.satellites_due(now, sections, state()) is True
	assert state().get("satellites_scheduled", 0) == 0 and plugin.scanlogic.waits_for_retry(state(), now + 60, "satellites_scheduled")
	plugin.uploader.save_json(plugin.STATE_FILE, {})
	case["temporary"] = False
	assert s.satellites_due(now, sections, state()) is True and state()["satellites_scheduled"] == int(now)
	# Busy: the lock of another run, raised before any file is read
	results = []
	monkeypatch.setattr(plugin.uploader, "JobLock", lambda: (_ for _ in ()).throw(plugin.uploader.Busy("busy: another run")))
	monkeypatch.setattr(plugin.threads, "deferToThread", lambda f: Deferred(f), raising=False)
	real_update(lambda *a: results.append(a))
	assert results and results[0][0] is False and results[0][4][0]["temporary"] is True


class Deferred:
	"""A stand-in for twisted's Deferred that runs the work at once."""

	def __init__(self, f):
		try:
			self.value, self.error = f(), None
		except Exception as e:
			self.value, self.error = None, e

	def addCallback(self, cb):
		if self.error is None:
			try:
				cb(self.value)
			except Exception as e:
				self.error = e
		return self

	def addErrback(self, eb):
		if self.error is not None:
			e, self.error = self.error, None
			eb(types.SimpleNamespace(value=e))
		return self


# --- the settings page -----------------------------------------------------------------------------------------------

import test_receiver_web as tw  # noqa: E402
from test_receiver_web import box  # noqa: E402,F401  (fixture)


def web_request(web, method, host, args=None, origin=True, cookie=""):
	h = {"Host": host}
	if origin:
		h["Origin"] = "http://" + host
	if cookie:
		h["Cookie"] = cookie
	return web.handle(method, args or {}, h)


def test_foreign_host_is_refused(box):
	"""DNS rebinding: Host and Origin are both the attacker's name, so the same-origin check passed. Only an IP
	address or the name of the box itself is answered now, without the form."""
	web = box["web"]
	for method, args in (("GET", {}), ("POST", {"action": ["forget"], "csrf": ["x"]})):
		status, _h, data = web_request(web, method, "evil.example", args)
		assert status == 403 and b'name="csrf"' not in data and b"<form" not in data
	assert box["token"].exists()
	status, _h, data = web_request(web, "GET", "evil.example:80")
	assert status == 403 and b"IP address of the receiver" in data  # what does work


@pytest.mark.parametrize("host", ["10.20.30.2", "10.20.30.2:8080", "[fd00::5]", "[fd00::5]:80", "vusolo4k", "VUSOLO4K.local",
	"vusolo4k.lan", "vusolo4k.home", "vusolo4k.home.arpa", "vusolo4k.internal", "vusolo4k.fritz.box", "localhost", "127.0.0.1"])
def test_ip_and_own_hostname_are_accepted(box, host):
	box["web"].hostnames = lambda: ["vusolo4k"]
	status, _h, data = web_request(box["web"], "GET", host)
	assert status == 200 and b'name="csrf"' in data


def test_forget_waits_for_tv_without_auth(box):
	"""In mode "confirm" Forget the token removed the token file at once; now it waits for Yes on the TV."""
	b = tw.Browser(box["web"])
	status, _h, data = tw.body(b.post({"action": ["forget"]}, origin="http://" + tw.HOST))
	assert box["token"].exists() and "Waiting for confirmation on the TV" in data
	item = box["web"].pending.waiting()
	assert item and item["lines"] == ["Access token: will be removed"]
	assert box["web"].confirm(item["id"], True) and not box["token"].exists()


def test_switching_uploads_on_waits_for_tv_without_auth(box):
	"""Upload after the scan off -> on (with contributing on) made the box upload under the owner's account at once."""
	conf = box["conf"]
	conf.write_text(conf.read_text().replace("[scan]\n", "[scan]\nupload = no\n"))  # contributing is on in tw.CONF_TEXT
	b = tw.Browser(box["web"])
	form = tw.full_form(box, upload="yes", schedule="weekly")
	form.pop("key", None)
	status, _h, data = tw.body(b.post({k: (v if isinstance(v, list) else [v]) for k, v in form.items()}))
	_s, sections = wc_load(conf)
	assert sections["scan"]["upload"] == "no"
	item = box["web"].pending.waiting()
	assert item and "Send right after the scan: on" in item["lines"]
	assert box["web"].confirm(item["id"], True)
	assert wc_load(conf)[1]["scan"]["upload"] == "yes"


def wc_load(conf):
	return tw.wc.load_settings(str(conf))


def test_report_and_test_are_rate_limited(box):
	"""Every report or test downloads 2 MB and calls the API with the token; any device could repeat them."""
	b = tw.Browser(box["web"])
	clock = tw.Clock(5000.0)
	box["web"].clock = clock
	box["web"].report = lambda: ("text", "https://github.com/x")
	first = b.post({"action": ["report"]})
	assert isinstance(first, tw.wc.Work)
	first.fn()  # the thread ran
	second = tw.body(b.post({"action": ["report"]}))
	assert second[0] == 429 and "Wait a minute" in second[2]
	clock.t += 61
	third = b.post({"action": ["report"]})
	assert isinstance(third, tw.wc.Work)
	third.fn()
	running = box["web"].expensive_start("test")
	assert running is True and box["web"].expensive_start("report") is False  # one at a time
	box["web"].expensive_end()


def test_the_page_and_the_docs_tell_the_truth():
	""""Yes on the TV" is no protection against a hacked device while OpenWebif has no password (that device can press
	Yes through OpenWebif's remote control); the README promised it was."""
	guide = open(os.path.join(ROOT, "docs", "users", "settings-page.md"), encoding="utf-8").read()
	assert "mistakes, not attacks" in " ".join(guide.split())
	assert "without an openwebif password" in " ".join(guide.split()).lower()
	wcm = tw.wc
	assert "mistakes, not attacks" in wcm.CONFIRM_TRUTH


def test_selftest_warns_token_without_openwebif_auth(plugin, monkeypatch):
	monkeypatch.setattr(plugin, "read_conf", lambda: (plugin.uploader.normalize({"token": "ghp_x"}), {}))
	monkeypatch.setattr(plugin, "feature_results", lambda: [])
	monkeypatch.setattr(plugin, "tuner_results", lambda: [])
	monkeypatch.setattr(plugin, "openwebif_config", lambda: types.SimpleNamespace(auth=types.SimpleNamespace(value=False)))
	lines = [l for l in plugin.selftest_facts() if l[1] == "security"]
	assert lines and lines[0][0] == plugin.selftest.WARN and "OpenWebif has no password" in lines[0][2]
	monkeypatch.setattr(plugin, "openwebif_config", lambda: types.SimpleNamespace(auth=types.SimpleNamespace(value=True)))
	assert [l for l in plugin.selftest_facts() if l[1] == "security"][0][0] == plugin.selftest.OK
	monkeypatch.setattr(plugin, "read_conf", lambda: (plugin.uploader.normalize({"token": ""}), {}))
	assert not [l for l in plugin.selftest_facts() if l[1] == "security" and l[0] == plugin.selftest.WARN]


# --- the key of the QR code works once and leaves the URL ------------------------------------------------------------

def test_key_is_single_use_on_first_get(box):
	"""The key stayed valid (from any browser) until a Save, and it is in the debug log of enigma2. Now the first GET
	binds it to the session of that browser; the same key from another browser gives mode "confirm"."""
	key = box["keys"].issue()
	phone = tw.Browser(box["web"], follow=False)
	first = phone.request("GET", {"key": [key]})
	assert first[0] == 303
	page = tw.body(phone.request("GET", {}))[2]
	assert "changes are applied at once (the QR code screen is open on the TV)" in page
	other = tw.Browser(box["web"], follow=False)
	text = tw.body(other.request("GET", {"key": [key]}))[2]
	assert "Mode: confirm on the TV" in text and 'name="key"' not in text
	box["keys"].revoke()  # the QR screen on the TV closes
	assert "Mode: confirm on the TV" in tw.body(phone.request("GET", {}))[2]


def test_redirect_drops_key_from_url(box):
	key = box["keys"].issue()
	status, headers, _text = tw.body(tw.Browser(box["web"], follow=False).request("GET", {"key": [key]}))
	assert status == 303 and headers["Location"] == "/channellistsupdate" and "Set-Cookie" in headers
	key = box["keys"].issue()
	status, headers, _text = tw.body(tw.Browser(box["web"], follow=False).request("GET", {"key": [key], "report": ["1"]}))
	assert status == 303 and headers["Location"] == "/channellistsupdate?report=1"
	assert box["keys"].remaining() > 0  # the screen on the TV still counts down


# --- no predictable files in /tmp, no fixed .tmp names ---------------------------------------------------------------

def test_the_private_folder_is_not_a_link_of_someone_else(tmp_path):
	elsewhere = tmp_path / "elsewhere"
	elsewhere.mkdir()
	link = tmp_path / "channellistsupdate"
	os.symlink(str(elsewhere), str(link))
	folder = up.private_dir(str(link))
	assert folder != str(link) and os.path.isdir(folder) and not os.path.islink(folder)
	assert oct(os.stat(folder).st_mode & 0o777) == "0o700"
	own = tmp_path / "own"
	assert up.private_dir(str(own)) == str(own) and oct(os.stat(own).st_mode & 0o777) == "0o700"


def test_the_report_is_private_and_a_link_on_its_name_is_not_followed(tmp_path, monkeypatch):
	st = load("selftest", os.path.join(PLUGIN, "selftest.py"))
	monkeypatch.setenv("CHANNELLISTSUPDATE_RUN", str(tmp_path / "run"))
	victim = tmp_path / "victim"
	victim.write_text("keep")
	run = up.private_dir()
	os.symlink(str(victim), os.path.join(run, "report.txt.tmp"))
	path = st.write_report("## report\n")
	assert path == os.path.join(run, "report.txt") and open(path).read() == "## report\n"
	assert victim.read_text() == "keep" and oct(os.stat(path).st_mode & 0o777) == "0o600"


def test_no_fixed_temporary_names_and_no_files_directly_in_tmp():
	for name in ("plugin.py", "changes.py", "qrimage.py", "selftest.py", "scanlogic.py"):
		text = open(os.path.join(PLUGIN, name), encoding="utf-8").read()
		assert '+ ".tmp"' not in text, name
		for line in text.splitlines():
			if '"/tmp/' in line:
				assert "powerup_without_waking_tv" in line, (name, line)  # enigma2's own convention
	cron = open(os.path.join(ROOT, "clients", "common", "channellistsupdate.cron.example"), encoding="utf-8").read()
	assert "/tmp/" not in cron


# --- a wrong clock ----------------------------------------------------------------------------------------------------

def test_future_last_run_does_not_block():
	"""A last run saved while the clock stood in the future stopped the schedule until that date."""
	s = sl.scan_settings({"schedule": "daily", "time": "03:00"})
	now = time.time()
	assert sl.is_due(now, s, now + 30 * 86400) is True
	assert sl.is_due(now, s, now) is False


def test_wrong_clock_message(monkeypatch):
	import ssl
	s = up.normalize({"token": ""})
	monkeypatch.setattr(up.time, "time", lambda: 86400.0 * 3)  # 1970: no NTP, no RTC
	error = ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate is not yet valid")
	with pytest.raises(up.UploadError) as e:
		up.download_file(s, lambda *a: (_ for _ in ()).throw(error), "results", "satellites.xml", 1000)
	assert "clock of the receiver is wrong" in str(e.value) and "1970-01-04" in str(e.value)
	pl = load("layout", os.path.join(PLUGIN, "layout.py"))
	assert "clock" in pl.failure_reason(str(e.value))
	assert up.satellites_loaded({"ok": True, "active": False, "installed_time": 1000}, started=1765000000) is False


def test_no_schedule_with_a_wrong_clock(plugin, monkeypatch):
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, {"plugin": {"contribute": "yes"}, "scan": {"schedule": "daily", "time": "00:00", "source": "lamedb"}}))
	started = []
	monkeypatch.setattr(plugin, "upload", lambda *a, **k: started.append(a))
	s = plugin.Scheduler(types.SimpleNamespace())
	s.run_due(86400.0 * 3)
	assert started == [] and not s.busy
	monkeypatch.setattr(plugin, "read_conf", lambda: (plugin.uploader.normalize({}), {}))
	monkeypatch.setattr(plugin, "feature_results", lambda: [])
	monkeypatch.setattr(plugin, "tuner_results", lambda: [])
	monkeypatch.setattr(plugin.time, "time", lambda: 86400.0 * 3)
	lines = [l for l in plugin.selftest_facts() if l[1] == "clock"]
	assert lines and lines[0][0] == plugin.selftest.FAIL and "clock of the receiver is wrong" in lines[0][2]


# --- a GUI restart through enigma2's own checks -----------------------------------------------------------------------

def task_module(monkeypatch, jobs):
	import sys as _sys
	task = types.ModuleType("Components.Task")
	task.job_manager = types.SimpleNamespace(getPendingJobs=lambda: list(jobs))
	monkeypatch.setitem(_sys.modules, "Components.Task", task)
	monkeypatch.setattr(_sys.modules["Components"], "Task", task, raising=False)


def test_a_restart_in_standby_waits_for_jobs_of_others(plugin, monkeypatch, capsys):
	"""quitMainloop(3) in standby did not look at enigma2's job manager: a settings backup, a software update or an
	EPG import of another plugin could be cut off half-way."""
	task_module(monkeypatch, [types.SimpleNamespace(name="Backup settings")])
	monkeypatch.setattr(plugin.uploader, "satellites_pending", lambda path: True)
	monkeypatch.setattr(plugin, "unavailable", lambda part: "")
	monkeypatch.setattr(plugin, "read_conf", lambda: ({}, {}))
	monkeypatch.setattr(plugin, "is_recording", lambda session: False)
	monkeypatch.setattr(plugin, "timer_begins", lambda session: [])
	restarts = []
	monkeypatch.setattr(plugin, "restart_gui", lambda *a, **k: restarts.append(a))
	s = plugin.Scheduler(types.SimpleNamespace())
	assert s.activate_satellites(time.time()) is False and restarts == []
	assert "Backup settings" in capsys.readouterr().out
	task_module(monkeypatch, [])
	assert s.activate_satellites(time.time()) is True and restarts == [(True,)]


def test_ask_restart_opens_try_quit_mainloop(plugin, monkeypatch, tmp_path):
	"""Restart the GUI now? Yes: enigma2's TryQuitMainloop, which asks about recordings and running jobs itself."""
	import sys as _sys
	codes, opened = [], []
	monkeypatch.setattr(plugin, "quitMainloop", codes.append)
	standby = types.ModuleType("Screens.Standby")
	standby.TryQuitMainloop = type("TryQuitMainloop", (), {})
	standby.inStandby = None
	monkeypatch.setitem(_sys.modules, "Screens.Standby", standby)
	monkeypatch.setattr(_sys.modules["Screens"], "Standby", standby, raising=False)
	session = types.SimpleNamespace(open=lambda *a: opened.append(a))
	plugin.restart_gui(False, session)
	assert opened == [(standby.TryQuitMainloop, 3)] and codes == []
	text = open(PLUGIN_PY, encoding="utf-8").read()
	assert "restart_gui(False, self.session)" in text


# --- a fixed random scan and update moment per box ------------------------------------------------------------------

def test_the_moment_is_fixed_per_box_and_in_the_night():
	"""Every box that said Yes got Sunday 04:15 for satellites.xml and 03:30 for the scan: all boxes at GitHub at the
	same minute. Each box now gets its own day and time between 01:00 and 06:00, from its salt (never uploaded)."""
	salt = "0123456789abcdef0123456789abcdef"
	a = sl.box_moment(salt, "scan")
	assert a == sl.box_moment(salt, "scan")  # the same every time for this box
	assert a != sl.box_moment(salt, "satellites")  # update and scan not at the same moment
	moments = [sl.box_moment("%032x" % i, "scan") for i in range(200)]
	for weekday, (h, m) in moments:
		assert 0 <= weekday <= 6 and 1 <= h <= 5 and 0 <= m < 60
	assert len({w for w, _t in moments}) == 7 and len({t for _w, t in moments}) > 100


def test_a_new_install_gets_the_moment_of_its_box():
	pl = load("layout", os.path.join(PLUGIN, "layout.py"))
	spread = {"scan": (2, (1, 47)), "satellites": (5, (4, 3))}
	sections, changed = pl.fill_in({}, spread)
	assert changed
	assert sections["satellites"]["weekday"] == "5" and sections["satellites"]["time"] == "04:03"
	assert sections["scan"]["weekday"] == "2" and sections["scan"]["time"] == "01:47"
	assert pl.sat_settings(pl.answer_first_question(sections, True))["time"] == (4, 3)  # Yes keeps it


def test_times_chosen_before_are_kept():
	pl = load("layout", os.path.join(PLUGIN, "layout.py"))
	spread = {"scan": (2, (1, 47)), "satellites": (5, (4, 3))}
	old = {"plugin": {"contribute": "yes", "asked": "yes"}, "satellites": {"schedule": "weekly", "weekday": "6", "time": "04:15"},
		"scan": {"schedule": "weekly", "weekday": "6", "time": "03:30"}}
	sections, changed = pl.fill_in(old, spread)
	assert sections["satellites"]["time"] == "04:15" and sections["scan"]["time"] == "03:30" and not changed


def test_the_plugin_derives_the_moment_from_the_salt_of_the_box(plugin, tmp_path, monkeypatch):
	monkeypatch.setattr(plugin.uploader, "SAT_WORKDIR", str(tmp_path), raising=False)
	spread = plugin.box_spread(str(tmp_path))
	salt = open(tmp_path / "box-salt").read().strip()
	assert spread == {"scan": sl.box_moment(salt, "scan"), "satellites": sl.box_moment(salt, "satellites")}
	assert plugin.box_spread(str(tmp_path)) == spread
	cron = open(os.path.join(ROOT, "clients", "common", "channellistsupdate.cron.example"), encoding="utf-8").read()
	assert "17 4 * * 0" not in cron and "01:00" in cron
