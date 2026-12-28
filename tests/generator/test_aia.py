"""A server that sends only its own certificate (no intermediate): the missing intermediate is fetched from the
"CA Issuers" URL in the Authority Information Access of the certificate, as a browser does (dvbgen/aia.py), and the
connection is made again with the certificate check on: the chain must end in a trusted root and the host name is
checked. Everything here runs locally: a test root CA, a test intermediate, server certificates with an AIA URL to a
local HTTP server, and as trust store only the test root (not the system store)."""
import http.server
import importlib.util
import shutil
import ssl
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from dvbgen import aia, download

ROOT = Path(__file__).resolve().parents[2]
PAGE = b"<html><body><p>Astra 1KR at 19.2E</p></body></html>"

pytestmark = pytest.mark.skipif(shutil.which("openssl") is None, reason="needs the openssl command")


def script(name):
	spec = importlib.util.spec_from_file_location(name.replace("-", "_").replace(".py", ""), ROOT / "scripts" / name)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def openssl(*args, cwd):
	subprocess.run(["openssl", *args], cwd=cwd, check=True, capture_output=True)


def write(path, text):
	path.write_text(text)
	return path.name


def make_ca(d, name, subject, issuer=None):
	"""A CA certificate: self-signed (a root) without issuer, else signed by the CA issuer (an intermediate)."""
	ext = write(d / f"{name}.ext", "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n"
		"subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n")
	openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", f"{name}.key",
		"-out", f"{name}.csr", "-subj", f"/CN={subject}", cwd=d)
	signer = ["-signkey", f"{name}.key"] if issuer is None else ["-CA", f"{issuer}.pem", "-CAkey", f"{issuer}.key"]
	openssl("x509", "-req", "-in", f"{name}.csr", *signer, "-set_serial", str(abs(hash(name)) % 10 ** 9 + 1), "-days", "2",
		"-extfile", ext, "-out", f"{name}.pem", cwd=d)


def make_leaf(d, name, issuer, dns="localhost", aia_url=None):
	lines = ["basicConstraints=CA:FALSE", "keyUsage=critical,digitalSignature", "extendedKeyUsage=serverAuth",
		f"subjectAltName=DNS:{dns}", "subjectKeyIdentifier=hash", "authorityKeyIdentifier=keyid"]
	if aia_url:
		lines.append(f"authorityInfoAccess=caIssuers;URI:{aia_url}")
	ext = write(d / f"{name}.ext", "\n".join(lines) + "\n")
	openssl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", f"{name}.key",
		"-out", f"{name}.csr", "-subj", f"/CN={dns}", cwd=d)
	openssl("x509", "-req", "-in", f"{name}.csr", "-CA", f"{issuer}.pem", "-CAkey", f"{issuer}.key", "-set_serial",
		str(abs(hash(name)) % 10 ** 9 + 1), "-days", "2", "-extfile", ext, "-out", f"{name}.pem", cwd=d)


def der(path):
	return ssl.PEM_cert_to_DER_cert(path.read_text())


def serve(server):
	threading.Thread(target=server.serve_forever, daemon=True).start()
	return server


class Files(http.server.BaseHTTPRequestHandler):
	files = {}
	requests = []

	def do_GET(self):  # noqa: N802
		self.requests.append(self.path)
		body = self.files.get(self.path)
		self.send_response(200 if body is not None else 404)
		self.send_header("Content-Length", str(len(body or b"")))
		self.end_headers()
		self.wfile.write(body or b"")

	def log_message(self, *args):
		pass


class Page(Files):
	files = {"/fleet": PAGE}
	requests = []


def tls_server(d, leaf):
	"""A local https server that sends only the certificate leaf (no intermediate)."""
	ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
	ctx.minimum_version = ssl.TLSVersion.TLSv1_2
	ctx.load_cert_chain(str(d / f"{leaf}.pem"), str(d / f"{leaf}.key"))
	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
	server.socket = ctx.wrap_socket(server.socket, server_side=True)
	return serve(server)


@pytest.fixture(scope="module")
def pki(tmp_path_factory):
	d = tmp_path_factory.mktemp("pki")
	files = serve(http.server.ThreadingHTTPServer(("127.0.0.1", 0), Files))
	base = f"http://127.0.0.1:{files.server_address[1]}"
	make_ca(d, "root", "Test Root")
	make_ca(d, "int", "Test Intermediate", "root")
	make_ca(d, "other-root", "Other Root")
	make_ca(d, "other-int", "Test Intermediate", "other-root")  # the same name, another CA
	make_ca(d, "untrusted-root", "Untrusted Root")
	make_ca(d, "untrusted-int", "Untrusted Intermediate", "untrusted-root")
	make_ca(d, "evil", "Evil CA")  # self-signed, offered as "intermediate"
	make_leaf(d, "good", "int", aia_url=f"{base}/int.der")
	make_leaf(d, "pem", "int", aia_url=f"{base}/int.pem")
	make_leaf(d, "other", "int", aia_url=f"{base}/other.der")
	make_leaf(d, "untrusted", "untrusted-int", aia_url=f"{base}/untrusted.der")
	make_leaf(d, "evil-leaf", "evil", aia_url=f"{base}/evil.der")
	make_leaf(d, "wrong-name", "int", dns="elsewhere.example", aia_url=f"{base}/int.der")
	make_leaf(d, "no-aia", "int")
	make_leaf(d, "ldap", "int", aia_url="ldap://127.0.0.1/cn=Test%20Intermediate")
	Files.files = {"/int.der": der(d / "int.pem"), "/int.pem": (d / "int.pem").read_bytes(),
		"/other.der": der(d / "other-int.pem"), "/untrusted.der": der(d / "untrusted-int.pem"),
		"/evil.der": der(d / "evil.pem"), "/big.der": b"\x30" * (aia.MAX_CERT + 10), "/junk.der": b"not a certificate"}
	servers = {name: tls_server(d, name) for name in ("good", "pem", "other", "untrusted", "evil-leaf", "wrong-name",
		"no-aia", "ldap")}
	urls = {name: f"https://localhost:{s.server_address[1]}/fleet" for name, s in servers.items()}
	yield {"dir": d, "root": str(d / "root.pem"), "urls": urls, "base": base}
	for s in [files, *servers.values()]:
		s.shutdown()


@pytest.fixture(autouse=True)
def fresh():
	aia.CACHE.clear()
	aia.HOSTS.clear()
	Files.requests.clear()
	yield


def trusted(pki, partial_chain=False):
	"""Only the test root as trust store. partial_chain=True: with VERIFY_X509_PARTIAL_CHAIN set, as Python 3.13 sets
	it by default; dvbgen/aia.py must clear it, so a fetched intermediate never becomes a trust anchor."""
	def make():
		ctx = ssl.create_default_context(cafile=pki["root"])
		if partial_chain and hasattr(ssl, "VERIFY_X509_PARTIAL_CHAIN"):
			ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
		return ctx
	return make


def test_without_the_intermediate_the_chain_is_incomplete(pki):
	with pytest.raises(urllib.error.URLError) as e:
		urllib.request.urlopen(pki["urls"]["good"], timeout=5, context=trusted(pki)())
	assert aia.chain_incomplete(e.value)
	assert not aia.chain_incomplete(urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed")))
	assert not aia.chain_incomplete(urllib.error.URLError(TimeoutError("timed out")))
	assert aia.chain_incomplete(e.value.reason)  # the ssl error itself, as check_operators.py passes it


def test_ca_issuers_read_from_the_certificate(pki):
	d = pki["dir"]
	assert aia.ca_issuers(der(d / "good.pem")) == [f"{pki['base']}/int.der"]
	assert aia.ca_issuers(der(d / "no-aia.pem")) == []
	assert aia.ca_issuers(der(d / "root.pem")) == []
	with pytest.raises(ValueError):
		aia.ca_issuers(b"\x30\x05\x01\x02")


def test_issuer_fetch_has_limits(pki):
	base = pki["base"]
	d = pki["dir"]
	assert aia.get_issuer(f"{base}/int.der", timeout=5) == der(d / "int.pem")
	assert aia.get_issuer(f"{base}/int.pem", timeout=5) == der(d / "int.pem")  # PEM too
	for url in ("ldap://127.0.0.1/cn=x", "file:///etc/passwd", "ftp://127.0.0.1/int.der"):
		with pytest.raises(ValueError, match="http"):
			aia.get_issuer(url, timeout=5)
	with pytest.raises(ValueError, match="bytes"):
		aia.get_issuer(f"{base}/big.der", timeout=5)
	with pytest.raises(ValueError, match="certificate"):
		aia.get_issuer(f"{base}/junk.der", timeout=5)


def test_fleet_page_with_the_intermediate_from_aia(pki, capsys):
	co = script("satellites/check_operators.py")
	result = co.fetch(pki["urls"]["good"], timeout=5, cafile=pki["root"])
	assert result["access"] == "ok" and result["status"] == "ok", result["detail"]
	assert "Astra 1KR" in result["text"]
	assert "intermediate fetched via AIA" in result["detail"]
	assert "localhost" in aia.HOSTS
	assert "intermediate fetched via AIA: localhost" in capsys.readouterr().err
	# Once per run: a second page of the same CA does not fetch the intermediate again.
	assert co.fetch(pki["urls"]["good"], timeout=5, cafile=pki["root"])["access"] == "ok"
	assert Files.requests == ["/int.der"]
	assert co.fetch(pki["urls"]["pem"], timeout=5, cafile=pki["root"])["access"] == "ok"


@pytest.mark.parametrize("name", ["other", "untrusted", "evil-leaf", "wrong-name", "no-aia", "ldap"])
def test_fleet_page_refused_when_aia_does_not_lead_to_a_trusted_root(pki, name):
	"""Another CA's certificate, a chain to a root that is not trusted, a self-signed "intermediate", a wrong host
	name, no AIA URL, or an AIA URL that is not http(s): refused as before, the page is not used."""
	co = script("satellites/check_operators.py")
	result = co.fetch(pki["urls"][name], timeout=5, cafile=pki["root"])
	assert result["access"] == "bad-certificate" and result["status"] == "WARNING"
	assert result["text"] is None and "page not used" in result["detail"]
	assert "localhost" not in aia.HOSTS or name == "wrong-name"


def test_self_signed_certificate_from_aia_is_never_trusted(pki):
	with pytest.raises(ValueError, match="self-signed"):
		aia.intermediates("localhost", int(pki["urls"]["evil-leaf"].split(":")[2].split("/")[0]), timeout=5)


def test_download_uses_the_intermediate_from_aia(pki):
	request = urllib.request.Request(pki["urls"]["good"])
	with download.open_https(request, timeout=5, make_context=trusted(pki, partial_chain=True)) as response:
		assert response.read() == PAGE
	assert "localhost" in aia.HOSTS


@pytest.mark.parametrize("name", ["other", "untrusted", "evil-leaf", "wrong-name", "no-aia"])
def test_download_refuses_when_aia_does_not_lead_to_a_trusted_root(pki, name):
	"""Also with VERIFY_X509_PARTIAL_CHAIN set in the base context (the default of Python 3.13): an intermediate whose
	root is not trusted is not accepted."""
	request = urllib.request.Request(pki["urls"][name])
	with pytest.raises(urllib.error.URLError) as e:
		download.open_https(request, timeout=5, make_context=trusted(pki, partial_chain=True))
	assert isinstance(e.value.reason, ssl.SSLCertVerificationError)


def test_intermediate_never_a_trust_anchor(pki):
	ctx = aia.with_intermediates(trusted(pki, partial_chain=True)(), [der(pki["dir"] / "int.pem")])
	assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
	assert not ctx.verify_flags & getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
	with pytest.raises(ValueError, match="self-signed"):
		aia.with_intermediates(trusted(pki)(), [der(pki["dir"] / "evil.pem")])


def test_the_connection_without_the_check_is_not_older_than_tls_1_2(pki, monkeypatch):
	"""Python 3.9 would also take TLS 1.0 and 1.1."""
	seen, real = [], ssl.SSLContext.wrap_socket
	monkeypatch.setattr(ssl.SSLContext, "wrap_socket", lambda self, sock, *a, **kw: (
		kw.get("server_side") or seen.append(self.minimum_version), real(self, sock, *a, **kw))[1])
	host, port = aia.split_host(pki["urls"]["good"].split("/")[2])
	assert aia.leaf_certificate(host, port) == der(pki["dir"] / "good.pem")
	assert seen == [ssl.TLSVersion.TLSv1_2]
