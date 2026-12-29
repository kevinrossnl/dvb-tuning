"""fetch.py of Channel Lists Update Lite: downloads with the Python of the image, checks the certificate, and the script uses it."""
import datetime
import http.server
import os
import ssl
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from test_lite_build import load

ROOT = Path(__file__).resolve().parents[3]
LITE = ROOT / "clients/enigma2-lite/plugin/ChannelListsUpdateLite"
COMMON = ROOT / "clients/shell/lists-common.sh"
fetch = load("lite_fetch", LITE / "fetch.py")
BODY = b"<satellites/>\n" * 1000


def openssl(folder, name, *more):
	subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", "/CN=" + name, "-addext", "subjectAltName=DNS:" + name,
		"-keyout", str(folder / (name + ".key")), "-out", str(folder / (name + ".pem")), *more], check=True, capture_output=True)
	return folder / (name + ".pem"), folder / (name + ".key")


class Handler(http.server.BaseHTTPRequestHandler):
	def do_GET(self):
		if self.path == "/moved":
			self.send_response(302)
			self.send_header("Location", "http://localhost:1/list.xml")
			self.end_headers()
			return
		found = self.path in ("/list.xml", "/short.xml")
		self.send_response(200 if found else 404)
		self.send_header("Content-Length", str(len(BODY) + (5 if self.path == "/short.xml" else 0)))
		self.end_headers()
		self.wfile.write(BODY)

	def log_message(self, *args):
		pass


@pytest.fixture(scope="module")
def certificates(tmp_path_factory):
	folder = tmp_path_factory.mktemp("certificates")
	return {name: openssl(folder, name) for name in ("localhost", "other.example")}


@pytest.fixture
def serve(certificates):
	servers = []

	def start(name="localhost"):
		server = http.server.ThreadingHTTPServer(("localhost", 0), Handler)
		c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
		c.load_cert_chain(*map(str, certificates[name]))
		server.socket = c.wrap_socket(server.socket, server_side=True)
		threading.Thread(target=server.serve_forever, daemon=True).start()
		servers.append(server)
		return "https://localhost:%d" % server.server_address[1]
	yield start
	for server in servers:
		server.shutdown()
		server.server_close()


def get(url, path, ca, limit=10 ** 6):
	return fetch.fetch(url, str(path), limit, 20, roots=str(ca), image_roots=())


def test_a_file_of_a_server_with_a_good_certificate(serve, certificates, tmp_path):
	assert get(serve() + "/list.xml", tmp_path / "f", certificates["localhost"][0]) == 0
	assert (tmp_path / "f").read_bytes() == BODY


def test_a_certificate_that_is_not_right_is_refused(serve, certificates, tmp_path):
	"""An unknown issuer, and the right issuer with another name."""
	assert get(serve() + "/list.xml", tmp_path / "f", certificates["other.example"][0]) == fetch.CERTIFICATE
	assert get(serve("other.example") + "/list.xml", tmp_path / "f", certificates["other.example"][0]) == fetch.CERTIFICATE
	assert not (tmp_path / "f").exists()


def test_a_wrong_clock_is_named():
	error = ssl.SSLError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")
	assert fetch.code_of(error, now=100) == fetch.CLOCK and fetch.code_of(error, now=fetch.MADE + 1) == fetch.CERTIFICATE


def test_what_is_no_whole_file(serve, certificates, tmp_path, capsys):
	base, ca = serve(), certificates["localhost"][0]
	assert get(base + "/none", tmp_path / "f", ca) == fetch.HTTP and capsys.readouterr().out == "404\n"
	assert get(base + "/list.xml", tmp_path / "f", ca, limit=100) == fetch.TOO_LARGE
	assert get(base + "/short.xml", tmp_path / "f", ca) == fetch.OTHER
	assert get(base + "/moved", tmp_path / "f", ca) == fetch.OTHER, "no redirect to an address without https"
	assert get("file:///etc/passwd", tmp_path / "f", ca) == fetch.OTHER
	assert get("https://localhost:1/list.xml", tmp_path / "f", ca) == fetch.OTHER


def test_the_roots_are_root_certificates_that_stay_valid():
	c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
	c.load_verify_locations(cafile=str(LITE / "roots.pem"))
	found = c.get_ca_certs()
	assert len(found) == (LITE / "roots.pem").read_text().count("BEGIN CERTIFICATE") == 8
	for cert in found:
		end = datetime.datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z")
		assert cert["subject"] == cert["issuer"] and end.year >= 2035, cert["subject"]
	names = str([cert["subject"] for cert in found])
	assert all(name in names for name in ("ISRG Root X1", "ISRG Root X2", "DigiCert Global Root G2", "USERTrust RSA"))


SCRIPT = """
fail() { echo "ERROR: $*"; exit 1; }
LOG=%(tmp)s/log; LOG_LINES=100; QUIET=0; INSECURE=0; DOWNLOADER=""; NO_ANSWER=""; PYFETCH=%(fetch)s; URL=$1
. %(common)s
check_downloader
fetch "$1" %(tmp)s/out 1000000
echo "$DOWNLOADER"
"""


def script(tmp_path, url, programs, with_fetch=True):
	"""The download functions of the script on an image with only these programs. -> what it said."""
	bin_dir = tmp_path / "bin"
	bin_dir.mkdir()
	for name in ("sh", "head", "sed", "grep", "date", "wc", "tr", "cat", "rm", "tail", "mv", "awk", "dd", "dirname", "env"):
		os.symlink(subprocess.run(["which", name], capture_output=True, text=True, check=True).stdout.strip(), bin_dir / name)
	for name, text in programs.items():
		(bin_dir / name).unlink(missing_ok=True)
		(bin_dir / name).write_text(text)
		(bin_dir / name).chmod(0o755)
	path = tmp_path / "script.sh"
	path.write_text(SCRIPT % {"tmp": tmp_path, "common": COMMON, "fetch": tmp_path / "lite/fetch.py" if with_fetch else ""})
	return subprocess.run([str(bin_dir / "sh"), str(path), url], env={"PATH": str(bin_dir)}, capture_output=True, text=True, timeout=60).stdout


BUSYBOX = "#!/bin/sh\necho 'BusyBox v1.23.2 multi-call binary.'\nexit 1\n"
OLD_CURL = "#!/bin/sh\nexit 60\n"


@pytest.fixture
def lite(tmp_path, certificates):
	"""fetch.py with the certificate of the test server as its root, and the Python that runs it."""
	(tmp_path / "lite").mkdir()
	(tmp_path / "lite/fetch.py").write_bytes((LITE / "fetch.py").read_bytes())
	(tmp_path / "lite/roots.pem").write_bytes(certificates["localhost"][0].read_bytes())
	return "#!/bin/sh\nexec %s \"$@\"\n" % sys.executable


@pytest.mark.parametrize("other", ({"wget": BUSYBOX}, {}, {"curl": OLD_CURL}))
def test_the_script_downloads_with_python(tmp_path, serve, lite, other):
	"""Only BusyBox wget, nothing at all, and a curl whose certificates are too old."""
	said = script(tmp_path, serve() + "/list.xml", dict(other, python=lite))
	assert "ERROR" not in said and said.endswith("python\n"), said
	assert (tmp_path / "out").read_bytes() == BODY


def test_the_script_never_takes_a_server_it_can_not_check(tmp_path, serve, lite):
	said = script(tmp_path, serve("other.example") + "/list.xml", {"wget": BUSYBOX, "python": lite})
	assert "ERROR: the certificate of the server is not right" in said and not (tmp_path / "out").exists()


@pytest.mark.parametrize("tool", ("python", "curl"))
def test_a_box_that_starts_in_1970_hears_that_it_is_the_clock(tmp_path, serve, lite, tool):
	"""Before anything is downloaded: else the message was that index.json could not be read."""
	said = script(tmp_path, serve() + "/list.xml", {"date": "#!/bin/sh\ncase $1 in +%Y) echo 1970 ;; *) echo 1970-01-01 ;; esac\n", tool: lite})
	assert "ERROR: the clock of this receiver is wrong (1970-01-01)" in said and not (tmp_path / "out").exists()


def test_without_fetch_or_a_python_that_can_check_nothing_changes(tmp_path, serve, lite):
	old = "#!/bin/sh\nexit 1\n"
	said = script(tmp_path, serve() + "/list.xml", {"wget": BUSYBOX, "python": old})
	assert "this image has only BusyBox wget" in said, said


def test_the_script_alone_says_the_same_as_before(tmp_path, serve, lite):
	said = script(tmp_path, serve() + "/list.xml", {"wget": BUSYBOX, "python": lite}, with_fetch=False)
	assert "this image has only BusyBox wget" in said, said


def test_the_package_has_them():
	import tarfile
	import io
	from test_lite_build import ar_members, build_ipk
	import tempfile
	with tempfile.TemporaryDirectory() as folder:
		data = ar_members(Path(build_ipk.build(folder)).read_bytes())["data.tar.gz"]
	with tarfile.open(fileobj=io.BytesIO(data)) as files:
		names = {os.path.basename(n) for n in files.getnames()}
	assert {"fetch.py", "roots.pem", "channel-lists-update.sh"} <= names
