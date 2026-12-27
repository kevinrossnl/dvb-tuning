"""scripts/satellites/fetch_script_pages.py: the fleet pages built by scripts, read with a headless browser in the operators
workflow. Playwright itself does not run here: the browser is a stand-in."""
import importlib.util
import io
import json
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("fetch_script_pages", ROOT / "scripts" / "satellites" / "fetch_script_pages.py")
fsp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fsp)


def test_user_agent_names_the_project_and_imitates_no_browser():
	assert "dvb-tuning" in fsp.USER_AGENT and "github.com/kevinrossnl/dvb-tuning" in fsp.USER_AGENT
	assert not any(b in fsp.USER_AGENT for b in ("Mozilla", "Chrome", "Safari", "HeadlessChrome"))


def test_robots_txt_by_rfc_9309():
	rules = "User-agent: *\nDisallow: /private/\n\nUser-agent: dvb-tuning\nDisallow: /fleet\n"
	assert fsp.robots_allows("https://a.example/fleet", "ok", rules) == (False, "not allowed by robots.txt")
	assert fsp.robots_allows("https://a.example/other", "ok", rules)[0]
	assert fsp.robots_allows("https://a.example/private/x", "ok", "User-agent: *\nDisallow: /private/\n")[0] is False
	assert fsp.robots_allows("https://a.example/fleet", "missing", "") == (True, "no robots.txt")
	assert fsp.robots_allows("https://a.example/fleet", "unreachable", "") == (False, "robots.txt not reachable")
	assert fsp.robots_url("https://www.ses.com/our-coverage/satellites?x=1") == "https://www.ses.com/robots.txt"


@pytest.mark.parametrize("rules, allowed", [
	("\ufeffUser-agent: *\nDisallow: /", False), ("User-agent: *\nDisallow: /*/fleet$", False), ("User-agent: *\nDisallow: /*.pdf$", True),
	("User-agent: *\nDisallow: /our/\nAllow: /our/fleet", True), ("User-agent: *\nAllow: /\nDisallow: /our/", False)],
	ids=["byte order mark", "star and end", "other file", "longest allows", "longest disallows"])
def test_robots_txt_is_read_the_same_on_every_python(rules, allowed):
	"""The answer as read_robots gives it: bytes of the site, decoded."""
	got = fsp.read_robots("https://a.example/our/fleet", opener=lambda request, timeout: io.BytesIO(rules.encode("utf-8")))
	assert fsp.robots_allows("https://a.example/our/fleet", *got)[0] is allowed


def test_read_robots_sends_the_user_agent_and_maps_the_answers():
	seen = []

	class Answer:
		def __enter__(self):
			return self

		def __exit__(self, *args):
			return False

		def read(self, n):
			return b"User-agent: *\nAllow: /\n"

	def ok(request, timeout):
		seen.append(request)
		return Answer()

	def code(c):
		def raise_it(request, timeout):
			raise urllib.error.HTTPError(request.full_url, c, "x", {}, None)
		return raise_it
	assert fsp.read_robots("https://a.example/fleet", opener=ok) == ("ok", "User-agent: *\nAllow: /\n")
	assert seen[0].full_url == "https://a.example/robots.txt" and seen[0].get_header("User-agent") == fsp.USER_AGENT
	assert fsp.read_robots("https://a.example/", opener=code(404))[0] == "missing"
	assert fsp.read_robots("https://a.example/", opener=code(403))[0] == "missing"
	assert fsp.read_robots("https://a.example/", opener=code(503))[0] == "unreachable"


def test_bot_protection_is_recognised_not_worked_around():
	assert fsp.blocked_by(403, {"server": "cloudflare", "cf-ray": "1"}) == "Cloudflare"
	assert fsp.blocked_by(200, {"cf-ray": "1"}, "Just a moment...") == "Cloudflare"
	assert fsp.blocked_by(200, {}, "Access Denied") == "bot protection"
	assert fsp.blocked_by(403, {"server": "AkamaiGHost"}) == "Akamai"
	assert fsp.blocked_by(200, {"server": "nginx"}, "Our fleet | SES") is None


def test_waits_until_the_visible_text_no_longer_grows():
	texts = iter(["", "Loading", "Loading fleet", "Our fleet Astra 1KR", "Our fleet Astra 1KR", "Our fleet Astra 1KR",
		"never read"])
	slept = []
	assert fsp.settled_text(lambda: next(texts), slept.append) == "Our fleet Astra 1KR"
	assert sum(slept) == 5.0
	slept = []
	assert fsp.settled_text(lambda: "", slept.append, maximum=6) == "" and sum(slept) == 6.0  # stays empty: gives up


class Response:
	def __init__(self, status, headers=None):
		self.status, self.headers = status, headers or {}


class Page:
	def __init__(self, site):
		self.site = site

	def goto(self, url, wait_until, timeout):
		assert wait_until == "load"
		if self.site.get("raise"):
			raise TimeoutError("page.goto: Timeout 30000ms exceeded")
		return Response(self.site["status"], self.site.get("headers"))

	def title(self):
		return self.site.get("title", "")

	def evaluate(self, script):
		assert "innerText" in script  # only the visible text
		return self.site.get("text", "")


class Browser:
	"""A stand-in for Playwright's browser: records the contexts (fresh per page, closed afterwards)."""

	def __init__(self, sites):
		self.sites, self.contexts, self.visited = sites, [], []
		browser = self

		class Context:
			def __init__(self, **options):
				self.options, self.closed = options, False

			def new_page(self):
				return PageOf(self)

			def close(self):
				self.closed = True

		class PageOf(Page):
			def __init__(self, context):
				self.context = context

			def goto(self, url, wait_until, timeout):
				browser.visited.append(url)
				self.site = browser.sites[url]
				return Page.goto(self, url, wait_until, timeout)
		self.Context = Context

	def new_context(self, **options):
		context = self.Context(**options)
		self.contexts.append(context)
		return context


def test_fetch_all_reads_only_script_pages_one_by_one():
	ops = [{"name": "SES", "fleet_url": "https://ses.example/f", "fleet_access": "script"},
		{"name": "Eutelsat", "fleet_url": "https://eutelsat.example/f", "fleet_access": "ok"},
		{"name": "Measat", "fleet_url": "https://measat.example/f", "fleet_access": "script"},
		{"name": "Gazprom", "fleet_url": "https://gazprom.example/f", "fleet_access": "script"},
		{"name": "EchoStar", "fleet_url": "https://echostar.example/f", "fleet_access": "script"},
		{"name": "Gone", "fleet_url": "https://gone.example/f", "fleet_access": "script"}]
	browser = Browser({"https://ses.example/f": {"status": 200, "text": "Astra 1KR 19.2E"},
		"https://measat.example/f": {"status": 403, "headers": {"server": "cloudflare"}},
		"https://echostar.example/f": {"raise": True},
		"https://gone.example/f": {"status": 404}})
	robots = {"https://gazprom.example/f": ("ok", "User-agent: *\nDisallow: /\n")}
	slept = []
	pages = fsp.fetch_all(ops, browser, pause=5, sleep=slept.append, robots=lambda url: robots.get(url, ("missing", "")))
	assert {n: p["status"] for n, p in pages.items()} == {"SES": "ok", "Measat": "blocked", "Gazprom": "robots",
		"EchoStar": "error", "Gone": "error"}
	assert pages["SES"]["text"] == "Astra 1KR 19.2E" and pages["Measat"]["access"] == "cloudflare"
	assert "TimeoutError" in pages["EchoStar"]["detail"] and pages["Gone"]["detail"] == "HTTP 404"
	assert "https://gazprom.example/f" not in browser.visited and "https://eutelsat.example/f" not in browser.visited
	assert slept.count(5) == 4  # a pause between two pages
	assert all(c.closed and c.options["user_agent"] == fsp.USER_AGENT for c in browser.contexts)  # nothing kept


def test_main_without_script_pages_needs_no_playwright(tmp_path):
	ops = tmp_path / "ops.json"
	ops.write_text(json.dumps({"operators": [{"name": "SES", "fleet_url": "https://x.example/", "fleet_access": "ok"}]}))
	out = tmp_path / "pages.json"
	assert fsp.main([str(ops), "--out", str(out)]) == 0
	assert json.loads(out.read_text())["pages"] == {}


def test_robots_operators_are_never_fetched(capsys):
	"""fleet_access "robots": not even robots.txt is read; one WARNING line says the maintainers read it by hand."""
	ops = [{"name": "Measat", "fleet_url": "https://measat.example/fleet", "fleet_access": "robots"},
		{"name": "SES", "fleet_url": "https://ses.example/f", "fleet_access": "script"}]
	browser = Browser({"https://ses.example/f": {"status": 200, "text": "Astra 1KR 19.2E"}})
	asked = []
	pages = fsp.fetch_all(ops, browser, pause=0, sleep=lambda s: None, robots=lambda url: asked.append(url) or ("missing", ""))
	assert set(pages) == {"SES"} and asked == ["https://ses.example/f"]
	assert "https://measat.example/fleet" not in browser.visited
	assert "WARNING Measat: not fetched (fleet_access robots" in capsys.readouterr().out


def test_sec_operators_are_skipped(capsys):
	"""fleet_access "sec": the reports at the SEC are read by scripts/satellites/sec_fleets.py, not by the headless browser."""
	ops = [{"name": "EchoStar", "fleet_url": "https://www.sec.gov/x", "fleet_access": "sec"}]
	browser = Browser({})
	pages = fsp.fetch_all(ops, browser, pause=0, sleep=lambda s: None, robots=lambda url: ("missing", ""))
	assert pages == {} and browser.visited == []
	assert "EchoStar: not fetched (fleet_access sec" in capsys.readouterr().out
