"""The readable pages of the channel plans, for curated_md.py: curated/terrestrial/<cc>-channel-plan.md, the overview
channel-plans.md and curated/atsc/plan.md.

A page answers "why do I not find this channel?": the channel and the frequency per area, whether it is in use or planned,
and where that is from. What a file means is not worked out here: the parser of its feed (dvbgen/official/parsers/) reads it,
and the page shows the lines of that feed, so the frequency (the channel plan of the country, dvbgen/official/channelplan.py)
and the status are those of the lists. A file without a parser of its own is read as the common structure (_nationalplan.py),
so a new country needs no change here. Every line of the parser must be on the page and every field of the file must be
known: anything else is an error, never a page that leaves something out.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _path in (str(ROOT), str(Path(__file__).resolve().parent)):
	if _path not in sys.path:
		sys.path.insert(0, _path)

from markdown_text import NONE, anchor, dates, esc, generated, host, jump, link, notes, page, prose, table  # noqa: E402

from dvbgen import countries  # noqa: E402
from dvbgen.networks import scan_list_name  # noqa: E402
from dvbgen.official import channelplan, registry  # noqa: E402
from dvbgen.official.common import SYSTEM_DVB_T, SYSTEM_DVB_T2, Stats  # noqa: E402
from dvbgen.official.network_feed import clean_name  # noqa: E402
from dvbgen.official.parsers import _nationalplan, terrestrial_it_agcom  # noqa: E402
from dvbgen.sources import atsc  # noqa: E402

SCRIPT = "scripts/docs/curated_md.py"
FOLDER = ROOT / "curated" / "terrestrial"
SUFFIX = "-channel-plan.json"
OVERVIEW = FOLDER / "channel-plans.md"
ATSC_PLAN = ROOT / "curated" / "atsc" / "plan.json"
SYSTEMS = {SYSTEM_DVB_T: "DVB-T", SYSTEM_DVB_T2: "DVB-T2"}
BANDWIDTHS = {code: f"{khz // 1000} MHz" for khz, code in channelplan.BANDWIDTH.items()}
BASIS = {
	"plan": ("official plan", "an official plan, no measurement: a channel can be in the plan and not be on the air"),
	"operator": ("list of the operator", "a list of the network operator or broadcaster itself, no measurement"),
	"measurement": ("measurement", "received off the air"),
	None: ("not stated", "not stated; no measurement"),
}
# The fields of the common structure this module shows (schemas/channel-plan.schema.json has the same ones).
FIELDS = {"about", "format", "country", "name", "system", "checked", "sources", "planned_note", "scan_list", "channels", "rows", "areas"}
ROW_FIELDS = {"official", "multiplexes", "sites"}  # rows: how the document names the parts of a list for a whole country
AREA_FIELDS = {"name", "number", "zone", "official", "area", "region", "places", "channels", "planned", "multiplexes", "sites", "final",
	"first_phase", "systems", "note"}
SITE_FIELDS = {"number", "name", "official", "planned", "note"}  # and one capital letter per multiplex


class Plan:
	"""One file: its data and the lines its parser makes of it."""

	def __init__(self, path):
		self.path = Path(path)
		self.data = json.loads(self.path.read_text(encoding="utf-8"))
		self.cc = self.path.name[:-len(SUFFIX)].upper()
		self.country = countries.plugin.name(self.cc)
		file = f"curated/terrestrial/{self.path.name}"
		self.feed = next((m.FEED for m in registry.modules() if getattr(m, "FILE", None) == file), None)
		self.basis = self.feed.basis if self.feed else None
		stats = Stats()
		text = json.dumps(self.data)
		used = self.feed.parse(text, stats) if self.feed else _nationalplan.parse(text, stats, self.cc)
		raster = channelplan.plan_of(self.cc)
		self.lines = defaultdict(dict)  # region -> {channel: (kHz, system, planned)}
		self.bandwidths = set()
		for line in used + stats.rest:
			if line.name == scan_list_name(self.cc):
				continue
			self.lines[line.name][raster.channel(line.frequency)] = (line.frequency, line.values.get("system"), line.status == "planned")
			self.bandwidths.add(line.values["bandwidth"])
		self.offset = {f - raster.frequency(c) for cs in self.lines.values() for c, (f, _, _) in cs.items()}  # kHz beside the raster
		self.shown = set()

	def error(self, text):
		return ValueError(f"{self.path.name}: {text}; scripts/docs/channel_plans_md.py and schemas/channel-plan.schema.json must know every field")

	def known(self, found, fields, where):
		if set(found) - fields:
			raise self.error(f"{where}: unknown {', '.join(sorted(set(found) - fields))}")

	def frequencies(self, planned=False):
		"""[(channel, kHz)] of every channel in use or assigned anywhere (planned: of those that are only planned), by frequency."""
		used = {c: khz for cs in self.lines.values() for c, (khz, _, later) in cs.items() if not later}
		later = {c: khz for cs in self.lines.values() for c, (khz, _, _) in cs.items() if c not in used}
		return sorted((later if planned else used).items(), key=lambda x: x[1])

	def cell(self, region, channel):
		""""36 (594)" of a channel in a region, a planned one with that word. ValueError when the parser has no such line."""
		if channel is None:
			return NONE
		region = clean_name(region)
		if channel not in self.lines.get(region, {}):
			raise self.error(f"channel {channel} of {region} is not in the lines of the parser")
		self.shown.add((region, channel))
		khz, _, planned = self.lines[region][channel]
		return f"{channel} ({mhz(khz)})" + (", planned" if planned else "")

	def cells(self, region, channels):
		return ", ".join(self.cell(region, c) for c in channels)

	def check_all_shown(self):
		missing = sorted((r, str(c)) for r, cs in self.lines.items() for c in cs if (r, c) not in self.shown)
		if missing:
			raise self.error("not on the page: " + ", ".join(f"channel {c} of {r}" for r, c in missing[:5]))

	@property
	def about(self):
		"""(what the file has in half a sentence, the rest of the text for maintainers)."""
		text = self.data["about"].split(": ", 1)[-1]
		first, found, rest = text.partition(" (dvbgen/")
		if not found:
			return text.split(". ")[0].rstrip("."), ""
		for tail in ("entered by hand", "taken from the PDF"):
			first = first.removesuffix(tail)
		return first.rstrip(" ,"), rest.partition(")")[2].lstrip(". ")

	@property
	def checked(self):
		days = sorted({t.get("checked") or "" for t in self.data["tables"]} - {""}) if "tables" in self.data else [self.data["checked"]]
		return dates(days[0]) + (f" to {dates(days[-1])}" if len(days) > 1 else "") if days else "not yet"

	@property
	def system(self):
		found = {system for cs in self.lines.values() for _, system, _ in cs.values()}
		return " and ".join(SYSTEMS[s] for s in sorted(found - {None})) or "DVB-T or DVB-T2"

	def source(self):
		"""The link of the overview: the source as its feed names it, else the first address of the file."""
		if self.feed:
			return link(self.feed.title.replace(" (entered by hand)", "").replace("; entered by hand", ""), self.feed.page)
		name, url = next(iter(self.sources()), (NONE, ""))
		return link(name, url)

	def sources(self):
		"""[(what it is, address or "")]."""
		found = self.data.get("sources", self.data.get("documents"))
		if isinstance(found, list):
			return [(host(u), u) for u in found]
		out = []
		for name, urls in (found or {}).items():
			for url in urls if isinstance(urls, list) else [urls]:
				out.append((name, url) if url.startswith("https://") else (f"{url}, {name}", ""))
		return out


def mhz(khz):
	return f"{khz / 1000:.3f}".rstrip("0").rstrip(".")


# --- the tables per structure: -> the lines under the facts ---------------------------------------------------------------

def _in_source(entry):
	"""How the source names it, to look it up there."""
	return ", ".join(esc(entry[k]) for k in ("number", "official") if entry.get(k))


def _multiplex(name):
	return f"Multiplex {name}" if name.isdigit() else name[:1].upper() + name[1:]


def _area_table(plan, areas, group=""):
	"""One row per area. The channels per multiplex when the file has them, else in one column."""
	names = list(dict.fromkeys(n for a in areas for n in [*a.get("multiplexes", {}), *a.get("final", {})]))
	rows = []
	for a in areas:
		name = a["name"][:-len(group) - 3] if group and a["name"].endswith(f" ({group})") else a["name"]
		own = {n: [a["multiplexes"][n]] for n in a.get("multiplexes", {})}
		own.update(a.get("final", {}))
		placed = {c for cs in own.values() for c in cs} | {p["channel"] for p in a.get("first_phase", [])}
		rows.append([esc(name), esc(", ".join(a.get("places", []))), *(plan.cells(a["name"], own.get(n, [])) for n in names),
			plan.cells(a["name"], [c for c in a["channels"] if c not in placed]), plan.cells(a["name"], a.get("planned", [])).replace(", planned", ""), _in_source(a)])
	out = table(["Area", "Covers", *map(_multiplex, names), "Other channels" if names else "Channels", "Planned", "In the source"], rows)
	first = [[esc(a["name"]), p["multiplex"], plan.cell(a["name"], p["channel"]), esc(", ".join(p["sites"]))] for a in areas for p in a.get("first_phase", [])]
	if first:
		out += ["", "### Sites that start on another channel", "", *table(["Area", "Multiplex", "Channel", "Sites"], first)]
	return out + _notes((a["name"], "; ".join(filter(None, [*(f"{system} on {', '.join(map(str, cs))}" for system, cs in a.get("systems", {}).items()),
		a.get("note")]))) for a in areas)


def _notes(items):
	found = notes((n, t) for n, t in items if t)
	return ["", "Notes:", "", *found] if found else []


def _site_table(plan, area):
	"""The sites of one area, a column per multiplex."""
	letters = sorted({k for s in area["sites"] for k in s if k not in SITE_FIELDS})
	if any(len(k) != 1 or not k.isupper() for k in letters):
		raise plan.error(f"{area['name']}: unknown {', '.join(letters)}")
	rows = []
	for s in area["sites"]:
		cells = [plan.cell(area["name"], s.get(k)).replace(", planned", "") for k in letters]
		rows.append([esc(s["name"]), *cells, "planned" if s.get("planned") else "in the plan" if plan.basis == "plan" else "in use", _in_source(s)])
	return table(["Site", *(f"MUX {k}" for k in letters), "Status", "In the source"], rows) + _notes((s["name"], s.get("note")) for s in area["sites"])


def _common(plan):
	data = plan.data
	plan.known(data, FIELDS, "the file")
	if "channels" in data:
		out = ["## Channels", "", *table(["Channel", "Frequency (MHz)"], [[c, mhz(plan.lines[clean_name(data["name"])][c][0])] for c in data["channels"]
			if plan.cell(data["name"], c)])]
		for row in data.get("rows", []):
			plan.known(row, ROW_FIELDS, row.get("official"))
		if data.get("rows"):
			names = list(dict.fromkeys(n for row in data["rows"] for n in row["multiplexes"]))
			out += ["", "## In the document", "", *table(["Part", *map(_multiplex, names), "Sites"], [[esc(row["official"]),
				*(plan.cell(data["name"], row["multiplexes"].get(n)) for n in names), esc(", ".join(row["sites"]))] for row in data["rows"]])]
		return out
	for a in data["areas"]:
		plan.known(a, AREA_FIELDS, a.get("name"))
	if any("sites" in a for a in data["areas"]):
		heads = [(f"Zone {a['zone']}: {a['name']}" if "zone" in a else a["name"], a) for a in data["areas"]]
		out = [jump(h for h, _ in heads)]
		for head, a in heads:
			out += ["", f"## {esc(head)}", "", *(_site_table(plan, a) if a.get("sites") else _area_table(plan, [a]))]
		return out
	groups = defaultdict(list)
	for a in data["areas"]:
		groups[a.get("area") or a.get("region") or ""].append(a)
	if set(groups) == {""}:
		return ["## Channels per area", "", *_area_table(plan, data["areas"])]
	heads = sorted(groups, key=lambda g: (not g, g))
	out = [jump(h or "Other areas" for h in heads)]
	for h in heads:
		out += ["", f"## {esc(h or 'Other areas')}", "", *_area_table(plan, groups[h], h)]
	return out


def _croatia(plan):
	networks = list(dict.fromkeys(n for r in plan.data["regions"] for n in r["channels"]))
	rows = [[esc(r["name"]), esc(r["counties"]), *(plan.cell(r["name"], r["channels"][n]) if n in r["channels"] else "" for n in networks)] for r in plan.data["regions"]]
	return ["## Channels per region", "", *table(["Region", "Covers", *map(_multiplex, networks)], rows),
		*_notes((r["name"], r.get("source")) for r in plan.data["regions"])]


def _slovenia(plan):
	rows = [[esc(a["name"]), plan.cell(a["name"], a["main"]), plan.cells(a["name"], a["relays"])] for a in plan.data["areas"]]
	return [f"## Channels of multiplex {esc(plan.data['multiplex'])} per area", "", *table(["Area", "Main transmitters", "Small transmitters"], rows)]


def _france(plan):
	from dvbgen.official.parsers import terrestrial_fr_arcom as fr
	sites = {s["code"]: s for s in plan.data["sites"]}
	rows, found = [], []
	for r in plan.data["regions"]:
		found.append((r["name"], r.get("note")))
		for code in r["sites"]:
			s = sites[code]
			found.append((s["name"], s.get("note")))
			rows.append([esc(s["name"]), esc(r["name"]), *(plan.cell(r["name"], s["channels"][n]) if n in s["channels"] else "" for n in fr.NETWORKS),
				esc(code), dates(s["document"])])
	return ["## Channels per site", "", f"{fr.UHD} is DVB-T2, the other networks are DVB-T. The region is the name of the list in terrestrial.xml.", "",
		*table(["Site", "Region", *map(_multiplex, fr.NETWORKS), "Code", "Plan of"], rows), *_notes(found)]


def _italy(plan):
	it, data = terrestrial_it_agcom, plan.data
	out = [jump(t["area"] for t in data["tables"])]
	if data.get("not_in_tables"):
		out += _notes((it.PROVINCES[p], why) for p, why in data["not_in_tables"].items())
	for t in data["tables"]:
		second, split = t.get("second_level") or {}, len(t["groups"]) > 1
		out += ["", f"## {esc(t['area'])}", "", f"Decision {link(t['document'], data['documents'][t['document']])}, page {t['page']}; "
			+ (f"checked {dates(t['checked'])}." if t["checked"] else "not compared with the document yet, so in no list.")]
		if second:
			out[-1] += (f" Second level: decision {link(second['document'], data['documents'][second['document']])}, page {second['page']}; "
				+ (f"checked {dates(second['checked'])}." if second["checked"] else "not compared yet, so in no list."))
		names = [it.region_name(t["area"], g["provinces"], split) for g in t["groups"]]

		def show(name, channel, checked=t["checked"]):
			return plan.cell(name, channel) if checked else str(channel or NONE)
		rows = []
		for n in t["groups"][0]["national"]:
			rows.append([f"National {n}", *(show(name, g["national"][n]) + (f" {g['system'][n]}" if n in g.get("system", {}) else "") for name, g in zip(names, t["groups"]))])
		for n in dict.fromkeys(n for g in t["groups"] for n in g["local"]):
			rows.append([f"Local {n}", *(show(name, g["local"][n]) if n in g["local"] else "" for name, g in zip(names, t["groups"]))])
		for n, network in second.get("networks", {}).items():
			cells = []
			for name, g in zip(names, t["groups"]):
				inside = [p for p in g["provinces"] if p in network["provinces"]]
				only = "" if len(inside) == len(g["provinces"]) else ", only in " + ", ".join(it.PROVINCES[p] for p in inside)
				cells.append(show(name, network["channel"], t["checked"] and second["checked"]) + only if inside else "")
			rows.append([f"Local, second level {n}", *cells])
		out += ["", *table(["Network", *(esc(", ".join(it.PROVINCES[p] for p in g["provinces"])) for g in t["groups"])], rows)]
		found = [(t["area"], t.get("note")), ("Second level", second.get("note"))]
		for name, g in zip(names, t["groups"]):
			found += [(s["site"], f"network {s['network']} is on channel {show(name, s['channel'])} here") for s in g.get("sites", [])]
		out += _notes(found)
	return out


STRUCTURES = {"HR": _croatia, "SI": _slovenia, "FR": _france, "IT": _italy}  # the others: _common


# --- the pages ------------------------------------------------------------------------------------------------------------

def _facts(plan):
	size = len(plan.lines)
	used, later = [c for c, _ in plan.frequencies()], [c for c, _ in plan.frequencies(planned=True)]
	unknown = any(system is None for cs in plan.lines.values() for _, system, _ in cs.values())
	rows = [["Areas", f"{size} in this source" if size > 1 else "one list for the whole country"],
		["Channels", (f"{len(used)}: from {used[0]} to {used[-1]}" if len(used) > 1 else str(used[0]) if used else "none in use yet")
			+ (f"; only planned: {', '.join(map(str, later))}" if later else "")],
		["System", plan.system + (" (the source does not say which one: let the receiver try both)" if plan.system == "DVB-T or DVB-T2" else
			"; both, or not known, for some channels" if unknown else "")],
		["Channel width", " and ".join(BANDWIDTHS[b] for b in sorted(plan.bandwidths))],
		["Kind of source", BASIS[plan.basis][1]],
		["Last checked", f"{plan.checked}, by a maintainer, against the source"],
		["Sources", "<br>".join(link(name, url) if url else esc(name) for name, url in plan.sources())]]
	if plan.feed and plan.feed.page not in {u for _, u in plan.sources()}:
		rows[-1][1] = plan.source() + "<br>" + rows[-1][1]
	return table(["", ""], rows)


def render(plan):
	"""The page of one country."""
	what, more = plan.about
	body = STRUCTURES.get(plan.cc, _common)(plan)
	plan.check_all_shown()
	planned = any(p for cs in plan.lines.values() for _, _, p in cs.values())
	first = "Look for your area" if len(plan.lines) > 1 else "Look at the channels"
	used = plan.frequencies()
	example, khz = (used or plan.frequencies(planned=True))[0]
	offset = f", with the {' or '.join(map(str, sorted(plan.offset)))} kHz the lists add in this country" if plan.offset != {0} else ""
	text = [f"**Is a channel missing?** {first} below and search that channel by hand. \"{example} ({mhz(khz)})\" is channel {example}, "
		f"{mhz(khz)} MHz (the centre frequency{offset})."]
	if planned:
		note = plan.data.get("planned_note") or "the rights of use are still to be assigned"
		text.append(f"A *planned* channel is still to come and is in no list ({prose(note)}).")
	if plan.data.get("scan_list"):
		low, high = plan.data["scan_list"]
		raster = channelplan.plan_of(plan.cc)
		text.append(f"This source does not have every channel in use: scan channels {low} to {high} ({mhz(raster.frequency(low))} to {mhz(raster.frequency(high))} MHz) when your area gives nothing.")
	out = [f"# {esc(plan.country)}: television channels", "", generated([plan.path.name], SCRIPT), "", f"{esc(what[:1].upper() + what[1:])}.", "",
		" ".join(text), "", *_facts(plan), "", *body]
	if len(plan.lines) > 1 and used:
		out += ["", "## Every channel of this source", "", "For when you do not know your area: " + ", ".join(f"{c} ({mhz(k)})" for c, k in used) + "."]
	if more:
		out += ["", "## Notes of the maintainers", "", prose(more)]
	return page([*out, "", "All countries: [channel-plans.md](channel-plans.md)."])


def render_overview(plans):
	rows = [[f"[{esc(p.country)}]({p.path.stem}.md)", esc(p.about[0]), len(p.lines), p.system, BASIS[p.basis][0], p.checked, p.source()]
		for p in sorted(plans, key=lambda p: p.country)]
	areas = json.loads(ATSC_PLAN.read_text(encoding="utf-8"))["countries"]
	return page(["# Television channels per country", "",
		f"Generated from the `<country>{SUFFIX}` files in this folder by `{SCRIPT}`: edit the JSON, never this page.", "",
		"**Is a channel missing after a scan?** Open your country: its page has the channel and the frequency per area, whether it is in use or planned, and the source.", "",
		f"{len(rows)} countries, entered by hand because no program may or can read their source. Every other country gets its channels from the "
		"[official lists that are read automatically](../../docs/sources/cables-terrestrial-feeds.md#terrestrial) or from the open lists.", "",
		*table(["Country", "What it has", "Areas", "System", "Kind of source", "Checked", "Source"], rows, right=(2,)), "",
		"A plan or a list is no measurement: a channel can be in it and not be on the air.", "",
		"With ATSC (6 MHz channels), all in [one page](../atsc/plan.md): " + ", ".join(sorted(esc(countries.plugin.name(cc)) for cc in areas)) + "."])


def render_atsc(data):
	plan = atsc.check(data)
	order = sorted(plan, key=countries.plugin.name)
	rows = [[f"[{esc(countries.plugin.name(cc))}](#{anchor(countries.plugin.name(cc))})", ", ".join(f"{a} to {b}" for a, b in data["countries"][cc]["channels"]),
		len(plan[cc]), dates(data["countries"][cc]["checked"])] for cc in order]
	out = ["# Television channels per country with ATSC", "", generated([ATSC_PLAN.name], SCRIPT), "",
		"**Is a channel missing after a scan?** Look in the last table whether television may use that channel in your country, and search it by hand. The lists "
		"have every channel television may use, not the ones in use at one place; the scan finds those out.", "",
		*table(["Country", "Channels", "Number", "Checked"], rows, right=(2,)), "", "All channels are 6 MHz wide, ATSC 1.0 with 8VSB. ATSC 3.0 is not in the lists."]
	for cc in order:
		e = data["countries"][cc]
		out += ["", f"## {esc(countries.plugin.name(cc))}", "", f"{prose(e['reference'])}: {link(host(e['url']), e['url'])}."] + (["", prose(e["note"])] if e.get("note") else [])
	channels = sorted({c for cs in plan.values() for c in cs})
	out += ["", "## Channel numbers and frequencies", "", *table(["Channel", "MHz", *(esc(countries.plugin.name(cc)) for cc in order)],
		[[c, mhz(atsc.centre(c) // 1000), *("yes" if c in plan[cc] else NONE for cc in order)] for c in channels], right=(0, 1))]
	return page(out)


def pages():
	"""{path: text} of every page of the channel plans."""
	plans = [Plan(p) for p in sorted(FOLDER.glob("*" + SUFFIX))]
	out = {p.path.with_suffix(".md"): render(p) for p in plans}
	out[OVERVIEW] = render_overview(plans)
	out[ATSC_PLAN.with_suffix(".md")] = render_atsc(json.loads(ATSC_PLAN.read_text(encoding="utf-8")))
	return out
