"""A scan started on the TV shows its progress in words of the box language, with a progress bar, the time it
can still take and how to stop it (no half-English "12 / 94, 10 locked")."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")
sys.path.insert(0, os.path.join(ROOT, "clients", "common"))
sys.path.insert(0, PLUGIN)
import layout  # noqa: E402

from test_screen_names import Widget, openatv7  # noqa: E402,F401  (openatv7 is a fixture)


def test_progress_of_the_transponder_check():
	text, percent = layout.check_progress("19.2E", before=40, done=12, total=94, rest=66, found=10, seconds_each=11)
	assert text == ("Checking 19.2E: 12 of 94 transponders, 10 received.\nAt most 28 min left. "
		"Closing this screen stops the scan.")
	assert percent == 26  # 52 of 200 over all positions


def test_progress_of_the_full_scan():
	text, percent = layout.full_scan_progress("19.2E", index=1, count=4, position_percent=50, services=120)
	assert text == "Full scan of 19.2E: 120 channels found so far.\nClosing this screen stops the scan."
	assert percent == 37


def test_percent_stays_between_0_and_100():
	assert layout.check_progress("1.0W", 0, 0, 0, 0, 0, 11)[1] == 0
	assert layout.check_progress("1.0W", 10, 5, 3, 0, 0, 11)[1] == 100
	assert layout.full_scan_progress("1.0W", 0, 1, 200, 0)[1] == 100


def test_the_scan_screen_shows_the_progress_in_the_status_and_the_bar(openatv7, monkeypatch):  # noqa: F811
	class Bar(Widget):
		value, shown = None, False

		def setValue(self, value):
			self.value = value

		def show(self):
			self.shown = True

		def hide(self):
			self.shown = False
	monkeypatch.setattr(openatv7, "ProgressBar", Bar)
	screen = openatv7.SubScreen(None, openatv7.Settings(), "scan")
	screen.show_progress(*layout.check_progress("19.2E", before=40, done=12, total=94, rest=66, found=10, seconds_each=11))
	assert screen["status"].getText().startswith("Checking 19.2E: 12 of 94 transponders, 10 received.")
	assert (screen["progress"].value, screen["progress"].shown) == (26, True)
	screen.hide_progress()
	assert not screen["progress"].shown


def test_every_screen_with_scan_now_shows_the_progress_bar():
	"""The bar was only on Contribute scans, while "Scan now" is on When and what."""
	with_scan_now = [part for part, keys in layout.BUTTONS.items() if "Scan now" in keys.values()]
	assert with_scan_now == ["scan"]
	assert set(with_scan_now) <= set(layout.PROGRESS_SCREENS)


def test_the_progress_bar_overlaps_nothing_on_hd_and_full_hd(monkeypatch):
	import re
	from test_compat import full_enigma, load_plugin
	plugin = load_plugin(monkeypatch, full_enigma())
	for factor, width, height in ((1.0, 1280, 720), (1.5, 1920, 1080)):
		monkeypatch.setattr(plugin, "scale", lambda f=factor: f)
		for part in layout.PROGRESS_SCREENS:
			xml = plugin.skin("ChannelListsUpdate_" + part, colors=layout.used_colors(part), progress=True)
			box = lambda name: [int(v) for v in re.search(r'name="%s" position="(\d+),(\d+)" size="(\d+),(\d+)"' % name, xml).groups()]
			sw, sh = [int(v) for v in re.search(r'<screen [^>]*size="(\d+),(\d+)"', xml).groups()]
			assert sw <= width and sh <= height
			px, py, pw, ph = box("progress")
			_x, ly, _w, lh = box("config")
			_x, dy, _w, dh = box("explanation")
			sx, sy, sw2, sh2 = box("status")
			keys = [box("key_" + c) for c in layout.COLORS if 'name="key_%s"' % c in xml]
			assert keys and ph > 0 and px >= sx and px + pw <= sx + sw2, (factor, part)
			assert ly + lh <= py and dy + dh <= py, (factor, part)  # under the list and the description
			# the progress text (two lines, three when a language wraps) stays above the bar, the bar inside the status
			# block and above the colour buttons
			assert sy + 3 * int(17 * factor * 1.3) <= py and py + ph <= sy + sh2, (factor, part)
			assert all(py + ph <= ky for _kx, ky, _kw, _kh in keys), (factor, part)
