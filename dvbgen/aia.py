"""The intermediate certificate a server does not send, fetched as a browser does (Authority Information Access).

Some servers send only their own certificate, not the intermediate between it and the root ("unable to get local
issuer certificate" / "unable to verify the first certificate"). Browsers then fetch the intermediate from the
"CA Issuers" URL in the certificate; Python does not, and rightly refuses. Here, only after such an error:

1. the certificate of the server is read once more, without the check, only to read its AIA URL (nothing else of
   that connection is used: no request is sent over it);
2. the intermediate is fetched from that URL: http or https only, at most MAX_CERT bytes, a short time limit; DER or
   PEM; a self-signed certificate is refused (it would become a trusted root); at most MAX_HOPS steps up;
3. the caller connects again with a context that has the intermediate as an extra certificate for building the
   chain, with the certificate and host name check on and VERIFY_X509_PARTIAL_CHAIN off (Python 3.13 sets it by
   default), so OpenSSL only accepts a chain that ends in a root of the trust store. If it does not, the connection is
   refused as before.

The check is never turned off. No certificate is written to disk: the intermediates are kept in memory for one run
(CACHE, per URL). Every host that needed this (and then passed the check) is logged once ("intermediate fetched via
AIA: <host>") and kept in HOSTS. Standard library only."""
import http.client
import socket
import ssl
import sys
import urllib.error
import urllib.request

MAX_CERT = 64 * 1024  # bytes of one certificate from an AIA URL
MAX_HOPS = 3  # intermediates followed up from the server certificate
TIMEOUT = 10  # seconds, connection and fetch
INCOMPLETE = (20, 21)  # X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT_LOCALLY, X509_V_ERR_UNABLE_TO_VERIFY_LEAF_SIGNATURE
INCOMPLETE_TEXT = ("unable to get local issuer certificate", "unable to verify the first certificate")
OID_AIA = bytes.fromhex("2b06010505070101")  # 1.3.6.1.5.5.7.1.1
OID_CA_ISSUERS = bytes.fromhex("2b06010505073002")  # 1.3.6.1.5.5.7.48.2

CACHE = {}  # AIA URL -> DER of the certificate, for this run only
HOSTS = set()  # hosts whose intermediate came from AIA in this run


def chain_incomplete(error):
	"""True for a certificate error that only says the chain is incomplete (no other certificate problem)."""
	reason = error if isinstance(error, ssl.SSLError) else getattr(error, "reason", error)  # ssl errors have a reason too
	if not isinstance(reason, ssl.SSLCertVerificationError):
		return False
	if getattr(reason, "verify_code", None) in INCOMPLETE:
		return True
	return any(t in str(getattr(reason, "verify_message", None) or reason) for t in INCOMPLETE_TEXT)


# --- DER, only what is needed to read a certificate's names and AIA --------------------------------------------

def _tlv(data, i, end):
	"""(tag, start of the content, end of the content) of the DER element at i."""
	if i + 2 > end:
		raise ValueError("certificate: truncated")
	tag, n = data[i], data[i + 1]
	i += 2
	if tag & 0x1F == 0x1F:
		raise ValueError("certificate: unexpected tag")
	if n & 0x80:
		k = n & 0x7F
		if not 1 <= k <= 4 or i + k > end:
			raise ValueError("certificate: bad length")
		n = int.from_bytes(data[i:i + k], "big")
		i += k
	if i + n > end:
		raise ValueError("certificate: truncated")
	return tag, i, i + n


def _items(data, start, end):
	i = start
	while i < end:
		tag, s, e = _tlv(data, i, end)
		yield tag, s, e
		i = e


def _tbs(der):
	"""The elements of the tbsCertificate: [(tag, start, end)], without the version."""
	if not isinstance(der, (bytes, bytearray)):
		raise ValueError("certificate: not DER")
	tag, s, e = _tlv(der, 0, len(der))
	if tag != 0x30 or e != len(der):
		raise ValueError("certificate: not DER")
	tag, s, e = next(_items(der, s, e), (None, 0, 0))
	if tag != 0x30:
		raise ValueError("certificate: not DER")
	items = [t for t in _items(der, s, e) if t[0] != 0xA0]
	if len(items) < 6:
		raise ValueError("certificate: not DER")
	return items


def names(der):
	"""(issuer, subject) of a certificate, as DER bytes."""
	items = _tbs(der)
	return bytes(der[items[2][1]:items[2][2]]), bytes(der[items[4][1]:items[4][2]])


def self_signed(der):
	issuer, subject = names(der)
	return issuer == subject


def ca_issuers(der):
	"""The "CA Issuers" URLs in the Authority Information Access of a certificate (DER)."""
	urls = []
	for tag, s, e in _tbs(der):
		if tag != 0xA3:
			continue
		for _, es, ee in _items(der, *_tlv(der, s, e)[1:]):  # Extensions: SEQUENCE OF Extension
			parts = list(_items(der, es, ee))
			if not parts or parts[0][0] != 0x06 or der[parts[0][1]:parts[0][2]] != OID_AIA or parts[-1][0] != 0x04:
				continue
			_, vs, ve = parts[-1]
			_, ss, se = _tlv(der, vs, ve)  # AuthorityInfoAccessSyntax: SEQUENCE OF AccessDescription
			for _, ds, de in _items(der, ss, se):
				method, location = list(_items(der, ds, de))[:2]
				if der[method[1]:method[2]] == OID_CA_ISSUERS and location[0] == 0x86:  # uniformResourceIdentifier
					urls.append(der[location[1]:location[2]].decode("ascii", "replace"))
	return urls


# --- fetching ---------------------------------------------------------------------------------------------------

class _HttpOnlyRedirects(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		_check_url(newurl)
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def _check_url(url):
	if not isinstance(url, str) or not url.lower().startswith(("http://", "https://")):
		raise ValueError(f"AIA: only http and https are fetched, not {str(url)[:80]}")


def get_issuer(url, timeout=TIMEOUT, limit=MAX_CERT):
	"""DER of the certificate at an AIA URL (DER or PEM): http/https only, at most limit bytes. ValueError otherwise."""
	_check_url(url)
	opener = urllib.request.build_opener(_HttpOnlyRedirects)
	request = urllib.request.Request(url, headers={"User-Agent": "dvb-tuning (https://github.com/kevinrossnl/dvb-tuning)"})
	with opener.open(request, timeout=timeout) as response:
		data = response.read(limit + 1)
	if len(data) > limit:
		raise ValueError(f"AIA: {url} has more than {limit} bytes")
	if data.lstrip().startswith(b"-----BEGIN CERTIFICATE-----"):
		try:
			data = ssl.PEM_cert_to_DER_cert(data.decode("ascii"))
		except (ValueError, UnicodeDecodeError):
			raise ValueError(f"AIA: {url} is not a certificate") from None
	try:
		names(data)
	except ValueError:
		raise ValueError(f"AIA: {url} is not a certificate (DER or PEM)") from None
	return data


def leaf_certificate(host, port=443, timeout=TIMEOUT):
	"""DER of the certificate the server sends. Read without the check, only to find its AIA URL: nothing is sent
	over this connection and nothing else of it is used."""
	ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # NOSONAR - only to read the AIA URL of the certificate, see above
	ctx.minimum_version = ssl.TLSVersion.TLSv1_2  # the default from Python 3.10 on
	ctx.check_hostname = False
	ctx.verify_mode = ssl.CERT_NONE  # NOSONAR - only to read the AIA URL of the certificate; the page itself is fetched again with the full check
	with socket.create_connection((host, port), timeout=timeout) as raw:
		with ctx.wrap_socket(raw, server_hostname=host) as tls:
			return tls.getpeercert(binary_form=True)


def intermediates(host, port=443, timeout=TIMEOUT):
	"""The intermediates above the certificate of host, from AIA (DER, nearest first). ValueError when the
	certificate has no AIA URL, the URL is not http(s), or a fetched certificate is no certificate or self-signed;
	OSError / urllib errors for network problems."""
	cert = leaf_certificate(host, port, timeout)
	found = []
	for _ in range(MAX_HOPS):
		urls = [u for u in ca_issuers(cert) if u.lower().startswith(("http://", "https://"))]
		if not urls:
			if not found:
				raise ValueError("AIA: the certificate has no http(s) CA Issuers URL" if not ca_issuers(cert)
					else "AIA: only http and https are fetched, not " + ca_issuers(cert)[0][:80])
			break
		url = urls[0]
		if url not in CACHE:
			CACHE[url] = get_issuer(url, timeout)
		cert = CACHE[url]
		if self_signed(cert):
			if not found:
				raise ValueError(f"AIA: {url} gives a self-signed certificate, never trusted from AIA")
			break  # a root: it must already be in the trust store
		found.append(cert)
		if not ca_issuers(cert):
			break
	return found


def note(host):
	"""After a connection that only worked with an intermediate from AIA: logged once per host and kept in HOSTS."""
	if host not in HOSTS:
		HOSTS.add(host)
		print(f"intermediate fetched via AIA: {host}", file=sys.stderr)


def with_intermediates(ctx, ders):
	"""ctx with the intermediates as extra certificates to build the chain from. VERIFY_X509_PARTIAL_CHAIN is cleared,
	so OpenSSL still needs a root of the trust store: an intermediate is never a trust anchor. The check stays on."""
	for der in ders:
		if self_signed(der):
			raise ValueError("AIA: a self-signed certificate is never trusted from AIA")
	ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
	ctx.verify_mode = ssl.CERT_REQUIRED
	ctx.check_hostname = True
	for der in ders:
		ctx.load_verify_locations(cadata=der)
	return ctx


def split_host(netloc, default_port=443):
	host, _, port = netloc.rpartition(":") if netloc.count(":") == 1 else (netloc, "", "")
	return (host, int(port)) if port.isdigit() else (netloc, default_port)


def retry_context(error, netloc, make_context, timeout=TIMEOUT):
	"""For an error about an incomplete chain: a new context (from make_context) with the intermediates of netloc
	from AIA. None for any other error. ValueError / OSError when AIA does not give them."""
	if not chain_incomplete(error):
		return None
	host, port = split_host(netloc)
	return with_intermediates(make_context(), intermediates(host, port, min(timeout or TIMEOUT, TIMEOUT)))


class HTTPSHandler(urllib.request.HTTPSHandler):
	"""urllib's HTTPSHandler that, after an incomplete chain, connects once more with the intermediate from AIA (per
	host, also after a redirect). When AIA does not help, the original error is raised."""

	def __init__(self, make_context=ssl.create_default_context):
		self.make_context = make_context
		super().__init__(context=make_context())

	def https_open(self, req):
		try:
			return super().https_open(req)
		except urllib.error.URLError as error:
			try:
				ctx = retry_context(error, req.host, self.make_context, req.timeout)
			except (ValueError, OSError):
				ctx = None
			if ctx is None:
				raise error from None
			response = self.do_open(http.client.HTTPSConnection, req, context=ctx)
			note(split_host(req.host)[0])
			return response
