"""README.md files per folder: generated on the results branch (dvbgen/readmes.py), by hand on main."""
import re
import subprocess
import sys
from pathlib import Path

from dvbgen import readmes
from dvbgen.model import FOLDERS

ROOT = Path(__file__).resolve().parents[2]


def results(tmp_path, services=True, cable_terrestrial=True):
	out = tmp_path / "out"
	(out / "sources" / "satellites").mkdir(parents=True)
	for name in ("kingofsat", "lyngsat"):
		(out / "sources" / "satellites" / f"{name}.xml").write_text("<satellites/>\n")
	if cable_terrestrial:
		for folder in ("cables", "terrestrial"):
			(out / "sources" / folder).mkdir()
			(out / "sources" / folder / "oe-alliance.xml").write_text("x\n")
	if services:
		for group in ("19.2E", "13.0E"):
			(out / "services" / "satellites" / group).mkdir(parents=True)
			(out / "services" / "satellites" / group / "services.json").write_text("{}")
	return out


def test_results_readmes_name_every_folder_and_count_its_groups(tmp_path):
	out = results(tmp_path)
	written = readmes.write_results(str(out))
	assert sorted(written) == ["services/README.md", "services/cables/README.md", "services/satellites/README.md",
		"services/terrestrial/README.md", "sources/README.md", "sources/cables/README.md", "sources/satellites/README.md",
		"sources/terrestrial/README.md"]
	sat = (out / "services" / "satellites" / "README.md").read_text()
	assert "2 groups" in sat and "19.2E" in sat
	cab = (out / "services" / "cables" / "README.md").read_text()
	assert "No services yet" in cab and "opt-in" in cab and "Cable and terrestrial: opt-in" in cab
	src = (out / "sources" / "satellites" / "README.md").read_text()
	assert "[lyngsat.xml](lyngsat.xml)" in src and "the terms of lyngsat.com apply" in src
	assert "the combined files are under GPL-2.0-or-later" in (out / "sources" / "README.md").read_text()
	assert "settings-openpli-community" not in src  # only the files of this run
	assert "dtv-scan-tables" not in (out / "sources" / "cables" / "README.md").read_text()
	assert "[satellites/](satellites/)" in (out / "sources" / "README.md").read_text()
	# a second run gives the same files (no date in them: they change only when the folder changes)
	before = {p: (out / p).read_text() for p in written}
	readmes.write_results(str(out))
	assert {p: (out / p).read_text() for p in written} == before


def test_every_file_of_a_source_has_its_origin_and_licence(tmp_path):
	from dvbgen.official import registry
	for s in registry.SOURCES:
		folder = tmp_path / "sources" / FOLDERS[s.delivery]
		folder.mkdir(parents=True, exist_ok=True)
		(folder / f"{s.name}.xml").write_text("<x/>")
	(tmp_path / "sources" / "cables" / "other.xml").write_text("<x/>")
	readmes.write_results(str(tmp_path))
	for s in registry.SOURCES:
		text = (tmp_path / "sources" / FOLDERS[s.delivery] / "README.md").read_text()
		(row,) = [line for line in text.splitlines() if line.startswith(f"| [{s.name}.xml]")]
		cells = [c.strip() for c in row.replace("\\|", "").strip("|").split("|")]
		assert len(cells) == 3 and all(cells) and s.page in cells[1], row
	assert "| [other.xml](other.xml) | other | the terms of that source |" in (tmp_path / "sources" / "cables" / "README.md").read_text()


def test_no_services_folder_without_services_and_no_cable_folders_without_cable(tmp_path):
	out = results(tmp_path, services=False, cable_terrestrial=False)
	written = readmes.write_results(str(out))
	assert sorted(written) == ["sources/README.md", "sources/satellites/README.md"]
	assert not (out / "services").exists()


def test_command_line(tmp_path):
	out = results(tmp_path)
	r = subprocess.run([sys.executable, "-m", "dvbgen", "readmes", str(out)], cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert (out / "services" / "terrestrial" / "README.md").is_file()


def test_compare_writes_the_results_readmes():
	text = (ROOT / "scripts" / "results" / "compare.sh").read_text()
	assert 'python3 -m dvbgen readmes "$O"' in text


# --- main: by hand ---------------------------------------------------------------------------------------------------

MAIN = ["curated", "curated/satellites", "curated/cables", "curated/terrestrial", "scripts", "inputs", "inputs/feeds",
	"inputs/fleets", "inputs/receivers", "tests"]


def test_every_folder_people_or_programs_look_at_has_a_readme():
	for folder in MAIN:
		assert (ROOT / folder / "README.md").is_file(), f"{folder}/README.md"


def test_data_readmes_name_every_file_of_their_folder():
	for folder in ("curated", "curated/satellites", "curated/cables", "curated/terrestrial"):
		text = (ROOT / folder / "README.md").read_text()
		for path in (ROOT / folder).iterdir():
			if path.name != "README.md":
				assert f"`{path.name}`" in text or f"`{path.name}/`" in text, f"{folder}/README.md does not name {path.name}"


def test_scripts_readme_has_one_line_per_script():
	text = (ROOT / "scripts" / "README.md").read_text()
	listed = re.findall(r"^- `([a-z-]+/[a-z0-9_]+\.(?:py|sh))`", text, re.M)
	scripts = sorted(p.relative_to(ROOT / "scripts").as_posix() for p in (ROOT / "scripts").rglob("*") if p.suffix in (".py", ".sh"))
	assert sorted(listed) == scripts, f"missing: {sorted(set(scripts) - set(listed))}, not there: {sorted(set(listed) - set(scripts))}"
	assert len(listed) == len(set(listed))


def test_main_readme_links_contributing_and_security():
	"""A new visitor finds how to contribute and how to report a vulnerability from the README itself."""
	text = (ROOT / "README.md").read_text()
	for name in ("CONTRIBUTING.md", "SECURITY.md"):
		assert f"]({name})" in text, f"README.md does not link {name}"


def test_sec_fleets_docstring_names_the_secret():
	"""SEC_USER_AGENT is a repository secret (the address is masked in the public logs), not a variable."""
	text = (ROOT / "scripts" / "satellites" / "sec_fleets.py").read_text()
	assert "SEC_USER_AGENT (optional, a repository secret in the workflow" in text


def test_the_docs_name_the_screens_of_now():
	"""The README and the user guide name the screens of the plugin as they are (Update lists, Contribute scans,
	Advanced)."""
	readme = "".join(p.read_text() for p in [ROOT / "README.md", *sorted((ROOT / "docs" / "users").glob("*.md"))])
	for old in ("In *Scan*", "Channel Lists Update > satellites.xml >", "update it weekly?"):
		assert old not in readme, old
	for screen in ("*Update lists*", "*Contribute scans*", "*Advanced*"):
		assert screen in readme, screen
