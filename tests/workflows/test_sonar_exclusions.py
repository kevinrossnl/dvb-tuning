"""Findings of SonarQube Cloud that are by design are recorded in git, not in SonarQube itself (that would be lost when
the project moves): per rule and folder in sonar-project.properties (sonar.issue.ignore.multicriteria), each with a
reason, and per line with "# NOSONAR - <reason>" (docs/maintainers/code-analysis.md, "By design")."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILE = ROOT / "sonar-project.properties"
ANALYSED = ("dvbgen", "scripts", "clients", ".github", "tests")
SUFFIXES = (".py", ".sh", ".yml", ".yaml")
# The number of NOSONAR lines today: one more needs this number raised in the same change, so none comes in unseen.
MAX_NOSONAR = 223
BROAD = {"**", "**/*", "**/*.py", "dvbgen/**", "dvbgen/**/*", "dvbgen/**/*.py", "clients/**", "clients/**/*",
	"clients/**/*.py"}


def multicriteria():
	"""{id: {"ruleKey", "resourceKey", "reason"}}: the reason is the comment block right above the first line of the
	entry, starting with "# reason:"."""
	lines = FILE.read_text(encoding="utf-8").splitlines()
	ids, entries = [], {}
	for i, line in enumerate(lines):
		key, _, value = line.partition("=")
		key = key.strip()
		if key == "sonar.issue.ignore.multicriteria":
			ids = [v.strip() for v in value.split(",") if v.strip()]
			continue
		m = re.fullmatch(r"sonar\.issue\.ignore\.multicriteria\.([^.]+)\.(ruleKey|resourceKey)", key)
		if not m:
			continue
		entry = entries.setdefault(m.group(1), {})
		entry[m.group(2)] = value.strip()
		if "reason" not in entry:
			block, j = [], i - 1
			while j >= 0 and lines[j].startswith("#"):
				block.insert(0, lines[j])
				j -= 1
			entry["reason"] = "\n".join(block)
	return ids, entries


def nosonar_lines():
	for folder in ANALYSED:
		for path in sorted((ROOT / folder).rglob("*")):
			if path.suffix not in SUFFIXES or "__pycache__" in path.parts or not path.is_file():
				continue
			for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
				if "NOSONAR" in line and path.name != Path(__file__).name:
					yield path.relative_to(ROOT), n, line


def test_every_exclusion_has_a_rule_a_place_and_a_reason():
	ids, entries = multicriteria()
	assert ids and sorted(ids) == sorted(entries), "every id once in the list and once defined"
	for name, entry in entries.items():
		assert re.fullmatch(r"[a-z]+:S\d+", entry.get("ruleKey", "")), name
		assert entry.get("resourceKey"), name
		assert entry["reason"].startswith("# reason: ") and len(entry["reason"]) > 40, name


def test_no_rule_is_left_out_for_a_whole_library():
	"""Only folders where no external data comes in: never a whole dvbgen/ or clients/ (there a line gets a NOSONAR
	with its own reason, or a real check)."""
	_, entries = multicriteria()
	for name, entry in entries.items():
		assert entry["resourceKey"] not in BROAD, name


def test_every_nosonar_has_a_reason():
	for path, n, line in nosonar_lines():
		assert re.search(r"NOSONAR - \S.{9,}", line), f"{path}:{n}: NOSONAR needs \" - <reason>\""


def test_no_nosonar_comes_in_unseen():
	count = len(list(nosonar_lines()))
	assert count <= MAX_NOSONAR, f"{count} NOSONAR lines, at most {MAX_NOSONAR}: give a reason in the review and raise it"
