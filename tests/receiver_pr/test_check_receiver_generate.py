"""scripts/checks/receiver_generate.sh: the generator runs with the scan of a pull request before the merge."""
import json
import shutil
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from dvbgen import feed
from dvbgen.sources import satxml_source

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"
SCAN = "eDVB services /5/\nt:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\n"
META = '{"name": "box", "contributor": "anna", "region": "NL", "positions": [192], "scanned": "2026-12-14", "tool": "plugin", "format": 1, "version": "1.0"}'

pytestmark = pytest.mark.slow  # builds a git repository and runs the whole generator


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
	r = tmp_path / "repo"
	r.mkdir()
	for d in ("dvbgen", "scripts", "curated"):
		shutil.copytree(ROOT / d, r / d, ignore=shutil.ignore_patterns("__pycache__"))
	(r / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate").mkdir(parents=True)
	(r / "clients" / "common").mkdir(parents=True)
	shutil.copy(ROOT / "clients" / "common" / "channel_lists_update.py", r / "clients" / "common")
	for name in ("countries.py", "regionchoice.py"):
		shutil.copy(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / name, r / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate")
	(r / "inputs" / "receivers").mkdir(parents=True)
	(r / "inputs" / "receivers" / ".keep").write_text("")
	(r / "inputs" / "feeds").mkdir()
	feed.write(str(r / "inputs" / "feeds" / "lyngsat.json"), satxml_source.observations(str(DATA / "oe-alliance-satellites.xml"), "lyngsat"), "lyngsat", "2026-12-12")
	git(r, "init", "-q", "-b", "main")
	git(r, "add", ".")
	git(r, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "base")
	return r


def pull_request(repo, scan, meta=META):
	git(repo, "checkout", "-q", "-B", "pr", "main")
	(repo / "inputs" / "receivers" / "anna").mkdir(exist_ok=True)
	(repo / "inputs" / "receivers" / "anna" / "box.lamedb5").write_text(scan)
	(repo / "inputs" / "receivers" / "anna" / "box.json").write_text(meta)
	git(repo, "add", ".")
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-m", "scan")
	git(repo, "checkout", "-q", "main")


def work(tmp_path, cache=True):
	w = tmp_path / "work"
	w.mkdir(exist_ok=True)
	if cache:
		with zipfile.ZipFile(w / "open-sources.zip", "w") as z:
			z.writestr("index.json", json.dumps({"created": datetime.now(timezone.utc).isoformat()}))
	return w


def run(repo, w):
	return subprocess.run(["sh", "scripts/checks/receiver_generate.sh", "main", "pr", "anna/box", str(w)], cwd=repo,
		capture_output=True, text=True)


def test_a_scan_the_generator_takes_passes(repo, tmp_path):
	pull_request(repo, SCAN)
	w = work(tmp_path)
	(w / "error").write_text("of an earlier run")
	r = run(repo, w)
	assert r.returncode == 0, r.stdout + r.stderr
	assert not (w / "error").exists()
	assert "the generator accepts the scan" in r.stdout and "proposals from receivers in this run: 0" in r.stdout
	assert "- Receiver scans: 1\n" in (w / "out" / "reports" / "run.md").read_text()
	assert not (repo / "inputs" / "receivers" / "anna").exists()  # nothing of the pull request is checked out


def test_the_position_reference_of_the_cache_branch_turns_the_gate_on(repo, tmp_path):
	"""The workflow passes the derived lists (positions/positions-reference.json), not the downloaded files."""
	from dvbgen import positions
	pull_request(repo, SCAN)
	w = work(tmp_path)
	ref = positions.derive_reference(None, str(DATA / "positions" / "celestrak-geo.json"), {})
	(w / "positions-reference.json").write_text(json.dumps(ref))
	run(repo, w)  # the few test objects hold most positions back; only the gate matters here
	assert (w / "open" / "positions" / "geo-objects.json").exists()
	assert "Position gate: on" in (w / "out" / "reports" / "satellites.md").read_text()


def test_a_scan_that_stops_the_generator_fails(repo, tmp_path):
	pull_request(repo, SCAN.replace("/5/", "/6/"))  # a format the generator does not know
	r = run(repo, work(tmp_path))
	assert r.returncode == 1 and "lamedb version /6/ is not supported" in r.stdout
	# the last error line of the run with the scan, for the comment
	(line,) = (tmp_path / "work" / "error").read_text().splitlines()
	assert "lamedb version /6/ is not supported" in line
	assert "without the scan the run passes: the scan is the cause" in r.stdout


def cable_files(second, providers=10):
	"""{name in the zip: dvb-c file of dtv-scan-tables} of PROVIDERS providers, the last line of the first one at SECOND MHz."""
	line = "[{0} MHz]\n\tDELIVERY_SYSTEM = DVBC/ANNEX_A\n\tFREQUENCY = {0}000000\n\tSYMBOL_RATE = 6900000\n\tMODULATION = QAM/256\n"
	return {f"dtv-scan-tables/dvb-c/de-Kabel-Stadt-{n}": line.format(306) + line.format(second if n == 0 else 314 + 8 * n) for n in range(providers)}


ONE_REGION = "[C21]\n\tDELIVERY_SYSTEM = DVBT\n\tFREQUENCY = 474000000\n\tBANDWIDTH_HZ = 8000000\n"


@pytest.mark.parametrize("second, terrestrial, code", [(314, None, 0), (5, None, 0), (314, ONE_REGION, 2)],
	ids=["good", "outside-the-bands", "one-region"])
def test_cables_xml_gets_the_checks_of_the_results_run_and_main_is_not_blamed_on_the_scan(repo, tmp_path, second, terrestrial, code):
	"""cables.xml and terrestrial.xml get the checks of the results run (enigma2 reads them, the output check, the
	deviation check against the results branch). A cable line at 5 MHz, outside the broadcasting bands, is left out; a
	terrestrial.xml with too few regions (the receivers refuse fewer than 10) stops it. That list comes from the open sources, not from the scan: the run without the scan stops too, so the exit code is 2 (a
	problem of main, the pull request is reviewed instead of refused "because of the scan")."""
	pull_request(repo, SCAN)
	w = work(tmp_path)
	with zipfile.ZipFile(w / "open-sources.zip", "a") as z:
		for name, text in cable_files(second).items():
			z.writestr(name, text)
		if terrestrial:
			z.writestr("dtv-scan-tables/dvb-t/de-Town", terrestrial)
	r = run(repo, w)
	assert r.returncode == code, r.stdout + r.stderr
	assert 'frequency="5000"' not in (w / "out" / "cables.xml").read_text()
	if code == 2:
		assert "not caused by this scan" in r.stdout and (w / "out-without" / "terrestrial.xml").exists()


def test_without_the_cache_the_check_says_it_could_not_run(repo, tmp_path):
	pull_request(repo, SCAN)
	r = run(repo, work(tmp_path, cache=False))
	assert r.returncode == 4 and "could not run" in r.stdout


def test_a_name_that_is_no_receiver_is_refused(repo, tmp_path):
	pull_request(repo, SCAN)
	r = subprocess.run(["sh", "scripts/checks/receiver_generate.sh", "main", "pr", "../x", str(work(tmp_path))], cwd=repo,
		capture_output=True, text=True)
	assert r.returncode == 1


def test_the_official_feeds_are_unpacked_as_in_the_results_run(repo, tmp_path):
	"""The feeds of the cache branch reach the generator; feeds that can not be read are a problem of main, never of the scan."""
	pull_request(repo, SCAN)
	w = work(tmp_path)
	(w / "list-dates.json").write_text("{}")
	for f in ("cables-retention.json", "previous-cables-regions.json", "previous-terrestrial-region-map.json"):
		(w / f).write_text("{}")
	with zipfile.ZipFile(w / "cables-terrestrial-feeds.zip", "w") as z:
		z.writestr("index.json", "{}")
	r = run(repo, w)
	assert r.returncode == 0, r.stdout + r.stderr
	assert "cable/terrestrial feeds" in r.stdout
	assert (w / "tree" / "sources-cache" / "list-dates.json").exists()
	for f in ("cables-retention.json", "previous-cables-regions.json", "previous-terrestrial-region-map.json"):
		assert (w / "open" / f).exists(), f
	(w / "cables-terrestrial-feeds.zip").write_text("no zip")
	r = run(repo, w)
	assert r.returncode == 2 and "a problem of main, not caused by this scan" in r.stdout, r.stdout + r.stderr
