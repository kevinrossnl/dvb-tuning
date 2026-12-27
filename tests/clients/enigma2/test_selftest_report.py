"""The self-test runs by itself and problems reach the project: the stable JSON of --self-test --json, the
issue form receiver-problem.yml that the links fill in, the lengths of the links and the QR code, the scrubbing of
every field, the setting "Report problems" (off: no notice) and the self-test after every update."""
import json
import os
import urllib.parse
from pathlib import Path

import pytest
import yaml

from test_screen_names import openatv7  # noqa: F401  (fixture)
from test_user_first import ROOT, sat_xml, selftest, up

M = up.Message
N_ = up.N_
TOKEN = "ghp_" + "Q" * 36
PRIVATE = (TOKEN, "Q" * 36, "10.20.30.40", "fe80::1:2:3:4", "00:1d:ec:0a:bb:cc", "vusolo4k.fritz.box", "box1.lan",
	"SN12345XYZ", "Example-Test1")


def leaky_results():
	"""A result in every area that feeds a form field holds something private."""
	return [
		(selftest.INFO, "box", M("%(value)s", value="Vu+ Solo4K serial: SN12345XYZ at 10.20.30.40")),
		(selftest.INFO, "image", M("%(value)s", value="openATV 8.0.1 on vusolo4k.fritz.box mac 00:1d:ec:0a:bb:cc")),
		(selftest.OK, "python", M("%(value)s", value="3.12.1 fe80::1:2:3:4")),
		(selftest.INFO, "plugin", M(N_("version %(version)s"), version="1.0+git1234567 box1.lan")),
		(selftest.OK, "account", M(N_("token accepted (user %(user)s, written as contributor)"), user="Example-Test1")),
		(selftest.FAIL, "repository", M("%(repo)s: %(error)s%(hint)s", repo="kevinrossnl/dvb-tuning",
			error="could not reach http://10.20.30.40:8080 with " + TOKEN, hint="")),
		(selftest.WARN, "space", M(N_("%(path)s: %(free)d MB free"), path="/tmp", free=3)),
	]


def query(url):
	return urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)


def assert_clean(text):
	for secret in PRIVATE:
		assert secret not in text, secret


# --- JSON ---------------------------------------------------------------------------------------------------------

def test_json_has_the_documented_format():
	data = selftest.to_json(leaky_results(), up.normalize({"token": TOKEN}), trigger="update", now=0)
	assert data["format"] == "channel-lists-update-selftest" and data["version"] == 1
	assert data["created"] == "1970-01-01T00:00:00Z" and data["trigger"] == "update"
	assert set(data) == {"format", "version", "created", "trigger", "plugin", "python", "image", "box", "status",
		"counts", "areas", "results"}
	assert data["status"] == "FAIL" and data["counts"] == {"OK": 2, "WARN": 1, "FAIL": 1, "INFO": 3}
	assert data["areas"]["repository"] == "FAIL" and data["areas"]["space"] == "WARN" and data["areas"]["box"] == "INFO"
	assert [set(r) for r in data["results"]] == [{"status", "area", "text", "key"}] * 7
	assert data["python"].startswith("3.12.1") and data["plugin"].startswith("1.0+git1234567")
	assert_clean(json.dumps(data))
	assert selftest.to_json([], trigger="nonsense")["trigger"] == "cli"
	assert selftest.to_json([(selftest.OK, "feed", "x"), (selftest.INFO, "box", "y")])["status"] == "OK"


def test_the_key_names_the_kind_of_a_failure_not_its_values():
	a = selftest.result_key("repository", M("%(file)s: %(error)s", file="cables.xml", error="HTTP 404"))
	b = selftest.result_key("space", M(N_("%(path)s: %(free)d MB free"), path="/tmp", free=3))
	c = selftest.result_key("space", M(N_("%(path)s: %(free)d MB free"), path="/etc/enigma2", free=1))
	assert b == c == "space: %(path)s: %(free)d MB free"
	assert a == "repository: " + selftest.scrub("cables.xml: HTTP #").replace("404", "#")
	plain = selftest.result_key("clock", "the clock is 1970-01-01 at 10.20.30.1")
	assert "10.20.30.1" not in plain and "#" in plain


def test_failures_once_per_key():
	data = selftest.to_json([(selftest.FAIL, "space", M(N_("%(path)s: %(free)d MB free"), path=p, free=1)) for p in ("/a", "/b")]
		+ [(selftest.WARN, "feed", "x")])
	assert [k for k, _a, _t in selftest.failures(data)] == ["space: %(path)s: %(free)d MB free"]
	assert selftest.failures(None) == [] and selftest.failures({}) == []


def test_json_is_saved_privately_and_read_back(tmp_path):
	data = selftest.to_json(leaky_results())
	path = selftest.write_json(data, str(tmp_path / "selftest.json"))
	assert oct(os.stat(path).st_mode & 0o777) == "0o600"
	assert selftest.load_json(path) == data
	(tmp_path / "other.json").write_text('{"format": "something else"}')
	assert selftest.load_json(str(tmp_path / "other.json")) is None
	assert selftest.load_json(str(tmp_path / "missing.json")) is None


@pytest.mark.parametrize("flag", ["--self-test", "--selftest"])
def test_cli_json_and_exit_code(tmp_path, monkeypatch, flag):
	monkeypatch.setenv("CHANNELLISTSUPDATE_RUN", str(tmp_path / "run"))
	conf = tmp_path / "none.conf"

	def broken(method, url, headers, body, timeout):
		raise up.UploadError("could not reach http://10.20.30.40 with " + TOKEN)

	out = []
	assert up.main(["--config", str(conf), flag, "--json"], broken, out.append) == 1
	data = json.loads("\n".join(out))
	assert data["status"] == "FAIL" and data["counts"]["FAIL"] >= 1 and data["trigger"] == "cli"
	assert_clean("\n".join(out))
	saved = json.loads((tmp_path / "run" / "selftest-cli.json").read_text())
	assert saved == data
	# the file of the plugin's own self-test (after an update, by hand) stays its own: a waiting notice reads it
	assert not (tmp_path / "run" / "selftest.json").exists()

	def fine(method, url, headers, body, timeout):
		return 200, sat_xml()

	out = []
	code = up.main(["--config", str(conf), "--json"], fine, out.append)  # --json alone is the self-test too
	data = json.loads("\n".join(out))
	assert code == (1 if data["counts"]["FAIL"] else 0)
	assert data["areas"]["repository"] == "OK"


# --- issue form ---------------------------------------------------------------------------------------------------

FORM = ROOT / ".github" / "ISSUE_TEMPLATE" / "receiver-problem.yml"


def test_the_issue_form_has_the_fields_the_plugin_fills_in():
	assert not (ROOT / ".github" / "ISSUE_TEMPLATE" / "receiver-problem.md").exists()
	form = yaml.safe_load(FORM.read_text())
	assert selftest.ISSUE_TEMPLATE == FORM.name
	assert form["labels"] == ["receiver"] and form["name"] and form["description"] and form["title"].startswith("Receiver problem")
	ids = [b["id"] for b in form["body"] if b["type"] != "markdown"]
	assert tuple(ids) == selftest.FORM_FIELDS
	types = {b["id"]: b["type"] for b in form["body"] if "id" in b}
	assert types["report"] == types["what-happened"] == "textarea" and types["image"] == "input"
	assert next(b for b in form["body"] if b.get("id") == "report")["attributes"]["render"] == "text"
	config = yaml.safe_load((FORM.parent / "config.yml").read_text())
	assert any("test-and-report.md" in c["url"] for c in config["contact_links"])


def test_the_link_fills_in_every_field():
	fields = selftest.report_fields(leaky_results(), up.normalize({"token": TOKEN}), "the update failed")
	assert set(fields) == set(selftest.FORM_FIELDS)
	url = selftest.issue_url("kevinrossnl/dvb-tuning", "Receiver problem: openATV", fields)
	q = query(url)
	assert q["template"] == ["receiver-problem.yml"] and q["title"] == ["Receiver problem: openATV"]
	assert q["what-happened"] == ["the update failed"] and "FAIL  repository" in q["report"][0]
	assert q["box"][0].startswith("Vu+ Solo4K") and q["image"][0].startswith("openATV 8.0.1")
	assert "body" not in q  # an issue form ignores body


@pytest.mark.parametrize("field", ["image", "box", "plugin-version", "python", "what-happened", "report"])
def test_every_field_is_scrubbed(field):
	s = up.normalize({"token": TOKEN})
	fields = selftest.report_fields(leaky_results(), s, "my box box1.lan at 10.20.30.40, " + TOKEN)
	assert_clean(fields[field])
	assert_clean(selftest.issue_url("kevinrossnl/dvb-tuning", "t", fields))
	assert_clean(selftest.qr_issue_url("kevinrossnl/dvb-tuning", "t", leaky_results(), s))


def test_a_long_report_is_shortened_to_the_limit_with_a_note():
	results = leaky_results() + [(selftest.INFO, "tuners", "tuner %d: %s" % (n, "x" * 200)) for n in range(80)]
	fields = selftest.report_fields(results, description="y" * 9000)
	url = selftest.issue_url("kevinrossnl/dvb-tuning", "Receiver problem", fields)
	assert len(url) <= selftest.URL_LIMIT == 6000
	q = query(url)
	assert "shortened" in q["report"][0] and q["report"][0].startswith("INFO  box")
	assert q["image"] and q["box"] and q["python"]
	for limit in (200, 600, 1500):
		assert len(selftest.issue_url("kevinrossnl/dvb-tuning", "Receiver problem " * 20, fields, limit=limit)) <= limit


def test_the_qr_codes_stay_readable():
	import qrcodegen
	import webconfig
	results = leaky_results() + [(selftest.WARN, "tuners", "tuner %d: %s" % (n, "x" * 150)) for n in range(12)]
	url = selftest.qr_issue_url("kevinrossnl/dvb-tuning", "Receiver problem: " + "openATV 8.0.1 " * 10, results)
	assert len(url) <= selftest.QR_URL_LIMIT
	assert query(url)["template"] == ["receiver-problem.yml"] and "phone page" in query(url)["report"][0]
	assert qrcodegen.QrCode.encode_text(url, qrcodegen.QrCode.Ecc.LOW).get_version() <= 15
	# the phone page on the box, the first choice of the report screen: a short local address
	phone = webconfig.page_url("10.20.30.40", 80, "k" * 32) + "&report=1"
	assert len(phone) < 100 and qrcodegen.QrCode.encode_text(phone, qrcodegen.QrCode.Ecc.LOW).get_version() <= 6


# --- the notice after an update -----------------------------------------------------------------------------------

def failed(*areas):
	return selftest.to_json([(selftest.FAIL, a, M(N_("%(path)s: %(free)d MB free"), path="/x", free=1)) for a in areas]
		+ [(selftest.OK, "feed", "ok")])


def test_setting_off_means_no_notice():
	assert selftest.report_notice(False, failed("space"), None) == (False, [])
	assert selftest.report_notice(False, failed("space"), ["old"]) == (False, ["old"])


def test_one_notice_per_set_of_failures():
	show, keys = selftest.report_notice(True, failed("space"), None)
	assert show and keys == ["space: %(path)s: %(free)d MB free"]
	assert selftest.report_notice(True, failed("space"), keys) == (False, keys)  # the next update: not again
	show2, keys2 = selftest.report_notice(True, failed("space", "clock"), keys)  # a new failure: shown
	assert show2 and len(keys2) == 2
	assert selftest.report_notice(True, failed(), keys2) == (False, [])  # all well: forgotten
	assert selftest.report_notice(True, failed("space"), [])[0]  # the same failure later: shown again


# --- the plugin: the self-test after every update ------------------------------------------------------------------

@pytest.fixture
def plugin(monkeypatch, tmp_path):
	from test_compat import full_enigma, load_plugin, standby_stand_ins
	from test_plugin_network_files import Now
	p = load_plugin(monkeypatch, full_enigma())
	standby, notifications, _calls = standby_stand_ins(monkeypatch, p, tmp_path)
	monkeypatch.setattr(p.threads, "deferToThread", Now, raising=False)
	monkeypatch.setenv("CHANNELLISTSUPDATE_RUN", str(tmp_path / "run"))
	monkeypatch.setattr(p, "selftest_facts", lambda: [])
	monkeypatch.setattr(p, "run_selftest", lambda facts: (leaky_results(), up.normalize({"token": TOKEN})))
	p.test_conf = {}
	monkeypatch.setattr(p, "read_conf", lambda: (up.normalize({"token": TOKEN}), {"satellites": dict(p.test_conf)}))
	opened = []
	notifications.AddNotification = lambda screen, *args, **kw: opened.append((screen, args))
	p.test_opened, p.test_standby = opened, standby
	return p


def state(p):
	return json.loads(Path(p.STATE_FILE).read_text())


def test_after_an_update_the_self_test_runs_later_and_saves_its_json(plugin, tmp_path):
	plugin.selftest_after_update()
	assert plugin.SELFTEST_PENDING in state(plugin)  # a GUI restart first: it runs after the next start
	timer = plugin._selftest_timer[0]
	assert timer.started == plugin.SELFTEST_DELAY_MS and timer.callback == [plugin.run_selftest_after_update]
	timer.fire()
	data = json.loads((tmp_path / "run" / "selftest.json").read_text())
	assert data["trigger"] == "update" and data["status"] == "FAIL"
	assert_clean(json.dumps(data))
	assert plugin.SELFTEST_PENDING not in state(plugin)
	assert plugin.test_opened == []  # "Report problems" is off by default: no notice


def test_report_problems_on_shows_one_notice_with_the_qr_code(plugin):
	plugin.test_conf = {"report_problems": "yes"}
	plugin.run_selftest_after_update()
	assert len(plugin.test_opened) == 1
	screen, (url, text, notice) = plugin.test_opened[0]
	assert screen is plugin.ReportScreen and notice == state(plugin)[plugin.SELFTEST_NOTICE]  # its keys
	assert url.startswith("https://github.com/kevinrossnl/dvb-tuning/issues/new?template=receiver-problem.yml")
	assert len(url) <= selftest.QR_URL_LIMIT and "FAIL" in text
	assert_clean(url + text)
	plugin.run_selftest_after_update()  # the same failure after the next update: no second notice
	assert len(plugin.test_opened) == 1
	plugin.report_notice_shown(notice)
	plugin.run_selftest_after_update()  # also not once it was shown
	assert len(plugin.test_opened) == 1


def test_in_standby_the_notice_waits_until_the_box_is_switched_on(plugin):
	plugin.test_conf = {"report_problems": "yes"}
	plugin.test_standby.inStandby = object()
	plugin.run_selftest_after_update()
	keys = state(plugin)[plugin.SELFTEST_NOTICE]
	assert plugin.test_opened == [] and keys and plugin.SELFTEST_NOTIFIED not in state(plugin)
	plugin.show_waiting_report_notice()  # still in standby: it keeps waiting
	assert plugin.test_opened == []
	plugin.test_standby.inStandby = None
	plugin.show_waiting_report_notice()
	assert len(plugin.test_opened) == 1 and plugin.test_opened[0][1][2] == keys
	plugin.show_waiting_report_notice()  # once
	assert len(plugin.test_opened) == 1
	plugin.report_notice_shown(keys)
	assert plugin.SELFTEST_NOTICE not in state(plugin) and state(plugin)[plugin.SELFTEST_NOTIFIED] == keys


def test_a_pending_self_test_runs_after_the_start(plugin):
	import time
	Path(plugin.STATE_FILE).write_text(json.dumps({plugin.SELFTEST_PENDING: int(time.time())}))
	plugin.selftest_if_pending()
	assert plugin._selftest_timer[0].started == plugin.SELFTEST_START_DELAY_MS
	Path(plugin.STATE_FILE).write_text(json.dumps({plugin.SELFTEST_PENDING: int(time.time()) - 3 * 86400}))
	plugin._selftest_timer[:] = []
	plugin.selftest_if_pending()  # too old: forgotten
	assert plugin._selftest_timer == []


def test_the_setting_is_saved_and_shown():
	import layout
	import webconfig
	assert layout.sat_settings({})["report_problems"] is False
	assert layout.sat_settings({"satellites": {"report_problems": "yes"}})["report_problems"] is True
	assert layout.sat_section(layout.sat_settings({"satellites": {"report_problems": "yes"}}))["report_problems"] == "yes"
	assert ("field", "sat_report", "Report problems") in layout.rows("advanced", {"web": True, "mode": "pr"})
	assert "sat_report" in layout.DESCRIPTIONS
	s, v = webconfig.typed_values(None, up.normalize({}), {"satellites": {"report_problems": "yes"}}, [])
	assert v["report_problems"] is True


# --- the notice is remembered only once it was shown -----------------------------------------------------------------

def gui_restart(p):
	"""What a GUI restart takes away: enigma2's notification queue and everything the plugin kept in memory."""
	p.test_opened[:] = []
	p._notice_queued[:] = []


def test_the_notice_comes_back_after_a_gui_restart_before_it_was_shown(plugin):
	plugin.test_conf = {"report_problems": "yes"}
	plugin.run_selftest_after_update()
	assert len(plugin.test_opened) == 1
	keys = plugin.test_opened[0][1][2]
	assert keys and plugin.SELFTEST_NOTIFIED not in state(plugin)  # queued, not shown yet: not remembered
	assert state(plugin)[plugin.SELFTEST_NOTICE] == keys
	plugin.run_selftest_after_update()  # another update before the InfoBar came: not queued twice
	assert len(plugin.test_opened) == 1
	gui_restart(plugin)
	plugin.show_waiting_report_notice()  # at the start
	assert len(plugin.test_opened) == 1 and plugin.test_opened[0][1][2] == keys
	plugin.report_notice_shown(keys)  # the report screen opened
	assert state(plugin)[plugin.SELFTEST_NOTIFIED] == keys and plugin.SELFTEST_NOTICE not in state(plugin)
	gui_restart(plugin)
	plugin.show_waiting_report_notice()
	plugin.run_selftest_after_update()  # the same failure: shown once, not again
	assert plugin.test_opened == []


def test_a_waiting_notice_without_its_self_test_is_dropped_and_shown_after_the_next_update(plugin, tmp_path):
	plugin.test_conf = {"report_problems": "yes"}
	plugin.run_selftest_after_update()
	gui_restart(plugin)
	(tmp_path / "run" / "selftest.json").unlink()  # a reboot empties /tmp
	plugin.show_waiting_report_notice()
	assert plugin.test_opened == [] and plugin.SELFTEST_NOTICE not in state(plugin)
	plugin.run_selftest_after_update()
	assert len(plugin.test_opened) == 1


def test_a_self_test_on_the_command_line_does_not_replace_the_one_of_a_waiting_notice(plugin, tmp_path):
	"""channel-lists-update --self-test --json wrote selftest.json too: a notice that waited (standby, GUI restart) then
	showed the self-test of the command line, without the lines of the image and the tuners. The command line has a file
	of its own."""
	plugin.test_conf = {"report_problems": "yes"}
	plugin.run_selftest_after_update()
	first = plugin.test_opened[0][1]
	gui_restart(plugin)

	def broken(method, url, headers, body, timeout):
		raise up.UploadError("no network")

	assert up.main(["--config", str(tmp_path / "none.conf"), "--self-test", "--json"], broken, lambda line: None) == 1
	plugin.show_waiting_report_notice()
	assert len(plugin.test_opened) == 1 and plugin.test_opened[0][1] == first


def test_the_report_screen_of_the_notice_remembers_its_keys_when_it_opens(openatv7, monkeypatch):  # noqa: F811
	shown = []
	monkeypatch.setattr(openatv7, "report_notice_shown", shown.append)
	screen = openatv7.ReportScreen(None, "https://example.org/", "text", notice=["key"])
	assert shown == []  # not before it is really on the screen
	for run in screen.onLayoutFinish:
		if getattr(run, "__name__", "") == "notice_shown":
			run()
	assert shown == [["key"]]


# --- the keys of selftest.json carry no account --------------------------------------------------------------------

def test_state_keys_carry_no_account_name():
	when = 1797000000
	results = [
		(selftest.OK, "account", M(N_("token accepted (user %(user)s, written as contributor)"), user="acct7x9")),
		*selftest.last_runs({"upload": {"time": when, "ok": True,
			"message": "uploaded inputs/receivers/acct7x9/box1.json to acct7x9/dvb-tuning receiver/box1"},
			"scan": {"time": when, "ok": False, "message": "no lock"}}),
		(selftest.WARN, "state", "uploaded to acct7x9/dvb-tuning at 10.20.30.3"),
	]
	data = selftest.to_json(results, up.normalize({}), now=0)
	text = json.dumps(data)
	assert "acct" not in text
	keys = [r["key"] for r in data["results"] if r["area"] == "state"]
	assert keys[0] == "state: last scan: %(when)s FAILED - %(message)s"
	assert keys[1] == "state: last upload: %(when)s OK - %(message)s"
	assert keys[2] == "state: last satellites.xml update: never"
	assert "acct" not in keys[3] and "10." not in keys[3]
	# the same kind of line on another box, another day: the same key
	other = selftest.to_json(selftest.last_runs({"upload": {"time": when + 86400, "ok": True, "message": "other text"}}), now=0)
	assert keys[1] in [r["key"] for r in other["results"]]


# --- the command line shows the checks that need no enigma2 ----------------------------------------------------------

def test_cli_self_test_shows_the_schedule_clock_and_security_lines(tmp_path, monkeypatch):
	def transport(method, url, headers, body, timeout):
		return 200, sat_xml()

	monkeypatch.setenv("CHANNELLISTSUPDATE_RUN", str(tmp_path / "run"))
	conf = tmp_path / "c.conf"
	conf.write_text("[upload]\ntoken = %s\n[satellites]\nschedule = daily\n" % TOKEN)
	settings = tmp_path / "settings"
	settings.write_text("config.misc.firstrun=false\n")
	monkeypatch.setattr(selftest, "ENIGMA_SETTINGS", str(settings))
	monkeypatch.setattr(up, "SAT_STATE", str(tmp_path / "state.json"))
	out = []
	up.main(["--config", str(conf), "--self-test"], transport, out.append)
	text = "\n".join(out)
	assert "WARN  security: OpenWebif has no password" in text
	assert "INFO  schedule: satellites.xml update: daily" in text
	assert "the self-test on the TV also checks" in text
	settings.write_text("config.OpenWebif.auth=true\n")
	out = []
	up.main(["--config", str(conf), "--self-test"], transport, out.append)
	assert "OK    security: OpenWebif asks for a password" in "\n".join(out)
	out = []
	up.main(["--config", str(conf), "--self-test", "--json"], transport, out.append)
	data = json.loads(out[0])
	assert "security" in data["areas"] and "schedule" in data["areas"]


def test_the_plugin_and_the_command_line_share_the_settings_checks(monkeypatch):
	import types as _types
	from test_compat import full_enigma, load_plugin
	p = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(p, "openwebif_config", lambda: _types.SimpleNamespace(auth=_types.SimpleNamespace(value=False)))
	s = up.normalize({"token": TOKEN})
	assert p.security_results(s) == selftest.security(s, False)
	assert selftest.openwebif_auth_from_settings("/nonexistent/settings") is False


# --- the region or provider of a tuner tells roughly where the box is -------------------------------------------------

MISSING = "terrestrial.xml: set in a tuner but not in the list: %s; not installed"


@pytest.mark.parametrize("regions, message", [
	({"terrestrial": {"0": {"by": "user", "current": "Hill Town"}}}, MISSING % "Hill Town"),
	({"terrestrial": {"0": {"by": "plugin", "current": "Newland", "other": "Hill Town", "ask": ["East Hill", "West Hill"]}}},
		"Hill Town, West Hill"),
	({}, MISSING % "Hill Town, East Hill"),  # changed since the start: only the message has the names
], ids=["chosen", "converted", "unknown"])
def test_the_region_in_a_saved_message_stays_out_of_the_report(regions, message):
	state = {"regions": regions, "terrestrial": {"ok": False, "time": 1, "message": message}}
	results = selftest.last_runs(state)
	assert message in selftest.format_results(results)  # on the TV it is there
	texts = [selftest.report_markdown(results), json.dumps(selftest.to_json(results)), selftest.qr_body(results),
		urllib.parse.unquote_plus(selftest.qr_issue_url("a/b", "t", results)), *selftest.report_fields(results).values()]
	assert not [t for t in texts if "Hill" in t]
	assert "last terrestrial.xml update" in texts[0] and "<region>" in texts[0]


def test_a_short_region_name_leaves_the_words_around_it():
	state = {"regions": {"terrestrial": {"0": {"by": "user", "current": "Os"}}}, "scan": {"ok": True, "time": 1, "message": "Oslo Os (Os)"}}
	assert "Oslo <region> (<region>)" in selftest.report_markdown(selftest.last_runs(state))


def test_the_lists_of_before_are_in_the_report_and_the_newest_once():
	installs = [{"kind": "satellites", "time": 300, "message": "new"}, {"kind": "cables", "time": 200, "message": "cable"},
		{"kind": "satellites", "time": 100, "message": "old"}]
	state = {"satellites": {"ok": True, "time": 400, "installed_time": 300, "message": "unchanged"}, "installs": installs}
	text = selftest.format_results(selftest.last_runs(state))
	assert text.count("satellites.xml: ") == 1 and "satellites.xml: 1970-01-01" in text and " OK - old" in text and "OK - new" not in text
	assert "cables.xml: 1970-01-01" in text and "OK - cable" in text
