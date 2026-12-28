"""scripts/results/monitor.py: the load of the project in the report, an issue past a threshold."""
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("monitor", ROOT / "scripts" / "results" / "monitor.py")
monitor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def fake(prs=3, failed=1, remaining=900, limit=1000, size_kb=40960, wait_minutes=(1, 2, 45), results_minutes=(), vdr_files=2):
	# As the API answers: a first attempt has run_started_at equal to created_at, however long its jobs waited; a job has
	# created_at (ready to run) and started_at (a runner took it), and a skipped job both at the end of the run.
	runs = [{"id": i, "path": ".github/workflows/receiver-uploads.yml", "conclusion": "failure" if i < failed else "success",
		"created_at": "2026-12-14T10:00:00Z", "run_started_at": "2026-12-14T10:00:00Z", "run_attempt": 1} for i, w in enumerate(wait_minutes)]
	runs += [{"id": 100 + i, "path": ".github/workflows/results.yml", "conclusion": "success", "created_at": "2026-12-14T10:00:00Z",
		"run_started_at": "2026-12-14T10:01:00Z", "updated_at": f"2026-12-14T10:{m + 1:02d}:00Z"} for i, m in enumerate(results_minutes)]
	pulls = [{"created_at": "2026-12-14T09:00:00Z"}] * prs + [{"created_at": "2026-12-12T09:00:00Z"}] * 120
	answers = {
		"rate_limit": {"resources": {"core": {"remaining": remaining, "limit": limit}}},
		"repos/o/r": {"size": size_kb},
		"repos/o/r/git/trees/results?recursive=1": {"truncated": False, "tree": [{"type": "tree", "path": "formats/vdr"},
			{"type": "blob", "path": "README.md", "size": 200000}, {"type": "blob", "path": "formats/README.md", "size": 1000}]
			+ [{"type": "blob", "path": f"formats/vdr/dvb-t/{i}.conf", "size": 1000} for i in range(vdr_files)]},
	}

	def page(items, path):
		"""Like the API: at most per_page=100 items per page, page=1 when not given."""
		assert "per_page=100" in path
		n = int(path.split("page=")[-1]) if "&page=" in path else 1
		return items[(n - 1) * 100:n * 100]

	def api(path):
		if path.startswith("repos/o/r/pulls?state=all&sort=created&direction=desc&per_page=100"):
			return page(pulls, path)
		if path.startswith("repos/o/r/actions/runs?created="):
			assert "2026-12-13T12:00:00Z" in path
			return {"total_count": len(runs), "workflow_runs": page(runs, path)}
		if path.startswith("repos/o/r/actions/runs/"):
			assert path.endswith("/jobs?per_page=100")
			number = int(path.split("/")[-2])
			wait = wait_minutes[number] if number < len(wait_minutes) else 0
			job = {"status": "completed", "run_attempt": 1, "created_at": "2026-12-14T10:00:01Z", "started_at": f"2026-12-14T10:{wait:02d}:01Z"}
			return {"jobs": [dict(job, name="check", conclusion="success"), dict(job, name="merge", conclusion="failure"),
				dict(job, name="report", conclusion="skipped", created_at="2026-12-14T10:59:00Z", started_at="2026-12-14T10:58:59Z")]}
		return answers[path]
	return api


def test_measure_and_report():
	values = monitor.measure(fake(), "o/r", NOW)
	assert values["pull_requests_24h"] == 3 and values["failed_merges_24h"] == 1
	assert values["api_remaining_share"] == 0.9 and values["repo_size_mb"] == 40.0
	assert values["queue_max_minutes"] == 45.0 and values["queue_median_minutes"] == 2.0 and values["runs_24h"] == 3
	assert values["errors"] == []
	text = monitor.markdown(values)
	assert text.startswith("## Monitoring") and "| Pull requests | 3 | more than 200 |" in text
	assert "| API requests left this hour | 900 of 1000 | less than 0.2 |" in text
	assert "| Jobs, wait for a runner | 3 runs, median 2.0 min, longest 45.0 min (past the threshold) |" in text  # 45 > 30 minutes
	assert [a[0] for a in monitor.alerts(values)] == ["queue_max_minutes"]


def test_a_run_started_again_and_a_job_without_a_runner_yet_are_no_wait_in_the_queue():
	"""A second attempt lists the jobs it did not run again with the new created_at and the old started_at."""
	api = fake(wait_minutes=(1, 2))
	asked = []
	def answers(path):
		answer = api(path) if "/runs/9/" not in path else None
		if path.startswith("repos/o/r/actions/runs?created="):
			answer = {"workflow_runs": answer["workflow_runs"] + [{"id": 9, "path": "x", "conclusion": "success", "run_attempt": 2,
				"created_at": "2026-12-13T13:00:00Z", "run_started_at": "2026-12-14T11:00:00Z"}]}
		elif "/runs/1/" in path:
			answer["jobs"].append({"name": "waits", "status": "queued", "conclusion": None, "created_at": "2026-12-14T10:00:00Z",
				"started_at": None})
		asked.append(path)
		return answer
	values = monitor.measure(answers, "o/r", NOW)
	assert values["queue_max_minutes"] == 2.0 and values["runs_24h"] == 3 and values["errors"] == []
	assert not [p for p in asked if "/runs/9/" in p]


def test_the_jobs_of_a_run_are_asked_once_and_of_the_newest_runs_only():
	api, asked = fake(prs=0, failed=5, wait_minutes=[1] * 150), []
	values = monitor.measure(lambda path: asked.append(path) or api(path), "o/r", NOW)
	jobs = [p for p in asked if "/jobs" in p]
	assert len(jobs) == len(set(jobs)) == monitor.MAX_QUEUE_LOOKUPS
	assert values["failed_merges_24h"] == 5 and values["queue_max_minutes"] == 1.0


def test_more_than_one_page_of_pull_requests_and_runs_is_counted():
	"""One page has at most 100 items, so the threshold of 200 pull requests a day could never be reached."""
	values = monitor.measure(fake(prs=250, wait_minutes=[1] * 150), "o/r", NOW)
	assert values["pull_requests_24h"] == 250 and values["runs_24h"] == 150
	assert "pull_requests_24h" in [a[0] for a in monitor.alerts(values)]


def test_thresholds():
	values = monitor.measure(fake(prs=250, failed=3, remaining=100, size_kb=2_000_000, wait_minutes=(1, 2, 3)), "o/r", NOW)
	assert [a[0] for a in monitor.alerts(values)] == ["pull_requests_24h", "api_remaining_share", "repo_size_mb"]


def test_the_page_of_the_maintainers_has_every_threshold():
	page = (ROOT / "docs" / "maintainers" / "monitoring.md").read_text(encoding="utf-8")
	limits = [line.split("|")[2].strip() for line in page.splitlines() if line.startswith("| ")]
	for name, (limit, side, _why) in monitor.THRESHOLDS.items():
		shown = f"{'more' if side == 'above' else 'less'} than {limit:.0%}" if limit < 1 else f"more than {limit}"
		assert any(re.match(re.escape(shown) + r"(?!\d)", cell) for cell in limits), name


def test_a_value_that_can_not_be_read_is_named_and_never_fails():
	def api(path):
		if path == "rate_limit":
			raise OSError("no network")
		return fake()(path)
	values = monitor.measure(api, "o/r", NOW)
	assert values["api_remaining_share"] is None and "api_remaining_share: OSError: no network" in values["errors"][0]
	assert "not measured" in monitor.markdown(values) and "Not measured: api_remaining_share" in monitor.markdown(values)


def test_the_size_of_the_results_branch_per_format():
	values = monitor.measure(fake(wait_minutes=(1,)), "o/r", NOW)
	assert values["results_folders"] == {"formats/vdr": {"files": 2, "bytes": 2000}, "top level": {"files": 2, "bytes": 201000}}
	assert values["errors"] == [] and monitor.alerts(values) == []
	text = monitor.markdown(values)
	assert "| formats/vdr | 2 | 0.0 MB |" in text and "| total | 4 | 0.2 MB |" in text


def test_a_format_that_grows_past_its_threshold_opens_the_issue_and_nothing_else():
	budget = monitor.perf_budget.load(monitor.perf_budget.BUDGETS)["results"]
	limit = int(budget["folders"]["formats/vdr"]["files"] * budget["limit"])
	quiet = monitor.measure(fake(wait_minutes=(1,), vdr_files=limit), "o/r", NOW)
	assert monitor.alerts(quiet) == []
	values = monitor.measure(fake(wait_minutes=(1,), vdr_files=limit + 1), "o/r", NOW)
	assert [(a[0], a[1], a[2]) for a in monitor.alerts(values)] == [("results_folders formats/vdr files", limit + 1, limit)]
	assert f"| formats/vdr | {limit + 1} (past the threshold) |" in monitor.markdown(values)
	issues = Issues()
	assert report(values, issues) == "opened"
	assert "files in formats/vdr of the results branch" in issues.issues[0]["body"]


def test_a_list_of_files_that_is_cut_off_is_not_measured():
	def api(path):
		return {"truncated": True, "tree": []} if "/git/trees/" in path else fake(wait_minutes=(1,))(path)
	values = monitor.measure(api, "o/r", NOW)
	assert values["results_folders"] is None and "cut off" in values["errors"][0] and monitor.alerts(values) == []


def test_the_duration_of_the_results_runs():
	values = monitor.measure(fake(wait_minutes=(1,), results_minutes=(4, 5, 40)), "o/r", NOW)
	assert values["results_run_minutes"] == 5.0 and monitor.alerts(values) == []  # one slow run is no signal
	values = monitor.measure(fake(wait_minutes=(1,), results_minutes=(16, 20, 40)), "o/r", NOW)
	assert [a[0] for a in monitor.alerts(values)] == ["results_run_minutes"]
	# no run published in these 24 hours: nothing to say
	assert monitor.measure(fake(wait_minutes=(1,)), "o/r", NOW)["results_run_minutes"] is None


class Issues:
	"""The issues of a repository: what the script reads is what it wrote before."""

	def __init__(self, issues=()):
		self.issues, self.comments, self.calls = [dict(i) for i in issues], [], []

	def __call__(self, req):
		method, path = req.get_method(), req.full_url.split("/repos/o/r/")[1]
		data = json.loads(req.data) if req.data else None
		self.calls.append((method, path))
		answer = {}
		if method == "GET":
			answer = self.issues
		elif method == "POST" and path == "issues":
			self.issues.append(dict(data, number=len(self.issues) + 1))
		elif method == "POST" and path.endswith("/comments"):
			self.comments.append((int(path.split("/")[1]), data["body"]))
		elif method == "PATCH":
			next(i for i in self.issues if i["number"] == int(path.split("/")[1])).update(data)

		class Answer:
			__enter__ = lambda s: s
			__exit__ = lambda s, *a: False
			read = lambda s: json.dumps(answer).encode()
		return Answer()


def report(values, issues):
	return monitor.issue(values, "o/r", "t", opener=issues, out=lambda *_: None)


def test_one_issue_and_a_comment_only_for_a_value_that_was_not_reported_yet():
	many = dict(monitor.measure(fake(prs=250, wait_minutes=(1,)), "o/r", NOW))
	issues = Issues()
	assert report(many, issues) == "opened"
	assert issues.issues[0]["labels"] == ["monitoring"] and "receiver pull requests a day" in issues.issues[0]["body"]
	# the same value stays past its threshold for days: the issue says so already
	for n in range(3):
		assert report(dict(many, pull_requests_24h=251 + n), issues) == ""
	assert issues.comments == [] and len(issues.issues) == 1
	issues.issues[0]["body"] = issues.issues[0]["body"].replace("\n", "\r\n") + "\r\n\r\na note"  # edited on the website
	assert report(many, issues) == ""
	# another value: one comment, that names only what is new
	large = dict(many, repo_size_mb=1200)
	assert report(large, issues) == "commented" and report(large, issues) == ""
	((number, text),) = issues.comments
	assert number == 1 and "size of the repository" in text and "receiver pull requests a day" not in text
	assert "receiver pull requests a day" in issues.issues[0]["body"]  # the text of the issue stays
	# both again after a value was within its threshold in between
	assert report(dict(large, pull_requests_24h=3), issues) == "" and report(large, issues) == ""


def test_an_issue_that_names_no_values_gets_one_comment():
	issues = Issues([{"number": 7, "body": monitor.MARKER + "\nolder"}, {"number": 8, "body": None}])
	many = monitor.measure(fake(prs=250, wait_minutes=(1,)), "o/r", NOW)
	assert report(many, issues) == "commented" and report(many, issues) == ""
	assert [n for n, _ in issues.comments] == [7] and "older" in issues.issues[0]["body"]


def test_no_issue_with_every_value_within_its_threshold():
	issues = Issues()
	assert report(monitor.measure(fake(wait_minutes=(1,)), "o/r", NOW), issues) == "" and issues.calls == []


def test_command_line_without_a_readable_file_does_nothing(tmp_path):
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "monitor.py"), "issue", str(tmp_path / "x.json"), "--repo", "o/r"],
		capture_output=True, text=True)
	assert r.returncode == 0 and "not readable" in r.stdout


def test_the_load_goes_to_the_page_about_the_run(tmp_path, monkeypatch, capsys):
	monkeypatch.setattr(monitor, "gh_api", fake(wait_minutes=(1,)))
	(tmp_path / "reports").mkdir()
	(tmp_path / "reports" / "run.md").write_text("# The run\n")
	(tmp_path / "README.md").write_text("# DVB lists\n")
	assert monitor.main(["collect", "--repo", "o/r", "--out", str(tmp_path), "--now", "2026-12-14T12:00:00Z"]) == 0
	assert (tmp_path / "reports" / "run.md").read_text().startswith("# The run\n\n## Monitoring\n")
	assert (tmp_path / "README.md").read_text() == "# DVB lists\n" and (tmp_path / "monitor.json").exists()


def test_a_weekly_source_that_is_silent_for_two_weeks_opens_the_issue(tmp_path):
	(tmp_path / "metadata").mkdir()
	(tmp_path / "metadata" / "run.json").write_text(json.dumps({"sources": [{"name": "fi-traficom", "read": "2026-12-01"},
		{"name": "se-teracom", "read": "2026-12-14"}, {"name": "gb-ofcom", "read": "2026-01-01"}, {"name": "th-nbtc", "state": "not delivered"}]}))
	today = datetime(2026, 12, 27, tzinfo=timezone.utc)
	assert monitor.silent_sources(tmp_path, today) == {"fi-traficom": "2026-12-01"}  # gb-ofcom: the maintainers deliver it
	assert monitor.silent_sources(tmp_path / "none", today) == {}
	found = monitor.alerts({"silent_sources": {"fi-traficom": "2026-12-01"}})
	assert [a[0] for a in found] == ["source fi-traficom"] and "its last answer is of: 2026-12-01" in monitor.issue_text({}, found)


def test_the_issue_step_reads_the_sources_of_the_finished_run(tmp_path, monkeypatch, capsys):
	"""collect runs before run.json names the sources (dvbgen run-info finish): only the issue step can look at them."""
	monkeypatch.setattr(monitor, "gh_api", lambda path: {})
	monkeypatch.delenv("GH_TOKEN", raising=False)
	(tmp_path / "run.json").write_text(json.dumps({"generated": "2026-12-27", "commit": "abc", "run": "1"}))  # as run-info start
	assert monitor.main(["collect", "--repo", "o/r", "--out", str(tmp_path), "--now", "2026-12-27T12:00:00Z"]) == 0
	assert "silent_sources" not in (tmp_path / "monitor.json").read_text()
	(tmp_path / "state").mkdir()
	(tmp_path / "metadata").mkdir()
	(tmp_path / "state" / "monitor.json").write_text(json.dumps({"measured": "now", "errors": []}))
	(tmp_path / "metadata" / "run.json").write_text(json.dumps({"sources": [{"name": "fi-traficom", "read": "2020-01-01"}]}))
	capsys.readouterr()
	assert monitor.main(["issue", str(tmp_path / "state" / "monitor.json"), "--repo", "o/r"]) == 0
	assert "fi-traficom gave nothing for two weeks" in capsys.readouterr().out
	(tmp_path / "metadata" / "run.json").write_text("{}")
	assert monitor.main(["issue", str(tmp_path / "state" / "monitor.json"), "--repo", "o/r"]) == 0
	assert "silent sources not measured (KeyError)" in capsys.readouterr().out
