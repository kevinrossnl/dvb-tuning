"""Cable/terrestrial feeds from official sources (dvbgen/official/), what every source shares: the feed format,
robots.txt and limits of the downloads, the guard, the export with the previous feeds, the unpacking for the results
run, and the setting that lets the feeds vote (off by default). The parser of a source is tested in
test_<country>_<source>.py."""
import dataclasses
import json
import os
import re
import time
import zipfile
from collections import Counter

import pytest

from dvbgen import checks
from dvbgen.official import feeds as run, fetch, guard, network_feed as feed, registry as sources, xls
from dvbgen.official.parsers import cables_be_voo, terrestrial_cz_ctu as cz_ctu, terrestrial_de_dvbt2hd as de_dvbt2hd

from official_samples import DATA, FakeResponse, data, opener, raw_dir, samples


# ---------------------------------------------------------------- readers of the parsers


def test_xls_reader_refuses_what_is_no_compound_file():
	for bad in (b"", b"PK\x03\x04" + b"\0" * 600, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600):
		with pytest.raises(ValueError):
			xls.sheets(bad)


@pytest.mark.parametrize("parts", [
	[b"\x05\x00\x00Hello"],
	[b"\x05\x00\x00He", b"\x00llo"],
	[b"\x05\x00\x00", b"\x00Hello"],
	[b"\x05\x00\x00", b"\x01" + "Hello".encode("utf-16-le")],
], ids=["one record", "inside the text", "before the text", "before the text, wide"])
def test_xls_text_that_goes_on_in_the_next_record(parts):
	"""Every CONTINUE record of the string table starts with a flags byte, also when the text only starts there."""
	assert xls._read_sst(parts, 1) == ["Hello"]


def test_html_tables_caption_cells_and_bold():
	tables = common.html_tables("<table><caption> A  b </caption><tr><th>x</th><td><strong>1</strong> MHz</td></tr>"
		"<script>no</script></table>")
	assert tables == [{"caption": "A b", "rows": [[("x", False), ("1 MHz", True)]]}]


def test_the_requests_send_accept():
	assert fetch.HEADERS["Accept"] == "*/*" and fetch.HEADERS["User-Agent"] == fetch.AGENT


# ---------------------------------------------------------------- feed format

def sample_lines():
	return de_dvbt2hd.parse(data("dvbt2hd-sample.txt", "r"), Counter()) + []


def test_feed_round_trip_header_and_one_line_per_transponder(tmp_path):
	lines = cz_ctu.parse(data("ctu-sample.csv"), Counter())
	path = tmp_path / "f.json"
	text = feed.write(str(path), lines, "ctu", "terrestrial", "2026-12-14", source_fetched="2026-12-14T03:00:00Z",
		attribution="Source: ČTÚ", terms="t")
	head = json.loads(text.split("\n")[0] + '"observations": []}')
	assert head == {"format": "dvb-tuning-network-feed", "version": 1, "source": "ctu", "generated": "2026-12-14",
		"weight_hint": 1.0, "schema_version": 3, "source_fetched": "2026-12-14T03:00:00Z", "delivery": "terrestrial",
		"attribution": "Source: ČTÚ", "terms": "t", "observations": []}
	body = text.split("\n")[2:-2]
	assert len(body) == len(feed.unique(lines)) and all(json.loads(l.rstrip(","))["delivery"] == "terrestrial" for l in body)
	header, back = feed.read(str(path))
	assert [feed.record(l) for l in back] == [feed.record(l) for l in feed.unique(lines)]
	assert feed.dumps(back, "ctu", "terrestrial", "2026-12-14", source_fetched="2026-12-14T03:00:00Z",
		attribution="Source: ČTÚ", terms="t") == text  # stable


def test_the_network_key_is_the_one_of_the_public_generator():
	from dvbgen.networks import network_key
	for l in sample_lines():
		assert l.network == network_key("DE", l.name)


@pytest.mark.parametrize("change, message", [
	(lambda d: d.update(schema_version=1), "schema_version"),
	(lambda d: d.update(delivery="satellite"), "delivery"),
	(lambda d: d.update(url="https://example.org"), "unknown header"),
	(lambda d: d["observations"][0].update(network="../x"), "network key"),
	(lambda d: d["observations"][0].update(position=192), "unknown"),
	(lambda d: d["observations"][0].update(centre_frequency=5), "valid whole number"),
	(lambda d: d["observations"][0].update(tsid=70000), "valid whole number"),
	(lambda d: d["observations"][0].update(delivery="cable"), "delivery"),
	(lambda d: d["observations"][0].pop("centre_frequency"), "missing"),
])
def test_the_reader_refuses_what_is_not_the_format(change, message):
	text = feed.dumps(sample_lines(), "dvbt2hd", "terrestrial", "2026-12-14")
	doc = json.loads(text)
	change(doc)
	with pytest.raises(feed.FeedError, match=message):
		feed.loads(json.dumps(doc))


def test_a_satellite_feed_reader_does_not_take_these_feeds():
	"""The satellite feed reader (dvbgen/feed.py) refuses these lines (no position; delivery not supported there)."""
	from dvbgen import feed as public_feed
	with pytest.raises(public_feed.FeedError):
		public_feed.loads(feed.dumps(sample_lines(), "dvbt2hd", "terrestrial", "2026-12-14"))


# ---------------------------------------------------------------- downloads: robots.txt, refusals, limits


def test_robots_txt_is_read_first_and_respected():
	open_url, asked = opener({"https://h.example/robots.txt": b"User-agent: *\nDisallow: /private/\n",
		"https://h.example/list.csv": b"a,b\n"})
	f = fetch.Fetcher(open_url=open_url, sleep=lambda s: None)
	assert f.get("https://h.example/list.csv", 1000) == b"a,b\n"
	with pytest.raises(fetch.NotAllowed):
		f.get("https://h.example/private/x.csv", 1000)
	assert [u for u, _ in asked] == ["https://h.example/robots.txt", "https://h.example/list.csv"]  # robots.txt once
	assert all(agent == fetch.AGENT for _, agent in asked)


def test_no_robots_txt_allows_everything_but_an_unreadable_one_allows_nothing():
	open_url, _ = opener({"https://a.example/x": b"ok", "https://b.example/robots.txt": 500, "https://b.example/x": b"ok"})
	f = fetch.Fetcher(open_url=open_url, sleep=lambda s: None)
	assert f.get("https://a.example/x", 10) == b"ok"  # robots.txt 404
	with pytest.raises(fetch.NotAllowed, match="HTTP 500"):
		f.get("https://b.example/x", 10)


def test_a_refusal_or_bot_check_is_reported_never_worked_around():
	open_url, asked = opener({"https://c.example/robots.txt": b"", "https://c.example/x": 403,
		"https://c.example/y": b"<html><head><title>Just a moment...</title></head></html>"})
	f = fetch.Fetcher(open_url=open_url, sleep=lambda s: None)
	with pytest.raises(fetch.Refused, match="403"):
		f.get("https://c.example/x", 1000)
	with pytest.raises(fetch.Refused, match="bot check"):
		f.get("https://c.example/y", 1000)
	assert [u for u, _ in asked].count("https://c.example/x") == 1  # no second try


def test_limits_https_and_crawl_delay():
	from dvbgen import download
	open_url, _ = opener({"https://d.example/robots.txt": b"User-agent: *\nCrawl-delay: 10\n", "https://d.example/big": b"x" * 101})
	slept = []
	f = fetch.Fetcher(open_url=open_url, sleep=slept.append)
	with pytest.raises(download.TooLarge):
		f.get("https://d.example/big", 100)
	assert slept and max(slept) > 9  # robots.txt, then the file at least Crawl-delay later
	with pytest.raises(download.NotHttps):
		fetch.Fetcher(open_url=open_url, sleep=lambda s: None).get("http://d.example/big", 100)


@pytest.mark.parametrize("robots, path, allowed", [
	("User-agent: *\nDisallow: /*.pdf$", "/files/a.pdf", False),
	("User-agent: *\nDisallow: /*.pdf$", "/files/a.pdf?x=1", True),
	("User-agent: *\nDisallow: /*.pdf$", "/files/a.html", True),
	("User-agent: *\nDisallow: /a*/b*c", "/a1/bxxc/d", False),
	("User-agent: *\nDisallow: /a*/b*c", "/a1/xxc", True),
	("User-agent: *\nDisallow: /ab*ab$", "/ab", True),
	("User-agent: *\nDisallow: /list$", "/list", False),
	("User-agent: *\nDisallow: /list$", "/lists", True),
	("\ufeffUser-agent: *\nDisallow: /", "/list", False),
	("User-agent: *\nDisallow: /files/\nAllow: /files/public/", "/files/public/a", True),
	("User-agent: *\nAllow: /\nDisallow: /files/", "/files/a", False),
	("User-agent: *\nDisallow: /a\nAllow: /a", "/a", True),
	("User-agent: *\nDisallow:", "/a", True),
	("User-agent: *\nDisallow: /\n\nUser-agent: DVB-TUNING\nDisallow: /private", "/a", True),
	("User-agent: *\nDisallow:\n\nUser-agent: dvb-tuning\nUser-agent: other\n\nDisallow: / # all of it", "/a", False),
	("User-agent: other\nDisallow: /", "/a", True),
	("User-agent: *\nDisallow: /?s=", "/?s=x", False),
	("User-agent: *\nDisallow: /caf\u00e9/%7Ex", "/caf%c3%a9/~x/a", False),
	("User-agent: *\r\nSitemap: https://h.example/s.xml\r\nDisallow: /a\r\n", "/a", False),
], ids=["star and end", "star and end, with a query", "star and end, other file", "two stars", "two stars, no match", "parts do not overlap",
	"end", "end, longer path", "byte order mark", "longest allows", "longest disallows", "as long: allowed", "nothing", "own group", "own group of two names",
	"group of another", "query", "percent-encoded", "line ends and other keys"])
def test_the_rules_of_robots_txt_as_rfc_9309_reads_them(robots, path, allowed):
	"""The same on every version of Python: "*" and "$" in a path, a byte order mark, the longest rule, the own group."""
	open_url, asked = opener({"https://h.example/robots.txt": robots.encode("utf-8"), "https://h.example" + path: b"body"})
	f = fetch.Fetcher(open_url=open_url, sleep=lambda s: None)
	if allowed:
		assert f.get("https://h.example" + path, 10) == b"body"
	else:
		with pytest.raises(fetch.NotAllowed, match="disallows"):
			f.get("https://h.example" + path, 10)
		assert len(asked) == 1


def test_a_robots_txt_of_many_stars_takes_no_time():
	start = time.perf_counter()
	assert fetch.Robots(b"User-agent: *\nDisallow: /" + b"*a" * 20000 + b"$").allows("https://h.example/" + "a" * 2000 + "b")
	assert time.perf_counter() - start < 0.5


def test_a_host_that_asks_for_a_very_long_wait_is_not_fetched():
	open_url, asked = opener({"https://d.example/robots.txt": b"User-agent: *\nCrawl-delay: 86400\n", "https://d.example/x": b"x"})
	slept = []
	with pytest.raises(fetch.NotAllowed, match="86400 seconds between two requests"):
		fetch.Fetcher(open_url=open_url, sleep=slept.append).get("https://d.example/x", 100)
	assert len(asked) == 1 and max(slept, default=0) <= fetch.MAX_CRAWL_DELAY


def test_the_time_limit_stops_a_server_that_keeps_sending_a_little():
	class Slow(FakeResponse):
		def read(self, n=-1):
			while True:
				time.sleep(0.01)
	start = time.perf_counter()
	with pytest.raises(fetch.TookTooLong, match="d.example took more than 0.1 seconds"):
		with fetch.time_limit(0.1, "d.example"):
			fetch.Fetcher(open_url=lambda request, timeout: Slow(), sleep=lambda s: None).get("https://d.example/x", 100)
	assert time.perf_counter() - start < 2
	with fetch.time_limit(0.05, "x"):
		pass
	time.sleep(0.1)  # no alarm after the block


def test_pdf_text_only_for_a_pdf():
	class Result:
		returncode, stdout = 0, "text".encode()
	calls = []
	assert fetch.pdf_text(b"%PDF-1.7 ...", run=lambda *a, **k: calls.append((a, k)) or Result()) == "text"
	assert calls[0][0][0][:2] == ["pdftotext", "-layout"] and calls[0][1]["timeout"] == fetch.PDFTOTEXT_TIMEOUT
	with pytest.raises(ValueError):
		fetch.pdf_text(b"<html>")


def test_every_source_has_terms_attribution_and_an_https_url():
	assert len({s.feed for s in sources.SOURCES}) == len(sources.SOURCES)
	assert len({s.country for s in sources.SOURCES}) >= 3 and {s.delivery for s in sources.SOURCES} == {"cable", "terrestrial", "atsc"}
	for s in sources.SOURCES:
		assert s.url.startswith("https://") and s.page.startswith("https://") and s.terms and s.attribution.startswith(("Source: ", "Contains Ofcom data"))
		assert 0 < s.limit <= 20 * 1024 * 1024
		assert s.name == f"{s.country.lower()}-{s.name.split('-', 1)[1]}" and s.feed == f"{common.FOLDERS[s.delivery]}/{s.name}.json"


# ---------------------------------------------------------------- guard

def lines_cz(n=None):
	lines = feed.unique(cz_ctu.parse(data("ctu-sample.csv"), Counter()))
	return lines[:n] if n else lines


def test_guard_accepts_the_same_and_refuses_a_collapse_growth_and_churn():
	old = lines_cz()
	assert len(old) >= guard.MIN_FOR_RATIO
	assert guard.check("f", old, old) == ""
	assert "fewer" in guard.check("f", old[: len(old) // 2], old)
	assert "no transponders" in guard.check("f", [], old)
	changed = [feed.Line(l.delivery, l.network, l.name, dict(l.values, centre_frequency=l.values["centre_frequency"] + 8000000))
		for l in old]
	assert "gone" in guard.check("f", changed, old)
	other_ids = [feed.Line(l.delivery, l.network, l.name, dict(l.values), (l.tsid or 0) + 1, l.nid) for l in old]
	assert "other values" in guard.check("f", other_ids, old)
	assert guard.check("f", changed, old, force=True, out=lambda s: None) == ""


def test_guard_baseline_and_small_feeds():
	old = lines_cz()
	assert "baseline" in guard.check("f", old[:-3], old[:-3], base={"transponders": len(old), "networks": 1})
	one = cables_be_voo.parse(data("voo-sample.txt", "r"), Counter())
	two = one + [feed.Line("cable", "BE-voo", "VOO", {"frequency": 338000, "symbol_rate": 6875000})]
	assert guard.check("f", two, one) == ""  # growth of a feed with one start frequency is no alarm


def test_baseline_section_is_written_next_to_other_sections(tmp_path):
	path = tmp_path / "b.json"
	path.write_text(json.dumps({"feeds": {"lyngsat.json": {"transponders": 1, "positions": 1}}}))
	guard.write_baseline({"cables/be-voo.json": one_voo()}, str(path), out=lambda s: None)
	doc = json.loads(path.read_text())
	assert doc["feeds"] and doc["networks"] == {"cables/be-voo.json": {"transponders": 1, "networks": 1}}


def one_voo():
	return cables_be_voo.parse(data("voo-sample.txt", "r"), Counter())


# ---------------------------------------------------------------- export


def test_export_writes_one_feed_per_source_and_the_zip(tmp_path, monkeypatch):
	raw = raw_dir(tmp_path, monkeypatch)
	out = tmp_path / "out"
	states = run.export(raw, str(out), baseline=None, generated="2026-12-14", out=lambda s: None)
	assert states == {s.feed: "new" for s in sources.WORKFLOW}
	for s in sources.WORKFLOW:
		header, lines = feed.read(str(out / s.feed))
		assert header["delivery"] == s.delivery and header["source_fetched"] == "2026-12-14T03:00:00Z"
		assert header["attribution"] == s.attribution and lines
	with zipfile.ZipFile(out / run.ZIP_NAME) as z:
		assert sorted(z.namelist()) == sorted(["index.json"] + [s.feed for s in sources.WORKFLOW])
	assert not (out / "refused.txt").exists()


def start_values():
	"""The feeds of curated/cables/start-values.json, all kept by hand."""
	with open(os.path.join(os.path.dirname(DATA), "..", "..", "curated", "cables", "start-values.json"), encoding="utf-8") as f:
		return {e["feed"] for e in json.load(f)["networks"]}


def test_the_sources_the_maintainers_deliver_are_not_fetched_by_the_workflow():
	"""ČTÚ, Ofcom, ACMA, Ziggo, RTRS and the TV Query of the FCC: delivered by the maintainers (inputs/feeds/<folder>/), never read by the
	workflow (no request, no warning every week). Teracom is fetched by the workflow."""
	assert {s.name for s in sources.MAINTAINERS} == {"cz-ctu", "gb-ofcom", "au-acma", "nl-ziggo", "ru-rtrs", "fr-arcom", "hr-hakom", "it-agcom", "si-rtvslo", "us-fcctvq",
		"be-rtbf", "lu-ilr", "tw-moda", "bg-vivacom", "by-beltelecom", "cy-cybc", "cy-dvbt2", "ge-comcom", "de-dittersdorf", "gr-fek", "id-komdigi", "vn-mst", "co-ane", "ax-artv", "za-icasa", "ls-lca", "na-cran", "rs-ratel", "fi-mpy", "md-idc", "tn-ont", "no-ntv", "ch-bakom", "zw-baz", "xk-ratel", "gi-freeview", "mx-ine",
		"at-karrernet", "be-telenetcompact", "ch-leucom", "de-barmstedt", "de-komro", "de-oschatz", "de-rkom", "de-vodafone", "fi-kaisanet", "hu-one", "nl-ziggoinuse", "ro-digi", "si-telemach"} | start_values()
		"be-rtbf", "lu-ilr", "tw-moda", "bg-vivacom", "by-beltelecom", "cy-cybc", "cy-dvbt2", "ge-comcom", "de-dittersdorf", "gr-fek", "id-komdigi", "vn-mst", "co-ane", "ax-artv", "za-icasa", "ls-lca", "na-cran", "rs-ratel", "fi-mpy", "md-idc", "tn-ont", "no-ntv", "ch-bakom", "zw-baz", "xk-ratel", "gi-freeview", "ir-ostaniha", "mt-mca", "mx-ine",
		"be-telenetcompact", "ch-leucom", "de-barmstedt", "de-komro", "de-oschatz", "de-rkom", "fi-kaisanet", "hu-one", "ro-digi", "si-telemach"} | start_values()
	assert not {s.name for s in sources.MAINTAINERS} & {s.name for s in sources.WORKFLOW}
	assert set(sources.WORKFLOW_FEEDS) | {s.feed for s in sources.MAINTAINERS} == set(sources.FEEDS)
	assert all(s.weight == (1.5 if s.delivery == "cable" else 2.0) for s in sources.MAINTAINERS)


def test_export_keeps_the_previous_feed_when_a_source_fails_or_is_refused(tmp_path, monkeypatch):
	first = tmp_path / "first"
	run.export(raw_dir(tmp_path / "a", monkeypatch), str(first), generated="2026-12-13", out=lambda s: None)
	raw = raw_dir(tmp_path / "b", monkeypatch, missing=("be-telenet",))
	with open(os.path.join(raw, "fi-traficom.json"), "wb") as f:  # half the list: a collapse
		doc = json.loads(data("traficom-sample.json"))
		doc["value"] = doc["value"][: len(doc["value"]) // 2]
		f.write(json.dumps(doc).encode("utf-8"))
	with open(os.path.join(raw, "de-dvbt2hd.pdf"), "wb") as f:  # a layout the parser does not know
		f.write(b"DVB-T2 Standort- und Kanalbersicht\n")
	out = tmp_path / "second"
	notes = []
	states = run.export(raw, str(out), previous=str(first / run.ZIP_NAME), generated="2026-12-14", out=notes.append)
	assert states["cables/be-telenet.json"] == "kept"  # not fetched: a warning, the previous feed stays
	assert states["terrestrial/fi-traficom.json"] == "kept" and states["terrestrial/de-dvbt2hd.json"] == "kept"
	assert states["terrestrial/sk-teleoff.json"] == "new"
	refused = (out / "refused.txt").read_text()
	assert "terrestrial/fi-traficom.json" in refused and "terrestrial/de-dvbt2hd.json" in refused and "telenet" not in refused
	assert "telenet" in (out / "alerts.txt").read_text()
	assert (out / "terrestrial" / "fi-traficom.json").read_text() == (first / "terrestrial" / "fi-traficom.json").read_text()


def one_source(tmp_path, monkeypatch, name, parse, **changes):
	"""A workflow of one source, whose parser is parse, and its raw folder."""
	s = dataclasses.replace(sources.BY_NAME[name], parse=parse, **changes)
	monkeypatch.setattr(sources, "WORKFLOW", (s,))
	monkeypatch.setattr(sources, "WORKFLOW_FEEDS", (s.feed,))
	monkeypatch.setattr(run.fetching, "pdf_text", lambda b: b.decode("utf-8"))
	raw = tmp_path / "raw"
	raw.mkdir(exist_ok=True)
	(raw / s.raw).write_bytes(b"x")
	(raw / "index.json").write_text(json.dumps({"sources": {name: {"url": s.url, "fetched": "2026-12-14T03:00:00Z"}}}))
	return s, str(raw)


def cable_lines(frequencies, symbol_rate=6900):
	return [feed.make_line("cable", "AT", "Net", common.cable_values(khz, symbol_rate, 256)) for khz in frequencies]


def test_a_value_the_feed_can_not_hold_leaves_only_its_own_feed_out(tmp_path, monkeypatch):
	raw = raw_dir(tmp_path, monkeypatch)
	with open(os.path.join(raw, "at-kabelplus.pdf"), "rb") as f:
		text = f.read().decode("utf-8")
	assert "Symbolrate 6.900" in text
	with open(os.path.join(raw, "at-kabelplus.pdf"), "wb") as f:
		f.write(text.replace("Symbolrate 6.900", "Symbolrate 9.900").encode("utf-8"))
	out = tmp_path / "out"
	states = run.export(raw, str(out), baseline=None, out=lambda s: None)
	assert states.pop("cables/at-kabelplus.json") == "none" and set(states.values()) == {"new"}
	assert "at-kabelplus.json: not understood" in (out / "refused.txt").read_text() and (out / run.ZIP_NAME).exists()


def test_a_list_without_lines_is_not_understood_also_with_force(tmp_path, monkeypatch):
	s, raw = one_source(tmp_path, monkeypatch, "at-kabelplus", lambda text, stats: [])
	assert run.export(raw, str(tmp_path / "out"), force=True, out=lambda s: None) == {s.feed: "none"}
	assert "no lines" in (tmp_path / "out" / "refused.txt").read_text()
	assert "no transponders" in guard.check("f", [], cable_lines([298000]), force=True, out=lambda s: None)


@pytest.mark.parametrize("khz", [41000, 46000, 1006500, 1050000])
def test_a_cable_line_outside_the_band_is_left_out_whatever_the_parser_does(tmp_path, monkeypatch, khz):
	s, raw = one_source(tmp_path, monkeypatch, "at-kabelplus", lambda text, stats: cable_lines([47000, khz, 298000, khz, 998000]))
	lines, stats = run.parse_source(s, raw)
	assert [l.frequency for l in lines] == [47000, 298000, 998000] and stats[f"lines left out: outside {checks.limits_text(checks.CABLE)}"] == 2
	assert [(l.frequency, l.status) for l in stats.rest] == [(khz, "implausible")]


def test_a_parser_that_takes_too_long_leaves_only_its_own_feed_out(tmp_path, monkeypatch):
	s, raw = one_source(tmp_path, monkeypatch, "at-kabelplus", lambda text, stats: time.sleep(60))
	monkeypatch.setattr(run, "PARSE_TIME", 0.2)
	assert run.export(raw, str(tmp_path / "out"), out=lambda s: None) == {s.feed: "none"}
	assert "took more than 0.2 seconds" in (tmp_path / "out" / "refused.txt").read_text()


@pytest.mark.parametrize("complete, rows, state", [(False, 5, "new"), (False, 6, "none"), (True, 1, "new"), (True, 2, "none")])
def test_rows_that_are_not_understood_are_reported_and_too_many_refuse_the_feed(tmp_path, monkeypatch, complete, rows, state):
	def parse(text, stats):
		stats[common.NOT_UNDERSTOOD] += rows
		stats["something else"] += 3
		return cable_lines(range(110000, 910000, 8000))  # 100 lines
	s, raw = one_source(tmp_path, monkeypatch, "at-kabelplus", parse, complete=complete)
	out = tmp_path / "out"
	assert run.export(raw, str(out), out=lambda s: None) == {s.feed: state}
	entry = json.loads((out / "index.json").read_text())["feeds"][s.feed]
	assert entry["counts"] == {common.NOT_UNDERSTOOD: rows, "something else": 3}
	assert f"{rows} rows not understood" in (out / ("alerts.txt" if state == "new" else "refused.txt")).read_text()
	assert f"{rows} rows not understood" in entry["note"]
	assert run.export(raw, str(tmp_path / "forced"), force=True, out=lambda s: None) == {s.feed: "new"}


def test_a_run_that_is_stopped_keeps_the_sources_it_has(tmp_path, monkeypatch):
	"""The step is stopped at the third source: the export takes the two of before (their week is used up)."""
	names = ("be-telenet", "at-magenta", "be-voo")
	monkeypatch.setattr(sources, "WORKFLOW", tuple(sources.BY_NAME[n] for n in names))
	files = samples()

	class Fetcher:
		def get(self, url, limit, robots=True):
			for s in sources.WORKFLOW:
				if s.url == url and s.name != "be-voo":
					return data(files[s.name])
			raise KeyboardInterrupt
	raw, out = tmp_path / "raw", tmp_path / "out"
	with pytest.raises(KeyboardInterrupt):
		run.fetch(str(raw), fetcher=Fetcher(), out_print=lambda s: None)
	assert set(json.loads((raw / run.REQUESTS).read_text())["sources"]) == set(names)
	monkeypatch.setattr(run.fetching, "pdf_text", lambda b: b.decode("utf-8"))
	states = run.export(str(raw), str(out), out=lambda s: None)
	assert states == {"cables/be-telenet.json": "new", "cables/at-magenta.json": "new", "cables/be-voo.json": "none"}
	assert "be-voo" in (out / "alerts.txt").read_text() and (out / run.ZIP_NAME).exists()
	assert feed.read(str(out / "cables" / "at-magenta.json"))[0].get("source_fetched")  # index.json was there already


def test_a_slow_source_does_not_cost_the_others_their_week(tmp_path, monkeypatch):
	names = ("be-telenet", "at-magenta", "be-voo")
	monkeypatch.setattr(sources, "WORKFLOW", tuple(sources.BY_NAME[n] for n in names))
	monkeypatch.setattr(run, "SOURCE_TIME", 0.1)

	class Fetcher:
		def get(self, url, limit, robots=True):
			if url == sources.BY_NAME["be-telenet"].url:
				time.sleep(5)
			return b"data"
	index = run.fetch(str(tmp_path / "a"), fetcher=Fetcher(), out_print=lambda s: None)["sources"]
	assert "took more than 0.1 seconds" in index["be-telenet"]["error"] and index["be-voo"]["bytes"] == 4
	# no time left for the last two: they are not asked, so the next run may ask them
	monkeypatch.setattr(run, "RUN_TIME", 0.05)
	index = run.fetch(str(tmp_path / "b"), fetcher=Fetcher(), out_print=lambda s: None)["sources"]
	assert "error" in index["be-telenet"] and "no time left" in index["at-magenta"]["skipped"] and "no time left" in index["be-voo"]["skipped"]
	assert set(json.loads((tmp_path / "b" / run.REQUESTS).read_text())["sources"]) == {"be-telenet"}


def test_the_previous_zip_is_not_trusted(tmp_path, monkeypatch):
	bad = tmp_path / "prev.zip"
	with zipfile.ZipFile(bad, "w") as z:
		z.writestr("terrestrial/fi-traficom.json", '{"format": "dvb-tuning-network-feed", "version": 1}')
		z.writestr("terrestrial/cz-ctu.json", '{"format": "dvb-tuning-network-feed", "version": 1}')  # not the workflow's
		z.writestr("terrestrial/../../evil.json", "{}")
		z.writestr("terrestrial/other.json", "{}")
	notes = []
	assert run.read_zip(str(bad), notes.append) == {}
	assert any("not readable" in n for n in notes)


def test_fetch_writes_the_files_and_reports_failures(tmp_path):
	pages = {"https://www.dvb-t2hd.de/robots.txt": b"User-agent: *\nDisallow: /cgi-bin\n",
		"https://www.dvb-t2hd.de/downloads": b'<a href="/files/2/DVB-T2_Standort-_und_Kanaluebersicht_2026.pdf">',
		"https://www.dvb-t2hd.de/files/2/DVB-T2_Standort-_und_Kanaluebersicht_2026.pdf": b"%PDF-1.4 x",
		"https://opendata.traficom.fi/robots.txt": b"User-agent: *\nDisallow: /", }
	open_url, asked = opener(pages)
	f = fetch.Fetcher(open_url=open_url, sleep=lambda s: None)
	index = run.fetch(str(tmp_path), fetcher=f, only={"de-dvbt2hd", "fi-traficom", "cz-ctu"}, out_print=lambda s: None)
	assert index["sources"]["de-dvbt2hd"]["bytes"] == 10 and (tmp_path / "de-dvbt2hd.pdf").read_bytes() == b"%PDF-1.4 x"
	assert "robots.txt disallows" in index["sources"]["fi-traficom"]["error"]
	assert not any(u.startswith("https://opendata.traficom.fi/api") for u, _ in asked)
	# a source the maintainers deliver is never asked, not even its robots.txt
	assert "cz-ctu" not in index["sources"] and not any("ctu.gov.cz" in u for u, _ in asked)


def test_fetch_takes_every_file_of_a_multi_source_or_none(tmp_path):
	s = sources.BY_NAME["es-mtdfp"]
	base = "https://digital.gob.es/content/dam/portal-mtdfp/x/tdestatal/"
	page = '<a href="/content/dam/portal-mtdfp/x/tdestatal/a1.ods"><a href="/content/dam/portal-mtdfp/x/tdestatal/b1.ods">'.encode()
	pages = {"https://digital.gob.es/robots.txt": b"User-agent: *\nDisallow: /search\n", s.url: page,
		base + "a1.ods": b"PK a", base + "b1.ods": b"PK b"}
	open_url, asked = opener(pages)
	index = run.fetch(str(tmp_path / "ok"), fetcher=fetch.Fetcher(open_url=open_url, sleep=lambda s: None), only={"es-mtdfp"},
		out_print=lambda s: None)
	entry = index["sources"]["es-mtdfp"]
	assert sorted(entry["files"]) == ["a1.ods", "b1.ods"] and entry["bytes"] == 8
	assert (tmp_path / "ok" / "es-mtdfp" / "b1.ods").read_bytes() == b"PK b"
	del pages[base + "b1.ods"]  # one file missing: none of them is written, the source is reported
	open_url, asked = opener(pages)
	index = run.fetch(str(tmp_path / "part"), fetcher=fetch.Fetcher(open_url=open_url, sleep=lambda s: None), only={"es-mtdfp"},
		out_print=lambda s: None)
	assert index["sources"]["es-mtdfp"]["error"] == "HTTP 404" and not (tmp_path / "part" / "es-mtdfp").exists()


# ---------------------------------------------------------------- unpacking for the results run

def test_unpack_takes_only_the_feeds_the_reader_accepts(tmp_path, monkeypatch):
	out = tmp_path / "out"
	run.export(raw_dir(tmp_path, monkeypatch), str(out), generated="2026-12-14", out=lambda s: None)
	zpath = tmp_path / "feeds.zip"
	with zipfile.ZipFile(out / run.ZIP_NAME) as z, zipfile.ZipFile(zpath, "w") as w:
		for n in z.namelist():
			w.writestr(n, z.read(n))
		w.writestr("cables/evil.json", "{}")
		w.writestr("../x.json", "{}")
	folder = tmp_path / "unpacked"
	assert run.unpack(str(zpath), str(folder), out=lambda s: None) == len(sources.WORKFLOW)
	assert sorted(str(p.relative_to(folder)) for p in folder.rglob("*.json")) == sorted(sources.WORKFLOW_FEEDS)
	found = run.read_folder(str(folder), "cable")
	assert [p for p, _, _ in found] == [s.feed for s in sources.WORKFLOW if s.delivery == "cable"]
	assert run.read_folder(None) == [] and run.read_folder(str(tmp_path / "none")) == []


def maintainers_feed(folder, name, source=None, delivery="terrestrial"):
	"""A feed of the maintainers in folder (inputs/feeds/): inputs/feeds/terrestrial/<name>.json."""
	path = folder / "terrestrial" / f"{name}.json"
	path.parent.mkdir(parents=True, exist_ok=True)
	country = name[:2].upper()
	feed.write(str(path), [feed.Line(delivery, f"{country}-site", "Site", {"centre_frequency": 474000000, "bandwidth": 0})
		if delivery == "terrestrial" else feed.Line("cable", f"{country}-site", "Site", {"frequency": 474000, "symbol_rate": 6900000})],
		source or name, delivery, "2026-12-16", source_fetched="2026-12-16T00:34:32Z", attribution="Source: x")
	return path


def test_unpack_reads_the_feeds_of_the_maintainers_next_to_the_workflow_ones(tmp_path, monkeypatch):
	"""One folder with every feed: the workflow's zip and inputs/feeds/<type>/ of the maintainers, read the same way
	(only the names of the registry, plain files, the strict reader, their own source name and delivery)."""
	out = tmp_path / "out"
	run.export(raw_dir(tmp_path, monkeypatch), str(out), generated="2026-12-14", out=lambda s: None)
	mine = tmp_path / "inputs" / "feeds"
	maintainers_feed(mine, "cz-ctu")
	maintainers_feed(mine, "se-teracom")  # a start feed of a source the workflow fetches again: the workflow's counts
	maintainers_feed(mine, "gb-ofcom", source="cz-ctu")  # another source name: left out
	maintainers_feed(mine, "xx-other")  # not in the registry: not read
	(mine / "terrestrial" / "fi-traficom.json").write_text("{}")  # the workflow's feed: only from the zip
	notes = []
	folder = tmp_path / "unpacked"
	n = run.unpack(str(out / run.ZIP_NAME), str(folder), out=notes.append, maintainers=str(mine))
	assert n == len(sources.WORKFLOW) + 1
	assert any("gb-ofcom" in x and "left out" in x for x in notes)
	found = [p for p, _, _ in run.read_folder(str(folder), "terrestrial")]
	assert "terrestrial/cz-ctu.json" in found and "terrestrial/se-teracom.json" in found and "terrestrial/gb-ofcom.json" not in found
	assert found.count("terrestrial/se-teracom.json") == 1
	header, lines = feed.read(str(folder / "terrestrial" / "se-teracom.json"))
	assert header["source_fetched"] == "2026-12-14T03:00:00Z" and len(lines) > 1  # the workflow's, not the start feed
	assert found == [s.feed for s in sources.SOURCES if s.feed in found]  # the order of the registry
	header, lines = feed.read(str(folder / "terrestrial" / "cz-ctu.json"))
	assert header["source_fetched"] == "2026-12-16T00:34:32Z" and len(lines) == 1
	# no zip of the workflow yet: only the maintainers' feeds
	only = tmp_path / "only"
	assert run.unpack(None, str(only), out=lambda s: None, maintainers=str(mine)) == 1
	assert not (only / "terrestrial" / "se-teracom.json").exists()
	# a link is not read
	link = tmp_path / "links" / "terrestrial"
	link.mkdir(parents=True)
	os.symlink(mine / "terrestrial" / "cz-ctu.json", link / "cz-ctu.json")
	assert run.read_maintainers(str(tmp_path / "links"), out=notes.append) == {}


def test_the_unpack_command_takes_a_missing_zip_and_the_maintainers_folder(tmp_path):
	import subprocess
	import sys
	root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	mine = tmp_path / "feeds"
	maintainers_feed(mine, "cz-ctu")
	r = subprocess.run([sys.executable, os.path.join(root, "scripts", "cables-terrestrial", "sources.py"), "unpack", "-",
		str(tmp_path / "out"), "--maintainers", str(mine)], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert "1 cable/terrestrial feeds" in r.stdout and (tmp_path / "out" / "terrestrial" / "cz-ctu.json").exists()


def test_a_feed_in_the_zip_that_can_not_be_read_stops_the_unpacking(tmp_path, monkeypatch, capsys):
	"""Without it the lists would be made without that source and lose its lines after the days of the retention. For the
	weekly run, which only compares with the zip of before, it stays a warning."""
	import subprocess
	import sys
	out = tmp_path / "out"
	run.export(raw_dir(tmp_path, monkeypatch), str(out), generated="2026-12-14", out=lambda s: None)
	bad, broken = tmp_path / "bad.zip", next(s.feed for s in sources.WORKFLOW if s.delivery == "cable")
	with zipfile.ZipFile(out / run.ZIP_NAME) as z, zipfile.ZipFile(bad, "w") as w:
		for n in z.namelist():
			w.writestr(n, z.read(n).replace(b'"format"', b'"former"', 1) if n == broken else z.read(n))
	with pytest.raises(ValueError, match=f"1 feeds .*{broken}"):
		run.unpack(str(bad), str(tmp_path / "unpacked"))
	assert not (tmp_path / "unpacked").exists()
	assert broken not in run.read_zip(str(bad), out=lambda s: None)
	(tmp_path / "no.zip").write_text("<html>")
	root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
	for name in ("bad.zip", "no.zip"):
		r = subprocess.run([sys.executable, os.path.join(root, "scripts", "cables-terrestrial", "sources.py"), "unpack",
			str(tmp_path / name), str(tmp_path / "u")], capture_output=True, text=True)
		assert r.returncode == 1 and r.stderr.startswith("::error::1 feeds"), r.stderr


def test_summary_is_a_table_without_workflow_commands(tmp_path):
	import importlib.util
	spec = importlib.util.spec_from_file_location("cts", os.path.join(os.path.dirname(DATA), "..", "..", "scripts",
		"cables-terrestrial",
		"sources.py"))
	script = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(script)
	path = tmp_path / "index.json"
	path.write_text(json.dumps({"feeds": {"cables/be-voo.json": {"state": "kept", "note": "refused: ::error::x | y"}}}))
	text = script.summary(str(path))
	assert "::" not in text and text.splitlines()[2].startswith("| cables/be-voo.json | kept |") and "<details>" not in text
	path.write_text(json.dumps({"feeds": {"cables/be-voo.json": {"state": "new", "counts": {"rows not understood": 2, "x ::error::": 1}}}}))
	text = script.summary(str(path))
	assert "- cables/be-voo.json: 2 rows not understood; 1 x " in text and "::" not in text


# ---------------------------------------------------------------- voting (off until switched on)

from dvbgen import networks as nw  # noqa: E402
from dvbgen.combine import Config  # noqa: E402
from dvbgen.model import CableTransponder, Observation, TerrestrialTransponder  # noqa: E402
from dvbgen.official import common, vote  # noqa: E402


def test_the_setting_is_off_by_default_and_on_only_when_set():
	assert vote.voting({}) is False and vote.voting({vote.SETTING: "off"}) is False and vote.voting({vote.SETTING: ""}) is False
	assert vote.voting({vote.SETTING: "on"}) is True and vote.voting({vote.SETTING: " ON "}) is True
	results = open(os.path.join(os.path.dirname(DATA), "..", "..", ".github", "workflows", "results.yml"), encoding="utf-8").read()
	assert "CABLES_TERRESTRIAL_FEEDS_VOTE: ${{ vars.CABLES_TERRESTRIAL_FEEDS_VOTE || 'off' }}" in results


def test_weights_official_terrestrial_lists_2_cable_providers_1_5():
	assert common.WEIGHTS == {"terrestrial": 2.0, "cable": 1.5, "atsc": 2.0}
	for s in sources.SOURCES:
		assert s.weight == (1.5 if s.delivery == "cable" else 2.0)
		# the scan instructions of Magenta, Play, Telenet, VOO and Ziggo and curated/cables/start-values.json give start values; the other
		# cable sources full lists
		assert s.start_values == (s.name in ("at-magenta", "be-telenet", "be-telenetcompact", "be-voo", "ch-leucom", "hu-one", "hu-tarr", "nl-ziggo", "pl-play", "ro-digi", "si-telemach") or s.name in start_values())


def obs(source, network, name, tp, delivery="terrestrial"):
	return Observation(source=source, position=0, satellite=name, transponder=tp, delivery=delivery, network=network)


def t(mhz, **kw):
	return TerrestrialTransponder(centre_frequency=mhz * 1000000, **kw)


def combiner(delivery):
	return lambda found, cfg: nw.combine(found, delivery, cfg)


def test_a_feed_confirms_and_adds_and_votes_on_what_it_states_but_removes_nothing():
	found = [obs("oe-alliance", "CZ-praha", "Praha (Europe DVB-T2)", t(514, bandwidth=0, constellation=2, system=1)),
		obs("oe-alliance", "CZ-praha", "Praha (Europe DVB-T2)", t(538, bandwidth=0, constellation=2)),
		obs("oe-alliance", "CZ-praha", "Praha (Europe DVB-T2)", t(602, bandwidth=1, constellation=2))]
	config = Config(weights={"oe-alliance": 1.5})
	base = nw.combine(found, "terrestrial", config)
	lines = [feed.Line("terrestrial", "CZ-praha", "Praha", common.terrestrial_values(channel=26)),  # 514: the same
		feed.Line("terrestrial", "CZ-praha", "Praha", common.terrestrial_values(channel=29, system=1)),  # 538: DVB-T2, not auto
		feed.Line("terrestrial", "CZ-praha", "Praha", common.terrestrial_values(channel=49)),  # 698: new
		feed.Line("terrestrial", "CZ-praha", "Praha", common.terrestrial_values(channel=37)),  # 602: 8 MHz, not 7
		feed.Line("terrestrial", "CZ-brno", "Brno", common.terrestrial_values(channel=40))]  # a new network
	previews, extra, weights = vote.plan(found, base, [("terrestrial/cz-ctu.json", {"source": "cz-ctu"}, lines)],
		"terrestrial", config, combiner("terrestrial"))
	d = previews[0]["difference"]
	assert previews[0]["may_vote"] and weights == {"cz-ctu": 2.0}
	# 698 and Brno added; 538 gets DVB-T2 and 602 8 MHz (the feed weighs 2, oe-alliance 1.5)
	assert (d["added"], d["removed"], d["changed"], d["renamed"]) == (2, 0, 2, 0)
	assert d["networks"]["CZ-praha"] == {"added": 1, "removed": 0, "merged": 0, "changed": 2, "name": None}
	# the values the feed does not state are no vote: copied from the output only for the grouping
	praha = {o.transponder.centre_frequency // 1000000: o for o in extra if o.network == "CZ-praha"}
	assert praha[514].transponder.constellation == 2 and {"constellation", "system"} <= set(praha[514].unstated)
	assert "system" not in praha[538].unstated and praha[698].transponder.constellation == 3  # new: auto
	assert set(praha[514].unstated).isdisjoint({"centre_frequency", "bandwidth"})
	assert all(o.satellite == "Praha (Europe DVB-T2)" for o in extra if o.network == "CZ-praha")  # no new name
	voted = nw.combine(found + extra, "terrestrial", Config(weights={"oe-alliance": 1.5, **weights}))
	assert vote.difference(base.networks, voted.networks)["removed"] == 0
	tps = [tp for n in voted.networks if n.key == "CZ-praha" for tp in n.transponders]
	assert [(tp.centre_frequency // 1000000, tp.bandwidth, tp.system) for tp in tps] == [(514, 0, 1), (538, 0, 1), (602, 0, -1),
		(698, 0, -1)]
	assert base.networks[0].transponders[0] == tps[0]  # confirmed as it was


def without(gone):
	"""combine() of plan(): as the real one, but with the feed the lines for which gone(transponder) is true are not in the result."""
	def combine(found, cfg):
		delivery = found[0].delivery
		result = nw.combine(found, delivery, cfg)
		if any(o.source in sources.BY_NAME for o in found):
			for n in result.networks:
				n.transponders = [tp for tp in n.transponders if not gone(tp)]
		return result
	return combine


def test_a_cable_line_that_becomes_one_with_the_official_line_is_merged_and_the_feed_votes():
	"""The open list has a frequency twice, with another QAM; the provider gives one. The real vote makes one line of them: the frequency stays."""
	cable = [obs("oe-alliance", "FI-elisa", "Elisa", CableTransponder(khz, 6900000, modulation=m), "cable") for khz, m in ((154000, 4), (154000, 5), (162000, 5))]
	cable.append(obs("dtv-scan-tables", "FI-elisa", "Elisa", CableTransponder(154000, 6900000, modulation=5), "cable"))
	config = Config(weights={"oe-alliance": 1.5, "dtv-scan-tables": 1})
	base = nw.combine(cable, "cable", config)
	assert len(base.networks[0].transponders) == 3
	lines = [feed.Line("cable", "FI-elisa", "Elisa", common.cable_values(154000, 6900, 256))]
	previews, extra, weights = vote.plan(cable, base, [("cables/fi-elisa.json", {"source": "fi-elisa"}, lines)], "cable", config, combiner("cable"))
	d = previews[0]["difference"]
	assert (d["added"], d["removed"], d["merged"], d["changed"]) == (0, 0, 1, 0) and previews[0]["may_vote"] and extra and weights
	assert d["networks"] == {"FI-elisa": {"added": 0, "removed": 0, "merged": 1, "changed": 0, "name": None}}
	assert vote.numbers(previews[0], True)["changes"]["merged"] == 1 and vote.why_not(previews[0], True) is None
	voted = nw.combine(cable + extra, "cable", Config(weights={**config.weights, **weights}, kinds={"fi-elisa": vote.KIND}))
	assert [(tp.frequency, tp.modulation) for tp in voted.networks[0].transponders] == [(154000, 5), (162000, 5)]
	assert vote.difference(base.networks, voted.networks)["removed"] == 0  # the check of all feeds together (dvbgen/__main__.py)
	text = "\n".join(vote.markdown("cable", previews, voted.networks, True))
	assert "| +0 / −0 / ≠0 (0), 1 merged |" in text and "would remove" not in text


@pytest.mark.parametrize("gone", [lambda tp: tp.frequency == 338000, lambda tp: tp.symbol_rate == 6900000],
	ids=["a frequency", "a symbol rate of a frequency that stays"])
def test_a_feed_whose_vote_would_take_a_cable_line_out_does_not_vote(gone):
	cable = [obs("oe-alliance", "BE-voo", "VOO", CableTransponder(khz, rate, modulation=3), "cable")
		for khz, rate in ((330000, 6875000), (330000, 6900000), (338000, 6875000))]
	config = Config(weights={"oe-alliance": 1.5})
	base = nw.combine(cable, "cable", config)
	lines = [feed.Line("cable", "BE-voo", "VOO", common.cable_values(330000, 6875, 64))]
	previews, extra, weights = vote.plan(cable, base, [("cables/be-voo.json", {"source": "be-voo"}, lines)], "cable", config, without(gone))
	d = previews[0]["difference"]
	assert (d["removed"], d["merged"]) == (1, 0) and not previews[0]["may_vote"] and not extra and not weights
	text = "\n".join(vote.markdown("cable", previews, base.networks, False))
	assert "+0 / −1 / ≠0 (0) — would remove lines: does not vote" in text


@pytest.mark.parametrize("first, second", [({"system": 0}, {"system": 1}), ({"system": 1, "plp_id": 0}, {"system": 1, "plp_id": 1})], ids=["DVB-T and DVB-T2", "two PLPs"])
def test_two_terrestrial_lines_of_one_frequency_are_never_merged(first, second):
	"""Both are on the air: one of them less is a line less, whatever is left on the frequency."""
	found = [obs("oe-alliance", "CZ-praha", "Praha", t(514, bandwidth=0, **kw)) for kw in (first, second)]
	config = Config(weights={"oe-alliance": 1.5})
	base = nw.combine(found, "terrestrial", config)
	assert len(base.networks[0].transponders) == 2
	lines = [feed.Line("terrestrial", "CZ-praha", "Praha", common.terrestrial_values(channel=26, system=second["system"]))]
	previews, extra, _ = vote.plan(found, base, [("terrestrial/cz-ctu.json", {"source": "cz-ctu"}, lines)], "terrestrial", config,
		without(lambda tp: all(getattr(tp, k) == v for k, v in first.items())))
	d = previews[0]["difference"]
	assert (d["removed"], d["merged"]) == (1, 0) and not previews[0]["may_vote"] and not extra


def test_the_command_line_reports_the_feeds_and_lets_them_vote_only_when_switched_on(tmp_path, monkeypatch):
	from dvbgen.__main__ import main
	src = tmp_path / "terrestrial.xml"
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n\t<terrestrial name="Praha" flags="5" countrycode="CZE">\n'
		'\t\t<transponder centre_frequency="514000000" bandwidth="0" />\n\t</terrestrial>\n</locations>\n', encoding="utf-8")
	(tmp_path / "feeds" / "terrestrial").mkdir(parents=True)
	lines = [feed.Line("terrestrial", "CZ-praha", "Praha", common.terrestrial_values(channel=26)),
		feed.Line("terrestrial", "CZ-praha", "Praha", common.terrestrial_values(channel=30))]
	feed.write(str(tmp_path / "feeds" / "terrestrial" / "cz-ctu.json"), lines, "cz-ctu", "terrestrial", "2026-12-17",
		attribution="Source: ČTÚ (Český telekomunikační úřad)")
	outputs = {}
	for setting in ("off", "on"):
		monkeypatch.setenv(vote.SETTING, setting)
		out, report = tmp_path / f"{setting}.xml", tmp_path / f"{setting}.md"
		assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={src}:1.5",
			"--feeds", str(tmp_path / "feeds"), "--out", str(out), "--report", str(report),
			"--per-source", str(tmp_path / setting / "sources" / "terrestrial")]) == 0
		outputs[setting] = (out.read_text(), report.read_text())
	monkeypatch.delenv(vote.SETTING)
	plain = tmp_path / "plain.xml"
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={src}:1.5",
		"--out", str(plain), "--report", str(tmp_path / "plain.md")]) == 0
	strip = lambda x: "\n".join(l for l in x.splitlines() if "File created" not in l)  # noqa: E731
	assert strip(outputs["off"][0]) == strip(plain.read_text())  # off: the output is the same as without the feeds
	assert "546000000" in outputs["on"][0] and "514000000" in outputs["on"][0]  # on: channel 30 added, 26 kept
	assert "they do not vote yet" in outputs["off"][1] and "| cz-ctu (maintainers) |" in outputs["off"][1]
	assert "+1 / −0 / ≠0 (0)" in outputs["off"][1]
	assert "they vote (setting CABLES_TERRESTRIAL_FEEDS_VOTE on)" in outputs["on"][1]
	assert "Source: ČTÚ" in outputs["off"][1]
	# a feed that votes gets its own file in sources/terrestrial/ (with its terms and attribution), as the open sources
	assert not (tmp_path / "off" / "sources" / "terrestrial" / "cz-ctu.xml").exists()
	own = (tmp_path / "on" / "sources" / "terrestrial" / "cz-ctu.xml").read_text()
	assert "546000000" in own and "514000000" in own and "Source: ČTÚ" in own  # both channels of the feed
	assert "sources/terrestrial/cz-ctu.xml" in outputs["on"][1] and "feed terrestrial/cz-ctu.json of the maintainers" in outputs["on"][1]


DVB_T = dict(bandwidth=0, constellation=2, code_rate_hp=2, code_rate_lp=1, guard_interval=3, transmission_mode=1,
	hierarchy_information=0, inversion=0, system=0)  # 64-QAM, 2/3, 1/4... 8k, no hierarchy: the values of a DVB-T line
SYSTEM_FIELDS = ("constellation", "code_rate_hp", "code_rate_lp", "guard_interval", "transmission_mode", "hierarchy_information")


def test_a_feed_that_names_another_system_takes_no_values_of_that_system_from_the_output():
	"""The output has DVB-T with its values, the feed says DVB-T2: the values that belong to a
	system (modulation, code rates, guard interval, transmission mode, hierarchy) are not taken from the DVB-T line but
	stay "auto", unless the feed states them; the others (inversion) are still taken. The same system, or a line of
	"DVB-T/T2" in the output, keeps the rule of before: every unstated value is taken."""
	output = {"SK-a": nw.Network("SK-a", "A", "SVK", 5, [t(506, **DVB_T), t(514, **DVB_T), t(522, **{**DVB_T, "system": -1})])}
	lines = [feed.Line("terrestrial", "SK-a", "A", {**common.terrestrial_values(channel=25), "system": 1}),  # 506: T2
		feed.Line("terrestrial", "SK-a", "A", {**common.terrestrial_values(channel=26), "system": 1, "constellation": 3,
			"guard_interval": 6}),  # 514: T2 with values of its own
		feed.Line("terrestrial", "SK-a", "A", {**common.terrestrial_values(channel=27), "system": 1}),  # 522: T/T2 there
		feed.Line("terrestrial", "SK-a", "A", {**common.terrestrial_values(channel=25), "system": 0, "plp_id": 0})]
	got = [o.transponder for o in vote.observations("sk-teleoff", lines, "terrestrial", output)]
	auto = TerrestrialTransponder(0)
	assert all(getattr(got[0], k) == getattr(auto, k) for k in SYSTEM_FIELDS)
	assert (got[0].system, got[0].inversion, got[0].bandwidth) == (1, 0, 0)
	assert (got[1].constellation, got[1].guard_interval, got[1].code_rate_hp, got[1].transmission_mode) == (3, 6, 5, 2)
	assert all(getattr(got[2], k) == DVB_T[k] for k in SYSTEM_FIELDS) and got[2].system == 1
	assert all(getattr(got[3], k) == DVB_T[k] for k in SYSTEM_FIELDS) and got[3].system == 0  # the same system


def test_values_of_another_system_go_to_auto_and_the_provenance_does_not_name_the_feed_for_them(tmp_path, monkeypatch):
	from dvbgen.__main__ import main
	src = tmp_path / "terrestrial.xml"
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n\t<terrestrial name="Kosice" flags="5" countrycode="SVK">\n'
		'\t\t<transponder centre_frequency="506000000" bandwidth="0" constellation="2" code_rate_hp="2" code_rate_lp="1" '
		'guard_interval="3" transmission_mode="1" hierarchy_information="0" inversion="0" system="0" />\n'
		'\t</terrestrial>\n</locations>\n', encoding="utf-8")
	(tmp_path / "feeds" / "terrestrial").mkdir(parents=True)
	lines = [feed.Line("terrestrial", "SK-kosice", "Kosice", {**common.terrestrial_values(channel=25), "system": 1})]
	feed.write(str(tmp_path / "feeds" / "terrestrial" / "sk-teleoff.json"), lines, "sk-teleoff", "terrestrial", "2026-12-17",
		attribution="Source: teleoff")
	monkeypatch.setenv(vote.SETTING, "on")
	out, prov = tmp_path / "out.xml", tmp_path / "terrestrial-provenance.json"
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={src}:1.5",
		"--feeds", str(tmp_path / "feeds"), "--out", str(out), "--report", str(tmp_path / "r.md"),
		"--provenance", str(prov)]) == 0
	tp = nw.read_output(str(out), "terrestrial")[0].transponders[0]
	auto = TerrestrialTransponder(0)
	assert tp.system == 1 and all(getattr(tp, k) == getattr(auto, k) for k in SYSTEM_FIELDS)
	fields = json.loads(prov.read_text())[0]["fields"]
	assert fields["system"] == ["sk-teleoff"] and fields["centre_frequency"] == ["oe-alliance", "sk-teleoff"]
	assert all("sk-teleoff" not in fields.get(k, []) for k in SYSTEM_FIELDS)


def test_a_value_a_feed_does_not_state_is_no_vote_and_not_in_its_provenance():
	"""A field a feed does not state is no vote, neither for "auto" nor for the
	value of the output. Ofcom states only frequency and bandwidth: it must not outvote a source that states the
	modulation (here the heavier vote of a receiver-like source after the output was made), and the provenance and the
	conflicts do not count it for that field."""
	found = [obs("oe-alliance", "GB-crystalpalace", "Crystal Palace", t(482, bandwidth=0)),  # auto everywhere
		obs("dtv-scan-tables", "GB-crystalpalace", "Crystal Palace", t(482, bandwidth=0, constellation=2, system=0))]
	config = Config(weights={"oe-alliance": 1.5, "dtv-scan-tables": 1.0})
	base = nw.combine(found, "terrestrial", config)
	assert base.networks[0].transponders[0].constellation == 3  # oe-alliance 1.5 against 1
	lines = [feed.Line("terrestrial", "GB-crystalpalace", "Crystal Palace", common.terrestrial_values(channel=22))]
	previews, extra, weights = vote.plan(found, base, [("terrestrial/gb-ofcom.json", {"source": "gb-ofcom"}, lines)],
		"terrestrial", config, combiner("terrestrial"))
	cfg = Config(weights={**config.weights, **weights})
	voted = nw.combine(found + extra, "terrestrial", cfg)
	c = next(c for c in voted.clusters if c.included)
	assert c.provenance["constellation"] == ["oe-alliance"] and c.provenance["system"] == ["oe-alliance"]
	assert c.provenance["centre_frequency"] == ["dtv-scan-tables", "gb-ofcom", "oe-alliance"]
	assert "gb-ofcom" in c.provenance["bandwidth"]
	assert [v.weight for v in c.conflicts["constellation"]] == [1.5, 1.0]  # not 3.5 (auto by the feed) against 1
	# a heavier source that states the modulation now wins against "auto" of oe-alliance alone, as without the feed
	heavy = Config(weights={"oe-alliance": 1.5, "dtv-scan-tables": 1.8, **weights})
	assert nw.combine(found + extra, "terrestrial", heavy).networks[0].transponders[0].constellation == 2
	assert nw.combine(found, "terrestrial", Config(weights={"oe-alliance": 1.5, "dtv-scan-tables": 1.8})
		).networks[0].transponders[0].constellation == 2


def test_a_line_only_a_feed_has_gets_auto_and_names_the_feed_only_for_what_it_states():
	lines = [feed.Line("terrestrial", "GB-new", "New", common.terrestrial_values(channel=30))]
	_, extra, weights = vote.plan([], nw.combine([], "terrestrial", Config()), [("terrestrial/gb-ofcom.json",
		{"source": "gb-ofcom"}, lines)], "terrestrial", Config(), combiner("terrestrial"))
	voted = nw.combine(extra, "terrestrial", Config(weights=weights))
	c = voted.clusters[0]
	assert c.transponder == TerrestrialTransponder(546000000, bandwidth=0)  # every other field enigma2's "auto"
	assert {k for k, v in c.provenance.items() if v} == {"centre_frequency", "bandwidth"}


def test_cable_a_modulation_the_feed_does_not_state_is_no_vote():
	cable = [obs("oe-alliance", "AT-magenta", "Magenta", CableTransponder(330000, 6900000, modulation=5), "cable")]
	config = Config(weights={"oe-alliance": 1.5})
	base = nw.combine(cable, "cable", config)
	lines = [feed.Line("cable", "AT-magenta", "Magenta", common.cable_values(330000, 6900))]
	_, extra, weights = vote.plan(cable, base, [("cables/at-magenta.json", {"source": "at-magenta"}, lines)], "cable",
		config, combiner("cable"))
	assert "modulation" in extra[0].unstated and "symbol_rate" not in extra[0].unstated
	c = next(c for c in nw.combine(cable + extra, "cable", Config(weights={**config.weights, **weights})).clusters if c.included)
	assert c.transponder.modulation == 5 and c.provenance["modulation"] == ["oe-alliance"]
	assert c.provenance["symbol_rate"] == ["at-magenta", "oe-alliance"]


def test_the_own_file_of_a_feed_has_only_what_it_states(tmp_path, monkeypatch):
	"""sources/terrestrial/<feed>.xml showed values of the output the feed does not state (se-teracom: 317 times
	system="0"); now only what the feed states, enigma2's default ("auto") elsewhere."""
	from dvbgen.__main__ import main
	src = tmp_path / "terrestrial.xml"
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n\t<terrestrial name="Stockholm" flags="5" countrycode="SWE">\n'
		'\t\t<transponder centre_frequency="514000000" bandwidth="0" constellation="2" system="0" />\n'
		'\t</terrestrial>\n</locations>\n', encoding="utf-8")
	(tmp_path / "feeds" / "terrestrial").mkdir(parents=True)
	lines = [feed.Line("terrestrial", "SE-stockholm", "Stockholm", common.terrestrial_values(channel=26))]
	feed.write(str(tmp_path / "feeds" / "terrestrial" / "se-teracom.json"), lines, "se-teracom", "terrestrial", "2026-12-17",
		attribution="Source: Teracom")
	monkeypatch.setenv(vote.SETTING, "on")
	out, prov = tmp_path / "out.xml", tmp_path / "terrestrial-provenance.json"
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={src}:1.5",
		"--feeds", str(tmp_path / "feeds"), "--out", str(out), "--report", str(tmp_path / "r.md"),
		"--provenance", str(prov), "--per-source", str(tmp_path / "sources" / "terrestrial")]) == 0
	tp = nw.read_output(str(out), "terrestrial")[0].transponders[0]
	assert (tp.constellation, tp.system) == (2, 0)  # the output keeps the values of oe-alliance
	own = (tmp_path / "sources" / "terrestrial" / "se-teracom.xml").read_text()
	mine = nw.read_output(str(tmp_path / "sources" / "terrestrial" / "se-teracom.xml"), "terrestrial")[0].transponders[0]
	assert mine == TerrestrialTransponder(514000000, bandwidth=0) and 'system="0"' not in own
	fields = json.loads(prov.read_text())[0]["fields"]
	assert fields["system"] == ["oe-alliance"] and fields["constellation"] == ["oe-alliance"]
	assert fields["centre_frequency"] == ["oe-alliance", "se-teracom"]


# ---------------------------------------------------------------- one broken source file never stops the export

def test_a_parser_that_crashes_leaves_only_its_own_feed_out(tmp_path, monkeypatch):
	"""The export caught only ValueError, KeyError, TypeError and OSError: any other exception of one parser
	(an IndexError on a changed layout, a MemoryError) stopped the export of every feed. It is "not understood" now,
	for that source only."""
	raw = raw_dir(tmp_path, monkeypatch)
	broken = next(s for s in sources.WORKFLOW if s.name == "be-voo")

	def crash(content, stats):
		raise IndexError("list index out of range")
	monkeypatch.setattr(broken, "parse", crash)
	notes = []
	states = run.export(raw, str(tmp_path / "out"), baseline=None, generated="2026-12-14", out=notes.append)
	assert states[broken.feed] != "new"
	assert all(state == "new" for name, state in states.items() if name != broken.feed)
	assert "not understood" in (tmp_path / "out" / "refused.txt").read_text()


def test_a_sheet_whose_cells_would_make_a_huge_table_is_refused(monkeypatch):
	"""xls.sheets built the full table of rows x columns: one cell far down and right of an .xls was a table of
	millions of cells (MemoryError). Above MAX_TABLE cells it is a ValueError (the source is "not understood")."""
	assert xls.sheets(data("fjarskiptastofa-sample.xls"))
	monkeypatch.setattr(xls, "MAX_TABLE", 10)
	with pytest.raises(ValueError, match="table"):
		xls.sheets(data("fjarskiptastofa-sample.xls"))
