"""The box's channel list (lamedb5) is not uploaded from a box on which no tuner has a satellite set: such a
channel list was not scanned on this box (copied from another box or a settings package), and uploading it would add
foreign transponders with today's date as the scan date. The plugin, which can ask enigma2, saves the positions of the
tuners in state.json (remember_tuners); the command line reads them there. The scan file of the plugin itself is always
allowed (a scan by the plugin made it), and so is the channel list while the tuners are unknown (no state yet)."""
import json

import pytest

from test_receiver import FakeAPI, settings, up, write


def scan_state(tmp_path, monkeypatch, state):
	path = tmp_path / "work" / "state.json"
	path.parent.mkdir(exist_ok=True)
	if state is not None:
		path.write_text(json.dumps(state))
	monkeypatch.setattr(up, "SAT_STATE", str(path))
	monkeypatch.setattr(up, "SCAN_OUTPUT", str(tmp_path / "work" / "scan.lamedb5"))
	return path


@pytest.mark.parametrize("dry_run", [True, False])
def test_the_channel_list_of_a_box_without_satellites_on_its_tuners_is_not_uploaded(tmp_path, monkeypatch, dry_run):
	scan_state(tmp_path, monkeypatch, {"tuners": {"positions": [], "time": 1}, "scan": {}})
	api = FakeAPI()
	out = []
	with pytest.raises(up.UploadError) as e:
		up.run(settings(tmp=tmp_path), write(tmp_path), dry_run=dry_run, transport=api, out=out.append, date="2026-12-19")
	assert "no tuner of this box has a satellite set" in str(e.value) and "nothing uploaded" in str(e.value)
	assert not api.requests  # refused before anything is asked of GitHub


def test_the_command_line_dry_run_shows_the_refusal(tmp_path, monkeypatch):
	scan_state(tmp_path, monkeypatch, {"tuners": {"positions": [], "time": 1}})
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nupstream = tester/dvbgen\nname = vusolo4k\nregion = NL\ndish = 80cm\nfile = %s\nstate_file = %s\n"
		% (write(tmp_path), tmp_path / "upload-state.json"))
	out = []
	assert up.main(["--config", str(conf), "--dry-run"], transport=FakeAPI(), out=out.append) == 1
	assert any(line.startswith("error: ") and "no tuner of this box has a satellite set" in line for line in out), out
	assert not any(line.startswith("would upload") for line in out)


@pytest.mark.parametrize("state", [
	{"tuners": {"positions": [192], "time": 1}},  # a satellite set: the channel list may be the box's own scan
	{},  # the tuners are unknown (the plugin never ran): as before
	None,  # no state.json at all
], ids=["satellites-set", "unknown", "no-state"])
def test_the_channel_list_is_uploaded_when_the_tuners_have_satellites_or_are_unknown(tmp_path, monkeypatch, state):
	scan_state(tmp_path, monkeypatch, state)
	r = up.run(settings(tmp=tmp_path), write(tmp_path), dry_run=True, transport=FakeAPI(), out=[].append, date="2026-12-19")
	assert r["dry_run"]


def test_the_scan_file_of_the_plugin_is_uploaded_whatever_the_tuners_are_now(tmp_path, monkeypatch):
	scan_state(tmp_path, monkeypatch, {"tuners": {"positions": [], "time": 1}})
	scan = write(tmp_path / "work", name="scan.lamedb5")
	r = up.run(settings(tmp=tmp_path), scan, dry_run=True, transport=FakeAPI(), out=[].append, date="2026-12-19")
	assert r["dry_run"]


def test_remember_tuners_writes_only_a_change(tmp_path):
	path = tmp_path / "state.json"
	path.write_text(json.dumps({"scan": {"ok": True}}))
	up.remember_tuners([235, 192, 192], str(path), now=100)
	state = json.loads(path.read_text())
	assert state["tuners"] == {"positions": [192, 235], "time": 100} and state["scan"] == {"ok": True}
	before = path.stat().st_mtime_ns
	up.remember_tuners([192, 235], str(path), now=200)
	assert json.loads(path.read_text())["tuners"]["time"] == 100 and path.stat().st_mtime_ns == before
	up.remember_tuners([], str(path), now=300)
	assert json.loads(path.read_text())["tuners"] == {"positions": [], "time": 300}


def test_without_satellites_on_the_tuners_only_the_shared_cable_part_is_sent(tmp_path, monkeypatch):
	"""A box without satellites on its tuners that shares its cable channels (opt-in, a cable tuner): the cable part of
	its channel list is its own, the satellite part is not: only the cable transponders and services are sent."""
	from test_receiver_services import CHANNELS, LCNDB, settings as service_settings
	scan_state(tmp_path, monkeypatch, {"tuners": {"positions": [], "time": 1}})
	monkeypatch.setattr(up, "share_agreed", lambda s, delivery: True)
	p = tmp_path / "lamedb5"
	p.write_text(CHANNELS)
	out = []
	s = service_settings(share_cable=True, only_satellite=False, state_file="")
	r = up.run(s, str(p), dry_run=True, out=out.append, channels=(CHANNELS, LCNDB), tuners={"satellite", "cable"})
	assert r["dry_run"] and r["count"] == 0 and r["groups"] == {"cable": "Cablenet"}, out
	assert any("only the cable/terrestrial part" in line for line in out), out
	# the same box without the cable opt-in sends nothing
	with pytest.raises(up.UploadError, match="no tuner of this box has a satellite set"):
		up.run(service_settings(state_file=""), str(p), dry_run=True, out=out.append, channels=(CHANNELS, LCNDB),
			tuners={"satellite", "cable"})
