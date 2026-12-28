"""scripts/common/publish_branch.sh against a local bare repository."""
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.slow  # builds git repositories (run by every CI run and release, left out locally with -m "not slow")
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "common" / "publish_branch.sh"


def git(cwd, *args, env=None):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
	monkeypatch.setenv("HOME", str(tmp_path))  # publish_branch.sh writes safe.directory to the global config
	origin = tmp_path / "origin.git"
	git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
	work = tmp_path / "work"
	git(tmp_path, "clone", "-q", str(origin), str(work))
	(work / "code.py").write_text("print(1)\n")
	git(work, "add", "code.py")
	git(work, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "code")
	git(work, "push", "-q", "origin", "main")
	return origin, work, tmp_path


def publish(work, *args):
	return subprocess.run(["sh", str(SCRIPT), *args], cwd=work, check=True, capture_output=True, text=True).stdout


def files(origin, branch):
	return sorted(git(origin, "ls-tree", "-r", "--name-only", branch).splitlines())


def test_latest_keeps_only_newest_versions(repo):
	origin, work, tmp = repo
	a = tmp / "a.zip"
	b = tmp / "b.zip"
	a.write_bytes(b"one")
	b.write_bytes(b"zip b")
	publish(work, "latest", "cache", "first", "x/a.zip=" + str(a), "y/b.zip=" + str(b))
	assert files(origin, "cache") == ["x/a.zip", "y/b.zip"]
	for n in range(3):
		a.write_bytes(b"version %d" % n)
		publish(work, "latest", "cache", "cache %d" % n, "x/a.zip=" + str(a))
	# Only one commit per file, no old versions, and the code of main is not in the branch.
	assert int(git(origin, "rev-list", "--count", "cache")) == 2
	assert files(origin, "cache") == ["x/a.zip", "y/b.zip"]
	assert git(origin, "show", "cache:x/a.zip") == "version 2"
	assert git(origin, "show", "cache:y/b.zip") == "zip b"
	# Per-file date and message stay with the file (the 24-hour cache check reads them).
	assert git(origin, "log", "-1", "--format=%s", "cache", "--", "y/b.zip") == "first"
	assert git(origin, "log", "-1", "--format=%s", "cache", "--", "x/a.zip") == "cache 2"
	# Old blobs are unreachable from any branch.
	assert git(origin, "rev-list", "--all", "--objects").count("x/a.zip") == 1


def test_latest_unchanged_does_not_push(repo):
	origin, work, tmp = repo
	a = tmp / "a.zip"
	a.write_bytes(b"same")
	publish(work, "latest", "cache", "first", "a.zip=" + str(a))
	before = git(origin, "rev-parse", "cache")
	out = publish(work, "latest", "cache", "again", "a.zip=" + str(a))
	assert "unchanged" in out
	assert git(origin, "rev-parse", "cache") == before


def test_history_keeps_every_version(repo):
	origin, work, tmp = repo
	f = tmp / "satellites.xml"
	for n in range(3):
		f.write_text("<satellites>%d</satellites>\n" % n)
		publish(work, "history", "history", "run %d" % n, "satellites.xml=" + str(f))
	assert int(git(origin, "rev-list", "--count", "history")) == 3
	assert git(origin, "show", "history~2:satellites.xml") == "<satellites>0</satellites>"
	assert files(origin, "history") == ["satellites.xml"]


def test_missing_file_is_skipped(repo):
	origin, work, tmp = repo
	out = publish(work, "latest", "cache", "m", "a.zip=" + str(tmp / "nope.zip"))
	assert "skip" in out and "unchanged" in out
	with pytest.raises(subprocess.CalledProcessError):
		git(origin, "rev-parse", "--verify", "cache")


@pytest.mark.parametrize("mode", ["latest", "history"])
def test_paths_ignored_by_main_are_published(repo, mode):
	"""main's .gitignore ignores the local download folders (open/, out/); the branch must still get those paths."""
	origin, work, tmp = repo
	(work / ".gitignore").write_text("/open/\n")
	git(work, "add", ".gitignore")
	git(work, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "ignore")
	z = tmp / "c.zip"
	z.write_bytes(b"cache")
	out = publish(work, mode, "cache", "cache", "open/open-sources.zip=" + str(z))
	assert "open/open-sources.zip" in files(origin, "cache"), out


def test_replace_removes_files_of_a_folder_that_are_not_named(repo, monkeypatch):
	"""PUBLISH_REPLACE: a source or satellite that disappears loses its file; other files of the branch stay."""
	origin, work, tmp = repo
	a, b, top = tmp / "a.xml", tmp / "b.xml", tmp / "satellites.xml"
	for f in (a, b, top):
		f.write_text(f.name)
	publish(work, "latest", "results", "one", "satellites.xml=" + str(top), "sources/a.xml=" + str(a), "sources/b.xml=" + str(b))
	assert files(origin, "results") == ["satellites.xml", "sources/a.xml", "sources/b.xml"]
	monkeypatch.setenv("PUBLISH_REPLACE", "sources dvbv5")
	publish(work, "latest", "results", "two", "sources/a.xml=" + str(a))
	assert files(origin, "results") == ["satellites.xml", "sources/a.xml"]
	# Nothing new and nothing removed: unchanged, no push.
	before = git(origin, "rev-parse", "results")
	assert "unchanged" in publish(work, "latest", "results", "three", "sources/a.xml=" + str(a))
	assert git(origin, "rev-parse", "results") == before


def _run(work, *args, env=None):
	return subprocess.run(["sh", str(SCRIPT), *args], cwd=work, capture_output=True, text=True, env=env)


@pytest.mark.parametrize("mode", ["latest", "history"])
def test_a_failed_copy_stops_without_a_push(repo, mode, monkeypatch):
	"""A step that fails (here: cp of one file) must stop the script before anything is pushed. In latest mode with
	PUBLISH_REPLACE the folder was emptied first, so a push would lose files of the branch."""
	origin, work, tmp = repo
	top, a, bad = tmp / "satellites.xml", tmp / "a.xml", tmp / "bad.xml"
	for f in (top, a, bad):
		f.write_text(f.name)
	publish(work, mode, "results", "one", "satellites.xml=" + str(top), "sources/a.xml=" + str(a))
	before = git(origin, "rev-parse", "results")
	# A cp that fails for bad.xml only (root can read any file, so chmod 000 would not do on every machine).
	fake = tmp / "bin"
	fake.mkdir()
	(fake / "cp").write_text('#!/bin/sh\ncase "$1" in *bad.xml) echo "cp: cannot read $1" >&2; exit 1 ;; esac\nexec /bin/cp "$@"\n')
	(fake / "cp").chmod(0o755)
	env = dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}", PUBLISH_REPLACE="sources")
	top.write_text("changed")
	r = _run(work, mode, "results", "two", "satellites.xml=" + str(top), "sources/a.xml=" + str(bad), env=env)
	assert r.returncode != 0, r.stdout + r.stderr
	assert "retrying" not in r.stdout  # not a rejected push: no second and third try
	assert git(origin, "rev-parse", "results") == before
	assert git(origin, "show", "results:sources/a.xml") == "a.xml"
	assert git(work, "worktree", "list").count("\n") == 0  # the temporary worktree is removed


@pytest.mark.parametrize("mode", ["latest", "history"])
def test_a_path_with_non_ascii_letters_is_published_and_kept(repo, mode):
	"""git quotes such a path in its output unless told not to; the file must not fall out of the branch."""
	origin, work, tmp = repo
	e, top = tmp / "e.xml", tmp / "satellites.xml"
	e.write_text("e")
	top.write_text("one")
	publish(work, mode, "results", "one", "satellites.xml=" + str(top), "sources/Télé.xml=" + str(e))
	top.write_text("two")
	publish(work, mode, "results", "two", "satellites.xml=" + str(top))
	assert git(origin, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", "results").splitlines() == [
		"satellites.xml", "sources/Télé.xml"]
	assert git(origin, "show", "results:sources/Télé.xml") == "e"


@pytest.mark.parametrize("mode", ["latest", "history"])
def test_relative_file_names_pass_the_check_before_the_push(repo, mode):
	"""The workflow names its files relative to the checkout (out/...); the check after the build must find them."""
	origin, work, tmp = repo
	(work / "out").mkdir()
	(work / "out" / "satellites.xml").write_text("rel")
	publish(work, mode, "results", "one", "satellites.xml=out/satellites.xml")
	assert git(origin, "show", "results:satellites.xml") == "rel"


def _log(origin, branch, fmt, path):
	return git(origin, "-c", "core.quotePath=false", "log", "-1", "--format=" + fmt, branch, "--", path)


def test_latest_keeps_date_and_message_of_every_unchanged_file_over_a_long_chain(repo):
	"""Every unchanged file keeps the date and message of its last change, also deep in a chain of many commits and
	after several runs; a changed or new file gets the date and message of this run. One commit per file."""
	origin, work, tmp = repo
	src = tmp / "src"
	(src / "services").mkdir(parents=True)
	names = ["satellites.xml", "services/a b.json", "services/Télé.json"] + ["services/s%03d.json" % i for i in range(40)]
	for n in names:
		(src / n).write_text(n)
	args = ["%s=%s" % (n, src / n) for n in names]
	publish(work, "latest", "results", "one", *args)
	first = {n: (_log(origin, "results", "%cI", n), _log(origin, "results", "%aI", n)) for n in names}
	time.sleep(1.1)  # a later second for the files of the next runs
	(src / "services/s007.json").write_text("changed")
	publish(work, "latest", "results", "two", *args)
	time.sleep(1.1)
	(src / "satellites.xml").write_text("changed")
	(src / "services/new.json").write_text("new")
	publish(work, "latest", "results", "three", *args, "services/new.json=%s" % (src / "services/new.json"))
	all_names = names + ["services/new.json"]
	assert int(git(origin, "rev-list", "--count", "results")) == len(all_names)
	assert git(origin, "rev-list", "--count", "--merges", "results") == "0"
	want = {n: "one" for n in names}
	want["services/s007.json"] = "two"
	want["satellites.xml"] = want["services/new.json"] = "three"
	for n in all_names:
		assert _log(origin, "results", "%s", n) == want[n], n
		if want[n] == "one":
			assert (_log(origin, "results", "%cI", n), _log(origin, "results", "%aI", n)) == first[n], n
	assert _log(origin, "results", "%ct", "services/s007.json") < _log(origin, "results", "%ct", "satellites.xml")
	# Every commit adds or changes exactly one file, oldest date first.
	out = git(origin, "-c", "core.quotePath=false", "log", "--reverse", "--format=%x01%ct", "--name-only", "results")
	chunks = [c.split("\n") for c in out.split("\x01")[1:]]
	assert all(len([line for line in c[1:] if line]) == 1 for c in chunks)
	dates = [int(c[0]) for c in chunks]
	assert dates == sorted(dates)
	assert sorted(line for c in chunks for line in c[1:] if line) == sorted(all_names)
	assert git(origin, "show", "results:services/a b.json") == "services/a b.json"
	assert git(work, "for-each-ref", "refs/publish-tmp") == ""  # the temporary ref of git fast-import is gone


@pytest.mark.long
def test_latest_time_grows_linearly_with_the_number_of_files(repo, monkeypatch):
	"""A run on a branch of thousands of files (one commit each) must not ask the history per file: that grew with the
	square of the number of files and ran past the 15-minute limit of the job at about 4000 files. Upper bound: the
	second run (one file changed) takes at most about as long as building the branch plus a margin."""
	origin, work, tmp = repo
	n = int(os.environ.get("PUBLISH_PERF_FILES", "2000"))
	src = tmp / "src" / "services"
	src.mkdir(parents=True)
	args = []
	for i in range(n):
		(src / ("s%05d.json" % i)).write_text(str(i))
		args.append("services/s%05d.json=%s" % (i, src / ("s%05d.json" % i)))
	monkeypatch.setenv("PUBLISH_REPLACE", "services")
	t0 = time.monotonic()
	publish(work, "latest", "results", "one", *args)
	first = time.monotonic() - t0
	(src / "s00001.json").write_text("changed")
	t0 = time.monotonic()
	publish(work, "latest", "results", "two", *args)
	second = time.monotonic() - t0
	assert int(git(origin, "rev-list", "--count", "results")) == n
	assert _log(origin, "results", "%s", "services/s00001.json") == "two"
	assert _log(origin, "results", "%s", "services/s00002.json") == "one"
	assert second < 2 * first + 30, (first, second)
	assert second < float(os.environ.get("PUBLISH_PERF_LIMIT", "300")), (first, second)


@pytest.mark.parametrize("mode", ["latest", "history"])
def test_the_number_of_git_processes_does_not_grow_with_the_files(repo, mode):
	"""A git process per file took most of the time of a publication (thousands of files in results)."""
	origin, work, tmp = repo
	real, calls = shutil.which("git"), tmp / "calls"
	(tmp / "bin").mkdir()
	(tmp / "bin" / "git").write_text(f'#!/bin/sh\necho x >> "{calls}"\nexec "{real}" "$@"\n')
	(tmp / "bin" / "git").chmod(0o755)
	env = dict(os.environ, PATH=f"{tmp / 'bin'}:{os.environ['PATH']}")
	counted = []
	for n in (2, 40):
		args = []
		for i in range(n):
			(tmp / f"{n}-{i}").write_text(f"{n} {i}")
			args.append(f"d{i % 3}/f{i}={tmp / f'{n}-{i}'}")
		calls.write_text("")
		r = _run(work, mode, f"b{n}", "m", *args, env=env)
		assert r.returncode == 0, r.stdout + r.stderr
		assert len(files(origin, f"b{n}")) == n
		counted.append(len(calls.read_text().split()))
	assert counted[0] == counted[1], counted


@pytest.mark.parametrize("mode", ["latest", "history"])
def test_a_file_that_is_not_in_the_new_branch_as_it_was_built_stops_the_push(repo, mode):
	"""The check before the push hashes every named file again: one that changed after it was copied is noticed."""
	origin, work, tmp = repo
	a, b = tmp / "a.xml", tmp / "b.xml"
	a.write_text("a")
	b.write_text("b")
	(tmp / "bin").mkdir()
	(tmp / "bin" / "cp").write_text('#!/bin/sh\n/bin/cp "$@"\ncase "$1" in *b.xml) echo other > "$1" ;; esac\n')
	(tmp / "bin" / "cp").chmod(0o755)
	env = dict(os.environ, PATH=f"{tmp / 'bin'}:{os.environ['PATH']}")
	r = _run(work, mode, "results", "one", "x/a.xml=" + str(a), "x/b é.xml=" + str(b), env=env)
	assert r.returncode != 0 and "x/b é.xml is not in the new branch" in r.stderr, r.stdout + r.stderr
	with pytest.raises(subprocess.CalledProcessError):
		git(origin, "rev-parse", "--verify", "results")
