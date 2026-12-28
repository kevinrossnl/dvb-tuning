"""The SonarQube Cloud analysis in CI (sonar-project.properties, job sonar of tests.yml, docs/maintainers/code-analysis.md):
folders in sonar.sources and sonar.tests that exist and hold no wildcards, the other folders kept out, the coverage
report of the unit job, and an analysis only with the secret, of main or a pull request of this repository, never of a
fork."""
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "sonar-project.properties"
SCAN_ACTION = "SonarSource/sonarqube-scan-action@"


def properties():
	out = {}
	for line in FILE.read_text(encoding="utf-8").splitlines():
		line = line.strip()
		if not line or line.startswith("#"):
			continue
		key, _, value = line.partition("=")
		assert key.strip() not in out, "%s twice" % key
		out[key.strip()] = [part.strip() for part in value.split(",") if part.strip()]
	return out


def test_ci_analysis_only_no_automatic_analysis_file():
	# automatic analysis and an analysis in CI can not both be on: only the file of the scanner
	assert not (ROOT / ".sonarcloud.properties").exists()


def test_the_project_is_named_in_one_place():
	props = properties()
	org, key = props["sonar.organization"], props["sonar.projectKey"]
	assert len(org) == 1 and len(key) == 1 and key[0].startswith(org[0] + "_")
	workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text()
	assert "projectKey" not in workflow and "sonar.organization" not in workflow


def test_source_and_test_folders_exist_without_wildcards():
	props = properties()
	for key in ("sonar.sources", "sonar.tests"):
		for path in props[key]:
			assert "*" not in path and "?" not in path, path
			assert (ROOT / path).is_dir(), "%s: %s is no folder" % (key, path)


def test_agreed_folders_stay_out():
	props = properties()
	sources = props["sonar.sources"]
	for folder in ("inputs", "docs", "tests"):
		assert folder not in sources
		assert not any(path.startswith(folder + "/") for path in sources)
	assert {"inputs/**", "docs/**"} <= set(props["sonar.exclusions"])
	assert "tests/data/**" in props["sonar.test.exclusions"]
	for pattern in props["sonar.exclusions"] + props["sonar.test.exclusions"]:
		head = pattern.split("/", 1)[0]
		assert "*" in head or (ROOT / head).is_dir(), pattern


def jobs():
	return yaml.safe_load((ROOT / ".github" / "workflows" / "tests.yml").read_text())["jobs"]


NO_FORK = ("(github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository)"
	" || (github.event_name != 'pull_request' && github.ref == 'refs/heads/main')")


def test_the_unit_job_hands_over_a_relative_coverage_report():
	assert properties()["sonar.python.coverage.reportPaths"] == ["coverage.xml"]
	steps = jobs()["unit"]["steps"]
	pytest_step = next(s for s in jobs()["part"]["steps"] if "pytest" in s.get("run", ""))
	assert "--cov " in pytest_step["env"]["PYTEST_ADDOPTS"] and pytest_step["env"]["COVERAGE_DIR"] == "${{ github.workspace }}"
	combine = next(s for s in steps if "coverage combine" in s.get("run", ""))
	assert combine["env"]["COVERAGE_DIR"] == "${{ github.workspace }}"
	rewrite = next(s for s in steps if "coverage.xml" in s.get("run", ""))
	# paths relative to the root, not to each source folder of .coveragerc (ambiguous names), and the source "."
	assert "coverage xml --rcfile=/dev/null --data-file=.coverage -o coverage.xml" in rewrite["run"]
	assert "<source>$GITHUB_WORKSPACE</source>#<source>.</source>" in rewrite["run"]
	upload = next(s for s in steps if (s.get("with") or {}).get("name") == "coverage-xml")
	assert upload["with"]["path"] == "coverage.xml"
	# only for the runs the job sonar analyses (never a fork), and the upload only after the report was written
	assert rewrite["if"] == "steps.coverage.outcome == 'success' && (" + NO_FORK + ")"
	assert upload["if"] == "steps.%s.outcome == 'success'" % rewrite["id"]
	assert steps.index(combine) < steps.index(rewrite) < steps.index(upload)


def test_the_coverage_handover_never_fails_the_required_job_nor_skips_the_baseline():
	"""The analysis is advisory: its steps in the required unit job continue on an error, and they come after the steps
	that save the baseline of main (coverage-total), so a failure of the handover never fails unit or skips the
	baseline. The unit job holds no secret (a required check needs none): the job sonar checks SONAR_TOKEN."""
	unit = jobs()["unit"]
	steps = unit["steps"]
	handover = [s for s in steps if "coverage.xml" in s.get("run", "") or (s.get("with") or {}).get("name") == "coverage-xml"]
	assert len(handover) == 2 and all(s.get("continue-on-error") is True for s in handover)
	baseline = [s for s in steps if "--save-total" in s.get("run", "") or (s.get("with") or {}).get("name") == "coverage-total"]
	assert len(baseline) == 2
	assert max(steps.index(s) for s in baseline) < min(steps.index(s) for s in handover)
	assert "secrets." not in yaml.safe_dump(unit)
	download = next(s for s in jobs()["sonar"]["steps"] if str(s.get("uses", "")).startswith("actions/download-artifact"))
	assert download.get("continue-on-error") is True  # without the report: an analysis without coverage


def test_the_analysis_job_never_runs_for_a_fork_and_holds_the_token_in_one_step():
	job = jobs()["sonar"]
	assert job["needs"] == "unit"
	assert job["if"] == ("(github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == "
		"github.repository) || (github.event_name != 'pull_request' && github.ref == 'refs/heads/main')")
	assert job["permissions"] == {"contents": "read"}
	assert job["env"] == {"SONAR_CONFIGURED": "${{ secrets.SONAR_TOKEN != '' }}"}
	steps = job["steps"]
	scan = next(s for s in steps if str(s.get("uses", "")).startswith(SCAN_ACTION))
	assert scan["env"] == {"SONAR_TOKEN": "${{ secrets.SONAR_TOKEN }}"} and "with" not in scan
	with_token = [s for s in steps if "SONAR_TOKEN }}" in yaml.safe_dump(s)]
	assert with_token == [scan]
	for step in steps[1:-1]:  # the download, the move and the scan: only with the secret
		assert step["if"] == "env.SONAR_CONFIGURED == 'true'", step
	assert job["if"] == NO_FORK
	assert steps[-1]["if"] == "env.SONAR_CONFIGURED != 'true'"
	download = next(s for s in steps if str(s.get("uses", "")).startswith("actions/download-artifact"))
	assert download["with"]["path"] == "${{ runner.temp }}/coverage"
	assert steps[0]["with"]["fetch-depth"] == 0 and steps[0]["with"]["persist-credentials"] is False
