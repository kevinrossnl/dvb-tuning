"""tests/dvb-testfarm without dvb-testfarm: its files fit together, and what does not need enigma2 or an image runs here. The series
itself is skipped here, one line per file, with the command that runs it."""
import ast
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_receiver_web import extra

ROOT = Path(__file__).resolve().parents[2]
FARM = ROOT / "tests" / "dvb-testfarm"
FILES = sorted(path.name for path in FARM.glob("farm_*.py"))
IMAGES = ROOT / "docs" / "users" / "images"
SHELLS = [["sh"], ["dash"], ["busybox", "sh"]]
GUIDE = json.loads((FARM / "guide" / "scenes.json").read_text(encoding="utf-8"))


def load(name):
	"""A file of the folder that needs no dvb-testfarm. By path: the folder has a conftest.py and is not on the import path."""
	spec = importlib.util.spec_from_file_location("farm_" + name, FARM / (name + ".py"))
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


checklines, pictures = load("checklines"), load("pictures")


@pytest.mark.parametrize("name", FILES)
def test_the_series(name):
	pytest.skip("needs dvb-testfarm and Docker: tests/dvb-testfarm/run.sh " + name)


def test_the_readme_names_every_file():
	named = re.findall(r"^\| `(farm_\w+\.py)` \|", (FARM / "README.md").read_text(encoding="utf-8"), re.M)
	assert sorted(named) == FILES


@pytest.mark.parametrize("name", FILES)
def test_every_file_has_tests_and_says_what_they_need(name):
	"""A test without a mark `dut` gets no device; only one that makes its own container may do that."""
	tree = ast.parse((FARM / name).read_text(encoding="utf-8"))
	assert ast.get_docstring(tree)
	marked = "pytestmark" in {target.id for node in tree.body if isinstance(node, ast.Assign) for target in node.targets if isinstance(target, ast.Name)}
	tests = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
	assert tests
	bare = [t.name for t in tests if not marked and not t.decorator_list and "dut" in {a.arg for a in t.args.args}]
	assert bare == []


@pytest.mark.parametrize("name", ["run.sh", "in_image/inside.sh", "in_image/prepare.sh", "vdr/inside.sh"])
def test_the_scripts_in_every_shell(name):
	for shell in SHELLS:
		if shutil.which(shell[0]):
			assert subprocess.run([*shell, "-n", str(FARM / name)]).returncode == 0, shell


def test_the_checks_of_the_lite_plugin_also_read_as_python_2():
	"""They run with the Python 2.7 of old images."""
	text = (FARM / "in_image" / "lite_checks.py").read_text(encoding="utf-8")
	assert "from __future__ import absolute_import, division, print_function" in text
	assert [node.lineno for node in ast.walk(ast.parse(text)) if isinstance(node, (ast.JoinedStr, ast.NamedExpr, ast.AnnAssign))] == []


def test_the_groups_of_checks_are_in_the_script():
	script = (FARM / "in_image" / "inside.sh").read_text(encoding="utf-8")
	there = set(re.findall(r"^\t(\w+)\) group_\w+ ;;$", script, re.M))
	groups = next(ast.literal_eval(node.value) for node in ast.parse((FARM / "farm_images.py").read_text(encoding="utf-8")).body
		if isinstance(node, ast.Assign) and node.targets[0].id == "GROUPS")
	assert there == set(groups) | {"online"}


# --- the lines of the checks ----------------------------------------------------------------------------------------

def test_only_unknown_failures_count():
	found = checklines.read("noise\n@@ a.one ok fine\n@@ a.two fail broken\n@@ a.three fail known\n@@ a.four skip no curl\n@@ a.five\n")
	assert found == {"a.one": ("ok", "fine"), "a.two": ("fail", "broken"), "a.three": ("fail", "known"), "a.four": ("skip", "no curl")}
	accepted = checklines.known("# text\nmine\ta.three\ta reason\n*\ta.one\tgone\nother\ta.two\tnot here\n", "mine")
	assert accepted == {"a.three": "a reason", "a.one": "gone"}
	assert checklines.judge(found, accepted) == ({"a.two": "broken"}, ["a.one"])


def test_a_failure_is_not_covered_by_a_later_line():
	assert checklines.read("@@ a fail first\n@@ a ok second\n") == {"a": ("fail", "first")}


@pytest.mark.parametrize("name, columns", [("images", 3), ("known-failures", 3)])
def test_the_examples_of_the_tables(name, columns):
	assert checklines.table((FARM / (name + ".example.tsv")).read_text(encoding="utf-8"), columns)
	with pytest.raises(ValueError, match="2 columns"):
		checklines.table("one\ttwo\n", columns)


# --- the pictures of the user guide -----------------------------------------------------------------------------------

def test_every_picture_of_the_guide_is_made_or_has_a_reason():
	made = {scene["name"] + ".png" for scene in GUIDE["scenes"]}
	assert made & set(GUIDE["not_made"]) == set()
	assert made | set(GUIDE["not_made"]) == {path.name for path in IMAGES.glob("*.png")}


def test_the_titles_of_the_guide_are_texts_of_the_plugin():
	pot = (ROOT / "clients/enigma2/plugin/ChannelListsUpdate/locale/ChannelListsUpdate.pot").read_text(encoding="utf-8")
	texts = set(re.findall(r'^msgid "(.*)"$', pot, re.M)) | {"Channel Lists Update", "Question"}  # the name, and a title of enigma2
	titles = {scene["title"].partition(" - step ")[0] for scene in GUIDE["scenes"]}
	assert titles - texts == set()


def test_reading_and_comparing_pictures():
	name = "main-screen.png"
	width, height, pixels = guide = pictures.read_png((IMAGES / name).read_bytes())
	assert len(pixels) == width * height * 3
	border = bytes(3 * 5)
	whole = (width + 10, height + 6, bytes(3 * 3 * (width + 10)) + b"".join(border + pixels[y * width * 3:(y + 1) * width * 3] + border
		for y in range(height)) + bytes(3 * 3 * (width + 10)))
	assert pictures.differences(whole, guide) == 0
	changed = bytearray(whole[2])
	at = (10 * whole[0] + 20) * 3
	changed[at] = (changed[at] + 128) % 256
	assert pictures.differences((whole[0], whole[1], bytes(changed)), guide) == 1


def test_the_reader_agrees_with_opencv():
	"""Another reader sees the same pixels in a picture that uses the filters of PNG."""
	cv2 = extra("cv2")
	for path in sorted(IMAGES.glob("*.png"))[:3]:
		width, height, pixels = pictures.read_png(path.read_bytes())
		assert cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB).tobytes() == pixels, path.name
