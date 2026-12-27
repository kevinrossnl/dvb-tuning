"""atsc.xml with channel-lists-update.sh: only on a box with a tuner for ATSC (8VSB) or QAM-B cable. The tuner lines are
written after enigma2's code; no ATSC tuner was at hand."""
import pytest

from test_update_script import NIM_BOTH, NIM_CABLE, all_new, box, image, lists_dir, network_xml, run  # noqa: F401 (box: fixture)

NAMES = ["United States: all possible channels", "North America: cable HRC, scan list (QAM256)", "ATSC Terrestrial TV - 8VSB",
	"Tom & Jerry"]
NIM_ATSC = "NIM Socket 0:\n\tType: ATSC\n\tName: x\n"
NIM_QAMB = "NIM Socket 0:\n\tType: J83B\n\tName: x\n"


def atsc(names=None, tps=3, start=57000000):
	lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<!--", "\tFile created on a test day", "-->", "<locations>"]
	for name in names or NAMES:
		lines.append('\t<atsc name="%s" flags="1">' % name.replace("&", "&amp;"))
		lines += ['\t\t<transponder frequency="%d" modulation="6" />' % (start + 6000000 * i) for i in range(tps)]
		lines.append("\t</atsc>")
	return "\n".join(lines + ["</locations>"]) + "\n"


def lists(box, **kw):  # noqa: F811
	return str(lists_dir(box, dict(all_new(), **{"atsc.xml": atsc(**kw)})))


def enigma2(box):  # noqa: F811
	return box["root"] / "etc" / "enigma2"


@pytest.mark.parametrize("nim", [NIM_ATSC, NIM_QAMB, NIM_ATSC.replace("ATSC", "DVB-T2\n\tMode 0: DVB-T2\n\tMode 1: ATSC"),
	NIM_ATSC.replace("ATSC", "DVB-C ANNEX B")], ids=["8vsb", "qam-b", "multi-standard", "annex-b"])
def test_a_tuner_for_it_installs_the_list(box, nim):  # noqa: F811
	image(box, "oea", nim=nim)
	r = run(box, "-s", lists(box), "-c", "nl")
	assert r.returncode == 0, r.stdout + r.stderr
	assert (enigma2(box) / "atsc.xml").read_text() == atsc()
	assert not (enigma2(box) / "cables.xml").exists() and (enigma2(box) / "terrestrial.xml").exists() == ("DVB-T2" in nim)
	assert "installed 4 lists, 12 transponders" in r.stdout and "restart the GUI" in r.stdout
	r = run(box, "status")
	assert "ATSC or QAM-B cable yes" in r.stdout and "atsc.xml: %s" % (enigma2(box) / "atsc.xml") in r.stdout
	assert [l for l in run(box, "proposal").stdout.splitlines() if l.startswith("atsc")] == ["atsc\tall\t\t\t\tyes"]
	assert run(box, "-s", lists(box, tps=4)).returncode == 0
	assert run(box, "previous").returncode == 0 and (enigma2(box) / "atsc.xml").read_text() == atsc()
	assert run(box, "restore").returncode == 0 and not (enigma2(box) / "atsc.xml").exists()


@pytest.mark.parametrize("nim", [NIM_BOTH, NIM_CABLE, None], ids=["satellite-terrestrial-cable", "cable", "unknown"])
def test_a_box_without_such_a_tuner_never_hears_of_it(box, nim, tmp_path):  # noqa: F811
	image(box, "oea", nim=nim)
	folder = lists(box)
	for args in (["-s", folder], ["-l", "all", "-s", folder], ["status"], ["proposal"], ["previous"], ["restore"]):
		r = run(box, *args)
		assert r.returncode == 0, r.stdout + r.stderr
		assert "atsc" not in (r.stdout + r.stderr).replace(str(tmp_path), "").lower(), args
	assert not list(enigma2(box).glob("atsc*")) and "atsc" not in box["log"].read_text().replace(str(tmp_path), "").lower()


def test_a_cable_tuner_that_enigma2_is_set_to_use_for_atsc(box):  # noqa: F811
	image(box, "oea", nim=NIM_CABLE)
	settings = enigma2(box) / "settings"
	for text, on in (("config.Nims.0.atsc.configMode=nothing\n", False), ("config.Nims.4.atsc.configMode=enabled\n", False),
			("config.Nims.0.atsc.configMode=enabled\n", True), ("config.Nims.0.configModeATSC=True\n", True)):
		settings.write_text(text)
		assert ("ATSC" in run(box, "status").stdout) == on, text


def test_named_with_l_it_is_installed_without_a_tuner_and_restored(box):  # noqa: F811
	image(box, "oea", nim=NIM_CABLE)
	r = run(box, "-l", "atsc", "-s", lists(box))
	assert r.returncode == 0 and "no ATSC or QAM-B cable tuner" in r.stdout, r.stdout
	assert (enigma2(box) / "atsc.xml").exists() and not (enigma2(box) / "cables.xml").exists()
	assert "atsc.xml:" in run(box, "status").stdout
	assert run(box, "restore").returncode == 0 and not (enigma2(box) / "atsc.xml").exists()


@pytest.mark.parametrize("key", ["config.Nims.0.atsc.atsc", "config.Nims.0.atsc"])
def test_the_list_set_in_a_tuner_stays(box, key):  # noqa: F811
	image(box, "oea", nim=NIM_ATSC)
	(box["root"] / "etc" / "tuxbox" / "atsc.xml").write_text(atsc(NAMES + ["Old list"]))
	settings = enigma2(box) / "settings"
	settings.write_text(key + "=Old list\n")
	r = run(box, "-s", lists(box))
	assert r.returncode == 1 and "'Old list' is set in a tuner but not in the new list" in r.stdout, r.stdout
	assert not (enigma2(box) / "atsc.xml").exists()
	settings.write_text(key + "=Tom & Jerry\n")
	assert run(box, "-s", lists(box)).returncode == 0 and (enigma2(box) / "atsc.xml").exists()


@pytest.mark.parametrize("text, why", [
	(atsc(NAMES[:2]), "at least 3 expected"), (atsc().replace('frequency="57000000"', 'frequency="0"'), "without a frequency"),
	(network_xml("terrestrial"), "0 lists")], ids=["too-few", "no-frequency", "another-kind"])
def test_a_wrong_file_is_refused(box, text, why):  # noqa: F811
	image(box, "oea", nim=NIM_ATSC)
	r = run(box, "-s", str(lists_dir(box, {"atsc.xml": text})))
	assert r.returncode == 1 and why in r.stdout, r.stdout
	assert not (enigma2(box) / "atsc.xml").exists()
