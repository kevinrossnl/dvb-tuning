"""The maps of the website to find a terrestrial region (dvbgen/map_page.py, dvbgen/map/), and the script that makes their outlines
(scripts/docs/map_shapes.py) with a small made-up shapefile."""
import json
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
for _path in (str(ROOT), str(ROOT / "scripts" / "docs"), str(Path(__file__).resolve().parent)):
	if _path not in sys.path:
		sys.path.insert(0, _path)

import map_shapes  # noqa: E402
from test_site import ACCOUNT, BOX, HEADER, _esc, _Links, make_results  # noqa: E402

from dvbgen import layout, map_page, provenance, site  # noqa: E402

GELDERLAND = "Netherlands: Gelderland, all sites (Europe DVB-T)"
# ID, key, name in terrestrial.xml, sites, channels in MHz, places
REGIONS = (
	("nl:in-use", "NL-allchannelsinuse", "Netherlands: channels in use (Europe DVB-T)", ["NL-arnhem", "NL-goes"], (514, 530, 618), ("Arnhem", "Goes")),
	("nl:area:NL-GE", "NL-gelderlandallsites", GELDERLAND, ["NL-arnhem", "NL-bigmast"], (514, 530), ("Arnhem", "Big <i>Mast</i>")),
	("nl:area:NL-ZE", "NL-zeelandallsites", "Netherlands: Zeeland, all sites (Europe DVB-T)", ["NL-goes"], (618,), ("Goes",)),
	("nl:rdi:bigmast", "NL-bigmast", "Big <i>Mast</i> (Europe DVB-T)", [], (530,), ()),
	("nl:nowhere", "NL-nowhere", "Nowhere (Europe DVB-T)", [], (626,), ()),
	("gb:ofcom:crystalpalace", "GB-crystalpalace", "Crystal Palace (Europe DVB-T)", [], (482,), ()),
)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
	"""The fixture of the website with the regions of two countries: one with outlines and one without."""
	base = tmp_path_factory.mktemp("map")
	results = make_results(base / "results")
	alpha3 = {"NL": "NLD", "GB": "GBR"}
	xml, rows, prov = [], [], []
	for rid, key, name, sites, channels, places in REGIONS:
		lines = "".join(f'\t\t<transponder centre_frequency="{mhz}000000" bandwidth="0" constellation="3" />\n' for mhz in channels)
		xml.append(f'\t<terrestrial name="{_esc(name)}" flags="5" countrycode="{alpha3[key[:2]]}" id="{rid}">\n{lines}\t</terrestrial>\n')
		rows.append({"id": rid, "key": key, "name": name, "countrycode": alpha3[key[:2]], **({"sites": sites} if sites else {})})
		for mhz in channels:
			found = [{"network": f"NL-{p.split()[0].lower()}", "name": p, "sources": ["nl-rdi"]} for p in places]
			prov.append({"network": key, "name": name, "transponder": f"{mhz} MHz", "sources": ["nl-rdi", f"{ACCOUNT}/{BOX}"], "fields": {}, "disputed": [],
				**({"from": [s["network"] for s in found], "sites": found} if found else {})})
	Path(layout.find(str(results), "terrestrial.xml")).write_text(HEADER + "<locations>\n" + "".join(xml) + "</locations>\n")
	(results / "metadata" / "terrestrial-regions.json").write_text(json.dumps({"format": 1, "about": "x", "regions": rows}))
	for path in (results / "provenance" / "terrestrial").glob("*.json"):
		path.unlink()
	provenance.store(str(results / "provenance" / "terrestrial"), "terrestrial", prov)
	site.build(str(results), str(base / "out"), repo="owner/name")
	return base / "out"


def test_an_area_has_the_name_of_the_receiver_its_channels_and_its_places(built):
	text = (built / "map" / "nl.html").read_text()
	row = re.search(r'<li id="area-1".*?\n', text).group(0)
	assert f'<code class="region">{GELDERLAND}</code>' in row and "Channels: 26 (514 MHz), 28 (530 MHz)" in row
	assert "Places: Arnhem, Big &lt;i&gt;Mast&lt;/i&gt;" in row
	assert "Only one transmitter: 1 region" in row and '<code class="region">Big &lt;i&gt;Mast&lt;/i&gt; (Europe DVB-T)</code>' in row
	assert "<i>" not in text


def test_the_map_links_to_the_list_and_an_area_without_a_region_is_grey(built):
	text = (built / "map" / "nl.html").read_text()
	assert re.findall(r'<a id="outline-\d+" href="#(area-\d+)" aria-label="([^"]*)"', text) == [("area-1", "1: Gelderland"), ("area-2", "2: Zeeland")]
	assert text.count('<path class="none"') == 10 and "A grey area without a number has no region" in text


def test_every_region_of_the_country_is_on_the_page_once(built):
	text = (built / "map" / "nl.html").read_text()
	for _, key, name, *_ in REGIONS:
		assert text.count(f'<code class="region">{_esc(name)}</code>') == (key[:2] == "NL"), name
	assert text.index('id="unsure"') < text.index("channels in use") < text.index('id="areas"')
	assert text.index('id="others"') < text.index("Nowhere")


def test_the_countries_with_and_without_a_map(built):
	text = (built / "map" / "index.html").read_text()
	with_map, _, without = text.partition('id="without"')
	assert 'href="nl.html">Netherlands' in with_map and "United Kingdom" not in with_map
	assert 'href="../terrestrial/gb.html">United Kingdom' in without and "Netherlands" not in without
	assert not (built / "map" / "gb.html").exists()


def test_the_pages_where_a_user_looks_for_a_region_link_to_the_map(built):
	assert 'href="../map/index.html"' in (built / "terrestrial" / "index.html").read_text()
	assert 'href="../map/nl.html"' in (built / "terrestrial" / "nl.html").read_text()
	assert "../map/" not in (built / "terrestrial" / "gb.html").read_text() + (built / "cables" / "nl.html").read_text()
	assert 'href="map/index.html"' in (built / "how-to-use.html").read_text()


def test_the_links_resolve_and_nothing_comes_from_outside(built):
	pages = {}
	for page in built.rglob("*.html"):
		pages[page] = _Links()
		pages[page].feed(page.read_text())
	for page in (built / "map").glob("*.html"):
		for link in pages[page].links:
			path, _, fragment = link.partition("#")
			target = (page.parent / path).resolve() if path else page
			assert target.is_file() and (not fragment or fragment in pages[target].ids), (page, link)
	assert re.findall(r"<script[^>]*>", (built / "map" / "nl.html").read_text()) == ['<script src="map.js">']
	assert "<script" not in (built / "map" / "index.html").read_text()
	assert not re.search(r"https?:|fetch|import|XMLHttp|storage|cookie", (built / "map" / "map.js").read_text(), re.I)


def test_no_receiver_on_the_pages(built):
	for path in (built / "map").iterdir():
		assert ACCOUNT not in path.read_text() and BOX not in path.read_text() and "receiver scans" not in path.read_text()


def test_results_without_ids_give_no_map_but_a_page(tmp_path):
	"""Results of before the region IDs."""
	site.build(str(make_results(tmp_path / "results")), str(tmp_path / "out"), repo="owner/name")
	assert "No maps in this version" in (tmp_path / "out" / "map" / "index.html").read_text()
	assert not (tmp_path / "out" / "map" / "map.js").exists()


def test_the_channel_follows_the_plan_of_the_country():
	from dvbgen.model import TerrestrialTransponder
	lines = [TerrestrialTransponder(centre_frequency=hz) for hz in (474000000, 177500000, 474000000)]
	assert map_page.channels("NL", lines) == ["5 (177.5 MHz)", "21 (474 MHz)"]
	assert map_page.channels("XX", lines) == ["177.5 MHz", "474 MHz"]


# --- the outlines ---

def test_every_outline_belongs_to_a_region():
	ids = {r["id"] for r in json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text())["regions"]}
	without = {"ro:area:RO-BR", "ro:area:RO-IF"}  # no transmitter in them
	for cc, one in map_page.shapes().items():
		assert set(one["areas"]) - without <= ids, cc
		assert all(rid.startswith(cc.lower() + ":") for rid in one["areas"]), cc
		for rid, area in one["areas"].items():
			assert re.fullmatch(r"(M-?\d+ -?\d+l[-\d ]+z)+", area["path"]), rid
			assert 0 <= area["at"][0] <= one["size"][0] and 0 <= area["at"][1] <= one["size"][1], rid


def _shapefile(folder, areas):
	"""areas: [(country, code, name, rings)]."""
	columns = (("iso_a2", 2), ("iso_3166_2", 8), ("name", 20))
	size = 1 + sum(n for _, n in columns)
	dbf = struct.pack("<4BIHH20x", 3, 26, 1, 1, len(areas), 32 + 32 * len(columns) + 1, size)
	dbf += b"".join(name.encode().ljust(11, b"\0") + b"C" + bytes(4) + bytes([n]) + bytes(15) for name, n in columns) + b"\r"
	shp = bytes(100)
	for i, (*texts, rings) in enumerate(areas, 1):
		dbf += b" " + b"".join(t.encode().ljust(n) for t, (_, n) in zip(texts, columns))
		points = [p for ring in rings for p in ring]
		starts = [sum(map(len, rings[:k])) for k in range(len(rings))]
		body = struct.pack("<I4dII", 5, 0, 0, 0, 0, len(rings), len(points)) + struct.pack(f"<{len(starts)}I", *starts)
		body += b"".join(struct.pack("<2d", *p) for p in points)
		shp += struct.pack(">II", i, len(body) // 2) + body
	(folder / f"{map_shapes.NAME}.dbf").write_bytes(dbf)
	(folder / f"{map_shapes.NAME}.shp").write_bytes(shp)


def _square(x, y, size=1.0):
	return [(x, y), (x, y + size), (x + size, y + size), (x + size, y), (x, y)]


def test_the_script_joins_areas_and_leaves_out_what_is_far_away(tmp_path):
	"""Two old counties are one region now: the border between them is gone."""
	_shapefile(tmp_path, [("NO", "NO-09", "Aust-Agder", [_square(8, 0.0 + 58)]), ("NO", "NO-10", "Vest-Agder", [_square(7, 58)]),
		("NO", "NO-21", "Svalbard", [_square(15, 78)]), ("XX", "XX-1", "Elsewhere", [_square(0, 0)])])
	found = map_shapes.natural_earth(tmp_path)
	assert set(found) == {"NO"}
	rings = map_shapes.outline([[(round(x), round(y)) for x, y in ring] for name, one in found["NO"].items() if "Agder" in name for ring in one])
	assert [sorted(r) for r in rings] == [[(7, 58), (7, 59), (9, 58), (9, 59)]]
	with pytest.raises(ValueError, match="does not have all of"):  # Natural Earth changed its codes: no map with a hole
		map_shapes.country("NO", found["NO"])


def test_the_number_is_beside_a_hole():
	"""Berlin lies in Brandenburg."""
	x, y = map_shapes.middle([[(0, 0), (0, 100), (100, 100), (100, 0)], [(30, 30), (30, 70), (70, 70), (70, 30)]])
	assert not (30 <= x <= 70 and 30 <= y <= 70)


# --- in a browser ---

def test_the_search_field_and_the_map_in_a_browser(built):
	playwright = pytest.importorskip("playwright.sync_api")
	with playwright.sync_playwright() as p:
		try:
			browser = p.chromium.launch()
		except playwright.Error:
			pytest.skip("no browser for Playwright")
		page = browser.new_page(viewport={"width": 360, "height": 740})
		asked, errors = [], []
		page.on("request", lambda r: asked.append(r.url))
		page.on("pageerror", lambda e: errors.append(str(e)))
		page.goto((built / "map" / "nl.html").as_uri())
		assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
		page.fill("#q", "GOÉS")
		assert page.locator("#area-2").is_visible() and not page.locator("#area-1").is_visible()
		assert page.inner_text("#found") == "1 region"
		page.fill("#q", "Atlantis")
		assert "tap your area" in page.inner_text("#found")
		page.focus("#outline-1")
		page.keyboard.press("Enter")
		playwright.expect(page.locator("#area-1")).to_be_in_viewport()
		assert page.url.endswith("#area-1") and page.locator("a.on").get_attribute("id") == "outline-1"
		assert errors == [] and all(url.startswith("file:") for url in asked)
		browser.close()
