"""The plugin with cables.xml and terrestrial.xml: one job updates every file the box can use (a tuner for it and its
switch on), one result per file, the first deviation is asked, one GUI restart; nothing of it without such a tuner."""
import json

import pytest

from test_compat import full_enigma, load_plugin

import layout  # noqa: E402  (clients/enigma2/plugin/ChannelListsUpdate is on the path through test_compat)


class Now:
	"""threads.deferToThread that runs at once (callbacks and errbacks like twisted's Deferred)."""

	def __init__(self, fn, *args):
		self.error = None
		try:
			self.result = fn(*args)
		except Exception as e:
			self.result, self.error = None, e

	def addCallback(self, cb):
		if self.error is None:
			try:
				self.result = cb(self.result)
			except Exception as e:
				self.error = e
		return self

	def addErrback(self, eb):
		if self.error is not None:
			failure = type("Failure", (), {"value": self.error})()
			self.error = None
			eb(failure)
		return self


@pytest.fixture
def plugin(monkeypatch, tmp_path):
	p = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(p.threads, "deferToThread", Now, raising=False)
	monkeypatch.setattr(p, "STATE_FILE", str(tmp_path / "state.json"))
	monkeypatch.setenv("CHANNELLISTSUPDATE_LOCK", str(tmp_path / "lock"))
	calls = []

	def fake_sat(s, **kw):
		calls.append(("satellites", kw.get("force")))
		kw["out"]("unchanged: /etc/enigma2/satellites.xml is already this version")
		return {"action": "unchanged", "satellites": 120, "transponders": 4000}

	def fake_net(kind, s, **kw):
		calls.append((kind, kw.get("force"), sorted(kw.get("tuners"))))
		behaviour = p.test_behaviour.get(kind, "installed")
		if behaviour == "deviation":
			e = p.uploader.NetworkDeviation("not installed, the download differs too much from the %s.xml" % kind)
			e.details = {"lost": 30, "networks": 40, "transponders": 36, "current_transponders": 120, "file": kind}
			raise e
		if behaviour == "error":
			raise p.uploader.UploadError("could not reach https://api.github.com: timeout")
		kw["out"]("installed 12 providers, 36 transponders to /etc/enigma2/%s.xml; active after the next restart of the GUI" % kind)
		return {"action": "installed", "networks": 12, "transponders": 36}

	monkeypatch.setattr(p.uploader, "update_satellites", fake_sat)
	monkeypatch.setattr(p.uploader, "update_network", fake_net)
	p.test_behaviour, p.test_calls = {}, calls
	p.test_conf = {}
	monkeypatch.setattr(p, "read_conf", lambda: (p.uploader.normalize({}), {"satellites": dict(p.test_conf)}))
	return p


def run(plugin, tuners, force=False):
	plugin.box_tuners = lambda: set(tuners)
	got = []
	plugin.update_satellites(lambda *a: got.append(a), force)
	assert len(got) == 1
	return got[0]


def test_a_satellite_only_box_does_only_satellites(plugin):
	ok, message, installed, deviation, results = run(plugin, {"satellite"})
	assert ok and not installed and deviation is None and [r["kind"] for r in results] == ["satellites"]
	assert plugin.test_calls == [("satellites", False)]
	# nothing about cables or terrestrial (the self-test after the update notes that it is due)
	assert set(json.load(open(plugin.STATE_FILE))) - {plugin.SELFTEST_PENDING} == {"satellites"}


def test_cable_box_updates_cables_too_and_one_restart_follows(plugin):
	ok, message, installed, deviation, results = run(plugin, {"satellite", "cable"})
	assert ok and installed and deviation is None
	assert plugin.test_calls == [("satellites", False), ("cables", False, ["cable"])]
	assert results[1]["action"] == "installed" and results[1]["networks"] == 12
	assert layout.network_result_line(results[1]) == "cables.xml installed: 12 networks, 36 transponders"


def test_switch_off_and_both_tuners(plugin):
	plugin.test_conf = {"cables": "no"}
	run(plugin, {"satellite", "cable", "terrestrial"})
	assert [c[0] for c in plugin.test_calls] == ["satellites", "terrestrial"]


def test_deviation_of_a_network_file_is_asked_and_forced_alone(plugin):
	plugin.test_behaviour = {"cables": "deviation"}
	ok, message, installed, deviation, results = run(plugin, {"satellite", "cable", "terrestrial"})
	assert ok and installed  # terrestrial was installed, satellites.xml is unchanged
	assert deviation["file"] == "cables" and deviation["lost"] == 30
	state = json.load(open(plugin.STATE_FILE))
	assert state["cables"]["ok"] is False and "differs too much" in state["cables"]["message"]
	assert "cables.xml: Failed: not installed: very different from the file in use" == layout.network_result_line(results[1])
	question = plugin.deviation_question(deviation, False)
	assert "cables.xml" in question and "30 of 40 networks" in question and "Use the cables.xml that came with the box again" in question
	plugin.test_calls.clear()
	plugin.test_behaviour = {}
	run(plugin, {"satellite", "cable"}, force="cables")
	assert plugin.test_calls == [("satellites", False), ("cables", True, ["cable"])]


def test_one_failing_file_does_not_stop_the_others(plugin):
	plugin.test_behaviour = {"cables": "error"}
	ok, message, installed, deviation, results = run(plugin, {"satellite", "cable", "terrestrial"})
	assert [r["ok"] for r in results] == [True, False, True] and installed
	assert layout.network_result_line(results[1]) == "cables.xml: Failed: the server could not be reached: check the network connection"


def test_screens_show_the_switches_only_with_such_a_tuner():
	v = {"sat_schedule": "weekly", "tuners": {"satellite"}, "cables_ours_exists": True, "cables_previous_exists": True}
	assert not [k for _kind, k, _l in layout.rows("lists", v) if "cables" in k or "terrestrial" in k]
	assert not [k for k, _t in layout.restore_choices(v) if "cables" in k]
	v = {"sat_schedule": "weekly", "tuners": {"satellite", "cable"}, "cables_ours_exists": True, "cables_previous_exists": True,
		"terrestrial_ours_exists": True}
	keys = [k for _kind, k, _l in layout.rows("lists", v)]  # the switches are under "Which lists"
	assert "sat_cables" in keys and "sat_terrestrial" not in keys and "restore" in [k for _kind, k, _l in layout.rows("satellites", v)]
	ways = dict(layout.restore_choices(v))
	assert ways["cables_previous"] == "Restore the previous cables.xml" and ways["cables_image"] == "Use the cables.xml that came with the box again"
	assert "terrestrial_image" not in ways
	labels = dict((k, l) for _kind, k, l in layout.rows("lists", v))
	assert labels["sat_cables"] == "Also update cables.xml"
	assert layout.descriptions("lists", v)["sat_cables"] == "Same time and checks as the satellite list."


def test_settings_default_on_and_saved():
	sat = layout.sat_settings({"satellites": {}})
	assert sat["cables"] and sat["terrestrial"]
	assert layout.network_kinds(sat, {"satellite"}) == [] and layout.network_kinds(sat, {"cable", "terrestrial"}) == ["cables", "terrestrial"]
	sat["terrestrial"] = False
	section = layout.sat_section(sat)
	assert section["terrestrial"] == "no" and layout.network_kinds(layout.sat_settings({"satellites": section}), {"cable", "terrestrial"}) == ["cables"]


def test_status_lines_per_file():
	state = {"cables": {"ok": True, "active": False, "installed_sha": "x", "transponders": 36, "installed_time": 0}}
	lines = layout.status_lines(state, "satellites", False, networks={"cables": True, "terrestrial": False})
	assert "cables.xml: new file after the next GUI restart" in lines and "terrestrial.xml: the file that came with the box" in lines
	state["cables"]["active"] = True
	assert any(l.startswith("cables.xml: community file, 36 transponders") for l in layout.status_lines(state, "satellites", False, networks={"cables": True}))
	assert layout.status_lines(state, "satellites", False) == layout.status_lines({}, "satellites", False)  # satellite only box


def test_whats_new_lines():
	import changes
	entry = {"installed_sha": "x", "networks": 12, "transponders": 36, "changes": {"replaces_image": True}}
	assert changes.network_line("cables", entry) == "cables.xml replaces the file that came with the box (12 networks, 36 transponders)"
	entry["changes"] = {"replaces_image": False, "transponders_added": 3, "transponders_removed": 1}
	assert changes.network_lines({"terrestrial": entry}) == ["terrestrial.xml: 3 transponders added, 1 removed"]
	entry["changes"] = {"replaces_image": False, "transponders_added": 0, "transponders_removed": 0}
	assert changes.network_lines({"cables": entry}) == [] and changes.network_lines({"cables": "nonsense"}) == []


def test_whats_new_of_the_repository_with_the_networks():
	import changes
	entry = {"installed_sha": "x", "changes": {"replaces_image": False, "from_repository": True, "transponders_added": 2,
		"transponders_removed": 0, "transponders_changed": 1, "networks": [{"name": "Testnetz 01", "lines": ["New: 330 MHz 6900 kS/s"]}]}}
	assert changes.network_lines({"cables": entry}) == ["cables.xml: 2 transponders added, 0 removed, 1 changed"]
	assert changes.network_details({"cables": entry}) == ["cables.xml: 2 transponders added, 0 removed, 1 changed",
		"  Testnetz 01", "    New: 330 MHz 6900 kS/s"]
	entry["changes"].update(transponders_added=0, transponders_changed=0)
	assert changes.network_details({"cables": entry}) == []


def test_the_full_scan_shares_no_cable_or_terrestrial_a_warning_says_so():
	"""With the full scan nothing of cable or terrestrial is sent (it scans satellites only): the contribute screen on the
	TV and the phone page say so when an opt-in is on."""
	import webconfig
	v = {"contribute": True, "tuners": {"satellite", "cable"}, "share_cable": True, "source": "full", "mode": "pr"}
	assert layout.descriptions("share", v)["share_cable"] == layout.SHARE_SOURCE_NOTE
	for source in ("lamedb", "scan"):
		assert layout.descriptions("share", dict(v, source=source))["share_cable"] == layout.SHARE_HINT
	assert layout.descriptions("share", dict(v, share_cable=False))["share_cable"] == layout.SHARE_HINT
	s = dict(webconfig.uploader.normalize({}), share_cable=True)
	page = webconfig.form_html(s, {"satellites": {}, "scan": {"source": "full"}}, [], "k", False, tuners={"satellite", "cable"})
	assert webconfig.esc(layout.SHARE_SOURCE_NOTE) in page
	page = webconfig.form_html(s, {"satellites": {}, "scan": {"source": "lamedb"}}, [], "k", False, tuners={"satellite", "cable"})
	assert webconfig.esc(layout.SHARE_SOURCE_NOTE) not in page


def test_phone_page_switch_only_with_the_tuner():
	import webconfig
	s, sections = webconfig.uploader.normalize({}), {"satellites": {}}
	assert "sat_cables" not in webconfig.form_html(s, sections, [], "k", False, tuners={"satellite"})
	page = webconfig.form_html(s, sections, [], "k", False, tuners={"satellite", "cable"})
	assert 'name="sat_cables" value="yes" checked' in page and "sat_terrestrial" not in page
	form = {"schedule": "off", "sat_schedule": "weekly", "has_sat_cables": "1"}
	_s, new, problem, _w = webconfig.apply_form(form, s, sections, [])
	assert not problem and new["satellites"]["cables"] == "no" and new["satellites"]["terrestrial"] == "yes"


def test_the_self_test_reads_a_list_up_to_the_limit_of_putting_one_back(plugin, tmp_path):
	"""A list of all countries that the box put together may be 4 MB: the self-test cut it at 2 MB and called it unreadable."""
	path, limit = tmp_path / "cables.xml", plugin.uploader.MERGED_MAX_BYTES
	body = b'<?xml version="1.0" encoding="UTF-8"?>\n<cables><cable name="A"><transponder frequency="113000" symbol_rate="6900000"/></cable></cables>'
	for size, answer in ((limit, plugin.selftest.OK), (limit + 1, plugin.selftest.WARN)):
		path.write_bytes(body + b"\n" * (size - len(body)))
		(line,) = plugin.selftest.network_files({"cable"}, target={"cables": str(path)}, image={"cables": str(path)})
		assert line[0] == answer, size


FOLLOWS = "cables.xml: the list now follows your choice of countries"


def test_whats_new_after_another_choice_of_countries():
	"""Seen on a receiver after choosing countries: "cables.xml: 0 transponders added, 8853 removed", which reads as a loss."""
	import changes
	entry = {"installed_sha": "x", "changes": {"replaces_image": False, "own_choice": True, "transponders_added": 0, "transponders_removed": 0}}
	assert changes.network_lines({"cables": entry}) == [FOLLOWS] and changes.network_details({"cables": entry}) == [FOLLOWS]
	entry["changes"].update(transponders_added=2, transponders_removed=1)  # real changes in the countries that stayed
	assert changes.network_lines({"cables": entry}) == [FOLLOWS + "; 2 added, 1 removed"]


def test_the_phone_page_has_the_lines_of_cable_and_terrestrial_too(tmp_path, monkeypatch):
	import webconfig
	entry = {"installed_sha": "x", "changes": {"replaces_image": False, "transponders_added": 2, "transponders_removed": 0,
		"networks": [{"name": "Testnetz 01", "lines": ["New: 330 MHz 6900 kS/s"]}]}}
	state = {"cables": entry, "terrestrial": dict(entry)}
	monkeypatch.setattr(webconfig.uploader, "network_target", lambda kind: str(tmp_path / (kind + ".xml")))
	web = webconfig.WebConfig(str(tmp_path / "x.conf"), None, changes_file=str(tmp_path / "changes.json"), changes_state=lambda: state)
	assert web.whats_new() == []
	(tmp_path / "cables.xml").write_text("<cables/>")  # only the files that are installed
	assert web.whats_new() == ["cables.xml: 2 transponders added, 0 removed", "  Testnetz 01", "    New: 330 MHz 6900 kS/s"]
	(tmp_path / "changes.json").write_text('{"summary": "x", "counts": {"satellites": 0}, "generated": "2026-12-22"}')
	assert web.whats_new()[:3] == ["Newest version of the satellite list: no changes (22-12)", "", "cables.xml: 2 transponders added, 0 removed"]
	entry["changes"].update(own_choice=True, transponders_added=0, networks=[])
	assert web.whats_new()[-1] == FOLLOWS
