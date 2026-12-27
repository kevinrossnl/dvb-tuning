"""Austria, terrestrial: the RTR open data set "Frequenzbuch Radio und Fernsehen" (dvbgen/official/parsers/
terrestrial_at_rtr.py): asked never more than once in 7 days (the record of requests, failed ones too).

The sample (tests/data/cables-terrestrial/rtr-sample.json) is invented in the field format the data set page shows;
no real data were downloaded for it. After the first run that reads it, it is to be replaced by a trimmed fragment
of the real response (the wrapper of the response, the notation of the numbers) and these tests checked again."""
import io
import json
import urllib.error
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from dvbgen.official import feeds as run
from dvbgen.official import fetch, registry
from dvbgen.official import network_feed as feed
from dvbgen.official.parsers import terrestrial_at_rtr as at_rtr

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "cables-terrestrial"
SAMPLES = {"at-rtr": "rtr-sample.json"}  # official_samples.raw_dir
SAMPLE = (DATA / "rtr-sample.json").read_bytes()


def by_network(lines):
	out = {}
	for l in lines:
		out.setdefault(l.network, []).append(l)
	return out


# ---------------------------------------------------------------- parser

def test_only_the_digital_television_rows_one_network_per_site():
	stats = Counter()
	lines = feed.unique(at_rtr.parse(SAMPLE, stats))
	nets = by_network(lines)
	assert set(nets) == {"AT-kahlenberg", "AT-schockl", "AT-patscherkofel", "AT-salzburggaisberg"}
	assert {l.values["centre_frequency"] for l in nets["AT-kahlenberg"]} == {514000000, 578000000, 690000000}
	assert {l.values["centre_frequency"] for l in nets["AT-patscherkofel"]} == {562000000, 594000000}  # "594,000"
	assert nets["AT-schockl"][0].name == "Schöckl" and nets["AT-schockl"][0].area == "Steiermark"
	# no frequency: the channel (44); no site: the name of the transmitter
	assert [(l.name, l.values["centre_frequency"]) for l in nets["AT-salzburggaisberg"]] == [("Salzburg Gaisberg", 658000000)]
	# DVB-T2 modes are not in the data set: system and everything else auto, bandwidth from the band
	assert all(l.values["bandwidth"] == 0 and "system" not in l.values for l in lines)
	assert all(l.tsid is None and l.nid is None for l in lines)
	assert stats["rows left out: not digital television"] == 3
	assert stats["rows left out: frequency and channel disagree"] == 1
	assert stats["rows left out: no site or no TV frequency"] == 1


def test_the_response_as_a_list_or_wrapped():
	rows = json.loads(SAMPLE)["data"]
	for doc in (rows, {"data": rows}, {"content": rows}, {"status": 200, "data": {"rows": rows}}):
		assert len(at_rtr.parse(json.dumps(doc).encode(), Counter())) == len(at_rtr.parse(SAMPLE, Counter()))


def test_numbers_in_the_json_are_taken_too():
	row = dict(json.loads(SAMPLE)["data"][0], funkst_frequenz=514.0, funkst_channel=26)
	assert [l.values["centre_frequency"] for l in at_rtr.parse(json.dumps([row]).encode(), Counter())] == [514000000]


@pytest.mark.parametrize("body", [b"not json", b"{}", b'{"data": []}', b'[{"name": "x"}]',
	json.dumps([{"programm_typ": "Analoger H\u00f6rfunk", "funkst_name": "X", "funkst_frequenz": "88"}]).encode()])
def test_refuses_what_it_does_not_know(body):
	with pytest.raises(ValueError):
		at_rtr.parse(body, Counter())


def test_the_entry_names_the_source_as_rtr_asks():
	s = registry.BY_NAME["at-rtr"]
	assert s.country == "AT" and s.delivery == "terrestrial" and s.kind == "json" and s.weight == 2.0
	assert "KommAustria \u2013 data.rtr.at" in s.attribution  # the netiquette of the RTR open data terms
	assert "\u00a7 7 UrhG" in s.terms
	assert s.url.startswith("https://data.rtr.at/api/v2/tables/m-freqbuch?") and "unpaged=true" in s.url
	assert s.page == "https://data.rtr.at/pages/open-data/m-freqbuch"
	assert not s.robots and not s.maintainers and not s.complete
	assert s in registry.WORKFLOW and s.feed in registry.WORKFLOW_FEEDS


# ---------------------------------------------------------------- fetch: one request

class FakeResponse(io.BytesIO):
	headers = {}  # no Content-Length: the length is not checked

	status = 200

	def __enter__(self):
		return self

	def __exit__(self, *a):
		return False


def opener(pages):
	asked = []

	def open_url(request, timeout):
		asked.append((request.full_url, request.get_header("User-agent")))
		answer = pages.get(request.full_url, 404)
		if isinstance(answer, int):
			raise urllib.error.HTTPError(request.full_url, answer, "x", {}, None)
		return FakeResponse(answer)
	return open_url, asked


def rtr_pages():
	s = registry.BY_NAME["at-rtr"]
	return s, {"https://data.rtr.at/robots.txt": b"User-agent: *\nDisallow: /\n", s.url: SAMPLE}


def test_asked_once_with_the_project_agent(tmp_path):
	s, pages = rtr_pages()
	open_url, asked = opener(pages)
	index = run.fetch(str(tmp_path), fetcher=fetch.Fetcher(open_url=open_url, sleep=lambda x: None), only={"at-rtr"},
		out_print=lambda x: None, requests=str(tmp_path / "none.json"))
	assert [u for u, _ in asked] == [s.url]  # one request; robots.txt (Disallow: /) is not the rule for this one
	assert all(agent == fetch.AGENT for _, agent in asked) and "github.com/kevinrossnl/dvb-tuning" in fetch.AGENT
	entry = index["sources"]["at-rtr"]
	assert entry["bytes"] == len(SAMPLE) and (tmp_path / s.raw).read_bytes() == SAMPLE
	assert "not read" in entry["robots"]


@pytest.mark.parametrize("code", [503, 429, 403])
def test_a_rate_limit_or_refusal_is_reported_and_not_tried_again(tmp_path, code):
	s, pages = rtr_pages()
	pages[s.url] = code
	open_url, asked = opener(pages)
	notes = []
	index = run.fetch(str(tmp_path), fetcher=fetch.Fetcher(open_url=open_url, sleep=lambda x: None), only={"at-rtr"},
		out_print=notes.append, requests=str(tmp_path / "none.json"))
	assert len(asked) == 1 and f"HTTP {code}" in index["sources"]["at-rtr"]["error"]
	if code == 503:
		assert "rate limit" in index["sources"]["at-rtr"]["error"]
	assert any(n.startswith("::warning::at-rtr") for n in notes)


# ---------------------------------------------------------------- at most one request in 7 days

NOW = datetime(2026, 12, 27, 4, 30, tzinfo=timezone.utc)


def stamp(moment):
	return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def record(tmp_path, moment, result="ok"):
	path = tmp_path / "requests-in.json"
	path.write_text(json.dumps({"sources": {"at-rtr": {"last_request": stamp(moment), "result": result}}}))
	return str(path)


def ask(tmp_path, now=NOW, **kw):
	s, pages = rtr_pages()
	pages.update(kw.pop("pages", {}))
	open_url, asked = opener(pages)
	notes = []
	out = tmp_path / ("out-" + stamp(now).replace(":", ""))
	index = run.fetch(str(out), fetcher=fetch.Fetcher(open_url=open_url, sleep=lambda x: None), only={"at-rtr"},
		out_print=notes.append, now=now, **kw)
	return index["sources"]["at-rtr"], asked, notes, out


def test_the_period_is_one_constant_of_seven_days():
	assert at_rtr.MIN_INTERVAL == timedelta(days=7)
	assert registry.BY_NAME["at-rtr"].min_interval is at_rtr.MIN_INTERVAL


def test_not_asked_when_the_last_request_was_three_days_ago(tmp_path):
	"""Whatever started the run: at most one request a week."""
	entry, asked, notes, out = ask(tmp_path, requests=record(tmp_path, NOW - timedelta(days=3)))
	assert asked == []
	assert "error" not in entry and "not asked: last request 2026-12-24 04:30 UTC" in entry["skipped"]
	assert "at most one request in 7 days" in entry["skipped"] and "next from 2026-12-31 04:30 UTC" in entry["skipped"]
	assert any("not asked: last request" in n for n in notes)
	kept = json.loads((out / "requests.json").read_text())["sources"]["at-rtr"]
	assert kept["last_request"] == stamp(NOW - timedelta(days=3))  # the record is carried on, not moved


def test_asked_when_the_last_request_was_eight_days_ago(tmp_path):
	entry, asked, notes, out = ask(tmp_path, requests=record(tmp_path, NOW - timedelta(days=8)))
	assert len(asked) == 1 and entry["bytes"] == len(SAMPLE)
	saved = json.loads((out / "requests.json").read_text())["sources"]["at-rtr"]
	assert saved["last_request"] == stamp(NOW) and saved["result"].startswith("ok")


def test_asked_exactly_seven_days_later_but_not_a_minute_earlier(tmp_path):
	assert ask(tmp_path, requests=record(tmp_path, NOW - timedelta(days=7)))[1]
	assert not ask(tmp_path / "b", requests=record(tmp_path, NOW - timedelta(days=7) + timedelta(minutes=1)))[1]


def test_the_first_request_when_there_is_no_record_at_all(tmp_path):
	"""No record of requests and no previous feeds (the first run ever): asked."""
	entry, asked, _, out = ask(tmp_path, requests=str(tmp_path / "missing.json"), previous=str(tmp_path / "no.zip"))
	assert len(asked) == 1
	assert json.loads((out / "requests.json").read_text())["sources"]["at-rtr"]["last_request"] == stamp(NOW)


@pytest.mark.parametrize("content", [b"{not json", b"[]", b'{"sources": {"at-rtr": {"last_request": "yesterday"}}}'])
def test_not_asked_when_the_record_can_not_be_read(tmp_path, content):
	"""Rather not asked than too often: an unreadable record is a warning for a person, and is not overwritten."""
	bad = tmp_path / "requests-in.json"
	bad.write_bytes(content)
	entry, asked, notes, out = ask(tmp_path, requests=str(bad))
	assert asked == [] and "can not be read" in entry["skipped"]
	assert any(n.startswith("::warning::at-rtr") for n in notes)
	assert not (out / "requests.json").exists()


def test_not_asked_when_the_previous_feeds_can_not_be_read(tmp_path):
	broken = tmp_path / "feeds.zip"
	broken.write_bytes(b"not a zip")
	entry, asked, _, _ = ask(tmp_path, requests=str(tmp_path / "missing.json"), previous=str(broken))
	assert asked == [] and "can not be read" in entry["skipped"]


def test_not_asked_without_any_record_given(tmp_path):
	"""fetch without a record of requests (a call by hand without --requests): never asked."""
	entry, asked, _, _ = ask(tmp_path)
	assert asked == [] and "skipped" in entry


@pytest.mark.parametrize("code", [503, 500])
def test_a_failed_request_counts_as_a_request(tmp_path, code):
	entry, asked, _, out = ask(tmp_path, requests=str(tmp_path / "missing.json"), pages={registry.BY_NAME["at-rtr"].url: code})
	assert len(asked) == 1 and "error" in entry
	saved = json.loads((out / "requests.json").read_text())["sources"]["at-rtr"]
	assert saved["last_request"] == stamp(NOW) and f"HTTP {code}" in saved["result"]
	again = ask(tmp_path / "b", now=NOW + timedelta(days=1), requests=str(out / "requests.json"))
	assert again[1] == []


def previous_zip(tmp_path, fetched):
	"""The zip of the cache branch after a run that asked RTR at fetched (no record of requests yet)."""
	first = tmp_path / "first"
	folder = tmp_path / "raw0"
	folder.mkdir(parents=True)
	s = registry.BY_NAME["at-rtr"]
	(folder / s.raw).write_bytes(SAMPLE)
	(folder / "index.json").write_text(json.dumps({"sources": {"at-rtr": {"url": s.url, "fetched": fetched}}}))
	run.export(str(folder), str(first), baseline=None, generated=fetched[:10], out=lambda x: None)
	return first / run.ZIP_NAME


def test_without_a_record_the_time_of_the_last_feed_counts(tmp_path):
	"""Before the record of requests existed (the run of 2026-12-20): the time the feed in the cache branch was read."""
	zip_path = previous_zip(tmp_path, "2026-12-20T03:21:33Z")
	entry, asked, _, out = ask(tmp_path, now=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc),
		requests=str(tmp_path / "missing.json"), previous=str(zip_path))
	assert asked == [] and "last request 2026-12-20 03:21 UTC" in entry["skipped"]
	assert "next from 2026-12-27 03:21 UTC" in entry["skipped"]
	saved = json.loads((out / "requests.json").read_text())["sources"]["at-rtr"]
	assert saved["last_request"] == "2026-12-20T03:21:33Z"


def test_a_kept_feed_still_tells_when_it_was_read(tmp_path):
	"""After a run that kept the feed (no "fetched" in the index any more), the header of the feed still has the time."""
	first = previous_zip(tmp_path, "2026-12-20T03:21:33Z")
	second = tmp_path / "second"
	run.export(raw(tmp_path / "b", False), str(second), previous=str(first), baseline=None, generated="2026-12-22",
		out=lambda x: None)
	entry, asked, _, _ = ask(tmp_path, now=datetime(2026, 12, 22, 4, 30, tzinfo=timezone.utc),
		requests=str(tmp_path / "missing.json"), previous=str(second / run.ZIP_NAME))
	assert asked == [] and "2026-12-20 03:21 UTC" in entry["skipped"]


def test_the_log_names_the_request(tmp_path):
	_, asked, notes, _ = ask(tmp_path, requests=str(tmp_path / "missing.json"))
	assert asked and any(n.startswith("at-rtr: ") and n.endswith(" bytes") for n in notes)


def test_the_export_says_why_it_was_not_asked(tmp_path):
	folder = tmp_path / "raw"
	folder.mkdir()
	why = "not asked: last request 2026-12-20 03:21 UTC, at most one request in 7 days; next from 2026-12-27 03:21 UTC"
	(folder / "index.json").write_text(json.dumps({"sources": {"at-rtr": {"skipped": why}}}))
	run.export(str(folder), str(tmp_path / "out"), baseline=None, out=lambda x: None)
	note = json.loads((tmp_path / "out" / "index.json").read_text())["feeds"]["terrestrial/at-rtr.json"]["note"]
	assert why in note


# ---------------------------------------------------------------- export: the last feed stays in other runs

def raw(tmp_path, with_file):
	folder = tmp_path / "raw"
	folder.mkdir(parents=True)
	s = registry.BY_NAME["at-rtr"]
	if with_file:
		(folder / s.raw).write_bytes(SAMPLE)
		entry = {"url": s.url, "fetched": "2026-12-20T10:00:00Z"}
	else:
		entry = {"url": s.url, "skipped": "not asked: last request 2026-12-20 10:00 UTC, at most one request in 7 days"}
	(folder / "index.json").write_text(json.dumps({"sources": {"at-rtr": entry}}))
	return str(folder)


def test_a_run_in_between_keeps_the_feed_of_the_last_request_without_a_warning(tmp_path):
	first = tmp_path / "first"
	run.export(raw(tmp_path / "a", True), str(first), baseline=None, generated="2026-12-20", out=lambda x: None)
	header, lines = feed.read(str(first / "terrestrial" / "at-rtr.json"))
	assert header["attribution"] == registry.BY_NAME["at-rtr"].attribution and lines
	assert header["source_fetched"] == "2026-12-20T10:00:00Z"
	second = tmp_path / "second"
	states = run.export(raw(tmp_path / "b", False), str(second), previous=str(first / run.ZIP_NAME), baseline=None,
		generated="2026-12-22", out=lambda x: None)
	assert states["terrestrial/at-rtr.json"] == "kept"
	assert (second / "terrestrial" / "at-rtr.json").read_text() == (first / "terrestrial" / "at-rtr.json").read_text()
	alerts = second / "alerts.txt"
	assert not alerts.exists() or "at-rtr" not in alerts.read_text()
	index = json.loads((second / "index.json").read_text())
	assert "the last feed stays" in index["feeds"]["terrestrial/at-rtr.json"]["note"]


# ---------------------------------------------------------------- the workflow

def workflow():
	return yaml.safe_load((ROOT / ".github" / "workflows" / "cables-terrestrial-sources.yml").read_text())


def test_the_workflow_asks_rtr_with_the_record_of_requests():
	w = workflow()
	step = next(st for st in w["jobs"]["build"]["steps"] if "sources.py fetch" in st.get("run", ""))
	assert "--requests sources-cache/cables-terrestrial-requests.json" in step["run"]
	assert "--previous sources-cache/cables-terrestrial-feeds.zip" in step["run"]
	assert "--manual" not in step["run"]


def test_the_record_of_requests_goes_through_the_cache_branch():
	"""Every run hands raw/requests.json on (also when a later step failed) and the save job keeps it in the cache
	branch, before the feeds; fetch_cache.sh gives it to the next run."""
	w = workflow()
	steps = w["jobs"]["build"]["steps"]
	hand_on = next(st for st in steps if "raw/requests.json" in st.get("run", ""))
	assert hand_on["if"] == "always()" and "out/requests.json" in hand_on["run"]
	upload = next(i for i, st in enumerate(steps) if st.get("uses", "").startswith("actions/upload-artifact@"))
	assert steps.index(hand_on) < upload
	save = "\n".join(st.get("run", "") for st in w["jobs"]["save"]["steps"])
	assert save.index("cables-terrestrial/requests.json") < save.index("cables-terrestrial/cables-terrestrial-feeds.zip")
	script = (ROOT / "scripts" / "common" / "fetch_cache.sh").read_text()
	assert "cables-terrestrial/requests.json" in script and "cables-terrestrial-requests.json" in script


def test_the_weekly_schedule_and_the_limit_are_documented():
	page = (ROOT / "docs" / "sources" / "cables-terrestrial-rules.md").read_text()
	assert "at most once a week" in page and "never asked more than once in 7 days" in page
	terms = (ROOT / "docs" / "sources" / "attribution-terrestrial.md").read_text()
	assert "KommAustria \u2013 data.rtr.at" in terms


def test_austria_is_a_country_of_the_regions_per_country():
	"""The sites of the feed are grouped by Bundesland as DE, NL and SE (dvbgen/regions.py)."""
	doc = json.loads((ROOT / "curated" / "terrestrial" / "regions.json").read_text())
	assert doc["countries"]["AT"] == {"fold": True, "main_channels": None, "areas": "feed"}
