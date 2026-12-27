"""A run by hand on another branch writes nothing: no branch, no pull request, and no request to a source that the record of
the cache branch would then not know."""
from pathlib import Path

import pytest
import yaml

FOLDER = Path(__file__).resolve().parents[2] / ".github" / "workflows"
MAIN = "github.ref == 'refs/heads/main'"


def jobs(name):
	return yaml.safe_load((FOLDER / name).read_text(encoding="utf-8"))["jobs"]


def conditions(job):
	"""The parts of an "if" that must all be true; one with another operator is a single part."""
	text = str(job.get("if", ""))
	assert "||" not in text, "this test only reads conditions with &&"
	return [part.strip() for part in text.split("&&")]


@pytest.mark.parametrize("name, expected", [("cables-terrestrial-sources.yml", {"save"}), ("satellites-operators.yml", {"pull-request"})])
def test_a_job_that_writes_only_runs_on_main(name, expected):
	writing = {job: about for job, about in jobs(name).items() if "write" in (about.get("permissions") or {}).values()}
	assert set(writing) == expected
	for job, about in writing.items():
		assert MAIN in conditions(about), job
		assert "always()" in conditions(about), job  # on main it still saves what a failed run has


def test_another_branch_asks_no_official_source():
	"""Every source is asked at most once a week. Only main saves the record of the requests, so only main asks."""
	assert MAIN in conditions(jobs("cables-terrestrial-sources.yml")["build"])
