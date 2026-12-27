"""Limits for everything the generator and its scripts download or unpack: https only, also after a redirect;
a size limit on what is read (read(limit + 1), as scripts/satellites/fetch_settings.py always did), also after gzip and for a
member of a zip; a time limit per request; and no XML with a DOCTYPE or ENTITY declaration before ElementTree reads it
(entity expansion is only limited by recent versions of expat). A missing intermediate certificate is fetched from
the AIA URL of the server certificate (dvbgen/aia.py), with the certificate check on. Standard library only.

A too large answer raises TooLarge, an incomplete one Truncated, a URL or redirect that is not https NotHttps (all ValueError); HTTP errors stay
urllib.error.HTTPError, so the callers keep telling a refusal (403) from other problems."""
import re
import ssl
import urllib.error
import urllib.request
import zlib

from dvbgen import aia

TIMEOUT = 60  # seconds per request (connect and each read)


class TooLarge(ValueError):
	pass


class NotHttps(ValueError):
	pass


class Truncated(ValueError, OSError):
	"""The connection closed, or the gzip stream ended, before the end of the file."""


def check_https(url):
	if not isinstance(url, str) or not url.startswith("https://"):
		raise NotHttps(f"only https is fetched, not {str(url).split('?')[0][:80]}")


class HttpsRedirects(urllib.request.HTTPRedirectHandler):
	"""Follows a redirect only to another https URL."""

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		check_https(newurl)
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_https(request, timeout=TIMEOUT, make_context=ssl.create_default_context):
	"""Opens an https request; a server that does not send its intermediate certificate gets it from AIA
	(dvbgen/aia.py: the certificate and host name are still checked, the chain must end in a trusted root).
	make_context: the TLS context (the system trust store; for tests)."""
	return urllib.request.build_opener(HttpsRedirects, aia.HTTPSHandler(make_context)).open(request, timeout=timeout)


def get(url, limit, headers=None, timeout=TIMEOUT, open_url=None, body=None):
	"""The body of an https URL, at most limit bytes (TooLarge when there is more); anything but HTTP 200 raises
	urllib.error.HTTPError. open_url(request, timeout): for tests. body: bytes to send (POST); a redirect
	never takes them along (urllib)."""
	check_https(url)
	request = urllib.request.Request(url, data=body, headers=headers or {})
	with (open_url or open_https)(request, timeout=timeout) as response:
		status = getattr(response, "status", 200)
		if status != 200:
			raise urllib.error.HTTPError(url, status, "not 200", response.headers, None)
		data = response.read(limit + 1)
		length = response.headers.get("Content-Length") if not response.headers.get("Content-Encoding") else None
	if len(data) > limit:
		raise TooLarge(f"{url.split('?')[0]}: more than {limit} bytes")
	# read(n) gives what there is when the connection closes too early, without an error
	if length and str(length).isdigit() and len(data) < int(length):
		raise Truncated(f"{url.split('?')[0]}: {len(data)} of {length} bytes")
	return data


def gunzip(data, limit):
	"""gzip.decompress with a limit on the unpacked size (TooLarge), so a small gzip bomb can not fill the memory."""
	d = zlib.decompressobj(16 + zlib.MAX_WBITS)
	try:
		out = d.decompress(data, limit + 1)
	except zlib.error as e:
		raise ValueError(f"not a valid gzip stream: {e}") from None
	if len(out) > limit or d.unconsumed_tail:
		raise TooLarge(f"more than {limit} bytes when unpacked")
	if not d.eof:
		raise Truncated("the gzip stream stops before its end")
	return out


def zip_member(z, name, limit):
	"""z.read(name) with a limit on the unpacked size: the size the zip states and the bytes really read."""
	info = z.getinfo(name)
	if info.file_size > limit:
		raise TooLarge(f"{name}: {info.file_size} bytes when unpacked, more than {limit}")
	with z.open(info) as f:
		data = f.read(limit + 1)
	if len(data) > limit:
		raise TooLarge(f"{name}: more than {limit} bytes when unpacked")
	return data


DECLARATION = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.I)


def refuse_doctype(data):
	"""ValueError when XML (bytes or text) has a DOCTYPE or ENTITY declaration: none of the files the generator reads
	needs one, and it is how entity expansion attacks start."""
	if isinstance(data, str):
		data = data.encode("utf-8", "surrogatepass")
	# The search below sees ASCII bytes only; a DOCTYPE in UTF-16 or UTF-32 would pass it. None of the files the
	# generator reads is in such an encoding: a byte order mark of one, or a NUL byte, is refused.
	if data[:2] in (b"\xff\xfe", b"\xfe\xff") or data[:4] in (b"\x00\x00\xfe\xff",) or b"\x00" in data:
		raise ValueError("XML in UTF-16 or UTF-32 (or with NUL bytes) is not accepted")
	m = DECLARATION.search(data)
	if m:
		raise ValueError(f"XML with a {m.group(1).decode().upper()} declaration is not accepted")
