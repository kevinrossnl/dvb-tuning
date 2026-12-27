"""Every environment variable, repository variable and secret is in the table of docs/maintainers/configuration.md.

The names are collected from the code itself: `vars.X` and `secrets.X` and the `env:` keys of the workflows,
`os.environ.get("X")`, `os.environ["X"]` and `os.getenv("X")` in Python (also through a module constant), and
`${X:-...}` (`-`, `=`, `?`, with or without `:`) in the shell scripts. A new variable fails this test until it has a
row in the table; a row whose variable is no longer used anywhere fails it too."""
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "maintainers" / "configuration.md"

WORKFLOW_REF = re.compile(r"\b(?:vars|secrets)\.([A-Za-z_][A-Za-z0-9_]*)")
PY_ENV = re.compile(r"""(?:environ\.get|environ\.setdefault|getenv)\(\s*["']([A-Z_][A-Z0-9_]*)["']|environ\[\s*["']([A-Z_][A-Z0-9_]*)["']\s*\]""")
PY_ENV_CONSTANT = re.compile(r"""(?:environ\.get|environ\.setdefault|getenv)\(\s*([A-Z_][A-Z0-9_]*)\s*[,)]|\)\.get\(\s*([A-Z_][A-Z0-9_]*)\s*[,)]""")
SH_ENV = re.compile(r"\$\{([A-Z_][A-Z0-9_]*):?[-=?]")
# GITHUB_TOKEN is the token GitHub gives every run (github.token); it is no setting of this repository.
NOT_A_SETTING = {"GITHUB_TOKEN"}


def workflow_names(text):
	"""Repository variables, secrets and env keys of one workflow."""
	names = set(WORKFLOW_REF.findall(text))

	def walk(node):
		if isinstance(node, dict):
			for key, value in node.items():
				if key == "env" and isinstance(value, dict):
					names.update(value)
				walk(value)
		elif isinstance(node, list):
			for item in node:
				walk(item)
	walk(yaml.safe_load(text))
	return names - NOT_A_SETTING


def python_names(text):
	"""Environment variables a Python file reads, also through a constant (SETTING = "X"; environ.get(SETTING))."""
	names = {a or b for a, b in PY_ENV.findall(text)}
	for a, b in PY_ENV_CONSTANT.findall(text):
		m = re.search(r"^%s\s*=\s*[\"']([A-Z_][A-Z0-9_]*)[\"']" % re.escape(a or b), text, re.M)
		if m:
			names.add(m.group(1))
	return names


def shell_names(text):
	return set(SH_ENV.findall(text))


def code_files():
	for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
		yield path, workflow_names
	for folder in ("scripts", "dvbgen", "clients"):
		for base, dirs, files in os.walk(ROOT / folder):
			dirs[:] = [d for d in dirs if d not in ("__pycache__", "locale")]
			for name in sorted(files):
				if name.endswith(".py"):
					yield Path(base) / name, python_names
				elif name.endswith(".sh"):
					yield Path(base) / name, shell_names


def used():
	"""{name: [files that use it]}."""
	found = {}
	for path, collect in code_files():
		for name in collect(path.read_text(encoding="utf-8")):
			found.setdefault(name, []).append(path.relative_to(ROOT).as_posix())
	return found


def documented():
	"""The names in the first column of the tables of docs/maintainers/configuration.md (several per cell, comma-separated)."""
	names = set()
	for line in DOC.read_text(encoding="utf-8").splitlines():
		cells = line.split("|")
		if line.startswith("|") and len(cells) > 2:
			names.update(re.findall(r"`([A-Z_][A-Z0-9_<>]*)`", cells[1]))
	return names


def test_every_variable_is_in_the_table():
	missing = {name: files for name, files in used().items() if name not in documented()}
	assert not missing, "not in docs/maintainers/configuration.md: " + ", ".join(f"{n} ({', '.join(f)})" for n, f in sorted(missing.items()))


def test_every_row_of_the_table_is_still_used():
	stale = sorted(n for n in documented() if "<" not in n and n not in used())
	assert not stale, "in docs/maintainers/configuration.md but used nowhere: " + ", ".join(stale)


def test_the_collectors_find_a_new_variable():
	workflow = "on: push\njobs:\n  a:\n    env:\n      NEW_ONE: x\n    steps:\n      - run: echo ${{ vars.NEW_VAR }} ${{ secrets.NEW_SECRET }} ${{ secrets.GITHUB_TOKEN }}\n"
	assert workflow_names(workflow) == {"NEW_ONE", "NEW_VAR", "NEW_SECRET"}
	assert python_names('x = os.environ.get("NEW_A")\ny = os.environ["NEW_B"]\nz = os.getenv("NEW_C", "")\n') == {"NEW_A", "NEW_B", "NEW_C"}
	assert python_names('SETTING = "NEW_D"\ndef f(environ):\n\treturn (os.environ if environ is None else environ).get(SETTING, "off")\n') == {"NEW_D"}
	assert shell_names('A=${NEW_E:-1}\nB=${NEW_F-}\n: "${NEW_G:=x}"\nC=${LOCAL}\nD=$OTHER\n') == {"NEW_E", "NEW_F", "NEW_G"}


def test_known_settings_are_found_and_documented():
	found = used()
	for name in ("SETTINGS_WEIGHT_OPENPLI_COMMUNITY", "REMOVE_AFTER_DAYS", "RESULTS_VERSIONS", "SEC_USER_AGENT",
			"CABLES_TERRESTRIAL_FEEDS_VOTE", "CACHE_BRANCH", "GH_TOKEN"):
		assert name in found and name in documented(), name
