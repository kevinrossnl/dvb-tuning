"""Downloading the official lists: robots.txt first, one request at a time, limits on everything.

- User-Agent AGENT names the project and says what it does (like the KingOfSat fetchers).
- robots.txt of every host is read once per run (class Robots, RFC 9309); a URL it disallows is not fetched. A robots.txt
  that answers 404 or 410 allows everything; any other answer that is not 200, or no answer, means nothing
  of that host is fetched this time. Crawl-delay is respected (at least DELAY seconds between requests to one host); a
  host that asks for more than MAX_CRAWL_DELAY seconds is not fetched.
- Downloads through dvbgen/download.py: https only, also after a redirect, a size
  limit per source, a time limit per read; time_limit is the limit on everything of one source (feeds.fetch).
- A refusal (HTTP 403, 429, 503: 503 is also how a rate limit answers, e.g. RTR's) or a bot check ("Just a moment", "Attention Required") is reported as such and never
  worked around: no other User-Agent, no retry, no browser.
- PDF files are turned into text with pdftotext -layout (poppler-utils), with a time and size limit.
"""
import re
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from urllib.parse import urlsplit

from .. import download

AGENT = ("dvb-tuning official frequency lists (enigma2 cables.xml/terrestrial.xml; weekly, one request at a time; "
	"https://github.com/kevinrossnl/dvb-tuning)")
# Accept as any HTTP client sends it (curl, browsers): one source (the MEO JSON service) answers a request without it
# with HTTP 410.
HEADERS = {"User-Agent": AGENT, "Accept": "*/*"}
DELAY = 5  # seconds between two requests to the same host, at least
MAX_CRAWL_DELAY = 60  # seconds; a host that asks for more is not fetched (one source would hold up all the others)
ROBOTS_LIMIT = 512 * 1024
PDFTOTEXT_TIMEOUT = 60
TEXT_LIMIT = 8 * 1024 * 1024


class Refused(Exception):
	"""The site refused the request or answered with a bot check: reported, never worked around."""


class NotAllowed(Exception):
	"""robots.txt does not allow the URL (or could not be read)."""


class TookTooLong(Exception):
	"""More time than time_limit allows."""


@contextmanager
def time_limit(seconds, what):
	"""TookTooLong when the block takes more than seconds, whatever it is doing: a server that sends a few bytes now and
	then, a wait, a regular expression. Repeated every few seconds, for a block that catches it. With SIGALRM, so only in
	the main thread of a system that has it; elsewhere there is no limit."""
	if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "SIGALRM"):
		yield
		return

	def stop(signum, frame):
		raise TookTooLong(f"{what} took more than {seconds:g} seconds")
	before = signal.signal(signal.SIGALRM, stop)
	signal.setitimer(signal.ITIMER_REAL, seconds, 5)
	try:
		yield
	finally:
		signal.setitimer(signal.ITIMER_REAL, 0)
		signal.signal(signal.SIGALRM, before)


UNRESERVED = re.compile(r"[A-Za-z0-9._~-]")


def _octets(path):
	"""A path as RFC 9309 compares it: what is not ASCII percent-encoded, a percent-encoded letter, digit, "-", ".", "_" or
	"~" written out, the others in upper case."""
	path = "".join(c if "!" <= c <= "~" else "".join(f"%{b:02X}" for b in c.encode("utf-8", "replace")) for c in path)

	def one(m):
		char = chr(int(m.group(1), 16))
		return char if UNRESERVED.fullmatch(char) else m.group(0).upper()
	return re.sub(r"%([0-9A-Fa-f]{2})", one, path)


def _matches(rule, path):
	"""Whether a path of robots.txt is the start of path; "*" is any text, "$" at its end the end of path. No regular
	expression: a rule of many stars costs no time."""
	end = rule.endswith("$")
	first, *rest = (rule[:-1] if end else rule).split("*")
	if not path.startswith(first):
		return False
	at = len(first)
	if not rest:
		return not end or at == len(path)
	last = rest.pop() if end else ""
	for part in rest:
		at = path.find(part, at)
		if at < 0:
			return False
		at += len(part)
	return not end or (len(path) - len(last) >= at and path.endswith(last))


class Robots:
	"""A robots.txt as RFC 9309 reads it, plus Crawl-delay. Not urllib.robotparser: before Python 3.13 that takes "*" and
	"$" in a path as letters, and a byte order mark hides the first group from it. Of the rules that match, the longest
	decides, Allow before Disallow. The groups that name this project count, without one those of "*"."""

	def __init__(self, data=b"", agent=AGENT):
		name = re.match(r"[A-Za-z_-]*", agent).group(0).lower()
		groups, agents, open_group = {}, [], False  # agent -> {"rules": [(allow, path)], "delay": seconds}
		for raw in re.split(r"\r\n|\r|\n", data.decode("utf-8-sig", "replace")):
			key, colon, value = raw.split("#", 1)[0].partition(":")
			key, value = key.strip().lower(), value.strip()
			if not colon:
				continue
			if key == "user-agent":
				if not open_group:
					agents = []
				open_group = True
				agents.append(groups.setdefault(value.lower(), {"rules": [], "delay": 0}))
			elif key in ("allow", "disallow", "crawl-delay"):
				open_group = False
				for group in agents:
					if key != "crawl-delay":
						if value:
							group["rules"].append((key == "allow", _octets(value)))
					elif re.fullmatch(r"\d{1,9}(\.\d{1,9})?", value):
						group["delay"] = max(group["delay"], float(value))
		mine = groups.get(name) or groups.get("*") or {"rules": [], "delay": 0}
		self.rules, self.delay = mine["rules"], mine["delay"]

	def allows(self, url):
		parts = urlsplit(url)
		path = _octets((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
		found = [(len(rule), allow) for allow, rule in self.rules if _matches(rule, path)]
		return max(found)[1] if found else True


CHECK = re.compile(rb"<title[^>]*>\s*(Just a moment|Attention Required|Please wait|Access denied)", re.I)


def is_check(body):
	return bool(CHECK.search(body[:5000]))


def _default_open(request, timeout):
	return download.open_https(request, timeout=timeout)


class Fetcher:
	"""One run's downloads. open_url(request, timeout) and sleep are for the tests."""

	def __init__(self, open_url=None, sleep=time.sleep, out=print, delay=DELAY):
		self.open_url = open_url or _default_open
		self.sleep = sleep
		self.out = out
		self.delay = delay
		self.robots = {}  # host -> Robots, or why nothing of the host is fetched
		self.last = {}  # host -> time of the last request

	def _wait(self, host):
		wait = self.delay
		robots = self.robots.get(host)
		if isinstance(robots, Robots):
			wait = max(wait, robots.delay)
		if host in self.last:
			left = self.last[host] + wait - time.monotonic()
			if left > 0:
				self.sleep(left)
		self.last[host] = time.monotonic()

	def _raw(self, url, limit, body=None):
		"""-> body (bytes) of HTTP 200; urllib.error.HTTPError otherwise (from dvbgen/download.py). body: JSON to send (POST)."""
		headers = HEADERS if body is None else dict(HEADERS, **{"Content-Type": "application/json"})
		return download.get(url, limit, headers=headers, open_url=self.open_url, body=body)

	def _robots(self, url):
		parts = urlsplit(url)
		host = parts.netloc
		if host not in self.robots:
			robots_url = f"{parts.scheme}://{host}/robots.txt"
			self._wait(host)
			try:
				robots = Robots(self._raw(robots_url, ROBOTS_LIMIT))
				self.robots[host] = robots if robots.delay <= MAX_CRAWL_DELAY else \
					f"robots.txt asks for {robots.delay:g} seconds between two requests, more than {MAX_CRAWL_DELAY}"
			except urllib.error.HTTPError as e:
				self.robots[host] = Robots() if e.code in (404, 410) else f"robots.txt answered HTTP {e.code}"
			except TookTooLong:
				raise
			except Exception as e:  # noqa: BLE001 - no robots.txt answer: nothing of this host
				self.robots[host] = f"robots.txt could not be read ({type(e).__name__})"
		robots = self.robots[host]
		if isinstance(robots, str):
			raise NotAllowed(f"{host}: {robots}")
		if not robots.allows(url):
			raise NotAllowed(f"{host}: robots.txt disallows {parts.path}")
		return host

	def get(self, url, limit, robots=True, body=None):
		"""The body of url (at most limit bytes), after robots.txt allowed it. Raises NotAllowed, Refused, or
		download.TooLarge / urllib.error.HTTPError / OSError for other failures. robots=False only for a source with
		FeedSource.robots False (feeds.fetch; at-rtr): robots.txt is then not read; every other rule
		(https, limits, Crawl-delay of the host as far as known, refusals, bot checks) stays. body: what is sent with it (a source with a key,
		FeedSource.request); it is in no message."""
		download.check_https(url)
		host = self._robots(url) if robots else urlsplit(url).netloc
		self._wait(host)
		try:
			answer = self._raw(url, limit, body)
		except urllib.error.HTTPError as e:
			if e.code in (403, 429, 503):
				what = "refused, rate limit or bot protection" if e.code == 503 else "refused or bot protection"
				raise Refused(f"HTTP {e.code} ({what}; not worked around, not tried again)") from None
			raise
		if is_check(answer):
			raise Refused("a bot check instead of the file (not worked around)")
		return answer


def pdf_text(data, run=subprocess.run):
	"""The text of a PDF (pdftotext -layout), at most TEXT_LIMIT characters. ValueError when it is no PDF."""
	if not data.startswith(b"%PDF-"):
		raise ValueError("not a PDF file")
	result = run(["pdftotext", "-layout", "-enc", "UTF-8", "-q", "-", "-"], input=data, capture_output=True,
		timeout=PDFTOTEXT_TIMEOUT, check=False)
	if result.returncode != 0:
		raise ValueError(f"pdftotext failed ({result.returncode})")
	text = result.stdout[:TEXT_LIMIT + 1].decode("utf-8", "replace")
	if len(text) > TEXT_LIMIT:
		raise ValueError(f"more than {TEXT_LIMIT} characters of text")
	return text
