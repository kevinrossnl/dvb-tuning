"""Since when a list has its content, from the history of a repository (scripts/results/list_dates.py)."""
import importlib.util
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from dvbgen import list_ages
from dvbgen.list_ages import Day

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "results" / "list_dates.py"
spec = importlib.util.spec_from_file_location("list_dates", SCRIPT)
list_dates = importlib.util.module_from_spec(spec)
spec.loader.exec_module(list_dates)


@pytest.fixture
def repo(tmp_path):
	"""commit(day, {path: text or None}) in a repository."""
	where = tmp_path / "repo"
	where.mkdir()

	def git(*args, day="2010-01-01"):
		env = {**os.environ, "GIT_AUTHOR_DATE": f"{day}T12:00:00Z", "GIT_COMMITTER_DATE": f"{day}T12:00:00Z", "GIT_CONFIG_GLOBAL": os.devnull}
		subprocess.run(["git", "-C", str(where), "-c", "user.name=x", "-c", "user.email=x@example.org", "-c", "commit.gpgsign=false", *args],
			check=True, env=env, stdout=subprocess.DEVNULL)
	git("init", "-q")

	def commit(day, files):
		for name, text in files.items():
			path = where / name
			path.parent.mkdir(parents=True, exist_ok=True)
			if text is None:
				path.unlink()
			else:
				path.write_text(text, encoding="utf-8")
		git("add", "-A", day=day)
		git("commit", "-q", "--allow-empty", "-m", "x", day=day)
	commit.path = str(where)
	return commit


OLD = "# x\nC 474000000 6900000 NONE QAM64\n"
NEW = "[CHANNEL]\n\tDELIVERY_SYSTEM = DVBC/ANNEX_A\n\tFREQUENCY = {}000000\n\tSYMBOL_RATE = 6900000\n\tINNER_FEC = NONE\n\tMODULATION = QAM/64\n"


def folder(repo):
	return {key[3:]: day for key, (_, day) in list_dates.lists_of_folder(repo.path, "dvb-c", "dtv-c").items()}


def test_a_file_per_list_also_in_the_format_of_before_and_under_another_name(repo):
	repo("2004-01-13", {"README": "x"})
	repo("2004-01-17", {"dvb-c/nl-First": OLD})
	repo("2009-06-05", {"dvb-c/nl-Ziggo": OLD, "dvb-c/nl-Changed": OLD})
	repo("2014-09-05", {"dvb-c/nl-First": NEW.format(474), "dvb-c/nl-Ziggo": NEW.format(474), "dvb-c/nl-Changed": NEW.format(482)})
	repo("2016-01-01", {"dvb-c/nl-Ziggo": None, "dvb-c/nl-Vodafone": "# new name\n" + NEW.format(474)})
	repo("2018-01-01", {"dvb-c/nl-New": NEW.format(490)})
	assert folder(repo) == {"first": Day("2004-01-17", True), "vodafone": Day("2009-06-05"), "new": Day("2018-01-01"),
		"changed": Day("2014-09-05", True)}  # the new format or the new frequency: not known which


def test_what_is_no_old_file_is_not_converted():
	assert list_dates.convert(NEW.format(474)) is None and list_dates.convert("T2 474000000 8MHz") is None and list_dates.convert("# x\n") is None
	assert "BANDWIDTH_HZ = 7000000" in list_dates.convert("T 177500000 7MHz 2/3 NONE QAM64 8k 1/8 NONE # x")
	assert "MODULATION = VSB/8" in list_dates.convert("A  57028615 8VSB")


MONDAY = datetime(2026, 12, 28, 4, 23, tzinfo=timezone.utc)
SKV = {"commit": "1" * 40, "lists": {"cables": [{"key": "NL-skv", "content": "0" * 16, "date": "2018-03-09"}]}}


@pytest.fixture
def look_up(repo, tmp_path, monkeypatch):
	"""look_up(days since the last time) -> the new file or None; another-list can not be downloaded."""
	repo("2015-01-01", {"dvb-c/nl-Ziggo": NEW.format(474), "dvb-t/nl-Smilde": "[C]\nDELIVERY_SYSTEM = DVBT2\nFREQUENCY = 474000000\n",
		"atsc/kr-Cable-8VSB": "[C]\nDELIVERY_SYSTEM = DVBC/ANNEX_B\nFREQUENCY = 57000000\nMODULATION = VSB/8\n"})
	monkeypatch.setattr(list_dates, "REPOSITORIES", {"another-list": str(tmp_path / "gone"), "dtv-scan-tables": repo.path})
	previous, out = tmp_path / "previous.json", tmp_path / "out.json"

	def run(days=None, text=None):
		if days is not None:
			text = list_dates.dumps({"another-list": SKV}, (MONDAY - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"))
		if text is not None:
			previous.write_text(text)
		assert list_dates.main([str(previous), str(out)], MONDAY) == 0
		return list_ages.read(str(out)) if out.exists() else None
	return run


def test_a_source_that_fails_keeps_its_days_and_the_other_one_is_new(look_up, capsys):
	found = look_up(days=7)
	assert found["another-list"]["cables"] == {"NL-skv": ("0" * 16, Day("2018-03-09"))}
	assert found["dtv-scan-tables"]["cables"]["NL-ziggo"][1] == Day("2015-01-01", True)
	assert "::warning::another-list" in capsys.readouterr().out


def test_nobody_is_asked_twice_a_week_also_after_a_failure(look_up, monkeypatch, tmp_path):
	monkeypatch.setattr(list_dates, "REPOSITORIES", {"another-list": str(tmp_path / "gone")})
	assert look_up(days=7)["another-list"]  # it failed
	asked = json.loads((tmp_path / "out.json").read_text())["asked"]
	assert asked == "2026-12-28T04:23:00Z"
	(tmp_path / "out.json").unlink()
	monkeypatch.setattr(list_dates, "look_up", lambda *a: pytest.fail("asked"))
	assert look_up(days=6) is None


def test_the_first_time_and_a_broken_file(look_up):
	assert set(look_up()) == {"dtv-scan-tables"}
	assert set(look_up(text="{")) == {"dtv-scan-tables"}


def test_the_workflow_saves_the_file_and_the_results_run_reads_it():
	root = SCRIPT.parents[2]
	workflow = (root / ".github/workflows/cables-terrestrial-sources.yml").read_text()
	assert "list_dates.py sources-cache/list-dates.json out/list-dates.json" in workflow
	assert 'save_cache.sh "$RUNNER_TEMP/feeds/list-dates.json" cables-terrestrial/list-dates.json' in workflow
	assert '"$D/list-dates.json"' in (root / "scripts/common/fetch_cache.sh").read_text()
	assert "sources-cache/list-dates.json" in (root / "scripts/results/compare.sh").read_text()
