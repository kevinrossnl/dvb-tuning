"""Every label the issue forms, the workflows and the scripts use is in the checklist for a new repository
(docs/maintainers/repository-settings.md): GitHub drops a label of an issue form that does not exist without a word."""
import re
import shlex
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "docs" / "maintainers" / "repository-settings.md"


def used():
	out = {}

	def add(label, path):
		out.setdefault(label.strip(), path.name)
	for path in (ROOT / ".github" / "ISSUE_TEMPLATE").iterdir():
		text = path.read_text(encoding="utf-8")
		data = yaml.safe_load(text.split("---")[1] if path.suffix == ".md" else text)
		labels = data.get("labels") or []
		for label in labels.split(",") if isinstance(labels, str) else labels:
			add(label, path)
	for path in (ROOT / ".github" / "workflows").glob("*.yml"):
		for a, b in re.findall(r"(?:--label|--add-label|gh label create) +(?:\"([^\"]+)\"|([\w-]+))", path.read_text(encoding="utf-8")):
			add(a or b, path)
	for path in (ROOT / "scripts").rglob("*.py"):
		for label in re.findall(r"^LABEL = \"([^\"]+)\"", path.read_text(encoding="utf-8"), re.M):
			add(label, path)
	return out


def test_the_checklist_makes_every_label():
	commands = [shlex.split(line) for line in PAGE.read_text(encoding="utf-8").splitlines() if line.startswith("gh label create ")]
	made = {c[3] for c in commands}
	labels = used()
	assert set(labels) == made, labels
	assert {"receiver", "needs-review", "monitoring", "position-check"} <= made  # one of every kind of place
	for c in commands:
		assert "--force" in c and re.fullmatch(r"[0-9A-F]{6}", c[c.index("--color") + 1])
		assert 0 < len(c[c.index("--description") + 1]) <= 100  # GitHub's limit
