"""The weekly release of the lists (scripts/results/weekly_release.py) with a stand-in for gh that keeps releases in a folder:
at most one a week, only after a change, made up when it was missed, and never in the place of the plugin's latest one."""
import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

from dvbgen import layout
from dvbgen.formats import registry

pytest.importorskip("yaml")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workflows"))
from workflow_steps import ROOT, run, step  # noqa: E402

SCRIPT = ROOT / "scripts" / "results" / "weekly_release.py"
MONDAY = date(2026, 12, 28)
COMMIT = "3071c9d5" * 5
GH = r'''#!/usr/bin/env python3
import json, os, shutil, sys
top, args = os.environ["FAKE_GH"], sys.argv[1:]
def option(name):
	return args[args.index(name) + 1] if name in args else None
state = json.load(open(top + "/releases.json"))
what = args[1]
with open(top + "/calls", "a") as f:
	f.write(" ".join(args[:3]) + "\n")
if os.environ.get("FAKE_FAIL") == what:
	sys.exit("HTTP 502")
if what == "list":
	print(json.dumps(state))
elif what == "download":
	for n in os.listdir(top + "/" + args[2]):
		if n.endswith(".xml"):
			shutil.copy(top + "/" + args[2] + "/" + n, option("--dir"))
elif what == "create":
	if "--latest=false" not in args or os.environ.get("FAKE_TAKES_LATEST"):
		for r in state:
			r["isLatest"] = False
	state.append({"tagName": args[2], "isDraft": False, "isLatest": "--latest=false" not in args or bool(os.environ.get("FAKE_TAKES_LATEST"))})
	os.mkdir(top + "/" + args[2])
	for path in [option("--notes-file"), *args[args.index("--notes-file") + 2:]]:
		shutil.copy(path, top + "/" + args[2])
	json.dump({"target": option("--target"), "title": option("--title")}, open(top + "/" + args[2] + "/made.json", "w"))
elif what == "edit":
	for r in state:
		r["isLatest"] = r["tagName"] == args[2]
json.dump(state, open(top + "/releases.json", "w"))
'''


def lines(*khz, when="Monday, 28th of December 2026 01:50:00 [UTC]"):
	return (f'<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tFile created on {when}\n-->\n<satellites>\n'
		'\t<sat name="19.2E Ku-band Astra" flags="0" position="192">\n' + "".join(f'\t\t<transponder frequency="{f}" symbol_rate="22000000" '
		'polarization="0" fec_inner="4" system="0" modulation="1" />\n' for f in khz) + "\t</sat>\n</satellites>\n")


def cables(*khz):
	return ('<?xml version="1.0" encoding="UTF-8"?>\n<cables>\n\t<cable name="Ziggo" flags="9" countrycode="NLD">\n'
		+ "".join(f'\t\t<transponder frequency="{f}" symbol_rate="6875000" fec_inner="0" modulation="3" />\n' for f in khz)
		+ "\t</cable>\n</cables>\n")


class Box:
	def __init__(self, folder):
		self.folder, self.out = folder, folder / "out"
		self.gh = folder / "gh"
		self.gh.mkdir()
		self.releases([{"tagName": "v1.0", "isDraft": False, "isLatest": True}])
		(folder / "bin").mkdir()
		(folder / "bin" / "gh").write_text(GH)
		(folder / "bin" / "gh").chmod(0o755)
		self.lists(satellites=lines(10714000, 10744000), cables=cables(474000))

	def releases(self, found=None):
		path = self.gh / "releases.json"
		if found is not None:
			path.write_text(json.dumps(found))
		return json.loads(path.read_text())

	def lists(self, **texts):
		files = {**{f"{k}.xml": t for k, t in texts.items()}, "run.json": json.dumps({"format": 1, "generated": "2026-12-28 01:50 UTC",
			"commit": COMMIT, "run": "20500000000", "lists": {"satellites": {"entries": 1, "lines": 2}, "cables": {"entries": 1, "lines": 1}}}),
			"satellites-changes.json": "{}", "cables-changes.json": "{}", "satellites-changes-full.json": "{}"}
		for name, text in files.items():
			path = Path(layout.find(str(self.out), name))
			path.parent.mkdir(parents=True, exist_ok=True)
			path.write_text(text)
		for name in ("enigma2/SHA256SUMS", "enigma2/index.json", "vdr/vdr.tar.gz", "vdr/README.md", "kaffeine/kaffeine.tar.gz"):
			path = self.out / "formats" / name
			path.parent.mkdir(exist_ok=True)
			path.write_text("x\n")

	def run(self, day, *args, **env):
		return subprocess.run([sys.executable, str(SCRIPT), str(self.out), "--repo", "o/r", "--today", day.isoformat(), *args],
			capture_output=True, text=True, env={**os.environ, "PATH": f"{self.folder / 'bin'}:{os.environ['PATH']}", "FAKE_GH": str(self.gh), **env})

	def tags(self):
		return [r["tagName"] for r in self.releases() if r["tagName"].startswith("lists-")]

	def text(self, tag):
		return (self.gh / tag / "notes.md").read_text()


@pytest.fixture
def box(tmp_path):
	return Box(tmp_path)


def test_the_first_release_holds_the_lists_and_says_where_they_come_from(box):
	r = box.run(MONDAY)
	assert r.returncode == 0 and "lists-2026-12-28 released" in r.stdout, r.stderr
	made = box.gh / "lists-2026-12-28"
	assert sorted(p.name for p in made.iterdir()) == ["SHA256SUMS", "cables-changes.json", "cables.xml", "kaffeine.tar.gz", "made.json",
		"notes.md", "satellites-changes.json", "satellites.xml", "vdr.tar.gz"]
	assert json.loads((made / "made.json").read_text()) == {"target": COMMIT, "title": "Lists of 2026-12-28"}
	text = box.text("lists-2026-12-28")
	assert f"[3071c9d5](https://github.com/o/r/commit/{COMMIT})" in text and "(https://github.com/o/r/actions/runs/20500000000)" in text
	assert "| satellites.xml | new here: 1 position, 2 lines |" in text
	assert [r["tagName"] for r in box.releases() if r["isLatest"]] == ["v1.0"]


def test_one_release_a_week_on_the_first_run_that_can(box):
	for n in range(21):  # three weeks from a Monday, a run a day, every run with a change
		day = MONDAY + timedelta(days=n)
		box.lists(satellites=lines(10714000, 10744000 + 30000 * n), cables=cables(474000))
		assert box.run(day, **({"FAKE_FAIL": "create"} if n in (7, 8) else {})).returncode == (1 if n in (7, 8) else 0)
	# Monday; the second week failed on Monday and Tuesday; Monday
	assert box.tags() == ["lists-2026-12-28", "lists-2027-01-06", "lists-2027-01-11"]


def test_the_week_goes_on_over_the_new_year_and_a_missed_week_is_not_made_up(box):
	thursday = date(2026, 12, 31)
	assert box.run(thursday).returncode == 0
	box.lists(satellites=lines(10714000), cables=cables(474000))
	assert "this week has its release" in box.run(date(2027, 1, 3)).stdout  # Sunday of the same week, another year
	assert box.run(date(2027, 1, 20)).returncode == 0
	assert box.tags() == ["lists-2026-12-31", "lists-2027-01-20"]


def test_no_release_without_a_change_and_the_time_of_a_list_is_none(box):
	assert box.run(MONDAY).returncode == 0
	box.lists(satellites=lines(10714000, 10744000, when="Monday, 4th of January 2027 01:50:00 [UTC]"), cables=cables(474000))
	r = box.run(MONDAY + timedelta(days=7))
	assert r.returncode == 0 and "the lists have the lines of lists-2026-12-28: no release" in r.stdout
	box.lists(satellites=lines(10714000, 10744000), cables=cables(474000, 482000, 490000))  # one list is enough
	assert box.run(MONDAY + timedelta(days=9)).returncode == 0
	assert box.tags() == ["lists-2026-12-28", "lists-2027-01-06"]
	text = box.text("lists-2027-01-06")
	assert "Changed since lists-2026-12-28" in text and "| satellites.xml | nothing |" in text
	assert "| cables.xml | 2 lines new, 0 removed, 0 changed, on 1 provider |" in text


def test_a_list_the_last_release_did_not_have_is_a_change(box):
	assert box.run(MONDAY).returncode == 0
	(box.gh / "lists-2026-12-28" / "cables.xml").unlink()
	assert box.run(MONDAY + timedelta(days=7)).returncode == 0 and "| cables.xml | new here: 1 provider, 1 line |" in box.text("lists-2027-01-04")


@pytest.mark.parametrize("found", [[], [{"tagName": "v1.0", "isDraft": True, "isLatest": False}],
	[{"tagName": "lists-2026-12-01", "isDraft": False, "isLatest": True}]], ids=["none", "a draft", "a list"])
def test_nothing_is_released_before_the_plugin_has_the_latest_release(box, found):
	box.releases(found)
	r = box.run(MONDAY)
	assert r.returncode == 1 and "the plugin has no release" in r.stderr
	assert box.releases() == found


def test_the_latest_release_is_set_back_when_a_list_took_its_place(box):
	r = box.run(MONDAY, FAKE_TAKES_LATEST="1")
	assert r.returncode == 1 and "v1.0 was set back" in r.stderr
	assert [r["tagName"] for r in box.releases() if r["isLatest"]] == ["v1.0"]


@pytest.mark.parametrize("what", ["list", "download", "create"])
def test_an_error_of_github_makes_no_release_and_the_next_run_tries_again(box, what):
	assert box.run(MONDAY).returncode == 0
	box.lists(satellites=lines(10714000), cables=cables(474000))
	r = box.run(MONDAY + timedelta(days=7), FAKE_FAIL=what)
	assert r.returncode == 1 and "HTTP 502" in r.stderr and len(box.tags()) == 1
	assert box.run(MONDAY + timedelta(days=8)).returncode == 0 and len(box.tags()) == 2


def test_the_archive_of_every_format_goes_along(box):
	for fmt in registry.EXPORTS:
		path = box.out.joinpath(*fmt.folder.split("/"), fmt.archive)
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text("x")
	assert box.run(MONDAY).returncode == 0
	assert {f.archive for f in registry.EXPORTS} <= {p.name for p in (box.gh / "lists-2026-12-28").iterdir()}


def test_a_dry_run_only_says_what_it_would_do(box):
	r = box.run(MONDAY, "--dry-run")
	assert r.returncode == 0 and "lists-2026-12-28 would hold 7 files" in r.stdout and box.tags() == []


def test_other_tags_are_no_release_of_the_lists(box):
	box.releases([{"tagName": t, "isDraft": False, "isLatest": t == "v1.0"} for t in ("v1.0", "lists-old", "results-2026.12.28", "lists-2026-13-45")])
	assert "released" in box.run(MONDAY).stdout


# --- the workflows ---

def test_the_step_is_off_by_default_and_a_failed_release_does_not_fail_the_publication(box):
	s = step("results.yml", "publish", "weekly_release.py")
	assert s["if"] == "vars.RESULTS_VERSIONS == 'true'"  # only when the variable is set
	os.symlink(ROOT / "scripts", box.folder / "scripts")
	os.symlink(ROOT / "dvbgen", box.folder / "dvbgen")
	r = run(s, box.folder, GH_TOKEN="", REPO="o/r", FAKE_GH=str(box.gh), FAKE_FAIL="create")
	assert r.returncode == 0 and "::warning::no weekly release" in r.stdout and box.tags() == []
	r = run(s, box.folder, GH_TOKEN="", REPO="o/r", FAKE_GH=str(box.gh))
	assert r.returncode == 0 and len(box.tags()) == 1, r.stdout + r.stderr


def test_only_these_two_workflows_make_a_release_and_the_plugin_is_the_latest():
	"""Everything that downloads releases/latest (the opkg feed, the install commands) gets the release of the plugin."""
	makers = {p.name: p.read_text() for p in (ROOT / ".github" / "workflows").glob("*.yml")
		if "gh release create" in p.read_text() or "weekly_release.py" in p.read_text()}
	assert set(makers) == {"release.yml", "results.yml"}
	assert "gh release create" not in makers["results.yml"]
	assert 'gh release create "$TAG" --repo "$REPO" --latest ' in makers["release.yml"]


def test_the_documentation_says_how_to_turn_it_on():
	text = (ROOT / "docs" / "maintainers" / "releases.md").read_text()
	assert "## Weekly releases of the lists" in text and "RESULTS_VERSIONS" in text
