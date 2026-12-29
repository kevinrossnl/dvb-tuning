#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Downloads one file with the Python of the image, and checks the certificate of the server. For images without curl or
GNU wget, and for images whose own certificates are too old to know GitHub. channel-lists-update.sh runs it when it lies next to it.

	fetch.py URL FILE LIMIT [SECONDS]	URL into FILE, at most LIMIT bytes
	fetch.py --check			can this Python check a certificate? (Python 2.7.9 or newer)

It trusts the certificates of the image and those in roots.pem. There is no way to switch the check off.
Exit code 0: done. 22: an answer of the server that is no file (its status on stdout). 28: no answer in time. 60: the certificate
is not right. 61: the clock of the receiver is wrong, so no certificate can be right. 63: more than LIMIT bytes. 7: anything else.
"""
from __future__ import absolute_import, division, print_function

import os
import socket
import ssl
import sys
import time

try:
	from urllib.error import HTTPError
	from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, build_opener
except ImportError:  # Python 2
	from urllib2 import HTTPError, HTTPRedirectHandler, HTTPSHandler, ProxyHandler, build_opener

ROOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roots.pem")
IMAGE_ROOTS = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/cert.pem")
MADE = 1796083200  # 2026-12-01: a clock from before this file was made is wrong
HTTP, TIMEOUT, CERTIFICATE, CLOCK, TOO_LARGE, OTHER = 22, 28, 60, 61, 63, 7


class StayHttps(HTTPRedirectHandler):
	"""Never follows a redirect from https to an address without it."""

	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if req.get_full_url().lower().startswith("https://") and not newurl.lower().startswith("https://"):
			raise ValueError("a redirect to an address without https")
		return HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def context(roots=ROOTS, image_roots=IMAGE_ROOTS):
	"""The check of the server: its certificate and its name."""
	c = ssl.create_default_context(cafile=roots)
	for path in image_roots:
		try:
			c.load_verify_locations(cafile=path)
			break
		except (IOError, OSError, ValueError):  # not there, or not to be read: ours are enough
			continue
	return c


def reason_of(error):
	"""The exception behind an URLError."""
	reason = getattr(error, "reason", None)
	return reason if isinstance(reason, Exception) else error


def code_of(error, now=None):
	error = reason_of(error)
	text = str(error).lower()
	if "certificate" in text or isinstance(error, getattr(ssl, "CertificateError", ())):
		return CLOCK if (time.time() if now is None else now) < MADE else CERTIFICATE
	if isinstance(error, socket.timeout) or "timed out" in text:
		return TIMEOUT
	return OTHER


def fetch(url, path, limit, seconds=120, **kw):
	"""-> the exit code."""
	if not url.lower().startswith(("https://", "http://")):  # http: only an address the user chose himself (URL=, -u)
		return OTHER
	try:
		opener = build_opener(ProxyHandler(), HTTPSHandler(context=context(**kw)), StayHttps())
		opener.addheaders = [("User-Agent", "channel-lists-update")]
		end, size = time.time() + seconds, 0
		answer = opener.open(url, timeout=min(seconds, 60))
		try:
			with open(path, "wb") as out:
				while True:
					block = answer.read(65536)
					if not block:
						break
					size += len(block)
					if size > limit:
						return TOO_LARGE
					if time.time() > end:
						return TIMEOUT
					out.write(block)
			length = answer.info().get("Content-Length")
		finally:
			answer.close()
		return OTHER if length and length.isdigit() and int(length) != size else 0
	except HTTPError as e:
		sys.stdout.write("%d\n" % e.code)
		return HTTP
	except Exception as e:  # every failure is an exit code: the script explains it
		return code_of(e)


def main(argv):
	if argv == ["--check"]:
		return 0 if hasattr(ssl, "create_default_context") and os.path.isfile(ROOTS) else 1
	if len(argv) not in (3, 4):
		return 2
	return fetch(argv[0], argv[1], int(argv[2]), *[int(s) for s in argv[3:]])


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
