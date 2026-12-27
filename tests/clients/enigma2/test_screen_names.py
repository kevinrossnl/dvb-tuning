"""No screen of the plugin hides a method of enigma2's Screen. Screen is a dict (the widgets of the screen are its
items), and the skin code of an image calls those methods on every screen it opens: OpenATV 7.x calls
screen.keys() in readSkin. An attribute self.keys = [] turned that call into "TypeError: 'list' object is not
callable", so every sub-screen of the plugin failed to open there (clients/enigma2/plugin/ChannelListsUpdate)."""
import ast
import os
import types

import pytest

from test_compat import full_enigma, load_plugin
from test_receiver import PLUGIN
from test_receiver_web import SATS
from test_setup_ux import MODEL, Element

# The methods of dict, and those of enigma2's Screen that the GUI calls from outside (Screens/Screen.py of OpenATV,
# OpenPLi and OpenViX). A screen may override a method on purpose (close, keySave, ...): only an attribute or a
# method of the plugin with one of these names is refused.
DICT_METHODS = {n for n in dir(dict) if not n.startswith("_")}
SCREEN_METHODS = {"execBegin", "execEnd", "doClose", "close", "show", "hide", "setFocus", "getRelatedScreen",
	"getParent", "applySkin", "createSummary", "addSummary", "removeSummary", "createGUIScreen", "deleteGUIScreen",
	"setAnimationMode", "callLater", "getTitle", "setTitle", "getScreenPath", "saveKeyboardMode",
	"restoreKeyboardMode", "setKeyboardModeAscii", "setKeyboardModeNone", "readSkin", "layoutFinished"}
FORBIDDEN = DICT_METHODS | SCREEN_METHODS
# methods of the plugin that override Screen on purpose (with the same meaning)
OVERRIDES_ALLOWED = {"close", "show", "hide", "setTitle", "createSummary", "layoutFinished"}
SCREEN_BASES = {"Screen", "ConfigListScreen"}


def plugin_modules():
	return sorted(os.path.join(PLUGIN, n) for n in os.listdir(PLUGIN) if n.endswith(".py"))


def screen_classes(tree):
	"""The classes of a module that are (indirectly) a Screen."""
	classes = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
	screens = set()
	changed = True
	while changed:
		changed = False
		for name, node in classes.items():
			bases = {b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in node.bases}
			if name not in screens and bases & (SCREEN_BASES | screens):
				screens.add(name)
				changed = True
	return [classes[n] for n in sorted(screens)]


def assigned_names(cls):
	"""(line, name, what) for everything a class sets on itself: self.x = ..., setattr(self, "x", ...), x = ... in the
	class body and def x(...)."""
	out = []
	for stmt in cls.body:
		if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
			out.append((stmt.lineno, stmt.name, "method"))
		elif isinstance(stmt, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
			for target in (stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]):
				for t in ast.walk(target):
					if isinstance(t, ast.Name):
						out.append((stmt.lineno, t.id, "class attribute"))
	for node in ast.walk(cls):
		if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
			for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
				for t in ast.walk(target):
					if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self":
						out.append((node.lineno, t.attr, "attribute"))
		elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "setattr" and node.args
				and isinstance(node.args[0], ast.Name) and node.args[0].id == "self" and len(node.args) > 1
				and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str)):
			out.append((node.lineno, node.args[1].value, "attribute"))
	return out


def hidden_methods(source, filename="plugin.py"):
	found = []
	for cls in screen_classes(ast.parse(source)):
		for line, name, what in assigned_names(cls):
			if name in FORBIDDEN and not (what == "method" and name in OVERRIDES_ALLOWED):
				found.append("%s:%d %s.%s (%s)" % (os.path.basename(filename), line, cls.name, name, what))
	return found


def test_no_screen_of_the_plugin_hides_a_method_of_screen_or_dict():
	found = []
	for path in plugin_modules():
		with open(path, encoding="utf-8") as f:
			found += hidden_methods(f.read(), path)
	assert found == [], "a screen hides a method of enigma2's Screen (a dict): %s" % found


def test_the_check_finds_a_hidden_method():
	source = ("class A(ConfigListScreen, Screen):\n\tdef __init__(self):\n\t\tself.keys = []\n\t\tself.ok = 1\n"
		"class B(A):\n\tdef items(self):\n\t\tpass\n\tdef close(self):\n\t\tpass\n"
		"class C(object):\n\tdef __init__(self):\n\t\tself.keys = []\n")
	assert hidden_methods(source) == ["plugin.py:3 A.keys (attribute)", "plugin.py:6 B.items (method)"]


# --- the sub-screens open with a Screen that is a dict, as on OpenATV 7.x ----------------------------------------

class DictScreen(dict):
	"""enigma2's Screen as far as the plugin's screens need it: a dict of widgets with the hooks of a screen."""

	def __init__(self, session, parent=None):
		dict.__init__(self)
		self.session = session
		self.skinName = self.__class__.__name__
		self.onClose, self.onLayoutFinish, self.onFirstExecBegin, self.onExecBegin, self.onShown = [], [], [], [], []
		self.instance = None
		self.title = ""

	def setTitle(self, title):
		self.title = title

	def close(self, *retval):
		pass


class ConfigList:
	def __init__(self):
		self.list = []
		self.onSelectionChanged = []
		self.instance = None
		self.l = types.SimpleNamespace(setList=lambda items: None)

	def getCurrentIndex(self):
		return 0

	def getCurrent(self):
		return self.list[0] if self.list else None


class ConfigListScreen:
	def __init__(self, items, session=None, on_change=None, fullUI=False):
		self["config"] = ConfigList()


def read_skin(screen):
	"""What skin.readSkin of OpenATV 7.6 does with the screen before it builds the widgets."""
	used = set()
	return [x for x in set(screen.keys()) - used if not x.startswith("_")] + list(screen.values()) + list(screen.items())


class Widget:
	def __init__(self, text="", *a, **k):
		self.text = text

	def setText(self, text):
		self.text = text

	def getText(self):
		return self.text

	def show(self):
		pass

	def hide(self):
		pass


class Timer:
	def __init__(self):
		self.callback = []

	def start(self, *a):
		pass

	def stop(self):
		pass


@pytest.fixture
def openatv7(monkeypatch, tmp_path):
	p = load_plugin(monkeypatch, full_enigma(), classes={"Screens.Screen": {"Screen": DictScreen},
		"Components.ConfigList": {"ConfigListScreen": ConfigListScreen}})
	for name in ("ConfigSelection", "ConfigText", "ConfigPassword", "ConfigOnOff", "ConfigClock", "ConfigYesNo"):
		monkeypatch.setattr(p, name, Element)
	monkeypatch.setattr(p, "ConfigSubsection", types.SimpleNamespace)
	monkeypatch.setattr(p, "getConfigListEntry", lambda label, element: (label, element))
	monkeypatch.setattr(p, "eTimer", Timer)
	monkeypatch.setattr(p, "scale", lambda: 1.0)
	for name in ("Label", "ScrollLabel", "StaticText", "ActionMap", "Pixmap", "ProgressBar"):
		monkeypatch.setattr(p, name, Widget)
	monkeypatch.setattr(p, "CONF", str(tmp_path / "channellistsupdate.conf"))
	monkeypatch.setattr(p, "WORKDIR", str(tmp_path))
	monkeypatch.setattr(p, "STATE_FILE", str(tmp_path / "state.json"))
	monkeypatch.setattr(p, "configured_satellites", lambda: list(SATS))
	monkeypatch.setattr(p, "box_spread", lambda *a: None)
	monkeypatch.setattr(p, "box_language", lambda: "nl_NL")
	monkeypatch.setattr(p, "box_timezone", lambda: "Europe/Amsterdam")
	monkeypatch.setattr(p.uploader, "tuner_deliveries", lambda *a: {"satellite"})
	monkeypatch.setattr(p.uploader, "box_model", lambda *a, **k: MODEL)
	monkeypatch.setattr(p.uploader, "TOKEN_FILE", str(tmp_path / "channellistsupdate.token"))
	with open(p.CONF, "w") as f:
		f.write("[upload]\nregion = NL\n")
	return p


SUB_SCREENS = ["satellites", "contribute", "scan", "satlist", "advanced", "token", "dishes"]


@pytest.mark.parametrize("part", SUB_SCREENS)
def test_every_sub_screen_survives_read_skin_of_openatv_7(openatv7, part):
	screen = openatv7.SubScreen(None, openatv7.Settings(), part)
	assert "config" in read_skin(screen)
	assert callable(screen.keys)


def test_the_consent_and_main_screen_survive_read_skin_of_openatv_7(openatv7):
	for screen in (openatv7.ConsentScreen(None, openatv7.Settings()), openatv7.MainScreen(None)):
		assert "config" in read_skin(screen)
