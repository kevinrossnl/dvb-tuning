"""The format register (dvbgen/formats/registry.py): every output format made from the lists in one place, with its
folder, archive, README text and the licence filter, which no format can leave out. layout, the published-files
check, the export command (scripts/results/export_format.py), compare.sh and the results workflow read it."""
import inspect
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from dvbgen import layout, provenance, published
from dvbgen.formats import licence, networkxml, registry, satxml
from dvbgen.model import Satellite, Transponder

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "results" / "export_format.py"


def test_the_formats_and_their_order():
	assert registry.NAMES == ("enigma2", "dvbv5", "neutrino", "vdr", "dvbviewer", "kaffeine", "satlink", "satlook")
	assert [f.name for f in registry.EXPORTS] == ["dvbv5", "neutrino", "vdr", "dvbviewer", "kaffeine", "satlink", "satlook"]
	assert registry.get("vdr").title == "VDR" and registry.get("neutrino").archive == "neutrino.tar.gz"
	with pytest.raises(KeyError):
		registry.get("other")


def test_every_entry_is_complete():
	for fmt in registry.FORMATS:
		assert re.fullmatch(r"[a-z][a-z0-9]*", fmt.name), fmt.name
		assert fmt.folder == f"formats/{fmt.name}"
		assert fmt.readme.startswith(f"- [{fmt.name}/]({fmt.name}/): ") and fmt.readme.endswith("\n")
		assert set(fmt.deliveries) <= {"satellite", "cable", "terrestrial", "atsc"} and fmt.deliveries
	for fmt in registry.EXPORTS:
		module = fmt.load()
		for name in ("validate_folder", "archive", "ARCHIVE"):
			assert hasattr(module, name), (fmt.name, name)
		assert module.ARCHIVE == fmt.archive
		assert fmt.report and fmt.title


def test_layout_is_made_from_the_register():
	assert layout.FORMATS == registry.NAMES
	assert layout.OWN_SUMS == tuple(f.folder for f in registry.FORMATS) + ("provenance", "reports")
	assert layout.FLAT_FORMATS == {f.name: f.folder for f in registry.EXPORTS}
	for fmt in registry.FORMATS:
		assert fmt.readme in layout.FORMATS_README


def test_the_licence_filter_is_not_up_to_a_format():
	"""A writer never sees the provenance: the register leaves out what only restricted sources have, for every
	format, before it calls the writer."""
	for fmt in registry.EXPORTS:
		assert "provenance" not in inspect.signature(fmt.make).parameters, fmt.name
	assert licence.RESTRICTED == frozenset({"settings-openpli-community"})


@pytest.mark.parametrize("name", [f.name for f in registry.EXPORTS])
def test_restricted_transponders_are_left_out_in_every_format(name):
	data = ROOT / "tests" / "data" / "vdr"
	sats = satxml.read(str(data / "satellites.xml"))
	every = [{"position": s.position, "transponder": tp.label(), "sources": sorted(licence.RESTRICTED)}
		for s in sats for tp in s.transponders]
	fmt = registry.get(name)
	files, left_out, _ = registry.export(fmt, {"satellite": sats}, provenance=every)
	empty, none, _ = registry.export(fmt, {"satellite": []}, provenance=None)
	assert files == empty and none == 0
	assert left_out == sum(len(s.transponders) for s in sats) > 0
	kept, _, _ = registry.export(fmt, {"satellite": sats}, provenance=[])
	assert kept != empty


def test_the_lists_a_format_takes():
	"""One dictionary per kind of list: what a format does not take is not given to it, None is not made, a kind this
	project does not have is an error."""
	lists = {"terrestrial": [1], "satellite": [2], "cable": None}
	assert list(registry.taken(registry.get("vdr"), lists).items()) == [("satellite", [2]), ("terrestrial", [1])]
	assert registry.taken(registry.get("dvbviewer"), lists) == {"satellite": [2]}
	for fmt in registry.EXPORTS:
		assert list(inspect.signature(fmt.make).parameters) == ["lists", "header"] + ["known"] * fmt.evidence, fmt.name
		with pytest.raises(ValueError, match="isdb"):
			registry.export(fmt, {"satellite": [], "isdb": []})


def test_licence_filter():
	sats = satxml.read(str(ROOT / "tests" / "data" / "vdr" / "satellites.xml"))
	first = next(s for s in sats if len(s.transponders) >= 2)
	at = sats.index(first)
	tp = first.transponders[0]
	prov = [{"position": first.position, "transponder": tp.label(), "sources": ["settings-openpli-community"]},
		{"position": first.position, "transponder": first.transponders[1].label(),
			"sources": ["settings-openpli-community", "lyngsat"]}]
	kept, left_out = licence.without_restricted(sats, prov)
	assert left_out == 1 and len(kept[at].transponders) == len(first.transponders) - 1
	assert tp not in kept[at].transponders and first.transponders[1] in kept[at].transponders
	assert kept[at] is not first and all(k is s for k, s in zip(kept, sats) if s is not first)  # the input stays
	assert licence.without_restricted(sats, None) == (sats, 0)


def test_the_licence_filter_leaves_a_neighbour_with_the_same_label_alone():
	"""11000.0 H only HansSettings has, 11000.4 H and 11000.0 H at another symbol rate are of free sources."""
	tps = [Transponder(11000000, 0, 22000000), Transponder(11000400, 0, 4000000), Transponder(11000000, 0, 5000000)]
	clusters = [SimpleNamespace(included=True, position=192, transponder=tp, sources=sources, provenance={}, conflicts={},
		tie_breaks={}) for tp, sources in zip(tps, (["settings-openpli-community"], ["kingofsat", "lyngsat"], ["lyngsat"]))]
	sats = [Satellite(192, "19.2E Astra", 1, tps)]
	kept, left_out = licence.without_restricted(sats, provenance.satellites(SimpleNamespace(clusters=clusters)))
	assert left_out == 1 and kept[0].transponders == tps[1:]


@pytest.mark.parametrize("name", ["neutrino", "vdr"])
def test_the_command_writes_the_golden_files(tmp_path, name):
	data = ROOT / "tests" / "data" / name
	out = tmp_path / name
	r = subprocess.run([sys.executable, str(SCRIPT), name, str(data / "satellites.xml"), str(out), "--provenance",
		str(data / "satellites-provenance.json"), "--cables", str(data / "cables.xml"), "--terrestrial",
		str(data / "terrestrial.xml")], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	expected = data / "expected"
	want = sorted(str(p.relative_to(expected)) for p in expected.rglob("*") if p.is_file())
	assert sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()) == want
	for rel in want:
		assert (out / rel).read_bytes() == (expected / rel).read_bytes(), rel


def test_the_command_lists_titles_and_report_texts(tmp_path):
	r = subprocess.run([sys.executable, str(SCRIPT), "--list"], capture_output=True, text=True)
	assert r.returncode == 0 and r.stdout.split() == ["dvbv5", "neutrino", "vdr", "dvbviewer", "kaffeine", "satlink", "satlook"]
	r = subprocess.run([sys.executable, str(SCRIPT), "--title", "neutrino"], capture_output=True, text=True)
	assert r.stdout == "Neutrino\n"
	r = subprocess.run([sys.executable, str(SCRIPT), "--report", "dvbv5", "--cables", "x/cables.xml"], capture_output=True,
		text=True)
	assert "(dvb-s/ from satellites.xml, dvb-c/ from cables.xml; all in dvbv5.tar.gz)" in r.stdout
	r = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
	assert r.returncode == 2
	r = subprocess.run([sys.executable, str(SCRIPT), "--title", "other"], capture_output=True, text=True)
	assert r.returncode == 2 and "other" in r.stderr


def test_check_all(tmp_path):
	import shutil
	formats = tmp_path / "formats"
	for name in ("neutrino", "vdr", "dvbviewer", "kaffeine"):
		shutil.copytree(ROOT / "tests" / "data" / name / "expected", formats / name)
		if registry.get(name).archive_only:
			registry.archive(registry.get(name), str(formats / name))
	r = subprocess.run([sys.executable, str(SCRIPT), "--check-all", str(formats)], capture_output=True, text=True)
	assert r.returncode == 1 and "formats/dvbv5: missing" in r.stderr.replace(str(tmp_path) + "/", "")
	sat = tmp_path / "satellites.xml"
	shutil.copy(ROOT / "tests" / "data" / "vdr" / "satellites.xml", sat)
	for name in ("dvbv5", "satlink", "satlook"):
		subprocess.run([sys.executable, str(SCRIPT), name, str(sat), str(formats / name)], check=True, capture_output=True)
	r = subprocess.run([sys.executable, str(SCRIPT), "--check-all", str(formats)], capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert r.stdout.count("are in the format") == 7
	(formats / "vdr" / "stray.txt").write_text("x")
	r = subprocess.run([sys.executable, str(SCRIPT), "--check", "vdr", str(formats / "vdr")], capture_output=True,
		text=True)
	assert r.returncode == 1 and "stray.txt: not a file of the VDR folder" in r.stderr


PC_FORMATS = [f for f in registry.EXPORTS if f.archive_only]


def test_the_formats_for_a_pc_are_an_archive_only():
	assert [f.name for f in PC_FORMATS] == ["dvbviewer", "kaffeine"]


@pytest.mark.parametrize("fmt", PC_FORMATS, ids=lambda f: f.name)
def test_an_archive_only_folder(tmp_path, fmt):
	import shutil
	import tarfile
	expected = ROOT / "tests" / "data" / fmt.name / "expected"
	folder = tmp_path / fmt.name
	shutil.copytree(expected, folder)
	assert registry.check_files(fmt, str(folder))[1] == []
	assert registry.check_folder(fmt, str(folder))[1]  # loose files and no archive: not as published
	registry.archive(fmt, str(folder))
	assert sorted(p.name for p in folder.iterdir()) == ["README.md", fmt.archive]
	with tarfile.open(folder / fmt.archive) as tar:
		assert sorted(tar.getnames()) == sorted(f"{fmt.name}/{p.name}" for p in expected.iterdir())
		for p in expected.iterdir():
			assert tar.extractfile(f"{fmt.name}/{p.name}").read() == p.read_bytes()
	count, problems = registry.check_folder(fmt, str(folder))
	assert count == sum(p.name != "README.md" for p in expected.iterdir()) and problems == []
	loose = next(p for p in expected.iterdir() if p.name != "README.md")
	shutil.copy(loose, folder)
	assert registry.check_folder(fmt, str(folder))[1] == [f"{loose.name}: published only inside {fmt.archive}"]
	(folder / loose.name).unlink()
	(folder / fmt.archive).write_bytes((folder / fmt.archive).read_bytes()[:200])
	assert registry.check_folder(fmt, str(folder))[0] == 0


@pytest.mark.parametrize("member, kind", [("../evil", "0"), ("dvbviewer/sub/x", "0"), ("other/x", "0"), ("dvbviewer/x", "2")])
def test_an_archive_with_another_member_is_refused(tmp_path, member, kind):
	import tarfile
	fmt = registry.get("dvbviewer")
	with tarfile.open(tmp_path / fmt.archive, "w:gz") as tar:
		info = tarfile.TarInfo(member)
		info.type, info.linkname = kind.encode(), "/etc/passwd"
		tar.addfile(info)
	count, problems = registry.check_folder(fmt, str(tmp_path))
	assert count == 0 and "does not belong in the archive" in problems[0]


def test_published_check_reads_every_format(tmp_path):
	(tmp_path / "formats" / "vdr").mkdir(parents=True)
	texts = [f.text for f in published.check_layout(str(tmp_path))]
	assert "formats/vdr/: no VDR files" in texts


def test_compare_and_the_workflow_name_no_format():
	"""compare.sh and the results workflow loop over the register: a new format needs no line in them."""
	compare = (ROOT / "scripts" / "results" / "compare.sh").read_text()
	workflow = (ROOT / ".github" / "workflows" / "results.yml").read_text()
	assert "scripts/results/export_format.py --list" in compare
	assert "python3 scripts/results/export_format.py --check-all out/formats" in workflow
	for fmt in registry.EXPORTS:
		assert f"export_{fmt.name}.py" not in compare + workflow
		assert f"out/formats/{fmt.name}/" not in workflow
		assert not (ROOT / "scripts" / "results" / f"export_{fmt.name}.py").exists()


def test_maintainer_docs_explain_a_new_format():
	text = (ROOT / "docs" / "maintainers" / "adding-a-format.md").read_text()
	assert "dvbgen/formats/registry.py" in text and "licence" in text
	assert "adding-a-format.md" in (ROOT / "docs" / "maintainers" / "README.md").read_text()


# Written by hand: what each page has to say of every format ({name}, {title}, {archive}).
DOCS = {
	"README.md": ("{title}",),
	"docs/README.md": ("{title}",),
	"docs/data/README.md": ("{title}",),
	"docs/data/licences.md": ("{title}",),
	"docs/data/formats/README.md": ("({name}.md)",),
	"docs/data/results-layout.md": ("results/formats/{name})", "(formats/{name}.md)"),
	"docs/how-it-works/results-and-branches.md": ("`formats/{name}/`", "data/formats/{name}.md"),
	"docs/maintainers/releases.md": ("`formats/{name}/`", "`{archive}`"),
}


@pytest.mark.parametrize("page", sorted(DOCS))
def test_the_docs_name_every_format(page):
	text = (ROOT / page).read_text(encoding="utf-8")
	missing = [want.format(**vars(f)) for f in registry.EXPORTS for want in DOCS[page] if want.format(**vars(f)) not in text]
	assert not missing, f"{page}: {missing}"


def test_every_format_has_a_page():
	for fmt in registry.EXPORTS:
		text = (ROOT / "docs" / "data" / "formats" / f"{fmt.name}.md").read_text(encoding="utf-8")
		assert f"formats/{fmt.name}/" in text and fmt.archive in text, fmt.name


def test_the_licence_texts_name_every_format():
	from dvbgen import attribution
	for fmt in registry.EXPORTS:
		assert fmt.title in attribution.LICENCE_TEXT and fmt.title in attribution.LICENCE_HEADER, fmt.name


def test_registry_reads_lists_from_files(tmp_path):
	data = ROOT / "tests" / "data" / "vdr"
	cables = networkxml.read(str(data / "cables.xml"), "cable")
	files, _, _ = registry.export(registry.get("dvbv5"), {"satellite": satxml.read(str(data / "satellites.xml")), "cable": cables})
	assert any(p.startswith("dvb-c/") for p in files) and "README.md" in files
	assert json.dumps(sorted(files))  # plain relative paths
