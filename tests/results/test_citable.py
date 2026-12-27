"""The data set others can cite (dvbgen/citable.py, docs/data/citable-data-set.md): a dated snapshot of the published lists in one
archive, with its description, licence, sources and citation file."""
import csv
import hashlib
import io
import json
import re
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml
from test_site import ACCOUNT, BOX, SERVICE_NAMES, make_results

from dvbgen import citable, dataset

ROOT = Path(__file__).resolve().parents[2]
CITATION = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def results(tmp_path_factory):
	folder = make_results(tmp_path_factory.mktemp("citable") / "results")
	Path(folder, "SOURCES.md").write_text("# Sources\n", encoding="utf-8")
	return folder


@pytest.fixture(scope="module")
def made(results, tmp_path_factory):
	return citable.build(str(results), str(tmp_path_factory.mktemp("out")))


@pytest.fixture(scope="module")
def files(made):
	with zipfile.ZipFile(made["archive"]) as z:
		assert z.testzip() is None
		return {n.split("/", 1)[1]: z.read(n) for n in z.namelist()}


def test_the_citation_file_of_the_repository():
	"""The Citation File Format 1.2.0 (GitHub shows it as "Cite this repository"): what it requires, and no person's name."""
	assert CITATION["cff-version"] == "1.2.0" and CITATION["type"] == "dataset" and CITATION["message"] and CITATION["title"]
	assert CITATION["authors"] == [{"name": "The dvb-tuning contributors"}]
	assert CITATION["license"] == dataset.LICENCE
	assert not {"version", "date-released", "doi"} & set(CITATION)  # the lists change every day: a snapshot has those


def test_the_version_is_the_month_of_the_results(made, results):
	generated = dataset.load(str(results)).generated
	assert made["version"] == generated[:7].replace("-", ".") and re.fullmatch(r"\d{4}\.\d{2}", made["version"])
	assert Path(made["archive"]).name == "dvb-tuning-data-%s.zip" % made["version"]


def test_a_second_version_in_a_month(results, tmp_path):
	made = citable.build(str(results), str(tmp_path), revision=2)
	assert made["version"].endswith(".2") and made["version"].count(".") == 2
	for wrong in (0, 1, 100):
		with pytest.raises(ValueError):
			citable.build(str(results), str(tmp_path), revision=wrong)


def test_what_is_in_the_archive(files, made):
	assert sorted(files) == sorted(["README.md", "CITATION.cff", "LICENSE", "SOURCES.md", "SHA256SUMS", "data/dvb-tuning.sqlite",
		"data/satellites.csv", "data/cables.csv", "data/terrestrial.csv", "data/atsc.csv"])
	sums = dict(reversed(line.split("  ", 1)) for line in files["SHA256SUMS"].decode().splitlines())
	assert sums == {n: hashlib.sha256(raw).hexdigest() for n, raw in files.items() if n != "SHA256SUMS"}
	with zipfile.ZipFile(made["archive"]) as z:
		assert {n.split("/", 1)[0] for n in z.namelist()} == {"dvb-tuning-data-" + made["version"]}


def test_the_tables_are_the_views_of_the_database(files, tmp_path):
	path = tmp_path / "x.sqlite"
	path.write_bytes(files["data/dvb-tuning.sqlite"])
	db = sqlite3.connect(path)
	for view in citable.TABLES:
		rows = list(csv.reader(io.StringIO(files["data/%s.csv" % view].decode("utf-8"), newline="")))
		cursor = db.execute("SELECT * FROM %s" % view)
		assert rows[0] == [d[0] for d in cursor.description]
		assert rows[1:] == [["" if v is None else str(v) for v in row] for row in cursor], view
	db.close()


def test_the_description_names_every_column_the_counts_and_the_licence(files, made):
	text = files["README.md"].decode("utf-8")
	for view in citable.TABLES:
		header = files["data/%s.csv" % view].decode("utf-8").splitlines()[0].split(",")
		for column in header:
			assert "`%s`" % column in text, (view, column)
	for part in (made["version"], dataset.LICENCE, "SOURCES.md", "CITATION.cff", "docs/sources/takedown.md", "not known"):
		assert part in text, part


def test_the_citation_of_a_snapshot(files, results, tmp_path):
	cff = yaml.safe_load(files["CITATION.cff"].decode("utf-8"))
	assert {k: v for k, v in cff.items() if k in CITATION and k != "message"} == {k: v for k, v in CITATION.items() if k != "message"}
	assert str(cff["version"]) and str(cff["date-released"]) == dataset.load(str(results)).generated[:10] and "doi" not in cff
	made = citable.build(str(results), str(tmp_path), doi="10.5281/zenodo.1234567")
	with zipfile.ZipFile(made["archive"]) as z:
		name = next(n for n in z.namelist() if n.endswith("CITATION.cff"))
		assert yaml.safe_load(z.read(name))["doi"] == "10.5281/zenodo.1234567"
		assert b"https://doi.org/10.5281/zenodo.1234567" in z.read(name.replace("CITATION.cff", "README.md"))
	for wrong in ("zenodo.1", "https://doi.org/10.5281/zenodo.1", "10.5281/x\ny: z"):
		with pytest.raises(ValueError):
			citable.build(str(results), str(tmp_path), doi=wrong)


def test_the_fields_for_the_archive_site(made):
	fields = json.loads(Path(made["fields"]).read_text(encoding="utf-8"))
	assert fields["title"] == CITATION["title"] and fields["creators"] == [{"name": "The dvb-tuning contributors"}]
	assert (fields["upload_type"], fields["license"], fields["version"]) == ("dataset", dataset.LICENCE, made["version"])
	assert fields["description"] and fields["keywords"] == CITATION["keywords"]


def test_no_service_receiver_or_account_name(files):
	everything = b"\n".join(files.values())
	for name in (*SERVICE_NAMES, BOX, ACCOUNT):
		assert name.encode() not in everything, name


def test_the_same_results_give_the_same_archive(results, made, tmp_path):
	again = citable.build(str(results), str(tmp_path))
	assert Path(again["archive"]).read_bytes() == Path(made["archive"]).read_bytes()


def test_results_without_a_list_or_sources_give_nothing(results, tmp_path):
	import shutil
	copy = tmp_path / "copy"
	shutil.copytree(results, copy)
	(copy / "SOURCES.md").unlink()
	with pytest.raises(ValueError, match="SOURCES.md"):
		citable.build(str(copy), str(tmp_path / "out"))
	assert not (tmp_path / "out").exists()
	with pytest.raises(ValueError):
		citable.build(str(tmp_path / "nothing"), str(tmp_path / "out"))


def test_the_command(results, tmp_path):
	def run(*args):
		return subprocess.run([sys.executable, str(ROOT / "scripts" / "results" / "citable.py"), *args], capture_output=True, text=True)
	r = run(str(results), str(tmp_path / "out"), "--doi", "10.5281/zenodo.7")
	assert r.returncode == 0 and ".zip" in r.stdout, r.stderr
	assert len(list((tmp_path / "out").iterdir())) == 2
	r = run(str(tmp_path), str(tmp_path / "out"))
	assert r.returncode == 1 and r.stderr.startswith("error: ")
