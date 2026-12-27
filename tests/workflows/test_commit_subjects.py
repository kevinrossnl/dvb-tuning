"""The fixed commit subjects of the bots (scripts/common/commit_subject.py, docs/maintainers/commit-subjects.md "Commit subjects")."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "common" / "commit_subject.py"
spec = importlib.util.spec_from_file_location("commit_subject", SCRIPT)
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


@pytest.mark.parametrize("args,expected", [
	(("results", "2026-12-13 15:46 UTC"), "results: 2026-12-13 15:46 UTC"),
	(("cache", "Open sources", "2026-12-13"), "cache: open sources: 2026-12-13"),
	(("feeds", "LyngSat", "2026-12-13"), "feeds: lyngsat: 2026-12-13"),
	(("fleets", "Spacecom-Amos", "2026-12-13"), "fleets: spacecom-amos: 2026-12-13"),
	(("receiver", "anna/vusolo4k", "12"), "receiver: anna/vusolo4k: transponders (#12)"),
	(("receiver", "anna/vusolo4k"), "receiver: anna/vusolo4k: transponders"),
	(("receiver", "anna/vusolo4k", "12", "services"), "receiver: anna/vusolo4k: transponders and services (#12)"),
	(("operators", "2026-12-14"), "operators: 2026-12-14"),
])
def test_subjects(args, expected):
	assert cs.subject(*args) == expected
	assert cs.check(expected) == args[0]


@pytest.mark.parametrize("text", ["Results 2026-12-13 15:46 UTC", "Feeds 2026-12-13: kingofsat",
	"Receiver vuuno4kse: transponders (#4)", "feeds: lyngsat: 13-12-2026", "receiver: anna: transponders",
	"receiver: anna/vusolo4k: services (#4)", "receiver: anna/vusolo4k: transponders and channels (#4)"])
def test_old_and_wrong_forms_are_refused(text):
	assert cs.check(text) is None


def test_invalid_values_are_refused():
	with pytest.raises(ValueError):
		cs.subject("feeds", "lyng sat", "2026-12-13")
	with pytest.raises(ValueError):
		cs.subject("deploy", "x")
	with pytest.raises(ValueError):
		cs.subject("fleets", "spacecom (amos)", "2026-12-13")
	assert cs.check("fleets: arabsat: 13-12-2026") is None and cs.check("Fleets: arabsat: 2026-12-13") is None


def test_command_line():
	r = subprocess.run([sys.executable, str(SCRIPT), "feeds", "kingofsat", "2026-12-13"], capture_output=True, text=True)
	assert r.returncode == 0 and r.stdout.strip() == "feeds: kingofsat: 2026-12-13"
	assert subprocess.run([sys.executable, str(SCRIPT), "--check", "Feeds 2026-12-13: kingofsat"], capture_output=True).returncode == 1


def test_workflows_use_the_fixed_subjects():
	results = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert "commit_subject.py results" in results and "commit_subject.py cache" in results
	assert '"Results $when"' not in results and "cache of the results workflow" not in results
	assert "commit_subject.py operators" in (ROOT / ".github" / "workflows" / "satellites-operators.yml").read_text()
	merge = (ROOT / ".github" / "workflows" / "receiver-uploads.yml").read_text()
	m = re.search(r'--subject "([^"]+)"', merge)
	for what in ("transponders", "transponders and services"):  # the two values the check job gives
		subject = m.group(1).replace("$NAME", "anna/vusolo4k").replace("$NUMBER", "7").replace("$WHAT", what)
		assert m and cs.check(subject) == "receiver", subject


def test_maintaining_documents_the_convention():
	text = (ROOT / "docs" / "maintainers" / "commit-subjects.md").read_text()
	assert text.startswith("# Commit subjects")
	for example in ("feeds: lyngsat: 2026-12-13", "fleets: arabsat: 2026-12-13", "receiver: <account>/<receiver>: transponders (#N)", "results: 2026-12-13 15:46 UTC",
			"operators: 2026-12-14"):
		assert example in text
