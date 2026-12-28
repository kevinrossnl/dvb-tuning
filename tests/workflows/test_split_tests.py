"""The tests divided over several jobs (tests/split_tests.py): every test is in exactly one part, also with pytest-xdist,
and scripts/checks/parts_complete.py is red when a part is missing or a test did not run."""
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import split_tests

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "checks" / "parts_complete.py"
spec = importlib.util.spec_from_file_location("parts_complete", SCRIPT)
complete = importlib.util.module_from_spec(spec)
spec.loader.exec_module(complete)

SAMPLE = """
import pytest
@pytest.mark.parametrize("n", range(30))
def test_number(n): pass
@pytest.mark.slow
def test_slow(): pass
@pytest.mark.skip
def test_skipped(): pass
@pytest.fixture
def no_go(): pytest.skip("not here")
def test_skipped_by_its_fixture(no_go): pass
"""


def pytest_run(folder, *args):
	"""A run of its own on a few tests, with the split_tests.py of this repository."""
	env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST", "COV", "COVERAGE"))}
	env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT / "tests"), env.get("PYTHONPATH")]))
	(folder / "conftest.py").write_text("import split_tests\npytest_addoption = split_tests.options\ndef pytest_configure(config):\n"
		"\tconfig.addinivalue_line('markers', 'slow: slow')\n\tconfig.pluginmanager.register(split_tests.SplitTests(config))\n")
	return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=folder, env=env, capture_output=True, text=True)


@pytest.mark.parametrize("workers", [(), ("-n", "2")], ids=["one process", "xdist"])
def test_the_parts_together_run_every_test_once(tmp_path, workers):
	(tmp_path / "test_sample.py").write_text(SAMPLE)
	reports = tmp_path / "reports"
	reports.mkdir()
	for k in (1, 2, 3):
		r = pytest_run(tmp_path, *workers, "--part", f"{k}/3", "--part-report", str(reports / f"{k}.json"))
		assert r.returncode == 0, r.stdout + r.stderr
	data = [json.loads(p.read_text()) for p in sorted(reports.glob("*.json"))]
	assert all(d["ran"] for d in data) and sorted(t for d in data for t in d["ran"]) == data[0]["found"] and len(data[0]["found"]) == 33
	r = subprocess.run([sys.executable, str(SCRIPT), str(reports)], capture_output=True, text=True)
	assert (r.returncode, r.stdout) == (0, "33 tests in 3 parts, every test once: 31 passed, 2 skipped\n"), r.stderr


def test_a_choice_of_tests_is_divided_too(tmp_path):
	(tmp_path / "test_sample.py").write_text(SAMPLE)
	r = pytest_run(tmp_path, "-m", "not slow", "--part-report", "all.json")
	assert r.returncode == 0, r.stdout + r.stderr
	data = json.loads((tmp_path / "all.json").read_text())
	assert len(data["found"]) == 32 and data["ran"] == data["found"]


def test_a_failed_part_leaves_no_report(tmp_path):
	(tmp_path / "test_sample.py").write_text("def test_red(): assert False\n")
	r = pytest_run(tmp_path, "-n", "2", "--part-report", "r.json")
	assert r.returncode == 1 and "1 failed" in r.stdout, r.stdout + r.stderr
	assert not (tmp_path / "r.json").exists()


@pytest.mark.parametrize("text", ["0/2", "3/2", "2", "/", "a/b", "1/0", "-1/2"])
def test_a_wrong_part_is_an_error(text):
	with pytest.raises(pytest.UsageError):
		split_tests.parse(text)


def report(part, ran, found=("a", "b", "c"), parts=2, **more):
	return {"format": 1, "part": part, "parts": parts, "found": list(found), "ran": list(ran), "skipped": 0, **more}


GOOD = [report(1, "ab"), report(2, "c")]


@pytest.mark.parametrize("reports, says", [
	([], "no part has a report"),
	(GOOD[:1], "the others failed or did not run"),
	([GOOD[0], GOOD[0]], "the others failed or did not run"),
	([report(1, "ab"), report(2, "")], "ran 0 times: c"),
	([report(1, "ab"), report(2, "bc")], "ran 2 times: b"),
	([report(1, "ab"), report(2, "cd")], "ran but not found: d"),
	([report(1, "ab"), report(2, "c", found="abcd")], "did not find the same tests"),
	([report(1, "ab"), report(2, "c", parts=3)], "a division in [2, 3] parts"),
	([report(1, "", found=""), report(2, "", found="")], "no tests found"),
	([report(1, "ab", format=2), GOOD[1]], "another format")])
def test_what_is_not_complete_is_red(reports, says, tmp_path, capsys):
	assert says in complete.problems(reports)[0]
	for i, r in enumerate(reports):
		(tmp_path / f"{i}.json").write_text(json.dumps(r))
	assert complete.main([str(tmp_path)]) == 1 and "::error::" in capsys.readouterr().out


def test_complete_parts_are_green():
	assert complete.problems(GOOD) == [] and complete.FORMAT == split_tests.REPORT_FORMAT


# --- the jobs ----------------------------------------------------------------------------------------------------------

def jobs(workflow):
	return yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))["jobs"]


def test_every_python_version_has_all_its_parts_and_a_job_unit():
	tests = jobs("tests.yml")
	parts = {}
	for x in tests["part"]["strategy"]["matrix"]["include"]:
		parts.setdefault((x["python"], x["os"]), []).append((x["part"], x["parts"]))
	for key, given in parts.items():
		assert given == [(k, len(given)) for k in range(1, len(given) + 1)], key
	assert list(parts) == [(x["python"], x["os"]) for x in tests["unit"]["strategy"]["matrix"]["include"]]


def test_the_fast_tests_have_all_their_parts():
	job = jobs("results.yml")["fast-tests"]
	given = job["strategy"]["matrix"]["part"]
	assert given == list(range(1, len(given) + 1)) and job["strategy"]["fail-fast"] is False
	step = next(s for s in job["steps"] if "pytest" in s.get("run", ""))
	assert step["run"].endswith(f' --part "$PART/{len(given)}"') and step["env"]["PART"] == "${{ matrix.part }}"


def test_the_job_unit_is_red_unless_every_part_passed_and_is_complete(tmp_path):
	"""unit is the required check: it always runs (a skipped job counts as passed), first looks at the result of the parts
	(a report of an earlier attempt of the run proves nothing) and then at their reports."""
	tests = jobs("tests.yml")
	unit = tests["unit"]
	assert unit["if"] == "always()" and unit["needs"] == "part" and "if" not in tests["part"] and "needs" not in tests["part"]
	first = unit["steps"][0]
	assert first["env"] == {"RESULT": "${{ needs.part.result }}"} and "if" not in first and "continue-on-error" not in first
	for result in ("success", "failure", "cancelled", "skipped", ""):
		r = subprocess.run(["bash", "-e", "-c", first["run"]], env={"PATH": os.environ["PATH"], "RESULT": result}, capture_output=True, text=True)
		assert (r.returncode == 0) == (result == "success"), (result, r.stdout)
	check = next(s for s in unit["steps"] if "parts_complete.py" in s.get("run", ""))
	download = next(s for s in unit["steps"] if (s.get("with") or {}).get("pattern", "").startswith("tests-"))
	for s in (check, download):
		assert "if" not in s and "continue-on-error" not in s
	assert unit["steps"].index(download) < unit["steps"].index(check)
	# the names of the uploads and of the downloads fit
	upload = next(s for s in tests["part"]["steps"] if (s.get("with") or {}).get("name", "").startswith("tests-"))
	assert upload["with"]["name"] == "tests-${{ matrix.python }}-${{ matrix.part }}" and upload["with"]["overwrite"] is True
	assert download["with"]["pattern"] == "tests-${{ matrix.python }}-*" and upload["with"]["if-no-files-found"] == "error"
	run = next(s for s in tests["part"]["steps"] if "pytest" in s.get("run", ""))["run"]
	assert re.search(r'--part "\$PART" --part-report "?(\S+?)"?$', run).group(1) == upload["with"]["path"]
