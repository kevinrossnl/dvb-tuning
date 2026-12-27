"""receiver: the protections of the upload tool and the settings page (limited reads, redirects, value checks of
satellites.xml, deviation from the file on the box, forgetting the token, the key of the page)."""
import hashlib
import io
import json
import os
import re
import urllib.request

import pytest

from test_receiver import FakeAPI, PLUGIN, RECEIVER, TOKEN, load, settings
from test_channel_lists_update import raw

up = load("channel_lists_update_sec", os.path.join(RECEIVER, "channel_lists_update.py"))
DATA = os.path.join(os.path.dirname(__file__), "..", "data")
with open(os.path.join(DATA, "oe-alliance-satellites.xml"), "rb") as f:
	OE = f.read()
with open(os.path.join(DATA, "openpli-satellites.xml"), "rb") as f:
	PLI = f.read()


# --- limited reads ------------------------------------------------------------------------------------------------

class Body(io.BytesIO):
	pass


def test_read_limited_refuses_more_than_the_limit():
	assert up.read_limited(Body(b"x" * 10), limit=10) == b"x" * 10
	with pytest.raises(up.ResponseTooLarge):
		up.read_limited(Body(b"x" * 11), limit=10)
	assert up.READ_LIMIT == up.SAT_MAX_BYTES + 1


def trickling_server(bytes_total=200, pause=0.05):
	"""A local server that sends a satellites.xml one byte at a time: every socket read gets data within the
	timeout, so only an overall time limit ends the download."""
	import http.server
	import threading
	import time

	class Handler(http.server.BaseHTTPRequestHandler):
		def do_GET(self):
			self.send_response(200)
			self.send_header("Content-Length", str(bytes_total))
			self.end_headers()
			try:
				for _ in range(bytes_total):
					self.wfile.write(b"x")
					self.wfile.flush()
					time.sleep(pause)
			except OSError:  # the client gave up
				pass

		def log_message(self, *a):
			pass
	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
	server.daemon_threads = True
	threading.Thread(target=server.serve_forever, daemon=True).start()
	return server


def test_a_trickling_download_ends_at_the_deadline(monkeypatch):
	"""The timeout is per socket operation; a server that sends a byte now and then was never cut off. Each
	file has a deadline (DOWNLOAD_DEADLINE seconds) and ends with a TemporaryError (tried again later)."""
	import time
	assert up.DOWNLOAD_DEADLINE == 120
	monkeypatch.setattr(up, "DOWNLOAD_DEADLINE", 1)
	server = trickling_server()
	try:
		start = time.monotonic()
		with pytest.raises(up.TemporaryError, match="longer than 1 seconds"):
			up.urllib_transport("GET", f"http://127.0.0.1:{server.server_port}/satellites.xml", {}, None, 5)
		assert time.monotonic() - start < 3
	finally:
		server.shutdown()
		server.server_close()


def test_a_trickling_download_releases_the_lock(tmp_path, monkeypatch):
	"""The update that hangs on such a server ends, says why, and frees the lock for the next run."""
	import time
	monkeypatch.setattr(up, "DOWNLOAD_DEADLINE", 1)
	server = trickling_server()
	monkeypatch.setattr(up, "RAW_HOST", f"http://127.0.0.1:{server.server_port}")
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nprovider = github\nupstream = org/dvbgen\ntimeout = 5\n")
	target = tmp_path / "satellites.xml"
	monkeypatch.setattr(up.update_satellites, "__defaults__", (up.urllib_transport, None, str(target), str(tmp_path / "work"),
		str(tmp_path / "state.json"), False, print, None, False, str(tmp_path / "image.xml"), str(tmp_path / "changes.json"), None))
	out = []
	try:
		start = time.monotonic()
		assert up.main(["--config", str(conf), "--update-satellites"], out=out.append) != 0
		assert time.monotonic() - start < 5
	finally:
		server.shutdown()
		server.server_close()
	assert any("longer than 1 seconds" in line for line in out), out
	assert not target.exists()
	up.JobLock().acquire().release()  # free again


def cutting_server(status=200, size=20000):
	"""A local server that names a size, sends half of it and closes the connection."""
	import http.server
	import threading

	class Handler(http.server.BaseHTTPRequestHandler):
		def do_GET(self):
			self.send_response(status)
			self.send_header("Content-Length", str(size))
			self.end_headers()
			self.wfile.write(b"x" * (size // 2))

		def log_message(self, *a):
			pass
	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
	server.daemon_threads = True
	threading.Thread(target=server.serve_forever, daemon=True).start()
	return server


def test_a_download_that_is_cut_off_names_the_connection(monkeypatch):
	"""Half a file is a connection that was lost, not a file of the project with a wrong checksum; it may pass."""
	server = cutting_server()
	monkeypatch.setattr(up, "RAW_HOST", f"http://127.0.0.1:{server.server_port}")
	try:
		with pytest.raises(up.NoAnswer, match="could not reach .*the connection was lost after 9 of 19 KB"):
			up.download_file(up.normalize({"upstream": "org/dvbgen", "timeout": 5}), up.urllib_transport, "results", "satellites.xml", 1 << 20)
	finally:
		server.shutdown()
		server.server_close()


def test_an_error_page_that_is_cut_off_keeps_its_status():
	"""The status says more than the half page."""
	server = cutting_server(status=404)
	try:
		assert up.urllib_transport("GET", f"http://127.0.0.1:{server.server_port}/x", {}, None, 5) == (404, b"x" * 10000)
	finally:
		server.shutdown()
		server.server_close()


def test_read_limited_reads_in_blocks_until_the_end():
	class Slow(io.BytesIO):
		def read1(self, n=-1):
			return super().read1(min(n, 3))
	assert up.read_limited(Slow(b"x" * 10), limit=10) == b"x" * 10
	with pytest.raises(up.ResponseTooLarge):
		up.read_limited(Slow(b"x" * 11), limit=10)


def test_api_answer_larger_than_1_mb_is_refused():
	big = b'{"login": "' + b"a" * (up.API_MAX_BYTES + 10) + b'"}'
	with pytest.raises(up.ResponseTooLarge):
		up.api_call(settings(), lambda *a: (200, big), "GET", "/user")


def test_too_large_error_is_not_reported_as_unreachable():
	def transport(*a):
		raise up.ResponseTooLarge("the server sent more than 2048 KB; refused")
	with pytest.raises(up.ResponseTooLarge, match="more than"):
		up.api_call(settings(), transport, "GET", "/user")
	with pytest.raises(up.ResponseTooLarge, match="more than"):
		up.download_satellites(settings(), transport)


# --- redirects ----------------------------------------------------------------------------------------------------

def redirect(method, old, new, code=301):
	req = urllib.request.Request(old, method=method, headers={"Authorization": "Bearer " + TOKEN, "Accept": "x"})
	return up.SafeRedirect().redirect_request(req, io.BytesIO(b""), code, "Moved", {}, new)


def test_redirect_on_the_same_host_keeps_the_token():
	new = redirect("GET", "https://api.github.com/repos/a/b", "https://api.github.com/repositories/1")
	assert new is not None and new.get_header("Authorization") == "Bearer " + TOKEN


@pytest.mark.parametrize("target", ["https://evil.example.org/x", "http://api.github.com/x", "https://api.github.com:444/x"])
def test_redirect_to_another_host_or_to_http_drops_the_token(target):
	new = redirect("GET", "https://api.github.com/repos/a/b", target)
	assert new is not None and new.get_header("Authorization") is None
	assert not any(k.lower() == "authorization" for k in list(new.headers) + list(new.unredirected_hdrs))


@pytest.mark.parametrize("method", ["PUT", "POST", "PATCH", "DELETE"])
def test_writes_are_never_redirected(method):
	assert redirect(method, "https://api.github.com/repos/a/b/contents/x", "https://api.github.com/repos/c/d/contents/x", 307) is None


def test_transport_uses_the_safe_redirect_handler():
	assert any(isinstance(h, up.SafeRedirect) for h in up._opener.handlers)


# --- satellites.xml values ----------------------------------------------------------------------------------------

def test_real_files_pass_the_value_checks():
	for data in (OE, PLI):
		info = up.validate_satellites(data)
		assert info["satellites"] > 200 and info["transponders"] > 3000 and -1771 in info["positions"]


def test_doctype_anywhere_is_refused():
	data = OE.replace(b"</satellites>", b"<!DOCTYPE x [<!ENTITY a 'b'>]></satellites>")
	assert len(OE) > 8192 and data.lower().index(b"<!doctype") > 8192
	with pytest.raises(up.UploadError, match="DOCTYPE"):
		up.validate_satellites(data)


def _encoded(data, codec, bom=b""):
	"""data (a UTF-8 XML file) in another encoding, the declaration saying so, a DOCTYPE with entities in it."""
	text = data.decode("utf-8").replace('encoding="UTF-8"', 'encoding="%s"' % codec.split("-le")[0].split("-be")[0], 1)
	text = text.replace("<satellites>", '<!DOCTYPE s [<!ENTITY e "x"><!ENTITY f SYSTEM "file:///etc/passwd">]>\n<satellites>', 1)
	return bom + text.encode(codec)


@pytest.mark.parametrize("codec,bom", [
	("utf-16-le", b"\xff\xfe"), ("utf-16-be", b"\xfe\xff"), ("utf-16-le", b""), ("utf-16-be", b""),
	("utf-32-le", b"\xff\xfe\x00\x00"), ("utf-32-be", b"\x00\x00\xfe\xff"),
], ids=["utf16le-bom", "utf16be-bom", "utf16le", "utf16be", "utf32le-bom", "utf32be-bom"])
def test_doctype_in_another_encoding_is_refused(codec, bom):
	"""The byte search for <!doctype does not see it in UTF-16 or UTF-32; only strict UTF-8 is accepted."""
	data = _encoded(OE, codec, bom)
	with pytest.raises(up.UploadError):
		up.validate_satellites(data)
	assert up.summary_of(data) is None


@pytest.mark.parametrize("data", [
	b"\xef\xbb\xbf" + OE,  # UTF-8 byte order mark
	OE.replace(b'encoding="UTF-8"', b'encoding="ISO-8859-1"', 1),
	OE.replace(b'encoding="UTF-8"', b"encoding='UTF-16'", 1),
	OE.replace(b'encoding="UTF-8"', b'encoding="utf8"', 1),  # expat does not know this name
	OE.replace(b"<satellites>", b"<satellites><!-- \xff\xfe -->", 1),  # not UTF-8
], ids=["utf8-bom", "latin1-declared", "utf16-declared", "utf8-alias", "invalid-utf8"])
def test_only_plain_utf8_is_accepted(data):
	"""As a download. The file on the box may be in another encoding, when it is what it declares (test_list_encoding.py)."""
	with pytest.raises(up.UploadError, match="UTF-8"):
		up.validate_satellites(data)
	readable = b'"ISO-8859-1"' in data[:60] or b'"utf8"' in data[:60]
	assert (up.summary_of(data) is not None) == readable


def test_utf8_declarations_that_are_accepted():
	for decl in (b'encoding="utf-8"', b"encoding='UTF-8'", b'encoding = "UTF-8"'):
		assert up.validate_satellites(OE.replace(b'encoding="UTF-8"', decl, 1))["satellites"] > 50
	assert up.validate_satellites(OE.replace(b' encoding="UTF-8"', b"", 1))["satellites"] > 50


def test_the_expat_handlers_refuse_a_doctype_the_text_search_would_miss(monkeypatch):
	"""Second line of defence: the parser itself refuses DOCTYPE and entity declarations."""
	monkeypatch.setattr(up, "_has_doctype_text", lambda text: False)
	data = OE.replace(b"<satellites>", b'<!DOCTYPE s [<!ENTITY e "x">]>\n<satellites>', 1)
	with pytest.raises(up.UploadError, match="DOCTYPE"):
		up.validate_satellites(data)


def first_tp(data, old, new):
	"""data with the first occurrence of old (in a transponder line) replaced by new."""
	i = data.index(b"<transponder ")
	j = data.index(b"/>", i)
	line = data[i:j]
	assert old in line, line
	return data[:i] + line.replace(old, new, 1) + data[j:]


@pytest.mark.parametrize("old,new,what", [
	(b'frequency="', b'frequency="9', "frequency"),
	(b'symbol_rate="', b'symbol_rate="9999', "symbol_rate"),
	(b'polarization="', b'polarization="7', "polarization"),
	(b'fec_inner="', b'fec_inner="9', "fec_inner"),
	(b'system="', b'system="5', "system"),
	(b'modulation="', b'modulation="9', "modulation"),
	(b'symbol_rate="', b'is_id="300" symbol_rate="', "is_id"),
	(b'symbol_rate="', b't2mi_pid="9000" symbol_rate="', "t2mi_pid"),
	(b'symbol_rate="', b'pls_code="300000" symbol_rate="', "pls_code"),
	(b'symbol_rate="', b'pls_mode="4" symbol_rate="', "pls_mode"),
	(b'symbol_rate="', b't2mi_plp_id="256" symbol_rate="', "t2mi_plp_id"),
	(b'symbol_rate="', b'is_id="1x" symbol_rate="', "is_id"),
])
def test_values_out_of_range_are_refused(old, new, what):
	with pytest.raises(up.UploadError, match=what):
		up.validate_satellites(first_tp(OE, old, new))


def test_sat_position_and_flags_are_checked():
	bad = re.sub(rb'position="-?\d+"', b'position="2500"', OE, count=1)
	assert bad != OE
	with pytest.raises(up.UploadError, match="position"):
		up.validate_satellites(bad)
	with pytest.raises(up.UploadError, match="flags"):
		up.validate_satellites(OE.replace(b'flags="1"', b'flags="a"', 1))


# --- deviation from the file on the box ---------------------------------------------------------------------------

def paths(tmp_path):
	target = tmp_path / "tuxbox" / "satellites.xml"
	target.parent.mkdir()
	target.write_bytes(OE)
	work = tmp_path / "channellistsupdate"
	# a list this project installed (the deviation rules apply only against such a list)
	work.mkdir()
	(work / "state.json").write_text(json.dumps({"satellites": {"installed_sha": hashlib.sha1(OE).hexdigest()}}))
	return str(target), str(work), str(work / "state.json")


def drop_sats(data, keep_every):
	"""data with only every keep_every-th <sat> block (fewer positions and transponders)."""
	parts = re.split(rb"(?=\t<sat )", data)
	head, sats = parts[0], parts[1:]
	tail = b""
	if sats and b"</satellites>" in sats[-1]:
		last, tail = sats[-1].split(b"</satellites>", 1)
		sats[-1] = last
		tail = b"</satellites>" + tail
	return head + b"".join(s for n, s in enumerate(sats) if n % keep_every == 0) + tail


def test_a_download_that_loses_many_positions_is_refused(tmp_path):
	target, work, state = paths(tmp_path)
	small = drop_sats(PLI, 2)
	assert up.validate_satellites(small)["satellites"] >= up.SAT_MIN_SATELLITES
	with pytest.raises(up.SatellitesDeviation, match="positions on the box are missing"):
		up.install_satellites(small, target, work, state)
	with pytest.raises(up.SatellitesDeviation):
		up.install_satellites(small, target, work, state, dry_run=True)
	assert open(target, "rb").read() == OE  # nothing changed
	r = up.install_satellites(small, target, work, state, force=True)
	assert r["action"] == "installed" and r["forced"] and open(target, "rb").read() == small


def test_a_download_with_far_fewer_or_far_more_transponders_is_refused(tmp_path):
	target, work, state = paths(tmp_path)
	info = up.validate_satellites(PLI)
	old = up.summary_of(OE)
	assert up.deviation(dict(info, transponders=int(old[1] * 0.7)), OE).startswith("the download has")
	assert "more than twice" in up.deviation(dict(info, transponders=old[1] * 2 + 1), OE)
	assert up.deviation(info, OE) == ""  # the normal case: a few transponders more or less
	assert up.deviation(info, b"not xml") == ""  # a broken file on the box can always be replaced
	assert up.install_satellites(PLI, target, work, state)["action"] == "installed"


def test_cli_force(tmp_path, monkeypatch):
	target, work, state = paths(tmp_path)
	monkeypatch.setattr(up.update_satellites, "__defaults__", (up.urllib_transport, None, target, work, state, False, print, None, False, target + ".image", os.path.join(work, "changes.json"), None))
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nprovider = github\nupstream = org/dvbgen\ntoken = %s\n" % TOKEN)
	small = drop_sats(PLI, 2)
	out = []
	assert up.main(["--config", str(conf), "--update-satellites"], transport=raw(small), out=out.append) == 1
	assert "differs too much" in out[-1] and open(target, "rb").read() == OE
	assert up.main(["--config", str(conf), "--update-satellites", "--force"], transport=raw(small), out=out.append) == 0
	assert open(target, "rb").read() == small and any("forced" in line for line in out)


# --- forgetting the token -----------------------------------------------------------------------------------------

def test_forget_token_removes_the_file_and_a_token_in_the_settings(tmp_path):
	conf, token = tmp_path / "channellistsupdate.conf", tmp_path / "channellistsupdate.token"
	conf.write_text("[upload]\nprovider = github\nupstream = org/dvbgen\ntoken = %s\n[scan]\nschedule = weekly\n" % TOKEN)
	token.write_text(TOKEN + "\n")
	message = up.forget_token(str(conf), str(token))
	assert "token removed" in message and not token.exists()
	s, sections = up.load_config(str(conf))
	assert s["token"] == "" and sections["scan"]["schedule"] == "weekly" and TOKEN not in conf.read_text()
	assert up.forget_token(str(conf), str(token)) == "there was no token on this receiver"


def test_cli_forget_token(tmp_path):
	conf, token = tmp_path / "channellistsupdate.conf", tmp_path / "channellistsupdate.token"
	conf.write_text("[upload]\nprovider = github\nupstream = org/dvbgen\ntoken_file = %s\n" % token)
	token.write_text(TOKEN + "\n")
	out = []
	assert up.main(["--config", str(conf), "--forget-token"], out=out.append) == 0
	assert not token.exists() and "token removed" in out[-1] and TOKEN not in out[-1]
