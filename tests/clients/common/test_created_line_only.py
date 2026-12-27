"""A list that differs from the installed one only in its "File created on" line is the same list: "unchanged",
nothing installed and satellites.xml.previous (cables.xml.previous, terrestrial.xml.previous) not overwritten, so that
"put the previous one back" still goes back to the list of before the last real change."""
import os
import re

import pytest

from test_channel_lists_update import OE, paths, up
from test_network_files import cables, paths as net_paths


def recreated(data, stamp):
	"""The same list, written again at another moment: only the line "File created on ..." differs."""
	new, n = re.subn(rb"File created on [^\n]*", b"File created on " + stamp, data, count=1)
	assert n == 1
	return new


def changed(data):
	return data.replace(b"<satellites>", b"<satellites>\n", 1)


def test_satellites_xml_with_only_a_new_created_line_is_unchanged(tmp_path):
	target, work, state, image = paths(tmp_path)
	first, second = OE, changed(OE)
	up.install_satellites(first, target, work, state, image=image)
	assert up.install_satellites(second, target, work, state, image=image)["action"] == "installed"
	previous = os.path.join(work, "satellites.xml.previous")
	assert open(previous, "rb").read() == first
	again = recreated(second, b"Saturday, 19th of December 2026 13:38:10 [UTC]")
	assert again != second
	r = up.install_satellites(again, target, work, state, image=image)
	assert r["action"] == "unchanged"
	assert open(target, "rb").read() == second  # the installed file stays as it is
	assert open(previous, "rb").read() == first  # .previous still holds the list before the last real change
	assert up.install_satellites(again, target, work, state, image=image, dry_run=True)["action"] == "unchanged"


def test_a_real_change_next_to_a_new_created_line_is_installed(tmp_path):
	target, work, state, image = paths(tmp_path)
	up.install_satellites(OE, target, work, state, image=image)
	new = recreated(changed(OE), b"Sunday, 20th of December 2026 01:00:00 [UTC]")
	assert up.install_satellites(new, target, work, state, image=image)["action"] == "installed"
	assert open(os.path.join(work, "satellites.xml.previous"), "rb").read() == OE


def test_created_on_further_down_is_content():
	"""Only the line in the head counts as the time stamp: the same words in the list itself are content."""
	a = OE.replace(b"</satellites>", b"<!-- File created on 1 January 2026 -->\n</satellites>")
	b = OE.replace(b"</satellites>", b"<!-- File created on 2 January 2026 -->\n</satellites>")
	assert not up.same_list(a, b)
	assert up.same_list(OE, recreated(OE, b"2026-12-19T13:38:10"))
	assert not up.same_list(OE, None) and not up.same_list(None, OE)


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_network_file_with_only_a_new_created_line_is_unchanged(tmp_path, kind):
	p = net_paths(tmp_path, kind)
	f = up.NETWORK_FILES[kind]["file"]
	make = cables if kind == "cables" else (lambda **k: cables(**k).replace(b"<cables>", b"<locations>").replace(
		b"</cables>", b"</locations>").replace(b"<cable ", b"<terrestrial ").replace(b"</cable>", b"</terrestrial>")
		.replace(b'frequency="', b'centre_frequency="').replace(b' symbol_rate="6900000" fec_inner="0" modulation="5"', b' bandwidth="0" constellation="3" system="1"'))
	first, second = make(), make(per=4)
	up.install_network(kind, first, force=True, **p)
	assert up.install_network(kind, second, force=True, **p)["action"] == "installed"
	previous = os.path.join(p["workdir"], f + ".previous")
	assert open(previous, "rb").read() == first
	again = make(per=4, created="Saturday, 19th of December 2026 13:38:14 [UTC]")
	assert again != second
	assert up.install_network(kind, again, **p)["action"] == "unchanged"
	assert open(p["target"], "rb").read() == second
	assert open(previous, "rb").read() == first


def _flash_full(monkeypatch):
	"""The state file can not be written (flash full); the list itself was already moved into place."""
	real = up.save_keys

	def full(*a, **k):
		raise OSError(28, "No space left on device")
	monkeypatch.setattr(up, "save_keys", full)
	return lambda: monkeypatch.setattr(up, "save_keys", real)


def test_a_list_placed_without_its_state_is_recorded_by_the_next_run(tmp_path, monkeypatch):
	"""The flash was full after the new satellites.xml was moved into place, so the state was not saved and the
	run failed. The next run finds the same list: it records the state and reports it installed (restart of the GUI
	pending, with the counts of the list), and only the run after that says unchanged."""
	target, work, state, image = paths(tmp_path)
	up.install_satellites(OE, target, work, state, image=image)
	second = changed(OE)
	back = _flash_full(monkeypatch)
	with pytest.raises(OSError):
		up.install_satellites(second, target, work, state, image=image)
	back()
	assert open(target, "rb").read() == second
	assert up.install_satellites(second, target, work, state, image=image, dry_run=True)["action"] == "would install"
	r = up.install_satellites(second, target, work, state, image=image)
	assert r["action"] == "installed" and r["satellites"] > 0
	entry = up.load_json(state)["satellites"]
	assert entry["installed_sha"] == up.sha1_checksum(second).hexdigest() and entry["active"] is False
	assert (entry["satellites"], entry["transponders"]) == (r["satellites"], r["transponders"])
	assert open(os.path.join(work, "satellites.xml.previous"), "rb").read() == OE  # the backup of the first run stays
	assert up.install_satellites(second, target, work, state, image=image)["action"] == "unchanged"


@pytest.mark.parametrize("kind", ["cables", "terrestrial"])
def test_a_network_list_placed_without_its_state_is_recorded_by_the_next_run(tmp_path, monkeypatch, kind):
	p = net_paths(tmp_path, kind)
	make = cables if kind == "cables" else (lambda **k: cables(**k).replace(b"<cables>", b"<locations>").replace(
		b"</cables>", b"</locations>").replace(b"<cable ", b"<terrestrial ").replace(b"</cable>", b"</terrestrial>")
		.replace(b'frequency="', b'centre_frequency="').replace(b' symbol_rate="6900000" fec_inner="0" modulation="5"', b' bandwidth="0" constellation="3" system="1"'))
	first, second = make(), make(per=4)
	up.install_network(kind, first, force=True, **p)
	back = _flash_full(monkeypatch)
	with pytest.raises(OSError):
		up.install_network(kind, second, force=True, **p)
	back()
	r = up.install_network(kind, second, **p)
	assert r["action"] == "installed"
	entry = up.load_json(p["state_path"])[kind]
	assert entry["installed_sha"] == up.sha1_checksum(second).hexdigest()
	assert (entry["networks"], entry["transponders"]) == (r["networks"], r["transponders"])
	assert up.install_network(kind, second, **p)["action"] == "unchanged"
