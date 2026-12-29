"""The website, the change feeds and the history series (dvbgen/site.py, dvbgen/history.py, dvbgen/atom.py).

Built offline from a fixture of the results branch and a throw-away git repository standing in for the history branch:
every internal link resolves, the feeds are Atom (RFC 4287) with stable ids and the dates of the runs, no service name
and no receiver account or box appears anywhere, names are escaped, reception only for cells of 3 accounts or more."""
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dvbgen import history, layout, search_data, site  # noqa: E402

ATOM = "{http://www.w3.org/2005/Atom}"
SERVICE_NAMES = ("Secret Channel One", "Hidden Radio Two", "Quiet Kanal HD")
ACCOUNT, BOX = "anna-scans", "vusolo4kbox"
SAT_NAME = "19.2E Astra <b>1KR</b> & Co"
PROVIDER = "Kabel <i>&</i> Netz"

HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n<!--\n\tFile created on Friday, 18th of December 2026 04:18:23 [UTC]\n-->\n'


def _tp(freq, pol, sr, system=0, modulation=1, fec=3):
	return (f'\t\t<transponder frequency="{freq}" symbol_rate="{sr}" polarization="{pol}" fec_inner="{fec}" '
		f'system="{system}" modulation="{modulation}" />')


def satellites_xml(extra=False, removed=False):
	astra = [_tp(10744000, 0, 22000000), _tp(10773000, 0, 22000000, 1, 2)]
	if extra:
		astra.append(_tp(10788000, 1, 22000000, 1, 2))
	hotbird = [_tp(10719000, 1, 27500000)] + ([] if removed else [_tp(10758000, 1, 29900000, 1, 2)])
	sats = [("177.0W C-band NSS &lt;9&gt;", -1771, [_tp(4152000, 3, 2127000, 1, 1)]),
		("13.0E Hotbird 13F/13G", 130, hotbird),
		(SAT_NAME.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), 192, astra)]
	body = "".join(f'\t<sat name="{n}" flags="1" position="{p}">\n' + "\n".join(t) + "\n\t</sat>\n" for n, p, t in sats)
	return HEADER + "<satellites>\n" + body + "</satellites>\n"


def _esc(text):
	return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def make_results(folder, generated="2026-12-18 04:18 UTC"):
	folder.mkdir(parents=True, exist_ok=True)
	(folder / "satellites.xml").write_text(satellites_xml(extra=True, removed=True))
	every = ["kingofsat", "lyngsat", "oe-alliance", "openpli", f"{ACCOUNT}/{BOX}"]
	fields = {"frequency": every, "fec_inner": ["lyngsat", "openpli"]}
	prov = [
		{"position": 192, "transponder": "10744 H", "sources": every, "fields": fields, "disputed": ["fec_inner"]},
		{"position": 192, "transponder": "10773 H", "sources": ["lyngsat", "openpli"], "fields": {}, "disputed": []},
		{"position": 192, "transponder": "10788 V", "sources": ["lyngsat", f"{ACCOUNT}/{BOX}", f"{ACCOUNT}/other"], "fields": {}, "disputed": []},
		{"position": 130, "transponder": "10719 V", "sources": [], "fields": {}, "disputed": [], "kept_days": 2},
		{"position": -1771, "transponder": "4152 R", "sources": ["lyngsat", "oe-alliance"], "fields": {}, "disputed": []},
	]
	(folder / "satellites-provenance.json").write_text(json.dumps(prov))
	(folder / "cables.xml").write_text(HEADER + "<cables>\n"
		f'\t<cable name="{_esc(PROVIDER)}" flags="9" countrycode="DEU" id="de:cable:kabelnetz">\n'
		'\t\t<transponder frequency="346000" symbol_rate="6900000" fec_inner="0" modulation="5" />\n'
		'\t\t<transponder frequency="354000" symbol_rate="6900000" fec_inner="0" modulation="5" />\n\t</cable>\n'
		'\t<cable name="Ziggo" flags="9" countrycode="NLD" id="nl:cable:ziggo">\n'
		'\t\t<transponder frequency="474000" symbol_rate="6875000" fec_inner="0" modulation="5" />\n\t</cable>\n</cables>\n')
	(folder / "cables-provenance.json").write_text(json.dumps([
		{"network": "DE-kabelnetz", "name": PROVIDER, "transponder": "346 MHz 6900 kS/s", "sources": ["oe-alliance", "receiver scans (2)"], "fields": {}, "disputed": ["modulation"]},
		{"network": "DE-kabelnetz", "name": PROVIDER, "transponder": "354 MHz 6900 kS/s", "sources": ["oe-alliance"], "fields": {}, "disputed": []},
		{"network": "NL-ziggo", "name": "Ziggo", "transponder": "474 MHz 6875 kS/s", "sources": ["dtv-scan-tables"], "fields": {}, "disputed": []}]))
	(folder / "terrestrial.xml").write_text(HEADER + "<locations>\n"
		'\t<terrestrial name="Crystal Palace" flags="5" countrycode="GBR" id="gb:ofcom:crystalpalace">\n'
		'\t\t<transponder centre_frequency="482000000" bandwidth="0" constellation="3" />\n\t</terrestrial>\n'
		'\t<terrestrial name="Berlin" flags="5" countrycode="DEU" id="de:berlin">\n'
		'\t\t<transponder centre_frequency="514000000" bandwidth="0" constellation="3" />\n\t</terrestrial>\n</locations>\n')
	(folder / "terrestrial-provenance.json").write_text(json.dumps([
		{"network": "GB-crystalpalace", "name": "Crystal Palace", "transponder": "482 MHz", "sources": ["gb-ofcom", "oe-alliance"], "fields": {}, "disputed": []},
		{"network": "DE-berlin", "name": "Berlin", "transponder": "514 MHz", "sources": ["dtv-scan-tables"], "fields": {}, "disputed": []}]))
	(folder / "atsc.xml").write_text(HEADER + "<locations>\n"
		'\t<atsc name="United States: all channels, scan list" flags="1">\n'
		'\t\t<transponder frequency="57000000" modulation="6" />\n\t</atsc>\n</locations>\n')
	(folder / "atsc-provenance.json").write_text(json.dumps([
		{"network": "US-allchannelsscanlist", "name": "United States: all channels, scan list", "transponder": "57 MHz",
		"sources": ["channel-plan"], "fields": {}, "disputed": []}]))
	(folder / "satellites-changes-full.json").write_text(json.dumps({"format": 1, "generated": generated, "summary": "x",
		"counts": {}, "satellites": [{"position": 192, "name": "Astra", "status": "changed", "new": 1, "removed": 0,
		"changed": 0, "lines": ["New: 10788 V (DVB-S2, 22000)"], "sources": ["lyngsat", "receiver scans"]}]}))
	(folder / "cables-changes-full.json").write_text(json.dumps({"format": 1, "delivery": "cable", "file": "cables.xml",
		"generated": generated, "summary": "x", "first_version": False, "counts": {}, "networks": [
			{"key": "DE-kabelnetz", "name": PROVIDER, "status": "changed", "new": 1, "removed": 0, "changed": 0,
			"lines": ["New: 354 MHz 6900 kS/s"]}]}))
	(folder / "terrestrial-changes-full.json").write_text(json.dumps({"format": 1, "delivery": "terrestrial",
		"file": "terrestrial.xml", "generated": generated, "summary": "No changes.", "first_version": False,
		"counts": {}, "networks": []}))
	group = folder / "services" / "satellites" / "19.2e"
	group.mkdir(parents=True)
	(group / "services.json").write_text(json.dumps({"format": "dvb-tuning-services", "version": 1, "delivery": "satellite",
		"group": "19.2E", "generated": "2026-12-18", "summary": {"transponders": 2, "services": 3, "new": 0, "gone": 0,
		"kept_missing": 0, "receivers": 1}, "transponders": [{"frequency": 10744000, "polarization": "H",
		"services": [{"sid": i + 1, "name": n, "provider": "Some Provider", "type": 1} for i, n in enumerate(SERVICE_NAMES)]}]}))
	(folder / "satellites-reception.json").write_text(json.dumps({"format": 1, "generated": "2026-12-18",
		"min_accounts": 3, "cells": [
			{"position": 192, "frequency": 10744, "polarization": "H", "symbol_rate": 22000, "country": "NL", "dish": "65-80 cm", "accounts": 3, "boxes": 4, "locked": 4, "median_margin_db": 6.5},
			{"position": 192, "frequency": 10773, "polarization": "H", "symbol_rate": 22000, "country": "DE", "dish": "65-80 cm", "accounts": 2, "boxes": 2, "locked": 2, "median_margin_db": 3.0}]}))
	layout.apply(str(folder))
	return folder


def _git(repo, *args, env=None):
	return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
		cwd=repo, check=True, capture_output=True, text=True, env=env).stdout


def make_history(repo, generated="2026-12-18 04:18 UTC"):
	"""Three runs: the first version, one with a new transponder on 19.2E and one removed on 13.0E, one without
	changes that also carries the changes files (as the publish job writes them from now on)."""
	repo.mkdir(parents=True, exist_ok=True)
	_git(repo, "init", "-q", "-b", "history")
	runs = [("2026-12-14T10:00:00Z", satellites_xml(), {}),
		("2026-12-16T11:30:00Z", satellites_xml(extra=True, removed=True), {}),
		("2026-12-18T04:30:00Z", satellites_xml(extra=True, removed=True), {"metadata/cables-changes-full.json": None})]
	for when, text, extra in runs:
		(repo / "formats" / "enigma2").mkdir(parents=True, exist_ok=True)
		(repo / "metadata").mkdir(exist_ok=True)
		(repo / "formats" / "enigma2" / "satellites.xml").write_text(text.replace("Friday", when))
		for name in extra:
			(repo / name).write_text(json.dumps({"format": 1, "delivery": "cable", "file": "cables.xml",
				"generated": generated, "summary": "x", "first_version": False, "counts": {}, "networks": [
					{"key": "DE-kabelnetz", "name": PROVIDER, "status": "changed", "new": 1, "removed": 0, "changed": 0,
					"lines": ["New: 354 MHz 6900 kS/s"]}]}))
		_git(repo, "add", "-A")
		env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
		_git(repo, "commit", "-q", "-m", f"results: {when}", env=env)
	return repo


@pytest.fixture(scope="module")
def built(tmp_path_factory):
	base = tmp_path_factory.mktemp("site")
	results = make_results(base / "results")
	repo = make_history(base / "history")
	out = base / "out"
	library = base / "sqljs"  # stand-ins: the real files are only needed in a browser (test_search_data.py)
	library.mkdir()
	for name in search_data.LIBRARY_FILES.values():
		(library / name).write_text("x")
	with pytest.MonkeyPatch.context() as patch:
		x = hashlib.sha256(b"x").hexdigest()
		patch.setattr(search_data, "LIBRARY_SHA256", dict.fromkeys(search_data.LIBRARY_FILES.values(), x), raising=False)
		stats = site.build(str(results), str(out), repo="owner/name", history_git=str(repo), history_ref="history", library=str(library))
	return results, repo, out, stats


def _files(out, *suffixes):
	return sorted(p for p in out.rglob("*") if p.is_file() and p.suffix in suffixes)


class _Links(HTMLParser):
	def __init__(self):
		super().__init__()
		self.links, self.ids = [], set()

	def handle_starttag(self, tag, attrs):
		a = dict(attrs)
		if a.get("id"):
			self.ids.add(a["id"])
		for name in ("href", "src"):
			if a.get(name):
				self.links.append(a[name])


def test_the_download_of_every_format(built):
	"""The list comes from the format register: one archive per format, with the programs that read it."""
	from dvbgen.formats import registry
	text = (built[2] / "how-to-use.html").read_text()
	for fmt in registry.EXPORTS:
		assert f'formats/{fmt.name}/{fmt.archive}">{fmt.archive}</a>: {fmt.use}' in text, fmt.name


def test_the_meters_have_a_page_that_can_be_found(built):
	"""The title and the description say what people look for, and the text is that of docs/users/."""
	out = built[2]
	text = (out / "meters" / "satlook.html").read_text()
	assert "<title>Satlook Micro+, G2 and HD: update the satellite list" in text and '<meta name="description" content="New satellite' in text
	assert "smG2HD-132-EU" in text and "EXPERIMENTAL" in text and "results/formats/satlook/europe.smd" in text
	assert 'href="https://github.com/owner/name/blob/main/docs/data/formats/satlook.md"' in text
	assert 'href="#check-your-backup"' in (out / "meters" / "satlink.html").read_text()
	assert 'href="meters/index.html"' in (out / "how-to-use.html").read_text()


def test_a_failed_download_by_hand_does_not_empty_the_list(built, tmp_path):
	"""The commands of "By hand", with stand-ins: the list of the receiver only changes after a download that worked."""
	import html
	text = html.unescape(re.search(r"<pre>(wget .*?)</pre>", (built[2] / "how-to-use.html").read_text(), re.S).group(1))
	etc, tmp, bin_ = (tmp_path / n for n in ("etc", "tmp", "bin"))
	for folder in (etc, tmp, bin_):
		folder.mkdir()
	script = text.replace("/tmp/", f"{tmp}/").replace("/etc/enigma2/", f"{etc}/")
	for name, body in (("wget", 'printf "%s" "$NEW" > "$2"; exit "$CODE"'), ("init", f'echo "$1" >> {tmp_path}/init'), ("sleep", ":")):
		(bin_ / name).write_text(f"#!/bin/sh\n{body}\n")
		(bin_ / name).chmod(0o755)
	for code, new, wanted in (("8", "", "old"), ("0", "new", "new")):
		(etc / "satellites.xml").write_text("old")
		subprocess.run(["sh", "-c", script], env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "NEW": new, "CODE": code}, check=False)
		assert (etc / "satellites.xml").read_text() == wanted
		assert (tmp_path / "init").exists() == (code == "0")


def _with_receiver(folder, account, box):
	"""The fixture with another receiver."""
	results = make_results(folder)
	for path in (results / "provenance").rglob("*.json"):
		path.write_text(path.read_text().replace(f"{ACCOUNT}/{BOX}", f"{account}/{box}").replace(ACCOUNT, account))
	assert f"{account}/{box}" in site.receiver_names(str(results))
	return results


# Words of the texts, of a guide for a meter, of the lists, a source, a link ("cables/index.html"), an ID and a frequency
ORDINARY = (("satellite", "receiver"), ("anna-scans", "backup"), ("hotbird", "crystal-palace"), ("lyngsat", "transponders"),
	("cables", "index"), ("kabelnetz", "10744000"))


@pytest.mark.parametrize("account, box", ORDINARY)
def test_a_receiver_with_an_ordinary_word_as_name_does_not_stop_the_site(tmp_path, account, box):
	results = _with_receiver(tmp_path / "results", account, box)
	repo = make_history(tmp_path / "history")
	site.build(str(results), str(tmp_path / "out"), repo="owner/name", history_git=str(repo))
	assert "receiver scans (2)" in (tmp_path / "out" / "satellites" / "19.2e-ku.html").read_text()


@pytest.mark.parametrize("account, box", ((ACCOUNT, BOX),) + ORDINARY)
def test_a_receiver_that_leaks_stops_the_site_also_with_an_ordinary_word_as_name(tmp_path, monkeypatch, account, box):
	"""The word is on the page once more than without the scans."""
	results = _with_receiver(tmp_path / "results", account, box)
	monkeypatch.setattr(site, "_sources_text", lambda entry: ", ".join((entry or {}).get("sources") or []))
	with pytest.raises(ValueError, match="satellites/19.2e-ku.html"):
		site.build(str(results), str(tmp_path / "out"), repo="owner/name")


@pytest.mark.parametrize("account, change", (
	("anna-scans", {"lines": ["New: 10788 V (DVB-S2, 22000), seen by anna-scans"]}),
	("satellite", {"lines": ["New: 10788 V (DVB-S2, 22000)"], "sources": ["lyngsat", "satellite"]})))
def test_a_receiver_name_in_the_data_stops_the_site(tmp_path, monkeypatch, account, change):
	"""The name of an account alone, that an earlier step left in the changes: any name in a text, an ordinary word as a source."""
	results = _with_receiver(tmp_path / "results", account, BOX)
	path = Path(layout.find(str(results), "satellites-changes-full.json"))
	data = json.loads(path.read_text())
	data["satellites"][0].update(change)
	path.write_text(json.dumps(data))
	page = site.Builder.how_to
	monkeypatch.setattr(site.Builder, "how_to", lambda self: (page(self), self.write("changes.html",
		site.esc(json.dumps(self.data.changes["satellite"]["satellites"])))))
	with pytest.raises(ValueError, match="changes.html"):
		site.build(str(results), str(tmp_path / "out"), repo="owner/name")


def test_a_site_of_receivers_with_other_names_is_the_same(built, tmp_path):
	"""What the check compares with: only a leak makes a difference."""
	results, repo, out, _ = built
	folder, runs = site._Without(str(results), history.collect(str(repo), "history"), {ACCOUNT, BOX}, str(tmp_path)).make()
	before, after = ({n for n in site.receiver_names(r) if "/" in n} for r in (str(results), folder))
	assert len(before) == len(after) and not site._Names(site.receiver_names(str(results))).count(" ".join(after))
	assert not site.service_names(folder) & set(SERVICE_NAMES)
	b = site.Builder(site.Data(folder), runs, str(tmp_path / "out"), "owner/name", site.default_base("owner/name"))
	b.run()
	files = _files(tmp_path / "out", *site.TEXT_FILES)
	assert len(files) > 30
	for path in files:
		assert path.read_bytes() == (out / path.relative_to(tmp_path / "out")).read_bytes(), path


def test_channels_named_after_texts_of_the_site_do_not_stop_it(tmp_path):
	"""Three names in a scan would otherwise be enough."""
	results = make_results(tmp_path / "results")
	names = ("Orbital Positions", "Latest Changes", "Satellite Transponders")
	path = results / "services" / "satellites" / "19.2e" / "services.json"
	text = path.read_text()
	for old, new in zip(SERVICE_NAMES, names):
		text = text.replace(old, new)
	path.write_text(text)
	site.build(str(results), str(tmp_path / "out"), repo="owner/name")


def test_the_site_builds_offline_from_the_fixtures(built):
	_, _, out, stats = built
	for page in ("index.html", "how-to-use.html", "history.html", "satellites/index.html", "satellites/19.2e-ku.html",
			"satellites/177.0w-c.html", "cables/index.html", "cables/de.html", "terrestrial/index.html", "terrestrial/gb.html",
			"atsc/index.html", "atsc/us.html", "map/index.html",
			"meters/index.html", "meters/satlook.html", "meters/satlink.html",
			"site.css", "feeds/all.atom", "feeds/satellites/19.2e-ku.atom", "feeds/countries/de.atom",
			"sources/index.html", "search/index.html", "search/dvb-tuning.sqlite", "search/sqljs/sql-wasm.wasm", "json-draft/index.json",
			"json-draft/satellites/19.2e.json", "data/transponders.csv", "data/positions.csv", "data/changes-per-week.csv", "data/series.json"):
		assert (out / page).is_file(), page
	assert stats["pages"] == len(_files(out, ".html")) and stats["bytes"] > 0
	assert {p.parent.relative_to(out).as_posix() for p in _files(out, ".js")} == {"search", "search/sqljs"}
	for page in _files(out, ".html"):
		text = page.read_text()
		if page.parent.name == "search":  # with the maps (test_map_page.py) the one page with scripts, of the site itself
			text = text.replace('<script src="search.js">', "")
		assert "<script" not in text and "http://" not in text, page  # no scripts, no plain-http resources
		assert not re.search(r"<link[^>]+href=\"https?:", text), page  # no external CSS or fonts


def test_every_internal_link_resolves(built):
	_, _, out, _ = built
	ids = {}
	parsed = {}
	for page in _files(out, ".html"):
		p = _Links()
		p.feed(page.read_text())
		parsed[page], ids[page] = p.links, p.ids
	checked = 0
	for page, links in parsed.items():
		for link in links:
			if re.match(r"^[a-z]+:", link):
				assert link.startswith("https://") and "github.io" not in link, (page, link)  # nothing of the site by URL
				continue
			path, _, fragment = link.partition("#")
			# relative and to a file, so the folder works from file://, a local server and a Pages sub-path
			assert not path.startswith("/") and not path.endswith("/") and path != ".", f"{page.relative_to(out)}: {link}"
			target = (page.parent / path).resolve() if path else page
			assert target.is_file(), f"{page.relative_to(out)}: {link}"
			if fragment.startswith("line?"):  # a search in the address (dvbgen/search/search.js)
				assert target.parent.name == "search" and re.fullmatch(r"line\?place=[^&\s]+&mhz=\d*", fragment), link
			elif fragment and target.suffix == ".html":
				assert fragment in ids[target], f"{page.relative_to(out)}: {link}"
			checked += 1
	assert checked > 50


def test_the_public_address_is_only_in_the_feeds(built):
	_, _, out, _ = built
	for page in _files(out, ".html", ".css"):
		assert "owner.github.io" not in page.read_text(), page
	assert "https://owner.github.io/name/satellites/19.2e-ku.html" in (out / "feeds" / "satellites" / "19.2e-ku.atom").read_text()


def test_a_base_url_setting_is_used_for_the_feeds(tmp_path):
	results = make_results(tmp_path / "results")
	site.build(str(results), str(tmp_path / "out"), repo="owner/name", base_url="https://example.org/tv")
	text = (tmp_path / "out" / "feeds" / "all.atom").read_text()
	assert 'href="https://example.org/tv/feeds/all.atom"' in text and "github.io" not in text


def _feeds(out):
	return _files(out, ".atom")


def test_the_feeds_are_atom_with_the_required_elements(built):
	_, _, out, _ = built
	rfc3339 = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
	ids = set()
	for path in _feeds(out):
		root = ElementTree.parse(path).getroot()
		assert root.tag == ATOM + "feed", path
		for child in ("id", "title", "updated"):
			assert root.find(ATOM + child) is not None and root.find(ATOM + child).text, (path, child)
		assert rfc3339.match(root.find(ATOM + "updated").text)
		assert root.find(ATOM + "author/" + ATOM + "name").text
		selfs = [l for l in root.findall(ATOM + "link") if l.get("rel") == "self"]
		assert len(selfs) == 1 and selfs[0].get("href").startswith("https://owner.github.io/name/feeds/")
		entries = root.findall(ATOM + "entry")
		for e in entries:
			eid = e.find(ATOM + "id").text
			assert eid.startswith("urn:uuid:") and e.find(ATOM + "title").text
			assert rfc3339.match(e.find(ATOM + "updated").text)
			assert e.find(ATOM + "content") is not None or any(l.get("rel", "alternate") == "alternate" for l in e.findall(ATOM + "link"))
			ids.add((path.name, eid))
		if entries:  # the feed's date is that of its newest entry
			assert root.find(ATOM + "updated").text == max(e.find(ATOM + "updated").text for e in entries)
	everything = ElementTree.parse(out / "feeds" / "all.atom").getroot()
	titles = {e.find(ATOM + "updated").text: [] for e in everything.findall(ATOM + "entry")}
	for e in everything.findall(ATOM + "entry"):
		titles[e.find(ATOM + "updated").text].append(e.find(ATOM + "title").text)
	# the change of the second run, at the time of that run; the first version is no change; the cable change once
	assert "2026-12-16T11:30:00Z" in titles and "2026-12-14T10:00:00Z" not in titles
	assert any("19.2E" in t and "1 new" in t for t in titles["2026-12-16T11:30:00Z"])
	assert any("13.0E" in t and "1 removed" in t for t in titles["2026-12-16T11:30:00Z"])
	cable = [t for ts in titles.values() for t in ts if "Netz" in t]
	assert len(cable) == 1 and titles.get("2026-12-18T04:18:00Z") == cable
	pos = ElementTree.parse(out / "feeds" / "satellites" / "19.2e-ku.atom").getroot()
	assert len(pos.findall(ATOM + "entry")) == 1
	de = ElementTree.parse(out / "feeds" / "countries" / "de.atom").getroot()
	assert len(de.findall(ATOM + "entry")) == 1


def test_a_second_build_gives_the_same_ids_and_bytes(built, tmp_path):
	results, repo, out, _ = built
	again = tmp_path / "again"
	site.build(str(results), str(again), repo="owner/name", history_git=str(repo), history_ref="history")
	for path in _files(out, ".atom", ".html", ".csv", ".json"):
		assert (again / path.relative_to(out)).read_bytes() == path.read_bytes(), path.relative_to(out)


def _all_text(out):
	return {p: p.read_text() for p in _files(out, ".html", ".atom", ".csv", ".json", ".css")}


def forbidden_names(results):
	"""Every name in the results that must not be on the site: the service names and the receivers. The build compares only the
	service names that can be no other text (site.telling)."""
	return site.service_names(results) | site.receiver_names(results)


def test_no_service_name_and_no_receiver_account_or_box_anywhere(built):
	results, _, out, _ = built
	names = forbidden_names(str(results))
	assert set(SERVICE_NAMES) <= names and {ACCOUNT, BOX} <= names
	assert site.leaks(str(out), names) == []
	# the counts are there: services as a number, the receiver scans as "receiver scans (n)"
	page = (out / "satellites" / "19.2e-ku.html").read_text()
	assert "receiver scans (2)" in page and "receiver scans (1)" in page
	assert re.search(r"Services[^<]*</th>\s*<td>3<", page)


def test_the_check_catches_a_page_with_a_service_or_receiver_name(built, tmp_path):
	results, _, out, _ = built
	names = forbidden_names(str(results))
	for leaked in (SERVICE_NAMES[1], f"{ACCOUNT}/{BOX}", BOX):
		bad = tmp_path / leaked.replace("/", "_")
		bad.mkdir()
		(bad / "page.html").write_text(f"<p>{_esc(leaked)}</p>")
		assert site.leaks(str(bad), names), leaked
	with pytest.raises(ValueError):
		site.check(str(tmp_path / SERVICE_NAMES[1].replace("/", "_")), names)


def test_the_build_stops_when_a_page_lists_services(built, tmp_path, monkeypatch):
	"""Not only this test: the build itself. One name that is on a page by chance does not stop it."""
	results, _, _, _ = built
	page = site.Builder.how_to
	for shown, stops in ((3, True), (1, False)):
		monkeypatch.setattr(site.Builder, "how_to", lambda self, shown=shown: (page(self),
			self.write("services.html", site.esc(" ".join(sorted(site.service_names(self.data.results))[:shown])))))
		if stops:
			with pytest.raises(ValueError, match="services.html"):
				site.build(str(results), str(tmp_path / "out"), repo="owner/name")
		else:
			site.build(str(results), str(tmp_path / "out"), repo="owner/name")


def test_the_service_names_the_build_compares():
	"""Among the real names are numbers, countries, towns and words a page has for another reason."""
	assert site.telling({"5", "Channel 44", "ID+1", "Slovakia", "Das Erste HD", "France 24", "Canal Canal", "Al Jazeera"}) == {"Das Erste HD", "Al Jazeera"}


def test_the_check_reads_the_database_too(built, tmp_path):
	"""The SQLite file was skipped: it is no text file."""
	import shutil
	import sqlite3
	results, _, out, _ = built
	names = forbidden_names(str(results))
	for n, leaked in enumerate((SERVICE_NAMES[1], f"{ACCOUNT}/{BOX}", ACCOUNT.upper())):
		bad = tmp_path / str(n) / "search"
		bad.mkdir(parents=True)
		shutil.copyfile(out / "search" / "dvb-tuning.sqlite", bad / "dvb-tuning.sqlite")
		assert site.leaks(str(bad), names) == []
		db = sqlite3.connect(bad / "dvb-tuning.sqlite")
		db.execute("INSERT INTO source_set VALUES (99999, ?, 1, 1)", (f"oe-alliance, {leaked}",))
		db.commit()
		db.close()
		before = (bad / "dvb-tuning.sqlite").read_bytes()
		assert "dvb-tuning.sqlite" in {f for f, _ in site.leaks(str(bad), names)}, leaked
		assert (bad / "dvb-tuning.sqlite").read_bytes() == before and len(list(bad.iterdir())) == 1  # only read
	(bad / "dvb-tuning.sqlite").write_bytes(b"no database")
	with pytest.raises(sqlite3.DatabaseError):  # what can not be read is not passed as clean
		site.check(str(bad), names)


def test_two_lines_with_one_label_have_their_own_sources(tmp_path):
	"""One frequency twice, with another symbol rate: every line shows who lists that one."""
	results = make_results(tmp_path / "results")
	path = Path(layout.find(str(results), "satellites.xml"))
	path.write_text(path.read_text().replace(_tp(10744000, 0, 22000000), _tp(10744000, 0, 22000000) + "\n" + _tp(10744000, 0, 5000000)))
	path = results / "provenance" / "satellites" / "19.2e.json"
	data = json.loads(path.read_text())
	lines = next(one["lines"] for one in data["satellites"] if one["position"] == 192)
	first = next(line for line in lines if line["line"].startswith("10744 H"))
	first["sources"] = ["kingofsat"]
	first.pop("disputed", None)
	first.pop("fields", None)
	lines.insert(lines.index(first) + 1, {**first, "line": "10744 H 5000 DVB-S QPSK 3/4", "symbol_rate": 5000000, "sources": ["lyngsat"]})
	path.write_text(json.dumps(data))
	site.build(str(results), str(tmp_path / "out"), repo="owner/name")
	page = (tmp_path / "out" / "satellites" / "19.2e-ku.html").read_text()
	rows = [re.sub("<[^>]+>", "|", row) for row in page.split("<tr>") if ">10744</a>" in row]
	assert len(rows) == 2
	for row in rows:
		assert ("lyngsat" in row, "kingofsat" in row) == ("|5000|" in row, "|22000|" in row), row


def test_the_satellites_and_the_positions_are_both_named(built):
	"""A position with two bands is twice in satellites.xml: the two numbers must not look like two answers to one question."""
	out = built[2]
	assert re.search(r"Orbital positions</th><td>3, with 3 satellites in satellites.xml \(one per band\)<", (out / "index.html").read_text())
	assert "3 satellites of satellites.xml at 3 orbital positions" in (out / "satellites" / "index.html").read_text()


def test_a_chart_scrolls_on_a_phone(built):
	"""Scaled to the width of a phone its text was 6 pixels high."""
	out = built[2]
	page = (out / "history.html").read_text()
	assert page.count('<div class="scroll"><svg ') == page.count("<svg ") >= 3 and page.count("</svg></div>") == page.count("</svg>")
	assert re.search(r"figure svg \{[^}]*min-width: 34rem", (out / "site.css").read_text())


def test_atsc_is_named_where_it_is_shown(built):
	"""The feed of a country has the changes of all three kinds of lists."""
	out = built[2]
	assert "atsc-changes.json" in (out / "index.html").read_text()
	assert "Atom feed of United States (cable, terrestrial and ATSC)" in (out / "atsc" / "us.html").read_text()
	assert "cable, terrestrial and ATSC, United States" in (out / "feeds" / "countries" / "us.atom").read_text()


def test_names_are_escaped(built):
	_, _, out, _ = built
	sat = (out / "satellites" / "19.2e-ku.html").read_text()
	assert "<b>1KR</b>" not in sat and "Astra &lt;b&gt;1KR&lt;/b&gt; &amp; Co" in sat
	index = (out / "satellites" / "index.html").read_text()
	assert "NSS &lt;9&gt;" in index and "NSS <9>" not in index
	cable = (out / "cables" / "de.html").read_text()
	assert "<i>&</i>" not in cable and "Kabel &lt;i&gt;&amp;&lt;/i&gt; Netz" in cable
	feed = (out / "feeds" / "countries" / "de.atom").read_text()
	assert "<i>" not in feed  # escaped, also inside the HTML content of an entry
	ElementTree.parse(out / "feeds" / "countries" / "de.atom")


def test_reception_only_for_cells_of_three_accounts_or_more(built):
	_, _, out, _ = built
	page = (out / "satellites" / "19.2e-ku.html").read_text()
	assert re.search(r"Reception reports[^<]*</th>\s*<td>1<", page)  # the cell of 2 accounts is not counted
	assert "accounts" not in page.lower().replace("3 accounts or more", "")


def test_the_site_names_nothing_private(built):
	_, _, out, _ = built
	for path, text in _all_text(out).items():
		assert "private" not in text.lower(), path


def test_the_history_series(built):
	_, _, out, _ = built
	rows = list(csv.DictReader((out / "data" / "transponders.csv").open()))
	assert [r["date"] for r in rows] == ["2026-12-14", "2026-12-16", "2026-12-18"]
	assert [int(r["transponders"]) for r in rows] == [5, 5, 5]
	assert [(int(r["dvb_s"]), int(r["dvb_s2"])) for r in rows] == [(2, 3), (2, 3), (2, 3)]
	assert [int(r["c_band"]) for r in rows] == [1, 1, 1]
	positions = list(csv.DictReader((out / "data" / "positions.csv").open()))
	# sparse: a row per position on the first day, then only when its number changed
	astra = [(r["date"], int(r["transponders"])) for r in positions if r["position"] == "192"]
	assert astra == [("2026-12-14", 2), ("2026-12-16", 3)]
	weeks = list(csv.DictReader((out / "data" / "changes-per-week.csv").open()))
	sat = [r for r in weeks if r["delivery"] == "satellite"]
	assert sat == [{"week": "2026-W51", "delivery": "satellite", "runs_with_changes": "1", "new": "1", "removed": "1", "changed": "0"}]
	cab = [r for r in weeks if r["delivery"] == "cable"]
	assert cab == [{"week": "2026-W51", "delivery": "cable", "runs_with_changes": "1", "new": "1", "removed": "0", "changed": "0"}]
	series = json.loads((out / "data" / "series.json").read_text())
	assert series["first_run"] == "2026-12-14T10:00:00Z" and series["runs"] == 3
	assert "source_lag_days" not in series  # not derivable from the published data (see docs/maintainers/website.md)
	page = (out / "history.html").read_text()
	assert page.count("<svg") >= 3


def test_without_history_the_site_still_builds(tmp_path):
	results = make_results(tmp_path / "results")
	stats = site.build(str(results), str(tmp_path / "out"), repo="owner/name")
	assert stats["pages"] > 5
	assert "Not enough history yet" in (tmp_path / "out" / "history.html").read_text()
	ElementTree.parse(tmp_path / "out" / "feeds" / "all.atom")


def test_the_command_line(tmp_path):
	results = make_results(tmp_path / "results")
	repo = make_history(tmp_path / "history")
	r = subprocess.run([sys.executable, "-m", "dvbgen", "site", "--results", str(results), "--out", str(tmp_path / "out"),
		"--repo", "owner/name", "--history", str(repo), "--history-ref", "history"], cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stderr
	assert "pages" in r.stdout and (tmp_path / "out" / "index.html").is_file()


def test_history_reads_a_git_ref(tmp_path):
	repo = make_history(tmp_path / "history")
	runs = history.collect(str(repo), "history")
	assert [r.time.strftime("%Y-%m-%d %H:%M") for r in runs] == ["2026-12-14 10:00", "2026-12-16 11:30", "2026-12-18 04:30"]
	assert runs[0].changes is None and runs[1].changes and runs[2].changes == []
	assert runs[2].networks["cable"]["generated"] == "2026-12-18 04:18 UTC" and runs[1].networks == {}


def _workflow(name):
	yaml = pytest.importorskip("yaml")
	return yaml.safe_load((ROOT / ".github" / "workflows" / name).read_text())


def test_the_site_workflow_reads_only_and_always_uploads_the_site():
	"""Least privilege like the other workflows; the tests of the site run before the build; the built site is always
	an artifact of the run, also while Pages is off."""
	data = _workflow("site.yml")
	assert data["permissions"] == {}
	build = data["jobs"]["build"]
	assert build["permissions"] == {"contents": "read"}
	steps = build["steps"]
	checkout = next(s for s in steps if "actions/checkout" in str(s.get("uses", "")))
	assert checkout["with"]["persist-credentials"] is False
	runs = [s.get("run", "") for s in steps]
	test = next(i for i, r in enumerate(runs) if "pytest -q tests/results/test_site.py" in r)
	make = next(i for i, r in enumerate(runs) if "python3 -m dvbgen site" in r)
	upload = next(i for i, s in enumerate(steps) if "actions/upload-artifact" in str(s.get("uses", "")))
	assert test < make < upload and "if" not in steps[upload] and steps[upload]["with"]["path"] == "_site/"
	assert steps[upload]["with"]["retention-days"] <= 7
	for step in steps:
		assert "${{" not in step.get("run", ""), step.get("name")  # values only via env
		if "git_read_auth.sh" in step.get("run", ""):
			assert step["env"] == {"GH_TOKEN": "${{ github.token }}"}
	build_step = steps[make]
	assert build_step["env"]["SITE_URL"] == "${{ vars.SITE_URL || '' }}"
	text = (ROOT / ".github" / "workflows" / "site.yml").read_text()
	assert "secrets." not in text and "git push" not in text


PAGES = "vars.PAGES_ENABLED == 'true' && github.ref == 'refs/heads/main'"


def test_the_site_is_only_deployed_when_switched_on_and_only_what_the_build_made():
	"""GitHub Pages: nothing is deployed unless the repository variable PAGES_ENABLED is "true", from main. The
	job has the two rights a deployment needs and nothing else, runs no code of this repository and
	publishes the artifact of the build of the same run (made after the tests and the check of the built files)."""
	data = _workflow("site.yml")
	assert set(data["jobs"]) == {"build", "deploy"}
	deploy, steps = data["jobs"]["deploy"], data["jobs"]["build"]["steps"]
	assert deploy["if"] == PAGES and deploy["needs"] == "build"
	assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
	assert deploy["environment"]["name"] == "github-pages"
	assert len(deploy["steps"]) == 1 and deploy["steps"][0]["uses"].startswith("actions/deploy-pages@")
	assert "with" not in deploy["steps"][0] and "env" not in deploy["steps"][0]  # the default artifact, github-pages
	pages = [i for i, s in enumerate(steps) if "pages" in str(s.get("uses", ""))]
	make = next(i for i, s in enumerate(steps) if "python3 -m dvbgen site" in s.get("run", ""))
	assert len(pages) == 1 and pages[0] > make
	upload = steps[pages[0]]
	assert upload["uses"].startswith("actions/upload-pages-artifact@") and upload["if"] == PAGES
	assert upload["with"] == {"path": "_site/", "retention-days": 1}
	assert not [s.get("name") for s in steps[make + 1:] if "run" in s]  # nothing changes _site/ after its check
	# a newer run may replace a build, never a deployment that has started
	assert "concurrency" not in data and data["jobs"]["build"]["concurrency"]["cancel-in-progress"] is True
	assert deploy["concurrency"] == {"group": "pages", "cancel-in-progress": False}


def test_no_other_workflow_deploys_pages():
	for path in (ROOT / ".github" / "workflows").glob("*.yml"):
		text = path.read_text()
		if path.name != "site.yml":
			assert "deploy-pages" not in text and "pages: write" not in text and "github-pages" not in text, path.name
