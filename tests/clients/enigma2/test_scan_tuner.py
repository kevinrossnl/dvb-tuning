"""The name of the tuner that made a scan goes with the upload ("tuner"): once for the whole scan, or per lock."""
import importlib.util
import json
import types

import pytest

from test_robustness import plugin  # noqa: F401  (fixture)
from test_scan_complete import full_job, scan_job, signal_file, standby  # noqa: F401  (fixtures)
from test_signal_plugin import ENTRIES, ROOT, SCAN, settings, sl, up

AVL, FBC = "Vuplus DVB-S NIM(AVL6222)", "Vuplus DVB-S NIM(7376 FBC)"
DISHES = "192,282=75-80"


def locks(*names):
	"""ENTRIES with a tuner per lock (names: per position 19.2E, 28.2E)."""
	at = dict(zip((192, 282), names))
	return [dict(e, tuner=at[e["pos"]]) if e["lock"] and at.get(e["pos"]) else e for e in ENTRIES]


def described(signal=None, tuner="", dishes=DISHES):
	r = up.prepare_upload(settings(dishes=dishes), SCAN, date="2026-12-17", contributor="anna", signal=signal, tuner=tuner)
	return json.loads(r["description"]), r


def test_the_name_is_cleaned():
	assert sl.tuner_name(AVL) == AVL and up.valid_tuner(AVL)
	assert sl.tuner_name(None) == sl.tuner_name("<>") == ""
	for text in ("  (BCM) <b>é tuner</b>", "x" * 60, "Si2166B, 2x"):
		assert up.valid_tuner(sl.tuner_name(text)), text


def test_one_tuner_goes_once_in_the_description():
	d, _r = described(locks(AVL, AVL))
	assert d["tuner"] == AVL and not any("tuner" in e for e in d["signal"])


def test_different_tuners_stay_at_their_locks():
	for names in ((AVL, FBC), (AVL, None)):
		d, _r = described(locks(*names))
		assert "tuner" not in d
		assert [e.get("tuner") for e in d["signal"] if e["lock"]] == list(names)
	d, _r = described([dict(e, tuner="<script>") for e in ENTRIES])
	assert "script" not in json.dumps(d)


def test_a_full_scan_names_its_tuner_without_signal_values(tmp_path):
	d, _r = described(tuner=AVL)
	assert d["tuner"] == AVL and "signal" not in d
	assert "tuner" not in described(tuner=AVL, dishes="")[0]  # format 1 does not know it
	scan = tmp_path / "scan.lamedb5"
	(tmp_path / up.SIGNAL_FILE).write_text(sl.format_signal([], SCAN, AVL))
	assert up.read_tuner(str(scan), SCAN) == AVL and up.read_tuner(str(scan), SCAN + "x") == ""


def test_another_free_tuner_is_no_reason_to_upload():
	a, b = (described(locks(n, n))[1]["description"] for n in (AVL, FBC))
	assert a != b and up.same_description(a, b)


def named(plugin, monkeypatch, name):
	monkeypatch.setattr(plugin.nimmanager, "nim_slots", [types.SimpleNamespace(slot=0, description=name)], raising=False)


def test_the_quick_scan_notes_the_tuner_at_its_locks(plugin, monkeypatch, standby):
	job, calls = scan_job(plugin, monkeypatch, [192], free=(192,))
	named(plugin, monkeypatch, AVL)
	signal = [({"pos": 192, "freq": 1, "pol": 0, "sr": 1, "lock": 1}, {}), ({"pos": 192, "freq": 2, "pol": 0, "sr": 1, "lock": 0}, None)]
	monkeypatch.setattr(plugin.scanlogic, "TransponderCheck", lambda *a: types.SimpleNamespace(start=lambda now: None,
		results=[dict(plugin.scanlogic.from_satxml(192, (0, 11229000, 22000000, 1, 2, 0, 1, 2, 0, 2)), tsid=1, onid=1)], signal=signal,
		transponders=[1], failed=[], other_carrier=[]))
	job.next_position()
	assert calls[0][0] is True
	assert [e.get("tuner") for e in json.load(open(plugin.SIGNAL_FILE))["signal"]] == [AVL, None]
	assert plugin.tuner_name(5) == ""


@pytest.mark.parametrize("tuners,name", [({AVL}, AVL), ({AVL, FBC}, ""), ({""}, ""), (set(), "")])
def test_the_full_scan_names_the_tuner_when_one_type_made_it(plugin, monkeypatch, tmp_path, standby, tuners, name):
	job, calls = full_job(plugin, monkeypatch, tmp_path, [192], [])
	job.tuners = tuners
	job.finish()
	assert calls[0][0] is True
	assert up.read_tuner(plugin.SCAN_FILE, open(plugin.SCAN_FILE).read()) == name


@pytest.mark.skipif(importlib.util.find_spec("dvbgen.tuners") is None, reason="the pull request check does not know the tuner yet")
def test_the_pull_request_check_takes_it(monkeypatch):
	monkeypatch.syspath_prepend(ROOT + "/scripts/checks")
	import receiver_pr as check
	from dvbgen import tuners
	assert up.TUNER.pattern == tuners.NAME.pattern
	for signal, tuner in ((locks(AVL, AVL), ""), (locks(AVL, FBC), ""), (None, AVL)):
		_d, r = described(signal, tuner)
		problems = []
		check.check_signal(check.check_json(r["description"].decode(), "vusolo4k", "anna", problems), r["content"], problems)
		assert problems == []
