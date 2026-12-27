"""Plain words on the screens: the file that came with the box, not "the image's file"."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")
sys.path.insert(0, os.path.join(ROOT, "clients", "common"))
sys.path.insert(0, PLUGIN)
import changes  # noqa: E402
import layout  # noqa: E402

IMAGE = re.compile(r"\bimage\b|image's", re.I)


def test_status_lines_say_the_file_that_came_with_the_box():
	nets = {"cables": False, "terrestrial": False}
	lines = layout.status_lines({}, "satellites", False, networks=nets)
	pending = {"satellites": {"active": False, "installed_sha": "x", "satellites": 3, "time": 0}}
	lines += layout.status_lines(pending, "satellites", True)
	assert "In use now: the satellites.xml that came with the box" in lines
	assert "cables.xml: the file that came with the box" in lines
	assert not [l for l in lines if IMAGE.search(l)], lines


def test_restore_and_outcomes_say_the_file_that_came_with_the_box():
	v = {"previous_exists": True, "ours_exists": True, "tuners": {"satellite", "cable"}, "cables_ours_exists": True}
	ways = dict(layout.restore_choices(v))
	assert ways["sat_image"] == "Use the list that came with the box again"
	assert ways["cables_image"] == "Use the cables.xml that came with the box again"
	texts = list(ways.values()) + [layout.outcome_line({"kind": "restored_image"}),
		layout.outcome_line({"kind": "net_restored_image", "file": "cables.xml"}), layout.advice("WARN", "satellites.xml", "")]
	assert not [t for t in texts if IMAGE.search(t)], texts


def test_whats_new_and_the_questions_say_the_file_that_came_with_the_box():
	entry = {"installed_sha": "x", "networks": 12, "transponders": 36, "changes": {"replaces_image": True}}
	assert changes.network_line("cables", entry) == "cables.xml replaces the file that came with the box (12 networks, 36 transponders)"
	text = changes.summary_text({"replaces_image": {"satellites": 2, "transponders": 9}, "satellites": [], "summary": ""})
	assert text == "replaces the satellites.xml that came with the box (2 satellites, 9 transponders)"
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "so the one that came with the box is used again?" in plugin
	assert not re.search(r"_\(\"[^\"]*(the image's|of the image)", plugin)
