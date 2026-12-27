"""metadata/run.json (dvbgen/run_info.py): the commit, run and time of a run, its lists and the version of every source."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from dvbgen import layout, run_info

ROOT = Path(__file__).resolve().parents[2]
COMMIT = "f5c0103e" * 5


def put(folder, files):
	for name, text in files.items():
		(folder / name).parent.mkdir(parents=True, exist_ok=True)
		(folder / name).write_text(text, encoding="utf-8")


def sha(text):
	return hashlib.sha256(text.encode()).hexdigest()


def command(*args, cwd=ROOT, **env):
	r = subprocess.run([sys.executable, "-m", "dvbgen", "run-info", *map(str, args)], cwd=cwd, capture_output=True, text=True,
		env={**os.environ, "PYTHONPATH": str(ROOT), **env})
	assert r.returncode == 0, r.stderr
	return r.stdout


@pytest.fixture
def opened(tmp_path):
	"""The folder of the open sources, as open_sources_cached.py and the unpack step leave it."""
	put(tmp_path / "open", {
		"index.json": json.dumps({"created": "2026-12-20T01:00:00+00:00", "sources": {
			"dtv-scan-tables": {"fetched": "2026-12-22T02:00:00+00:00"}}}),
		"dtv-scan-tables/dvb-c/nl-X": "x\n", "dtv-scan-tables/dvb-t/nl-All": "y\n",
		"settings/openpli-community.lamedb": "eDVB services /4/\n",
		"settings/openpli-community.json": json.dumps({"maker": "openpli-community", "commit": "f5c0103e", "fetched": "2026-12-04T00:00:00+00:00"}),
		"settings/gone.json": json.dumps({"maker": "gone", "error": "HTTP 500"}),
		"network-feeds/cables/nl-ziggo.json": json.dumps({"format": "x", "source": "nl-ziggo", "generated": "2026-12-23",
			"source_fetched": "2026-12-21T04:00:00Z", "observations": []}),
	})
	put(tmp_path / "feeds", {"lyngsat.json": json.dumps({"format": "x", "source": "lyngsat", "generated": "2026-12-22", "observations": []}),
		"cables/be-voo.json": "{}"})
	return tmp_path


def by_name(sources):
	return {(s["name"], s["lists"][0]): s for s in sources}


def test_every_source_has_the_day_it_was_read_and_its_version(opened):
	found = by_name(run_info.sources_of(str(opened / "open"), str(opened / "feeds")))
	assert not {"oe-alliance", "openpli"} & {name for name, _ in found}
	assert found["settings-openpli-community", "satellites"] == {"name": "settings-openpli-community", "lists": ["satellites"],
		"read": "2026-12-04", "commit": "f5c0103e"}
	assert found["settings-gone", "satellites"]["state"] == "not delivered"
	assert found["lyngsat", "satellites"]["read"] == "2026-12-22" and len(found["lyngsat", "satellites"]["sha256"]) == 64
	assert found["nl-ziggo", "cables"]["read"] == "2026-12-21"  # when its site was read, not when the feed was written
	assert found["dk-digst", "terrestrial"] == {"name": "dk-digst", "lists": ["terrestrial"], "state": "not delivered"}
	assert ("cables", "satellites") not in found  # a folder of the feeds is no satellite feed


def test_dtv_scan_tables_has_its_commit_or_else_a_checksum_of_its_files(opened):
	folder = opened / "open" / "dtv-scan-tables"
	read = lambda: by_name(run_info.sources_of(str(opened / "open"), str(opened / "feeds")))["dtv-scan-tables", "cables"]
	first = read()
	assert first["lists"] == ["cables", "terrestrial", "atsc"] and "commit" not in first and first["read"] == "2026-12-22"
	(folder / "dvb-c" / "nl-X").write_text("other\n")
	assert read()["sha256"] != first["sha256"]
	(folder / run_info.DTV_COMMIT).write_text(COMMIT + "\n")
	assert read() == {"name": "dtv-scan-tables", "lists": first["lists"], "read": "2026-12-22", "commit": COMMIT}
	(folder / run_info.DTV_COMMIT).write_text("<html>\n")
	assert "commit" not in read()


def test_without_any_source_nothing_fails(tmp_path):
	found = run_info.sources_of(str(tmp_path / "open"), str(tmp_path / "feeds"))
	assert found and all(s["state"] == "not delivered" for s in found)


def test_a_run_has_one_time_and_the_lists_it_published(opened, tmp_path):
	work, out = tmp_path / "work", tmp_path / "work" / "out"
	work.mkdir()
	git = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost"]
	subprocess.run(["git", "init", "-q"], cwd=work, check=True)
	subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], cwd=work, check=True)
	head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True).stdout.strip()
	command("start", "out", cwd=work, GITHUB_RUN_ID="20500000000")
	started = json.loads((out / "run.json").read_text())
	assert (started["commit"], started["run"]) == (head, "20500000000")
	text = ('<satellites>\n\t<sat name="19.2E Ku-band Astra" flags="0" position="192">\n\t\t<transponder frequency="10714000" symbol_rate="22000000" '
		'polarization="0" fec_inner="4" system="0" modulation="1" />\n\t</sat>\n</satellites>\n')
	put(out, {"satellites.xml": text})
	layout.apply(str(out))
	command("finish", "out", "--open", opened / "open", "--feeds", opened / "feeds", cwd=work)
	data = run_info.read(str(out))
	assert {k: data[k] for k in started} == started
	assert data["lists"] == {"satellites": {"entries": 1, "lines": 1, "sha256": sha(text)}}
	assert {s["name"] for s in data["sources"]} > {"dtv-scan-tables", "nl-ziggo", "itu"}


def test_every_process_of_a_run_has_its_stamp(tmp_path, monkeypatch):
	stamp = {"format": 1, "generated": "2026-12-24 00:33 UTC", "commit": COMMIT, "run": None}
	put(tmp_path, {"run.json": json.dumps(stamp)})
	monkeypatch.setenv(run_info.ENV, str(tmp_path / "run.json"))
	assert run_info.of_run() == stamp
	monkeypatch.delenv(run_info.ENV)
	assert run_info.of_run()["generated"].endswith(" UTC")  # by hand: now


def test_a_folder_without_git_has_no_commit(tmp_path, monkeypatch):
	monkeypatch.chdir(tmp_path)
	monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
	monkeypatch.delenv("GITHUB_RUN_ID", raising=False)
	assert (run_info.stamp()["commit"], run_info.stamp()["run"]) == (None, None)
