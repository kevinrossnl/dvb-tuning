"""Names in the repository (docs/maintainers/names.md, "Names"): scripts in snake_case, with the delivery type first when a script is
for one type only; file and folder names plural (satellites, cables, terrestrial), values singular."""
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def text_files():
	for folder, dirs, files in os.walk(ROOT):
		dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".pytest_cache")]
		for name in files:
			path = Path(folder) / name
			if path == Path(__file__).resolve():
				continue
			try:
				yield path, path.read_text(encoding="utf-8")
			except (UnicodeDecodeError, OSError):
				continue


# Workflow names (docs/maintainers/names.md): "[<types>-]<subject>", nouns for what the
# workflow keeps or delivers, lower case with hyphens; the file name is its name:.
WORKFLOW_NAMES = {"cables-terrestrial-sources", "receiver-uploads", "release", "results", "satellites-operators", "site", "tests"}


def test_no_archive_or_program_is_in_the_repository():
	"""A download or a build that a "git add" took along. A test makes the archives it needs itself."""
	names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\0")
	assert [n for n in names if re.search(r"\.(tar|gz|tgz|whl|zip|7z|xz|bz2|ipk|deb|exe|dll|so|pyc)$", n)] == []


def test_workflow_names_follow_the_scheme():
	folder = ROOT / ".github" / "workflows"
	files = sorted(folder.glob("*.y*ml"))
	assert {p.stem for p in files} == WORKFLOW_NAMES, "a new workflow: add it to WORKFLOW_NAMES (names.md, workflow names)"
	for path in files:
		assert path.suffix == ".yml", path.name
		assert re.fullmatch(r"[a-z]+(-[a-z]+)*", path.stem), path.name
		assert not path.stem.startswith("probe-"), "probes only on a throw-away branch"
		names = re.findall(r"(?m)^name:\s*(\S+)\s*$", path.read_text())
		assert names == [path.stem], f"{path.name}: name: must be the file name"


def test_workflows_of_one_type_carry_the_type():
	folder = ROOT / ".github" / "workflows"
	assert "name: satellites-operators\n" in (folder / "satellites-operators.yml").read_text()


def test_scripts_are_snake_case():
	"""In folders per part (satellites/, cables-terrestrial/, results/, checks/, release/, common/)."""
	assert not [p.name for p in (ROOT / "scripts").iterdir() if p.suffix in (".py", ".sh")]  # nothing at the top
	for path in (ROOT / "scripts").rglob("*"):
		if path.suffix in (".py", ".sh"):
			assert re.fullmatch(r"[a-z0-9_]+\.(py|sh)", path.name), f"{path.name}: script names are snake_case"


# What the project, its generator and its plugin were called before the first release. The code of the package and its test say that the
# plugin of that name is left alone. satellites-xml.org is another site.
FORMER = re.compile(r"satgen|satellites-xml(?!\.org)|satellites ?[-_]?update(?!d|_schedule)", re.I)
FORMER_PLUGIN_ALLOWED = ("clients/enigma2/build_ipk.py", "tests/workflows/test_release.py")


def test_former_names_are_used_nowhere():
	found = []
	for path, text in text_files():
		rel = path.relative_to(ROOT).as_posix()
		if rel not in FORMER_PLUGIN_ALLOWED:
			found += [f"{rel}:{n + 1}" for n, line in enumerate(text.splitlines()) if FORMER.search(line)]
	assert not found, "former names still used: " + ", ".join(found[:20])


def test_plugin_names():
	assert (ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "plugin.py").is_file()
	assert (ROOT / "clients" / "common" / "channel_lists_update.py").is_file() and (ROOT / "clients" / "shell" / "channel-lists-update.sh").is_file()


OFFICIAL_API = {"SECTION", "SOURCES", "collect", "our_networks", "check", "feed_states", "differences",
	"new_differences", "markdown"}


def test_official_passes_on_no_other_names():
	"""dvbgen/official/ is a package: a caller uses the module that has a name (common.py, registry.py)."""
	from dvbgen import official
	assert set(official.__all__) == OFFICIAL_API
