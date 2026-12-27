"""The generator writes the commit of a run in the head of a list. A new commit alone is no new list for a receiver: the
plugin and the shell scripts say "unchanged", with the real writer and the real clients."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from test_channel_lists_update import OE, paths, up
from test_network_files import paths as net_paths

from dvbgen import networks, parts, run_info
from dvbgen.formats import kaffeine, neutrino, registry, satxml
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder

ROOT = Path(__file__).resolve().parents[3]
RUNS = (("2026-12-23 00:33 UTC", "3071c9d5" * 5), ("2026-12-24 00:39 UTC", "af2d3c5b" * 5))


@pytest.fixture
def in_run(tmp_path, monkeypatch):
	"""in_run(n, make): what make() writes in run n."""
	def call(n, make):
		path = tmp_path / "run.json"
		path.write_text(json.dumps({"format": 1, "generated": RUNS[n][0], "commit": RUNS[n][1], "run": None}))
		monkeypatch.setenv(run_info.ENV, str(path))
		return make().encode("utf-8")
	return call


def nets(kind):
	tps = [CableTransponder(306000 + 8000 * i, 6900000) for i in range(3)] if kind == CABLE else \
		[TerrestrialTransponder(474000000 + 8000000 * i) for i in range(3)]
	return [Network(f"NL-r{i}", f"Region {i}", "NLD", 9, tps) for i in range(12)]


MAKERS = {"satellites": lambda: satxml.format(satxml.parse(OE.decode("utf-8"))),
	"cables": lambda: networks.write(CABLE, nets(CABLE)), "terrestrial": lambda: networks.write(TERRESTRIAL, nets(TERRESTRIAL))}


def test_the_commit_is_on_the_line_of_the_time(in_run):
	for make in MAKERS.values():
		text = in_run(1, make).decode()
		(line,) = [line for line in text.splitlines() if "af2d3c5b" in line]
		assert line == "\tFile created on Thursday, 24th of December 2026 00:39:00 [UTC], commit " + RUNS[1][1]
		assert satxml.created_text(text) == parts.created_of(text.encode()) == "Thursday, 24th of December 2026 00:39:00 [UTC]"
		assert up.created_on(text.encode()).isoformat() == kaffeine.day(satxml.header_line(text)) == "2026-12-24"


def test_a_list_made_outside_a_run_has_no_commit(monkeypatch):
	monkeypatch.delenv(run_info.ENV, raising=False)
	assert "commit" not in MAKERS["cables"]().split("-->")[0]


@pytest.mark.parametrize("kind", list(MAKERS))
def test_the_plugin_says_unchanged(in_run, tmp_path, kind):
	old, new = in_run(0, MAKERS[kind]), in_run(1, MAKERS[kind])
	assert old != new
	if kind == "satellites":
		target, work, state, image = paths(tmp_path)
		install = lambda data: up.install_satellites(data, target, work, state, image=image)
	else:
		p = net_paths(tmp_path, kind)
		target, install = p["target"], lambda data: up.install_network(kind, data, force=True, **p)
	assert install(old)["action"] == "installed"
	assert install(new)["action"] == "unchanged"
	assert Path(target).read_bytes() == old


def shells():
	return [s for s in (["sh"], ["dash"], ["busybox", "sh"]) if shutil.which(s[0])]


@pytest.mark.parametrize("shell", shells(), ids=" ".join)
def test_the_shell_scripts_say_the_same_list(in_run, tmp_path, shell):
	"""same_list of clients/shell/lists-common.sh, for the lists and for the files of Neutrino made from them."""
	def same(old, new):
		(tmp_path / "old").write_bytes(old)
		(tmp_path / "new").write_bytes(new)
		return subprocess.run([*shell, "-c", '. "$1"; same_list "$2" "$3"', "x", str(ROOT / "clients" / "shell" / "lists-common.sh"),
			str(tmp_path / "new"), str(tmp_path / "old")], capture_output=True).returncode == 0

	def for_neutrino():
		(tmp_path / "satellites.xml").write_text(MAKERS["satellites"]())
		files, _ = neutrino.export({"satellite": satxml.read(str(tmp_path / "satellites.xml"))},
			header=registry.created_header(str(tmp_path / "satellites.xml")))
		return files["satellites.xml"]
	for make in [*MAKERS.values(), for_neutrino]:
		old, new = in_run(0, make), in_run(1, make)
		assert RUNS[1][1].encode() in new and old != new
		assert same(old, new)
		own_line = lambda data, commit: data.replace(b", commit " + commit.encode(), b"\n\tcommit " + commit.encode())
		assert not same(own_line(old, RUNS[0][1]), own_line(new, RUNS[1][1]))  # why it may not get a line of its own
