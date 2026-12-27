"""The command line tells what the TV tells: the outcome of its own updates in the state (an update that found nothing new
left "last satellites.xml update: ... FAILED" of before), and the tuners and their regions in the self-test."""
import json
import time

import pytest

from test_user_first import selftest, up

SOCKETS = """NIM Socket 0:
	Type: DVB-S2X
	Name: Vuplus DVB-S NIM(7376 FBC)
	Has_Outputs: no
NIM Socket 1:
	Type: DVB-C
	Name: Vuplus DVB-C NIM(BCM3148)
NIM Socket 2:
	empty
"""


@pytest.fixture
def box(tmp_path, monkeypatch):
	monkeypatch.setenv("CHANNELLISTSUPDATE_LOCK", str(tmp_path / "lock"))
	(tmp_path / "plugin").mkdir()
	state = tmp_path / "plugin" / "state.json"
	monkeypatch.setattr(up, "SAT_STATE", str(state))
	monkeypatch.setattr(up, "remember_lists", lambda *a: None)
	monkeypatch.setattr(up, "tuner_deliveries", lambda *a: {"satellite", "cable"})
	conf = tmp_path / "c.conf"
	conf.write_text("[upload]\nupstream = org/dvbgen\n")

	def run(*args):
		out = []
		return up.main(["--config", str(conf)] + list(args), lambda *a: (500, b""), out.append), out
	return state, run


@pytest.mark.parametrize("kind,call", [("satellites", "update_satellites"), ("cables", "update_network")])
def test_the_state_follows_an_update_of_the_command_line(box, monkeypatch, kind, call):
	state, run = box
	state.write_text(json.dumps({kind: {"ok": False, "time": 1, "message": "could not reach", "active": False, "installed_sha": "x"},
		"upload": {"ok": True}}))
	monkeypatch.setattr(up, call, lambda *a, **k: {"action": "unchanged"})
	assert run("--update-" + kind)[0] == 0
	saved = json.loads(state.read_text())
	assert saved[kind]["ok"] is True and saved[kind]["time"] > 1 and saved[kind]["message"].startswith("unchanged")
	assert saved[kind]["active"] is False and saved[kind]["installed_sha"] == "x" and saved["upload"] == {"ok": True}

	def fails(*a, **k):
		raise up.UploadError("server error")
	monkeypatch.setattr(up, call, fails)
	assert run("--update-" + kind, "--dry-run")[0] == 1
	assert json.loads(state.read_text()) == saved  # a dry run changes nothing
	assert run("--update-" + kind)[0] == 1
	failed = json.loads(state.read_text())[kind]
	assert failed["ok"] is False and failed["message"] == "server error" and failed["active"] is False


def test_a_busy_lock_is_no_outcome_and_without_the_plugins_folder_nothing_is_written(box):
	state, run = box
	with up.JobLock():
		assert run("--update-satellites")[0] == 1
	assert not state.exists()
	state.parent.rmdir()
	assert run("--update-satellites")[0] == 1
	assert not state.parent.exists()


def test_the_self_test_lists_the_tuners_and_their_regions(tmp_path, monkeypatch):
	sockets = tmp_path / "nim_sockets"
	sockets.write_text(SOCKETS)
	assert up.tuner_names(str(sockets)) == [("Vuplus DVB-S NIM(7376 FBC)", "DVB-S2X"), ("Vuplus DVB-C NIM(BCM3148)", "DVB-C")]
	assert up.tuner_names(str(tmp_path / "none")) == []
	monkeypatch.setattr(up.tuner_names, "__defaults__", (str(sockets),))
	monkeypatch.setattr(selftest.uploader, "tuner_names", up.tuner_names)
	state = {"regions": {"cables": {"1": {"by": "plugin", "how": "same", "other": "Old", "current": "New"}}}}
	lines = selftest.cli_settings_checks(up.normalize({}), {}, state)
	assert (selftest.INFO, "tuners", "Vuplus DVB-S NIM(7376 FBC) (DVB-S2X)") in [(s, a, str(t)) for s, a, t in lines]
	assert any(area == selftest.REGIONS for _s, area, _t in lines)
	monkeypatch.setattr(up.tuner_names, "__defaults__", (str(tmp_path / "none"),))
	assert selftest.cli_tuners() == [(selftest.WARN, "tuners", "no tuners found")]


def test_a_long_run_of_blanks_in_the_tuners_takes_no_time(tmp_path):
	sockets = tmp_path / "nim_sockets"
	sockets.write_text("NIM Socket 0:\n\tName: a" + " " * 20000 + "b\n\tType: DVB-S2  \n")
	start = time.perf_counter()
	assert [(name[0], name[-1], kind) for name, kind in up.tuner_names(str(sockets))] == [("a", "b", "DVB-S2")]
	assert time.perf_counter() - start < 0.5
