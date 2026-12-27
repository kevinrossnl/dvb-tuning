"""Every source of the workflow cables-terrestrial-sources is asked at most once a week, whatever starts the run:
a push only asks the sources that are new (a changed parser waits for its week), a run by hand also the ones it names (input "only"). The 7 days of at-rtr stay strict (test_at_rtr.py)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from dvbgen.official import feeds as run, registry

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 29, 4, 23, tzinfo=timezone.utc)  # a Tuesday, the weekly run
FI, HU, AT = "fi-traficom", "hu-nmhh", "at-rtr"


def stamp(moment):
	return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


class Fetcher:
	"""Answers every request (or fails for the hosts in broken) and notes the URLs."""
	def __init__(self, broken=()):
		self.asked, self.broken = [], broken

	def get(self, url, limit, robots=True):
		self.asked.append(url)
		if any(b in url for b in self.broken):
			raise OSError("no answer")
		return b"data"


@pytest.fixture(autouse=True)
def three_sources(monkeypatch):
	monkeypatch.setattr(registry, "WORKFLOW", tuple(registry.BY_NAME[n] for n in (FI, HU, AT)))


def fetch(tmp_path, name, now=NOW, sources=None, fetcher=None, only=None):
	"""One run with the record sources ({name: (age, parser mark or None)}, a path, or None: no record file yet)."""
	path = tmp_path / f"{name}-in.json"
	if isinstance(sources, dict):
		path.write_text(json.dumps({"sources": {n: dict({"last_request": stamp(now - age), "result": "ok"},
			**({"parser": mark} if mark else {})) for n, (age, mark) in sources.items()}}))
	elif sources:
		path = sources
	f, notes = fetcher or Fetcher(), []
	index = run.fetch(str(tmp_path / name), fetcher=f, now=now, requests=str(path), previous=str(tmp_path / "no.zip"),
		only=only, out_print=notes.append)
	return index["sources"], f.asked, tmp_path / name / run.REQUESTS, notes


def mark(name):
	return run.parser_mark(registry.BY_NAME[name])


def asked_of(sources):
	return {n for n, e in sources.items() if "skipped" not in e}


def test_a_second_run_in_the_same_week_asks_nobody(tmp_path):
	sources, asked, record, _ = fetch(tmp_path, "first")
	assert asked_of(sources) == {FI, HU, AT} and asked
	again, asked, _, notes = fetch(tmp_path, "second", now=NOW + timedelta(days=2), sources=record)
	assert asked == [] and not asked_of(again)
	assert "not asked: last request 2026-12-29 04:23 UTC, at most one request a week" in again[FI]["skipped"]
	assert not any(n.startswith("::warning::") for n in notes)


def test_a_failed_request_counts_as_a_request(tmp_path):
	sources, _, record, _ = fetch(tmp_path, "first", fetcher=Fetcher(broken=("traficom",)))
	assert "error" in sources[FI] and json.loads(record.read_text())["sources"][FI]["result"].startswith("error")
	assert fetch(tmp_path, "second", now=NOW + timedelta(days=1), sources=record)[1] == []


def test_the_weekly_run_is_not_skipped_when_it_starts_a_little_earlier_than_the_week_before(tmp_path):
	"""GitHub starts a schedule minutes to hours late: the next weekly run may be short of 7 days. Half a day of margin,
	but not for at-rtr, whose 7 days are strict."""
	age = timedelta(days=7) - timedelta(hours=3)
	sources, *_ = fetch(tmp_path, "week", sources={n: (age, mark(n)) for n in (FI, HU, AT)})
	assert asked_of(sources) == {FI, HU}
	assert run.WEEKLY == timedelta(days=6, hours=12)


def test_a_push_asks_only_a_new_source_a_changed_parser_waits_for_its_week(tmp_path):
	day = timedelta(days=1)
	sources, _, record, notes = fetch(tmp_path, "new", sources={HU: (day, mark(HU)), AT: (day, mark(AT))})
	assert asked_of(sources) == {FI}
	sources, _, record, notes = fetch(tmp_path, "changed", sources={FI: (day, mark(FI)), HU: (day, "0" * 64), AT: (day, "0" * 64)})
	assert not asked_of(sources)
	assert "its parser changed since then" in sources[HU]["skipped"] and "parser" not in sources[FI]["skipped"]
	saved = json.loads(record.read_text())["sources"]
	assert (saved[HU]["last_request"], saved[HU]["parser"]) == (stamp(NOW - day), "0" * 64)  # still the parser of that request
	later = NOW + run.WEEKLY - day
	sources, _, record, _ = fetch(tmp_path, "week over", now=later, sources=record)
	assert asked_of(sources) == {FI, HU}
	assert json.loads(record.read_text())["sources"][HU]["parser"] == mark(HU)
	sources, *_ = fetch(tmp_path, "by hand", sources={HU: (day, "0" * 64)}, only={HU})
	assert asked_of(sources) == {HU}


def test_the_feed_of_the_parser_of_before_stays_until_the_week_is_over(tmp_path):
	"""A feed without status lines (schema_version 3, written before the parsers kept them) is kept as it is by a run that
	does not ask its source, and the lists read it."""
	from dvbgen.official import network_feed
	lines = [network_feed.make_line("terrestrial", "HU", f"Site {i}", {"centre_frequency": 474000000}) for i in range(12)]
	(tmp_path / "old" / "terrestrial").mkdir(parents=True)
	network_feed.write(str(tmp_path / "old" / "terrestrial" / "hu-nmhh.json"), lines, HU, "terrestrial", "2026-12-21",
		source_fetched=stamp(NOW - timedelta(days=1)))
	before = (tmp_path / "old" / "terrestrial" / "hu-nmhh.json").read_text()
	assert '"schema_version": 3' in before
	(tmp_path / "old" / "index.json").write_text("{}")
	run.write_zip(str(tmp_path / "old.zip"), str(tmp_path / "old"))
	(tmp_path / "in.json").write_text(json.dumps({"sources": {n: {"last_request": stamp(NOW - timedelta(days=1)), "result": "ok",
		"parser": "0" * 64} for n in (FI, HU, AT)}}))
	index = run.fetch(str(tmp_path / "raw"), fetcher=Fetcher(), now=NOW, requests=str(tmp_path / "in.json"),
		previous=str(tmp_path / "old.zip"), out_print=lambda s: None)
	assert not asked_of(index["sources"])
	states = run.export(str(tmp_path / "raw"), str(tmp_path / "out"), previous=str(tmp_path / "old.zip"), baseline=None, out=lambda s: None)
	assert states["terrestrial/hu-nmhh.json"] == "kept"
	assert (tmp_path / "out" / "terrestrial" / "hu-nmhh.json").read_text() == before
	run.unpack(str(tmp_path / "out" / run.ZIP_NAME), str(tmp_path / "open"))
	assert len(run.read_folder(str(tmp_path / "open"))[0][2]) == 12


def test_a_record_without_a_parser_mark_is_no_change(tmp_path):
	"""The records of before 2026-12-22 have no mark: the mark of now is noted, nobody is asked for it."""
	sources, asked, record, _ = fetch(tmp_path, "old", sources={n: (timedelta(days=1), None) for n in (FI, HU, AT)})
	assert asked == [] and json.loads(record.read_text())["sources"][FI]["parser"] == mark(FI)


def test_by_hand_the_named_sources_are_asked_the_others_not(tmp_path):
	day = {n: (timedelta(days=1), mark(n)) for n in (FI, HU, AT)}
	sources, *_ = fetch(tmp_path, "named", sources=day, only={FI, AT})
	assert asked_of(sources) == {FI}  # at-rtr is named but its 7 days are strict
	assert "not named" in sources[HU]["skipped"] and "7 days" in sources[AT]["skipped"]
	run.export(str(tmp_path / "named"), str(tmp_path / "out"), baseline=None, out=lambda s: None)
	alerts = tmp_path / "out" / "alerts.txt"
	assert not alerts.exists() or "hu-nmhh" not in alerts.read_text()


def test_an_unreadable_record_asks_nobody_and_says_so(tmp_path):
	bad = tmp_path / "bad.json"
	bad.write_text("{not json")
	sources, asked, record, notes = fetch(tmp_path, "bad", sources=bad)
	assert asked == [] and not record.exists() and any(n.startswith("::warning::fi-traficom") for n in notes)


def test_the_mark_follows_the_parser_and_the_url_not_the_comments_or_the_terms(tmp_path, monkeypatch):
	import dataclasses
	import sys
	import types
	s = registry.BY_NAME[FI]
	code = "# a comment\nX = 1\n\ndef parse(data, stats):\n\treturn []\n\n\nFEED = FeedSource('a', terms='x',\n\tcomplete=False)\n"

	def of(text, **changes):
		path = tmp_path / "parser.py"
		path.write_text(text)
		monkeypatch.setitem(sys.modules, "a_parser", types.SimpleNamespace(__file__=str(path)))

		def parse(data, stats):
			return []
		parse.__module__ = "a_parser"
		return run.parser_mark(dataclasses.replace(s, parse=parse, **changes))
	base = of(code)
	assert of(code.replace("# a comment", "# another one")) == base
	assert of(code.replace("complete=False", "complete=True"), complete=True) == base
	assert of(code.replace("X = 1", "X = 2")) != base and of(code, url="https://example.org/new") != base


def test_the_command_refuses_a_name_it_does_not_ask(tmp_path, capsys, monkeypatch):
	import importlib.util
	spec = importlib.util.spec_from_file_location("ct_sources", ROOT / "scripts" / "cables-terrestrial" / "sources.py")
	script = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(script)
	monkeypatch.setattr(script.feeds, "fetch", lambda *a, **k: pytest.fail("asked"))
	assert script.main(["fetch", str(tmp_path), "--only", "fi-traficom,gb-ofcom"]) == 2
	assert "gb-ofcom" in capsys.readouterr().out
	got = {}
	monkeypatch.setattr(script.feeds, "fetch", lambda *a, **k: got.update(k))
	assert script.main(["fetch", str(tmp_path), "--only= fi-traficom, hu-nmhh "]) == 0
	assert got["only"] == {FI, HU}


def test_the_workflow_has_the_input_and_gives_the_names_as_one_argument():
	data = yaml.safe_load((ROOT / ".github" / "workflows" / "cables-terrestrial-sources.yml").read_text())
	on = data[True] if True in data else data["on"]
	assert on["workflow_dispatch"]["inputs"]["only"]["type"] == "string"
	step = next(s for s in data["jobs"]["build"]["steps"] if "sources.py fetch" in s.get("run", ""))
	assert step["env"] == {"ONLY": "${{ inputs.only }}", "NBTC_API_TOKEN": "${{ secrets.NBTC_API_TOKEN }}"} and '${ONLY:+"--only=$ONLY"}' in step["run"]
