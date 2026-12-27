"""The curated files (curated/, data/ before the folders per part) that the scripts and workflows read must exist.

A path that points to a folder that moved is skipped without a word by `[ ! -f ... ] ||`: compare.sh read
data/<type>/names.json, corrections.json, band-limits.json and regions.json for two days after data/ became curated/,
and the derived lines (country lists, names, corrections, band limits) disappeared once retention let them go."""

import glob
import os
import re

import pytest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
COMPARE = os.path.join(ROOT, "scripts", "results", "compare.sh")
# the optional files of compare.sh: option -> file name per delivery system folder ($f)
OPTIONAL = {"--names-file": "names.json", "--corrections": "corrections.json", "--band-limits": "band-limits.json",
	"--regions": "regions.json"}


def _text(path):
	return open(path, encoding="utf-8").read()


def _scripts_and_workflows():
	files = glob.glob(os.path.join(ROOT, "scripts", "**", "*.sh"), recursive=True)
	files += glob.glob(os.path.join(ROOT, "scripts", "**", "*.py"), recursive=True)
	files += glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))
	return sorted(files)


@pytest.mark.parametrize("option,name", sorted(OPTIONAL.items()))
def test_compare_reads_every_optional_curated_file_from_a_folder_that_exists(option, name):
	text = _text(COMPARE)
	found = re.findall(r'\[ ! -f "([^"]+)" \] \|\| set -- "\$@" ' + re.escape(option) + r' "([^"]+)"', text)
	assert found, f"compare.sh no longer passes {option}"
	for tested, passed in found:
		assert tested == passed
		assert passed.endswith("/" + name)
		existing = [f for f in ("satellites", "cables", "terrestrial", "atsc")
			if os.path.isfile(os.path.join(ROOT, passed.replace("$f", f)))]
		assert existing, f"compare.sh reads {passed}: no such file for any delivery system (moved folder?)"


def test_terrestrial_reads_its_band_limits_and_regions():
	text = _text(COMPARE)
	for name in ("names.json", "corrections.json", "band-limits.json", "regions.json"):
		assert f'"curated/$f/{name}"' in text
		assert os.path.isfile(os.path.join(ROOT, "curated", "terrestrial", name))
	for name in ("names.json", "corrections.json"):
		assert os.path.isfile(os.path.join(ROOT, "curated", "cables", name))


def test_no_script_or_workflow_points_to_the_former_data_folder():
	assert not os.path.isdir(os.path.join(ROOT, "data"))
	stale = []
	for path in _scripts_and_workflows():
		for n, line in enumerate(_text(path).splitlines(), 1):
			# a path relative to the repository root that starts with data/ (not tests/data/, docs/data/, .../data/)
			if re.search(r'(?<![\w./$-])data/', line) and "--data" not in line:
				stale.append(f"{os.path.relpath(path, ROOT)}:{n}: {line.strip()}")
	assert not stale, "paths into data/ (now curated/):\n" + "\n".join(stale)


def test_every_curated_path_in_the_scripts_and_workflows_exists():
	missing = []
	for path in _scripts_and_workflows():
		for n, line in enumerate(_text(path).splitlines(), 1):
			for ref in re.findall(r'(?<![\w./-])curated/[A-Za-z0-9_./$-]*', line):
				ref = ref.rstrip(".")
				variants = [ref.replace("$f", f) for f in ("satellites", "cables", "terrestrial", "atsc")] if "$f" in ref else [ref]
				if not any(os.path.exists(os.path.join(ROOT, v)) for v in variants):
					missing.append(f"{os.path.relpath(path, ROOT)}:{n}: {ref}")
	assert not missing, "curated paths that do not exist:\n" + "\n".join(missing)
