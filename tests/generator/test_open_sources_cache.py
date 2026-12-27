"""scripts/results/open_sources_cached.py: the sources are asked at most once per 24 hours, also when the
list of files changed or a download failed (then the older copy stays in use)."""
import importlib.util
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load():
	spec = importlib.util.spec_from_file_location("open_sources_cached", ROOT / "scripts" / "results" / "open_sources_cached.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def cache(path, files):
	with zipfile.ZipFile(path, "w") as z:
		z.writestr("index.json", json.dumps({"created": datetime.now(timezone.utc).isoformat(), "files": files}))
		z.writestr("oe-alliance.xml", "<satellites/>")  # a file older versions had
		z.writestr("cables/oe-alliance.xml", "<cables/>")
		z.writestr("dtv-scan-tables/dvb-c/de-Old", "old")
	return str(path)


def test_cache_of_this_version_is_used(tmp_path):
	m = load()
	age = m.cache_age_hours(cache(tmp_path / "c.zip", m.FILES))
	assert age is not None and age < 1


def test_a_cache_of_another_version_is_used_until_it_is_a_day_old(tmp_path, monkeypatch):
	m = load()
	old = cache(tmp_path / "c.zip", ["oe-alliance.xml", "settings/*"])
	monkeypatch.setattr(m, "fetch", lambda out, sources=None: pytest.fail("asked again within 24 hours"))
	new = tmp_path / "new.zip"
	assert m.main([str(tmp_path / "open"), "--cache", old, "--new-cache", str(new)]) == 0
	assert (tmp_path / "open" / "dtv-scan-tables" / "dvb-c" / "de-Old").exists() and not new.exists()
	assert not (tmp_path / "open" / "oe-alliance.xml").exists() and not (tmp_path / "open" / "cables").exists()  # this version does not read them
	asked = []
	monkeypatch.setattr(m, "fetch", lambda out, sources=None: asked.append(out) or 1)
	assert m.main([str(tmp_path / "open"), "--cache", old, "--max-age", "0"]) == 0
	assert len(asked) == 1  # it failed: the old cache stays in use


def test_the_cache_lists_the_channel_lists():
	assert "settings/*" in load().FILES


def test_the_cache_holds_the_channel_lists_and_dtv_scan_tables(tmp_path):
	m = load()
	assert m.FILES == ["settings/*", "dtv-scan-tables/*"]
	out = tmp_path / "open"
	wanted = {"settings/openpli-community.lamedb", "dtv-scan-tables/dvb-c/at-Example", "dtv-scan-tables/dvb-t/uk-Example"}
	for rel in wanted | {"cables/other.xml"}:
		(out / rel).parent.mkdir(parents=True, exist_ok=True)
		(out / rel).write_text("x")
	m.write_zip(str(out), str(tmp_path / "new.zip"))
	with zipfile.ZipFile(tmp_path / "new.zip") as z:
		assert set(z.namelist()) == wanted | {"index.json"}
	assert m.cache_age_hours(str(tmp_path / "new.zip")) < 1


# --- a download that failed -------------------------------------------------------------------------------------------


def ago(hours):
	return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")


def day_old(path, **index):
	"""A cache of 25 hours old, as the workflow has it when its day is over."""
	with zipfile.ZipFile(path, "w") as z:
		z.writestr("index.json", json.dumps({"created": ago(25), **index}))
		z.writestr("settings/openpli-community.lamedb", "eDVB services /4/ old")
		z.writestr("settings/openpli-community.json", json.dumps({"maker": "openpli-community", "fetched": ago(25)}))
		z.writestr("dtv-scan-tables/dvb-c/de-Old", "old")
	return path


class Web:
	"""fetch_open_sources.sh: writes every source asked for, except the ones that fail."""

	def __init__(self, failing=()):
		self.failing, self.asked = set(failing), []

	def __call__(self, out, sources=None):
		sources = list(sources) if sources is not None else ["settings", "dtv-scan-tables"]
		self.asked.append(sources)
		files = {"settings": ("settings/openpli-community.lamedb", b"eDVB services /4/ new"), "dtv-scan-tables": ("dtv-scan-tables/dvb-c/de-New", b"new")}
		for name in sources:
			if name in files and name not in self.failing:
				path = Path(out) / files[name][0]
				path.parent.mkdir(parents=True, exist_ok=True)
				path.write_bytes(files[name][1])
		return 0


def run(m, monkeypatch, tmp_path, web):
	"""A results run: the newest cache in, the new one saved as the workflow does. -> the folder with the sources."""
	monkeypatch.setattr(m, "fetch", web)
	out, zipped, new = tmp_path / f"open-{len(list(tmp_path.iterdir()))}", tmp_path / "cache.zip", tmp_path / "new.zip"
	assert m.main([str(out), "--cache", str(zipped), "--new-cache", str(new)]) == 0
	if new.exists():
		new.replace(zipped)
	return out


def test_three_runs_after_a_failed_download_ask_once(tmp_path, monkeypatch):
	"""With a cache older than a day every run asked every source again, on every push, as long as the download failed."""
	m, web = load(), Web({"settings", "dtv-scan-tables"})
	day_old(tmp_path / "cache.zip")
	for _ in range(3):
		out = run(m, monkeypatch, tmp_path, web)
		assert (out / "settings" / "openpli-community.lamedb").read_bytes().endswith(b"old")
		assert (out / "dtv-scan-tables" / "dvb-c" / "de-Old").exists()
	assert len(web.asked) == 1


def test_only_the_source_that_failed_keeps_its_old_copy_and_waits(tmp_path, monkeypatch):
	m, web = load(), Web({"settings"})
	day_old(tmp_path / "cache.zip")
	for _ in range(2):
		out = run(m, monkeypatch, tmp_path, web)
		assert (out / "settings" / "openpli-community.lamedb").read_bytes().endswith(b"old")  # failed: the copy of yesterday, not nothing
		assert [p.name for p in (out / "dtv-scan-tables" / "dvb-c").iterdir()] == ["de-New"]  # new, without the files of before
	assert len(web.asked) == 1
	index = json.loads((out / "index.json").read_text())["sources"]
	assert set(index["dtv-scan-tables"]) == {"fetched"} and index["settings"]["fetched"] < index["settings"]["attempted"]
	from dvbgen import attribution
	dates = attribution.dates_of_run(str(out), str(tmp_path / "none"))
	assert dates["dtv-scan-tables"] == ago(0)[:10] and dates["settings-openpli-community"].startswith(ago(25)[:10])  # the day it was really read


def test_a_day_later_only_the_sources_whose_day_is_over_are_asked(tmp_path, monkeypatch):
	m, web = load(), Web()
	times = {"settings": {"fetched": ago(60), "attempted": ago(23), "error": "not fetched"},
		"dtv-scan-tables": {"fetched": ago(60), "attempted": ago(25), "error": "not fetched"}}
	day_old(tmp_path / "cache.zip", sources=times)
	out = run(m, monkeypatch, tmp_path, web)
	assert web.asked == [["dtv-scan-tables"]]
	assert (out / "dtv-scan-tables" / "dvb-c" / "de-New").exists()
	assert (out / "settings" / "openpli-community.lamedb").read_bytes().endswith(b"old")  # not asked: as it was
	assert json.loads((out / "index.json").read_text())["sources"]["dtv-scan-tables"].keys() == {"fetched"}


def test_the_download_script_asks_only_the_sources_it_gets(tmp_path):
	"""Without network: a curl that notes the address and fails."""
	import os
	import subprocess
	bin_, log = tmp_path / "bin", tmp_path / "log"
	bin_.mkdir()
	(bin_ / "curl").write_text('#!/bin/sh\nfor a; do last=$a; done\necho "$last" >> "$LOG"\nexit 22\n')
	(bin_ / "curl").chmod(0o755)
	log.write_text("")
	r = subprocess.run(["sh", str(ROOT / "scripts" / "results" / "fetch_open_sources.sh"), str(tmp_path / "open"), "dtv-scan-tables"],
		env=dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", LOG=str(log)), capture_output=True, text=True)
	assert r.returncode == 0 and "dtv-scan-tables: not fetched" in r.stdout
	assert log.read_text().split() == ["https://codeload.github.com/tvheadend/dtv-scan-tables/tar.gz/refs/heads/tvheadend"]
	assert set(load().SOURCES) == {"settings", "dtv-scan-tables"}


def test_the_commit_of_dtv_scan_tables_is_kept(tmp_path):
	"""The tarball of GitHub is one of `git archive`, with the commit in its head: metadata/run.json names it. A tarball
	without one still gives its files, and no commit."""
	import os
	import subprocess
	from dvbgen import run_info
	repo, bin_ = tmp_path / "dtv-scan-tables", tmp_path / "bin"
	for folder in ("dvb-c", "dvb-t", "atsc", "dvb-s"):
		(repo / folder).mkdir(parents=True)
		(repo / folder / "x").write_text("x\n")
	bin_.mkdir()
	git = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost"]
	subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
	subprocess.run(["git", "add", "."], cwd=repo, check=True)
	subprocess.run([*git, "commit", "-q", "-m", "x"], cwd=repo, check=True)
	head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
	(bin_ / "curl").write_text('#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done\ncp "$TARBALL_OF_TEST" "$2"\n')
	(bin_ / "curl").chmod(0o755)

	def version(*make):
		subprocess.run([*make], cwd=tmp_path, check=True)
		out = tmp_path / "open"
		r = subprocess.run(["sh", str(ROOT / "scripts" / "results" / "fetch_open_sources.sh"), str(out), "dtv-scan-tables"],
			env=dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", TARBALL_OF_TEST=str(tmp_path / "t.tar.gz")), capture_output=True, text=True)
		assert r.returncode == 0 and (out / "dtv-scan-tables" / "dvb-c" / "x").exists(), r.stderr
		assert load().check_download(str(out), ["dtv-scan-tables"]) == {}
		return next(s for s in run_info.sources_of(str(out), str(tmp_path / "none")) if s["name"] == "dtv-scan-tables")
	assert version("git", "-C", str(repo), "archive", "--prefix=dtv-scan-tables-tvheadend/", "-o", str(tmp_path / "t.tar.gz"), "HEAD")["commit"] == head
	assert "commit" not in version("tar", "-czf", "t.tar.gz", "--exclude=.git", "dtv-scan-tables")
