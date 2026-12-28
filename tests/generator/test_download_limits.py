"""Downloads of the generator have limits: https only, also after a redirect; a size limit on what is read,
also after gzip or zip; a time limit; and a downloaded open source is checked before it is used or cached, so an error
page that came with HTTP 200 is not kept for 24 hours (the old cache is used instead)."""
import gzip
import http.server
import importlib.util
import io
import json
import os
import subprocess
import tarfile
import threading
import urllib.request
import zipfile
from pathlib import Path

import pytest

from dvbgen import download

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data"


def script(name):
	spec = importlib.util.spec_from_file_location(name.replace("-", "_").replace(".py", ""), ROOT / "scripts" / name)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


class Answer(io.BytesIO):
	status = 200

	def __init__(self, data, headers=None):
		super().__init__(data)
		self.headers = headers or {}

	def __enter__(self):
		return self

	def __exit__(self, *args):
		return False


# --- dvbgen/download.py ---------------------------------------------------------------------------------------------

def test_only_https_is_fetched():
	for url in ("http://example.org/x", "ftp://example.org/x", "file:///etc/passwd", "HTTP://example.org"):
		with pytest.raises(download.NotHttps):
			download.get(url, 100, open_url=lambda *a, **k: pytest.fail("fetched"))


def test_a_redirect_to_http_is_refused():
	handler = download.HttpsRedirects()
	request = urllib.request.Request("https://example.org/x")
	with pytest.raises(download.NotHttps):
		handler.redirect_request(request, None, 302, "Found", {}, "http://example.org/y")
	assert handler.redirect_request(request, None, 302, "Found", {}, "https://example.org/y").full_url == "https://example.org/y"


def test_a_too_large_answer_is_refused():
	assert download.get("https://example.org/x", 10, open_url=lambda r, timeout: Answer(b"x" * 10)) == b"x" * 10
	with pytest.raises(download.TooLarge):
		download.get("https://example.org/x", 10, open_url=lambda r, timeout: Answer(b"x" * 11))


def test_the_time_limit_is_passed_on():
	seen = {}

	def open_url(request, timeout):
		seen["timeout"] = timeout
		return Answer(b"ok")
	download.get("https://example.org/x", 10, open_url=open_url)
	assert 0 < seen["timeout"] <= 120


def test_a_gzip_bomb_is_refused():
	bomb = gzip.compress(b"\0" * 5_000_000)
	assert len(bomb) < 10_000
	assert download.gunzip(gzip.compress(b"abc"), 10) == b"abc"
	with pytest.raises(download.TooLarge):
		download.gunzip(bomb, 1_000_000)


def test_an_answer_that_stops_early_is_refused():
	"""http.client gives what it has when the connection closes before Content-Length."""
	class Handler(http.server.BaseHTTPRequestHandler):
		def do_GET(self):
			self.send_response(200)
			self.send_header("Content-Length", "1000")
			self.end_headers()
			self.wfile.write(b"y" * (1000 if self.path == "/whole" else 300))
			self.close_connection = True

		def log_message(self, *args):
			pass
	server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

	def fetch(path, limit=5000):
		return download.get("https://example.org/", limit, open_url=lambda r, timeout: opener.open(
			f"http://127.0.0.1:{server.server_port}{path}", timeout=timeout))
	try:
		assert len(fetch("/whole")) == 1000
		for kind in (download.Truncated, ValueError, OSError):  # what the callers catch
			with pytest.raises(kind):
				fetch("/part")
		with pytest.raises(download.TooLarge):
			fetch("/whole", 10)
	finally:
		server.shutdown()
		server.server_close()


def test_the_length_of_a_packed_answer_is_not_compared():
	packed = Answer(b"abc", {"Content-Length": "2", "Content-Encoding": "gzip"})
	assert download.get("https://example.org/x", 10, open_url=lambda r, timeout: packed) == b"abc"


def test_a_gzip_stream_that_stops_early_is_refused():
	data = gzip.compress(bytes(range(256)) * 40)
	with pytest.raises(download.Truncated):
		download.gunzip(data[:len(data) // 2], 100_000)
	assert len(download.gunzip(data, 100_000)) == 256 * 40


def test_a_zip_member_larger_than_the_limit_is_refused(tmp_path):
	path = tmp_path / "a.zip"
	with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
		z.writestr("big", b"\0" * 2_000_000)
		z.writestr("small", b"abc")
	with zipfile.ZipFile(path) as z:
		assert download.zip_member(z, "small", 10) == b"abc"
		with pytest.raises(download.TooLarge):
			download.zip_member(z, "big", 1_000_000)


# --- the scripts and modules that download or unpack ---------------------------------------------------------------

@pytest.mark.parametrize("name, function", [("satellites/positions_sources_cached.py", "download"),
	("satellites/fetch_settings.py", "get")])
def test_the_download_functions_of_the_scripts_refuse_http(name, function):
	with pytest.raises(download.NotHttps):
		getattr(script(name), function)("http://example.org/file")


def test_sec_fleets_refuses_a_gzip_bomb():
	sf = script("satellites/sec_fleets.py")
	bomb = gzip.compress(b"\0" * (sf.MAX_BYTES + 1))
	with pytest.raises(ValueError):
		sf.request("https://www.sec.gov/x", "agent", opener=lambda req, timeout: Answer(bomb, {"Content-Encoding": "gzip"}))
	with pytest.raises(download.NotHttps):
		sf.request("http://www.sec.gov/x", "agent", opener=lambda req, timeout: Answer(b"x"))


def fetch_with(tmp_path, tarball):
	"""scripts/results/fetch_open_sources.sh with a curl that notes how it is called and gives this tarball. -> (what it says, the
	arguments of every curl, the folder)"""
	bin_, calls, out = tmp_path / "bin", tmp_path / "calls", tmp_path / "open"
	bin_.mkdir()
	(bin_ / "curl").write_text('#!/bin/sh\necho "$*" >> "$CALLS"\nwhile [ "$1" != -o ]; do shift; done\ncp "$TARBALL_OF_TEST" "$2"\n')
	(bin_ / "curl").chmod(0o755)
	r = subprocess.run(["sh", str(ROOT / "scripts" / "results" / "fetch_open_sources.sh"), str(out), "dtv-scan-tables"], capture_output=True, text=True,
		env=dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", CALLS=str(calls), TARBALL_OF_TEST=str(tarball)))
	assert r.returncode == 0, r.stderr
	return r.stdout, [line.split() for line in calls.read_text().splitlines()], out


def tarball_of(tmp_path, size):
	"""A tarball as GitHub makes it, with a cable list of so many bytes and a folder nobody asks for (dvb-s)."""
	path = tmp_path / "t.tar.gz"
	with tarfile.open(path, "w:gz", compresslevel=1) as tar:
		for name, count in (("dvb-c/x", size), ("dvb-t/x", 1), ("atsc/x", 1), ("dvb-s/x", 1)):
			info = tarfile.TarInfo(f"dtv-scan-tables-tvheadend/{name}")
			info.size = count
			tar.addfile(info, io.BytesIO(bytes(count)))
	return path


def test_every_download_of_the_open_sources_has_the_limits(tmp_path):
	_, calls, out = fetch_with(tmp_path, tarball_of(tmp_path, 10))
	assert {p.relative_to(out / "dtv-scan-tables").as_posix() for p in out.rglob("*") if p.is_file()} == {"dvb-c/x", "dvb-t/x", "atsc/x"}
	assert len(calls) == 1
	for call in calls:
		options = dict(zip(call, call[1:]))
		assert options["--proto"] == options["--proto-redir"] == "=https" and call[-1].startswith("https://")
		assert int(options["--max-time"]) <= 300 and int(options["--max-filesize"]) <= 32 * 1024 * 1024


def test_a_tarball_that_is_too_large_unpacked_is_not_unpacked(tmp_path):
	said, _, out = fetch_with(tmp_path, tarball_of(tmp_path, 64 * 1024 * 1024 - 1))  # with the two other lists one too many
	assert "dtv-scan-tables: not used (67108865 bytes unpacked, more than 67108864)" in said
	assert list(out.iterdir()) == []


# --- open_sources_cached.py: check before use and cache ---------------------------------------------------------------

def good_files(out):
	(out / "settings").mkdir(parents=True, exist_ok=True)
	(out / "settings" / "openpli-community.lamedb").write_text("eDVB services /4/")
	(out / "dtv-scan-tables" / "dvb-c").mkdir(parents=True, exist_ok=True)
	(out / "dtv-scan-tables" / "dvb-c" / "de-A").write_text("[A]\n")


def old_cache(tmp_path, m):
	src = tmp_path / "src"
	good_files(src)
	path = tmp_path / "old.zip"
	m.write_zip(str(src), str(path))
	index = {"created": "2026-01-01T00:00:00+00:00", "by": "test", "files": m.FILES}
	rewritten = tmp_path / "old2.zip"  # the same files, made long ago: stale
	with zipfile.ZipFile(path) as old, zipfile.ZipFile(rewritten, "w") as new:
		for name in old.namelist():
			new.writestr(name, json.dumps(index) if name == "index.json" else old.read(name))
	return str(rewritten)


def test_a_source_without_a_file_is_not_cached_and_the_old_cache_is_used(tmp_path, monkeypatch):
	m = script("results/open_sources_cached.py")

	def fetch(out, sources):
		(Path(out) / "dtv-scan-tables").mkdir()
		return 0
	monkeypatch.setattr(m, "fetch", fetch)
	out, new = tmp_path / "open", tmp_path / "new.zip"
	assert m.main([str(out), "--cache", old_cache(tmp_path, m), "--new-cache", str(new)]) == 0
	with zipfile.ZipFile(new) as z:  # the attempt is saved, with the files of before
		assert {"settings/openpli-community.lamedb", "dtv-scan-tables/dvb-c/de-A"} <= set(z.namelist())
		assert set(json.loads(z.read("index.json"))["sources"]["settings"]) >= {"attempted", "error"}
	assert (out / "dtv-scan-tables" / "dvb-c" / "de-A").exists()


def test_a_doctype_or_entity_is_refused():
	with pytest.raises(ValueError, match="DOCTYPE"):
		download.refuse_doctype(b'<?xml version="1.0"?>\n<!DOCTYPE x [<!ENTITY a "b">]>\n<satellites/>')
	download.refuse_doctype(b"<satellites/>")


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le"])
def test_a_doctype_in_utf16_or_utf32_is_refused(encoding):
	"""The search looked at ASCII bytes only, so a DOCTYPE in UTF-16 (with or without a BOM) passed. XML with a
	UTF-16/32 byte order mark or NUL bytes is refused: none of the files the generator reads is in such an encoding."""
	text = '<?xml version="1.0"?>\n<!DOCTYPE x [<!ENTITY a "b">]>\n<satellites/>'
	with pytest.raises(ValueError):
		download.refuse_doctype(text.encode(encoding))
	with pytest.raises(ValueError):
		download.refuse_doctype("<satellites/>".encode(encoding))  # no NUL bytes or BOM at all
	download.refuse_doctype("\ufeff<satellites/>".encode("utf-8"))  # a UTF-8 BOM is fine


def test_a_cache_zip_that_unpacks_too_large_is_not_used(tmp_path, monkeypatch):
	m = script("results/open_sources_cached.py")
	monkeypatch.setattr(m, "UNPACKED_LIMIT", 100)
	with pytest.raises(ValueError):
		m.extract(old_cache(tmp_path, m), str(tmp_path / "x"))
