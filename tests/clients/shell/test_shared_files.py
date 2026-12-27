"""The files that the plugin (channel_lists_update.py), the lite plugin and channel-lists-update.sh share on one box,
written by the one and read by the other: the index of the lists (also on one line, as older versions of the plugin kept
it), the settings of the lists, the tuners, the state of the plugin, and the marks and the choice next to a list."""
import hashlib
import json
import os
import re
import subprocess
import sys

import pytest

from dvbgen.parts import PART_KEYS
from test_lists_script import ROOT, SCRIPT, box, results, run, satellites, target, terrestrial, up  # noqa: F401 - box is a fixture

sys.path.insert(0, str(ROOT / "clients" / "enigma2-lite" / "plugin" / "ChannelListsUpdateLite"))
import logic  # noqa: E402

S = up.normalize({"upstream": "owner/repo", "token": "", "name": "box"})
HOLLAND = 'Holland "NL" \\ é 🦊 a/b, [x]: {y}'  # what JSON escapes, two bytes and four bytes, and signs of JSON itself


def workdir(box):
	return box["root"] / "etc" / "enigma2" / "channellistsupdate"


def one_line(index):
	"""As older versions of the plugin kept it: one line, the keys sorted, only ASCII."""
	return json.dumps(index, sort_keys=True)


FORMS = {
	"one-line-sorted": one_line,
	"one-line": json.dumps,
	"one-line-utf8": lambda index: json.dumps(index, ensure_ascii=False) + "\n",
	"compact": lambda index: json.dumps(index, separators=(",", ":")).replace("/", "\\/"),
	"indented": lambda index: json.dumps(index, indent="\t", sort_keys=True).replace("\n", "\r\n"),
}


def served(folder):
	"""The results as the plugin downloads them, from the same folder that the script gets with -s."""
	def transport(method, url, headers, body, timeout):
		marker = "/refs/heads/results/formats/enigma2/"
		path = folder / url.split(marker, 1)[1] if marker in url else folder / "none"
		return (200, path.read_bytes()) if path.is_file() else (404, b"{}")
	return transport


def plugin_update(box, src, countries, kind="terrestrial"):
	"""An update by the plugin in the same folders as the script."""
	context = {"conf": {"COUNTRIES": countries}, "settings": up.tuner_settings(""), "tuners": None, "timezone": "Europe/Amsterdam",
		"strength": "middle", "temporary_all": False, "zone_tab": (), "fingerprint": "f"}
	return up.update_network(kind, S, served(src), target=str(target(box, up.file_name(kind))), workdir=str(workdir(box)),
		state_path=str(workdir(box) / "state.json"), out=lambda text: None, image=str(box["tmp"] / "none.xml"),
		tuners={"cable", "terrestrial"}, lists=context)


def script_index_lines(path, shell):
	"""The index as the function of the script writes it: one part per line."""
	text = SCRIPT.read_text(encoding="utf-8")
	function = re.search(r"^index_lines\(\) \{\n.*?^\}\n", text, re.M | re.S).group(0)
	cmd = (["busybox", "sh"] if shell == "busybox" else [shell]) + ["-c", function + 'index_lines "$1"', "sh", str(path)]
	r = subprocess.run(cmd, capture_output=True)
	assert r.returncode == 0 and not r.stderr, r.stderr
	return r.stdout


# --- the index -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("form", FORMS)
def test_the_proposal_is_the_same_from_every_form_of_the_index(box, tmp_path, form):  # noqa: F811
	"""The plugin kept index.json on one line: the script, which reads it line by line, found no countries and no
	border area in it until its own first update."""
	src = results(tmp_path)
	(box["root"] / "etc" / "timezone").write_text("Europe/Berlin\n")
	kept = workdir(box) / "index.json"
	index = json.loads((src / "index.json").read_text(encoding="utf-8"))
	for p in index["parts"]:
		if p["code"] == "nl":
			p["name"] = "Côte d'Olanda, {NL}"
	kept.write_bytes(FORMS[form](index).encode("utf-8"))
	before = kept.read_bytes()
	r = run(box, "proposal")
	assert r.returncode == 0 and not r.stderr, r.stderr
	p = logic.parse_proposal(r.stdout)
	assert p["terrestrial"]["proposal"] == ["de"] and p["terrestrial"]["near"] == ["be", "nl"]
	assert [c for c, _name in p["terrestrial"]["have"]] == ["be", "de", "it", "nl"]
	assert dict(p["cables"]["have"]) == {"de": "Germany", "nl": "Côte d'Olanda, {NL}"}
	assert kept.read_bytes() == before and not list((box["tmp"] / "tmpfs").iterdir())  # reads only, leaves nothing


@pytest.mark.parametrize("form", FORMS)
def test_the_script_writes_every_form_as_the_published_index(box, tmp_path, form):  # noqa: F811
	src = results(tmp_path)
	index = json.loads((src / "index.json").read_text(encoding="utf-8"))
	index["parts"][1]["name"] = HOLLAND
	index["parts"][1]["later"] = {"b": [1, {"c": None}], "a": []}  # a key of a newer version stays, after the known ones
	path = tmp_path / "index.json"
	path.write_bytes(FORMS[form](index).encode("utf-8"))
	index = json.loads(path.read_bytes())  # the order of the keys in this form
	text = script_index_lines(path, box["shell"]).decode("utf-8")
	assert json.loads(text) == index
	lines = text.split("\n")
	assert lines[0].startswith('{"format": 1, "created": ') and lines[-2:] == ["}", ""]
	assert [x.rstrip(",") for x in lines if x.startswith('{"kind": ')] == [json.dumps(
		dict([(k, p[k]) for k in PART_KEYS] + [(k, p[k]) for k in p if k not in PART_KEYS]), ensure_ascii=False) for p in index["parts"]]


def test_the_published_index_on_one_line_comes_back_byte_for_byte(box, tmp_path):  # noqa: F811
	src = results(tmp_path)
	published = (src / "index.json").read_bytes()
	path = tmp_path / "index.json"
	for form in ("one-line", "one-line-utf8", "compact"):  # the keys in the order of the results
		path.write_bytes(FORMS[form](json.loads(published)).encode("utf-8"))
		assert script_index_lines(path, box["shell"]) == published


@pytest.mark.parametrize("text", ["", "{", "[]", "null", "not an index", '{"format": 2, "parts": []}', "half"])
def test_an_index_that_can_not_be_read_is_as_no_index(box, tmp_path, text):  # noqa: F811
	src = results(tmp_path)
	if text == "half":  # cut off by a full flash
		text = one_line(json.loads((src / "index.json").read_text()))
		text = text[:len(text) // 2]
	none = run(box, "proposal")
	(workdir(box) / "index.json").write_text(text)
	r = run(box, "proposal")
	assert r.returncode == 0 and r.stdout == none.stdout and not r.stderr, r.stderr
	assert not list((box["tmp"] / "tmpfs").iterdir())


def test_a_source_with_its_index_on_one_line(box, tmp_path):  # noqa: F811
	"""A source of its own that writes index.json anew: the parts are used, and the index is kept with one part per line."""
	src = results(tmp_path)
	published = (src / "index.json").read_bytes()
	old = hashlib.sha256(published).hexdigest()
	(src / "index.json").write_text(json.dumps(json.loads(published)))
	sums = (src / "SHA256SUMS").read_text()
	(src / "SHA256SUMS").write_text(sums.replace(old, hashlib.sha256((src / "index.json").read_bytes()).hexdigest()))
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))
	assert r.returncode == 0 and "put together from 2 parts: _common nl" in box["log"].read_text(), box["log"].read_text()
	assert (workdir(box) / "index.json").read_bytes() == published
	assert "nl  Netherlands" in run(box, "countries", "terrestrial", "-s", str(src)).stdout


def test_the_plugin_keeps_the_index_as_published(box, tmp_path):  # noqa: F811
	"""Byte for byte the file of the results, also over one of an older version; the script and the plugin then never
	rewrite the file of the other."""
	src = results(tmp_path)
	published = (src / "index.json").read_bytes()
	kept = workdir(box) / "index.json"
	kept.write_text(one_line(json.loads(published)))
	plugin_update(box, src, "nl")
	assert kept.read_bytes() == published
	inode = os.stat(kept).st_ino
	p = logic.parse_proposal(run(box, "proposal").stdout)
	assert p["terrestrial"]["near"] == ["be", "de"] and ("it", "Italy") in p["terrestrial"]["have"]
	assert run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src)).returncode == 0
	plugin_update(box, src, "nl")
	assert os.stat(kept).st_ino == inode


def test_the_plugin_reads_the_index_the_script_kept(box, tmp_path):  # noqa: F811
	src = results(tmp_path)
	assert run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src)).returncode == 0
	index = up.load_json(str(workdir(box) / "index.json"))
	p = up.suggest_networks("terrestrial", index, [], None, "Europe/Amsterdam", ())
	assert p["codes"] == ["nl"] and p["neighbours"] == ["be", "de"]


# --- the settings, the tuners ------------------------------------------------------------------------------------------

def test_the_settings_go_both_ways(box):  # noqa: F811
	"""Each writes its keys and leaves the other lines as they are, also a folder with a name that is not UTF-8."""
	conf = box["root"] / "etc" / "channel-lists-update.conf"
	own = b"# M\xfcsik\nDIR=/media/hdd/M\xfcsik\n"
	conf.write_bytes(own)
	up.write_lists_conf({"COUNTRIES": "nl,de", "POSITIONS": "19.2E", "SEARCH_LISTS": "extended"}, str(conf))
	assert conf.read_bytes().startswith(own)
	p = logic.parse_proposal(run(box, "proposal").stdout)
	assert p["satellites"]["choice"] == "19.2e" and p["cables"]["choice"] == p["terrestrial"]["choice"] == "nl,de"
	assert p["search"]["choice"] == "extended"
	for pair in ("COUNTRIES=", "CABLE_COUNTRIES=BE", "POSITIONS=30W-45E", "SEARCH_LISTS=short"):
		assert run(box, "set", pair).returncode == 0
	assert conf.read_bytes().startswith(own)
	got = up.read_lists_conf(str(conf))
	assert got == {"CABLE_COUNTRIES": "be", "POSITIONS": "30w-45e", "SEARCH_LISTS": "short"}
	assert up.parse_selection("satellites", got["POSITIONS"]) == ("range", (-300, 450))
	assert up.selection_text("terrestrial", got) == ""


def test_the_tuners_go_both_ways(box):  # noqa: F811
	path = workdir(box) / "tuners"
	up.remember_tuners_file([192, 130, 3592, 3601], path=str(path))
	assert logic.parse_proposal(run(box, "proposal").stdout)["satellites"]["proposal"] == ["-8", "130", "192"]
	up.remember_tuners_file([192], rotor=True, site=(5.1, 51.9), path=str(path))
	assert logic.parse_proposal(run(box, "proposal").stdout)["satellites"]["proposal"] == ["192", "rotor"]
	logic.write_tuners(logic.format_tuners([130, 192], False), str(path))
	assert up.read_tuners(str(path)) == {"positions": [130, 192], "rotor": False, "site": None}


def test_the_names_of_the_tuners_go_both_ways(box):  # noqa: F811
	"""The file of the lite plugin and the script (the plugin keeps these names in its state)."""
	path = workdir(box) / "region-names"
	rows = [["terrestrial", "Old é", "New", "done"], ["cables", "A", "B", "todo"]]
	logic.write_names(rows, str(path))
	(box["root"] / "etc" / "enigma2" / "settings").write_text("config.Nims.2.dvbt.terrestrial=New\n", encoding="utf-8")
	folder = target(box, "terrestrial.xml").parent
	(folder / "terrestrial.xml.orig").write_text(terrestrial().replace("BEL region 1", "Old é"), encoding="utf-8")
	assert run(box, "-l", "terrestrial", "restore").returncode == 0, box["log"].read_text()
	assert "terrestrial=Old é\n" in (box["root"] / "etc" / "enigma2" / "settings").read_text(encoding="utf-8")
	assert logic.read_names(str(path)) == [["cables", "A", "B", "todo"], ["terrestrial", "New", "Old é", "done"]]


# --- the state of the plugin, the marks and the choice of the script ----------------------------------------------------

def smaller(tmp_path):
	return results(tmp_path / "next", terrestrial({"BEL": 3, "DEU": 12, "ITA": 7, "NLD": 5}))


def test_the_script_knows_a_list_of_the_plugin_and_its_choice(box, tmp_path):  # noqa: F811
	src = results(tmp_path)
	plugin_update(box, src, "nl")
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(smaller(tmp_path)))
	assert r.returncode == 1 and "refused" in box["log"].read_text(), box["log"].read_text()


def test_the_plugin_knows_a_list_of_the_script_and_its_choice(box, tmp_path):  # noqa: F811
	src = results(tmp_path)
	assert run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src)).returncode == 0
	with pytest.raises(up.NetworkDeviation):
		plugin_update(box, smaller(tmp_path), "nl")


def test_the_script_does_not_take_its_own_old_choice_for_a_list_of_the_plugin(box, tmp_path):  # noqa: F811
	"""nl by the script, all by the plugin, nl by the script: another choice, not a list that lost its regions."""
	src = results(tmp_path)
	assert run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src)).returncode == 0
	plugin_update(box, src, "all")
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))
	assert r.returncode == 0 and "refused" not in box["log"].read_text(), box["log"].read_text()
	assert run(box, "-l", "terrestrial", "previous").returncode == 0  # the list of the plugin, with its choice
	r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))
	assert r.returncode == 0 and "refused" not in box["log"].read_text(), box["log"].read_text()


def test_the_plugin_does_not_take_its_own_old_choice_for_a_list_of_the_script(box, tmp_path):  # noqa: F811
	src = results(tmp_path)
	plugin_update(box, src, "nl")
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(src)).returncode == 0, box["log"].read_text()
	assert plugin_update(box, src, "nl")["action"] == "installed"
	up.restore_network("terrestrial", "previous", target=str(target(box, "terrestrial.xml")), workdir=str(workdir(box)),
		state_path=str(workdir(box) / "state.json"))
	assert plugin_update(box, src, "nl")["action"] == "installed"


# --- the user's own list -------------------------------------------------------------------------------------------------

def own_list(kind):
	"""A list of the user in /etc/enigma2, of before the plugin and the script."""
	text = {"satellites": satellites, "terrestrial": terrestrial}[kind]()
	return text.replace("\n<", "\n<!-- my own list -->\n<", 1).encode("utf-8")


def script_update(box, src, kind, choice):
	r = run(box, "-l", kind, "-p" if kind == "satellites" else "-c", choice, "-s", str(src))
	assert r.returncode == 0 and "installed" in box["log"].read_text(), box["log"].read_text()


def plugin_installs(box, src, kind, n):
	"""An installation by the plugin of a list that differs from the ones before (n)."""
	paths = {"target": str(target(box, kind + ".xml")), "workdir": str(workdir(box)), "state_path": str(workdir(box) / "state.json"),
		"image": str(box["tmp"] / "none.xml"), "force": True}
	data = (src / (kind + ".xml")).read_bytes().replace(b"\n<", b"\n<!-- %d -->\n<" % n, 1)
	if kind == "satellites":
		return up.install_satellites(data, **paths)
	return up.install_network(kind, data, **paths)


def plugin_restores(box, kind, which):
	paths = {"target": str(target(box, kind + ".xml")), "workdir": str(workdir(box)), "state_path": str(workdir(box) / "state.json")}
	return up.restore_satellites(which, **paths) if kind == "satellites" else up.restore_network(kind, which, **paths)


KINDS = [("satellites", "all"), ("terrestrial", "nl")]


@pytest.fixture
def src(tmp_path):
	"""The results, with enough satellites for the full list of the script."""
	folder = results(tmp_path)
	text = satellites(range(0, 600, 10))
	(folder / "satellites.xml").write_text(text, encoding="utf-8")
	sums = [x for x in (folder / "SHA256SUMS").read_text().splitlines() if not x.endswith("  satellites.xml")]
	sums.append("%s  satellites.xml" % hashlib.sha256(text.encode()).hexdigest())
	(folder / "SHA256SUMS").write_text("\n".join(sums) + "\n")
	return folder


@pytest.mark.parametrize("kind,choice", KINDS)
def test_the_own_list_after_the_script_and_then_the_plugin(box, src, kind, choice):  # noqa: F811
	"""The plugin kept the list of the script as the user's own (<file>.own): both ways back must give the real one."""
	own, path = own_list(kind), target(box, kind + ".xml")
	path.write_bytes(own)
	script_update(box, src, kind, choice)
	assert path.read_bytes() != own
	assert plugin_installs(box, src, kind, 1)["own_kept"] is True
	assert (workdir(box) / (kind + ".xml.own")).read_bytes() == own
	plugin_installs(box, src, kind, 2)
	plugin_restores(box, kind, "own")
	assert path.read_bytes() == own
	plugin_installs(box, src, kind, 3)
	assert run(box, "-l", kind, "restore").returncode == 0
	assert path.read_bytes() == own


@pytest.mark.parametrize("kind", ["satellites", "terrestrial"])
def test_the_own_list_when_the_plugin_finds_the_list_of_the_script(box, src, kind):  # noqa: F811
	"""Both get the same published list: the plugin has nothing to install and only records it, and the own list is kept
	then; after it the list counts as one of the plugin."""
	own, path = own_list(kind), target(box, kind + ".xml")
	path.write_bytes(own)
	script_update(box, src, kind, "all")
	published = path.read_bytes()
	paths = {"target": str(path), "workdir": str(workdir(box)), "state_path": str(workdir(box) / "state.json")}
	if kind == "satellites":
		up.install_satellites(published, image=str(box["tmp"] / "none.xml"), **paths)
	else:
		up.install_network(kind, published, image=str(box["tmp"] / "none.xml"), **paths)
	assert path.read_bytes() == published
	plugin_installs(box, src, kind, 1)
	plugin_restores(box, kind, "own")
	assert path.read_bytes() == own


@pytest.mark.parametrize("kind,choice", KINDS)
def test_the_own_list_after_the_plugin_and_then_the_script(box, src, kind, choice):  # noqa: F811
	"""The script kept the list of the plugin as the one of before the first update (<file>.orig)."""
	own, path = own_list(kind), target(box, kind + ".xml")
	path.write_bytes(own)
	plugin_installs(box, src, kind, 1)
	theirs = path.read_bytes()
	script_update(box, src, kind, choice)
	assert (path.parent / (kind + ".xml.orig")).read_bytes() == own
	assert run(box, "-l", kind, "previous").returncode == 0
	assert path.read_bytes() == theirs  # one step back is still the list of the plugin
	script_update(box, src, kind, choice)
	assert run(box, "-l", kind, "restore").returncode == 0, box["log"].read_text()
	assert path.read_bytes() == own
	plugin_installs(box, src, kind, 2)
	script_update(box, src, kind, choice)
	plugin_restores(box, kind, "own")
	assert path.read_bytes() == own


@pytest.mark.parametrize("own", [True, False], ids=["own-list", "no-own-list"])
def test_the_own_list_when_the_script_finds_the_list_of_the_plugin(box, src, own):  # noqa: F811
	"""The other way round: the script has nothing to install, and its restore gives the own list, or the image's."""
	path = target(box, "terrestrial.xml")
	if own:
		path.write_bytes(own_list("terrestrial"))
	up.install_network("terrestrial", (src / "terrestrial.xml").read_bytes(), target=str(path), workdir=str(workdir(box)),
		state_path=str(workdir(box) / "state.json"), image=str(box["tmp"] / "none.xml"))
	for _ in range(2):
		assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(src)).returncode == 0
	assert "unchanged" in box["log"].read_text() and "installed" not in box["log"].read_text()
	assert run(box, "-n", "-l", "terrestrial", "restore").returncode == 0 and path.exists()
	assert run(box, "-l", "terrestrial", "restore").returncode == 0
	assert path.read_bytes() == own_list("terrestrial") if own else not path.exists()


@pytest.mark.parametrize("kind,choice", KINDS)
def test_without_an_own_list_both_go_back_to_the_list_of_the_image(box, src, kind, choice):  # noqa: F811
	path, image = target(box, kind + ".xml"), box["root"] / "etc" / "tuxbox" / (kind + ".xml")
	image.write_bytes(own_list(kind))
	script_update(box, src, kind, choice)
	assert not plugin_installs(box, src, kind, 1)["own_kept"]
	assert not (workdir(box) / (kind + ".xml.own")).exists()  # no "Put your own list back" with a list of ours
	assert run(box, "-l", kind, "restore").returncode == 0
	assert not path.exists() and image.read_bytes() == own_list(kind)
	plugin_installs(box, src, kind, 2)
	script_update(box, src, kind, choice)
	assert not (path.parent / (kind + ".xml.orig")).exists()
	assert run(box, "-l", kind, "restore").returncode == 0
	assert not path.exists() and "is used again" in box["log"].read_text()


@pytest.mark.parametrize("kind,choice", KINDS)
def test_an_own_list_of_after_the_way_back_to_the_image_is_kept(box, src, kind, choice):  # noqa: F811
	"""The plugin removes the list of the script (the image's again); a list the user puts there then is no list of the
	script, whose mark is gone with it."""
	path, own = target(box, kind + ".xml"), own_list(kind)
	script_update(box, src, kind, choice)
	plugin_restores(box, kind, "image")
	assert sorted(p.name for p in path.parent.iterdir() if p.name.startswith(kind)) == []
	path.write_bytes(own)
	assert plugin_installs(box, src, kind, 1)["own_kept"] is True
	assert (workdir(box) / (kind + ".xml.own")).read_bytes() == own


def mine(kind, n):
	return own_list(kind).replace(b"my own list", b"my own list %d" % n, 1)


def script_installs(box, src, kind, n, *more):
	"""An installation by the script of a list that differs from the ones before (n)."""
	folder = box["tmp"] / ("changed%d" % n)
	folder.mkdir()
	(folder / (kind + ".xml")).write_bytes((src / (kind + ".xml")).read_bytes().replace(b"\n<", b"\n<!-- %d -->\n<" % n, 1))
	r = run(box, "-l", kind, "-c", "all", "-p", "all", "-s", str(folder), *more)
	assert r.returncode == 0 and "installed" in r.stdout, r.stdout


@pytest.mark.parametrize("kind", ["satellites", "terrestrial"])
def test_an_own_list_put_over_the_first_one_of_the_script_is_kept(box, src, kind):  # noqa: F811
	"""The mark or the .orig of the script said "a list of ours", whatever was there: after two updates the user's was gone."""
	path = target(box, kind + ".xml")
	script_installs(box, src, kind, 1)
	path.write_bytes(mine(kind, 1))
	assert "not written by this script" in [x for x in run(box, "status").stdout.splitlines() if x.startswith(kind)][0]
	script_installs(box, src, kind, 2)
	assert "not a list of this project" in box["log"].read_text()
	script_installs(box, src, kind, 3)
	path.write_bytes(mine(kind, 2))
	script_installs(box, src, kind, 4)
	script_installs(box, src, kind, 5)
	for n in (2, 1, 2):  # the last one first; asked again: the other one
		assert run(box, "-l", kind, "restore").returncode == 0
		assert path.read_bytes() == mine(kind, n), box["log"].read_text()
	script_installs(box, src, kind, 6)
	assert run(box, "-l", kind, "restore").returncode == 0 and path.read_bytes() == mine(kind, 2)


@pytest.mark.parametrize("command", ["restore", "previous"])
def test_going_back_with_the_script_keeps_an_own_list_as_well(box, src, command):  # noqa: F811
	path = target(box, "terrestrial.xml")
	for n in (1, 2):
		script_installs(box, src, "terrestrial", n)
	path.write_bytes(mine("terrestrial", 1))
	assert run(box, "-l", "terrestrial", command).returncode == 0
	if command == "previous":
		assert path.read_bytes() != mine("terrestrial", 1)
		assert run(box, "-l", "terrestrial", "restore").returncode == 0
	assert path.read_bytes() == mine("terrestrial", 1), box["log"].read_text()


@pytest.mark.parametrize("kind", ["satellites", "terrestrial"])
def test_an_own_list_put_there_later_is_known_by_both(box, src, kind):  # noqa: F811
	path = target(box, kind + ".xml")
	path.write_bytes(mine(kind, 1))
	script_installs(box, src, kind, 1)
	path.write_bytes(mine(kind, 2))
	assert plugin_installs(box, src, kind, 2)["own_kept"] is True  # not a list of the script, whatever is next to it
	plugin_installs(box, src, kind, 3)
	plugin_restores(box, kind, "own")
	assert path.read_bytes() == mine(kind, 2)
	path.write_bytes(mine(kind, 3))
	script_installs(box, src, kind, 4)
	assert plugin_installs(box, src, kind, 5)["own_kept"] is True  # the lists the script kept
	script_installs(box, src, kind, 6)
	plugin_restores(box, kind, "own")
	assert path.read_bytes() == mine(kind, 3)
	script_installs(box, src, kind, 7, "-f")  # the list the plugin put back counts as one of the plugin
	assert run(box, "-l", kind, "restore").returncode == 0 and path.read_bytes() == mine(kind, 3)


def test_without_a_tool_for_the_sha1_a_list_next_to_the_marks_is_one_of_the_script(box, src):  # noqa: F811
	"""An image without sha1sum and openssl: as before, the list of the script is never kept as the user's own."""
	path = target(box, "terrestrial.xml")
	path.write_bytes(mine("terrestrial", 1))
	for n in (1, 2):
		script_installs(box, src, "terrestrial", n)
		(path.parent / "terrestrial.xml.channel-lists-update.sha1").unlink()
	assert not (path.parent / "terrestrial.xml.orig-later").exists()
	assert plugin_installs(box, src, "terrestrial", 3)["own_kept"] is True
	assert (workdir(box) / "terrestrial.xml.own").read_bytes() == mine("terrestrial", 1)
	assert not (workdir(box) / "terrestrial.xml.own-later").exists()


# --- one run at a time, the plugin and the script together -----------------------------------------------------------------

def test_the_script_waits_for_the_plugin(box, src):  # noqa: F811
	with up.JobLock(str(workdir(box) / "lock")):
		r = run(box, "-l", "terrestrial", "-c", "all", "-s", str(src))
	assert r.returncode == 1 and "busy" in r.stdout and not target(box, "terrestrial.xml").exists()
	assert not list((box["tmp"] / "tmpfs").iterdir())
	assert run(box, "-l", "terrestrial", "-c", "all", "-s", str(src)).returncode == 0


def test_the_plugin_waits_for_the_script(tmp_path, monkeypatch):
	"""Also on an image without flock: then only the folder of the script says that it runs."""
	lock = tmp_path / "channel-lists-update.lock"
	monkeypatch.setattr(up, "SCRIPT_LOCK", str(lock))
	lock.mkdir()
	(lock / "pid").write_text("%d\n" % os.getpid())
	with pytest.raises(up.Busy):
		up.JobLock(str(tmp_path / "lock")).acquire()
	gone = subprocess.Popen(["true"])
	gone.wait()
	(lock / "pid").write_text("%d\n" % gone.pid)  # a script that was killed
	with up.JobLock(str(tmp_path / "lock")):
		pass


# --- the same limits -------------------------------------------------------------------------------------------------------

BASE = list(range(0, 1000, 10))  # 100 positions with one transponder each
DEVIATIONS = {  # the positions of the next list, and the transponders of each: installed or refused
	"the-same": (BASE, 1, True), "ten-percent-gone": (BASE[10:], 1, True), "eleven-gone": (BASE[11:], 1, False),
	"others-instead": ([p + 1000 for p in BASE[:11]] + BASE[11:], 1, False), "gone-but-more-transponders": (BASE[20:], 2, False),
	"twice-as-many": (BASE, 2, True), "three-times": (BASE, 3, False)}


@pytest.mark.parametrize("name", DEVIATIONS)
def test_the_script_and_the_plugin_refuse_the_same_satellites(box, name):  # noqa: F811
	positions, each, fits = DEVIATIONS[name]

	def as_list(positions, each):
		return "\n".join(line for text in satellites(positions).splitlines() for line in [text] * (each if "<transponder" in text else 1)) + "\n"
	folders = []
	for n, text in enumerate((as_list(BASE, 1), as_list(positions, each).replace("<satellites>", "<!-- next -->\n<satellites>"))):
		folders.append(box["tmp"] / ("src%d" % n))
		folders[n].mkdir()
		(folders[n] / "satellites.xml").write_text(text)
	args = ("-l", "satellites", "-p", "all", "-s")
	assert run(box, *args, str(folders[0])).returncode == 0
	assert run(box, *args, str(folders[1])).returncode == (0 if fits else 1), box["log"].read_text()
	where = {"target": str(box["tmp"] / "satellites.xml"), "workdir": str(box["tmp"] / "work"), "state_path": str(box["tmp"] / "work" / "state.json"),
		"image": str(box["tmp"] / "none.xml")}
	up.install_satellites((folders[0] / "satellites.xml").read_bytes(), **where)
	if fits:
		assert up.install_satellites((folders[1] / "satellites.xml").read_bytes(), **where)["action"] == "installed"
	else:
		with pytest.raises(up.SatellitesDeviation):
			up.install_satellites((folders[1] / "satellites.xml").read_bytes(), **where)


def test_half_an_original_of_the_script_is_not_kept_as_the_own_list(box, src):  # noqa: F811
	"""An older version of the script on a full flash left half a .orig: there is no whole own list to keep."""
	path = target(box, "terrestrial.xml")
	path.write_bytes(own_list("terrestrial"))
	script_update(box, src, "terrestrial", "nl")
	(path.parent / "terrestrial.xml.orig").write_bytes(own_list("terrestrial")[:500])
	assert not plugin_installs(box, src, "terrestrial", 1)["own_kept"]
	assert not (workdir(box) / "terrestrial.xml.own").exists()


def test_a_first_list_that_does_not_fit_leaves_no_mark(box, src):  # noqa: F811
	"""The mark says that the script wrote the list: without the list it made a later one of the user a list of ours."""
	if box["shell"] == "busybox":
		pytest.skip("busybox sh runs its own cp applet, not the fake one in PATH")
	bin_dir = box["tmp"] / "bin"
	bin_dir.mkdir()
	(bin_dir / "cp").write_text("#!/bin/sh\nexit 1\n")
	(bin_dir / "cp").chmod(0o755)
	old, os.environ["PATH"] = os.environ["PATH"], f"{bin_dir}:{os.environ['PATH']}"
	try:
		r = run(box, "-l", "terrestrial", "-c", "nl", "-s", str(src))
	finally:
		os.environ["PATH"] = old
	assert r.returncode == 1 and "flash full" in box["log"].read_text()
	assert not list((box["root"] / "etc" / "enigma2").glob("terrestrial.xml*"))
