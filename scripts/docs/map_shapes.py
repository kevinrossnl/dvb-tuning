#!/usr/bin/env python3
"""The outlines of the areas for the maps of the website: dvbgen/map/shapes.json, read by dvbgen/map_page.py.

	docs/map_shapes.py DIR

DIR has ne_10m_admin_1_states_provinces_lakes.shp and .dbf of Natural Earth (naturalearthdata.com, public domain), unpacked. The
conda-forge package cartopy_offlinedata has them too. The website never needs this script or the files: only run it to add a
country or for a new edition of Natural Earth.

What it does: per country of COUNTRIES it takes the areas (AREAS says which ones make a region of terrestrial.xml), puts the points
on a grid of SIZE steps in the Mercator projection, removes the borders inside an area and leaves out small islands. Both sides of
a border have the same points, so they still fit after that. Standard library only.
"""
import json
import math
import struct
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
	sys.path.insert(0, str(ROOT))

from dvbgen.map_page import FORMAT, SHAPES, mercator  # noqa: E402

NAME = "ne_10m_admin_1_states_provinces_lakes"
SIZE = 1000  # steps of the longest side of a country
ISLAND = 12  # an island of fewer square steps is left out when its area has a larger part
SMALL = 12  # an area of fewer steps wide and high gets a dot: else nobody can see or tap it
ABOUT = ("The outlines of the areas on the maps of the website (dvbgen/map_page.py), by region ID (dvbgen/region_ids.py). Made by "
	"scripts/docs/map_shapes.py from Natural Earth (naturalearthdata.com, public domain). Never edit it by hand.")

# The countries with a map -> where the areas come from: "iso": the region IDs have the code of Natural Earth
COUNTRIES = ("AT", "AU", "BY", "CO", "CZ", "DE", "ES", "FI", "HU", "ID", "LT", "NL", "NO", "PL", "RO", "SE", "SK", "ZA")
# {region ID: [codes of Natural Earth]}, for a region whose ID has another code, or that is more than one area there
AREAS = {
	"by:area:BY-MI": ["BY-MI", "BY-HM"],
	"co:area:CO-DC": ["CO-CUN/Bogota"],
	"co:area:CO-CUN": ["CO-CUN/Cundinamarca"],
	"au:area:AU-NSW": ["AU-NSW/New South Wales", "AU-X02~"],
	# Natural Earth has the letters of before
	**{f"cz:area:CZ-{new}": [f"CZ-{old}"] for new, old in {"10": "PR", "20": "ST", "31": "JC", "32": "PL", "41": "KA", "42": "US", "51": "LI",
		"52": "KR", "53": "PA", "63": "VY", "64": "JM", "71": "OL", "72": "ZL", "80": "MO"}.items()},
	**{f"pl:area:PL-{new}": [f"PL-{old}"] for new, old in {"02": "DS", "04": "KP", "06": "LU", "08": "LB", "10": "LD", "12": "MA", "14": "MZ",
		"16": "OP", "18": "PK", "20": "PD", "22": "PM", "24": "SL", "26": "SK", "28": "WN", "30": "WP", "32": "ZP"}.items()},
	# the cities with the rights of a county belong to the county around them
	**{f"hu:area:HU-{county}": [f"HU-{code}" for code in (county, *cities)] for county, cities in {"BA": ["PS"], "BE": ["BC"], "BK": ["KM"],
		"BZ": ["MI"], "CS": ["SD", "HV"], "FE": ["SF", "DU"], "GS": ["GY", "SN"], "HB": ["DE"], "HE": ["EG"], "JN": ["SK"], "KE": ["TB"],
		"NO": ["ST"], "PE": ["ED"], "SO": ["KV"], "SZ": ["NY"], "TO": ["SS"], "VA": ["SH"], "VE": ["VM"], "ZA": ["ZE", "NK"]}.items()},
	# the counties of 2024 from those of before 2018
	**{f"no:area:NO-{new}": [f"NO-{code}" for code in old] for new, old in {"31": ["01"], "32": ["02"], "33": ["06"], "34": ["04", "05"],
		"39": ["07"], "40": ["08"], "42": ["09", "10"], "46": ["12", "14"], "50": ["16", "17"], "55": ["19"], "56": ["20"]}.items()},
	**{f"es:mtdfp:{name}": [f"ES-{code}"] for name, code in {"acoruna": "C", "albacete": "AB", "alicantealacant": "A", "almeria": "AL",
		"arabaalava": "VI", "asturias": "O", "avila": "AV", "badajoz": "BA", "barcelona": "B", "bizkaia": "BI", "burgos": "BU", "caceres": "CC",
		"cadiz": "CA", "cantabria": "S", "castelloncastello": "CS", "ceuta": "CE", "ciudadreal": "CR", "cordoba": "CO", "cuenca": "CU",
		"gipuzkoa": "SS", "girona": "GI", "granada": "GR", "guadalajara": "GU", "huelva": "H", "huesca": "HU", "illesbalears": "PM", "jaen": "J",
		"larioja": "LO", "laspalmas": "GC", "leon": "LE", "lleida": "L", "lugo": "LU", "madrid": "M", "malaga": "MA", "melilla": "ML",
		"murcia": "MU", "navarra": "NA", "ourense": "OR", "palencia": "P", "pontevedra": "PO", "salamanca": "SA", "santacruzdetenerife": "TF",
		"segovia": "SG", "sevilla": "SE", "soria": "SO", "tarragona": "T", "teruel": "TE", "toledo": "TO", "valenciavalencia": "V",
		"valladolid": "VA", "zamora": "ZA", "zaragoza": "Z"}.items()},
	**{f"za:icasa:{name}": [f"ZA-{code}"] for name, code in {"easterncape": "EC", "freestate": "FS", "gauteng": "GT", "kwazulunatal": "NL",
		"limpopo": "LP", "mpumalanga": "MP", "northwest": "NW", "northerncape": "NC", "westerncape": "WC"}.items()},
}
SKIP = {"AU-X03~", "AU-X04~", "AU-NSW/Lord Howe Island", "CO-X01~", "NL-BQ1", "NL-BQ2", "NL-BQ3", "NO-21", "NO-X01~"}  # islands far away, without a region
LIMITS = {"NO": (0, 50, 40, 80), "ZA": (10, -36, 40, -20)}  # west, south, east, north: without Jan Mayen and the Prince Edward Islands
MOVED = {"ES-TF": (8.6, 5.4), "ES-GC": (8.6, 5.4)}  # degrees east and north: drawn in a frame, nearer than they are


# --- Natural Earth ---

def records(dbf):
	"""The rows of a .dbf (UTF-8) as {column: text}."""
	count, start, size = struct.unpack_from("<IHH", dbf, 4)
	columns, at = [], 1
	for i in range(32, start - 1, 32):
		if dbf[i] == 0x0D:
			break
		columns.append((dbf[i:i + 11].split(b"\0")[0].decode("ascii"), at, at + dbf[i + 16]))
		at += dbf[i + 16]
	for n in range(count):
		row = dbf[start + n * size:start + (n + 1) * size]
		yield {name: row[a:b].decode("utf-8", "replace").strip(" \0") for name, a, b in columns}


def polygons(shp):
	"""The rings of every record of a .shp with polygons: [[(longitude, latitude), ...], ...]."""
	at = 100
	while at < len(shp):
		length = struct.unpack_from(">I", shp, at + 4)[0] * 2
		body, at = at + 8, at + 8 + length
		kind = struct.unpack_from("<I", shp, body)[0]
		if kind == 0:
			yield []
			continue
		if kind not in (5, 15):
			raise ValueError(f"shape type {kind} is no polygon")
		parts, points = struct.unpack_from("<II", shp, body + 36)
		starts = (*struct.unpack_from(f"<{parts}I", shp, body + 44), points)
		flat = struct.unpack_from(f"<{points * 2}d", shp, body + 44 + parts * 4)
		yield [[(flat[i * 2], flat[i * 2 + 1]) for i in range(a, b)] for a, b in zip(starts, starts[1:])]


def natural_earth(folder):
	"""{country: {code: rings}}; an area whose code is not the only one in its country is there as "<code>/<name>" too."""
	rows = records((Path(folder) / f"{NAME}.dbf").read_bytes())
	out = defaultdict(dict)
	for row, rings in zip(rows, polygons((Path(folder) / f"{NAME}.shp").read_bytes())):
		cc, code = row["iso_a2"], row["iso_3166_2"]
		if cc in COUNTRIES:
			west, south, east, north = LIMITS.get(cc, (-180, -90, 180, 90))
			rings = [ring for ring in rings if all(west <= x <= east and south <= y <= north for x, y in ring)]
			east, north = MOVED.get(code, (0, 0))
			rings = [[(x + east, y + north) for x, y in ring] for ring in rings]
			out[cc][f"{code}/{row['name']}"] = rings
	return out


# --- outlines ---

def area_of(ring):
	return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1])) / 2


def outline(rings):
	"""The rings (points on the grid) as one outline: a border that two of them share is gone."""
	edges = defaultdict(int)
	for ring in rings:
		points = [p for i, p in enumerate(ring) if p != ring[i - 1]]
		for a, b in zip(points, points[1:] + points[:1]):
			if a == b:
				continue
			if edges[(b, a)]:
				edges[(b, a)] -= 1
			else:
				edges[(a, b)] += 1
	after = defaultdict(list)
	for (a, b), n in sorted(edges.items()):
		after[a] += [b] * n
	out = []
	for start in sorted(after):
		while after[start]:
			ring, at = [], start
			while after[at]:
				ring.append(at)
				at = after[at].pop()
				if at in ring:  # a loop: a ring of its own
					cut = ring.index(at)
					out.append(straight(ring[cut:]))
					ring = ring[:cut]
	return [ring for ring in out if len(ring) > 2]


def straight(ring):
	"""The ring without the points in the middle of a straight line."""
	out = []
	for i, (x, y) in enumerate(ring):
		(x0, y0), (x1, y1) = ring[i - 1], ring[(i + 1) % len(ring)]
		if (x - x0) * (y1 - y) != (y - y0) * (x1 - x):
			out.append((x, y))
	return out


def large(rings):
	"""The rings without the small islands and holes; the largest always stays."""
	rings = sorted(rings, key=lambda r: (-abs(area_of(r)), r))
	return rings[:1] + [r for r in rings[1:] if abs(area_of(r)) >= ISLAND]


def middle(rings):
	"""A point well inside the largest ring and outside the holes, for the number of the area."""
	xs, ys = [p[0] for p in rings[0]], [p[1] for p in rings[0]]
	edges = [edge for ring in rings for edge in zip(ring, ring[1:] + ring[:1])]

	def room(x, y):
		inside = False
		near = math.inf
		for (x1, y1), (x2, y2) in edges:
			if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
				inside = not inside
			dx, dy = x2 - x1, y2 - y1
			t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
			near = min(near, math.hypot(x - x1 - t * dx, y - y1 - t * dy))
		return near if inside else -near
	steps = 24
	points = [(min(xs) + (max(xs) - min(xs)) * i / steps, min(ys) + (max(ys) - min(ys)) * j / steps)
		for i in range(1, steps) for j in range(1, steps)]
	x, y = max(points, key=lambda p: (room(*p), p))
	return [round(x), round(y)]


def path(rings):
	"""The rings as the d of an SVG path, relative steps."""
	out = []
	for ring in rings:
		x, y = ring[0]
		text = f"M{x} {y}l"
		steps = []
		for nx, ny in ring[1:]:
			steps.append(f"{nx - x} {ny - y}")
			x, y = nx, ny
		out.append(text + " ".join(steps).replace(" -", "-") + "z")
	return "".join(out)


def country(cc, areas):
	"""The map of a country: {"size", "west", "north", "scale", "areas": {region ID: {"path", "at", "dot"}}, "rest", "frame"}."""
	areas = {name: rings for name, rings in areas.items() if name not in SKIP and name.split("/")[0] not in SKIP}
	regions, used = {}, set()
	special = {rid: codes for rid, codes in AREAS.items() if rid.startswith(cc.lower() + ":")}
	taken = {code for codes in special.values() for code in codes}
	for rid, codes in special.items():
		names = [n for n in areas if n in codes or n.split("/")[0] in codes]
		if len(names) < len(codes):
			raise ValueError(f"{rid}: Natural Earth does not have all of {', '.join(codes)}")
		regions[rid] = names
		used.update(names)
	for name in areas:
		code = name.split("/")[0]
		if name not in used and code not in taken:
			regions.setdefault(f"{cc.lower()}:area:{code}", []).append(name)
	points = [mercator(*p) for rings in areas.values() for ring in rings for p in ring]
	west, east = min(x for x, _ in points), max(x for x, _ in points)
	south, north = min(y for _, y in points), max(y for _, y in points)
	scale = SIZE / max(east - west, north - south)

	def grid(point):
		x, y = mercator(*point)
		return round((x - west) * scale), round((north - y) * scale)
	out = {"size": [round((east - west) * scale), round((north - south) * scale)], "west": round(west, 6), "north": round(north, 6),
		"scale": round(scale, 6), "areas": {}}
	for rid, names in sorted(regions.items()):
		rings = large(outline([[grid(p) for p in ring] for n in names for ring in areas[n]]))
		if not rings or not rings[0]:
			raise ValueError(f"{rid}: nothing left on the grid")
		wide, high = (max(p[i] for p in rings[0]) - min(p[i] for p in rings[0]) for i in (0, 1))
		out["areas"][rid] = {"path": path(rings), "at": middle(rings), **({"dot": True} if max(wide, high) < SMALL else {})}
	moved = [grid(p) for name, rings in areas.items() if name.split("/")[0] in MOVED for ring in rings for p in ring]
	if moved:
		xs, ys = [x for x, _ in moved], [y for _, y in moved]
		out["frame"] = [min(xs) - 10, min(ys) - 10, max(xs) - min(xs) + 20, max(ys) - min(ys) + 20]
	return out


def main(argv):
	if len(argv) != 1:
		sys.exit(__doc__)
	found = natural_earth(argv[0])
	data = {"about": ABOUT, "format": FORMAT, "countries": {cc: country(cc, found[cc]) for cc in COUNTRIES}}
	lines = [f'"about": {json.dumps(ABOUT)}', f'"format": {FORMAT}']
	maps = []
	for cc, one in data["countries"].items():
		areas = ",\n".join(f"\t\t\t{json.dumps(rid)}: {json.dumps(a)}" for rid, a in one["areas"].items())
		head = ", ".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in one.items() if k != "areas")
		maps.append(f'\t\t"{cc}": {{{head}, "areas": {{\n{areas}\n\t\t}}}}')
	text = "{\n\t" + ",\n\t".join(lines) + ',\n\t"countries": {\n' + ",\n".join(maps) + "\n\t}\n}\n"
	if json.loads(text) != data:
		raise ValueError("the text is not the data")
	Path(SHAPES).write_text(text, encoding="utf-8")
	print(f"{SHAPES}: {len(maps)} countries, {len(text)} bytes")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
