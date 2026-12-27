"""opkg leaves the certificate check of its feeds to wget (libopkg's wget backend runs /usr/bin/wget). Measured on
OpenATV 8.0.1: /usr/bin/wget is GNU Wget, which refuses a self-signed, expired, untrusted or wrong-host certificate.
On an image where /usr/bin/wget is BusyBox the check depends on how BusyBox was built: the self-test warns there (a
warning, not a failure), and says which wget it found everywhere else."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"))
sys.path.insert(0, str(ROOT / "clients" / "common"))
import selftest  # noqa: E402

GNU = "GNU Wget 1.25.0 built on linux-gnueabi.\n\n-cares +digest -gpgme +https +ipv6 +ssl/openssl\n"
BUSYBOX = "BusyBox v1.36.1 () multi-call binary.\n\nUsage: wget [-cqS] [--spider] URL...\n"


def link(tmp_path, target_name):
	target = tmp_path / target_name
	target.write_text("#!/bin/sh\n")
	path = tmp_path / "wget"
	os.symlink(str(target), str(path))
	return str(path)


def test_gnu_wget_is_named_without_a_warning(tmp_path):
	results = selftest.wget(link(tmp_path, "wget.wget"), version=GNU)
	assert results == [(selftest.INFO, "wget", "GNU Wget 1.25.0")]


def test_a_link_to_busybox_is_a_warning_not_a_failure(tmp_path):
	for name in ("busybox", "busybox.nosuid"):
		sub = tmp_path / name.replace(".", "_")
		sub.mkdir()
		results = selftest.wget(link(sub, name), version="")
		assert [(status, area) for status, area, _text in results] == [(selftest.WARN, "wget")]
		text = str(results[0][2])
		assert text.startswith("BusyBox wget: ") and "certificate" in text and "GNU Wget" in text


def test_busybox_is_not_asked_for_its_version(tmp_path, monkeypatch):
	monkeypatch.setattr(selftest, "_wget_version", lambda path: (_ for _ in ()).throw(AssertionError("ran wget")))
	assert selftest.wget(link(tmp_path, "busybox"))[0][0] == selftest.WARN


def test_a_wget_that_says_busybox_or_is_unknown_is_a_warning(tmp_path):
	path = link(tmp_path, "wget.real")
	assert str(selftest.wget(path, version=BUSYBOX)[0][2]).startswith("BusyBox wget: ")
	unknown = selftest.wget(path, version="")
	assert unknown[0][0] == selftest.WARN and str(unknown[0][2]).startswith(path + ": ")


def test_no_wget_no_line(tmp_path):
	assert selftest.wget(str(tmp_path / "none"), version=GNU) == []


def test_the_version_comes_from_the_program(tmp_path):
	program = tmp_path / "wget"
	program.write_text("#!/bin/sh\necho 'GNU Wget 9.9 built on test.'\n")
	program.chmod(0o755)
	assert selftest.wget(str(program)) == [(selftest.INFO, "wget", "GNU Wget 9.9")]


def test_the_self_test_runs_the_wget_check(tmp_path):
	results = selftest.run({}, {}, {}, lambda *a: (404, b""), enigma_info=str(tmp_path / "x"), issue=str(tmp_path / "y"),
		feed_conf=str(tmp_path / "z"), space_paths=(str(tmp_path),), cmdline=str(tmp_path / "c"), startup_dirs=(),
		wget_path=link(tmp_path, "busybox"))
	assert any(status == selftest.WARN and area == "wget" for status, area, _text in results)
	assert not any(status == selftest.FAIL and area == "wget" for status, area, _text in results)
