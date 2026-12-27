"""scripts/satellites/sec_fleets.py: the fleet lists of fleet_access "sec" from the reports at the SEC (EDGAR API)."""
import importlib.util
import io
import json
import pathlib
import urllib.error

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = (ROOT / "tests" / "data" / "sec" / "echostar-10q-satellites.html").read_text(encoding="utf-8")
spec = importlib.util.spec_from_file_location("sec_fleets", ROOT / "scripts" / "satellites" / "sec_fleets.py")
sf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sf)

EXPECTED = [{"name": "EchoStar 10", "position": -110.0}, {"name": "EchoStar 11", "position": -110.0},
	{"name": "EchoStar 14", "position": -119.0}, {"name": "EchoStar 15", "position": -119.0},
	{"name": "EchoStar 16", "position": -61.5}, {"name": "EchoStar 18", "position": -61.5},
	{"name": "EchoStar 23", "position": -110.0}, {"name": "EchoStar 25", "position": -110.0}]
OPERATOR = {"name": "EchoStar", "fleet_access": "sec",
	"fleet_url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001415404&type=10-Q", "satellites": []}
SUBMISSIONS = {"cik": "1415404", "name": "EchoStar CORP", "filings": {"recent": {
	"form": ["8-K", "10-Q", "10-K/A", "10-Q", "10-K"],
	"accessionNumber": ["0001415404-26-000020", "0001104659-26-121675", "0001415404-26-000009", "0001104659-26-080000",
		"0001558370-26-001234"],
	"filingDate": ["2026-11-20", "2026-11-03", "2026-05-11", "2026-08-05", "2026-03-02"],
	"reportDate": ["2026-11-19", "2026-09-30", "2025-12-31", "2026-06-30", "2025-12-31"],
	"primaryDocument": ["sats-8k.htm", "sats-20260930x10q.htm", "sats-10ka.htm", "sats-20260630x10q.htm", "sats-10k.htm"]}}}
DOC_URL = "https://www.sec.gov/Archives/edgar/data/1415404/000110465926121675/sats-20260930x10q.htm"
ACTIONS = {"GITHUB_ACTIONS": "true", "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "owner/repo",
	"GITHUB_RUN_ID": "42"}


class Answer(io.BytesIO):
	def __init__(self, data):
		super().__init__(data)
		self.headers = {}

	def __enter__(self):
		return self

	def __exit__(self, *args):
		return False


def opener_for(pages, calls):
	def opener(req, timeout=None):
		calls.append((req.full_url, req.get_header("User-agent")))
		page = pages[req.full_url]
		if isinstance(page, Exception):
			raise page
		return Answer(page if isinstance(page, bytes) else page.encode("utf-8"))
	return opener


def test_the_pay_tv_table_of_a_real_filing_is_read():
	"""Owned satellites only (also those of the deconsolidated subsidiaries), Roman numbers in digits, footnotes
	removed, bare degrees west; not the satellite under construction, not the leased one, not the broadband table."""
	assert sf.parse(FIXTURE) == EXPECTED


@pytest.mark.parametrize("text,value", [("110", -110.0), ("61.5", -61.5), ("110 W", -110.0), ("110° W", -110.0),
	("10.25 degrees East", 10.25), ("72.7 (2)", -72.7), ("2028", None), ("N/A", None), ("March 2026", None)])
def test_orbital_locations(text, value):
	assert sf.location(text) == value


def test_names():
	assert sf.satellite_name("EchoStar XXIII (1)") == "EchoStar 23"
	assert sf.satellite_name("EchoStar XIX*") == "EchoStar 19"
	assert sf.satellite_name("Nimiq 5") == "Nimiq 5"
	assert sf.satellite_name("EchoStar 105/SES-11") == "EchoStar 105/SES-11"
	assert sf.satellite_name("EchoStar IIII") == "EchoStar IIII"  # no valid Roman number: kept


def test_in_doubt_the_table_is_refused():
	with pytest.raises(ValueError, match="no heading"):
		sf.parse(FIXTURE.replace("Pay-TV Segment", "Television"))
	with pytest.raises(ValueError, match="no orbital location for EchoStar 14"):
		sf.parse(FIXTURE.replace("<span>119</span></p></td><td>&#160;</td><td><p><span>N/A", "<span></span></p></td><td>&#160;</td><td><p><span>N/A", 1))
	with pytest.raises(ValueError, match="no satellite table"):
		sf.parse(FIXTURE.replace("Orbital", "Slot"))


def test_newest_report_is_the_newest_10q_or_10k():
	assert sf.newest_report(SUBMISSIONS) == {"form": "10-Q", "accession": "0001104659-26-121675", "filed": "2026-11-03",
		"period": "2026-09-30", "document": "sats-20260930x10q.htm"}
	assert sf.newest_report({"filings": {"recent": {}}}) is None
	assert sf.cik(OPERATOR["fleet_url"]) == 1415404 and sf.cik("https://www.echostar.com/") is None


def test_user_agent_from_the_workflow_or_the_override():
	assert sf.user_agent_of(ACTIONS) == ("dvb-tuning (+https://github.com/owner/repo; workflow "
		"https://github.com/owner/repo/actions/runs/42)")
	assert sf.user_agent_of(dict(ACTIONS, SEC_USER_AGENT="Name admin@example.org")) == "Name admin@example.org"
	assert sf.user_agent_of({}) == ""


def run(tmp_path, pages, environ, existing=None, cache=None):
	ops = tmp_path / "operators.json"
	ops.write_text(json.dumps({"operators": [OPERATOR, {"name": "SES", "fleet_access": "ok", "fleet_url": "x"}]}))
	folder = tmp_path / "fleets"
	folder.mkdir(exist_ok=True)
	if existing is not None:
		(folder / "echostar.json").write_text(existing, encoding="utf-8")
	args = [str(ops), "--fleets", str(folder), "--new-cache", str(tmp_path / "cache.json"), "--status",
		str(tmp_path / "status.json")]
	if cache is not None:
		(tmp_path / "old-cache.json").write_text(json.dumps(cache))
		args += ["--cache", str(tmp_path / "old-cache.json")]
	calls = []
	assert sf.main(args, opener=opener_for(pages, calls), sleep=lambda s: None, environ=environ) == 0
	status = json.loads((tmp_path / "status.json").read_text())["operators"]
	target = folder / "echostar.json"
	return calls, status, (target.read_text(encoding="utf-8") if target.exists() else None)


PAGES = {sf.SUBMISSIONS.format(cik=1415404): json.dumps(SUBMISSIONS), DOC_URL: FIXTURE}


def test_a_new_report_is_read_and_written(tmp_path):
	calls, status, text = run(tmp_path, PAGES, ACTIONS)
	assert [c[0] for c in calls] == ["https://data.sec.gov/submissions/CIK0001415404.json", DOC_URL]
	assert all(c[1].startswith("dvb-tuning (+https://github.com/owner/repo") for c in calls)
	assert status[0]["status"] == "new" and "10-Q for 2026-09-30" in status[0]["detail"]
	data = json.loads(text)
	assert data["fetched"] == "2026-11-03" and data["satellites"] == EXPECTED
	assert data["source"] == {"url": DOC_URL, "form": "10-Q", "period": "2026-09-30", "accession": "0001104659-26-121675"}
	assert text.splitlines()[0].endswith(",") and text.splitlines()[1].startswith(' "source": ')
	assert json.loads((tmp_path / "cache.json").read_text())["EchoStar"] == data
	# The next week: the same report, only the submissions are asked; nothing written.
	calls, status, again = run(tmp_path, PAGES, ACTIONS)
	assert [c[0] for c in calls] == ["https://data.sec.gov/submissions/CIK0001415404.json"]
	assert status[0]["status"] == "unchanged" and again == text


def test_the_cache_counts_as_the_list_we_have(tmp_path):
	first, second = tmp_path / "a", tmp_path / "b"
	first.mkdir()
	second.mkdir()
	_, _, text = run(first, PAGES, ACTIONS)
	calls, status, written = run(second, PAGES, ACTIONS, cache={"EchoStar": json.loads(text)})
	assert len(calls) == 1 and status[0]["status"] == "unchanged" and written == text  # copied from the cache


def test_a_cache_in_another_format_is_not_used(tmp_path):
	"""A list the reader of inputs/fleets/ does not take must not come back into that folder through the cache."""
	first = tmp_path / "a"
	first.mkdir()
	_, _, text = run(first, PAGES, ACTIONS)
	calls, status, written = run(tmp_path, PAGES, ACTIONS, cache={"EchoStar": dict(json.loads(text), format="another-format"), "X": 1})
	assert len(calls) == 2 and status[0]["status"] == "new" and written == text


def test_without_user_agent_nothing_is_fetched(tmp_path):
	existing = sf.fleet_json({"format": "dvb-tuning-fleet-list", "version": 1, "operator": "EchoStar", "fetched": "2026-08-05",
		"source": {"url": "u", "form": "10-Q", "period": "2026-06-30", "accession": "a"}, "satellites": EXPECTED})
	calls, status, text = run(tmp_path, PAGES, {}, existing=existing)
	assert calls == [] and status[0]["status"] == "warning" and text == existing
	assert "fleet list of 2026-06-30 stays in use" in status[0]["detail"]


@pytest.mark.parametrize("answer", [urllib.error.HTTPError("u", 403, "Forbidden", {}, None),
	"<html><title>SEC.gov | Your Request Originates from an Undeclared Automated Tool</title></html>"],
	ids=["http-403", "refusal-page"])  # explicit ids: on Python 3.9 pytest's own id of an HTTPError without fp raises KeyError
def test_a_refused_user_agent_overwrites_nothing(tmp_path, answer):
	existing = sf.fleet_json({"format": "dvb-tuning-fleet-list", "version": 1, "operator": "EchoStar", "fetched": "2026-08-05",
		"satellites": EXPECTED})
	pages = dict(PAGES, **{sf.SUBMISSIONS.format(cik=1415404): answer})
	calls, status, text = run(tmp_path, pages, ACTIONS, existing=existing)
	assert len(calls) == 1 and text == existing and status[0]["status"] == "warning"
	assert "SEC refused the User-Agent; set SEC_USER_AGENT with a contact e-mail" in status[0]["detail"]


def test_a_table_in_doubt_overwrites_nothing(tmp_path):
	existing = sf.fleet_json({"format": "dvb-tuning-fleet-list", "version": 1, "operator": "EchoStar", "fetched": "2026-08-05",
		"satellites": EXPECTED})
	_, status, text = run(tmp_path, dict(PAGES, **{DOC_URL: FIXTURE.replace("Pay-TV", "Other")}), ACTIONS, existing=existing)
	assert text == existing and status[0]["status"] == "warning" and "nothing overwritten" in status[0]["detail"]
	# Fewer than half the satellites we have: in doubt too.
	many = sf.fleet_json({"format": "dvb-tuning-fleet-list", "version": 1, "operator": "EchoStar", "fetched": "2026-08-05",
		"satellites": EXPECTED * 3})
	_, status, text = run(tmp_path, PAGES, ACTIONS, existing=many)
	assert text == many and "only 8 satellites (we have 24)" in status[0]["detail"]


def test_the_committed_list_is_what_the_parser_reads():
	"""inputs/fleets/echostar.json was filled from the 10-Q of the fixture: the parser gives the same satellites."""
	data = json.loads((ROOT / "inputs" / "fleets" / "echostar.json").read_text(encoding="utf-8"))
	assert data["satellites"] == EXPECTED and data["source"]["accession"] == "0001104659-26-121675"
	assert sf.fleet_json(data) == (ROOT / "inputs" / "fleets" / "echostar.json").read_text(encoding="utf-8")


def test_the_log_does_not_show_the_contact_address():
	assert sf.shown_user_agent("dvb-tuning someone@example.org") == "dvb-tuning <contact e-mail>"
	assert sf.shown_user_agent("") == "(none)"


def test_footnote_markers_removed_without_backtracking():
	"""A cell of a filing with a long run of markers that does not end the cell: the footnote pattern must not try
	every way to split the run (it took seconds for 25 asterisks and doubled with every one more)."""
	import time
	assert sf.satellite_name("EchoStar 23 (1)**†") == "EchoStar 23"
	assert sf.satellite_name("EchoStar 23 * (2) ††") == "EchoStar 23"
	assert sf.location("110 W (3)*") == -110.0
	start = time.monotonic()
	assert sf.satellite_name("EchoStar " + "*" * 26 + "x") == "EchoStar " + "*" * 26 + "x"
	assert time.monotonic() - start < 0.5
