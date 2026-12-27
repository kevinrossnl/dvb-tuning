#!/usr/bin/env python3
"""Check the fleet pages in curated/satellites/operators.json: can they be fetched, and which satellite names do they show? Nothing
is changed.

Usage: satellites/check_operators.py [curated/satellites/operators.json] [--timeout SECONDS] [--json FILE] [--rendered FILE]

One GET per page (no cookies, nothing sent but the request; redirects followed). Per operator one line:

- ok: the page answered.
- blocked (Cloudflare) or blocked (<WAF>): a bot protection answered (HTTP 403/503/429 with server: cloudflare,
  cf-mitigated: challenge, or the headers of another web application firewall). Not a FAIL and never worked around (no
  other User-Agent, no browser): such pages are checked by the maintainers by hand.
- WARNING: the certificate is not trusted (unknown issuer, expired, wrong name): the page is not used (nothing read
  over a connection whose certificate could not be checked), "page not used", checked by the maintainers by hand. A
  server that only leaves out its intermediate certificate is no such case: the intermediate is fetched from the
  "CA Issuers" URL (Authority Information Access) of its certificate, as a browser does (dvbgen/aia.py), and the page
  is fetched again with the full check; the line says "intermediate fetched via AIA" (ok), and when that chain does
  not end in a trusted root either, the page is not used as before. Or
  the server only speaks old TLS (handshake failure with the modern settings): the page is then fetched once more with
  an explicit read-only fallback, only for this GET of the fleet page, with a TLS context that allows old versions and
  ciphers (minimum TLS 1.0, SECLEVEL=0) but still checks the certificate. The line says so ("fetched with legacy TLS").
- FAIL: no answer (timeout, DNS, refused) or an HTTP error that is no bot protection. Exit code 1. A timeout of a page
  whose fleet_access is "timeout" (known to time out for automated requests) is a WARNING instead, "checked by the
  maintainers by hand".

- robots: the robots.txt of the site does not allow automated requests (fleet_access "robots", for example a site
  that only allows a list of named search engines). The page is not fetched: a WARNING, "checked by the maintainers by
  hand" (docs/maintainers/operators-fleet-pages.md). Never a FAIL.

- script: a page built by scripts (fleet_access "script": its HTML holds no satellite names). Its text comes from
  --rendered, the JSON of scripts/satellites/fetch_script_pages.py (the visible text of a headless browser in the operators
  workflow): "built by scripts, read with a headless browser". Not read there (robots.txt does not allow it, an error)
  is a WARNING, never a FAIL; blocked by a bot protection in the action: "blocked in the action", access cloudflare or
  waf, a change (set fleet_access to it; never worked around). Without --rendered the page is only fetched as usual.

- sec: the fleet comes from the reports of the operator at the SEC (fleet_access "sec": fleet_url is its EDGAR filing
  list). Not fetched here: scripts/satellites/sec_fleets.py reads the newest report into inputs/fleets/ (ok, "SEC filing, read
  in the action"; the fleet list takes the place of the page in scripts/satellites/operators_update.py).

The access found is compared with "fleet_access" of the operator in curated/satellites/operators.json (ok, cloudflare, waf,
legacy-tls, bad-certificate, timeout, script, robots, sec; default ok), the known situation: only a difference counts as a change (the weekly pull
request shows it). The text of every fetched page is compared with the satellite names of that operator (the name
normalisation of scripts/satellites/operators_update.py): listed names not on the page, and names on the page that start with an
object_prefix of the operator but are not listed. Information only, never applied. --json writes all of it for
scripts/satellites/operators_update.py, with the date and the text of every page read (ASCII, without tags), which that script uses
for the reasons of the uncertain satellites. The positions in curated/satellites/operators.json are kept by hand: compare them with the page and set
"checked" to that date.
"""
import importlib.util
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
import warnings
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from dvbgen import aia  # noqa: E402  (a missing intermediate certificate from AIA, with the check on)
USER_AGENT = "dvb-tuning position check (https://github.com/kevinrossnl/dvb-tuning)"
ACCESS = ("ok", "cloudflare", "waf", "legacy-tls", "bad-certificate", "timeout", "script", "robots", "sec")  # fleet_access
MAX_TEXT = 2_000_000  # characters of page text kept in --json for scripts/satellites/operators_update.py
MAX_BYTES = 5_000_000
BLOCK_CODES = (403, 429, 503)
LABELS = {"ok": "ok     ", "blocked": "blocked", "WARNING": "WARNING", "FAIL": "FAIL   "}


def _names_module():
	spec = importlib.util.spec_from_file_location("operators_update", os.path.join(ROOT, "scripts", "satellites", "operators_update.py"))
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


ou = _names_module()


# --- fetching ---------------------------------------------------------------------------------------------------

def context(legacy=False, intermediates=(), cafile=None):
	"""The TLS context of one attempt: always with the certificate and host name checked. legacy=True is the explicit
	fallback for a server that only speaks old TLS, for one GET only. intermediates: certificates from AIA to build
	the chain with (dvbgen/aia.py; never a trust anchor). cafile: the trust store instead of the system's (tests)."""
	ctx = ssl.create_default_context(cafile=cafile)  # NOSONAR - TLS 1.0 only as the explicit fallback after a handshake failure; the certificate is still checked
	if legacy:
		with warnings.catch_warnings():
			warnings.simplefilter("ignore", DeprecationWarning)
			ctx.minimum_version = ssl.TLSVersion.TLSv1
		ctx.set_ciphers("DEFAULT:@SECLEVEL=0")  # NOSONAR - only in the legacy-TLS fallback, see context()
		ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0)
	return aia.with_intermediates(ctx, intermediates) if intermediates else ctx


def blocked_by(code, headers):
	"""The name of the bot protection that answered, or None."""
	h = {k.lower(): str(v) for k, v in (headers.items() if headers else [])}
	server = h.get("server", "").lower()
	if "cf-mitigated" in h or ("cloudflare" in server and code in BLOCK_CODES):
		return "Cloudflare"
	if code not in BLOCK_CODES:
		return None
	if "x-sucuri-id" in h or "sucuri" in server:
		return "Sucuri"
	if "x-iinfo" in h or "incapsula" in h.get("x-cdn", "").lower():
		return "Imperva"
	if "x-datadome" in h or "datadome" in server:
		return "DataDome"
	if "x-amzn-waf-action" in h:
		return "AWS WAF"
	if "akamaighost" in server:
		return "Akamai"
	return None


def _ssl_reason(error):
	"""The ssl error behind a urllib error, or None."""
	reason = getattr(error, "reason", error)
	return reason if isinstance(reason, ssl.SSLError) else None


def _cert_error(reason):
	return isinstance(reason, ssl.SSLCertVerificationError)


def _tls_error(reason):
	text = str(reason).upper()
	return any(k in text for k in ("HANDSHAKE_FAILURE", "UNSUPPORTED_PROTOCOL", "WRONG_VERSION_NUMBER", "NO_PROTOCOLS",
		"UNSAFE_LEGACY_RENEGOTIATION", "DH_KEY_TOO_SMALL", "NO_SHARED_CIPHER", "PROTOCOL_VERSION", "TLSV1_ALERT"))


def fetch(url, timeout=20, opener=urllib.request.urlopen, cafile=None):
	"""{access, status, detail, fallback, text} for one fleet page. access: one of ACCESS or "unreachable". A server
	that does not send its intermediate certificate: the intermediate from AIA (dvbgen/aia.py), the page fetched once
	more with the full check ("intermediate fetched via AIA"); refused as before when that chain is not trusted."""
	legacy = False
	notes = []
	extra = None  # intermediates from AIA, once tried
	for _ in range(3):
		request = urllib.request.Request(url, method="GET", headers={"User-Agent": USER_AGENT,  # NOSONAR - URL from curated/satellites/operators.json of this repository
			"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
		try:
			with opener(request, timeout=timeout, context=context(legacy, extra or (), cafile)) as response:
				data = response.read(MAX_BYTES)
				headers = getattr(response, "headers", None)
				charset = headers.get_content_charset() if hasattr(headers, "get_content_charset") else None
				code = getattr(response, "status", 200)
		except urllib.error.HTTPError as error:
			waf = blocked_by(error.code, error.headers)
			if waf:
				return {"access": "cloudflare" if waf == "Cloudflare" else "waf", "status": "blocked",
					"detail": f"blocked ({waf}) — checked by the maintainers by hand; HTTP {error.code}", "fallback": None,
					"text": None}
			return {"access": "unreachable", "status": "FAIL", "detail": f"HTTP {error.code}", "fallback": None, "text": None}
		except (urllib.error.URLError, OSError) as error:
			reason = _ssl_reason(error)
			if reason is not None and extra is None and aia.chain_incomplete(reason):
				extra = ()
				try:
					extra = aia.intermediates(*aia.split_host(request.host), timeout=min(timeout, aia.TIMEOUT))
				except (ValueError, OSError) as aia_error:
					notes.append(f"no intermediate via AIA ({getattr(aia_error, 'reason', aia_error)})")
				if extra:
					continue
			if reason is not None and _cert_error(reason):
				if extra:
					notes.append("intermediate fetched via AIA, but the chain is still not trusted")
				# Never asked again without the check: what an unverified connection gives is not used.
				return {"access": "bad-certificate", "status": "WARNING", "detail": "; ".join(notes + [
					f"certificate not trusted: {getattr(reason, 'verify_message', None) or reason}",
					"page not used, checked by the maintainers by hand"]), "fallback": None, "text": None}
			if reason is not None and not _cert_error(reason) and _tls_error(reason) and not legacy:
				legacy = True
				notes.append("TLS handshake failure with modern settings")
				continue
			detail = type(error).__name__ + (f": {error.reason}" if getattr(error, "reason", None) else f": {error}")
			if legacy and reason is not None:
				# The server answers, but not even with old TLS: known as legacy-tls, not fetched.
				return {"access": "legacy-tls", "status": "WARNING", "detail": "; ".join(notes + [
					"also with legacy TLS: page not fetched, checked by the maintainers by hand"]), "fallback": None,
					"text": None}
			timed_out = isinstance(getattr(error, "reason", error), TimeoutError) or "timed out" in detail
			return {"access": "timeout" if timed_out else "unreachable", "status": "FAIL",
				"detail": "; ".join(notes + [detail]), "fallback": None, "text": None}
		if extra:
			aia.note(aia.split_host(request.host)[0])
			notes.append("intermediate fetched via AIA")
		fallback = "fetched with legacy TLS" if legacy else None
		access = "legacy-tls" if legacy else "ok"
		return {"access": access, "status": "WARNING" if fallback else "ok",
			"detail": "; ".join([f"HTTP {code}"] + notes + ([fallback] if fallback else [])), "fallback": fallback,
			"text": data.decode(charset or "utf-8", "replace")}
	return {"access": "unreachable", "status": "FAIL", "detail": "; ".join(notes), "fallback": None, "text": None}


# --- names on the page ------------------------------------------------------------------------------------------

NOT_A_NAME = re.compile(r"^((19|20)\d\d|FY\d+|Q[1-4])$")  # years, fiscal years and quarters after a name
TOKEN = ou.TOKEN
page_text = ou.page_text  # the visible text and the scripts of a page, without tags, in ASCII
page_tokens = ou.page_tokens


def page_names(text, operator):
	"""{page_has_names, missing_on_page, not_listed} for one operator and the text of its fleet page."""
	text = page_text(text)
	tokens = page_tokens(text)
	sequence = " " + " ".join(t[1] for t in tokens) + " "
	listed = {}
	for sat in operator["satellites"]:
		listed[sat["name"]] = any(" " + " ".join(part) + " " in sequence
			for other in [sat["name"]] + list(sat.get("aliases") or []) for part in ou.name_parts(other))
	known = {n for sat in operator["satellites"] for n in ou.sat_names(sat)}
	prefixes = [tuple(ou.words(p)) for p in operator.get("object_prefixes", []) if ou.words(p)]
	found = {}
	for i, (word, *_) in enumerate(tokens):
		for prefix in prefixes:
			k = len(prefix)
			if tuple(t[1] for t in tokens[i:i + k]) != prefix or not word[0].isupper():
				continue
			if i + k >= len(tokens):
				continue
			first = tokens[i + k]
			if (not any(c.isdigit() for c in first[1]) or len(first[1]) > 6 or NOT_A_NAME.match(first[1])
					or first[2] not in (" ", "-", "\u00a0") and first[2].strip() != ""):
				continue  # Hellas%20Sat in a link, "Viasat FY26", "SES 2025"
			parts = list(prefix) + [first[1]]
			j = i + k + 1
			if j < len(tokens) and tokens[j][1].isdigit() and len(tokens[j][1]) <= 2 and tokens[j][2] == "-":
				parts.append(tokens[j][1])  # Intelsat 10-02, Hispasat 30W-6
				j += 1
			if j < len(tokens) and tokens[j][1] in ("WEST", "EAST") and tokens[j][2].strip() == "":
				parts.append(tokens[j][1])  # Eutelsat 7 West A
				j += 1
				if j < len(tokens) and len(tokens[j][1]) == 1 and tokens[j][1].isalpha():
					parts.append(tokens[j][1])
					j += 1
			elif j < len(tokens) and tokens[j][1] == "V" and tokens[j][2].strip() == "":
				parts.append("V")  # Telstar 12 Vantage
			key = "".join(parts)
			if key not in known:
				found.setdefault(key, re.sub(r"\s+", " ", text[tokens[i][3]:tokens[i + len(parts) - 1][4]]))
	missing = [name for name, seen in listed.items() if not seen]
	has_names = any(listed.values()) or bool(found)
	return {"page_has_names": has_names, "missing_on_page": missing if has_names else [],
		"not_listed": sorted(found.values(), key=str.upper)}


# --- main -------------------------------------------------------------------------------------------------------

def rendered_result(page):
	"""The result of a page built by scripts that scripts/satellites/fetch_script_pages.py read with a headless browser."""
	state = page.get("status")
	if state == "ok":
		return {"access": "script", "status": "ok", "detail": "built by scripts, read with a headless browser",
			"fallback": None, "text": page.get("text") or ""}
	if state == "blocked":
		access = page.get("access") if page.get("access") in ("cloudflare", "waf") else "waf"
		return {"access": access, "status": "blocked", "detail": f"blocked in the action ({page.get('detail') or access}) "
			f"— not worked around; set fleet_access to {access} so the maintainers read the page by hand",
			"fallback": None, "text": None}
	if state == "robots":
		return {"access": "script", "status": "WARNING", "detail": "robots.txt does not allow the page: not fetched, "
			"checked by the maintainers by hand", "fallback": None, "text": None}
	return {"access": "script", "status": "WARNING", "detail": "built by scripts, not read with a headless browser: "
		f"{page.get('detail') or 'unknown error'}", "fallback": None, "text": None}


def check(operators, timeout=20, opener=urllib.request.urlopen, rendered=None):
	"""One row per operator: {name, url, known, access, status, detail, fallback, change, line, names, text}. rendered:
	{operator name: page} of scripts/satellites/fetch_script_pages.py, for the pages with fleet_access "script"."""
	rows = []
	for op in operators:
		known = op.get("fleet_access", "ok")
		page = (rendered or {}).get(op["name"]) if known == "script" else None
		if known == "robots":
			# robots.txt does not allow automated requests: not fetched at all (the maintainers read it by hand).
			result = {"access": "robots", "status": "WARNING", "detail": "robots.txt does not allow automated requests: "
				"not fetched, checked by the maintainers by hand", "fallback": None, "text": None}
		elif known == "sec":
			# The reports at the SEC: read by scripts/satellites/sec_fleets.py (EDGAR API), not fetched here.
			result = {"access": "sec", "status": "ok", "detail": "SEC filing, read in the action by scripts/satellites/sec_fleets.py "
				"(fleet list in inputs/fleets/), not fetched here", "fallback": None, "text": None}
		elif page:
			result = rendered_result(page)
		else:
			result = fetch(op["fleet_url"], timeout, opener)
			if known == "script" and result["access"] in ("ok", "bad-certificate", "legacy-tls") and result["text"] is not None:
				# The HTML holds no names, the page is built by scripts: not read with a headless browser this time.
				result = dict(result, access="script", text=None,
					detail=result["detail"] + "; built by scripts, not read with a headless browser in this run")
		checked = op.get("checked") or "never"
		if result["access"] == "timeout" and known == "timeout":
			# A page known to time out (fleet_access "timeout"): checked by hand, a finding only when that changes.
			result = dict(result, status="WARNING", detail=result["detail"] + " — checked by the maintainers by hand")
		row = {"name": op["name"], "url": op["fleet_url"], "known": known, "access": result["access"],
			"status": result["status"], "detail": result["detail"], "fallback": result["fallback"],
			"change": result["access"] != known}
		note = "" if not row["change"] else f"; known: {known}, now: {result['access']}"
		row["line"] = (f"{LABELS[result['status']]} {op['name']}: {op['fleet_url']} ({result['detail']}{note}; "
			f"positions checked {checked})")
		if result["text"] is not None:
			row["names"] = page_names(result["text"], op)
			row["text"] = page_text(result["text"])[:MAX_TEXT]
		rows.append(row)
	return rows


def main(argv, opener=urllib.request.urlopen):
	argv = list(argv)
	timeout = 20
	json_path = None
	if "--timeout" in argv:
		i = argv.index("--timeout")
		timeout = float(argv[i + 1])
		del argv[i:i + 2]
	if "--json" in argv:
		i = argv.index("--json")
		json_path = argv[i + 1]
		del argv[i:i + 2]
	rendered = {}
	if "--rendered" in argv:
		i = argv.index("--rendered")
		try:
			with open(argv[i + 1], encoding="utf-8") as file:
				rendered = json.load(file).get("pages") or {}
		except (OSError, ValueError, AttributeError):
			print(f"pages built by scripts not available ({argv[i + 1]})")
		del argv[i:i + 2]
	path = argv[0] if argv else "curated/satellites/operators.json"
	with open(path, encoding="utf-8") as file:
		operators = json.load(file)["operators"]
	rows = check(operators, timeout, opener, rendered)
	for row in rows:
		print(row["line"])
		names = row.get("names")
		if names and names["page_has_names"] and (names["missing_on_page"] or names["not_listed"]):
			print(f"        listed, not on the page: {', '.join(names['missing_on_page']) or '-'}; "
				f"on the page, not listed: {', '.join(names['not_listed']) or '-'}")
	failed = sum(r["status"] == "FAIL" for r in rows)
	counts = {s: sum(r["status"] == s for r in rows) for s in ("ok", "blocked", "WARNING", "FAIL")}
	changes = sum(r["change"] for r in rows)
	summary = (f"{len(rows)} fleet pages: {counts['ok']} ok, {counts['blocked']} blocked, {counts['WARNING']} warning, "
		f"{counts['FAIL']} FAIL; {changes} changed since the known situation (fleet_access)")
	print(summary)
	if json_path:
		with open(json_path, "w", encoding="utf-8") as file:
			json.dump({"date": date.today().isoformat(), "operators": rows, "summary": summary}, file, indent="\t",
				ensure_ascii=False)
			file.write("\n")
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
