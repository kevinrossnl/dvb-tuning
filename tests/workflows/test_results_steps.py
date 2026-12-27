"""What the check and publish steps of results.yml do, run on small files: a list that differs too much from the
previous one stops the run unless a person forces it, the branches get exactly the checked output, and a run that did
not publish has one open issue until the next one that does."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from dvbgen import deliveries, layout

pytest.importorskip("yaml")
import yaml  # noqa: E402
from workflow_steps import ROOT, calls, job, outputs, run, script, step  # noqa: E402

WORKFLOW = "results.yml"


@pytest.fixture
def work(tmp_path):
	"""A checkout with the scripts and the package of this repository."""
	for name in ("scripts", "dvbgen", "clients", "curated"):
		os.symlink(ROOT / name, tmp_path / name)
	return tmp_path


def satellites(positions):
	lines = ['<?xml version="1.0" encoding="UTF-8"?>', "<satellites>"]
	for i in range(positions):
		lines.append(f'\t<sat name="Test {i}" flags="0" position="{10 * i + 10}">')
		lines += [f'\t\t<transponder frequency="{f}000" symbol_rate="27500000" polarization="0" fec_inner="3" system="0" modulation="1" />'
			for f in range(10714, 12700, 100)]
		lines.append("\t</sat>")
	return "\n".join(lines + ["</satellites>"]) + "\n"


# --- the comparison with the previous version ----------------------------------------------------------------------------

def deviation(work, force, now, before):
	(work / "out").mkdir(exist_ok=True)
	(work / "open").mkdir(exist_ok=True)
	(work / "out" / "satellites.xml").write_text(satellites(now))
	(work / "open" / "previous.xml").write_text(satellites(before))
	return run(step(WORKFLOW, "compare", "scripts/checks/previous.py out/satellites.xml"), work, FORCE=force)


def test_a_list_that_lost_half_its_positions_stops_the_run_unless_forced(work):
	r = deviation(work, "", now=60, before=120)
	assert r.returncode != 0, r.stdout + r.stderr
	r = deviation(work, "--force", now=60, before=120)
	assert r.returncode == 0, r.stdout + r.stderr


def test_a_list_like_the_previous_one_passes(work):
	r = deviation(work, "", now=60, before=60)
	assert r.returncode == 0, r.stdout + r.stderr


def test_only_a_person_can_force():
	"""--force comes from the input of a run by hand, which a push, a merge or the schedule does not have."""
	s = step(WORKFLOW, "compare", "scripts/checks/previous.py out/satellites.xml")
	# (or lists that only go to results-dev: test_approval.py)
	assert s["env"] == {"FORCE": "${{ (inputs.force || steps.approval.outputs.hold == 'true') && '--force' || '' }}"}
	data = yaml.safe_load((ROOT / ".github" / "workflows" / WORKFLOW).read_text(encoding="utf-8"))
	on = data[True] if True in data else data["on"]
	assert on["workflow_dispatch"]["inputs"]["force"]["default"] is False


def test_the_runbook_names_the_red_steps_and_where_force_helps():
	"""The table of docs/maintainers/runbook.md: every step or job in it exists in results.yml, and "yes" stands at exactly
	the steps that get the input force."""
	text = (ROOT / "docs" / "maintainers" / "runbook.md").read_text(encoding="utf-8")
	rows = [[c.strip() for c in line.strip("|").split("|")] for line in text.split("Does *force* help? |")[1].split("\n\n")[0].splitlines()[2:]]
	jobs = yaml.safe_load((ROOT / ".github" / "workflows" / WORKFLOW).read_text(encoding="utf-8"))["jobs"]
	steps = [s for j in jobs.values() for s in j["steps"]]
	helps = set()
	for name, _cause, _do, force in rows:
		name = name.strip("`")
		found = [s for s in steps if s.get("name", "").startswith(name)]
		assert len(found) == 1 or name in jobs, f"{name}: {len(found)} steps"
		assert force.startswith(("yes", "no")), name
		if force.startswith("yes"):
			helps.add(found[0]["name"])
	assert helps == {s["name"] for s in steps if "FORCE" in (s.get("env") or {})}


# --- the publication -------------------------------------------------------------------------------------------------------

def git(cwd, *args):
	who = ("-c", "user.name=test", "-c", "user.email=test@localhost")
	return subprocess.run(["git", *who, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def put(folder, files):
	for name, text in files.items():
		(folder / name).parent.mkdir(parents=True, exist_ok=True)
		(folder / name).write_text(text, encoding="utf-8")


CHANGES = '{"format": 1, "added": [], "removed": [], "changed": []}\n'
OUT = {
	"README.md": "report\n", "CHANGES.md": "changes\n", "SHA256SUMS": "sums\n",
	"formats/enigma2/satellites.xml": "<satellites/>\n", "formats/vdr/a name with spaces.conf": "S\n",
	"metadata/satellites-changes.json": CHANGES, "metadata/cables-changes.json": CHANGES, "metadata/terrestrial-changes.json": CHANGES,
	"metadata/satellites-changes-full.json": CHANGES, "metadata/run.json": "{}\n", "state/satellites-retention.json": "{}\n",
	"state/cables-retention.json": "{}\n", "formats/enigma2/cables.xml": "<cables/>\n", "provenance/cables/nl.json": "{}\n",
}


@pytest.fixture
def repository(work):
	"""origin with the branches of an earlier run; the workspace of the publish job with out/ and state/."""
	origin = work / "origin.git"
	git(work, "init", "-q", "--bare", "-b", "main", str(origin))
	git(work, "init", "-q", "-b", "main")
	git(work, "remote", "add", "origin", str(origin))
	git(work, "commit", "-q", "--allow-empty", "-m", "main")
	git(work, "push", "-q", "origin", "main")
	seed = work / "seed"
	git(work, "clone", "-q", str(origin), str(seed))
	put(seed, {"formats/vdr/gone.conf": "S\n", "sources/gone.xml": "x\n", "README.md": "old report\n",
		"formats/enigma2/satellites.xml": "<old/>\n", "formats/enigma2/atsc.xml": "<old/>\n", "metadata/cables-retention.json": "{}\n",
		"metadata/publication.json": "{}\n", "metadata/cables-provenance.json": "[]\n"})
	git(seed, "checkout", "-q", "--orphan", "results")
	git(seed, "add", ".")
	git(seed, "commit", "-q", "-m", "results: before")
	git(seed, "push", "-q", "origin", "results")
	put(seed, {"changelog/2026-11.md": "# Changes of 2026-11\n"})
	git(seed, "add", ".")
	git(seed, "commit", "-q", "-m", "history: before")
	git(seed, "push", "-q", "origin", "results:history")
	put(work / "out", OUT)
	put(work / "state", {"about.txt": "state\n", "CHANGELOG.md": "# Changelog\n"})
	return origin


def tree(origin, branch):
	return sorted(git(origin, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", branch).splitlines())


def publish(work):
	s = step(WORKFLOW, "publish", "publish_branch.sh latest results")
	return run(s, work, GH_TOKEN="", HISTORY_FILES=s["env"]["HISTORY_FILES"])


@pytest.mark.slow
def test_the_branches_get_the_checked_output(work, repository):
	before = git(repository, "rev-parse", "history")
	r = publish(work)
	assert r.returncode == 0, r.stdout + r.stderr
	assert tree(repository, "results") == sorted(OUT)  # nothing more: what the run no longer makes is gone
	for name, text in OUT.items():
		assert git(repository, "show", f"results:{name}") == text.strip()
	# history: the lists and what they were made from, no state and nothing of the run before that this one did not make
	assert [n for n in tree(repository, "history") if n.startswith(("formats/", "metadata/", "state/"))] == [
		"formats/enigma2/cables.xml", "formats/enigma2/satellites.xml", "metadata/run.json", "metadata/satellites-changes-full.json"]
	assert git(repository, "show", "history:README.md").startswith("# Every version of the lists")
	assert "CHANGELOG.md" in tree(repository, "history") and "changelog/2026-11.md" in tree(repository, "history")  # older months stay
	assert git(repository, "rev-parse", "history^") == before  # every version stays readable


def test_every_file_of_the_history_branch_is_one_of_the_results():
	"""HISTORY_FILES of results.yml, the one list of them: every kind of list, with its place on results and nothing internal."""
	files = step(WORKFLOW, "publish", "publish_branch.sh latest results")["env"]["HISTORY_FILES"].split()
	assert [n for n in files if n.endswith(".xml")] == [layout.place(n) for n in deliveries.FILES]
	assert all(layout.status(n) == layout.FIXED for n in files)


def test_the_folders_of_the_results_are_replaced_as_a_whole():
	script_ = step(WORKFLOW, "publish", "publish_branch.sh latest results")["run"]
	assert set(re.search(r'PUBLISH_REPLACE="([^"]*)" \\\n', script_).group(1).split()) == set(layout.TOP_FOLDERS)


def changes_file(kind, generated, checked=None, networks=1):
	counts = {"satellites" if kind == "satellites" else "networks": networks}
	return json.dumps({"format": 1, "file": f"{kind}.xml", "generated": generated, "checked": checked or generated,
		"summary": f"{networks} changed in {kind}", "first_version": False, "counts": counts})


@pytest.mark.slow
@pytest.mark.parametrize("kind", deliveries.FOLDERS)
def test_a_change_of_one_kind_alone_is_in_the_changelog(work, repository, kind):
	for f in deliveries.FOLDERS:
		data = changes_file(f, "2026-12-14 12:00 UTC", networks=int(f == kind))
		put(work / "out", {f"metadata/{f}-changes.json": data, f"metadata/{f}-changes-full.json": data})
	put(work / "out", {"CHANGES.md": f"## The list ({kind}.xml)\n\n**1 changed**\n"})
	r = publish(work)
	assert r.returncode == 0, r.stdout + r.stderr
	(month,) = [n for n in tree(repository, "history") if n.startswith("changelog/") and n != "changelog/2026-11.md"]
	assert f"### The list ({kind}.xml)\n\n**1 changed**" in git(repository, "show", f"history:{month}")
	assert f"]({month}#" in git(repository, "show", "history:CHANGELOG.md")


@pytest.mark.slow
def test_a_failed_publication_fails_the_run_and_leaves_history_alone(work, repository):
	before = git(repository, "rev-parse", "history"), git(repository, "rev-parse", "results")
	script(repository / "hooks" / "pre-receive", "#!/bin/sh\nexit 1\n")
	script(work / "bin" / "sleep", "#!/bin/sh\nexit 0\n")
	assert publish(work).returncode != 0
	assert (git(repository, "rev-parse", "history"), git(repository, "rev-parse", "results")) == before


# --- a list of before back --------------------------------------------------------------------------------------------------

LINES = '<transponder frequency="{}" symbol_rate="6900000" fec_inner="0" modulation="5" />'


def cables(**providers):
	return "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<cables>\n" + "".join(f'\t<cable name="{name}" flags="9" countrycode="DEU">\n'
		+ "".join(f"\t\t{LINES.format(f * 1000)}\n" for f in mhz) + "\t</cable>\n" for name, mhz in providers.items()) + "</cables>\n"


def read_cables(path):
	from dvbgen.formats import networkxml
	return {n.name: [t.frequency // 1000 for t in n.transponders] for n in networkxml.read(str(path), "cable")}


GOOD, WRONG = cables(Alpha=(306, 314, 322), Beta=(330,)), cables(Alpha=(306, 602, 610), Gamma=(618,))


@pytest.fixture
def two_runs(work, repository):
	"""Two runs that published: the lists of history~1 are good, those of the last one are wrong."""
	for text in (GOOD, WRONG):
		put(work / "out", {"formats/enigma2/cables.xml": text})
		assert publish(work).returncode == 0
	return git(repository, "rev-parse", "history~1")


def compare_steps(work, source, **env):
	"""The steps of "compare" that read the previous lists, and the run of cables.xml as in compare.sh, with the list source has now.
	-> (what the last step said, the new list, its changes, CHANGES.md)."""
	shutil.rmtree(work / "open", ignore_errors=True)
	shutil.rmtree(work / "state", ignore_errors=True)
	(work / "open").mkdir()
	put(work, {"source.xml": source, "new.md": ""})
	for text in ('> "open/previous-$f.xml"', "> open/previous.xml", "restore_lists.py"):
		s = step(WORKFLOW, "compare", text)
		if s.get("if") == "inputs.restore" and not env.get("RESTORE"):
			continue
		r = run(s, work, GH_TOKEN="", FORCE="", **env)
		if r.returncode:
			return r, None, None, None
	subprocess.run([sys.executable, "-m", "dvbgen", "networks", "--delivery", "cable", "--source", "cablesxml:oe-alliance=source.xml:1.5",
		"--previous", "open/previous-cables.xml", "--state", "open/cables-retention.json", "--state-out", "new-retention.json", "--out", "new.xml",
		"--report", "report.md", "--changes-json", "new.json", "--changes-md", "new.md"], cwd=work, check=True, capture_output=True)
	return r, read_cables(work / "new.xml"), json.loads((work / "new.json").read_text(encoding="utf-8")), (work / "new.md").read_text(encoding="utf-8")


@pytest.mark.slow
def test_a_list_of_the_history_branch_can_be_put_back(work, repository, two_runs):
	"""The source is repaired but has lost the provider Beta. Without the input the wrong lines stay for their days."""
	repaired = cables(Alpha=(306, 314, 322))
	_, plain, _, _ = compare_steps(work, repaired)
	assert plain == {"Alpha": [306, 314, 322, 602, 610], "Gamma": [618]}
	r, back, changes, md = compare_steps(work, repaired, RESTORE=f"{two_runs[:9]} cables")
	assert r.returncode == 0 and f"cables.xml: this run starts from the list of {two_runs[:9]}" in r.stdout, r.stdout + r.stderr
	assert back == {"Alpha": [306, 314, 322], "Beta": [330]} == read_cables_text(work, GOOD)
	assert not (work / "open" / "published.xml").exists()  # the other lists go on from the published ones
	# what changed is against the list the users have
	by = {n["name"]: n for n in changes["networks"]}
	assert by["Alpha"]["lines"] == ["New: 314 MHz 6900 kS/s", "New: 322 MHz 6900 kS/s", "Removed: 602 MHz 6900 kS/s", "Removed: 610 MHz 6900 kS/s"]
	assert by["Beta"]["status"] == "new" and by["Gamma"]["status"] == "removed"
	assert {w["reason"] for n in by.values() for w in n.get("why", [])} == {"list_put_back"}
	assert "Removed: 602 MHz 6900 kS/s. The maintainers put a list of before back, which does not have it.\n" in md
	r = run(step(WORKFLOW, "compare", "scripts/checks/previous.py out/satellites.xml"), work, FORCE="")  # compared with the good list
	assert "missing" not in r.stdout


def read_cables_text(work, text):
	put(work, {"some.xml": text})
	return read_cables(work / "some.xml")


@pytest.mark.slow
def test_all_four_lists_without_a_name(work, repository, two_runs):
	r, _, _, _ = compare_steps(work, GOOD, RESTORE=two_runs)
	assert r.returncode != 0 and "has no terrestrial.xml" in r.stdout  # these runs made two lists: nothing is done by halves
	assert read_cables(work / "open" / "previous-cables.xml") == read_cables_text(work, WRONG)
	put(work / "out", {f"formats/enigma2/{k}.xml": GOOD for k in ("terrestrial", "atsc")})
	assert publish(work).returncode == 0
	r, _, _, _ = compare_steps(work, GOOD, RESTORE=git(repository, "rev-parse", "history"))
	assert r.returncode == 0 and r.stdout.count("this run starts from") == 4 and (work / "open" / "published.xml").exists()


@pytest.mark.slow
@pytest.mark.parametrize("text, says", [("main cables", "is no commit"), ("0123456789 cables", "is no commit of the history branch"),
	("{} radio", "no such list: radio"), ("{main} cables", "is no commit of the history branch"), ("$(touch x) cables", "is no commit")])
def test_anything_else_stops_the_run(work, repository, two_runs, text, says):
	r, _, _, _ = compare_steps(work, GOOD, RESTORE=text.replace("{main}", git(repository, "rev-parse", "main")).replace("{}", two_runs))
	assert r.returncode != 0 and says in r.stdout and not (work / "x").exists()


# --- the fast tests before the publication ----------------------------------------------------------------------------------

class Main:
	"""The branch main in the checkout of a run, and what the runs publish on the branch results of origin."""

	def __init__(self, work):
		self.work = work
		git(work, "init", "-q", "--bare", "-b", "main", str(work / "origin.git"))
		git(work, "init", "-q", "-b", "main")
		git(work, "remote", "add", "origin", str(work / "origin.git"))

	def commit(self, *paths, remove=()):
		"""A push to main that changes these files."""
		for path in paths:
			put(self.work, {path: f"{path} {os.urandom(8).hex()}\n"})
			git(self.work, "add", "-f", "--", path)
		for path in remove:
			git(self.work, "rm", "-q", "--", path)
		git(self.work, "commit", "-q", "-m", "change")
		return git(self.work, "rev-parse", "HEAD")

	def tested(self):
		"""Whether the job fast-tests of a run on this main runs the tests."""
		git(self.work, "fetch", "-q", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*")  # as actions/checkout does
		(self.work / "output").unlink(missing_ok=True)
		r = run(step(WORKFLOW, "fast-tests", "push_touches_code.py"), self.work)
		assert r.returncode == 0, r.stdout + r.stderr
		return {"true": True, "false": False}[outputs(self.work)["code"]]

	def publish(self, text=None):
		"""The run publishes: the output of the job compare (text: another metadata/run.json) on results."""
		for args in (["start", "out"], ["finish", "out"]):  # compare.sh and the step after the layout
			r = subprocess.run([sys.executable, "-m", "dvbgen", "run-info", *args], cwd=self.work, capture_output=True, text=True,
				env={**os.environ, "PYTHONPATH": str(ROOT)})
			assert r.returncode == 0, r.stdout + r.stderr
			if args[0] == "start":
				layout.apply(str(self.work / "out"))
		files = {str(p.relative_to(self.work / "out")): p.read_text() for p in (self.work / "out").rglob("*") if p.is_file()}
		assert files
		if text is not None:
			files = {"metadata/run.json": text}
		self.results(files)

	def results(self, files):
		seed = self.work / "seed"
		shutil.rmtree(seed, ignore_errors=True)
		git(self.work, "clone", "-q", str(self.work / "origin.git"), str(seed))
		git(seed, "checkout", "-q", "--orphan", "new")
		put(seed, files)
		git(seed, "add", "-A")
		git(seed, "commit", "-q", "-m", "results: now")
		git(seed, "push", "-q", "--force", "origin", "new:results")


@pytest.fixture
def main_branch(tmp_path):
	put(tmp_path, {"scripts/checks/push_touches_code.py": (ROOT / "scripts/checks/push_touches_code.py").read_text()})
	main = Main(tmp_path)
	main.commit("dvbgen/combine.py", "inputs/feeds/a.json", "curated/satellites/names.json")
	return main


def test_code_with_a_red_test_is_tested_again_by_every_run_until_it_is_published(main_branch):
	"""A push with a mistake is not published; the feeds, merged scans and daily runs after it have the same code."""
	main_branch.publish()
	main_branch.commit("dvbgen/combine.py")
	assert main_branch.tested()  # red: this run does not publish
	assert main_branch.tested()  # the daily run, or one by hand
	main_branch.commit("inputs/feeds/a.json")
	assert main_branch.tested()  # a feed, or a merged scan
	main_branch.commit("dvbgen/combine.py")  # the repair
	assert main_branch.tested()  # green: published
	main_branch.publish()
	assert not main_branch.tested()


def test_new_data_alone_is_published_without_the_tests(main_branch):
	main_branch.publish()
	main_branch.commit("inputs/feeds/a.json", "inputs/receivers/anna/box.lamedb5")
	main_branch.commit("curated/satellites/names.json")
	assert not main_branch.tested()


@pytest.mark.parametrize("path", ["scripts/new.py", ".github/workflows/results.yml", "tests/generator/test_x.py", "inputsx/a.py",
	"dvbgen/a name with \u00e9 and spaces.py"])
def test_every_file_outside_inputs_and_curated_is_code(main_branch, path):
	main_branch.publish()
	main_branch.commit(path)
	assert main_branch.tested()


def test_code_that_is_removed_or_moved_to_the_data_is_a_change_of_code(main_branch):
	main_branch.publish()
	git(main_branch.work, "mv", "dvbgen/combine.py", "inputs/combine.py")
	main_branch.commit()
	assert main_branch.tested()


def test_a_repository_without_results_is_tested(main_branch):
	assert main_branch.tested()  # no branch results
	main_branch.results({"README.md": "results of a version that did not record its commit\n"})
	assert main_branch.tested()


@pytest.mark.parametrize("text", ["", "{not json", "[]", "{}", '{"commit": null}', '{"commit": "HEAD"}',
	'{"commit": "--output=x"}', '{"commit": "%s"}' % ("a" * 40)],
	ids=["empty", "no JSON", "a list", "no commit", "null", "a name", "an option", "a commit that is gone"])
def test_a_published_commit_that_says_nothing_is_tested(main_branch, text):
	main_branch.publish(text)
	assert main_branch.tested()


# --- the issue of a run that did not publish ---------------------------------------------------------------------------------

def holds(condition, results, ref="refs/heads/main"):
	"""The if of a job as GitHub reads it, with the results of the jobs it needs (a job past its time limit is
	"cancelled", not "failure")."""
	names = {"failure()": '("failure" in results)', "always()": "True", "needs.*.result": "results", "github.ref": "ref",
		"&&": " and ", "||": " or "}
	text = re.sub(r"failure\(\)|always\(\)|needs\.\*\.result|github\.ref|&&|\|\|", lambda m: names[m.group(0)], condition)
	return bool(eval(text, {"__builtins__": {}}, {"results": results, "ref": ref, "contains": lambda items, item: item in items}))  # the condition is ours


@pytest.mark.parametrize("results, ref, expected", [
	(["success"] * 4, "refs/heads/main", False),
	(["success", "success", "failure", "skipped"], "refs/heads/main", True),
	(["success", "success", "cancelled", "skipped"], "refs/heads/main", True),  # the fast tests took too long
	(["success", "success", "success", "cancelled"], "refs/heads/main", True),  # the publication took too long
	(["cancelled", "success", "success", "skipped"], "refs/heads/test", False),  # a run by hand of another branch
	(["failure", "success", "success", "skipped"], "refs/heads/test", False),  # it would not have published either
])
def test_a_run_that_failed_or_was_stopped_by_its_time_limit_gets_an_issue(results, ref, expected):
	report = job(WORKFLOW, "report-failure")
	assert set(report["needs"]) == {"compare", "fast-tests", "save-cache", "publish", "publish-dev"}  # every job that can stop it
	assert holds(report["if"], results, ref) is expected


GH = r'''#!/bin/sh
echo "$*" >> "$CALLS"
case "$1 $2" in "issue list") echo "$OPEN" ;; esac
exit 0
'''


@pytest.mark.parametrize("open_issue", ["", "5"], ids=["no open issue", "an open issue"])
def test_a_run_that_did_not_publish_opens_one_issue_and_the_next_publication_closes_it(tmp_path, open_issue):
	script(tmp_path / "bin" / "gh", GH)
	env = dict(GH_TOKEN="x", REPO="o/r", RUN_URL="https://example.org/run", OPEN=open_issue)
	assert run(step(WORKFLOW, "report-failure", "gh issue create"), tmp_path, **env).returncode == 0
	made = calls(tmp_path)
	assert ("issue create" in made) is (open_issue == "") and ("issue comment 5" in made) is (open_issue == "5")
	(tmp_path / "calls").unlink()
	assert run(step(WORKFLOW, "publish", "--label results-failed"), tmp_path, **env).returncode == 0
	assert ("issue close 5" in calls(tmp_path)) is (open_issue == "5")
