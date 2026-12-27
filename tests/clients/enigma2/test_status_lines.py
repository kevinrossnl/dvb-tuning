"""Status block of the setup screens: short lines built from state.json, never half sentences."""
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"))
sys.path.insert(0, str(ROOT / "clients" / "common"))
import layout  # noqa: E402

T = time.mktime((2026, 12, 13, 14, 20, 0, 0, 0, -1))


def state():
	return {
		"satellites": {"time": T, "ok": True, "active": True, "satellites": 212, "transponders": 3334,
			"message": "installed (212 satellites, 3334 transponders, created 2026-12-13)"},
		"upload": {"time": T + 300, "ok": True, "count": 26, "result": "pr_opened",
			"message": "uploaded inputs/receivers/tester2/vusolo4k.lamedb5 to tester2/dvb-tuning receiver/vusolo4k; pull request opened: https://github.com/x/y/pull/3"},
		"scan": {"time": T + 200, "ok": True, "count": 26, "message": "26 transponders locked (23.5E: 26 of 26)"},
	}


def test_satellites_lines():
	"""Two lines of the same form: what is in use now and, while a new file waits, what comes after the GUI restart."""
	lines = layout.status_lines(state(), "satellites", ours_exists=True)
	assert lines == ["In use now: community satellites.xml, 212 satellites (13-12 14:20)"]
	s = state()
	s["satellites"]["active"] = False
	assert layout.status_lines(s, "satellites", True) == ["In use now: the satellites.xml that came with the box",
		"After the next GUI restart: community satellites.xml, 212 satellites (13-12 14:20)"]
	assert layout.status_lines(s, "satellites", True, restart_when="18-12 11:05\u201312:00")[1] == (
		"After the next GUI restart: community satellites.xml, 212 satellites (13-12 14:20) (GUI restart 18-12 11:05\u201312:00 or by you)")
	s["satellites"] = {"time": T, "installed_time": T, "ok": True, "active": False, "installed_sha": "",
		"message": "the satellites.xml that came with the box is used again", "before": {"kind": "community", "satellites": 210, "time": T - 86400}}
	assert layout.status_lines(s, "satellites", False) == ["In use now: community satellites.xml, 210 satellites (12-12 14:20)",
		"After the next GUI restart: the satellites.xml that came with the box"]
	assert layout.status_lines({}, "satellites", False) == ["In use now: the satellites.xml that came with the box"]
	assert layout.status_lines({}, "satellites", True) == ["In use now: own satellites.xml in /etc/enigma2"]
	s["satellites"] = {"time": T, "ok": False, "message": "could not reach api.github.com: timed out"}
	assert layout.status_lines(s, "satellites", False) == ["In use now: the satellites.xml that came with the box",
		"satellites.xml: the last update failed (13-12 14:20)"]


def test_upload_and_scan_lines():
	assert layout.status_lines(state(), "contribute", contribute=True) == ["Last upload: 13-12 14:25, 26 transponders, pull request opened"]
	assert layout.status_lines(state(), "scan", contribute=True) == ["Last scan: 13-12 14:23, 26 transponders"]
	assert layout.job_status({"upload": dict(state()["upload"], result="unchanged")}, "upload") == "Last upload: 13-12 14:25, 26 transponders, nothing changed"
	assert layout.job_status({}, "upload") == "Last upload: never"
	assert layout.job_status({"scan": {"time": T, "ok": False, "message": "aborted"}}, "scan") == "Last scan: 13-12 14:20, failed"
	assert layout.status_lines(state(), "contribute", contribute=False) == ["Contributing is off: nothing is scanned or uploaded."]


def test_main_has_at_most_three_lines_without_paths_or_links():
	for contribute in (True, False):
		lines = layout.status_lines(state(), "main", True, contribute)
		assert 1 <= len(lines) <= layout.STATUS_LINES
		for line in lines:
			assert "http" not in line and "inputs/receivers" not in line and not line.endswith(("to", "reads"))
			assert len(line) <= layout.STATUS_WIDTH


def test_result_line():
	"""A concrete outcome instead of "Done.", and never an English message cut in half."""
	assert layout.result_line(True, outcome={"kind": "installed", "satellites": 212, "transponders": 3334}) == "Installed: 212 satellites, 3334 transponders"
	assert layout.result_line(True, outcome={"kind": "unchanged"}) == "satellites.xml is already up to date"
	assert layout.result_line(True, outcome={"kind": "upload", "result": "unchanged", "count": 26}) == (
		"Nothing changed: the repository already has these 26 transponders")
	assert layout.result_line(True, outcome={"kind": "upload", "result": "pr_opened", "count": 26}) == "Uploaded: pull request opened"
	assert layout.result_line(True, outcome={"kind": "scan", "found": 25, "total": 30, "positions": "19.2E, 23.5E"}) == (
		"Scan finished: 25 of 30 transponders received on 19.2E, 23.5E")
	assert layout.result_line(True, outcome={"kind": "restored_image"}) == "The satellites.xml that came with the box is used again after a GUI restart"
	assert layout.result_line(True) == "Finished."
	assert layout.result_line(False, "the tool said: " + "x " * 80) == "Failed (details in the self-test)"
	assert layout.result_line(False, "the tool said: no") == "Failed: the tool said: no"
	assert layout.result_line(False, "could not reach https://api.github.com: " + "x " * 60) == (
		"Failed: the server could not be reached: check the network connection")


@pytest.mark.parametrize("message, reason", [
	("not installed, the download differs too much from the satellites.xml enigma2 reads now: 25 of the 210 positions", "not installed: very different from the satellites.xml in use"),
	("vusolo4k was already uploaded today (2026-12-13); at most one upload per receiver per day", "already uploaded today (at most once a day per receiver)"),
	("/etc/enigma2/lamedb5 has no satellite transponders, nothing to upload", "no satellite transponders to upload; run a scan first"),
	("aborted: a recording started", "aborted: a recording started"),
	("aborted: the receiver left standby", "aborted: the receiver was switched on"),
	("aborted: setup closed", "aborted: the screen was closed"),
	("full scan: 0 transponders on no position; failed: 19.2E (no free tuner)", "no free tuner"),
	("busy: another channel-lists-update run is active (plugin or command line); try again later", "another update or upload is running; try again later"),
	("settings not complete: the fork owner is missing", "the settings for contributing are not complete"),
], ids=["deviation", "today", "no-transponders", "recording", "standby", "closed", "tuner", "busy", "settings"])
def test_failure_reasons(message, reason):
	assert layout.result_line(False, message) == "Failed: " + reason


def test_restart_line_goes_after_a_gui_restart(tmp_path):
	"""The status block is built from the state after refresh_satellites_active (plugin.current_state)."""
	import json
	import importlib.util
	spec = importlib.util.spec_from_file_location("channel_lists_update_status", str(ROOT / "clients" / "common" / "channel_lists_update.py"))
	up = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(up)
	path = str(tmp_path / "state.json")
	json.dump({"satellites": {"time": T, "installed_time": T, "ok": True, "active": False, "satellites": 212}}, open(path, "w"))
	pending = "After the next GUI restart: community satellites.xml, 212 satellites (13-12 14:20)"
	assert layout.status_lines(up.refresh_satellites_active(path, started=T - 60), "satellites", True)[1] == pending
	assert layout.status_lines(up.refresh_satellites_active(path, started=T + 60), "satellites", True) == \
		["In use now: community satellites.xml, 212 satellites (13-12 14:20)"]
	plugin = (ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "plugin.py").read_text()
	assert plugin.count("state = current_state()") >= 2 and "current_state(), extra" in plugin
	assert "refresh_satellites_active(STATE_FILE)" in plugin


def report_markdown():
	import selftest
	results = [("OK", "image", "openATV 7.6 on vuuno4kse, enigma2 2026-12-01, Python 3.13"),
		("OK", "plugin", "Channel Lists Update 1.0.2, settings in /etc/enigma2/channellistsupdate.conf")] + \
		[("WARN", "tuner %s" % c, "DVB-S2X FBC tuner, configured: simple, 19.2E 23.5E 28.2E, lock timeout 8 s, "
			"unicable off, positioner off, this line is long on purpose") for c in "ABCDEFGH"] + \
		[("FAIL", "upload", "https://github.com/owner/dvb-tuning/pulls?q=averyveryverylongwordwithoutanyspacesatallthatnevercanwrap")]
	return selftest.report_markdown(results)


def test_report_screen_text_fits_on_every_skin():
	"""The retest: the text next to the QR code was cut off on the right at "## Self-test"."""
	intro = "Scan the code to open a new issue on GitHub with a short summary filled in (a GitHub account is needed). " \
		"Paste the full report from the phone page of the plugin (Test and report a problem) into the issue. It " \
		"contains no token, IP addresses, host names or serial numbers."
	md = report_markdown()
	for factor in (1.0, 1.5):  # HD and full HD skins
		box = layout.qr_text_box(True, factor)
		chars, lines = layout.text_capacity(box)
		text = layout.report_text(intro, md, factor)
		out = text.split("\n")
		assert len(out) <= lines and max(len(l) for l in out) <= chars
		assert lines * box["font"] * layout.LINE_HEIGHT <= box["height"]
		assert chars * box["font"] * layout.CHAR_WIDTH <= box["width"]
		assert box["x"] + box["width"] <= int(980 * factor) - int(20 * factor)  # inside the screen
		assert box["y"] + box["height"] <= int(470 * factor)  # above the colour button
		assert "##" not in text and "```" not in text and "What happened" not in text
		assert out[out.index("") + 1] == "2 OK, 8 warnings, 1 failure" and out[-1] == "..."  # the summary first
		assert out[out.index("") + 2].startswith("FAIL  upload:")  # then failures and warnings
	short = layout.report_text("Intro.", "## What happened\n\nx\n\n## Self-test\n\n```\nOK    image: x\n```\n\n1 OK, 0 warnings, 0 failures\n")
	assert short == "Intro.\n\n1 OK, 0 warnings, 0 failures\nOK    image: x"


def test_fit_text_breaks_long_words_and_marks_what_is_left_out():
	assert layout.fit_text("a" * 25, 10, 5) == "aaaaaaaaaa\naaaaaaaaaa\naaaaa"
	assert layout.fit_text("one\ntwo\nthree\nfour", 10, 3) == "one\ntwo\n..."
	assert layout.fit_text("one\n\ntwo", 10, 5) == "one\n\ntwo"


def test_report_screen_uses_the_fitted_text():
	plugin = (ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "plugin.py").read_text()
	block = plugin[plugin.index("class ReportScreen(QrScreen):"):plugin.index("# --- entry points")]
	assert "layout.report_text(" in block and "report = True" in block and "text[:600]" not in block
	qr = plugin[plugin.index("class QrScreen(Screen):"):plugin.index("def set_qr(")]
	assert "layout.qr_text_box(self.report, f)" in qr


def test_a_restored_file_has_a_translated_line_for_every_list():
	for name in ["satellites.xml"] + [name for _kind, _delivery, name in layout.NETWORK_KINDS]:
		for message, start in (("%s.previous restored", "The previous %s is back"), ("%s.own restored", "Your own %s is back"),
				("the image's %s is used again", "The %s that came with the box is used again")):
			assert layout.state_message(message % name).startswith(start % name), message % name


def test_upload_that_needs_the_pull_request_opened_on_github():
	s = state()
	s["upload"] = {"time": T + 300, "ok": True, "count": 26, "result": "pr_needed",
		"message": "uploaded x to anna/dvbgen receiver/box; open the pull request on GitHub once (...): https://github.com/o/r/compare/main...anna:receiver/box?expand=1"}
	assert layout.job_status(s, "upload").endswith("26 transponders, open the pull request on GitHub")


def test_tv_says_sign_in_is_not_available_without_a_client_id():
	"""The line GitHub is always there; without a client ID the linking screen says so and offers the token only."""
	v = dict(contribute=True, mode="pr", token_set=False)
	rows = layout.rows("contribute", v)
	assert ("open", "github", "GitHub") in rows and not [r for r in rows if r[1] == "github_off"]
	plugin = open(os.path.join(os.path.dirname(layout.__file__), "plugin.py"), encoding="utf-8").read()
	assert "_(layout.SIGNIN_UNAVAILABLE) if not self.client_id" in plugin



def test_after_a_restore_the_date_of_the_list_is_shown_not_the_time_of_the_restore():
	"""After "restore the previous satellites.xml" the line showed the moment of the restore as if it were the
	date of the list; the date of the list ("File created on", state "created") is shown."""
	restored = T + 2 * 86400 + 3600  # 15-12 15:20
	s = {"satellites": {"time": restored, "installed_time": restored, "ok": True, "active": False, "satellites": 210,
		"created": "2026-12-11", "message": "satellites.xml.previous restored",
		"before": {"kind": "community", "satellites": 212, "time": T, "created": "2026-12-13"}}}
	lines = layout.status_lines(s, "satellites", ours_exists=True)
	assert lines[0] == "In use now: community satellites.xml, 212 satellites (13-12)", lines
	assert lines[1] == "After the next GUI restart: community satellites.xml, 210 satellites (11-12)", lines
	assert not any("15-12" in line for line in lines)
