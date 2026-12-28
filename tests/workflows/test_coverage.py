"""The code coverage of the unit tests: measured with Python 3.14 in tests.yml with .coveragerc, the
summary in the job summary (scripts/checks/coverage_summary.py), the HTML report as an artifact; information only."""
import configparser
import importlib.util
import json
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("coverage_summary", ROOT / "scripts" / "checks" / "coverage_summary.py")
summary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(summary)


def report():
	def f(lines, covered, branches=0, cbranches=0):
		pct = 100.0 * (covered + cbranches) / (lines + branches) if lines + branches else 100.0
		return {"summary": {"num_statements": lines, "covered_lines": covered, "num_branches": branches,
			"covered_branches": cbranches, "percent_covered": pct}}
	return {"totals": {"percent_covered": 75.0, "covered_lines": 70, "num_statements": 100, "covered_branches": 5,
		"num_branches": 0}, "files": {"dvbgen/a.py": f(50, 45), "dvbgen/b.py": f(10, 10), "scripts/x.py": f(40, 15, 10, 5)}}


def test_the_summary_has_the_total_the_parts_and_the_lowest_files():
	text = summary.markdown(report(), lowest=2)
	assert text.startswith("## Code coverage of the unit tests") and "**75.0%**" in text
	assert "| generator (dvbgen) | 2 | 91.7% |" in text and "| scripts | 1 | 40.0% |" in text
	assert "shared client code" not in text  # no files of that part in the report
	lowest = text[text.index("lowest coverage"):]
	assert lowest.index("`scripts/x.py`") < lowest.index("`dvbgen/a.py`") and "`dvbgen/b.py`" not in lowest
	assert "Information only" in text


def test_the_command_line_never_fails_on_the_numbers(tmp_path, capsys):
	path = tmp_path / "coverage.json"
	path.write_text(json.dumps(report()))
	assert summary.main([str(path)]) == 0 and "**75.0%**" in capsys.readouterr().out
	assert summary.main([str(tmp_path / "missing.json")]) == 1
	assert summary.main([]) == 2


def test_the_parts_measure_on_314_and_the_unit_job_publishes_one_report():
	jobs = yaml.safe_load((ROOT / ".github" / "workflows" / "tests.yml").read_text())["jobs"]
	part, unit = jobs["part"], jobs["unit"]
	step = next(s for s in part["steps"] if "pytest" in s.get("run", ""))
	assert step["env"]["PYTEST_ADDOPTS"] == "${{ matrix.python == '3.14' && '--cov --cov-config=.coveragerc --cov-report=' || '' }}"
	# from Python 3.14 coverage.py measures branches with sys.monitoring; on an older version it would trace, twice as slow
	assert step["env"]["COVERAGE_CORE"] == "${{ matrix.python == '3.14' && 'sysmon' || '' }}"
	assert step["env"]["COVERAGE_DIR"] == "${{ github.workspace }}"
	parts = [x for x in part["strategy"]["matrix"]["include"] if x["python"] == "3.14"]
	rename = next(s for s in part["steps"] if "mv .coverage " in s.get("run", ""))
	data = next(s for s in part["steps"] if (s.get("with") or {}).get("name", "").startswith("coverage-data-"))
	assert rename["run"] == 'mv .coverage "coverage-part-$PART.data"' and data["with"]["path"] == "coverage-part-${{ matrix.part }}.data"
	combine = next(s for s in unit["steps"] if "coverage combine" in s.get("run", ""))
	assert f'[ "$#" = {len(parts)} ]' in combine["run"] and "coverage html" in combine["run"] and "json -q -o coverage.json" in combine["run"]
	names = [s.get("name", "") for s in unit["steps"]]
	summ = next(s for s in unit["steps"] if "coverage_summary.py" in s.get("run", "") and "--save-total" not in s["run"])
	assert summ["if"] == "steps.coverage.outcome == 'success'" and '>> "$GITHUB_STEP_SUMMARY"' in summ["run"]
	upload = next(s for s in unit["steps"] if str(s.get("uses", "")).startswith("actions/upload-artifact")
		and s["with"]["name"] == "coverage-html")
	assert upload["with"]["path"] == "coverage-html/" and upload["if"] == "steps.coverage.outcome == 'success'"
	assert names.index(summ["name"]) > names.index(combine["name"])
	# information only: after the check of the parts no step of the coverage makes the required job red
	check = next(i for i, s in enumerate(unit["steps"]) if "parts_complete.py" in s.get("run", ""))
	for s in unit["steps"][check + 1:]:
		assert s.get("continue-on-error") is True or s["run"].endswith("|| true"), s["name"]
	# no lower bound: no --cov-fail-under anywhere
	assert "fail-under" not in (ROOT / ".github" / "workflows" / "tests.yml").read_text()
	assert "fail_under" not in (ROOT / ".coveragerc").read_text()


def test_the_configuration_measures_the_code_and_also_subprocesses():
	c = configparser.ConfigParser()
	c.read(ROOT / ".coveragerc")
	sources = c["run"]["source"].split()
	assert {"dvbgen", "clients/common", "clients/enigma2/plugin/ChannelListsUpdate", "scripts"} <= set(sources)
	assert all((ROOT / s).is_dir() for s in sources)
	assert c["run"]["patch"] == "subprocess" and c["run"]["branch"] == "True"
	assert c["run"]["data_file"] == "${COVERAGE_DIR-.}/.coverage"
	assert c["html"]["directory"] == "coverage-html"


# a drop of more than 0.5 percentage point compared with main only warns in the job
# summary; the run stays green. The baseline is the total of the newest successful main run (artifact coverage-total).
spec_b = importlib.util.spec_from_file_location("coverage_baseline", ROOT / "scripts" / "checks" / "coverage_baseline.py")
baseline = importlib.util.module_from_spec(spec_b)
spec_b.loader.exec_module(baseline)


def test_a_drop_of_more_than_half_a_point_warns_but_never_fails(tmp_path):
	text = summary.markdown(report(), base={"percent_covered": 75.6, "sha": "a" * 40})
	assert "[!WARNING]" in text and "0.6 percentage points" in text and "aaaaaaa" in text
	text = summary.markdown(report(), base={"percent_covered": 75.5, "sha": "a" * 40})  # exactly 0.5: no warning
	assert "[!WARNING]" not in text and "-0.5 pp" in text
	text = summary.markdown(report(), base={"percent_covered": 74.0, "sha": "b" * 40})
	assert "[!WARNING]" not in text and "+1.0 pp" in text
	text = summary.markdown(report(), base=None)
	assert "[!WARNING]" not in text and "No coverage of main to compare with" in text
	cov, base = tmp_path / "coverage.json", tmp_path / "base.json"
	cov.write_text(json.dumps(report()))
	base.write_text(json.dumps({"percent_covered": 99.0, "sha": "c" * 40}))
	assert summary.main([str(cov), "--baseline", str(base)]) == 0
	assert summary.main([str(cov), "--baseline", str(tmp_path / "missing.json")]) == 0  # no baseline: no comparison


def test_the_total_of_a_run_is_saved_for_the_next_comparison(tmp_path, monkeypatch):
	cov, out = tmp_path / "coverage.json", tmp_path / "coverage-total.json"
	cov.write_text(json.dumps(report()))
	monkeypatch.setenv("GITHUB_SHA", "d" * 40)
	assert summary.main([str(cov), "--save-total", str(out)]) == 0
	assert json.loads(out.read_text()) == {"percent_covered": 75.0, "sha": "d" * 40}


def artifact(id_, run, branch="main", created="2026-12-20T10:00:00Z", expired=False, repo=1):
	return {"id": id_, "name": "coverage-total", "expired": expired, "created_at": created,
		"archive_download_url": f"https://api.example/artifacts/{id_}/zip",
		"workflow_run": {"id": run, "head_branch": branch, "head_sha": "e" * 40, "repository_id": repo, "head_repository_id": repo}}


def test_the_baseline_is_the_newest_artifact_of_main_from_this_repository():
	arts = [artifact(1, 10, created="2026-12-19T10:00:00Z"), artifact(2, 11, created="2026-12-20T10:00:00Z"),
		artifact(3, 12, branch="feature", created="2026-12-20T11:00:00Z"),
		artifact(4, 13, created="2026-12-20T12:00:00Z", expired=True),
		artifact(5, 14, created="2026-12-20T13:00:00Z", repo=2),  # a fork's branch called main
		artifact(6, 15, created="2026-12-20T14:00:00Z")]  # this run itself
	arts[4]["workflow_run"]["repository_id"] = 1
	assert baseline.pick(arts, current_run=15)["id"] == 2
	assert baseline.pick([], current_run=15) is None


def test_the_baseline_download_never_fails_the_run(tmp_path, monkeypatch):
	monkeypatch.delenv("GITHUB_TOKEN", raising=False)
	assert baseline.main([str(tmp_path / "base.json")]) == 0 and not (tmp_path / "base.json").exists()
	monkeypatch.setenv("GITHUB_TOKEN", "x")
	monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
	monkeypatch.setattr(baseline, "api", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
	assert baseline.main([str(tmp_path / "base.json")]) == 0 and not (tmp_path / "base.json").exists()


def test_the_token_is_not_sent_along_a_redirect_of_the_download():
	req = baseline.request("https://api.github.com/x", "secret")
	assert "Authorization" not in req.headers and req.unredirected_hdrs.get("Authorization") == "Bearer secret"


def test_the_unit_job_compares_with_main_and_saves_the_total_of_main():
	data = yaml.safe_load((ROOT / ".github" / "workflows" / "tests.yml").read_text())
	unit = data["jobs"]["unit"]
	assert unit["permissions"] == {"contents": "read", "actions": "read"}  # actions: read lists the artifacts
	names = [s.get("name", "") for s in unit["steps"]]
	fetch = next(s for s in unit["steps"] if "coverage_baseline.py" in s.get("run", ""))
	summ = next(s for s in unit["steps"] if "coverage_summary.py" in s.get("run", "") and "--baseline" in s["run"])
	assert fetch["env"]["GITHUB_TOKEN"] == "${{ github.token }}" and "|| true" in fetch["run"]
	assert names.index(fetch["name"]) < names.index(summ["name"])
	assert "|| true" in summ["run"]
	save = next(s for s in unit["steps"] if str(s.get("uses", "")).startswith("actions/upload-artifact")
		and s["with"]["name"] == "coverage-total")
	assert save["if"] == "steps.coverage.outcome == 'success' && github.ref == 'refs/heads/main' && github.event_name != 'pull_request'"
	assert save["with"]["path"] == "coverage-total.json" and int(save["with"]["retention-days"]) >= 30
	assert "fail-under" not in (ROOT / ".github" / "workflows" / "tests.yml").read_text()
