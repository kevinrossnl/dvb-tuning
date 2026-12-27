#!/usr/bin/env python3
"""Watch the load of the project: pull requests per day, failed automatic merges, the API
requests left, how long jobs wait for a runner, the size of the repository, the size of the results branch per
format (as the run before published it) and how long a results run takes. Information only: nothing in the output
changes and the run never fails because of it.

	monitor.py collect --repo OWNER/REPO --out DIR [--now ISO]   (token: GH_TOKEN)
	monitor.py issue DIR/monitor.json --repo OWNER/REPO [--dry-run]

collect writes DIR/monitor.json and appends the section "Monitoring" to DIR/reports/run.md (the page about the run).
issue opens one issue (label "monitoring") when a value is past its threshold (THRESHOLDS). While it is open, a later
run comments only for a value the issue does not name yet; with every value within its threshold it does nothing. It also looks
in run.json of the same results folder for a weekly source that gave nothing for two weeks. The thresholds say when to act: batching the
merges from about 300 boxes, something about the size of the repository from about 500.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "checks"))
import perf_budget  # noqa: E402

API = "https://api.github.com"
LABEL = "monitoring"
MARKER = "<!-- monitoring -->"
REPORTED = re.compile(r"^<!-- monitoring reported: (.*) -->\s*$", re.M)  # the values the issue and its comments name
# name -> (threshold, "above" or "below", explanation)
THRESHOLDS = {
	"pull_requests_24h": (200, "above", "receiver pull requests a day: time to batch the merges (docs/maintainers/)"),
	"failed_merges_24h": (5, "above", "automatic merges that failed in a day"),
	"api_remaining_share": (0.2, "below", "share of the API requests of the hour left"),
	"queue_max_minutes": (30, "above", "longest wait of a job for a runner (minutes)"),
	"repo_size_mb": (1000, "above", "size of the repository (MB): time to decide where receiver data goes"),
	"results_run_minutes": (15, "above", "a results run takes long, from its start to its end, the wait for a runner included (median, minutes)"),
}
SILENT_DAYS = 14  # a source the workflow cables-terrestrial-sources asks every week: two missed weeks
MAX_QUEUE_LOOKUPS = 40  # newest runs whose jobs are looked at for the wait in the queue
MAX_JOB_LOOKUPS = 20  # failed receiver-uploads runs whose jobs are looked at per run
MAX_PAGES = 30  # pages of 100 pull requests or workflow runs per value (3000, far past the thresholds)


def _time(text):
	return datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None


def measure(api, repo, now=None):
	"""The values, from api(path) -> parsed JSON (path below https://api.github.com/). A value that can not be read is
	None, with the reason in "errors"."""
	now = now or datetime.now(timezone.utc)
	since = now - timedelta(hours=24)
	out = {"measured": now.strftime("%Y-%m-%d %H:%M UTC"), "errors": []}

	def get(name, fn):
		try:
			out[name] = fn()
		except Exception as error:  # information only: never stop the run
			out[name] = None
			out["errors"].append(f"{name}: {type(error).__name__}: {str(error)[:120]}")

	def prs():
		# newest first, 100 per page (one page could never reach the threshold of 200): until a page ends
		# before the 24 hours, or is not full
		count = 0
		for n in range(1, MAX_PAGES + 1):
			items = api(f"repos/{repo}/pulls?state=all&sort=created&direction=desc&per_page=100&page={n}")
			count += sum(1 for p in items if _time(p.get("created_at")) and _time(p["created_at"]) >= since)
			if len(items) < 100 or not all(_time(p.get("created_at")) and _time(p["created_at"]) >= since for p in items):
				break
		return count
	get("pull_requests_24h", prs)
	runs, jobs_of = [], {}

	def jobs(run):
		if run["id"] not in jobs_of:
			jobs_of[run["id"]] = api(f"repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100").get("jobs", [])
		return jobs_of[run["id"]]

	def queue():
		runs[:] = []
		for n in range(1, MAX_PAGES + 1):
			items = api(f"repos/{repo}/actions/runs?created=%3E%3D{since.strftime('%Y-%m-%dT%H:%M:%SZ')}&per_page=100"
				f"&page={n}").get("workflow_runs", [])
			runs.extend(items)
			if len(items) < 100:
				break
		# The wait of a run is that of its slowest job, from ready to run until a runner took it (the run itself starts
		# at once). Only first attempts: a run started again lists the jobs it did not repeat with their old times.
		waits = []
		for r in [r for r in runs if r.get("run_attempt", 1) == 1][:MAX_QUEUE_LOOKUPS]:
			took = [(_time(j["started_at"]) - _time(j["created_at"])).total_seconds() / 60 for j in jobs(r)
				if j.get("status") in ("in_progress", "completed") and j.get("conclusion") != "skipped"
				and j.get("started_at") and j.get("created_at")]
			if took:
				waits.append(max(0, *took))
		waits.sort()
		out["runs_24h"] = len(runs)
		out["queue_median_minutes"] = round(waits[len(waits) // 2], 1) if waits else 0.0
		return round(waits[-1], 1) if waits else 0.0
	get("queue_max_minutes", queue)

	def failed_merges():
		failed = [r for r in runs if r.get("path", "").endswith("receiver-uploads.yml") and r.get("conclusion") == "failure"]
		count = 0
		for r in failed[:MAX_JOB_LOOKUPS]:
			count += sum(1 for j in jobs(r) if j.get("name") == "merge" and j.get("conclusion") == "failure")
		return count
	get("failed_merges_24h", failed_merges)

	def rate():
		core = api("rate_limit")["resources"]["core"]
		out["api_remaining"], out["api_limit"] = core["remaining"], core["limit"]
		return round(core["remaining"] / core["limit"], 2) if core["limit"] else None
	get("api_remaining_share", rate)
	get("repo_size_mb", lambda: round(api(f"repos/{repo}")["size"] / 1024, 1))

	def results_run():
		# the runs that published in these 24 hours; a first attempt only (updated_at of a run started again says nothing)
		took = sorted((_time(r["updated_at"]) - _time(r["run_started_at"])).total_seconds() / 60 for r in runs
			if r.get("path", "").endswith("/results.yml") and r.get("conclusion") == "success" and r.get("run_attempt", 1) == 1
			and r.get("updated_at") and r.get("run_started_at"))
		return round(took[len(took) // 2], 1) if took else None
	get("results_run_minutes", results_run)
	get("results_folders", lambda: perf_budget.results_sizes(perf_budget.tree_files(api(f"repos/{repo}/git/trees/results?recursive=1"))))
	return out


def silent_sources(out, today, names=None):
	"""{source: day of its last answer} of the sources that a workflow asks every week and that gave nothing for more than SILENT_DAYS: their
	last feed stays in the lists, so nothing else shows it. out: the results folder, with run.json; names: those sources."""
	if names is None:
		sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
		from dvbgen.official import registry
		names = {s.name for s in registry.WORKFLOW}
	path = next((p for p in (Path(out) / "metadata" / "run.json", Path(out) / "run.json") if p.exists()), None)
	if path is None:
		return {}
	limit = (today - timedelta(days=SILENT_DAYS)).strftime("%Y-%m-%d")
	return {s["name"]: s["read"] for s in json.loads(path.read_text(encoding="utf-8"))["sources"]
		if s["name"] in names and s.get("read") and s["read"] < limit}


def results_problems(values):
	return perf_budget.results_problems(values.get("results_folders") or {}, perf_budget.load(perf_budget.BUDGETS)["results"])[0]


def alerts(values):
	"""[(name, value, threshold, explanation)] of the values past their threshold."""
	found = []
	for name, (limit, side, why) in THRESHOLDS.items():
		value = values.get(name)
		if value is None:
			continue
		if (side == "above" and value > limit) or (side == "below" and value < limit):
			found.append((name, value, limit, why))
	for folder, key, value, limit in results_problems(values):
		found.append((f"results_folders {folder} {key}", value, limit, f"{key} in {folder} of the results branch: measure again, "
			"or decide what is published (docs/maintainers/performance.md)"))
	for name, day in sorted((values.get("silent_sources") or {}).items()):
		found.append((f"source {name}", day, f"{SILENT_DAYS} days", f"{name} gave nothing for two weeks, its last answer is of"))
	return found


def markdown(values):
	def show(name, unit=""):
		v = values.get(name)
		return "not measured" if v is None else f"{v}{unit}"
	lines = ["## Monitoring", "", f"Load of the project in the 24 hours before {values.get('measured', '?')} (information "
		"only; an issue with the label monitoring opens when a value is past its threshold, see scripts/results/monitor.py).", "",
		"| What | Value | Threshold |", "|---|---|---|"]
	rows = [("Pull requests", show("pull_requests_24h"), "pull_requests_24h"),
		("Failed automatic merges", show("failed_merges_24h"), "failed_merges_24h"),
		("API requests left this hour", (f"{values['api_remaining']} of {values['api_limit']}" if values.get("api_remaining") is not None
			else "not measured"), "api_remaining_share"),
		("Jobs, wait for a runner", (f"{values.get('runs_24h', 0)} runs, median {values.get('queue_median_minutes', 0)} min, "
			f"longest {values['queue_max_minutes']} min" if values.get("queue_max_minutes") is not None else "not measured"), "queue_max_minutes"),
		("Size of the repository", show("repo_size_mb", " MB"), "repo_size_mb"),
		("Results runs that published, start to end (median)", show("results_run_minutes", " min"), "results_run_minutes")]
	past = {a[0] for a in alerts(values)}
	for what, value, name in rows:
		limit, side, _ = THRESHOLDS[name]
		mark = " (past the threshold)" if name in past else ""
		lines.append(f"| {what} | {value}{mark} | {'more than' if side == 'above' else 'less than'} {limit} |")
	folders = values.get("results_folders")
	if folders:
		over = {(folder, key) for folder, key, _value, _limit in results_problems(values)}
		mark = lambda folder, key: " (past the threshold)" if (folder, key) in over else ""
		lines += ["", "The results branch as the run before published it (thresholds: scripts/checks/perf-budgets.json):", "",
			"| Folder | Files | Size |", "|---|---:|---:|"]
		lines += [f"| {folder} | {v['files']}{mark(folder, 'files')} | {v['bytes'] / 1e6:.1f} MB{mark(folder, 'bytes')} |"
			for folder, v in folders.items()]
		lines.append(f"| total | {sum(v['files'] for v in folders.values())} | {sum(v['bytes'] for v in folders.values()) / 1e6:.1f} MB |")
	if values.get("errors"):
		lines += ["", "Not measured: " + "; ".join(values["errors"])]
	return "\n".join(lines) + "\n"


def gh_api(path):
	token = os.environ.get("GH_TOKEN", "")
	req = urllib.request.Request(f"{API}/{path}", headers={"Accept": "application/vnd.github+json",
		"Authorization": f"Bearer {token}", "User-Agent": "dvb-tuning monitoring"})
	with urllib.request.urlopen(req, timeout=30) as answer:
		return json.loads(answer.read())


def request(method, url, token, data=None, opener=urllib.request.urlopen):
	req = urllib.request.Request(url, method=method, data=json.dumps(data).encode() if data is not None else None,
		headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {token}",
			"User-Agent": "dvb-tuning monitoring"})
	with opener(req) as answer:
		text = answer.read()
		return json.loads(text) if text else None


def issue_text(values, found):
	return "\n".join([f"Monitoring of {values.get('measured', '?')}: past the threshold", ""] +
		[f"- {why}: {value} (threshold {limit})" for _, value, limit, why in found] +
		["", "See the section Monitoring of reports/run.md on the results branch, and docs/maintainers/monitoring.md for what to do."])


def issue(values, repo, token, dry_run=False, opener=urllib.request.urlopen, out=print):
	"""Open the monitoring issue when a value is past its threshold; comment on the open one for the values it does not
	name yet. -> "opened", "commented" or ""."""
	found = alerts(values)
	if not found:
		out("monitoring: every value within its threshold")
		return ""
	if dry_run or not token:
		out(issue_text(values, found))
		return ""
	names = {a[0] for a in found}
	reported = lambda all_names: f"<!-- monitoring reported: {'; '.join(sorted(all_names))} -->"
	try:
		openers = request("GET", f"{API}/repos/{repo}/issues?state=open&labels={LABEL}&per_page=100", token, opener=opener) or []
		mine = [i for i in openers if MARKER in (i.get("body") or "")]
		if mine:
			number, body = mine[0]["number"], mine[0]["body"]
			line = REPORTED.search(body)
			known = set(line.group(1).split("; ")) if line else set()
			new = [a for a in found if a[0] not in known]
			if not new:
				out(f"monitoring: issue {number} names every value past its threshold")
				return ""
			request("POST", f"{API}/repos/{repo}/issues/{number}/comments", token, {"body": issue_text(values, new)}, opener)
			body = REPORTED.sub("", body).rstrip() + "\n\n" + reported(known | names)
			request("PATCH", f"{API}/repos/{repo}/issues/{number}", token, {"body": body}, opener)
			out(f"monitoring: commented on issue {number}")
			return "commented"
		try:
			request("POST", f"{API}/repos/{repo}/labels", token, {"name": LABEL, "color": "BFD4F2",
				"description": "Load of the project past a threshold"}, opener)
		except urllib.error.HTTPError:
			pass  # the label exists already
		request("POST", f"{API}/repos/{repo}/issues", token, {"title": "Monitoring: a value is past its threshold",
			"body": "\n".join([MARKER, issue_text(values, found), "", reported(names)]), "labels": [LABEL]}, opener)
		out("monitoring: issue opened")
		return "opened"
	except (urllib.error.URLError, OSError, ValueError) as error:
		out(f"monitoring: no issue ({error})")
		return ""


def main(argv):
	def option(name):
		return argv[argv.index(name) + 1] if name in argv else None
	repo = option("--repo")
	if not argv or not repo or argv[0] not in ("collect", "issue"):
		print(__doc__)
		return 2
	if argv[0] == "collect":
		out = option("--out") or "out"
		now = _time(option("--now")) if option("--now") else None
		values = measure(gh_api, repo, now)
		with open(os.path.join(out, "monitor.json"), "w", encoding="utf-8") as file:
			json.dump(values, file, indent=1)
			file.write("\n")
		page = os.path.join(out, "reports", "run.md")
		os.makedirs(os.path.dirname(page), exist_ok=True)
		with open(page, "a", encoding="utf-8") as file:
			file.write("\n" + markdown(values))
		print(markdown(values))
		return 0
	path = [a for a in argv[1:] if not a.startswith("--") and a != repo][0]
	try:
		with open(path, encoding="utf-8") as file:
			values = json.load(file)
	except (OSError, ValueError) as error:
		print(f"monitoring: {path} not readable ({type(error).__name__})")
		return 0
	# Only here, not in collect: run.json names the sources at the end of a run (dvbgen run-info finish), after collect.
	folder = Path(path).resolve().parent
	try:
		values["silent_sources"] = silent_sources(folder.parent if folder.name == "state" else folder, datetime.now(timezone.utc))
	except (OSError, ValueError, KeyError, TypeError, ImportError) as error:  # information only: never stop the run
		print(f"monitoring: silent sources not measured ({type(error).__name__})")
	issue(values, repo, os.environ.get("GH_TOKEN", ""), "--dry-run" in argv)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
