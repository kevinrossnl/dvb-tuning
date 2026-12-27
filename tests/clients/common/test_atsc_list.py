"""atsc.xml on the box: only with a tuner for ATSC (8VSB) or QAM-B cable, always the whole file, with the checks, backup
and restore of the other lists. No ATSC tuner was at hand: the tuner lines are written after enigma2's code
(lib/dvb/frontend.cpp, Components/NimManager.py), not taken from a receiver."""
import json
import os

import pytest

from dvbgen.formats import networkxml
from dvbgen.model import AtscTransponder, Network
from test_network_files import Server, paths, settings, up

NAMES = ["United States: all possible channels", "Canada: all possible channels",
	"North America: cable HRC, scan list (QAM256)", "ATSC Terrestrial TV - 8VSB"]


def atsc(names=tuple(NAMES), per=3):
	"""As the generator writes it (dvbgen/formats/networkxml.py)."""
	return networkxml.format_atsc([Network("XX-%d" % n, name, transponders=[
		AtscTransponder(frequency_hz=57000000 + 6000000 * i, modulation=5 if "cable" in name else 6, system=int("cable" in name))
		for i in range(per)]) for n, name in enumerate(names)]).encode("utf-8")


def sockets(tmp_path, *lines):
	path = tmp_path / "nim_sockets"
	path.write_text("".join("NIM Socket %d:\n\t%s\n\tName: x\n" % (n, line) for n, line in enumerate(lines)))
	return str(path)


@pytest.mark.parametrize("line, found", [
	("Type: ATSC", {"atsc"}), ("Type: atsc", {"atsc"}), ("Type: DVB-T2\n\tMode 0: DVB-T2\n\tMode 1: ATSC", {"terrestrial", "atsc"}),
	("Type: DVB-C\n\tMode 0: DVB-C\n\tMode 1: ATSC", {"cable", "atsc"}),
	("Type: J83B", {"atsc"}), ("Type: J.83 Annex B", {"atsc"}), ("Type: DVB-C ANNEX B", {"atsc"}), ("Type: DVBC_ANNEX_B", {"atsc"}),
	("Type: QAM-B", {"atsc"}), ("Type: J83A", {"cable"}), ("Type: DVB-C ANNEX A", {"cable"}), ("Type: DVB-C", {"cable"}),
	("Type: DVB-C2", {"cable"}), ("Type: DVB-S2X", {"satellite"}), ("empty", set())])
def test_the_tuners_of_the_box(tmp_path, line, found):
	assert up.tuner_deliveries(sockets(tmp_path, line), str(tmp_path / "none")) == found


@pytest.mark.parametrize("text, on", [
	("config.Nims.1.atsc.configMode=enabled\n", True), ("config.Nims.1.configModeATSC=True\n", True),
	("config.Nims.1.configModeATSC=true\n", True), ("config.Nims.1.atsc.configMode=nothing\nconfig.Nims.1.atsc.atsc=x\n", False),
	("config.Nims.1.configModeATSC=False\n", False), ("config.Nims.1.dvbc.configMode=enabled\n", False),
	("config.Nims.7.atsc.configMode=enabled\n", False), ("", False)])  # 7: a tuner that is gone (a USB stick)
def test_a_cable_tuner_that_enigma2_is_set_to_use_for_atsc(tmp_path, text, on):
	"""A DVB-C tuner that can do QAM-B too says only DVB-C; a European box never gets there by itself."""
	conf = tmp_path / "settings"
	conf.write_text(text)
	assert up.tuner_deliveries(sockets(tmp_path, "Type: DVB-S2", "Type: DVB-C"), str(conf)) == {"satellite", "cable"} | (
		{"atsc"} if on else set())


def test_the_file_of_the_generator_is_valid():
	info = up.validate_network(atsc(), "atsc")
	assert (info["networks"], info["transponders"]) == (4, 12)


@pytest.mark.parametrize("change, match", [
	((b'frequency="57000000"', b'frequency="0"'), "enigma2 would not read it"), ((b'modulation="6"', b'modulation="9"'), "modulation"),
	((b"<atsc ", b"<terrestrial "), "no <atsc> with a name")])
def test_an_unusable_file_is_refused(change, match):
	with pytest.raises(up.UploadError, match=match):
		up.validate_network(atsc().replace(*change).replace(b"</atsc>", b"</terrestrial>" if b"terrestrial" in change[1] else b"</atsc>"), "atsc")
	with pytest.raises(up.UploadError, match="at least 3"):
		up.validate_network(atsc(NAMES[:2]), "atsc")


@pytest.fixture
def box(tmp_path, monkeypatch):
	(tmp_path / "settings").write_text("")
	monkeypatch.setattr(up, "ENIGMA2_SETTINGS", str(tmp_path / "settings"))
	return tmp_path


def update(box, data, **kw):
	srv = Server({"formats/enigma2/atsc.xml": data, "metadata/atsc-changes.json": json.dumps({"generated": "x", "networks": [],
		"counts": {"new_transponders": 2}}).encode()})
	out = []
	kw = dict(paths(box, "atsc"), tuners={"atsc"}, out=out.append, **kw)
	return up.update_network("atsc", settings(), srv, **kw), srv, out


def test_the_whole_file_also_with_a_choice_of_countries(box):
	lists = up.lists_context(timezone="Europe/Amsterdam", strength="middle")
	lists["conf"] = {"COUNTRIES": "nl"}
	first = atsc()  # has the time in it
	r, srv, out = update(box, first, lists=lists)
	assert r["action"] == "installed" and "4 lists, 12 transponders" in out[-1]
	assert [u.rsplit("/", 1)[-1] for u in srv.requests] == ["atsc.xml", "SHA256SUMS"]  # no index, no table of region names
	r, _srv, _out = update(box, atsc(per=4))
	state = json.loads((box / "enigma2" / "channellistsupdate" / "state.json").read_text())["atsc"]
	assert r["action"] == "installed" and state["changes"]["transponders_added"] == 2  # from atsc-changes.json
	kw = {k: v for k, v in paths(box, "atsc").items() if k != "image"}
	up.restore_network("atsc", "previous", **kw)
	assert (box / "enigma2" / "atsc.xml").read_bytes() == first
	up.restore_network("atsc", "image", **kw)
	assert not (box / "enigma2" / "atsc.xml").exists()


def test_nothing_without_such_a_tuner(box):
	srv = Server({"formats/enigma2/atsc.xml": atsc()})
	with pytest.raises(up.NoTuner, match="no ATSC or QAM-B cable tuner"):
		up.update_network("atsc", settings(), srv, tuners={"satellite", "cable", "terrestrial"}, **paths(box, "atsc"))
	assert srv.requests == []
	assert up.network_kinds({"satellite", "cable", "terrestrial"}) == ["cables", "terrestrial"]
	assert up.network_kinds({"atsc"}) == ["atsc"]


@pytest.mark.parametrize("key", ["config.Nims.0.atsc.atsc", "config.Nims.0.atsc"])
def test_the_list_set_in_a_tuner_stays(box, key):
	"""enigma2 keeps it by name and would silently take the first list of the file when the name is gone."""
	(box / "tuxbox").mkdir()
	(box / "tuxbox" / "atsc.xml").write_bytes(atsc(NAMES + ["Old list"]))
	(box / "settings").write_text(key + "=Old list\n")
	with pytest.raises(up.UploadError, match="set in a tuner but not in the list: Old list"):
		update(box, atsc())
	assert not (box / "enigma2" / "atsc.xml").exists()
	(box / "settings").write_text(key + "=" + NAMES[0] + "\n")
	assert update(box, atsc())[0]["action"] == "installed"
	(box / "settings").write_text(key + "=A name no file has\n")  # nothing to lose
	assert update(box, atsc(per=4))[0]["action"] == "installed"


def test_the_command_line(box, monkeypatch):
	conf = box / "conf"
	conf.write_text("[upload]\nupstream = org/dvbgen\n")
	monkeypatch.setattr(up, "network_target", lambda kind: str(box / (kind + ".xml")))
	monkeypatch.setattr(up, "network_image", lambda kind: str(box / ("image-" + kind + ".xml")))
	monkeypatch.setattr(up, "tuner_deliveries", lambda *a: {"cable"})
	srv, out = Server({"formats/enigma2/atsc.xml": atsc()}), []
	assert up.main(["--config", str(conf), "--update-atsc"], transport=srv, out=out.append) == 0
	assert out == ["atsc.xml: this box has no ATSC or QAM-B cable tuner, nothing to do"] and not srv.requests
	assert up.main(["--config", str(conf), "--update-atsc", "--dry-run", "--pretend-tuner", "atsc"], transport=srv, out=out.append) == 0
	assert "would install 4 lists, 12 transponders" in out[-1] and not os.path.exists(str(box / "atsc.xml"))
	assert up.main(["--config", str(conf), "--restore-atsc", "image"], transport=srv, out=out.append) in (0, 1)
