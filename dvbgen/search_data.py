"""The searchable data set (docs/data/data-set.md): every published line in one SQLite file, and the page of the website that
searches it in the browser of the visitor, without a server.

	write_database(dataset.load(RESULTS_DIR), "dvb-tuning.sqlite", history.collect(GIT_DIR, REF))
	write_page(FOLDER, sqljs)      search/: index.html, search.js, worker.js, queries.json and the library in sqljs/

Made with the sqlite3 module of the standard library. The same data give the same bytes (with the same version of
SQLite): there is no time of writing in it, only the time of the run in "info".

The page reads the file with sql.js, SQLite compiled to WebAssembly (MIT). LIBRARY pins one version by the checksum of
its npm package, LIBRARY_SHA256 the three files the page needs out of it; fetch_library() and write_page() check them every
time, also when they come from a cache. Nothing is loaded from another site:
the content policy of the page allows only the website itself. The queries of queries.json are the ready-made ones of
the page; tests/results/test_search_data.py runs each of them.
"""
import base64
import hashlib
import io
import json
import os
import re
import sqlite3
import tarfile

from . import changes, dataset, deliveries, download, history
from .checks import degrees
from .model import DELIVERY_SYSTEMS, SATELLITE, band, without_band_step

FORMAT = 2
DATABASE = "dvb-tuning.sqlite"
FOLDER = "search"
# file of dvbgen/search/ -> its name on the website (no .html in the repository: tests/workflows/test_no_raw_sources.py)
PAGE_FILES = {"page.template": "index.html", "search.js": "search.js", "worker.js": "worker.js", "queries.json": "queries.json"}
_HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY = {"name": "sql.js", "version": "1.17.0", "url": "https://registry.npmjs.org/sql.js/-/sql.js-1.17.0.tgz",
	"sha512": "HNdo5+2eSTEm7iLcfXUd2mjZX3Oe+5mJ0uDgIpirS7gSLHhZIw9kWDWxNcDVeFGEIBxJlkgo525g0CZJoH8GgA=="}
LIBRARY_LIMIT = 20 * 1024 * 1024
LIBRARY_FILES = {"package/dist/sql-wasm.js": "sql-wasm.js", "package/dist/sql-wasm.wasm": "sql-wasm.wasm",
	"package/LICENSE": "LICENSE"}
LIBRARY_SHA256 = {"sql-wasm.js": "d6a9cc234ef1104c49d5c3756bc5c85e312213e9d072fdcdb4523089a51d0fcd",
	"sql-wasm.wasm": "6918fd54c1192011b85af0365a819411285bb5579b9ae6a7308778a1750a2765",
	"LICENSE": "60a3f6e4d7b29b4321359e683b36cf198d24f58e24582070f56e6fa89d5ee2be"}
LIBRARY_FILE_LIMIT = 2 * 1024 * 1024

SCHEMA = """
CREATE TABLE info (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE source_set (id INTEGER PRIMARY KEY, sources TEXT NOT NULL, number INTEGER NOT NULL,
	independent INTEGER NOT NULL);
CREATE TABLE satellite (id INTEGER PRIMARY KEY, position TEXT NOT NULL, degrees_east REAL NOT NULL, name TEXT NOT NULL,
	enigma2_position INTEGER NOT NULL);
CREATE TABLE network (id INTEGER PRIMARY KEY, delivery TEXT NOT NULL, key TEXT NOT NULL, country TEXT NOT NULL,
	country_name TEXT NOT NULL, name TEXT NOT NULL);
CREATE TABLE satellite_line (id INTEGER PRIMARY KEY, satellite INTEGER NOT NULL REFERENCES satellite, frequency INTEGER NOT NULL,
	polarization TEXT NOT NULL, symbol_rate INTEGER NOT NULL, system TEXT, modulation TEXT, fec TEXT, band TEXT NOT NULL,
	is_id INTEGER, pls_mode INTEGER, pls_code INTEGER, t2mi_plp_id INTEGER, t2mi_pid INTEGER, source_set INTEGER NOT NULL,
	disputed TEXT, kept INTEGER NOT NULL, line TEXT NOT NULL, votes TEXT, receivers TEXT);
CREATE TABLE cable_line (id INTEGER PRIMARY KEY, network INTEGER NOT NULL REFERENCES network, frequency INTEGER NOT NULL,
	symbol_rate INTEGER NOT NULL, system TEXT, modulation TEXT, fec TEXT, source_set INTEGER NOT NULL, disputed TEXT,
	kept INTEGER NOT NULL, line TEXT NOT NULL, votes TEXT);
CREATE TABLE terrestrial_line (id INTEGER PRIMARY KEY, network INTEGER NOT NULL REFERENCES network, frequency INTEGER NOT NULL,
	channel INTEGER, bandwidth INTEGER, system TEXT, modulation TEXT, fec TEXT, guard_interval TEXT, transmission_mode TEXT,
	plp_id INTEGER, source_set INTEGER NOT NULL, disputed TEXT, kept INTEGER NOT NULL, line TEXT NOT NULL, votes TEXT);
CREATE TABLE atsc_line (id INTEGER PRIMARY KEY, network INTEGER NOT NULL REFERENCES network, frequency INTEGER NOT NULL,
	channel INTEGER, system TEXT, modulation TEXT, source_set INTEGER NOT NULL, disputed TEXT, kept INTEGER NOT NULL,
	line TEXT NOT NULL, votes TEXT);
CREATE TABLE site (network INTEGER NOT NULL REFERENCES network, key TEXT NOT NULL, name TEXT NOT NULL);
CREATE TABLE not_listed (id INTEGER PRIMARY KEY, delivery TEXT NOT NULL, place TEXT NOT NULL, name TEXT NOT NULL, mhz REAL,
	line TEXT NOT NULL, why TEXT NOT NULL, sources TEXT NOT NULL);
CREATE TABLE change (id INTEGER PRIMARY KEY, delivery TEXT NOT NULL, changed_at TEXT NOT NULL, place TEXT NOT NULL, name TEXT NOT NULL,
	status TEXT NOT NULL, mhz REAL, line TEXT NOT NULL);
CREATE VIEW satellites AS SELECT s.position, s.degrees_east, s.name, l.frequency / 1000000.0 AS mhz, l.polarization,
	l.symbol_rate / 1000 AS ksym, l.system, l.modulation, l.fec, l.band, l.is_id, l.pls_mode, l.pls_code, l.t2mi_plp_id,
	l.t2mi_pid, o.sources, o.number AS source_count, o.independent, l.disputed, l.kept, l.receivers
	FROM satellite_line l JOIN satellite s ON s.id = l.satellite JOIN source_set o ON o.id = l.source_set;
CREATE VIEW cables AS SELECT n.country, n.country_name, n.name, n.key, l.frequency / 1000000.0 AS mhz, l.symbol_rate / 1000 AS ksym,
	l.system, l.modulation, l.fec, o.sources, o.number AS source_count, o.independent, l.disputed, l.kept
	FROM cable_line l JOIN network n ON n.id = l.network JOIN source_set o ON o.id = l.source_set;
CREATE VIEW terrestrial AS SELECT n.country, n.country_name, n.name, n.key, l.frequency / 1000000.0 AS mhz, l.channel,
	l.bandwidth / 1000000.0 AS bandwidth_mhz, l.system, l.modulation, l.fec, l.guard_interval, l.transmission_mode, l.plp_id,
	o.sources, o.number AS source_count, o.independent, l.disputed, l.kept
	FROM terrestrial_line l JOIN network n ON n.id = l.network JOIN source_set o ON o.id = l.source_set;
CREATE VIEW atsc AS SELECT n.country, n.country_name, n.name, n.key, l.frequency / 1000000.0 AS mhz, l.channel, l.system,
	l.modulation, o.sources, o.number AS source_count, o.independent, l.disputed, l.kept
	FROM atsc_line l JOIN network n ON n.id = l.network JOIN source_set o ON o.id = l.source_set;
CREATE VIEW lines AS
	SELECT 'satellite' AS delivery, s.position AS place, s.name, CAST(s.enigma2_position AS TEXT) AS key, NULL AS network, l.frequency / 1000000.0 AS mhz,
		l.line, o.sources, o.independent, l.votes, l.kept, l.receivers
		FROM satellite_line l JOIN satellite s ON s.id = l.satellite JOIN source_set o ON o.id = l.source_set
	UNION ALL SELECT n.delivery, n.country, n.name, n.key, n.id, l.frequency / 1000000.0, l.line, o.sources, o.independent, l.votes, l.kept, NULL
		FROM cable_line l JOIN network n ON n.id = l.network JOIN source_set o ON o.id = l.source_set
	UNION ALL SELECT n.delivery, n.country, n.name, n.key, n.id, l.frequency / 1000000.0, l.line, o.sources, o.independent, l.votes, l.kept, NULL
		FROM terrestrial_line l JOIN network n ON n.id = l.network JOIN source_set o ON o.id = l.source_set
	UNION ALL SELECT n.delivery, n.country, n.name, n.key, n.id, l.frequency / 1000000.0, l.line, o.sources, o.independent, l.votes, l.kept, NULL
		FROM atsc_line l JOIN network n ON n.id = l.network JOIN source_set o ON o.id = l.source_set;
"""
LINE_COLUMNS = {
	"satellite": ("frequency", "polarization", "symbol_rate", "system", "modulation", "fec", "band", "is_id", "pls_mode",
		"pls_code", "t2mi_plp_id", "t2mi_pid"),
	"cable": ("frequency", "symbol_rate", "system", "modulation", "fec"),
	"terrestrial": ("frequency", "channel", "bandwidth", "system", "modulation", "fec", "guard_interval",
		"transmission_mode", "plp_id"),
	"atsc": ("frequency", "channel", "system", "modulation")}


MAX_CHANGES = 5000  # lines of the change table per kind of list: the history grows with every run, the file must stay small enough for a browser
_MHZ = re.compile(r"(?:^|[ :])(\d+(?:\.\d+)?)(?: MHz| [HVLR]\b)")


def mhz_of(line):
	"""The frequency a line of a report or a change is about, None without one: "New: 10788 V (DVB-S2, 22000)" -> 10788.0."""
	found = _MHZ.search(line)
	return float(found.group(1)) if found else None


def _place(delivery, entry, mhz):
	"""The orbital position ("0.8W") or the country code of an entry of a changes file."""
	if delivery != SATELLITE:
		return str(entry.get("key") or "").split("-", 1)[0]
	band_name = band(int(mhz * 1000)) if mhz else entry.get("band") or "Ku"
	return degrees(without_band_step(entry["position"], band_name))


def _changes(data, runs=()):
	"""The rows of the change table, the newest first: every run of the history (history.collect()) and the newest change of the lists."""
	found = {d: {} for d in DELIVERY_SYSTEMS}  # delivery -> {time: entries}: a change that is in both is there once
	for r in runs:
		if r.changes:
			stored = r.sat_changes_json
			found[SATELLITE][stored["generated"] if stored else r.time.strftime("%Y-%m-%d %H:%M UTC")] = \
				stored["satellites"] if stored else [{**e, "lines": changes.lines(e)} for e in r.changes]
	for delivery, items in history.network_runs(runs).items():
		found[delivery].update((item["generated"], item.get("networks") or []) for item in items)
	for delivery in DELIVERY_SYSTEMS:
		newest = data.changes.get(delivery) or {}
		found[delivery][str(newest.get("generated") or "")] = newest.get("satellites" if delivery == SATELLITE else "networks") or []
	out = []
	for delivery, times in found.items():
		rows = []
		for when, entries in times.items():
			for e in entries:
				e = {**e, "now_in": [(i, data.regions.get(i, i)) for i in e.get("now_in") or ()]}
				for line in changes.lines_with_reasons(e, e.get("lines") or [""]):
					rows.append((delivery, when, _place(delivery, e, mhz_of(line)), str(e.get("name") or ""), str(e.get("status") or ""), mhz_of(line), str(line)))
		out += sorted(rows, key=lambda r: r[1], reverse=True)[:MAX_CHANGES]
	return sorted(out, key=lambda r: r[1], reverse=True)


_FIELDS = {"fec_inner": "FEC", "centre_frequency": "frequency", "frequency_hz": "frequency"}


def votes_text(line):
	"""What the sources say of the values they disagree on: "FEC 3/4 (weight 3: lyngsat), 2/3 (weight 1: kingofsat)"; None without."""
	return "; ".join(f"{_FIELDS.get(field, field.replace('_', ' '))} " + ", ".join(f"{v['value']} (weight {v['weight']:g}: {', '.join(v['sources'])})" for v in found)
		for field, found in line.votes.items() if found) or None


def write_database(data, path, runs=()):
	"""Write the SQLite file (replaced). runs: history.collect(), for the changes of before the last one. -> {"lines", "bytes"}."""
	if os.path.exists(path):
		os.remove(path)  # NOSONAR - path from the caller (command line or workflow), not from external data
	db = sqlite3.connect(path)  # NOSONAR - a file name from the caller, no connection string or URI
	try:
		db.execute("PRAGMA page_size = 4096")
		db.executescript(SCHEMA)
		db.executemany("INSERT INTO info VALUES (?, ?)", [("format", str(FORMAT)), ("generated", data.generated),
			("licence", dataset.LICENCE)])
		sets, lines, network = {}, 0, 0
		for delivery in DELIVERY_SYSTEMS:
			columns = LINE_COLUMNS[delivery]
			insert = f"INSERT INTO {delivery}_line VALUES ({', '.join('?' * (len(columns) + (8 if delivery == SATELLITE else 7)))})"
			rows = []
			for number, p in enumerate(data.places[delivery], 1):
				if delivery == SATELLITE:
					db.execute("INSERT INTO satellite VALUES (?, ?, ?, ?, ?)", (number, p.group.upper(), p.degrees_east, p.name, p.key))
				else:
					network += 1
					number = network
					db.execute("INSERT INTO network VALUES (?, ?, ?, ?, ?, ?)", (number, delivery, p.key, p.country,
						dataset.country_name(p.country), p.name))
					db.executemany("INSERT INTO site VALUES (?, ?, ?)", [(number, key, name) for key, name in sorted(p.sites.items())])
				scanned = delivery == SATELLITE and any(map(_seen, p.lines))
				for line in p.lines:
					of = sets.setdefault(tuple(line.sources), len(sets) + 1)
					rows.append((None, number, *(line.values[c] for c in columns), of, ", ".join(line.disputed) or None,
						int(bool(line.kept_days)), line.text, votes_text(line), *((("seen" if _seen(line) else "not seen") if scanned else None,)
							if delivery == SATELLITE else ())))
			db.executemany(insert, rows)
			lines += len(rows)
		db.executemany("INSERT INTO source_set VALUES (?, ?, ?, ?)", [(n, ", ".join(s), len(s), dataset.independent(s)) for s, n in sets.items()])
		db.executemany("INSERT INTO not_listed VALUES (NULL, ?, ?, ?, ?, ?, ?, ?)", [(deliveries.by_folder(e["kind"]).key, e["code"].upper(), e["name"],
			mhz_of(e["line"]), e["line"], e["why"], e["sources"]) for e in data.not_listed])
		db.executemany("INSERT INTO change VALUES (NULL, ?, ?, ?, ?, ?, ?, ?)", _changes(data, runs))
		db.commit()
		db.execute("VACUUM")
	finally:
		db.close()
	return {"lines": lines, "bytes": os.path.getsize(path)}


def _seen(line):
	"""Whether a receiver scan has a line."""
	return any(s.startswith("receiver scans") for s in line.sources)


def ask(path, name, **values):
	"""The answer of a ready-made query from the file at path. -> ([column], [row])."""
	query = next(q for q in queries() if q["id"] == name)
	db = sqlite3.connect(path)  # NOSONAR - a file name from the caller, no connection string or URI
	try:
		found = db.execute(query["sql"], {p["name"]: values.get(p["name"], p["value"]) for p in query["params"]})
		return [c[0] for c in found.description], found.fetchall()
	finally:
		db.close()


def queries():
	with open(os.path.join(_HERE, FOLDER, "queries.json"), encoding="utf-8") as f:
		return json.load(f)


# --- the library of the page ---

def library_files(package):
	"""The files the page needs from the npm package (bytes), after its checksum. -> {name: bytes}; ValueError."""
	if base64.b64encode(hashlib.sha512(package).digest()).decode() != LIBRARY["sha512"]:
		raise ValueError(f"{LIBRARY['name']} {LIBRARY['version']}: another checksum than the pinned one")
	out = {}
	with tarfile.open(fileobj=io.BytesIO(package), mode="r:gz") as tar:
		for name, target in LIBRARY_FILES.items():
			member = tar.getmember(name)
			if not member.isfile() or member.size > LIBRARY_FILE_LIMIT:
				raise ValueError(f"{name}: not a file below {LIBRARY_FILE_LIMIT} bytes")
			out[target] = tar.extractfile(member).read()
	return out


def library_problems(folder):
	"""The files of the library that are not in folder or are not the pinned ones."""
	def pinned(name):
		path = os.path.join(folder, name)
		return os.path.isfile(path) and hashlib.sha256(dataset.read_file(path)).hexdigest() == LIBRARY_SHA256[name]
	return [n for n in LIBRARY_FILES.values() if not pinned(n)]


def fetch_library(folder, get=download.get):
	"""Download the pinned library into folder, unless it is there already. Files that are not the pinned ones are removed
	first. -> True when it was downloaded."""
	wrong = library_problems(folder)
	if not wrong:
		return False
	for name in wrong:
		if os.path.exists(os.path.join(folder, name)):
			os.remove(os.path.join(folder, name))  # NOSONAR - name of the pinned library (LIBRARY_FILES), folder from the caller
	files = library_files(get(LIBRARY["url"], LIBRARY_LIMIT))
	for name, raw in files.items():
		dataset.write_file(os.path.join(folder, name), raw)
	return True


def write_page(out, library=None):
	"""Write the search page in out/search/ and, when given, the library next to it. The page says so itself when the
	library or the database is not there."""
	from .site import nav
	target = os.path.join(out, FOLDER)
	fill = {b"{{nav}}": nav("../"), b"{{views}}": ", ".join(f"<code>{view}</code>" for view in deliveries.FOLDERS)}
	for name, published in PAGE_FILES.items():
		data = dataset.read_file(os.path.join(_HERE, FOLDER, name))
		for mark, text in fill.items() if name == "page.template" else ():
			data = data.replace(mark, text.encode("utf-8"))
		dataset.write_file(os.path.join(target, published), data)
	if library:
		wrong = library_problems(library)
		if wrong:
			raise ValueError(f"{library}: not the pinned files of {LIBRARY['name']} {LIBRARY['version']} ({', '.join(wrong)})")
		for name in LIBRARY_FILES.values():
			dataset.write_file(os.path.join(target, "sqljs", name), dataset.read_file(os.path.join(library, name)))
