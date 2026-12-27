"""The layout of the results branch (dvbgen/layout.py, scripts/results/layout.py): only README.md,
LICENSE, SOURCES.md, CHANGES.md and SHA256SUMS at the top; the lists in formats/enigma2/, the dvbv5 files in
formats/dvbv5/, the JSON files in metadata/, the reports in reports/; links between the Markdown files follow."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import layout
from dvbgen.formats import registry

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "results" / "layout.py"


PROVENANCE = '[{"network": "NL-ziggo", "name": "Ziggo", "transponder": "474 MHz 6875 kS/s", "sources": ["a"], "fields": {}, "disputed": []}]'


def flat(tmp_path):
	"""A folder as compare.sh writes it."""
	out = tmp_path / "out"
	files = {
		"satellites.xml": "<satellites/>\n", "cables.xml": "<cables/>\n", "terrestrial.xml": "<locations/>\n",
		"satellites-changes.json": "{}", "cables-provenance.json": PROVENANCE, "terrestrial-retention.json": "{}",
		"satellites-positions.json": "{}", "satellites-reception.json": "{}", "terrestrial-official.json": "{}",
		"monitor.json": "{}", "satellites-positions.md": "# P\n\n[back](README.md) [prov](satellites-provenance.json)\n",
		"satellites-reception.md": "# R\n", "CHANGES.md": "# C\n", "SOURCES.md": "# S\n", "LICENSE": "GPL\n",
		"README.md": ("# Results\n\n[satellites.xml](satellites.xml) · [dvbv5/](dvbv5/) · [pos](satellites-positions.md#gate) · "
			"[r](reports/satellites-fields.md) · [s](sources/satellites/openpli.xml) · [web](https://example.org/x.json) · "
			"[anchor](#run) · [main](../../blob/main/docs/x.md)\n"),
		"reports/satellites-fields.md": "# F\n\n[up](../README.md) [list](../satellites.xml) [d](../dvbv5/dvb-s/Astra-19.2E)\n",
		"sources/satellites/openpli.xml": "<satellites/>\n", "services/README.md": "# Services\n",
		"dvbv5/README.md": "# dvbv5\n",
		"dvbv5/dvb-s/Astra-19.2E": "# 19.2E Astra\n\n[CHANNEL]\n\tDELIVERY_SYSTEM = DVBS\n\tFREQUENCY = 11229000\n"
			"\tPOLARIZATION = VERTICAL\n\tSYMBOL_RATE = 22000000\n",
	}
	for name, text in files.items():
		(out / name).parent.mkdir(parents=True, exist_ok=True)
		(out / name).write_text(text)
	return out


def tree(out):
	return sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())


def test_every_file_goes_to_its_place(tmp_path):
	out = flat(tmp_path)
	moves = layout.apply(str(out))
	assert moves["satellites.xml"] == "formats/enigma2/satellites.xml"
	assert tree(out) == sorted([
		"CHANGES.md", "LICENSE", "README.md", "SOURCES.md",
		"formats/README.md", "formats/enigma2/cables.xml", "formats/enigma2/satellites.xml", "formats/enigma2/terrestrial.xml",
		"formats/dvbv5/README.md", "formats/dvbv5/dvb-s/Astra-19.2E", "formats/dvbv5/dvbv5.tar.gz",
		"provenance/cables/nl.json", "state/monitor.json", "metadata/satellites-changes.json",
		"metadata/satellites-positions.json", "metadata/satellites-reception.json", "metadata/terrestrial-official.json",
		"state/terrestrial-retention.json",
		"reports/satellites-fields.md", "reports/satellites-positions.md", "reports/satellites-reception.md",
		"services/README.md", "sources/satellites/openpli.xml"])
	assert layout.check(str(out)) == []
	top = sorted(p.name for p in out.iterdir())
	assert top == sorted(set(layout.TOP_FILES) - {"SHA256SUMS"} | set(layout.TOP_FOLDERS) )


def test_the_links_follow_the_files(tmp_path):
	out = flat(tmp_path)
	layout.apply(str(out))
	readme = (out / "README.md").read_text()
	assert "[satellites.xml](formats/enigma2/satellites.xml)" in readme
	assert "[formats/dvbv5/](formats/dvbv5/)" in readme  # a folder link gets its new path as text
	assert "[pos](reports/satellites-positions.md#gate)" in readme and "[r](reports/satellites-fields.md)" in readme
	assert "[s](sources/satellites/openpli.xml)" in readme and "[web](https://example.org/x.json)" in readme
	assert "[anchor](#run)" in readme and "[main](../../blob/main/docs/x.md)" in readme
	moved = (out / "reports" / "satellites-positions.md").read_text()  # moved one level down
	assert "[back](../README.md)" in moved and "[prov](../provenance/satellites)" in moved
	stayed = (out / "reports" / "satellites-fields.md").read_text()
	assert "[up](../README.md) [list](../formats/enigma2/satellites.xml) [d](../formats/dvbv5/dvb-s/Astra-19.2E)" in stayed


def test_place_and_find():
	assert layout.place("cables-changes.json") == "metadata/cables-changes.json"
	assert layout.place("satellites-reception.md") == "reports/satellites-reception.md"
	assert layout.place("dvbv5/dvb-t/uk-X") == "formats/dvbv5/dvb-t/uk-X"
	assert layout.place("sources/cables/x.xml") == "sources/cables/x.xml" and layout.place("SHA256SUMS") == "SHA256SUMS"
	for bad in ("stray.txt", "odd/x"):
		with pytest.raises(ValueError):
			layout.place(bad)


def test_find_gives_the_one_place_of_a_file(tmp_path):
	(tmp_path / "satellites.xml").write_text("flat")
	assert layout.find(str(tmp_path), "satellites.xml") == str(tmp_path / "formats" / "enigma2" / "satellites.xml")
	assert layout.find("x", "atsc-retention.json") == os.path.join("x", "state", "atsc-retention.json")


@pytest.mark.parametrize("path, status", [
	("SHA256SUMS", layout.FIXED), ("README.md", layout.INFO), ("formats/enigma2/cables/nl.xml", layout.FIXED),
	("formats/README.md", layout.INFO), ("services/satellites/19.2e/lamedb5", layout.FIXED), ("services/cables/README.md", layout.INFO),
	("metadata/run.json", layout.FIXED), ("metadata/atsc-changes.json", layout.FIXED), ("metadata/cables-region-map.json", layout.FIXED),
	("metadata/left-out.json", layout.INFO), ("provenance/terrestrial/nl.json", layout.INFO), ("provenance/satellites/0.8w.json", layout.INFO),
	("reports/terrestrial/xx.md", layout.INFO), ("reports/run.md", layout.INFO), ("reports/SHA256SUMS", layout.INFO),
	("sources/cables/nl-ziggo.xml", layout.INFO), ("state/satellites-retention.json", layout.INTERNAL),
	("state/monitor.json", layout.INTERNAL), ("state/sources-quality.json", layout.INTERNAL),
])
def test_every_file_is_fixed_info_or_internal(path, status):
	assert layout.status(path) == status


@pytest.mark.parametrize("path", ["metadata/publication.json", "metadata/satellites-retention.json", "metadata/atsc-regions.json",
	"metadata/new.json", "state/other.json", "provenance/cables.json", "provenance/terrestrial/NL.json", "provenance/other/nl.json", "reports/x.json",
	"reports/cables/ziggo.md", "satellites.xml", "dvbv5/README.md", "formats/", "metadata"])
def test_a_file_without_a_status_is_refused(tmp_path, path):
	with pytest.raises(ValueError):
		layout.status(path)
	if not path.endswith("/") and "." in path:
		(tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
		(tmp_path / path).write_text("{}")
		assert any(p.startswith(path + ":") for p in layout.check(str(tmp_path)))


def test_only_state_is_internal():
	assert {path.split("/")[0] for path, status in layout.PUBLISHED if status == layout.INTERNAL} == {"state"}
	assert {path.split("/")[0] for path, _ in layout.PUBLISHED if "/" in path} == set(layout.TOP_FOLDERS)


def test_nothing_else_at_the_top(tmp_path):
	out = flat(tmp_path)
	(out / "stray.txt").write_text("x")
	r = subprocess.run([sys.executable, str(SCRIPT), str(out)], capture_output=True, text=True)
	assert r.returncode == 1 and "stray.txt" in r.stderr
	out2 = flat(tmp_path / "b")
	assert subprocess.run([sys.executable, str(SCRIPT), str(out2)], capture_output=True).returncode == 0
	(out2 / "notes.txt").write_text("x")
	(out2 / "metadata" / "x.md").write_text("x")
	r = subprocess.run([sys.executable, str(SCRIPT), "--check", str(out2)], capture_output=True, text=True)
	assert r.returncode == 1 and "notes.txt" in r.stderr and "metadata/x.md" in r.stderr
	assert subprocess.run([sys.executable, str(SCRIPT)], capture_output=True).returncode == 2


def test_the_receivers_find_their_files():
	"""The default source of the plugin and of channel-lists-update.sh, and where the receiver tool reads the changes."""
	sys.path.insert(0, str(ROOT / "clients" / "common"))
	import channel_lists_update as up
	assert up.SAT_SOURCE == "results:" + layout.place("satellites.xml")
	assert up.changes_path("formats/enigma2/satellites.xml", "cables") == layout.place("cables-changes.json")
	assert up.changes_path("satellites.xml", "satellites") == "metadata/satellites-changes.json"
	assert up.network_source("terrestrial") == ("results", layout.place("terrestrial.xml"))
	script = (ROOT / "clients" / "shell" / "channel-lists-update.sh").read_text()
	assert 'DEFAULT_URL="https://raw.githubusercontent.com/kevinrossnl/dvb-tuning/results/formats/enigma2"' in script
	assert '"source": "results:formats/enigma2/satellites.xml"' in (ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "layout.py").read_text()


def test_the_workflow_checks_the_flat_output_then_the_layout_then_the_checksums():
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	steps = text.index("scripts/checks/previous.py out/satellites.xml"), text.index("scripts/results/layout.py out"), \
		text.index("results/version.py sums out")
	assert list(steps) == sorted(steps)


def test_neutrino_goes_to_formats_neutrino(tmp_path):
	"""The Neutrino export (dvbgen/formats/neutrino.py): neutrino/ of the flat output is formats/neutrino/, with
	neutrino.tar.gz and a SHA256SUMS of its own; formats/ holds nothing but the format folders and its README."""
	import shutil
	out = flat(tmp_path)
	shutil.copytree(ROOT / "tests" / "data" / "neutrino" / "expected", out / "neutrino")
	(out / "README.md").write_text("# Results\n\n[neutrino/](neutrino/) [sat](neutrino/satellites.xml)\n")
	layout.apply(str(out))
	files = [f for f in tree(out) if f.startswith("formats/neutrino/")]
	assert files == sorted(["formats/neutrino/README.md", "formats/neutrino/cables.xml",
		"formats/neutrino/cables/be.xml", "formats/neutrino/cables/generic.xml", "formats/neutrino/cables/jp.xml",
		"formats/neutrino/cables/nl.xml",
		"formats/neutrino/neutrino.tar.gz", "formats/neutrino/satellites.xml", "formats/neutrino/terrestrial/gb.xml",
		"formats/neutrino/terrestrial/generic.xml", "formats/neutrino/terrestrial/nl.xml"])
	assert not (out / "neutrino").exists() and layout.check(str(out)) == []
	assert "[formats/neutrino/](formats/neutrino/) [sat](formats/neutrino/satellites.xml)" in (out / "README.md").read_text()
	assert "[neutrino/](neutrino/)" in (out / "formats" / "README.md").read_text()
	assert layout.place("neutrino/terrestrial/gb.xml") == "formats/neutrino/terrestrial/gb.xml"
	assert "formats/neutrino" in layout.OWN_SUMS and layout.FORMATS == registry.NAMES
	(out / "formats" / "other").mkdir()
	assert layout.check(str(out)) == [f"formats/other: not a format folder ({', '.join(registry.NAMES)})"]
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert "python3 scripts/results/export_format.py --check-all out/formats" in text  # every format of the register
	assert 'scripts/results/export_format.py "$fmt" "$O/satellites.xml" "$O/$fmt"' in (ROOT / "scripts" / "results" / "compare.sh").read_text()


def test_vdr_goes_to_formats_vdr(tmp_path):
	"""The VDR export (dvbgen/formats/vdr.py): vdr/ of the flat output is formats/vdr/, with vdr.tar.gz and a SHA256SUMS
	of its own; the results workflow checks it and the published-files check reads it as VDR does."""
	import shutil
	from dvbgen import published
	out = flat(tmp_path)
	shutil.copytree(ROOT / "tests" / "data" / "vdr" / "expected", out / "vdr")
	(out / "README.md").write_text("# Results\n\n[vdr/](vdr/) [astra](vdr/dvb-s/Astra-1N-1P-19.2E.conf)\n")
	layout.apply(str(out))
	files = [f for f in tree(out) if f.startswith("formats/vdr/")]
	assert "formats/vdr/vdr.tar.gz" in files and "formats/vdr/dvb-t/uk-Winter_Hill.conf" in files
	assert not (out / "vdr").exists() and layout.check(str(out)) == []
	assert "[formats/vdr/](formats/vdr/) [astra](formats/vdr/dvb-s/Astra-1N-1P-19.2E.conf)" in (out / "README.md").read_text()
	assert "[vdr/](vdr/)" in (out / "formats" / "README.md").read_text()
	assert layout.place("vdr/dvb-c/nl-Ziggo.conf") == "formats/vdr/dvb-c/nl-Ziggo.conf" and "formats/vdr" in layout.OWN_SUMS
	assert published.check_layout(str(out)) == []
	(out / "formats" / "vdr" / "dvb-c" / "nl-Ziggo.conf").write_text("# a comment VDR can not read\n")
	assert any("formats/vdr/dvb-c/nl-Ziggo.conf line 1" in f.text for f in published.check_layout(str(out)))
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert "python3 scripts/results/export_format.py --check-all out/formats" in text


@pytest.mark.parametrize("cwd", ["/", "deep"])
def test_links_above_the_top_do_not_depend_on_the_working_folder(tmp_path, monkeypatch, cwd):
	"""posixpath.relpath works from the working folder: a link above the top ([main](../../blob/main/...), a link to the
	repository on GitHub) came out as ../blob/... when the tests ran in a folder near the root (a container at /w)."""
	deep = tmp_path / "a" / "b" / "c" / "d"
	deep.mkdir(parents=True)
	monkeypatch.chdir("/" if cwd == "/" else deep)
	assert layout.relink("[main](../../blob/main/docs/x.md)", "", "", {}) == "[main](../../blob/main/docs/x.md)"
	assert layout.relink("[main](../../../blob/main/x.md)", "reports", "reports", {}) == "[main](../../../blob/main/x.md)"
	assert layout.relink("[up](../../blob/x.md)", "", "reports", {}) == "[up](../../../blob/x.md)"
	assert layout.relink("[r](satellites.xml)", "", "reports", {"satellites.xml": "formats/enigma2/satellites.xml"}) \
		== "[r](../formats/enigma2/satellites.xml)"
