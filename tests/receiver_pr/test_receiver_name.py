"""The default receiver name is the box model, never a room or personal name; it is made unique in the account."""
import importlib.util
import json
import os

import pytest

from test_receiver import FakeAPI, LAMEDB5, TOKEN, settings, write  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


up = load("channel_lists_update_name", os.path.join(ROOT, "clients", "common", "channel_lists_update.py"))


def uploaded_as(folder, names):
	"""The upload state of this box: {receiver name: date}."""
	path = folder / "state.json"
	path.write_text(json.dumps({"box": up.box_id(str(path)), "names": names}))


@pytest.mark.parametrize("text,name", [("vusolo4k", "vusolo4k"), ("GB Quad 4K Pro", "gb-quad-4k-pro"), ("  Solo4K\n", "solo4k"),
	("x", ""), ("", ""), ("---", ""), ("a" * 40, "a" * 32), ("Ünïcode Box", "n-code-box")],
	ids=["plain", "spaces", "newline", "too-short", "empty", "dashes", "too-long", "unicode"])
def test_sanitize_name(text, name):
	assert up.sanitize_name(text) == name


def test_box_model_from_enigma_info(tmp_path):
	info = tmp_path / "enigma.info"
	info.write_text("brand='Vu+'\nmachinebuild='vusolo4k'\nmodel='solo4k'\n")
	assert up.box_model([str(info)], []) == "vusolo4k"
	info.write_text("model='dm920'\n")
	assert up.box_model([str(info)], []) == "dm920"


def test_box_model_falls_back_to_proc_and_then_receiver(tmp_path):
	proc = tmp_path / "vumodel"
	proc.write_text("solo4k\n")
	assert up.box_model([str(tmp_path / "missing")], [str(proc)]) == "solo4k"
	assert up.box_model([str(tmp_path / "missing")], [str(tmp_path / "missing2")]) == "receiver"


def test_with_default_name_only_when_empty():
	assert up.with_default_name({"name": "attic"})["name"] == "attic"
	s = up.with_default_name({"name": ""}, model="vusolo4k")
	assert s["name"] == "vusolo4k" and s["name_is_default"]


def test_unique_default_name():
	assert up.unique_default_name("vusolo4k", set(), set()) == "vusolo4k"
	assert up.unique_default_name("vusolo4k", {"vusolo4k"}, {"vusolo4k"}) == "vusolo4k"  # this box uploaded it
	assert up.unique_default_name("vusolo4k", {"vusolo4k"}, set()) == "vusolo4k-2"
	assert up.unique_default_name("vusolo4k", {"vusolo4k", "vusolo4k-2"}, set()) == "vusolo4k-3"
	long = "a" * 32
	assert up.unique_default_name(long, {long}, set()) == "a" * 30 + "-2"


def test_an_empty_name_is_no_settings_problem():
	assert "receiver name" not in up.settings_problem(up.normalize(dict(settings(), name="")))
	assert "receiver name" in up.settings_problem(up.normalize(dict(settings(), name="Living Room")))


def test_upload_without_name_uses_the_model_and_saves_it(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nregion = NL\n")
	api = FakeAPI(branches={"main": {"README.md": b"x"}})
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11", conf=str(conf))
	assert r["path"] == "inputs/receivers/tester/vusolo4k.lamedb5"
	assert "name = vusolo4k" in conf.read_text()


def test_a_second_box_of_the_same_model_gets_a_number(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	api = FakeAPI(branches={"main": {"README.md": b"x", "inputs/receivers/tester/vusolo4k.json": b"{}",
		"inputs/receivers/tester/vusolo4k.lamedb5": b"eDVB services /5/\n"}})
	out = []
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=out.append, date="2026-12-11")
	assert r["path"] == "inputs/receivers/tester/vusolo4k-2.lamedb5"
	assert any("already used in your folder" in line for line in out)


def test_the_box_that_uploaded_the_name_keeps_it(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	uploaded_as(tmp_path, {"vusolo4k": "2026-12-01"})
	api = FakeAPI(branches={"main": {"README.md": b"x", "inputs/receivers/tester/vusolo4k.json": b"{}"}})
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-11")
	assert r["path"] == "inputs/receivers/tester/vusolo4k.lamedb5"


def test_unique_default_name_renamed_and_overlap():
	# (b) the box's own name (a room name) is gone from the folder: the maintainer renamed it to the model name
	assert up.unique_default_name("vusolo4k", {"vusolo4k"}, {"box1"}) == "vusolo4k"
	# but not when the old name is still there: then vusolo4k belongs to another box
	assert up.unique_default_name("vusolo4k", {"vusolo4k", "box1"}, {"box1"}) == "vusolo4k-2"
	# (c) the existing file has the same transponders
	assert up.unique_default_name("vusolo4k", {"vusolo4k"}, set(), mine=lambda c: c == "vusolo4k") == "vusolo4k"
	assert up.unique_default_name("vusolo4k", {"vusolo4k", "vusolo4k-2"}, set(), mine=lambda c: c == "vusolo4k-2") == "vusolo4k-2"


def test_transponder_overlap():
	a = LAMEDB5
	assert up.transponder_overlap(a, a) == 1.0
	assert up.transponder_overlap(a, "eDVB services /5/\n") == 0.0
	shifted = a.replace("11229000", "11229800")  # within 1 MHz: the same transponder
	assert up.transponder_overlap(a, shifted) == 1.0


def test_files_renamed_in_the_repository_keep_the_model_name(tmp_path, monkeypatch):
	"""Box1 uploaded as "box1"; the maintainer renamed the files to tester/vusolo4k. The box (upload state: box1,
	name now empty) must use vusolo4k, not vusolo4k-2."""
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	uploaded_as(tmp_path, {"box1": "2026-12-12"})
	api = FakeAPI(branches={"main": {"README.md": b"x", "inputs/receivers/tester/vusolo4k.json": b"{}",
		"inputs/receivers/tester/vusolo4k.lamedb5": b"eDVB services /5/\n"}})
	out = []
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=out.append, date="2026-12-13")
	assert r["path"] == "inputs/receivers/tester/vusolo4k.lamedb5"
	assert not any("already used" in line for line in out)


def test_same_transponders_means_the_same_box(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	api = FakeAPI(branches={"main": {"README.md": b"x", "inputs/receivers/tester/vusolo4k.json": b"{}",
		"inputs/receivers/tester/vusolo4k.lamedb5": up.filter_lamedb(LAMEDB5).encode()}})
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert r["path"] == "inputs/receivers/tester/vusolo4k.lamedb5"


def test_another_box_with_other_transponders_gets_a_number(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	uploaded_as(tmp_path, {"attic": "2026-12-01"})
	other = "eDVB services /5/\nt:00820000:0001:0001,s:12000000:27500000:0:3:130:2:0\n"
	api = FakeAPI(branches={"main": {"README.md": b"x", "inputs/receivers/tester/attic.json": b"{}",
		"inputs/receivers/tester/vusolo4k.json": b"{}", "inputs/receivers/tester/vusolo4k.lamedb5": other.encode()}})
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert r["path"] == "inputs/receivers/tester/vusolo4k-2.lamedb5"


# --- the local box ID in the upload state ------------------------------------------------------------------------

def test_box_id_is_stable_salted_and_never_the_mac(tmp_path):
	state = str(tmp_path / "state.json")
	a = up.box_id(state, mac="00:11:22:33:44:55")
	assert a == up.box_id(state, mac="00:11:22:33:44:55") and len(a) == 16
	assert a != up.box_id(state, mac="00:11:22:33:44:66")
	assert "001122" not in a and (tmp_path / "box-salt").stat().st_mode & 0o777 == 0o600
	other = tmp_path / "other"
	other.mkdir()
	assert up.box_id(str(other / "state.json"), mac="00:11:22:33:44:55") != a  # another salt


def test_mac_address_of_the_wired_adapter(tmp_path):
	for name, mac in (("lo", "00:00:00:00:00:00"), ("wlan0", "aa:bb:cc:dd:ee:01"), ("eth0", "AA:BB:CC:DD:EE:02")):
		(tmp_path / name).mkdir()
		(tmp_path / name / "address").write_text(mac + "\n")
	assert up.mac_address(str(tmp_path)) == "aa:bb:cc:dd:ee:02"
	assert up.mac_address(str(tmp_path / "missing")) == ""


def test_the_upload_state(tmp_path):
	path = tmp_path / "state.json"
	for damaged in ('{"names": {"box1": "2026-12-01"}}', '{"box": "abc", "names": []}', "[]", "{"):
		path.write_text(damaged)
		assert up.load_upload_state(str(path)) == {"box": None, "names": {}}
	path.write_text('{"box": "abc", "names": {"vusolo4k": "2026-12-02"}}')
	state = up.load_upload_state(str(path))
	assert up.names_of_this_box(state, "abc") == ({"vusolo4k": "2026-12-02"}, False)
	assert up.names_of_this_box(state, "other") == ({}, False)  # a copied settings backup of another box
	assert up.names_of_this_box(up.load_upload_state(str(tmp_path / "none.json")), "abc") == ({}, True)


def test_a_copied_state_of_another_box_does_not_claim_its_name(tmp_path, monkeypatch):
	"""Settings of box A restored on box B: B must not upload as A's name (nor be stopped by A's daily limit)."""
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	monkeypatch.setattr(up, "mac_address", lambda *a: "00:11:22:33:44:66")
	(tmp_path / "box-salt").write_text("0" * 32 + "\n")
	(tmp_path / "state.json").write_text(json.dumps({"box": "someotherbox0000", "names": {"vusolo4k": "2026-12-13"}}))
	api = FakeAPI(branches={"main": {"README.md": b"x", "inputs/receivers/tester/vusolo4k.json": b"{}",
		"inputs/receivers/tester/vusolo4k.lamedb5": up.filter_lamedb(LAMEDB5).encode()}})
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	# Same transponders, but the box ID decides now (the overlap is only for a box without a state).
	assert r["path"] == "inputs/receivers/tester/vusolo4k-2.lamedb5"
	saved = json.loads((tmp_path / "state.json").read_text())
	assert saved == {"box": up.box_id(str(tmp_path / "state.json")), "names": {"vusolo4k-2": "2026-12-13"}}


def test_the_own_box_keeps_its_name_by_its_id(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	monkeypatch.setattr(up, "mac_address", lambda *a: "00:11:22:33:44:66")
	me = up.box_id(str(tmp_path / "state.json"))
	(tmp_path / "state.json").write_text(json.dumps({"box": me, "names": {"vusolo4k": "2026-12-01"}}))
	other = "eDVB services /5/\nt:00820000:0001:0001,s:12000000:27500000:0:3:130:2:0\n"
	api = FakeAPI(branches={"main": {"README.md": b"x", "inputs/receivers/tester/vusolo4k.json": b"{}",
		"inputs/receivers/tester/vusolo4k.lamedb5": other.encode()}})
	r = up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert r["path"] == "inputs/receivers/tester/vusolo4k.lamedb5"  # other transponders, but this box's name


def test_an_upload_keeps_the_names_of_before(tmp_path, monkeypatch):
	monkeypatch.setattr(up, "box_model", lambda *a: "vusolo4k")
	uploaded_as(tmp_path, {"box1": "2026-12-01"})
	api = FakeAPI(branches={"main": {"README.md": b"x"}})
	up.run(dict(settings(tmp=tmp_path), name=""), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	saved = json.loads((tmp_path / "state.json").read_text())
	assert saved["box"] == up.box_id(str(tmp_path / "state.json")) and saved["names"] == {"box1": "2026-12-01", "vusolo4k": "2026-12-13"}
