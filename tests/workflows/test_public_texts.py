"""The texts of the repository say what a rule does and why, in words: no record of who chose something or when, and no
code or number of a review, a plan or a tracker a reader can not open, and nothing about how the maintainers make a feed (docs/maintainers/documentation.md, "No codes and
no records of decisions"). Over every tracked text file, code and tests included, also across a line break.

From the launch on (curated/launch.json) no text for users and no client says that the project is not public yet."""
import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SELF = "tests/workflows/test_public_texts.py"  # its examples are the wrong texts
# licence texts, received data, recorded pages, and the translations (their source texts are in the code)
LEFT_OUT = re.compile(r"^(LICENSE|DATA-LICENSE|LICENSES/|inputs/|tests/data/)|\.(png|ico|gz|zip|po|pot)$")
# G-33 is a name of a Galaxy satellite
GALAXY = re.compile(r"^curated/satellites/|^docs/how-it-works/position-check\.md$|^docs/maintainers/(operators-pr|operators-fleet-pages|documentation)\.md$"
	r"|^scripts/satellites/operators_|^tests/generator/test_operators_|^clients/.*/countries\.py$")
# B1, R26, K3 in the test overview are the names of its own test runs, explained on its pages
OVERVIEW = re.compile(r"^docs/maintainers/testing|testing_matrix\.py$")

WHO = r"(?:project |repository )?(?:owner|maintainers?)"
DATE = r"\(?(?:\d{4}-\d\d-\d\d|\d\d?-\d\d(?:-\d{4})?)\b"
DECISIONS = re.compile("|".join((
	r"\b(?:owner|maintainer)(?:'s|s'?)? (?:decision|choice)s?\b",
	rf"\bdecisions? (?:of|by) (?:the |a )?{WHO}\b",
	rf"\b(?:decision|choice)s? (?:(?:of|on|from) )?{DATE}",
	rf"\bdecided (?:(?:on|in) )?{DATE}",
	r"\bdecision [A-Z]\d?\b(?! \()",
	rf"\bdecided (?:per \w+ )?by (?:the |a )?{WHO}\b",
	rf"\bthe {WHO} (?:has |have )?(?:decide[sd]?|chose|agreed|approved|wants?|wanted)\b",
	rf"\b(?:agreed|approved|chosen|wanted|requested) (?:by|with) the {WHO}\b",
	r"\bas (?:agreed|decided)\b",
	r"\b(?:besluit|besloten|akkoord van)\b")), re.I)
CODES = re.compile(r"\b[RT]-\d{3}\b|(?<![\w-])[PX]-\d{1,2}\b(?!-)|(?<![\w-])B-\d{1,2}\b(?![.\w])|\btv-\d\d[a-z]?\b"
	r"|\b[Ff]inding \d+\b|\b[Mm]ilestone \d\b|\b[Pp]lan [A-Z]-\d|\boption [a-d]\)|\([Bb]\d{1,2}[a-c]?\)|\bB\d{1,2}[a-c]?(?=: | / B\d)"
	r"|\breview part \d|(?<!\w)\(review\)|\b[Pp]lan \d+[./]\d+\b|\bPlan \d+:|\bstep \d+ of the renaming\b|\bsince step \d+\b"
	r"|(?<![\w-])U\d{1,2}(?=[:,)])|\(M\d\)")
REVIEW_G = re.compile(r"(?<![\w-])G-\d{1,2}[a-z]?\b")
BEFORE_LAUNCH = re.compile(r"(?<!\bif )\bnot (?:yet )?public\b|\bpublic yet\b|\b(?:repository|project) is (?:still )?private\b"
	r"|\b(?:until|once|when|after|before) (?:the|this) (?:repository|project) (?:is|becomes|goes) public\b", re.I)
FOR_USERS = re.compile(r"^(docs/users|docs/plugin|clients)/")
ISSUE = re.compile(r"\bIssue #\d+|\(#\d{2,}[:)]")


# A date in the documentation is YYYY-MM-DD (or "December 2026"), and nothing is called a choice of the maintainers.
DAY_FIRST = re.compile(r"(?<![\w-])\d{1,2}-\d{2}-20\d{2}\b")
CHOICE = re.compile(r"\bthe (?:owner|maintainer)(?:'s|s') choice\b", re.I)

# How the maintainers make a feed is no part of this repository: a text says that they deliver it.
MAKING = re.compile(r"\bfeed tool\b|\b(?:in|with) their (?:own )?browser\b|\bbrowser of (?:the|a) maintainers?\b"
	r"|\bmaintainers?'s? (?:own )?(?:browser|tools?|test setup)\b|\bonly a browser can read\b"
	r"|\bin a (?:run|visit) (?:a person|a maintainer|they) starts?\b|\bperson's normal visit\b", re.I)


def plain(text):
	"""text with a line break, its indent and its comment sign as one space, and per character the line it is on."""
	out, lines, at, line = [], [], 0, 1
	for m in re.finditer(r"[ \t]*\n[ \t]*(?:(?:#+|//|\*|>)[ \t]+)?", text):
		out.append(text[at:m.start()] + " ")
		lines += [line] * (m.start() - at + 1)
		line += 1
		at = m.end()
	out.append(text[at:])
	return "".join(out), lines + [line] * (len(text) - at)


def wrong(rel, text):
	"""The refused texts of a file: ["file:line: text"]."""
	checks = [DECISIONS, CHOICE, MAKING]
	if not OVERVIEW.search(rel):
		checks.append(CODES)
		if not rel.endswith("commit_subject.py") and not rel.endswith("test_commit_subjects.py"):
			checks.append(ISSUE)
	if not GALAXY.search(rel):
		checks.append(REVIEW_G)
	flat, lines = plain(text)
	return [f"{rel}:{lines[m.start()]}: {m.group(0)}" for check in checks for m in check.finditer(flat)]


def before_launch(rel, text):
	"""The texts for users that are true only while the project is not public: ["file:line: text"]."""
	flat, lines = plain(text)
	return [f"{rel}:{lines[m.start()]}: {m.group(0)}" for m in BEFORE_LAUNCH.finditer(flat)] if FOR_USERS.search(rel) else []


def texts():
	"""(path, text) of every tracked text file these rules are for."""
	files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
	for rel in files:
		if not rel or rel == SELF or LEFT_OUT.search(rel) or not (ROOT / rel).is_file():
			continue
		try:
			yield rel, (ROOT / rel).read_text(encoding="utf-8")
		except UnicodeDecodeError:
			continue


def test_no_text_records_a_decision_or_has_a_code_of_a_review():
	found, read = [], 0
	for rel, text in texts():
		read += 1
		found += wrong(rel, text)
	assert read > 500
	assert not found, "say what the rule does and why, without who, when, a code or how a feed is made:\n" + "\n".join(found)


def test_a_date_in_the_documentation_has_the_year_first():
	found = []
	for path in sorted((ROOT / "docs").rglob("*.md")):
		rel = path.relative_to(ROOT).as_posix()
		if not OVERVIEW.search(rel):
			found += [f"{rel}: {m.group(0)}" for m in DAY_FIRST.finditer(path.read_text(encoding="utf-8"))]
	assert DAY_FIRST.search("read on 17-12-2026") and not DAY_FIRST.search("read on 2026-12-17, 0001104659-26-121675")
	assert not found, "write YYYY-MM-DD:\n" + "\n".join(found)


@pytest.mark.parametrize("text", [
	"left out (maintainer decision (2026-12-21)).", "(maintainer decision 2026-12-21)", "not tested (maintainer's decision)",
	"# (maintainer\n# decision, 20-12-2026: a warning)", "\t# is on (decision of\n\t# 18-12)", "Decided 2026-12-18: every list",
	"decision of the owner", "Decisions of the maintainers are in", "decided per source by the owner", "The owner decides.",
	"as agreed", "growing wait (decision B)", "see R-119", "(R-067/R-010)", "G-7: two jobs", "P-24 / B10: no", "the text (B14)",
	"finding 3: a run", "is the maintainers' choice", "Issue #95: the report", "(#104)", "stays, option a)", "B-3: the box",
	"The maintainers' choice: rights", "choice (18-12-2026): it stays", "the screens (review part 3): x", "the tool (review): x",
	"corrections (plan 18.3): x", "Plan 8/12: the feeds", "gone since step 9.", "(step 9 of the renaming)", "Plan 13: two",
	"# --- U1: the first question", "the way back (U5): x", "changes nothing (M3).", "G-2b: the folder"])
def test_a_refused_text(text):
	assert wrong("docs/x.md", text), text


@pytest.mark.parametrize("text", [
	"Decision (EU) 2017/899", "the weights are decided here", "read on 2026-12-21", "complete since 2026-12-22",
	"a maintainer decides per request", "the source that decided an exact tie", "EN 300 468, ISO 3166-2, RFC 9110",
	"pull request 143 of oe-alliance", "Eutelsat-8-West-B-8.0W", "GPL-2.0-or-later, UTF-8", "waiting for a decision",
	"color:#222", "Superbird B3", "see step 9 below", "the TV (step 5)", "plan 470 MHz", "len(review)", "a review by a maintainer", "a plan of 12 channels",
	"the maintainers deliver the feed", "open index.html in a browser", "with a headless browser"])
def test_an_allowed_text(text):
	assert not wrong("docs/x.md", text), text


def test_the_name_of_a_satellite_and_of_a_test_run_is_no_code():
	assert not wrong("curated/satellites/operators.md", "| Galaxy 33 | G-33 |")
	assert not wrong("docs/maintainers/testing-matrix.json", '"B1": {"text": "see B14: B3"}')
	assert wrong("docs/maintainers/testing-matrix.json", "maintainer decision 2026-12-20")


def test_after_the_launch_no_text_for_users_says_the_project_is_not_public():
	"""While "pre_launch" is true the texts are right; from the launch on they are refused, in the code of the clients too
	(their translations follow the code)."""
	if json.loads((ROOT / "curated" / "launch.json").read_text(encoding="utf-8"))["pre_launch"]:
		pytest.skip("not launched yet")
	found = [line for rel, text in texts() for line in before_launch(rel, text)]
	assert not found, "true only before the launch:\n" + "\n".join(found)


@pytest.mark.parametrize("text", [
	"the repository is not public yet", "the project is not\n# public on GitHub", "While the repository is private, test with",
	"it works once the\nrepository is public", "answers 404 until the repository is public"])
def test_a_text_of_before_the_launch(text):
	assert before_launch("docs/users/install.md", text) and before_launch("clients/shell/x.sh", text)
	assert not before_launch("docs/maintainers/when-public.md", text)


@pytest.mark.parametrize("text", ["The repository is public: no token is needed", "the public key", "your list is private", "if not public:"])
def test_a_text_that_stays_after_the_launch(text):
	assert not before_launch("docs/users/install.md", text)
