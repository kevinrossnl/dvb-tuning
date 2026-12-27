#!/usr/bin/env python3
"""Read the fleet pages that are built by scripts (fleet_access "script" in curated/satellites/operators.json) with a headless
browser, for scripts/satellites/check_operators.py --rendered. Run by the weekly satellites-operators workflow; nothing is changed.

Usage: satellites/fetch_script_pages.py [curated/satellites/operators.json] --out FILE [--pause SECONDS] [--timeout SECONDS]

Headless Chromium through Playwright (the version is pinned in .github/workflows/satellites-operators.yml), one page at a time with
a pause between them, with the User-Agent of the position check that names this project (no browser is imitated).
robots.txt of the site is read first (RFC 9309: a missing robots.txt or a 4xx answer allows, a server error or no
answer does not): a page it does not allow is not fetched ("robots"). Every page gets a fresh browser context that is
closed afterwards: no cookies or storage are kept. After the load event the script waits until the visible text no
longer grows (document.body.innerText: only visible text, no scripts or hidden elements) and keeps only that text. A
bot protection that answers (HTTP 403/429/503 with the headers of Cloudflare or another web application firewall, or a
challenge page) is never worked around: "blocked", and scripts/satellites/check_operators.py proposes fleet_access cloudflare or
waf, so the maintainers read the page by hand.

Operators with fleet_access "robots" (robots.txt of the site does not allow automated requests) are never fetched,
not even their robots.txt: one line says so; the maintainers read those pages by hand. Operators with fleet_access
"sec" are skipped too (their reports at the SEC are read by scripts/satellites/sec_fleets.py).

--out writes {"date", "pages": {operator: {url, status: ok | blocked | robots | error, access, detail, text}}}.
Exit 0 also when a page could not be read (it is reported); exit 2 when Playwright is not installed.
"""
import importlib.util
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from dvbgen.official.fetch import Robots  # noqa: E402

ROBOTS_AGENT = "dvb-tuning"  # the product token of the User-Agent, as robots.txt groups name it
PAUSE = 5.0  # seconds between two pages
MAX_TEXT = 1_000_000  # characters of visible text kept per page
CHALLENGE_TITLES = ("just a moment", "attention required", "access denied", "verifying you are human")


def _check_operators():
	spec = importlib.util.spec_from_file_location("check_operators", os.path.join(ROOT, "scripts", "satellites", "check_operators.py"))
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


co = _check_operators()
USER_AGENT = co.USER_AGENT


def robots_url(url):
	parts = urllib.parse.urlsplit(url)
	return f"{parts.scheme}://{parts.netloc}/robots.txt"


def read_robots(url, timeout=15, opener=urllib.request.urlopen):
	"""(status, text) of the robots.txt of the site of a page: status "ok", "missing" (4xx) or "unreachable"."""
	request = urllib.request.Request(robots_url(url), headers={"User-Agent": USER_AGENT})
	try:
		with opener(request, timeout=timeout) as response:
			return "ok", response.read(500_000).decode("utf-8", "replace")
	except urllib.error.HTTPError as error:
		return ("missing" if 400 <= error.code < 500 else "unreachable"), ""
	except (urllib.error.URLError, OSError):
		return "unreachable", ""


def robots_allows(url, status, text):
	"""(allowed, detail) by RFC 9309: missing (4xx) allows everything, unreachable (5xx, no answer) allows nothing, else
	the rules of the group of our product token or of *."""
	if status == "missing":
		return True, "no robots.txt"
	if status != "ok":
		return False, "robots.txt not reachable"
	allowed = Robots(text.encode("utf-8"), ROBOTS_AGENT).allows(url)
	return allowed, "allowed by robots.txt" if allowed else "not allowed by robots.txt"


def blocked_by(status, headers, title=""):
	"""The name of the bot protection that answered (check-operators.blocked_by, or a challenge page), or None."""
	waf = co.blocked_by(status, headers or {})
	if waf:
		return waf
	if any(t in (title or "").strip().lower() for t in CHALLENGE_TITLES):
		return "Cloudflare" if "cf-ray" in {k.lower() for k in (headers or {})} else "bot protection"
	return None


def settled_text(read, sleep=time.sleep, minimum=2.0, settle=2, step=1.0, maximum=20.0):
	"""The visible text once it no longer grows: polled every step seconds, returned when its length stayed the same
	settle times in a row after at least minimum seconds (and is not empty), or after maximum seconds."""
	waited, last, same = 0.0, -1, 0
	text = read()
	while waited < maximum:
		sleep(step)
		waited += step
		text = read()
		same = same + 1 if len(text) == last else 0
		last = len(text)
		if waited >= minimum and same >= settle and text.strip():
			break
	return text


def fetch_page(browser, url, timeout=30.0, sleep=time.sleep):
	"""{url, status, access, detail, text} of one page, in a fresh context that is closed afterwards."""
	context = browser.new_context(user_agent=USER_AGENT, accept_downloads=False, service_workers="block")
	try:
		page = context.new_page()
		response = page.goto(url, wait_until="load", timeout=timeout * 1000)
		code = response.status if response else 0
		headers = response.headers if response else {}
		waf = blocked_by(code, headers, page.title())
		if waf:
			return {"url": url, "status": "blocked", "access": "cloudflare" if waf == "Cloudflare" else "waf",
				"detail": f"{waf}, HTTP {code}", "text": None}
		if code >= 400:
			return {"url": url, "status": "error", "access": "script", "detail": f"HTTP {code}", "text": None}
		text = settled_text(lambda: page.evaluate("() => document.body ? document.body.innerText : ''") or "", sleep)
		return {"url": url, "status": "ok", "access": "script", "detail": f"HTTP {code}", "text": text[:MAX_TEXT]}
	except Exception as error:  # a page that does not load is reported, the others are still read
		return {"url": url, "status": "error", "access": "script", "detail": f"{type(error).__name__}: {error}"[:300],
			"text": None}
	finally:
		context.close()


def fetch_all(operators, browser, pause=PAUSE, timeout=30.0, sleep=time.sleep, robots=read_robots):
	"""{operator name: page} for every operator with fleet_access "script", one after the other with a pause."""
	pages = {}
	for op in [o for o in operators if o.get("fleet_access") == "robots"]:
		print(f"WARNING {op['name']}: not fetched (fleet_access robots: robots.txt does not allow automated requests; "
			"checked by the maintainers by hand)")
	for op in [o for o in operators if o.get("fleet_access") == "sec"]:
		print(f"{op['name']}: not fetched (fleet_access sec: the reports at the SEC are read by scripts/satellites/sec_fleets.py)")
	for op in [o for o in operators if o.get("fleet_access") == "script"]:
		if pages:
			sleep(pause)
		url = op["fleet_url"]
		allowed, detail = robots_allows(url, *robots(url))
		if not allowed:
			pages[op["name"]] = {"url": url, "status": "robots", "access": "script", "detail": detail, "text": None}
		else:
			pages[op["name"]] = fetch_page(browser, url, timeout, sleep)
		page = pages[op["name"]]
		print(f"{op['name']}: {page['status']} ({page['detail']}"
			+ (f"; {len(page['text'])} characters" if page.get("text") is not None else "") + ")")
	return pages


def main(argv):
	argv = list(argv)
	out = co_option(argv, "--out")
	pause = float(co_option(argv, "--pause") or PAUSE)
	timeout = float(co_option(argv, "--timeout") or 30)
	path = argv[0] if argv else os.path.join(ROOT, "curated", "satellites", "operators.json")
	with open(path, encoding="utf-8") as file:
		operators = json.load(file)["operators"]
	if not any(o.get("fleet_access") == "script" for o in operators):
		pages = {}
	else:
		try:
			from playwright.sync_api import sync_playwright
		except ImportError:
			print("Playwright is not installed: pages built by scripts not read")
			return 2
		with sync_playwright() as playwright:
			browser = playwright.chromium.launch(headless=True)
			try:
				pages = fetch_all(operators, browser, pause, timeout)
			finally:
				browser.close()
	if out:
		with open(out, "w", encoding="utf-8") as file:
			json.dump({"date": date.today().isoformat(), "pages": pages}, file, indent="\t", ensure_ascii=False)
			file.write("\n")
	return 0


def co_option(argv, name):
	if name in argv:
		i = argv.index(name)
		value = argv[i + 1]
		del argv[i:i + 2]
		return value
	return None


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
