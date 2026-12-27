"""Italy, terrestrial: the national frequency plan (PNAF) of AGCOM, the regulator, kept by hand in
curated/terrestrial/it-channel-plan.json: per area and group of provinces the channel of the national networks 1 to 11
and of the local networks of the first level. Annex 1 of decision 162/20/CONS (2020), with the areas whose table was
replaced later ("replaced" in the file: 43/22/CONS, 253/22/CONS).

It is a plan, not a measurement: a channel can be planned and not be on air. National network 12 was never assigned, decision
145/25/CONS took it out of the plan, and it is refused in the file. The local networks of the second level (planned per province)
are in the file for the three areas of decision 93/26/CONS ("second_level" of the table: channel and provinces); the region of a
group has the networks of all its provinces, also one that is planned in a part of them. A network whose rights of use are still to be
assigned has "planned": true: it goes to the feed with that status (dvbgen/status.py) and is in no list. Footnotes of a table
that give a single site another channel are "sites" of the group ("network": "4", or "local 4b-3" for a local network):
that channel is added to the region. The local networks of the tables 4a and 4b (Trento, Bolzano) are "4a-1" and so on.
The provinces of Sardinia are those of the plan (Ogliastra, Olbia-Tempio, Carbonia-Iglesias, Medio Campidano).

A table counts only when somebody compared every value with the PDF itself ("checked": the day). check() refuses what can
not be right: a table from a decision that was replaced, a missing or unknown network, a channel twice in one group or
outside 21-48, a province that is no province or is in two groups.

One network per group of provinces: "Umbria" for an area with one group, "Lazio: Rieti, Frosinone" for a part of an
area. 8 MHz. The plan does not say DVB-T or DVB-T2, so the system is auto unless the file names it for a network
("system"). Nothing is fetched (FEED.maintainers; docs/sources/cables-terrestrial-by-hand.md, "IT").
"""
import json

from ..common import MB, SYSTEM_DVB_T, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, left_out, terrestrial_values
from ..network_feed import Line, clean_name

COUNTRY = "IT"
PLANNED = "planned: its rights of use are still to be assigned"
FILE = "curated/terrestrial/it-channel-plan.json"
PAGE = "https://www.agcom.it/sites/default/files/migration/attachment/Allegato%205-5-2020.pdf"
FORMAT = 1
NATIONAL = range(1, 12)
CHANNELS = range(21, 49)  # UHF below 694 MHz
SYSTEMS = {"DVB-T": SYSTEM_DVB_T, "DVB-T2": SYSTEM_DVB_T2}
PROVINCES = {
	"AG": "Agrigento", "AL": "Alessandria", "AN": "Ancona", "AO": "Aosta", "AP": "Ascoli Piceno", "AQ": "L'Aquila", "AR": "Arezzo",
	"AT": "Asti", "AV": "Avellino", "BA": "Bari", "BG": "Bergamo", "BI": "Biella", "BL": "Belluno", "BN": "Benevento",
	"BO": "Bologna", "BR": "Brindisi", "BS": "Brescia", "BT": "Barletta-Andria-Trani", "BZ": "Bolzano", "CA": "Cagliari",
	"CB": "Campobasso", "CE": "Caserta", "CH": "Chieti", "CI": "Carbonia-Iglesias", "CL": "Caltanissetta", "CN": "Cuneo", "CO": "Como", "CR": "Cremona",
	"CS": "Cosenza", "CT": "Catania", "CZ": "Catanzaro", "EN": "Enna", "FC": "Forlì-Cesena", "FE": "Ferrara", "FG": "Foggia",
	"FI": "Firenze", "FM": "Fermo", "FR": "Frosinone", "GE": "Genova", "GO": "Gorizia", "GR": "Grosseto", "IM": "Imperia",
	"IS": "Isernia", "KR": "Crotone", "LC": "Lecco", "LE": "Lecce", "LI": "Livorno", "LO": "Lodi", "LT": "Latina", "LU": "Lucca",
	"MB": "Monza e Brianza", "MC": "Macerata", "ME": "Messina", "MI": "Milano", "MN": "Mantova", "MO": "Modena",
	"MS": "Massa-Carrara", "MT": "Matera", "NA": "Napoli", "NO": "Novara", "NU": "Nuoro", "OG": "Ogliastra", "OR": "Oristano",
	"OT": "Olbia-Tempio", "PA": "Palermo",
	"PC": "Piacenza", "PD": "Padova", "PE": "Pescara", "PG": "Perugia", "PI": "Pisa", "PN": "Pordenone", "PO": "Prato",
	"PR": "Parma", "PT": "Pistoia", "PU": "Pesaro e Urbino", "PV": "Pavia", "PZ": "Potenza", "RA": "Ravenna",
	"RC": "Reggio Calabria", "RE": "Reggio Emilia", "RG": "Ragusa", "RI": "Rieti", "RM": "Roma", "RN": "Rimini", "RO": "Rovigo",
	"SA": "Salerno", "SI": "Siena", "SO": "Sondrio", "SP": "La Spezia", "SR": "Siracusa", "SS": "Sassari",
	"SV": "Savona", "TA": "Taranto", "TE": "Teramo", "TN": "Trento", "TO": "Torino", "TP": "Trapani", "TR": "Terni",
	"TS": "Trieste", "TV": "Treviso", "UD": "Udine", "VA": "Varese", "VB": "Verbano-Cusio-Ossola", "VC": "Vercelli",
	"VE": "Venezia", "VI": "Vicenza", "VR": "Verona", "VS": "Medio Campidano", "VT": "Viterbo", "VV": "Vibo Valentia"}


NAME_LENGTH = 46  # OpenATV shows no more of a region in the scan screen


def region_name(area, provinces, split):
	"""'Umbria', or for a part of an area 'Lazio: Rieti, Frosinone'. A name that is too long for the scan screen has the codes of the
	provinces, as on the number plates: 'Toscana: GR, LI, LU, MS, PI'."""
	if not split:
		return area
	name = f"{area}: {', '.join(PROVINCES[p] for p in provinces)}"
	return name if len(name) <= NAME_LENGTH else f"{area}: {', '.join(provinces)}"


def _check_group(area, group, seen):
	where = f"{area} {'-'.join(group['provinces'])}"
	for p in group["provinces"]:
		if p not in PROVINCES:
			raise ValueError(f"{area}: {p} is no province")
		if p in seen:
			raise ValueError(f"{area}: the province {p} is there twice")
		seen.add(p)
	if set(group["national"]) != {str(n) for n in NATIONAL}:
		raise ValueError(f"{where}: the national networks must be 1 to 11 (null: no channel there), not {', '.join(group['national'])}")
	if not set(group.get("system", {})) <= set(group["national"]) or not set(group.get("system", {}).values()) <= set(SYSTEMS):
		raise ValueError(f"{where}: system names a national network and DVB-T or DVB-T2")
	for site in group.get("sites", []):
		if site["network"] not in [*group["national"], *(f"local {n}" for n in group["local"])] or not site["site"]:
			raise ValueError(f"{where}: a site needs its name and a network of the group, not network {site['network']}")
	used = set()
	planned = [c for c in group["national"].values() if c is not None] + list(group["local"].values())
	for channel in planned + [s["channel"] for s in group.get("sites", [])]:
		if channel not in CHANNELS or isinstance(channel, bool):
			raise ValueError(f"{where}: {channel!r} is no channel from 21 to 48")
	for channel in planned:
		if channel in used:
			raise ValueError(f"{where}: channel {channel} twice")
		used.add(channel)


def _check_second_level(doc, table):
	"""The local networks of the second level of a table: known provinces of the table, no channel twice in a province."""
	area, second = table["area"], table["second_level"]
	if second["document"] not in doc["documents"]:
		raise ValueError(f"{area}: the document {second['document']} is not in documents")
	if not isinstance(second["page"], int):
		raise ValueError(f"{area}: page must be the page of the PDF")
	used = {p: {c for c in (*g["national"].values(), *g["local"].values()) if c is not None} for g in table["groups"] for p in g["provinces"]}
	for number, network in second["networks"].items():
		channel, where = network["channel"], f"{area}, second level {number}"
		if channel not in CHANNELS or isinstance(channel, bool):
			raise ValueError(f"{where}: {channel!r} is no channel from 21 to 48")
		if not network["provinces"]:
			raise ValueError(f"{where}: no province")
		for p in network["provinces"]:
			if p not in used:
				raise ValueError(f"{where}: {p} is not in the table")
			if channel in used[p]:
				raise ValueError(f"{where}: channel {channel} twice in {p}")
			used[p].add(channel)


def check(doc):
	"""ValueError for a plan file that can not be right (see the module text)."""
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("country") != COUNTRY or "tables" not in doc:
		raise ValueError("not the channel plan of Italy (format %d)" % FORMAT)
	areas, provinces = set(), set()
	for table in doc["tables"]:
		area = table["area"]
		if area in areas:
			raise ValueError(f"{area} is there twice")
		areas.add(area)
		if table["document"] not in doc["documents"]:
			raise ValueError(f"{area}: the document {table['document']} is not in documents")
		newest = doc["replaced"].get(area)
		if newest and table["document"] != newest:
			raise ValueError(f"{area} is replaced by {newest}")
		if not isinstance(table["page"], int):
			raise ValueError(f"{area}: page must be the page of the PDF")
		for group in table["groups"]:
			_check_group(area, group, provinces)
		if "second_level" in table:
			_check_second_level(doc, table)


def parse(data, stats):
	"""data: the text or bytes of FILE. -> [Line] of the checked tables. ValueError when it is not that file, a table
	can not be right, or no table is checked."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the channel plan is not JSON") from None
	check(doc)
	out = []
	for table in doc["tables"]:
		if not table["checked"]:
			stats["tables left out: not checked against the PDF"] += 1
			continue
		second = table.get("second_level") or {}
		networks = second["networks"].values() if second.get("checked") else ()
		for group in table["groups"]:
			more = [n for n in networks if set(n["provinces"]) & set(group["provinces"])]
			out += _lines(table["area"], group, len(table["groups"]) > 1, stats, [n["channel"] for n in more if not n.get("planned")],
				[n["channel"] for n in more if n.get("planned")])
	if not out:
		raise ValueError("no table is checked against its PDF yet")
	return out


def _lines(area, group, split, stats, second_level=(), planned=()):
	from ...networks import network_key
	name = clean_name(region_name(area, group["provinces"], split))
	# the key has the codes of the provinces: their names do not fit
	key = network_key(COUNTRY, f"{area} {' '.join(group['provinces'])}" if split else area)
	systems = group.get("system", {})
	rows = [(n, c, systems.get(n)) for n, c in group["national"].items()] + [(None, c, None) for c in group["local"].values()]
	rows += [(s["network"], s["channel"], systems.get(s["network"])) for s in group.get("sites", [])]
	have = {c for _, c, _ in rows}
	rows += [(None, c, None) for c in sorted(set(second_level) - have)]
	stats["channels of single sites (footnotes)"] += len(group.get("sites", []))
	out = []
	for _network, channel, system in rows:
		if channel is None:
			stats["networks without a channel in a group"] += 1
			continue
		out.append(Line(TERRESTRIAL, key, name, terrestrial_values(channel=channel, system=SYSTEMS.get(system), country=COUNTRY)))
	for channel in sorted(set(planned) - have - set(second_level)):
		left_out(stats, "networks still to be assigned", "planned", Line(TERRESTRIAL, key, name, terrestrial_values(channel=channel, country=COUNTRY)), PLANNED)
	return out


FEED = FeedSource("it-agcom", COUNTRY, TERRESTRIAL, "AGCOM, national frequency plan of digital television (PNAF; entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© AGCOM; only facts are taken", "Source: AGCOM (Autorità per le garanzie nelle comunicazioni)",
	maintainers=True, basis="plan")
