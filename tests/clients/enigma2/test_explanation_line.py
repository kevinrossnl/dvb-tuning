"""The grey explanation under the list, on images whose ConfigListScreen writes to a widget of its own.

ConfigListScreen of OpenViX and OpenPLi fills self["description"] with the third value of the selected line, OpenViX with
a small delay while the cursor moves or the list is built. A widget of the plugin with that name was emptied again."""
import os
import re
import types

import pytest

from test_receiver import PLUGIN
from test_screen_names import ConfigList, SUB_SCREENS, openatv7  # noqa: F401


class OpenViXConfigListScreen:
	"""ConfigListScreen of OpenViX as far as the description goes: at once for the first step, later for the next ones."""

	def __init__(self, items, session=None, on_change=None, fullUI=False):
		self["config"] = ConfigList()
		self.helper_waits = False
		self["config"].onSelectionChanged.append(self.handleInputHelpers)

	def getCurrentDescription(self):
		current = self["config"].getCurrent()
		return current and len(current) > 2 and current[2] or ""

	def handleInputHelpers(self):
		self.helper_waits = True

	def helperTimerFired(self):
		if self.helper_waits and "description" in self:
			self["description"].text = self.getCurrentDescription()


def on_openvix(plugin, monkeypatch):
	"""The plugin (loaded anew for every test) with the ConfigListScreen of OpenViX as the base of its screens."""
	for cls in (plugin.MainScreen, plugin.SubScreen):
		cls.__bases__ = (OpenViXConfigListScreen, plugin.Screen)
	monkeypatch.setattr(plugin, "ConfigListScreen", OpenViXConfigListScreen)
	return plugin


def explanation(screen):
	"""The text in the grey widget of the skin of the screen."""
	name, = re.findall(r'<widget name="(\w+)"[^>]*foregroundColor="#bbbbbb"', screen.skin)
	return screen[name].text


def check(screen):
	for moved in screen["config"].onSelectionChanged:
		moved()
	before = explanation(screen)
	screen.helperTimerFired()
	assert explanation(screen) == before
	return before


def test_the_main_screen_keeps_its_explanation(openatv7, monkeypatch):  # noqa: F811
	screen = on_openvix(openatv7, monkeypatch).MainScreen(types.SimpleNamespace(open=None))
	assert check(screen).startswith("Keeps the satellite list")
	screen.back()  # back from a screen: the list is built again
	assert check(screen).startswith("Keeps the satellite list")


@pytest.mark.parametrize("part", SUB_SCREENS)
def test_every_sub_screen_keeps_its_explanation(openatv7, monkeypatch, part):  # noqa: F811
	p = on_openvix(openatv7, monkeypatch)
	screen = p.SubScreen(None, p.Settings(), part)
	for index, key in enumerate(screen.row_keys):
		monkeypatch.setattr(screen["config"], "getCurrentIndex", lambda i=index: i)
		assert check(screen) == screen.texts.get(key, ""), key


def test_no_widget_has_the_name_the_images_write_to():
	with open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8") as f:
		plugin = f.read()
	assert 'self["description"]' not in plugin and 'name="description"' not in plugin
