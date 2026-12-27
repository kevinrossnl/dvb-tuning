"""scripts/satellites/position_issues.py: an issue for every position that lost its active object (information only)."""
import importlib.util
import io
import json
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def script(name):
	spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "scripts" / name)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


# --- issues for positions that lost their active object ---

def rows(*items):
	return {"generated": "2026-12-14 10:00 UTC", "positions": [{"position": pos, "status": st, "name": f"sat {pos}",
		"real": pos / 10, "band": "Ku", "itu": []} for pos, st in items]}


class Answer(io.BytesIO):
	def __enter__(self):
		return self

	def __exit__(self, *args):
		return False


def fake_api(existing=()):
	calls = []

	def opener(req):
		calls.append((req.get_method(), req.full_url, json.loads(req.data) if req.data else None))
		if req.get_method() == "GET":
			return Answer(json.dumps([{"body": f"<!-- position-check:{pos} -->\ntext"} for pos in existing]).encode())
		if req.full_url.endswith("/labels"):
			raise urllib.error.HTTPError(req.full_url, 422, "exists", {}, None)
		return Answer(b"{}")
	return opener, calls


def test_issue_for_a_position_that_lost_its_object(tmp_path):
	mod = script("satellites/position_issues.py")
	prev, cur = tmp_path / "prev.json", tmp_path / "cur.json"
	prev.write_text(json.dumps(rows((192, "OK"), (450, "OK"), (130, "no active object found"), (282, "OK"))))
	cur.write_text(json.dumps(rows((192, "OK"), (450, "no active object found"), (130, "no active object found"),
		(282, "unknown"))))
	opener, calls = fake_api()
	assert mod.run(str(prev), str(cur), "o/r", "t", opener=opener, out=lambda *a: None) == [450]
	posts = [c for c in calls if c[0] == "POST" and c[1].endswith("/issues")]
	assert len(posts) == 1 and posts[0][2]["labels"] == ["position-check"]
	assert "45.0E" in posts[0][2]["title"] and "<!-- position-check:450 -->" in posts[0][2]["body"]
	assert "Information only" in posts[0][2]["body"]
	# Already open: no second issue.
	opener, calls = fake_api(existing=[450])
	assert mod.run(str(prev), str(cur), "o/r", "t", opener=opener, out=lambda *a: None) == []
	assert not [c for c in calls if c[1].endswith("/issues")]


def test_issues_never_fail(tmp_path):
	mod = script("satellites/position_issues.py")
	lines = []
	assert mod.run(str(tmp_path / "missing.json"), str(tmp_path / "x.json"), "o/r", "t", out=lines.append) == []
	assert "not readable" in lines[0]
	prev, cur = tmp_path / "prev.json", tmp_path / "cur.json"
	prev.write_text(json.dumps(rows((450, "OK"))))
	cur.write_text(json.dumps(rows((450, "no active object found"))))

	def broken(req):
		raise urllib.error.URLError("down")
	lines = []
	assert mod.run(str(prev), str(cur), "o/r", "t", opener=broken, out=lines.append) == []
	assert "not (all) opened" in lines[-1]
	lines = []
	mod.run(str(prev), str(cur), "o/r", "", out=lines.append)  # no token: only printed
	assert lines[0].startswith("would open: Position check: no active object at 45.0E")


def test_results_workflow_opens_issues():
	text = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert "issues: write" in text and "scripts/satellites/position_issues.py state/previous-positions.json out/metadata/satellites-positions.json" in text
	assert "git show FETCH_HEAD:metadata/satellites-positions.json > state/previous-positions.json" in text
