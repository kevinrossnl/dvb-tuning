"""Which part of the generator may use which: what reads, votes on and checks the data does not need the pages made of it, and the code
for all sources does not need the reader of one source. An import inside a function counts too."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "dvbgen"
# Modules that make a page, a report or the website.
PAGES = {"attribution", "front_page", "network_pages", "network_report", "readmes", "report", "report_pages", "site", "site_data", "tuning_site"}
# Reading, matching, voting and checking.
DATA = ("aia", "checks", "combine", "corrections", "countries", "dataset", "deliveries", "download", "feed", "gate", "line_text", "list_systems",
	"markdown_text", "model", "names", "namespace", "networks", "parts", "positions", "receiver_si", "region_ids", "region_map", "regions",
	"retention", "signal", "status", "tuners")
# Still there: the rows of a check for the page of its position, and the names of the sources as the website shows them.
KNOWN = {("checks", "report_pages"), ("dataset", "site")}


def imports(path):
	"""The modules of dvbgen a file imports, as "report" or "official.parsers.terrestrial_ru_rtrs"."""
	package = ("dvbgen",) + path.relative_to(ROOT).parts[:-1]
	out = set()
	for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
		if isinstance(node, ast.Import):
			names = [a.name for a in node.names]
		elif isinstance(node, ast.ImportFrom):
			front = ".".join(package[:len(package) - node.level + 1]) if node.level else ""
			base = ".".join(x for x in (front, node.module) if x)
			names = [base] + [f"{base}.{a.name}" for a in node.names]
		else:
			continue
		out |= {n[len("dvbgen."):] for n in names if n.startswith("dvbgen.")}
	return out


def test_the_imports_of_a_file_are_found(tmp_path, monkeypatch):
	monkeypatch.setitem(globals(), "ROOT", tmp_path)
	(tmp_path / "official").mkdir()
	(tmp_path / "official" / "x.py").write_text("import os\nfrom ..report import a\ndef f():\n\tfrom . import vote\n\timport dvbgen.site\nfrom dvbgen import aia\n")
	assert imports(tmp_path / "official" / "x.py") == {"report", "report.a", "official", "official.vote", "site", "aia"}


@pytest.mark.parametrize("name", [*DATA, "formats", "sources"])
def test_the_data_does_not_need_the_pages(name):
	files = sorted((ROOT / name).glob("*.py")) if (ROOT / name).is_dir() else [ROOT / f"{name}.py"]
	assert files
	found = {(name, module) for f in files for module in imports(f) & PAGES}
	assert found == {k for k in KNOWN if k[0] == name}


def test_only_the_official_sources_know_the_reader_of_one_source():
	found = {f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*.py") if f.parent.name != "parsers"
		for module in imports(f) if module.startswith("official.parsers.")}
	assert {f for f in found if not f.startswith("official/")} == set()
