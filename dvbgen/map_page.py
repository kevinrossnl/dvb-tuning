"""The maps of the website to find a terrestrial region by place (docs/maintainers/website.md): map/index.html with the countries, and
map/<country>.html per country of map/shapes.json, called by dvbgen/site.py.

A page has the outlines of the areas as inline SVG, a number per area, and below it the same areas as a list: the name of the region as
the receiver shows it, its channels, its places and the sites that have a region of their own. The number and the outline link to the
place in the list, so the page works without scripts. dvbgen/map/map.js, of the site itself, adds the search field and marks what is
chosen. Nothing comes from outside.

The outlines are those of the areas, not of the reception. They come from Natural Earth (public domain) by region ID
(scripts/docs/map_shapes.py); the regions, channels and places come from the results: terrestrial.xml, terrestrial-regions.json and
provenance/terrestrial/. A region without an outline is in the list below the map, and a country without outlines is named on
map/index.html with a link to its list.
"""
import json
import math
import os
import shutil
import unicodedata

from . import region_ids
from .countries import NO_COUNTRY
from .markdown_html import esc
from .model import TERRESTRIAL
from .networks import country_of
from .official import channelplan
from .regions import AREA_SUFFIX

FORMAT = 1
FOLDER = "map"  # on the website, and here for its files
FILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), FOLDER)
SHAPES = os.path.join(FILES, "shapes.json")
SCRIPT = "map.js"
PLACES_SHOWN = 20
MANY = 30  # areas: more than this get smaller numbers


def mercator(longitude, latitude):
	"""Degrees -> (x, y) in the Mercator projection, y to the north."""
	return longitude, math.degrees(math.log(math.tan(math.pi / 4 + math.radians(latitude) / 2)))


def shapes(path=SHAPES):
	"""{country: its map} of shapes.json (scripts/docs/map_shapes.py)."""
	with open(path, encoding="utf-8") as f:
		data = json.load(f)
	if data.get("format") != FORMAT:
		raise ValueError(f"{path}: not format {FORMAT}")
	return data["countries"]


def folded(text):
	"""For the order of names: without case and accents."""
	return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def short(name):
	"""The place in the name of a region: "Netherlands: Gelderland, all sites (Europe DVB-T)" -> "Gelderland"."""
	name = channelplan.plain(name)
	return name.removesuffix(AREA_SUFFIX).partition(": ")[2] if name.endswith(AREA_SUFFIX) else name


def channels(cc, transponders):
	"""["21 (474 MHz)", ...]: the channel by the plan of the country, and the centre frequency."""
	plan = channelplan.PLANS.get(cc)
	out = []
	for hz in sorted({t.centre_frequency for t in transponders}):
		channel = plan.channel(hz // 1000) if plan else None
		mhz = f"{hz / 1e6:.3f}".rstrip("0").rstrip(".") + " MHz"
		out.append(f"{channel} ({mhz})" if channel is not None else mhz)
	return out


class Regions:
	"""The regions of the results by country: "id", "key", "name" (as in terrestrial.xml), "sites", "channels", "places"."""

	def __init__(self, data, rows):
		nets = {n.key: n for n in data.networks[TERRESTRIAL]}
		self.by_country = {}
		for row in rows:
			net = nets.get(row["key"])
			if net is None or not net.transponders:
				continue
			cc = country_of(row["key"])
			entries = [data.net_prov[TERRESTRIAL].get((net.key, t.label())) or {} for t in net.transponders]
			places = {s["name"] for e in entries for s in e.get("sites") or [] if s.get("name")}
			self.by_country.setdefault(cc, []).append({"id": row["id"], "key": row["key"], "name": row["name"], "sites": row.get("sites") or [],
				"channels": channels(cc, net.transponders), "places": sorted(places, key=folded)})


def places_text(names):
	text = esc(", ".join(names))
	return text if len(names) <= PLACES_SHOWN else f"<details><summary>{len(names)} places</summary>{text}</details>"


def region_html(region):
	return f'<code class="region">{esc(region["name"])}</code><br>Channels: {esc(", ".join(region["channels"]))}'


def svg(cc, name, country, areas):
	"""The map. areas: [(number, region)] with an outline."""
	width, height = country["size"]
	numbered = {region["id"]: (n, region) for n, region in areas}
	size = 24 if len(areas) > MANY else 32
	outlines, numbers = [], []
	for rid, shape in country["areas"].items():
		if rid not in numbered:
			outlines.append(f'<path class="none" d="{esc(shape["path"])}"/>')
			continue
		n, region = numbered[rid]
		title = esc(short(region["name"]))
		x, y = shape["at"]
		dot = f'<circle cx="{x}" cy="{y}" r="{size * 3 // 4}"/>' if shape.get("dot") else ""
		outlines.append(f'<a id="outline-{n}" href="#area-{n}" aria-label="{n}: {title}"><path d="{esc(shape["path"])}"/>{dot}<title>{n}: {title}</title></a>')
		numbers.append(f'<text x="{x}" y="{y + size // 3}" font-size="{size}">{n}</text>')
	frame = ""
	if country.get("frame"):
		x, y, w, h = country["frame"]
		frame = f'<rect class="frame" x="{x}" y="{y}" width="{w}" height="{h}"/>'
	return (f'<svg class="map" viewBox="-25 -25 {width + 50} {height + 50}" role="group" aria-label="Map of the areas of {esc(name)}" '
		f'style="--shape: {width / height:.3f}">{frame}\n' + "\n".join(outlines) + f'\n<g class="numbers" aria-hidden="true">{"".join(numbers)}</g></svg>')


def country_page(cc, name, country, regions):
	"""The body of map/<country>.html."""
	by_id = {r["id"]: r for r in regions}
	by_key = {r["key"]: r for r in regions}
	drawn = sorted((by_id[rid] for rid in country["areas"] if rid in by_id), key=lambda r: folded(short(r["name"])))
	areas = list(enumerate(drawn, 1))
	shown = {r["id"] for r in drawn}
	rows = []
	for n, region in areas:
		own = [by_key[k] for k in region["sites"] if k in by_key and by_key[k]["id"] not in shown]
		shown |= {r["id"] for r in own}
		parts = [f'<li id="area-{n}" value="{n}"><strong>{esc(short(region["name"]))}</strong><br>{region_html(region)}']
		if region["places"]:
			parts.append(f'<div>Places: {places_text(region["places"])}</div>')
		if own:
			parts.append("<details><summary>Only one transmitter: " + (f"{len(own)} regions" if len(own) > 1 else "1 region") + "</summary><ul>"
				+ "".join(f"<li>{region_html(r)}</li>" for r in own) + "</ul></details>")
		rows.append("".join(parts) + "</li>")
	in_use = by_id.get(f"{cc.lower()}:{region_ids.IN_USE}")
	possible = by_id.get(f"{cc.lower()}:{region_ids.POSSIBLE}")
	rest = [r for r in regions if r["id"] not in shown and r not in (in_use, possible)]
	unsure = in_use or possible
	body = [f"<h1>Find your region: {esc(name)}</h1>",
		'<p>Tap your area on the map, or look for your town or area in the list. Then choose the region with <strong>exactly that name</strong> in '
		"the tuner configuration of your receiver. The names are those of our <code>terrestrial.xml</code>; "
		'<a href="../how-to-use.html">how to install it</a>.</p>',
		'<div id="search" hidden><label>Town or area: <input id="q" type="search" autocomplete="off"></label> <span id="found" role="status"></span></div>',
		svg(cc, name, country, areas)]
	if any(rid not in by_id for rid in country["areas"]):
		body.append("<p>A grey area without a number has no region of its own.</p>")
	body.append("<p>The map shows areas, not reception: near a border the transmitter of the other side can be the better one. The channels are those of "
		"all transmitters of an area, so no place receives them all.</p>")
	if unsure:
		body.append(f'<h2 id="unsure">Not sure?</h2>\n<p>This one works in the whole country; the scan only takes longer:</p>\n<p>{region_html(unsure)}</p>')
	body.append('<h2 id="areas">Areas</h2>\n<ol class="regions">\n' + "\n".join(rows) + "\n</ol>")
	if rest:
		body.append('<h2 id="others">Not on the map</h2>\n<ul class="regions">\n' + "\n".join(
			f"<li>{region_html(r)}" + (f'<div>Places: {places_text(r["places"])}</div>' if r["places"] else "") + "</li>"
			for r in sorted(rest, key=lambda r: folded(r["name"]))) + "\n</ul>")
	body.append(f'<p>Which source gives which line: <a href="../terrestrial/{cc.lower()}.html">Terrestrial: {esc(name)}</a>. Borders: Natural Earth, '
		"simplified; they can be some years old.</p>")
	body.append(f'<script src="{SCRIPT}"></script>')
	return "\n".join(body)


def countries(data, results):
	"""{country: (its map, its regions)} of the countries that get a page: with an outline for a region of the results."""
	from . import layout
	regions = Regions(data, region_ids.read_run(layout.find(results, "terrestrial-regions.json"))).by_country
	return {cc: (one, regions[cc]) for cc, one in shapes().items() if {r["id"] for r in regions.get(cc, ())} & set(one["areas"])}


def write(builder, maps):
	"""The pages, with builder (dvbgen/site.py Builder); maps: countries()."""
	from .site import country_name, page, table
	for cc, (one, regions) in maps.items():
		name = country_name(cc)
		builder.write(f"{FOLDER}/{cc.lower()}.html", page(f"Find your region: {name}", "../", country_page(cc, name, one, regions),
			about=f"Map of the terrestrial (DVB-T/T2) regions of {name} for enigma2 receivers: which region to choose for your town, with its channels."))
	every = {country_of(n.key) for n in builder.data.networks[TERRESTRIAL]}
	rows = [[f'<a href="{cc.lower()}.html">{esc(country_name(cc))}</a>', str(len({r["id"] for r in regions} & set(one["areas"])))]
		for cc, (one, regions) in sorted(maps.items(), key=lambda m: country_name(m[0]))]
	others = ", ".join(f'<a href="../terrestrial/{cc.lower()}.html">{esc(country_name(cc))}</a>'
		for cc in sorted(every - set(maps) - {NO_COUNTRY}, key=country_name))
	body = ("<h1>Find your terrestrial region</h1>\n<p>For television through an aerial (DVB-T and DVB-T2) your receiver asks for a region. Choose your "
		"country, then your area on the map or in the list.</p>\n"
		+ (table(["Country", "Areas on the map"], rows, numeric=(1,)) if rows else "<p>No maps in this version.</p>")
		+ (f'\n<h2 id="without">Countries without a map</h2>\n<p>We have no borders or places on a map for the regions of these countries yet. Their page has '
			f"the list of the regions; for most of them a region has the name of the transmitter.</p>\n<p>{others}</p>" if others else ""))
	builder.write(f"{FOLDER}/index.html", page("Find your terrestrial region", "../", body,
		about="Maps of the terrestrial (DVB-T/T2) regions per country for enigma2 receivers: find the region of your town."))
	if maps:
		shutil.copyfile(os.path.join(FILES, SCRIPT), os.path.join(builder.out, FOLDER, SCRIPT))
