"""The data set others can cite (docs/data/citable-data-set.md): a dated snapshot of the published lists as one archive that
stays the same, for a site that keeps it and gives it a DOI. A maintainer makes and uploads it by hand; nothing here publishes.

	build(RESULTS_DIR, OUT_DIR)      dvb-tuning-data-2026.12.zip and dvb-tuning-data-2026.12.json (the fields of the upload form)

In the archive: the SQLite file of the search page (dvbgen/search_data.py), its four views as CSV, a description, the
citation file (CITATION.cff of the repository with the version and the date), the licence, the sources with their terms and
the checksums. The same results give the same bytes.
"""
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
import zipfile

from . import dataset, search_data
from .model import DELIVERY_SYSTEMS

NAME = "dvb-tuning-data"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLES = ("satellites", "cables", "terrestrial", "atsc")  # the views of the database
DOI = re.compile(r"10\.\d{4,9}/[A-Za-z0-9._;()/:-]+")
COLUMNS = {
	"position": "orbital position, as `19.2E`", "degrees_east": "the same as a number, west negative",
	"country": "ISO 3166-1 alpha-2, `XX`: a list of no country", "country_name": "the English name of the country",
	"name": "name of the satellites, the cable provider or the region", "mhz": "frequency in MHz (terrestrial: the centre)",
	"polarization": "`H`, `V`, `L` or `R`", "ksym": "symbol rate in kS/s", "channel": "UHF channel in the 8 MHz raster; in `atsc` the television channel",
	"bandwidth_mhz": "channel width in MHz", "system": "`DVB-S`, `DVB-S2`, `DVB-C`, `DVB-T`, `DVB-T2`, `ATSC`, ...", "modulation": "as `QPSK`, `8PSK`, `QAM256`",
	"fec": "error correction, as `3/4`", "band": "`C`, `Ku` or `Ka`", "is_id": "input stream of a multistream transponder",
	"pls_mode": "physical layer scrambling: mode", "pls_code": "physical layer scrambling: code",
	"t2mi_plp_id": "T2MI: the PLP", "t2mi_pid": "T2MI: the PID", "guard_interval": "as `1/4`", "transmission_mode": "as `8k`",
	"plp_id": "DVB-T2: the PLP", "sources": "who lists the line; scans of receivers only as a number", "source_count": "how many that are",
	"independent": "how many of them do not rest on each other; all scans of receivers are one", "key": "the key of the list, as in the provenance",
	"receivers": "`seen` or `not seen` in a scan of a receiver, only at a position with a scan; not seen is no proof",
	"disputed": "the fields on which the sources disagree", "kept": "1: no source lists it any more, it leaves in a few days",
}


def _citation():
	"""The text of CITATION.cff and the fields the description needs. The file is ours: one field per line."""
	text = dataset.read_file(os.path.join(ROOT, "CITATION.cff")).decode("utf-8")

	def field(name):
		return re.search(r'^%s: "?(.*?)"?$' % re.escape(name), text, re.M).group(1)
	return text, {"title": field("title"), "abstract": field("abstract"), "url": field("repository-code"),
		"author": re.search(r'^  - name: "(.*)"$', text, re.M).group(1),
		"keywords": re.findall(r"^  - (?!name:)(.*)$", text, re.M)}


def _tables(database):
	"""{view: (columns, rows)} of the database."""
	db = sqlite3.connect(database)
	try:
		out = {}
		for view in TABLES:
			cursor = db.execute("SELECT * FROM " + view)
			out[view] = ([d[0] for d in cursor.description], cursor.fetchall())
		return out
	finally:
		db.close()


def _csv(columns, rows):
	out = io.StringIO(newline="")
	w = csv.writer(out, lineterminator="\r\n")  # RFC 4180
	w.writerow(columns)
	w.writerows(rows)
	return out.getvalue()


def _readme(about, version, data, tables, doi):
	cite = f'{about["author"]}: "{about["title"]}", version {version} ({data.generated[:10]}).'
	lines = [f"# {about['title']}", "", f"Version {version}: the published lists of {data.generated}.", "", about["abstract"], "",
		"## Citing it", "", cite + (f" https://doi.org/{doi}" if doi else ""), "", "`CITATION.cff` has the same for a program.", "",
		"## Files", "", "| File | What |", "|---|---|",
		"| `data/dvb-tuning.sqlite` | everything in one SQLite file, also the newest change of each list (table `change`) |"]
	lines += [f"| `data/{view}.csv` | view `{view}` of it, {len(rows)} lines (UTF-8, RFC 4180) |" for view, (_c, rows) in tables.items()]
	lines += ["| `SOURCES.md` | every source with its address, its terms and the attribution it asks for |",
		"| `LICENSE`, `CITATION.cff`, `SHA256SUMS` | the licence, the citation, the checksums |", "", "An empty field is not known: the "
		"receiver finds it out itself. Names of channels and of receivers are not in it.", "", "## Columns", "", "| Column | In | What |", "|---|---|---|"]
	columns = list(dict.fromkeys(c for head, _rows in tables.values() for c in head))
	lines += [f"| `{c}` | {', '.join(v for v in TABLES if c in tables[v][0])} | {COLUMNS[c]} |" for c in columns]
	lines += ["", "## Licence and sources", "", f"The combined lists are under {dataset.LICENCE} (`LICENSE`: version 2, or at your option any later "
		"version). Transponder parameters are facts; the terms of each source, among them sources that ask for attribution or allow no "
		"commercial use of their own lists, are in `SOURCES.md`.", "", f"The current lists, how they are made and how a source asks for removal "
		f"(docs/sources/takedown.md): {about['url']}", "", f"Format {search_data.FORMAT} of the database: the number changes when a column "
		"changes its meaning or goes away.", ""]
	return "\n".join(lines)


def _version(generated, revision):
	m = re.match(r"(\d{4})-(\d{2})-\d{2}", generated)
	if not m:
		raise ValueError("no published lists: the time of the run is not known")
	if revision is None:
		return f"{m.group(1)}.{m.group(2)}"
	if not 2 <= revision <= 99:
		raise ValueError("the revision is 2 for the second version of a month, then 3, ...")
	return f"{m.group(1)}.{m.group(2)}.{revision}"


def build(results, out, revision=None, doi=None):
	"""Write the archive and the fields of the upload form in out. revision: 2, 3, ... for another version in the same month.
	doi: the one the archive site reserved. -> {"version", "archive", "fields", "lines"}; ValueError without complete results."""
	if doi is not None and not DOI.fullmatch(doi):
		raise ValueError("a DOI is given as 10.5281/zenodo.1234567, without https://doi.org/")
	data = dataset.load(results)
	version = _version(data.generated, revision)
	missing = [d for d in DELIVERY_SYSTEMS if not data.places[d]]
	if missing:
		raise ValueError("no lines in the list of " + ", ".join(missing))
	sources = os.path.join(results, "SOURCES.md")
	if not os.path.isfile(sources):
		raise ValueError("no SOURCES.md in the results: the sources and their terms belong in the data set")
	text, about = _citation()
	with tempfile.TemporaryDirectory() as tmp:
		database = os.path.join(tmp, search_data.DATABASE)
		lines = search_data.write_database(data, database)["lines"]
		tables = _tables(database)
		files = {"data/" + search_data.DATABASE: dataset.read_file(database)}
	files.update({f"data/{view}.csv": _csv(*tables[view]) for view in TABLES})
	files["README.md"] = _readme(about, version, data, tables, doi)
	files["CITATION.cff"] = text + f'version: "{version}"\ndate-released: {data.generated[:10]}\n' + (f"doi: {doi}\n" if doi else "")
	files["LICENSE"] = dataset.read_file(os.path.join(ROOT, "LICENSE"))
	files["SOURCES.md"] = dataset.read_file(sources)
	files = {n: v.encode("utf-8") if isinstance(v, str) else v for n, v in files.items()}
	files["SHA256SUMS"] = "".join(f"{hashlib.sha256(files[n]).hexdigest()}  {n}\n" for n in sorted(files)).encode()
	name = f"{NAME}-{version}"
	day = tuple(int(x) for x in data.generated[:10].split("-"))
	packed = io.BytesIO()
	with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as z:
		for n in sorted(files):
			info = zipfile.ZipInfo(f"{name}/{n}", day + (0, 0, 0))
			info.compress_type, info.external_attr, info.create_system = zipfile.ZIP_DEFLATED, 0o644 << 16, 3
			z.writestr(info, files[n])
	fields = {"title": about["title"], "upload_type": "dataset", "version": version, "publication_date": data.generated[:10],
		"creators": [{"name": about["author"]}], "description": about["abstract"], "keywords": about["keywords"], "access_right": "open",
		"license": dataset.LICENCE, "related_identifiers": [{"identifier": about["url"], "relation": "isDerivedFrom"}]}
	archive, form = os.path.join(out, name + ".zip"), os.path.join(out, name + ".json")
	dataset.write_file(archive, packed.getvalue())
	dataset.write_file(form, json.dumps(fields, indent=1, ensure_ascii=False) + "\n")
	return {"version": version, "archive": archive, "fields": form, "lines": lines}
