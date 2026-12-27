"""Downloaded source files are not published: the raw files (the ITU workbook, the CelesTrak elements, the open lists
with the channel list's lamedb) are kept in the GitHub Actions cache; the public
"cache" branch holds only derived data (the parsed position reference, the feeds, the operators state)."""
import importlib.util
import json
import re
import shutil
import subprocess
import urllib.error
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from dvbgen import gate
from dvbgen import positions as p

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "positions"
WORKFLOWS = ROOT / ".github" / "workflows"
WHEN = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
CACHE_SHA = "55cc8345863c7cc4c66a329aec7e433d2d1c52a9"
ITU_ROWS = [["sat_name", "adm", "long_nom", "ntf_rsn"], ["ASTRA-1", "LUX", 19.2, "N"], ["X-SAT", "F", -5.0, "C"],
	["BAD", "F", "n/a", "N"]]


def script(name):
	spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "scripts" / name)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def xlsx(path):
	from test_positions import write_xlsx
	write_xlsx(path, ITU_ROWS)
	return path


# --- the derived position reference -------------------------------------------------------------------------------

def test_the_derived_itu_list_reads_as_the_workbook(tmp_path):
	book = xlsx(tmp_path / "itu.xlsx")
	ref = p.derive_reference(str(book), None, {"itu": {"fetched": "2026-12-13T00:00:00+00:00"}})
	(tmp_path / "itu-filings.json").write_text(json.dumps(ref["itu"]))
	assert p.itu_filings(str(tmp_path / "itu-filings.json")) == p.itu_filings(str(book))
	assert len(ref["itu"]["filings"]) == 2 and "celestrak" not in ref


def test_the_derived_objects_give_the_gate_the_same_longitudes(tmp_path):
	ref = p.derive_reference(None, str(DATA / "celestrak-geo.json"), {})
	(tmp_path / "geo-objects.json").write_text(json.dumps(ref["celestrak"]))
	raw = p.celestrak_objects(str(DATA / "celestrak-geo.json"))
	assert p.celestrak_objects(str(tmp_path / "geo-objects.json")) == raw  # the gate: longitude at the epoch
	a = gate.load(str(DATA / "celestrak-geo.json"))
	b = gate.load(str(tmp_path / "geo-objects.json"))
	assert (a.objects, a.object_names) == (b.objects, b.object_names) and a.objects
	# the report (a later moment): the drift moves the longitude on, close to the full computation
	later = {o["norad"]: o["longitude"] for o in p.celestrak_objects(str(tmp_path / "geo-objects.json"), WHEN)}
	full = {o["norad"]: o["longitude"] for o in p.celestrak_objects(str(DATA / "celestrak-geo.json"), WHEN)}
	assert later.keys() == full.keys() and all(p.difference(later[k], full[k]) < 0.25 for k in full)


def test_the_reference_holds_no_downloaded_file(tmp_path):
	ref = p.derive_reference(str(xlsx(tmp_path / "itu.xlsx")), str(DATA / "celestrak-geo.json"), {})
	text = json.dumps(ref)
	assert "PK" not in text and "MEAN_ANOMALY" not in text and "TLE_LINE" not in text
	assert set(ref["celestrak"]["objects"][0]) == {"name", "norad", "epoch", "longitude", "inclination", "drift"}


def test_the_gate_reads_the_reference_of_the_cache_branch(tmp_path):
	ref = p.derive_reference(str(xlsx(tmp_path / "itu.xlsx")), str(DATA / "celestrak-geo.json"), {})
	path = tmp_path / "positions-reference.json"
	path.write_text(json.dumps(ref))
	from_reference = gate.load_file(str(path))
	from_files = gate.load(str(DATA / "celestrak-geo.json"), str(tmp_path / "itu.xlsx"))
	assert (from_reference.objects, from_reference.filings) == (from_files.objects, from_files.filings)
	assert from_reference.active
	assert not gate.load_file(str(tmp_path / "missing.json")).active


# --- satellites/positions_sources_cached.py with the Actions cache and the reference ------------------------------

@pytest.fixture
def itu_file(tmp_path):
	return xlsx(tmp_path / "workbook.xlsx")


def positions_cached(minimum=1):
	"""scripts/satellites/positions_sources_cached.py; the test answer of CelesTrak has 3 objects (below the minimum)."""
	cached = script("satellites/positions_sources_cached.py")
	cached.MIN_GEO_OBJECTS = minimum
	return cached


def fake_get(calls, itu_path):
	def get(url):
		calls.append(url)
		if "itu.int" in url:
			return itu_path.read_bytes()
		return (DATA / "celestrak-geo.json").read_bytes()
	return get


def test_a_run_writes_a_reference_without_the_raw_files(tmp_path, itu_file):
	cached = positions_cached()
	calls = []
	index = cached.run(str(tmp_path / "a"), None, str(tmp_path / "raw.zip"), WHEN, fake_get(calls, itu_file),
		new_reference=str(tmp_path / "ref.json"))
	assert len(calls) == 2 and "error" not in index["itu"]
	ref = json.loads((tmp_path / "ref.json").read_text())
	assert ref["index"]["itu"]["fetched"] == index["itu"]["fetched"] and len(ref["itu"]["filings"]) == 2
	assert ref["celestrak"]["objects"]
	with zipfile.ZipFile(tmp_path / "raw.zip") as z:  # the raw files go to the Actions cache
		assert {"itu.xlsx", "celestrak-geo.json"} <= set(z.namelist())


def test_an_empty_actions_cache_keeps_the_download_limits(tmp_path, itu_file):
	"""The Actions cache was cleared: the dates in the reference still hold, so ITU (30 days) and CelesTrak (24 h) are
	not asked again; the derived lists of the reference are used."""
	cached = positions_cached()
	cached.run(str(tmp_path / "a"), None, None, WHEN, fake_get([], itu_file), new_reference=str(tmp_path / "ref.json"))
	calls = []
	later = WHEN.replace(hour=20)
	index = cached.run(str(tmp_path / "b"), None, str(tmp_path / "raw.zip"), later, fake_get(calls, itu_file),
		reference=str(tmp_path / "ref.json"), new_reference=str(tmp_path / "ref2.json"))
	assert calls == []
	assert not (tmp_path / "b" / "itu.xlsx").exists() and not (tmp_path / "b" / "celestrak-geo.json").exists()
	assert p.itu_filings(str(tmp_path / "b" / "itu-filings.json")) == p.itu_filings(str(itu_file))
	assert p.celestrak_objects(str(tmp_path / "b" / "geo-objects.json")) == p.celestrak_objects(str(DATA / "celestrak-geo.json"))
	assert "derived list" in index["celestrak"]["note"]
	assert not (tmp_path / "raw.zip").exists() and not (tmp_path / "ref2.json").exists()  # nothing new
	# two days later CelesTrak is downloaded again, ITU (30 days) still not
	calls.clear()
	cached.run(str(tmp_path / "c"), None, str(tmp_path / "raw.zip"), WHEN.replace(day=15), fake_get(calls, itu_file),
		reference=str(tmp_path / "ref.json"), new_reference=str(tmp_path / "ref3.json"))
	assert calls == [cached.CELESTRAK_URL]
	ref = json.loads((tmp_path / "ref3.json").read_text())
	assert ref["itu"]["filings"] and ref["index"]["itu"]["fetched"].startswith("2026-12-13")


def test_a_refused_download_without_the_actions_cache_uses_the_reference(tmp_path, itu_file):
	cached = positions_cached()
	cached.run(str(tmp_path / "a"), None, None, WHEN, fake_get([], itu_file), new_reference=str(tmp_path / "ref.json"))

	def refuse(url):
		raise urllib.error.HTTPError(url, 403, "refused", {}, None)

	index = cached.run(str(tmp_path / "b"), None, None, WHEN.replace(day=16), refuse, reference=str(tmp_path / "ref.json"),
		new_reference=str(tmp_path / "ref2.json"))
	assert "using the derived list of 2026-12-13" in index["celestrak"]["error"]
	assert (tmp_path / "b" / "geo-objects.json").exists()
	assert json.loads((tmp_path / "ref2.json").read_text())["index"]["celestrak"]["attempted"]  # not asked again for 24 h


def test_compare_uses_the_derived_lists_when_the_raw_files_are_missing():
	text = (ROOT / "scripts" / "results" / "compare.sh").read_text()
	assert 'positions/itu-filings.json' in text and 'positions/geo-objects.json' in text
	assert '--itu "$S/positions/itu.xlsx"' not in text and '--celestrak "$S/positions/celestrak-geo.json"' not in text


# --- the workflows ------------------------------------------------------------------------------------------------

DERIVED = {"cables-terrestrial/cables-terrestrial-feeds.zip", "positions/positions-reference.json",
	"operators/sec-fleets.json", "operators/missing.json",
	"cables-terrestrial/list-dates.json",  # days and checksums of the open lists
	"cables-terrestrial/requests.json"}  # the times of the requests to a source with a least interval (RTR: 7 days)
RAW = ("open/open-sources.zip", "positions/positions-sources.zip", "official/official-sources.zip")


def workflow(name):
	return yaml.safe_load((WORKFLOWS / name).read_text())


def steps(wf):
	return [s for job in wf["jobs"].values() for s in job.get("steps", [])]


def test_only_derived_data_is_written_to_the_cache_branch():
	written = set()
	for path in WORKFLOWS.glob("*.yml"):
		for s in steps(yaml.safe_load(path.read_text())):
			for line in s.get("run", "").splitlines():
				m = re.search(r"save_cache\.sh \S+ (\S+)", line)
				if m:
					written.add(m.group(1))
	assert written == DERIVED
	for name in RAW:  # nothing reads a downloaded file from the cache branch any more
		assert name not in (ROOT / "scripts" / "common" / "fetch_cache.sh").read_text()
		for path in WORKFLOWS.glob("*.yml"):
			assert name not in path.read_text(), (path.name, name)


@pytest.mark.parametrize("name, keys", [
	("results.yml", {"open-sources-", "positions-sources-"}),
	("satellites-operators.yml", {"positions-sources-"}),
	("receiver-uploads.yml", {"open-sources-"})])
def test_raw_files_go_through_the_actions_cache(name, keys):
	wf = workflow(name)
	restored, saved = set(), set()
	for s in steps(wf):
		uses = s.get("uses", "")
		if uses.startswith("actions/cache/"):
			assert uses.endswith("@" + CACHE_SHA)  # pinned on the full commit SHA
			key = s["with"]["key"]
			prefix = key.split("${{")[0]
			path = s["with"]["path"]
			assert path == "raw-cache/" + prefix.rstrip("-") + ".zip"  # the same path in every workflow (cache version)
			if uses.startswith("actions/cache/restore@"):
				assert s["with"]["restore-keys"] == prefix
				restored.add(prefix)
			else:
				assert "github.run_id" in key and "github.run_attempt" in key
				saved.add(prefix)
	assert restored == keys
	assert saved == (set() if name == "receiver-uploads.yml" else keys)  # a pull request never writes the cache


def test_no_artifact_carries_the_raw_caches():
	for name in ("results.yml", "satellites-operators.yml"):
		for s in steps(workflow(name)):
			if s.get("uses", "").startswith("actions/upload-artifact@") and s["with"]["name"] == "caches":
				assert "raw-cache" not in s["with"]["path"]
	text = (WORKFLOWS / "results.yml").read_text()
	assert "/tmp/caches/open-sources.zip" not in text and "/tmp/caches/official-sources.zip" not in text


def test_the_receiver_check_reads_the_reference_of_the_cache_branch():
	text = (WORKFLOWS / "receiver-uploads.yml").read_text()
	assert "positions/positions-reference.json?ref=cache" in text and "open/open-sources.zip cache" not in text
	assert "--positions /tmp/positions-reference.json" in text


@pytest.mark.parametrize("answer", [b"[]", None])
def test_an_empty_or_short_celestrak_answer_keeps_the_previous_data(tmp_path, itu_file, answer):
	"""An empty CelesTrak answer ([] or a few objects) was taken as valid data; the gate then knew no object at
	all. Fewer than MIN_GEO_OBJECTS (200) objects is an error: the copy of before is used, with the error in the index."""
	cached = positions_cached()
	cached.run(str(tmp_path / "a"), None, str(tmp_path / "raw.zip"), WHEN, fake_get([], itu_file),
		new_reference=str(tmp_path / "ref.json"))
	cached = positions_cached(minimum=200)
	assert cached.MIN_GEO_OBJECTS == 200 and script("satellites/positions_sources_cached.py").MIN_GEO_OBJECTS == 200
	short = answer if answer is not None else (DATA / "celestrak-geo.json").read_bytes()  # 3 objects

	def get(url):
		return itu_file.read_bytes() if "itu.int" in url else short

	index = cached.run(str(tmp_path / "b"), str(tmp_path / "raw.zip"), None, WHEN.replace(day=16), get,
		reference=str(tmp_path / "ref.json"))
	assert "at least 200" in index["celestrak"]["error"], index["celestrak"]
	assert p.celestrak_objects(str(tmp_path / "b" / "celestrak-geo.json")) == p.celestrak_objects(str(DATA / "celestrak-geo.json"))
