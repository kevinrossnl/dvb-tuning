"""Updating satellites.xml first, contributing optional: the settings layout of the screens, the question after
installing, the own satellites.xml schedule, the self-test and report, and "what's new" (no enigma2 needed)."""
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"))
sys.path.insert(0, str(ROOT / "clients" / "common"))
import changes  # noqa: E402
import layout  # noqa: E402
import channel_lists_update as up  # noqa: E402
import scanlogic  # noqa: E402
import selftest  # noqa: E402

SATS = [(192, "19.2E Astra"), (235, "23.5E Astra 3C")]


def values(**kw):
	v = {"contribute": False, "mode": "pr", "token_set": False, "sat_schedule": "off",
		"scan_schedule": "weekly", "source": "scan", "satellites": SATS, "web": True, "previous_exists": False,
		"ours_exists": False, "whats_new": ""}
	v.update(kw)
	return v


def keys(screen, **kw):
	return [key for kind, key, label in layout.rows(screen, values(**kw))]


# --- screens ----------------------------------------------------------------------------------------------------

def test_main_screen_opens_the_four_parts():
	rows = layout.rows("main", values())
	assert [r[0] for r in rows] == ["open"] * 4
	assert [r[1] for r in rows] == list(layout.MAIN_SCREENS) == ["satellites", "contribute", "test", "advanced"]
	assert [r[2] for r in rows] == ["Update lists", "Contribute scans", "Test and report a problem", "Advanced"]
	shown = layout.values_of("main", values())
	assert shown == {"satellites": "Off", "contribute": "Off"}
	shown = layout.values_of("main", values(contribute=True, sat_schedule="weekly", token_set=True, login="example-user"))
	assert shown == {"satellites": "On \u00b7 weekly", "contribute": "On \u00b7 example-user"}
	assert layout.values_of("main", values(contribute=True))["contribute"] == "On \u00b7 not linked"
	texts = layout.descriptions("main", values())
	assert "No account needed" in texts["satellites"] and "Free GitHub account needed" in texts["contribute"]


def test_upload_settings_only_when_contributing():
	off = keys("contribute")
	assert off == ["contribute"]
	on = keys("contribute", contribute=True)
	assert on == ["contribute", "github", "name", "region", "scan", "services"]
	assert "provider" not in on and "server" not in on  # the server is always GitHub
	for key in ("upstream", "fork_owner", "pr_base", "mode", "sat_source", "sync_fork", "upload", "positioner", "catch_up", "phone"):
		assert key in keys("advanced") and key not in on
	assert "phone" not in keys("advanced", web=False)
	# the size of every dish: on Contribute scans (and in the consent), not in Advanced
	with_dishes = keys("contribute", contribute=True, dishes=["130,192,235,282", "m:-50"])
	assert with_dishes == ["contribute", "github", "name", "region", "dishes", "scan", "services"]
	assert keys("consent", dishes=["192"]) == ["region", "dishes", "name", "services"]
	assert keys("dishes", dishes=["130,192,235,282", "m:-50"], dish_positions=[130, 192, 235, 282]) == [
		"dish:130,192,235,282", "dish:m:-50", "dishlayout"]
	assert keys("dishes", dishes=["192"], dish_positions=[192]) == ["dish:192"]  # one satellite: nothing to lay out
	assert keys("dishlayout", dish_positions=[130, 192]) == ["pos:130", "pos:192"]
	assert not any(k.startswith("dish") for k in keys("advanced"))
	assert "branch" in keys("advanced", mode="direct") and "pr_base" not in keys("advanced", mode="direct")


def test_the_lines_of_the_screens_for_everyone_fit_without_scrolling():
	assert layout.MAX_ROWS * layout.LIST_STYLE["item_height"] <= layout.SKIN_BOXES["list"]
	full = dict(dishes=["192"], contribute=True, sat_schedule="weekly", scan_schedule="weekly", whats_new="3 added", previous_exists=True,
		tuners={"satellite", "cable"})
	for screen in ("main", "satellites", "contribute", "scan", "consent", "token"):
		assert len(layout.rows(screen, values(**full))) <= layout.MAX_ROWS, screen


def test_internal_fields_are_apart_in_advanced():
	"""PR branch, upload mode, upstream, fork owner and source: in sight on the TV, but under their own heading at the
	end of Advanced, after everything a user may change."""
	rows = layout.rows("advanced", values())
	keys_ = [key for _kind, key, _label in rows]
	dev = keys_.index("developers")
	assert rows[dev][0] == "header" and "only change this if you know what you are doing" in rows[dev][2]
	assert keys_[dev + 1:] == ["upstream", "mode", "fork_owner", "pr_base", "sat_source"]
	assert rows[dev - 1][0] == "info" and rows[dev - 1][2] == ""  # an empty line sets the block apart
	assert all(k not in keys_[:dev] for k in keys_[dev + 1:])
	assert keys_.index("catch_up") < dev and keys_.index("sync_fork") < dev


def test_scan_screen_is_when_and_what():
	on = keys("scan", contribute=True)
	assert on == ["schedule", "weekday", "time", "source", "satlist"]
	assert "weekday" not in keys("scan", contribute=True, scan_schedule="daily")
	assert "time" not in keys("scan", contribute=True, scan_schedule="off")
	assert "satlist" not in keys("scan", contribute=True, source="lamedb")
	assert keys("satlist") == ["sat:192", "sat:235"]
	assert layout.values_of("scan", values())["satlist"] == "all 2"
	assert layout.values_of("scan", values(ticked=[192]))["satlist"] == "1 of 2"
	assert layout.values_of("contribute", values(contribute=True))["scan"] == "Weekly \u00b7 quick"
	assert [t for _k, t in layout.source_choices()] == ["Quick: known transponders", "Thorough: full scan", "No scan: the box's channel list"]
	assert [t for _k, t in layout.schedule_choices()] == ["Not automatically", "Weekly", "Daily"]


def test_satellites_screen_lines():
	assert keys("satellites") == ["sat_schedule", "lists"]
	weekly = keys("satellites", sat_schedule="weekly")
	assert weekly == ["sat_schedule", "sat_weekday", "sat_time", "lists"]
	assert "restore" in keys("satellites", previous_exists=True) and "restore" in keys("satellites", ours_exists=True)
	v = values(ours_exists=True, previous_exists=True, tuners={"satellite", "cable"}, cables_previous_exists=True)
	assert [k for k, _t in layout.restore_choices(v)] == ["sat_previous", "sat_image", "cables_previous"]
	assert "whats_new" in keys("satellites", whats_new="3 added (2026-12-13)")
	assert "sat_cables" in keys("lists", tuners={"satellite", "cable"})  # under "Which lists"


def test_headers_are_capitals_without_dashes():
	plugin = open(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "plugin.py", encoding="utf-8").read()
	assert "return label.upper()" in plugin and '"--- %s ---"' not in plugin


def test_buttons_per_screen():
	assert layout.buttons("main", False) == {"red": "Close", "green": "Open"}
	assert layout.buttons("satellites", False)["yellow"] == "Update now"
	assert layout.buttons("contribute", True)["yellow"] == "Send now" and layout.buttons("contribute", True)["blue"] == "Test connection"
	assert set(layout.buttons("contribute", False)) == {"red", "green"}  # off: no empty yellow and blue buttons
	assert layout.buttons("scan", True)["yellow"] == "Scan now"
	assert layout.buttons("consent", True)["green"] == "Agree, continue"
	assert layout.buttons("test", False)["blue"] == "Report"


# --- settings, migration and the first question -----------------------------------------------------------------

def test_fresh_install_does_not_scan_and_asks():
	sections, changed = layout.fill_in({})
	assert changed
	assert sections["plugin"]["contribute"] == "no" and sections["plugin"]["asked"] == "no"
	assert sections["scan"]["schedule"] == "off" and sections["plugin"]["scan_schedule"] == "weekly"
	assert layout.sat_settings(sections)["schedule"] == "off"
	assert layout.should_ask(sections, False, False)
	assert not layout.should_ask(sections, True, False) and not layout.should_ask(sections, False, True)


def test_first_question_yes_and_no_ask_only_once():
	sections, _ = layout.fill_in({})
	yes = layout.answer_first_question(sections, True)
	assert layout.sat_settings(yes)["schedule"] == "weekly" and not layout.should_ask(yes, False, False)
	no = layout.answer_first_question(sections, False)
	assert layout.sat_settings(no)["schedule"] == "off" and not layout.should_ask(no, False, False)
	again, changed = layout.fill_in(yes)
	assert not changed and not layout.should_ask(again, False, False)


def test_switching_contribute_off_and_on_keeps_the_chosen_schedule():
	sections = {"scan": {"schedule": "daily"}, "plugin": {"contribute": "yes"}}
	off = layout.apply_contribute(sections, False)
	assert off["scan"]["schedule"] == "off" and off["plugin"]["scan_schedule"] == "daily"
	assert layout.displayed_scan_schedule(off) == "daily"
	on = layout.apply_contribute(off, True)
	assert on["scan"]["schedule"] == "daily" and "scan_schedule" not in on["plugin"]
	chosen = layout.apply_contribute(off, False, "weekly")
	assert chosen["plugin"]["scan_schedule"] == "weekly" and chosen["scan"]["schedule"] == "off"


def test_satellites_schedule_round_trip_and_due():
	sat = layout.sat_settings({"satellites": {"schedule": "weekly", "weekday": "6", "time": "04:15", "whats_new": "no"}})
	assert sat == layout.sat_settings({"satellites": layout.sat_section(sat)})
	assert sat["whats_new"] is False
	assert layout.sat_settings({"satellites": {"schedule": "hourly", "source": "../x:y"}})["schedule"] == "off"
	assert layout.sat_settings({"satellites": {"source": "../x:y"}})["source"] == layout.SAT_DEFAULTS["source"]
	now = time.mktime((2026, 12, 13, 5, 0, 0, 0, 0, -1))  # a Sunday, after 04:15
	assert layout.sat_is_due(now, sat, 0)
	assert not layout.sat_is_due(now, sat, now - 600)
	assert not layout.sat_is_due(now, dict(sat, schedule="off"), 0)


def test_update_needs_no_token_and_no_upload_settings(tmp_path):
	seen = []

	def transport(method, url, headers, body, timeout):
		seen.append((url, dict(headers)))
		return 404, b'{"message": "no"}'

	s = up.normalize({})
	assert up.settings_problem(s)  # nothing set up for uploads
	with pytest.raises(up.UploadError):
		up.download_satellites(s, transport, "results:satellites.xml")
	url, headers = seen[0]
	assert "kevinrossnl/dvb-tuning" in url and "Authorization" not in headers


# --- self-test and report ---------------------------------------------------------------------------------------

def test_scrub_removes_private_things():
	s = up.normalize({"token": "ghp_" + "a" * 36})
	text = ("token ghp_%s and github_pat_%s and %s\nip 10.20.30.23 and fe80::1:2:3:4 mac 00:1d:ec:0a:bb:cc\n"
		"host vusolo4k.local and http://nas.home.example.com:8080/x and https://github.com/a/b\n"
		"serial number: ABC123 time 13:10:49" % ("a" * 36, "b" * 30, "c" * 40))
	out = selftest.scrub(text, s)
	for secret in ("a" * 36, "b" * 30, "c" * 40, "10.20.30.23", "fe80::1:2:3:4", "00:1d:ec:0a:bb:cc", "vusolo4k.local",
			"nas.home.example.com", "ABC123"):
		assert secret not in out
	assert "https://github.com/a/b" in out and "13:10:49" in out


def test_issue_url_is_shortened_to_the_limit():
	body = "x" * 20000
	url = selftest.issue_url("kevinrossnl/dvb-tuning", "Receiver problem", body, limit=1500)
	assert len(url) <= 1500 and url.startswith("https://github.com/kevinrossnl/dvb-tuning/issues/new?")
	q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
	assert "shortened" in q["report"][0] and q["template"] == [selftest.ISSUE_TEMPLATE] == ["receiver-problem.yml"]
	short = selftest.issue_url("a/b", "t", "short")
	assert urllib.parse.parse_qs(urllib.parse.urlsplit(short).query)["report"] == ["short"]


def sat_xml(n=60, freq=11000000):
	sats = "".join('<sat name="S%d" flags="1" position="%d"><transponder frequency="%d" symbol_rate="27500000" '
		'polarization="0" fec_inner="3" system="0" modulation="1"/></sat>' % (i, i * 10, freq) for i in range(n))
	return ('<?xml version="1.0" ?>\n<!-- File created on Sunday, 13th of December 2026 10:00:00 [UTC] -->\n'
		'<satellites>%s</satellites>\n' % sats).encode()


def test_self_test_runs_every_check(tmp_path):
	info = tmp_path / "enigma.info"
	info.write_text("displaybrand='Vu+'\ndisplaymodel='Solo 4K'\ndisplaydistro='openATV'\nimageversion='8.0.1'\n")
	feed = tmp_path / "feed.conf"
	feed.write_text("src/gz channellistsupdate-feed https://github.com/a/b/releases/latest/download\n")

	def transport(method, url, headers, body, timeout):
		return 200, sat_xml()

	state = {"scan": {"time": 1797000000, "ok": True, "message": "26 transponders locked"}}
	results = selftest.run(up.normalize({}), {}, state, transport, extra=[(selftest.OK, "image", "raw_channel: yes")],
		enigma_info=str(info), feed_conf=str(feed), space_paths=(str(tmp_path),))
	areas = [a for _, a, _ in results]
	for area in ("box", "image", "python", "plugin", "satellites.xml", "repository", "account", "space", "state", "feed"):
		assert area in areas
	text = selftest.format_results(results)
	assert "Vu+ Solo 4K" in text and "openATV 8.0.1" in text and "passes the checks: 60 satellites" in text
	assert "contributing scans is off" in text


def test_self_test_never_crashes_and_reports_failures(tmp_path):
	def transport(method, url, headers, body, timeout):
		raise OSError("no network")

	results = selftest.run(up.normalize({}), {}, {}, transport, contribute=True, enigma_info=str(tmp_path / "x"),
		feed_conf=str(tmp_path / "y"), space_paths=(str(tmp_path / "missing"),))
	assert any(r[0] == selftest.FAIL and r[1] == "repository" for r in results)
	assert any(r[1] == "account" for r in results)
	assert any(r[0] == selftest.WARN and r[1] == "feed" for r in results)


def test_self_test_names_the_token_hint_once():
	"""A 404 without a token: the message of the tool already says that only a public repository can be read; the
	self-test added the same words again, so the report showed them twice in a row."""
	def transport(method, url, headers, body, timeout):
		return 404, b""

	results = selftest.repository(up.normalize({}), transport=transport)
	assert results[0][0] == selftest.FAIL
	assert results[0][2].count("without a token only a public repository can be read") == 1


def test_self_test_summary_counts_in_singular_and_plural():
	one = [(selftest.OK, "a", "x"), (selftest.WARN, "b", "y"), (selftest.FAIL, "c", "z")]
	assert selftest.summary(one) == "1 OK, 1 warning, 1 failure"
	assert selftest.summary(one + one) == "2 OK, 2 warnings, 2 failures"
	assert selftest.summary([]) == "0 OK, 0 warnings, 0 failures"
	report = selftest.report_markdown(one)
	assert layout.report_preview(report).startswith("1 OK, 1 warning, 1 failure\n")


def test_self_test_a_missing_token_is_a_warning_and_a_bad_one_a_failure():
	"""Contribute scans on without a token (not connected yet, or removed with the package): the lists still work, so a
	warning. A token that GitHub refuses, or that can not be one, is a failure."""
	def refused(method, url, headers, body, timeout):
		return 401, b"{}"

	ready = {"region": "NL", "name": "testbox"}
	assert "token is missing" in up.settings_problem(up.normalize(ready))  # nothing else is missing
	missing = selftest.token(up.normalize(ready), refused)
	assert [r[:2] for r in missing] == [(selftest.WARN, "account")]
	assert "the access token is missing" in missing[0][2]
	assert selftest.token(up.normalize(dict(ready, token="github_pat_x y")), refused)[0][0] == selftest.FAIL
	assert selftest.token(up.normalize(dict(ready, token="github_pat_abc")), refused)[0][0] == selftest.FAIL
	no_country = selftest.token(up.normalize({"name": "testbox"}), refused)
	assert no_country[0][0] == selftest.FAIL  # another setting is wrong: still a failure


def test_self_test_warns_when_sync_fork_lacks_the_workflow_permission(monkeypatch):
	"""Update my fork automatically on, token without "workflow": a WARN with the advice, not a failure."""
	lines = [(True, "token accepted (user anna)"), (up.WARN, "Update my fork automatically is on, but the token has no workflow permission"),
		(None, "fine-grained token: whether it may change workflow files is unknown")]
	monkeypatch.setattr(up, "test_connection", lambda s, transport=None: (True, lines))
	results = selftest.token(up.normalize({"sync_fork": True}))
	assert [r[0] for r in results] == [selftest.OK, selftest.WARN, selftest.INFO]
	assert "no workflow permission" in results[1][2]


def test_report_is_scrubbed(tmp_path):
	results = [(selftest.FAIL, "repository", "could not reach http://10.20.30.5:8080 with ghp_" + "z" * 36)]
	text = selftest.report_markdown(results)
	assert "10.20.30.5" not in text and "z" * 36 not in text and "## Self-test" in text
	path = selftest.write_report(text, str(tmp_path / "r.txt"))
	assert Path(path).read_text() == text


def test_cli_self_test_and_report_without_settings(tmp_path, monkeypatch):
	def transport(method, url, headers, body, timeout):
		return 200, sat_xml()

	monkeypatch.setenv("CHANNELLISTSUPDATE_RUN", str(tmp_path / "run"))
	out = []
	code = up.main(["--config", str(tmp_path / "none.conf"), "--self-test"], transport, out.append)
	assert code in (0, 1) and any("repository" in line for line in out)
	out = []
	up.main(["--config", str(tmp_path / "none.conf"), "--report"], transport, out.append)
	assert any(line.startswith("open a new issue: https://github.com/") for line in out)


# --- what's new -------------------------------------------------------------------------------------------------

CHANGES = {"generated": "2026-12-13", "summary": "3 transponders added, 1 removed",
	"satellites": [{"position": 192, "name": "19.2E Astra", "added": 2, "removed": 1, "changed": 0,
		"lines": ["+ 10773 H 22000", "- 11001 V 27500"]}, {"position": 235, "name": "23.5E", "added": 1}]}


def test_changes_parse_and_details():
	c = changes.parse(json.dumps(CHANGES).encode())
	assert changes.has_changes(c)
	assert changes.summary_line(c) == "transponders: 3 new, 1 removed, 0 changed on 2 satellites (13-12)"
	lines = changes.details(c)
	assert "19.2E Astra: 2 added, 1 removed" in lines and "  + 10773 H 22000" in lines and "23.5E: 1 added" in lines


@pytest.mark.parametrize("data", [None, b"", b"not json", b"[]", b'{"satellites": "x"}', b"{}", b"x" * (changes.MAX_BYTES + 1)],
	ids=["none", "empty", "not-json", "list", "wrong-type", "object", "too-large"])  # short ids, also with the pytest of Python 3.9
def test_changes_tolerates_anything(data):
	assert changes.parse(data) is None
	assert changes.details(None) and changes.summary_line(None) == "" and not changes.has_changes(None)


def test_changes_partial_fields_and_own_summary():
	c = changes.parse(json.dumps({"satellites": [{"name": "X", "added": "many", "lines": [1, None, "ok"]}, 5]}).encode())
	assert c["satellites"][0]["added"] == 0 and c["satellites"][0]["lines"] == ["1", "ok"]
	assert "on 1 satellites" in c["summary"]


def test_changes_save_and_load(tmp_path):
	"""The plugin reads no changes file of the results branch itself (the tool saves satellites-changes.json); it only
	loads the saved copy."""
	assert not hasattr(changes, "download") and not hasattr(changes, "source_of")
	c = changes.parse(json.dumps(CHANGES).encode())
	assert changes.parse(b"x" * (changes.MAX_BYTES + 1)) is None
	changes.save(c, str(tmp_path / "c.json"))
	assert changes.load(str(tmp_path / "c.json")) == c
	assert changes.load(str(tmp_path / "missing.json")) is None


def test_the_qr_link_is_short_and_the_code_stays_coarse():
	"""The QR code of a 1500-character link could not be read from a 1280x720 TV screen."""
	import qrcodegen
	results = [(selftest.INFO, "image", "openATV 8.0.1 on vusolo4k, Python 3.12, plugin 1.0")]
	results += [(selftest.WARN, "tuners", "tuner %d: something long that goes on and on and on %s" % (n, "x" * 80)) for n in range(10)]
	results += [(selftest.FAIL, "repository", "kevinrossnl/dvb-tuning not reachable: timed out")]
	results += [(selftest.OK, "feed", "ok")] * 20
	url = selftest.qr_issue_url("kevinrossnl/dvb-tuning", "Receiver problem: openATV 8.0.1 on vusolo4k", results)
	assert len(url) <= selftest.QR_URL_LIMIT < 600
	q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
	assert "phone page" in q["report"][0] and "openATV 8.0.1" in q["image"][0]
	assert qrcodegen.QrCode.encode_text(url, qrcodegen.QrCode.Ecc.LOW).get_version() <= 15


def test_changes_of_the_generator_count_new_transponders():
	"""The generator writes "new"; the plugin read only "added", so the counts were always 0."""
	c = changes.parse(json.dumps({"generated": "2026-12-13 14:35 UTC", "summary": "1 satellite changed",
		"satellites": [{"position": 192, "name": "Astra 19.2E", "new": 2, "removed": 1, "changed": 0, "lines": ["New: 10773 H"]}]}).encode())
	assert c["satellites"][0]["added"] == 2
	assert "Astra 19.2E: 2 added, 1 removed" in changes.details(c)
	# built from the numbers on the box (translated), not the English summary of the file
	assert changes.summary_line(c) == "transponders: 2 new, 1 removed, 0 changed on 1 satellite (13-12)"


def test_first_installation_note_is_shown_as_whats_new():
	c = changes.parse(json.dumps({"generated": "", "satellites": [],
		"summary": "replaces the satellites.xml that came with the box (212 satellites, 3337 transponders)"}).encode())
	assert changes.has_changes(c)
	assert changes.summary_line(c).startswith("replaces the satellites.xml that came with the box")


# --- findings of the test on a box ------------------------------------------------------------------------------

def test_titles_and_question():
	assert layout.FIRST_QUESTION.startswith("Welcome! ")
	assert dict(layout.SCREENS)["scan"] != "Scan"  # enigma2 translated the plain word in the title


def test_only_used_colour_buttons():
	assert layout.used_colors("main") == ["red", "green"]
	assert layout.used_colors("contribute") == ["red", "green", "yellow", "blue"]
	assert layout.used_colors("advanced") == ["red", "green"]


def test_headings_are_skipped():
	kinds = [kind for kind, key, label in layout.rows("advanced", values())]
	assert kinds[0] == "header"
	first = layout.first_selectable(kinds)
	assert first == 1 and kinds[first] == "field"
	i = first
	seen = []
	for _ in range(len(kinds) * 2):
		i = layout.next_selectable(kinds, i, 1)
		assert kinds[i] not in layout.SKIP
		seen.append(i)
	assert set(seen) == {n for n, k in enumerate(kinds) if k not in layout.SKIP}
	assert layout.next_selectable(kinds, first, -1) == max(n for n, k in enumerate(kinds) if k not in layout.SKIP)  # wraps
	assert layout.next_selectable(["header"], 0, 1) == 0 and layout.first_selectable([]) == 0


def test_unknown_functions_are_information_not_warnings():
	assert selftest.feature_status(True) == selftest.OK
	assert selftest.feature_status(False) == selftest.FAIL
	assert selftest.feature_status(None) == selftest.INFO


# --- findings of the multiboot test (OpenPLi, OpenViX) -------------------------------------------------------------

def nl_translation(tmp_path):
	import po_tools
	import i18n
	path = tmp_path / "nl" / "LC_MESSAGES"
	path.mkdir(parents=True)
	with open(po_tools.po_path("nl"), encoding="utf-8") as f:
		(path / (po_tools.DOMAIN + ".mo")).write_bytes(po_tools.compile_mo(po_tools.parse_po(f.read())))
	assert i18n.set_language("nl_NL", str(tmp_path))
	return i18n


def test_whats_new_summary_is_built_from_the_numbers(tmp_path):
	"""The line "New: replaces the satellites.xml that came with the box (...)" was English on a Dutch box: it came from changes.json."""
	first = {"generated": "2026-12-13", "satellites": [], "replaces_image": True, "total_satellites": 209,
		"total_transponders": 3318, "summary": "replaces the satellites.xml that came with the box (209 satellites, 3318 transponders)"}
	counts = {"generated": "2026-12-14 03:00 UTC", "summary": "2 satellites changed: ...", "first_version": False,
		"counts": {"satellites": 2, "new_transponders": 3, "removed_transponders": 1, "changed_transponders": 4,
			"new_satellites": 1, "removed_satellites": 0}, "satellites": []}
	none = dict(counts, counts={k: 0 for k in changes.COUNT_KEYS}, summary="No changes.")
	old = {"generated": "2026-12-01", "summary": "an old file without numbers", "satellites": []}
	parse = lambda d: changes.parse(json.dumps(d).encode())
	assert changes.summary_line(parse(first)) == "replaces the satellites.xml that came with the box (209 satellites, 3318 transponders) (13-12)"
	assert changes.has_changes(parse(first))
	assert changes.summary_line(parse(counts)) == ("satellites: 1 new, 0 removed; transponders: 3 new, 1 removed, 4 changed on 2 "
		"satellites (14-12)")
	assert changes.summary_text(parse(none)) == "no changes"
	assert changes.summary_line(parse(old)) == "an old file without numbers (01-12)"  # fallback: the English text
	repo_first = {"generated": "x", "summary": "First version: 2 satellites, 9 transponders.", "first_version": True,
		"counts": {k: 0 for k in changes.COUNT_KEYS}, "satellites": []}
	assert changes.summary_text(parse(repo_first)).startswith("First version")  # no usable numbers: the file's text
	i18n = nl_translation(tmp_path)
	try:
		assert changes.summary_line(parse(first)) == "vervangt de satellites.xml die bij de box hoort (209 satellieten, 3318 transponders) (13-12)"
		assert changes.summary_text(parse(counts)) == ("satellieten: 1 nieuw, 0 verwijderd; transponders: 3 nieuw, 1 verwijderd, "
			"4 gewijzigd op 2 satellieten")
		assert changes.summary_text(parse(none)) == "geen wijzigingen"
	finally:
		i18n.set_language(None)


def test_the_first_installation_saves_the_numbers(tmp_path):
	up = sys.modules.get("channel_lists_update")
	if up is None:
		import channel_lists_update as up
	path = str(tmp_path / "changes.json")
	data = up.save_changes(up.normalize({}), None, None, {"first": True, "created": "2026-12-13", "satellites": 209, "transponders": 3318}, path)
	assert data["replaces_image"] is True and data["total_satellites"] == 209 and data["total_transponders"] == 3318
	assert changes.summary_text(changes.load(path)) == "replaces the satellites.xml that came with the box (209 satellites, 3318 transponders)"


def test_a_private_or_missing_repository_gives_a_short_translated_reason(tmp_path):
	message = ("satellites.xml: not found (404): check the owner and repository, and that the token can see "
		"kevinrossnl/dvb-tuning.")
	line = layout.result_line(False, message, token=False)
	assert line == "Failed: repository not found or private (without a token only a public repository can be read)"
	assert not line.endswith("...")
	assert "the token cannot read it" in layout.result_line(False, message, token=True)
	assert "(401)" in layout.result_line(False, "the server did not accept the access token (401). Check the token.")
	assert "network" in layout.result_line(False, "could not reach https://api.github.com: timed out")
	other = layout.result_line(False, "something else went wrong " + "x " * 70)
	assert other == "Failed (details in the self-test)"  # never cut in half
	i18n = nl_translation(tmp_path)
	try:
		assert layout.result_line(False, message) == ("Mislukt: repository niet gevonden of privé (zonder token kan alleen een "
			"openbaar repository gelezen worden)")
	finally:
		i18n.set_language(None)
	plugin = open(os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate", "plugin.py"), encoding="utf-8").read()
	assert 'layout.result_line(ok, message, token=bool(self.c.token.value), outcome=outcome)' in plugin


def test_the_list_has_its_own_font_scaled_for_the_skin():
	"""OpenPLi (PLi-HD) and OpenViX drew the list of the setup screens with about 16 px rows: its own font and item
	height, the size OpenATV's skins use, scaled like the rest of the screen (times 1.5 on full HD)."""
	assert layout.list_style(1.0) == 'font="Regular;19" secondfont="Regular;19" itemHeight="25"'
	assert layout.list_style(1.5) == 'font="Regular;28" secondfont="Regular;28" itemHeight="37"'
	plugin = open(os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate", "plugin.py"), encoding="utf-8").read()
	block = plugin[plugin.index("def skin("):plugin.index("def header_text(")]
	assert '<widget name="config" position="%d,%d" size="%d,%d" %s scrollbarMode="showOnDemand" />' in block
	assert "layout.list_style(f)" in block
	# the list (330 px high on 1280x720) still shows a full screen of rows
	assert 330 // layout.LIST_STYLE["item_height"] >= 12


def cmdline(tmp_path, text):
	path = tmp_path / "cmdline"
	path.write_text(text + "\n")
	return str(path)


def test_the_self_test_says_in_which_multiboot_slot_it_runs(tmp_path):
	kexec = "console=ttyS0,115200n8 root=/dev/mmcblk0p4 rootsubdir=linuxrootfs%d kernel=/dev/mmcblk0p1 rw rootwait kexec=1 brcm_cma=520M@248M"
	none_dir = str(tmp_path / "noboot")
	assert selftest.multiboot(cmdline(tmp_path, kexec % 2), (none_dir,)) == [(selftest.INFO, "multiboot", "kexec, slot 2")]
	assert selftest.multiboot(cmdline(tmp_path, kexec % 0), (none_dir,))[0][2] == "kexec, slot 0 (root image)"
	assert selftest.multiboot(cmdline(tmp_path, "root=/dev/mmcblk0p4 kexec=1 rw"), (none_dir,))[0][2] == "kexec, slot unknown"
	assert selftest.multiboot(cmdline(tmp_path, "root=/dev/mmcblk0p7 rootsubdir=linuxrootfs3 rw"), (none_dir,))[0][2] == "rootsubdir, slot 3"
	assert selftest.multiboot(cmdline(tmp_path, "console=ttyS0 root=/dev/mmcblk0p7 rw"), (none_dir,))[0][2] == "none"
	assert selftest.multiboot(str(tmp_path / "missing"), (none_dir,))[0][2] == "none"
	# boxes that pick a partition with STARTUP files (no kexec, no rootsubdir)
	boot = tmp_path / "boot"
	boot.mkdir()
	(boot / "STARTUP").write_text("boot emmcflash0.kernel2 'root=/dev/mmcblk0p5 rw rootwait'\n")
	for n, part in ((1, 3), (2, 5), (3, 7)):
		(boot / ("STARTUP_%d" % n)).write_text("boot emmcflash0.kernel%d 'root=/dev/mmcblk0p%d rw rootwait'\n" % (n, part))
	(boot / "STARTUP_RECOVERY").write_text("boot emmcflash0.kernel1 'root=/dev/mmcblk0p3 rw rootwait'\n")
	assert selftest.multiboot(cmdline(tmp_path, "console=ttyS0 root=/dev/mmcblk0p5 rw rootwait"), (str(boot),))[0][2] == "STARTUP, slot 2"
	assert selftest.multiboot(cmdline(tmp_path, "console=ttyS0 root=/dev/sda1 rw"), (str(boot),))[0][2] == "STARTUP, slot unknown"
	# a kexec box in a slot also has the STARTUP files on /boot: the command line decides
	assert selftest.multiboot(cmdline(tmp_path, kexec % 1), (str(boot),))[0][2] == "kexec, slot 1"


def test_the_multiboot_line_is_in_the_report_without_device_names(tmp_path):
	class NoNetwork:
		def __call__(self, *a, **kw):
			raise OSError("no network in the tests")
	results = selftest.run(up_module().normalize({}), {}, {}, NoNetwork(), enigma_info=str(tmp_path / "x"), issue=str(tmp_path / "y"),
		feed_conf=str(tmp_path / "z"), space_paths=(str(tmp_path),),
		cmdline=cmdline(tmp_path, "root=/dev/mmcblk0p4 rootsubdir=linuxrootfs1 kexec=1"), startup_dirs=(str(tmp_path / "none"),))
	assert (selftest.INFO, "multiboot", "kexec, slot 1") in results
	report = selftest.report_markdown(results)
	assert "INFO  multiboot: kexec, slot 1" in report and "mmcblk" not in report and "linuxrootfs" not in report


def up_module():
	up = sys.modules.get("channel_lists_update")
	if up is None:
		import channel_lists_update as up
	return up


def test_self_test_tries_the_download_of_cables_and_terrestrial_with_such_a_tuner():
	"""As for satellites.xml: cables.xml / terrestrial.xml downloaded (checked against SHA256SUMS) and the checks of the
	box run on them, only for the tuners of the box."""
	import hashlib
	nets = "".join('\t<cable name="Testnetz %02d" flags="9">\n\t\t<transponder frequency="306000" symbol_rate="6900000" '
		'fec_inner="0" modulation="5" />\n\t</cable>\n' % n for n in range(12))
	cab = ('<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n%s</cables>\n' % nets).encode()
	sums = ("%s  cables.xml\n" % hashlib.sha256(cab).hexdigest()).encode()

	def transport(method, url, headers, body, timeout):
		if url.endswith("/SHA256SUMS"):
			return 200, sums
		return (200, cab) if url.endswith("/cables.xml") else (404, b"{}")

	out = selftest.network_repository(up.normalize({}), None, transport, tuners={"satellite", "cable"}, current={"cables": None})
	assert out == [(selftest.OK, "repository", "cables.xml downloaded and checked against SHA256SUMS: 12 providers, 12 transponders")]
	assert selftest.network_repository(up.normalize({}), None, transport, tuners={"satellite"}) == []
	out = selftest.network_repository(up.normalize({}), None, transport, tuners={"terrestrial"}, current={"terrestrial": None})
	assert out[0][0] == selftest.FAIL and out[0][2].startswith("terrestrial.xml: ")
	broken = lambda m, u, h, b, t: (200, b"x") if u.endswith("/SHA256SUMS") else (200, cab)
	out = selftest.network_repository(up.normalize({}), None, broken, tuners={"cable"}, current={"cables": None})
	assert out[0][0] == selftest.FAIL and "SHA256SUMS" in out[0][2]
	assert "network_repository" in open(selftest.__file__).read().split("def run(", 1)[1]


def test_self_test_warns_about_a_deviation_only_against_a_list_of_this_project(tmp_path, monkeypatch):
	"""As the update: the image's own cables.xml (older provider names) gives no warning, a list that this project
	installed does."""
	import hashlib
	uploader = selftest.uploader
	net = lambda n: ('<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n%s</cables>\n' % "".join(
		'\t<cable name="Net %02d" flags="9">\n\t\t<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" '
		'modulation="5" />\n\t</cable>\n' % i for i in range(n))).encode()
	cab, box = net(12), net(40)
	sums = ("%s  cables.xml\n" % hashlib.sha256(cab).hexdigest()).encode()
	transport = lambda m, url, h, b, t: (200, sums) if url.endswith("/SHA256SUMS") else (200, cab)
	target, state = tmp_path / "cables.xml", tmp_path / "state.json"
	monkeypatch.setattr(uploader, "network_target", lambda kind: str(target))
	monkeypatch.setattr(uploader, "network_image", lambda kind: str(tmp_path / "image-cables.xml"))
	monkeypatch.setattr(uploader, "SAT_STATE", str(state))
	(tmp_path / "image-cables.xml").write_bytes(box)
	run = lambda: selftest.network_repository(up.normalize({}), None, transport, tuners={"cable"})
	assert [r[0] for r in run()] == [selftest.OK]  # only the image's file
	target.write_bytes(box)
	assert [r[0] for r in run()] == [selftest.OK]  # a file of the user's own
	state.write_text(json.dumps({"cables": {"installed_sha": hashlib.sha1(box).hexdigest()}}))
	out = run()
	assert out[-1][0] == selftest.WARN and "differs a lot" in out[-1][2]


def test_self_test_compares_the_download_only_with_a_list_of_all_positions_or_countries(tmp_path, monkeypatch):
	"""The self-test downloads the full satellites.xml and cables.xml. A box with a chosen list ("My positions", a few
	countries) holds a smaller list on purpose: as the update (same_selection), no warning then. A list of all
	positions installed by this project still gets the warning when the download differs a lot."""
	import hashlib
	uploader = selftest.uploader
	target, state = tmp_path / "satellites.xml", tmp_path / "state.json"
	monkeypatch.setattr(uploader, "SATELLITES", str(target))
	monkeypatch.setattr(uploader, "SAT_STATE", str(state))
	box = sat_xml(3)  # 3 transponders on the box, 60 in the download: "more than twice"
	target.write_bytes(box)
	sha = hashlib.sha1(box).hexdigest()
	run = lambda: selftest.repository(up.normalize({}), transport=lambda m, u, h, b, t: (200, sat_xml()))
	state.write_text(json.dumps({"satellites": {"installed_sha": sha, "selection": "13.0e,19.2e,28.2e"}}))
	assert [r[0] for r in run()] == [selftest.OK, selftest.OK]
	for entry in ({"installed_sha": sha, "selection": "all"}, {"installed_sha": sha}):
		state.write_text(json.dumps({"satellites": entry}))
		out = run()
		assert out[-1][0] == selftest.WARN and "more than twice" in out[-1][2], out
	net = lambda n: ('<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n%s</cables>\n' % "".join(
		'\t<cable name="Net %02d" flags="9">\n\t\t<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" '
		'modulation="5" />\n\t</cable>\n' % i for i in range(n))).encode()
	cab, mine = net(12), net(40)
	sums = ("%s  cables.xml\n" % hashlib.sha256(cab).hexdigest()).encode()
	transport = lambda m, url, h, b, t: (200, sums) if url.endswith("/SHA256SUMS") else (200, cab)
	cables = tmp_path / "cables.xml"
	cables.write_bytes(mine)
	monkeypatch.setattr(uploader, "network_target", lambda kind: str(cables))
	run = lambda: selftest.network_repository(up.normalize({}), None, transport, tuners={"cable"})
	state.write_text(json.dumps({"cables": {"installed_sha": hashlib.sha1(mine).hexdigest(), "selection": "de"}}))
	assert [r[0] for r in run()] == [selftest.OK]
	state.write_text(json.dumps({"cables": {"installed_sha": hashlib.sha1(mine).hexdigest(), "selection": "all"}}))
	assert run()[-1][0] == selftest.WARN
