"""The searchable data set and its page (dvbgen/search_data.py, dvbgen/search/) and the pages per source (dvbgen/site_data.py).

The browser test needs Playwright with Chromium and the files of sql.js (SQLJS_DIR, scripts/results/search_data.py
library FOLDER); without them it is skipped. The site workflow runs it."""
import functools
import http.server
import io
import json
import os
import re
import shutil
import sqlite3
import tarfile
import threading
from pathlib import Path

import pytest
from test_site import ACCOUNT, BOX, SERVICE_NAMES, make_results

from dvbgen import dataset, deliveries, search_data, site, site_data, source_quality


@pytest.fixture(scope="module")
def results(tmp_path_factory):
	return make_results(tmp_path_factory.mktemp("search") / "results")


@pytest.fixture(scope="module")
def database(results, tmp_path_factory):
	path = tmp_path_factory.mktemp("database") / "x.sqlite"
	made = search_data.write_database(dataset.load(str(results)), str(path))
	assert made == {"lines": 11, "bytes": path.stat().st_size}
	return path


def ask(database, name, **values):
	query = next(q for q in search_data.queries() if q["id"] == name)
	db = sqlite3.connect(database)
	try:
		return db.execute(query["sql"], {p["name"]: values.get(p["name"], p["value"]) for p in query["params"]}).fetchall()
	finally:
		db.close()


def test_the_ready_made_queries_return_the_expected_rows(database):
	astra = ask(database, "satellite-position", position="19.2e", modulation="8PSK", fec="3/4")
	assert [(r[1], r[2]) for r in astra] == [(10773.0, "H"), (10788.0, "V")]
	assert len(ask(database, "satellite-position", modulation="", fec="")) == 3
	assert [(r[0], r[1]) for r in ask(database, "terrestrial-channel", channel="22")] == [("GB", "Crystal Palace")]
	assert ask(database, "terrestrial-channel", channel="22", country="de") == []
	assert ask(database, "cable-country", country="de")[0][1:4] == (2, 346.0, 354.0)
	assert [r[2] for r in ask(database, "disputed", field="")] == [10744.0]
	assert ask(database, "multistream") == []
	assert [(r[0], r[1], r[3]) for r in ask(database, "atsc-channel", channel="2")] == [("US", "United States: all channels, scan list", 57.0)]
	assert ask(database, "atsc-channel", channel="2", country="mx") == [] and ask(database, "atsc-channel", channel="3") == []
	assert [r[4] for r in ask(database, "changes")] == ["New: 10788 V (DVB-S2, 22000)", "New: 354 MHz 6900 kS/s"]


def test_the_same_data_give_the_same_bytes(results, database, tmp_path):
	search_data.write_database(dataset.load(str(results)), str(tmp_path / "y"))
	assert (tmp_path / "y").read_bytes() == database.read_bytes()


def test_no_receiver_and_no_service_name_in_the_database(database):
	raw = database.read_bytes()
	for name in (ACCOUNT, BOX, *SERVICE_NAMES):
		assert name.encode() not in raw


def package(files):
	out = io.BytesIO()
	with tarfile.open(fileobj=out, mode="w:gz") as tar:
		for name, raw in files.items():
			info = tarfile.TarInfo(name)
			info.size = len(raw)
			tar.addfile(info, io.BytesIO(raw))
	return out.getvalue()


def test_the_library_is_only_taken_with_the_pinned_checksum(tmp_path, monkeypatch):
	import base64
	import hashlib
	raw = package({n: n.encode() for n in search_data.LIBRARY_FILES} | {"package/other.js": b"x"})
	with pytest.raises(ValueError, match="checksum"):
		search_data.fetch_library(str(tmp_path / "lib"), get=lambda url, limit: raw)
	assert not (tmp_path / "lib").exists()
	monkeypatch.setitem(search_data.LIBRARY, "sha512", base64.b64encode(hashlib.sha512(raw).digest()).decode())
	monkeypatch.setattr(search_data, "LIBRARY_SHA256", {t: hashlib.sha256(n.encode()).hexdigest() for n, t in search_data.LIBRARY_FILES.items()},
		raising=False)
	assert search_data.fetch_library(str(tmp_path / "lib"), get=lambda url, limit: raw) is True
	assert sorted(p.name for p in (tmp_path / "lib").iterdir()) == sorted(search_data.LIBRARY_FILES.values())
	# there already: nothing is downloaded
	assert search_data.fetch_library(str(tmp_path / "lib"), get=None) is False
	# there, but not the pinned files (a damaged or changed cache): downloaded again, and never published
	changed = tmp_path / "lib" / "sql-wasm.js"
	changed.write_bytes(b"other")
	with pytest.raises(ValueError, match="sql-wasm.js"):
		search_data.write_page(str(tmp_path / "site"), str(tmp_path / "lib"))
	assert not (tmp_path / "site" / "search" / "sqljs").exists()

	def offline(url, limit):
		raise OSError("offline")
	with pytest.raises(OSError):
		search_data.fetch_library(str(tmp_path / "lib"), get=offline)
	assert not changed.exists()  # the workflow then builds the page without the library
	assert search_data.fetch_library(str(tmp_path / "lib"), get=lambda url, limit: raw) is True
	assert changed.read_bytes() == b"package/dist/sql-wasm.js"


def test_every_file_of_the_library_is_pinned():
	assert set(search_data.LIBRARY_SHA256) == set(search_data.LIBRARY_FILES.values())
	assert all(len(v) == 64 for v in search_data.LIBRARY_SHA256.values())


def test_the_page_loads_nothing_from_another_site(tmp_path):
	search_data.write_page(str(tmp_path))
	page = (tmp_path / "search" / "index.html").read_text()
	links = re.findall(r'<nav>.*</nav>', site.page("x", "../", ""))
	assert links and links[0] in page and "{{" not in page  # the links of every other page
	assert "<code>atsc</code>" in page and all(f"<code>{kind.folder}</code>" in page for kind in deliveries.DELIVERIES)
	assert "default-src 'none'" in page and "unsafe-inline" not in page and "<script>" not in page
	for name in ("search.js", "worker.js"):
		assert "http" not in (tmp_path / "search" / name).read_text().replace('"HTTP ', ""), name
	with pytest.raises(ValueError, match="sql.js"):
		search_data.write_page(str(tmp_path), str(tmp_path / "nothing"))


def test_a_page_per_source_with_its_numbers_over_time(results, tmp_path):
	folder = make_results(tmp_path / "results")
	sources = folder / "sources" / "satellites"
	sources.mkdir(parents=True)
	(sources / "lyngsat.xml").write_text((folder / "formats" / "enigma2" / "satellites.xml").read_text())
	source_quality.write(str(folder), None, "2026-12-14")
	source_quality.write(str(folder), str(folder), "2026-12-22")
	made = site_data.add(str(folder), str(tmp_path / "out"))
	index = (tmp_path / "out" / "sources" / "index.html").read_text()
	assert '<a href="satellites-lyngsat.html">lyngsat</a>' in index and "terrestrial-gb-ofcom.html" in index
	page = (tmp_path / "out" / "sources" / "satellites-lyngsat.html").read_text()
	assert "2026-W51" in page and "2026-W52" in page and "<svg" in page and "measured since 2026-12-14" in page
	assert made["pages"] == len(list((tmp_path / "out" / "sources").iterdir())) + 1
	assert (tmp_path / "out" / "search" / "dvb-tuning.sqlite").is_file() and (tmp_path / "out" / "json-draft" / "index.json").is_file()


def test_without_a_report_the_page_says_so(results, tmp_path):
	site_data.add(str(results), str(tmp_path))
	assert "No quality report yet" in (tmp_path / "sources" / "index.html").read_text()


def test_the_page_answers_in_a_browser(results, tmp_path):
	playwright = pytest.importorskip("playwright.sync_api")
	library = os.environ.get("SQLJS_DIR")
	if not library:
		pytest.skip("SQLJS_DIR: no files of sql.js")
	site_data.add(str(results), str(tmp_path), library)

	class Quiet(http.server.SimpleHTTPRequestHandler):
		def log_message(self, *args):
			"""No line per request in the test output."""

	server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(tmp_path)))
	threading.Thread(target=server.serve_forever, daemon=True).start()
	try:
		with playwright.sync_playwright() as p:
			browser = p.chromium.launch()
			page = browser.new_page()
			errors = []
			page.on("pageerror", lambda e: errors.append(str(e)))
			page.goto(f"http://127.0.0.1:{server.server_port}/search/index.html")
			page.wait_for_selector("#form:not([hidden])")
			page.select_option("#query", "satellite-position")
			page.fill("#param-fec", "3/4")
			page.fill("#param-modulation", "8PSK")
			page.click("button[type=submit]")
			page.wait_for_selector("#result tbody tr")
			assert page.locator("#result tbody tr").count() == 2
			assert page.inner_text("#status") == "2 rows."
			page.select_option("#query", "terrestrial-channel")
			page.fill("#param-channel", "22")
			page.click("button[type=submit]")
			status = page.locator("#status")  # expect(), not wait_for_function: the content policy of the page forbids eval
			playwright.expect(status).to_have_text("1 row.")
			assert "Crystal Palace" in page.inner_text("#result")
			page.click("summary")
			page.fill("#sql", "SELECT nothing")
			page.click("button[type=submit]")
			playwright.expect(status).to_contain_text("The query failed")
			page.fill("#sql", "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT count(*) FROM n")
			page.click("button[type=submit]")
			page.click("#stop")
			playwright.expect(status).to_contain_text("Data of")
			page.fill("#sql", "SELECT name FROM satellites ORDER BY mhz DESC")
			page.click("button[type=submit]")
			playwright.expect(status).to_have_text("5 rows.")
			# a name with markup in it stays text
			assert page.locator("#result b").count() == 0 and "<b>1KR</b>" in page.inner_text("#result")
			# a link with a search in it gives the answer at once, and a search is in the address
			page.goto(f"http://127.0.0.1:{server.server_port}/search/index.html?new#line?place=19.2E&mhz=10788")
			playwright.expect(status).to_have_text("2 rows.")
			page.fill("#param-mhz", "")
			page.fill("#param-place", "Berlin")
			page.click("button[type=submit]")
			playwright.expect(status).to_have_text("1 row.")
			assert page.url.endswith("#line?place=Berlin&mhz=")
			assert errors == []
			browser.close()
	finally:
		server.shutdown()


def test_the_queries_file_is_complete():
	for q in search_data.queries():
		assert {"id", "title", "params", "sql"} == set(q)
		for p in q["params"]:
			assert f"${p['name']}" in q["sql"]
	sql = " ".join(q["sql"] for q in search_data.queries())
	assert not [view for view in deliveries.FOLDERS if f"FROM {view}" not in sql]  # a ready-made search for every list
	assert len({q["id"] for q in search_data.queries()}) == len(search_data.queries())
	assert json.dumps(search_data.queries())


def test_find_a_line_says_whether_it_is_there_and_why(results, tmp_path):
	"""The lines in the list, those that a source has and the list has not, and the changes; by position, key, name and town."""
	folder = tmp_path / "results"
	shutil.copytree(results, folder)
	(folder / "metadata" / "not-listed.json").write_text(json.dumps({"format": 1, "about": "x", "lines": [
		{"kind": "satellites", "code": "19.2e", "name": "19.2E Ku (192)", "line": "10774 V 22000 DVB-S QPSK 5/6", "why": "too few sources: weight 1, needed 2",
			"sources": "kingofsat: 1"}]}))
	data = dataset.load(str(folder))
	berlin = next(p for p in data.places["terrestrial"] if p.name == "Berlin")
	berlin.sites = {"DE-alexanderplatz": "Alexanderplatz"}
	path = str(tmp_path / "x.sqlite")
	search_data.write_database(data, path)

	def find(place, mhz=""):
		return [(r[0], r[2]) for r in search_data.ask(path, "line", place=place, mhz=mhz)[1]]
	assert find("19,2e", "10773") == [("in the list", "10773 H 22000 DVB-S2 8PSK 3/4"), ("not in the list", "10774 V 22000 DVB-S QPSK 5/6")]
	assert ("change of 2026-12-18", "New: 10788 V (DVB-S2, 22000)") in find("19.2E", "10788")
	assert find("Alexanderplatz") == find("DE-berlin") == find("berl") and len(find("berl")) == 1
	assert [f for f, _ in find("NL")] == ["in the list"] and find("nowhere") == [] == find("19.2E", "3000")
	columns, rows = search_data.ask(path, "line", place="19.2E", mhz="10774")
	assert dict(zip(columns, rows[-1]))["note"] == "too few sources: weight 1, needed 2"
	note = {r[2].split(" ")[0]: r[5] for r in search_data.ask(path, "line", place="19.2E", mhz="")[1] if r[0] == "in the list"}
	assert note["10773"] == "not in a receiver scan of this position" and note["10788"] is None


def test_the_changes_of_the_history_are_in_the_table_once(results, tmp_path):
	from test_site import make_history

	from dvbgen import history
	repo = tmp_path / "history"
	make_history(repo)
	path = str(tmp_path / "x.sqlite")
	search_data.write_database(dataset.load(str(results)), path, history.collect(str(repo), "HEAD"))
	db = sqlite3.connect(path)
	rows = db.execute("SELECT changed_at, delivery, place, mhz, line FROM change").fetchall()
	db.close()
	assert len(rows) == len(set(rows)) and [r[0] for r in rows] == sorted((r[0] for r in rows), reverse=True)
	assert ("2026-12-18 04:18 UTC", "cable", "DE", 354.0, "New: 354 MHz 6900 kS/s") in rows
	assert {r[2] for r in rows if r[0].startswith("2026-12-16")} == {"13.0E", "19.2E"}


def test_how_many_sources_are_independent():
	assert dataset.independent(["kingofsat", "lyngsat", "receiver-si", "sat-si", "receiver scans (3)"]) == 4
	compare = (Path(__file__).resolve().parents[2] / "scripts" / "results" / "compare.sh").read_text()
	for text in re.findall(r"--joint (\S+)=(\S+)", compare):
		assert {m: text[0] for m in text[1].split(",")}.items() <= dataset.JOINT.items()


def test_the_command_gives_the_same_answer(results, capsys):
	from dvbgen.__main__ import main
	assert main(["explain", "--results", str(results), "19.2E", "10744", "h"]) == 0
	out = capsys.readouterr().out
	assert out.startswith("in the list: ") and "10744 H" in out and "sources: kingofsat" in out and ACCOUNT not in out
	assert main(["explain", "--results", str(results), "19.2E", "10744", "V"]) == 1 and "Nothing found" in capsys.readouterr().out
	with pytest.raises(SystemExit):
		main(["explain", "--results", str(results), "19.2E", "high"])
