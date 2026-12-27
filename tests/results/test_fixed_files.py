"""What other programs can rely on: the page docs/data/what-is-fixed.md says the same as PUBLISHED (dvbgen/layout.py), and every
fixed JSON file has a schema ("x-published") that the files of a real run follow. The receiver tool reads only fixed files."""
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest
from test_compare import ct_inputs, dtv_cables, run, sample_satellites, workdir
from test_receiver import load
from test_schemas import SCHEMAS, errors

from dvbgen import changes, layout, network_changes, removals

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "data" / "what-is-fixed.md"
SECTIONS = {"Fixed": layout.FIXED, "Public, but it can change": layout.INFO, "Internal": layout.INTERNAL}


def tables():
	"""{heading: [[cells]]} of the page, without the head of each table."""
	out, now = {}, None
	for line in PAGE.read_text(encoding="utf-8").splitlines():
		if line.startswith("## "):
			now = out.setdefault(line[3:], [])
		elif line.startswith("| `"):
			now.append([c.strip() for c in line.strip("|").split("|")])
	return out


def test_the_page_and_the_code_say_the_same():
	page = [(row[0].strip("`"), status) for heading, status in SECTIONS.items() for row in tables()[heading]]
	assert sorted(page) == sorted(layout.PUBLISHED)


def schemas_of(path):
	"""The names of the schemas for a published file."""
	return [name for name, s in SCHEMAS.items() for p in s.get("x-published", ()) if PurePosixPath(path).match(p)]


def test_the_page_names_the_schema_of_every_fixed_json_file():
	for path, _, schema in tables()["Fixed"]:
		path, named = path.strip("`"), re.findall(r"schemas/([a-z-]+)\.schema\.json", schema)
		known = [n for n, s in SCHEMAS.items() if any(p.startswith(path) if path.endswith("/") else PurePosixPath(path).match(p) for p in s.get("x-published", ()))]
		assert named == known, path
		assert named or not path.endswith(".json"), path


@pytest.fixture(scope="module")
def published(tmp_path_factory):
	"""The results folder of two runs: the second finds the lists of the first and a source less."""
	work = workdir(tmp_path_factory.mktemp("fixed"))
	ct_inputs(work)
	(work / "LICENSE").write_text("GPL\n")
	dtv_cables(work, "de-Kabel-Musterstadt", 306, 314)
	sample_satellites(work)
	options = {"REMOVE_AFTER_DAYS": "1"}
	run(work, **options)
	opened, out = work / "open", work / "out"
	(out / "satellites.xml").rename(opened / "previous.xml")
	for kind in ("cables", "terrestrial"):
		(out / f"{kind}.xml").rename(opened / f"previous-{kind}.xml")
	dtv_cables(work, "de-Kabel-Musterstadt", 306)
	subprocess.run([sys.executable, "-c", "import shutil; shutil.rmtree('out')"], cwd=work, check=True)
	run(work, **options)
	for command in ([str(ROOT / "scripts" / "results" / "layout.py"), "out"], ["-m", "dvbgen", "run-info", "finish", "out", "--open", "open"]):
		r = subprocess.run([sys.executable, *command], cwd=work, capture_output=True, text=True)
		assert r.returncode == 0, r.stderr
	return out


def test_every_fixed_json_file_of_a_run_follows_its_schema(published):
	seen = set()
	for file in sorted(published.rglob("*.json")):
		path = file.relative_to(published).as_posix()
		if layout.status(path) != layout.FIXED:
			continue
		names = schemas_of(path)
		assert len(names) == 1, f"{path}: one schema in schemas/ must have it in \"x-published\", found {names}"
		assert errors(names[0], json.loads(file.read_text(encoding="utf-8"))) == [], path
		seen.add(names[0])
	assert {"run", "changes", "region-list", "region-map", "lists-index"} <= seen
	gone = json.loads((published / "metadata" / "cables-changes-full.json").read_text())["networks"][0]
	assert gone["lines"] == ["Removed: 314 MHz 6900 kS/s"] and gone["why"][0]["reason"] == "too_few_sources"


def test_every_reason_and_every_state_of_a_change_follows_the_schema(tmp_path):
	whys = [removals.finish("474 MHz", {"reason": r, "source": "gb-ofcom", "read": "2026-12-21", "listed_by": ["b"], "weight": 1.5,
		"needed": 2, "limit_mhz": 694, "note": "x"}, ["a"]) for r in removals.REASONS]
	entry = {"key": "NL-ziggo", "name": "Ziggo", "status": "removed", "new": [], "removed": ["474 MHz"] * len(whys), "changed": [], "transponders": 0,
		"why": whys, "now_in": [("nl:cable:other", "Other")]}
	full = network_changes.as_json([entry], "cable", generated="2026-12-24 00:33 UTC")
	assert errors("changes", {**full, "checked": full["generated"]}) == []
	(tmp_path / "cables-changes.json").write_text(json.dumps(full))
	changes.keep_last_run(str(tmp_path), None)
	small = json.loads((tmp_path / "cables-changes.json").read_text())
	assert errors("changes", small) == [] and "why" not in small["networks"][0] and small["networks"][0]["now_in"] == ["nl:cable:other"]
	assert set(SCHEMAS["changes"]["$defs"]["why"]["properties"]["reason"]["enum"]) == set(removals.REASONS)
	satellite = {"position": 192, "name": "Astra", "status": "changed", "new": [], "removed": ["x"], "changed": [], "sources": {}, "why": whys, "renamed_from": "Old"}
	full = changes.as_json([satellite], "a", "b", generated="2026-12-24 00:33 UTC")
	assert errors("changes", {**full, "checked": full["generated"], "kept": 3, "remove_after_days": 3}) == []


@pytest.mark.parametrize("name, path, value", [
	("run", ["commit"], "3071c9d5"), ("run", ["generated"], "24-12-2026"), ("run", ["sources", 0], {"name": "x", "lists": ["cables"]}),
	("run", ["lists", "radio"], {}), ("run", ["format"], 2),
	("region-list", ["regions", 0, "id"], "Musterstadt"), ("region-list", ["regions", 0, "kept"], False),
	("lists-index", ["parts", 0, "path"], None), ("lists-index", ["merge"], "any"),
	("changes", ["networks", 0, "status"], "gone"), ("changes", ["networks", 0, "why"], []), ("changes", ["surprise"], 1),
])
def test_a_wrong_published_file_is_refused(published, name, path, value):
	file = {"run": "metadata/run.json", "region-list": "metadata/cables-regions.json", "lists-index": "formats/enigma2/index.json",
		"changes": "metadata/cables-changes-full.json"}[name]
	data = json.loads((published / file).read_text())
	assert errors(name, data) == []
	at = data
	for key in path[:-1]:
		at = at[key]
	at[path[-1]] = value
	assert errors(name, data)


# --- the client of the receivers -------------------------------------------------------------------------------------------

def _transport(folder, read):
	"""A server that has the results folder as its branch; read gets the path of every file it was asked for."""
	def answer(method, url, headers, body, timeout):
		path = url.split("/refs/heads/results/", 1)[1]
		read.append(path)
		file = folder / path
		return (200, file.read_bytes()) if file.is_file() else (404, b"")
	return answer


def read_as_a_receiver(folder, workdir):
	"""Every kind of file the receiver tool reads of a results folder: the index and every part, the region tables, the
	changes and the whole lists. -> the paths it asked for."""
	tool = load("channel_lists_update_fixed", str(ROOT / "clients" / "common" / "channel_lists_update.py"))
	s, read = tool.normalize({"upstream": "org/dvb-tuning"}), []
	ask = (s, _transport(folder, read), "results")
	index = tool.download_index(*ask, tool.LISTS_FOLDER)
	for kind in tool.PART_KINDS:
		entries = [p for p in index["parts"] if p["kind"] == kind]
		data = tool.merge_parts(tool.download_parts(*ask, tool.LISTS_FOLDER, [p for p in entries if p["group"] != "common-short"]))
		path = f"{tool.LISTS_FOLDER}/{kind}.xml"
		assert entries and data == tool.download_verified(*ask, path, tool.NET_MAX_BYTES, required=True)[0]
		assert tool.download_changes(*ask, path, kind)["counts"]
		if kind != "satellites":
			notes = []
			table = tool.update_region_table(kind, *ask, path, workdir=str(workdir), out=notes.append)
			assert table.sums and not notes
	return read


def test_a_receiver_reads_only_fixed_files(published, tmp_path):
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "version.py"), "sums", str(published)], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	read = read_as_a_receiver(published, tmp_path)
	assert {"SHA256SUMS", "formats/enigma2/index.json", "metadata/cables-region-map.json", "metadata/terrestrial-changes.json"} <= set(read)
	assert [p for p in read if layout.status(p) != layout.FIXED] == []
