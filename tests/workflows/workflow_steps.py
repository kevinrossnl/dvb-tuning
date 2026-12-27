"""Run the shell of a workflow step in a test, with stand-ins for gh and for the scripts it calls (used by
test_receiver_uploads_steps.py and test_results_steps.py)."""
import os
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def job(workflow, name):
	return yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))["jobs"][name]


def step(workflow, job_name, text):
	"""The one step of the job whose script holds text (its name may change)."""
	found = [s for s in job(workflow, job_name)["steps"] if text in s.get("run", "")]
	assert len(found) == 1, f"{workflow}, job {job_name}: {len(found)} steps with {text!r}"
	return found[0]


def script(path, text):
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(text, encoding="utf-8")
	path.chmod(0o755)


def run(step_, work, **env):
	"""The script of a step as GitHub runs it (bash -e), in the folder work; its /tmp is work/tmp, so tests that run at
	the same time do not share files. Commands in work/bin come first. -> the finished process"""
	(work / "tmp").mkdir(exist_ok=True)
	text = step_["run"].replace("/tmp/", f"{work}/tmp/")
	assert "${{" not in text  # every value comes in through the environment
	missing = set(step_.get("env") or {}) - set(env)
	assert not missing, f"the step has more variables than the test gives: {sorted(missing)}"
	full = dict(os.environ, PATH=f"{work / 'bin'}:{os.environ['PATH']}", GITHUB_OUTPUT=str(work / "output"),
		CALLS=str(work / "calls"), **env)
	return subprocess.run(["bash", "-e", "-c", text], cwd=work, env=full, capture_output=True, text=True, timeout=120)


def outputs(work):
	path = work / "output"
	return dict(line.split("=", 1) for line in path.read_text().splitlines()) if path.exists() else {}


def calls(work):
	path = work / "calls"
	return path.read_text() if path.exists() else ""
