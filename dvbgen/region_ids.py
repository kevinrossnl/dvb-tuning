"""Stable IDs of the terrestrial regions and the cable providers (docs/how-it-works/cables-terrestrial.md
"Region IDs"): an ID that does not change with the name that is shown, for the table of old and new region names
(dvbgen/region_map.py) and for the file names of the other formats (dvbgen/formats/dvbv5.py, VDR).

The rules, in this order:
1. the source's own fixed code of a site, with country and feed: "<cc>:<feed>:<code>" (gb:ofcom:<code>). No feed
   gives such a code yet; until one does, rule 3 makes the code from the name, once;
2. an area with an official code: "<cc>:area:<ISO 3166-2>" (pl:area:PL-14, AREA_CODES); the channels in use of a
   country "<cc>:in-use", all its possible channels "<cc>:possible";
3. otherwise once from the name (the network key, dvbgen/networks.py network_key): "<cc>:<feed>:<slug>" for a site of
   an official feed, "<cc>:<slug>" for the other regions ("xx:<slug>" without a country).
A cable provider is "<cc>:cable:<slug>", with the country enigma2 shows it in ("xx" without one).
An ID is made once and then kept in curated/<terrestrial|cables>/region-ids.json (record()); it is never computed again: when
the source renames a region its network key changes, a maintainer adds the old key to "former_keys" of the entry and
the region keeps its ID (and the table of names says the old name). The list, the state and the regions file of the run
before still have the old key: they are read under the key of now (current_keys()), else the region would be there twice until the
retention drops the old one. Names the lists of this project had before and no
longer have are in "former_names" of the entry (add_former(), only once the name is really gone) or carried from run to
run (dvbgen/region_map.py). An ID of the previous run is used before a new one is derived. The generator writes the IDs
of a run to terrestrial-regions.json and cables-regions.json (write()); an ID the file does not have yet is reported and recorded by
scripts/results/region_ids.py.
"""
import json
import os
import re

from . import deliveries

FORMAT = 1
DELIVERIES = ("cable", "terrestrial")  # the kinds whose providers and regions have an ID; the lists of atsc.xml have none
IN_USE, POSSIBLE = "in-use", "possible"  # the two lists of a whole country
RENAMED = {"all": IN_USE, "scan": POSSIBLE}  # their IDs until December 2026, in the files of a run before
ID = re.compile(r"^[a-z]{2}(:[A-Za-z0-9-]+){1,2}$")
ABOUT = ("Stable IDs of the regions or providers, by network key (dvbgen/region_ids.py): made once, never computed again; "
	"a region the source renames keeps its ID, its old key goes to former_keys, a name the list no longer has to former_names. Recorded by "
	"scripts/results/region_ids.py from <terrestrial|cables>-regions.json of a run; kept by the maintainers.")

# ISO 3166-2 codes of the areas the official feeds give (the area names as the feeds write them), and of the areas of
# curated/terrestrial/regions.json (CZ, FI, HU, LT, SK)
AREA_CODES = {
	"AT": {"Burgenland": "AT-1", "Kärnten": "AT-2", "Niederösterreich": "AT-3", "Oberösterreich": "AT-4",
		"Salzburg": "AT-5", "Steiermark": "AT-6", "Tirol": "AT-7", "Vorarlberg": "AT-8", "Wien": "AT-9"},
	"BY": {"Brest Region": "BY-BR", "Gomel Region": "BY-HO", "Grodno Region": "BY-HR", "Minsk Region": "BY-MI",
		"Mogilev Region": "BY-MA", "Vitebsk Region": "BY-VI"},
	"CO": {"Amazonas": "CO-AMA", "Antioquia": "CO-ANT", "Arauca": "CO-ARA", "Atlántico": "CO-ATL", "Bolívar": "CO-BOL",
		"Boyacá": "CO-BOY", "Caldas": "CO-CAL", "Caquetá": "CO-CAQ", "Casanare": "CO-CAS", "Cauca": "CO-CAU",
		"Cesar": "CO-CES", "Chocó": "CO-CHO", "Córdoba": "CO-COR", "Cundinamarca": "CO-CUN", "Bogotá, D.C.": "CO-DC",
		"Guainía": "CO-GUA", "Guaviare": "CO-GUV", "Huila": "CO-HUI", "La Guajira": "CO-LAG", "Magdalena": "CO-MAG",
		"Meta": "CO-MET", "Nariño": "CO-NAR", "Norte de Santander": "CO-NSA", "Putumayo": "CO-PUT", "Quindío": "CO-QUI",
		"Risaralda": "CO-RIS", "Santander": "CO-SAN", "Archipiélago de San Andrés, Providencia y Santa Catalina": "CO-SAP",
		"Sucre": "CO-SUC", "Tolima": "CO-TOL", "Valle del Cauca": "CO-VAC", "Vaupés": "CO-VAU", "Vichada": "CO-VID"},
	"CZ": {"Hlavní město Praha": "CZ-10", "Středočeský kraj": "CZ-20", "Jihočeský kraj": "CZ-31", "Plzeňský kraj": "CZ-32",
		"Karlovarský kraj": "CZ-41", "Ústecký kraj": "CZ-42", "Liberecký kraj": "CZ-51", "Královéhradecký kraj": "CZ-52",
		"Pardubický kraj": "CZ-53", "Kraj Vysočina": "CZ-63", "Jihomoravský kraj": "CZ-64", "Olomoucký kraj": "CZ-71",
		"Zlínský kraj": "CZ-72", "Moravskoslezský kraj": "CZ-80"},
	"DE": {"Baden-Württemberg": "DE-BW", "Bayern": "DE-BY", "Berlin": "DE-BE", "Brandenburg": "DE-BB", "Bremen": "DE-HB",
		"Hamburg": "DE-HH", "Hessen": "DE-HE", "Mecklenburg-Vorpommern": "DE-MV", "Niedersachsen": "DE-NI",
		"Nordrhein-Westfalen": "DE-NW", "Rheinland-Pfalz": "DE-RP", "Saarland": "DE-SL", "Sachsen": "DE-SN",
		"Sachsen-Anhalt": "DE-ST", "Schleswig-Holstein": "DE-SH", "Thüringen": "DE-TH"},
	"FI": {"Etelä-Karjala": "FI-02", "Etelä-Pohjanmaa": "FI-03", "Etelä-Savo": "FI-04", "Kainuu": "FI-05", "Kanta-Häme": "FI-06",
		"Keski-Pohjanmaa": "FI-07", "Keski-Suomi": "FI-08", "Kymenlaakso": "FI-09", "Lappi": "FI-10", "Pirkanmaa": "FI-11",
		"Pohjanmaa": "FI-12", "Pohjois-Karjala": "FI-13", "Pohjois-Pohjanmaa": "FI-14", "Pohjois-Savo": "FI-15",
		"Päijät-Häme": "FI-16", "Satakunta": "FI-17", "Uusimaa": "FI-18", "Varsinais-Suomi": "FI-19"},
	"ID": {"Aceh": "ID-AC", "Bali": "ID-BA", "Banten": "ID-BT", "Bengkulu": "ID-BE", "DI Yogyakarta": "ID-YO", "DKI Jakarta": "ID-JK",
		"Gorontalo": "ID-GO", "Jambi": "ID-JA", "Jawa Barat": "ID-JB", "Jawa Tengah": "ID-JT", "Jawa Timur": "ID-JI",
		"Kalimantan Barat": "ID-KB", "Kalimantan Selatan": "ID-KS", "Kalimantan Tengah": "ID-KT", "Kalimantan Timur": "ID-KI",
		"Kalimantan Utara": "ID-KU", "Kepulauan Bangka Belitung": "ID-BB", "Kepulauan Riau": "ID-KR", "Lampung": "ID-LA",
		"Maluku": "ID-MA", "Maluku Utara": "ID-MU", "Nusa Tenggara Barat": "ID-NB", "Nusa Tenggara Timur": "ID-NT", "Papua": "ID-PA",
		"Papua Barat": "ID-PB", "Riau": "ID-RI", "Sulawesi Barat": "ID-SR", "Sulawesi Selatan": "ID-SN", "Sulawesi Tengah": "ID-ST",
		"Sulawesi Tenggara": "ID-SG", "Sulawesi Utara": "ID-SA", "Sumatera Barat": "ID-SB", "Sumatera Selatan": "ID-SS",
		"Sumatera Utara": "ID-SU"},
	"HU": {"Baranya": "HU-BA", "Bács-Kiskun": "HU-BK", "Békés": "HU-BE", "Borsod-Abaúj-Zemplén": "HU-BZ", "Budapest": "HU-BU",
		"Csongrád-Csanád": "HU-CS", "Fejér": "HU-FE", "Győr-Moson-Sopron": "HU-GS", "Hajdú-Bihar": "HU-HB", "Heves": "HU-HE",
		"Jász-Nagykun-Szolnok": "HU-JN", "Komárom-Esztergom": "HU-KE", "Nógrád": "HU-NO", "Pest": "HU-PE", "Somogy": "HU-SO",
		"Szabolcs-Szatmár-Bereg": "HU-SZ", "Tolna": "HU-TO", "Vas": "HU-VA", "Veszprém": "HU-VE", "Zala": "HU-ZA"},
	"LT": {"Alytaus apskritis": "LT-AL", "Kauno apskritis": "LT-KU", "Klaipėdos apskritis": "LT-KL",
		"Marijampolės apskritis": "LT-MR", "Panevėžio apskritis": "LT-PN", "Šiaulių apskritis": "LT-SA",
		"Tauragės apskritis": "LT-TA", "Telšių apskritis": "LT-TE", "Utenos apskritis": "LT-UT", "Vilniaus apskritis": "LT-VL"},
	"NL": {"Drenthe": "NL-DR", "Flevoland": "NL-FL", "Friesland": "NL-FR", "Gelderland": "NL-GE", "Groningen": "NL-GR",
		"Limburg": "NL-LI", "Noord-Brabant": "NL-NB", "Noord-Holland": "NL-NH", "Overijssel": "NL-OV", "Utrecht": "NL-UT",
		"Zeeland": "NL-ZE", "Zuid-Holland": "NL-ZH"},
	"NO": {"Agder": "NO-42", "Akershus": "NO-32", "Buskerud": "NO-33", "Finnmark": "NO-56", "Innlandet": "NO-34", "Møre og Romsdal": "NO-15",
		"Nordland": "NO-18", "Oslo": "NO-03", "Rogaland": "NO-11", "Telemark": "NO-40", "Troms": "NO-55", "Trøndelag": "NO-50", "Vestfold": "NO-39",
		"Vestland": "NO-46", "Østfold": "NO-31"},
	"PL": {"Dolnośląskie": "PL-02", "Kujawsko-pomorskie": "PL-04", "Lubelskie": "PL-06", "Lubuskie": "PL-08",
		"Łódzkie": "PL-10", "Małopolskie": "PL-12", "Mazowieckie": "PL-14", "Opolskie": "PL-16", "Podkarpackie": "PL-18",
		"Podlaskie": "PL-20", "Pomorskie": "PL-22", "Śląskie": "PL-24", "Świętokrzyskie": "PL-26",
		"Warmińsko-mazurskie": "PL-28", "Wielkopolskie": "PL-30", "Zachodniopomorskie": "PL-32"},
	"RO": {"Alba": "RO-AB", "Arad": "RO-AR", "Argeș": "RO-AG", "Bacău": "RO-BC", "Bihor": "RO-BH", "Bistrița-Năsăud": "RO-BN",
		"Botoșani": "RO-BT", "Brașov": "RO-BV", "Brăila": "RO-BR", "București": "RO-B", "Buzău": "RO-BZ",
		"Caraș-Severin": "RO-CS", "Călărași": "RO-CL", "Cluj": "RO-CJ", "Constanța": "RO-CT", "Covasna": "RO-CV",
		"Dâmbovița": "RO-DB", "Dolj": "RO-DJ", "Galați": "RO-GL", "Giurgiu": "RO-GR", "Gorj": "RO-GJ", "Harghita": "RO-HR",
		"Hunedoara": "RO-HD", "Ialomița": "RO-IL", "Iași": "RO-IS", "Ilfov": "RO-IF", "Maramureș": "RO-MM",
		"Mehedinți": "RO-MH", "Mureș": "RO-MS", "Neamț": "RO-NT", "Olt": "RO-OT", "Prahova": "RO-PH", "Satu Mare": "RO-SM",
		"Sălaj": "RO-SJ", "Sibiu": "RO-SB", "Suceava": "RO-SV", "Teleorman": "RO-TR", "Timiș": "RO-TM", "Tulcea": "RO-TL",
		"Vaslui": "RO-VS", "Vâlcea": "RO-VL", "Vrancea": "RO-VN"},
	"SE": {"Stockholms län": "SE-AB", "Västerbottens län": "SE-AC", "Norrbottens län": "SE-BD", "Uppsala län": "SE-C",
		"Södermanlands län": "SE-D", "Östergötlands län": "SE-E", "Jönköpings län": "SE-F", "Kronobergs län": "SE-G",
		"Kalmar län": "SE-H", "Gotlands län": "SE-I", "Blekinge län": "SE-K", "Skåne län": "SE-M", "Hallands län": "SE-N",
		"Västra Götalands län": "SE-O", "Värmlands län": "SE-S", "Örebro län": "SE-T", "Västmanlands län": "SE-U",
		"Dalarnas län": "SE-W", "Gävleborgs län": "SE-X", "Västernorrlands län": "SE-Y", "Jämtlands län": "SE-Z"},
	"SK": {"Banskobystrický kraj": "SK-BC", "Bratislavský kraj": "SK-BL", "Košický kraj": "SK-KI", "Nitriansky kraj": "SK-NI",
		"Prešovský kraj": "SK-PV", "Trenčiansky kraj": "SK-TC", "Trnavský kraj": "SK-TA", "Žilinský kraj": "SK-ZI"},
	"AU": {"Australian Capital Territory": "AU-ACT", "ACT": "AU-ACT", "New South Wales": "AU-NSW", "NSW": "AU-NSW",
		"Northern Territory": "AU-NT", "NT": "AU-NT", "Queensland": "AU-QLD", "QLD": "AU-QLD", "South Australia": "AU-SA",
		"SA": "AU-SA", "Tasmania": "AU-TAS", "TAS": "AU-TAS", "Victoria": "AU-VIC", "VIC": "AU-VIC",
		"Western Australia": "AU-WA", "WA": "AU-WA"},
}


def now(ident):
	"""The ID of now of an ID in a file of before (RENAMED)."""
	cc, _, part = str(ident or "").partition(":")
	return f"{cc}:{RENAMED[part]}" if part in RENAMED else ident


def _slug(key):
	return key.split("-", 1)[-1] or "unnamed"


def country_of(net):
	"""The country of a network as the list has it (ISO 3166-1 alpha-2, capitals), else of its key ("XX": none)."""
	from . import countries
	return (countries.alpha2(net.countrycode) if net.countrycode else None) or net.key[:2]


def area_code(cc, area):
	"""The ISO 3166-2 code of an area name of a feed, or None."""
	table = AREA_CODES.get(cc, {})
	return table.get(area) or table.get(area.casefold().capitalize()) or next(
		(v for k, v in table.items() if k.casefold() == area.casefold()), None)


def derive(key, kind=None, feed=None, area=None):
	"""The ID a region gets the first time (rules 2 and 3). kind: "country", "scan", "area", "site" or None."""
	cc = key[:2].lower()
	if kind == "provider":  # area: the country of the provider in the list (its key can have another one)
		return f"{(area or cc).lower()}:cable:{_slug(key)}"
	if kind == "country":
		return f"{cc}:{IN_USE}"
	if kind == "scan":
		return f"{cc}:{POSSIBLE}"
	if kind == "area":
		code = area_code(key[:2], area or "")
		return f"{cc}:area:{code}" if code else f"{cc}:area:{_slug(key).removesuffix('allsites') or 'area'}"
	if kind == "site" and feed:
		return f"{cc}:{feed.split('-', 1)[-1]}:{_slug(key)}"
	return f"{cc}:{_slug(key)}"


def check(data, what="curated/terrestrial/region-ids.json"):
	"""-> {key: id} (former keys included), checked: unique IDs and keys, the form of an ID."""
	if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("regions"), list):
		raise ValueError(f"{what}: expected {{\"format\": {FORMAT}, \"regions\": [...]}}")
	out, ids = {}, set()
	for e in data["regions"]:
		if not isinstance(e, dict) or set(e) - {"id", "key", "former_keys", "former_names"} or not ID.match(str(e.get("id", ""))):
			raise ValueError(f"{what}: {e!r}: needs id (<cc>:<part>[:<part>]), key and optionally former_keys, former_names")
		if e["id"] in ids:
			raise ValueError(f"{what}: the ID {e['id']} twice")
		ids.add(e["id"])
		for k in [e["key"]] + list(e.get("former_keys", [])):
			if k in out:
				raise ValueError(f"{what}: the key {k} twice")
			out[k] = e["id"]
	names = [(e["id"][:2], n) for e in data["regions"] for n in e.get("former_names", [])]
	if len(names) != len(set(names)) or not all(isinstance(n, str) and n.strip() for _, n in names):
		raise ValueError(f"{what}: former_names: names, each once per country")
	return out


def _load(path):
	"""The JSON of a file, or None without one."""
	if not path or not os.path.exists(path):
		return None
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line), not from external data
		return json.load(f)


def read(path):
	data = _load(path)
	return check(data, path) if data is not None else {}


def read_run(path):
	"""The regions of the regions file of a run; [] without one (the first run, or a results branch without it)."""
	data = _load(path)
	rows = data["regions"] if isinstance(data, dict) and isinstance(data.get("regions"), list) else []
	return [dict(r, id=now(r["id"]), **({"goes_to": now(r["goes_to"])} if "goes_to" in r else {})) for r in rows]


def plain_rows(rows):
	"""The rows of read_run() without the words of the channel plan in their names (channelplan.shown())."""
	from .official import channelplan
	return [dict(r, name=channelplan.plain(r["name"])) for r in rows]


def read_former(path):
	"""[(key, *former keys)] of the recorded regions that have former keys; [] without the file."""
	data = _load(path)
	if data is None:
		return []
	check(data, path)
	return [(e["key"], *e["former_keys"]) for e in data["regions"] if e.get("former_keys")]


def current_keys(former, live):
	"""{key of before: key of now} for the regions with former keys (read_former()). live: the keys of this run; the one of
	them a region has is its key of now (a source can go back to an old name), without one the recorded key."""
	out = {}
	for keys in former:
		now = next((k for k in keys if k in live), keys[0])
		out.update({k: now for k in keys if k != now and k not in live})
	return out


def with_current_keys(rows, keys):
	"""The rows of a regions file of before (read_run()) with the keys of now (keys: current_keys()), also in "sites"."""
	return [dict(r, key=keys.get(r["key"], r["key"]), **({"sites": [keys.get(k, k) for k in r["sites"]]} if "sites" in r else {}))
		for r in rows]


def former_names(data):
	"""[(name, id)] of the former names of a recorded file."""
	return [(n, e["id"]) for e in (data or {}).get("regions", []) for n in e.get("former_names", [])]


def add_former(data, names, listed):
	"""Adds former names to the recorded data. names: {old name: id}; listed: the names in the current list. Only a name
	the list no longer has is added. -> (data, [names still in the list], [names whose ID is not recorded])."""
	data = json.loads(json.dumps(data))
	entries = {e["id"]: e for e in data["regions"]}
	waiting, unknown = [], []
	for name, ident in sorted(names.items()):
		if name in listed:
			waiting.append(name)
		elif ident not in entries:
			unknown.append(name)
		elif name not in entries[ident].setdefault("former_names", []):
			entries[ident]["former_names"].append(name)
	for e in data["regions"]:
		if e.get("former_names") == []:
			del e["former_names"]
	check(data)
	return data, waiting, unknown


def assign(nets, recorded, kinds=None, previous=()):
	"""-> ({key: id} for the networks, [keys whose ID is new]). recorded: read(); previous: read_run() of the run
	before (its ID of a key that is not recorded yet is kept); kinds: {key: (kind, feed, area)} of
	dvbgen/regions.py (country and area lists, sites of a feed). A derived ID that another region already has gets
	"-2", "-3", ..."""
	from .networks import is_scan_list
	kinds = kinds or {}
	out, new = {}, []
	taken = set(recorded.values())
	before = {}
	for r in previous:
		if r["key"] not in recorded and r["id"] not in taken:
			before[r["key"]] = r["id"]
			taken.add(r["id"])
	for n in nets:
		if n.key in recorded:
			out[n.key] = recorded[n.key]
			continue
		if n.key in before:
			out[n.key] = before[n.key]
			new.append(n.key)
			continue
		kind, feed, area = ("scan", None, None) if is_scan_list(n.key) else kinds.get(n.key, (None, None, None))
		base = derive(n.key, kind, feed, area)
		ident, i = base, 2
		while ident in taken:
			ident, i = f"{base}-{i}", i + 1
		taken.add(ident)
		out[n.key] = ident
		new.append(n.key)
	return out, new


def goes_to(key, ids, live, members, moved, previous):
	"""The ID of the region a leaving one went to, while that can still be seen, or None: where this run folded it, what
	the run before noted, or the area list with at least half of the sites it had."""
	for k in (moved or {}).get(key, ()):
		if k in live:
			return ids[k]
	before = previous.get(key, {})
	if before.get("goes_to") in {ids[k] for k in live}:
		return before["goes_to"]
	had = set(before.get("sites", ()))
	best = max(((len(had & set(members[k])), -len(members[k]), k) for k in live if k in members and not ids[k].endswith(f":{IN_USE}")),
		default=(0, 0, None))
	return ids[best[2]] if had and best[0] * 2 >= len(had) else None


def write(path, nets, ids, members=None, kept=(), what="terrestrial.xml", moved=None, previous=()):
	"""terrestrial-regions.json (cables-regions.json) of a run: per region its ID, key, name and country, in the order of terrestrial.xml;
	for a country or area list also "sites": the network keys of the sites and regions folded into it (members).
	kept: keys of regions that left and are there only until the retention drops their last lines ("kept": true; the
	table of names and record() skip them), with "goes_to", the ID of the region they went to (goes_to())."""
	members = members or {}
	before = {r["key"]: r for r in previous}
	live = [n.key for n in nets if n.key not in kept]
	gone = {n.key: goes_to(n.key, ids, live, members, moved, before) for n in nets if n.key in kept}
	data = {"format": FORMAT, "about": f"The {deliveries.by_file(what).units} of {what} with their stable IDs (dvbgen/region_ids.py); "
		"sites: the regions folded into a country or area list.",
		"regions": [dict({"id": ids[n.key], "key": n.key, "name": n.name, "countrycode": n.countrycode},
			**({"sites": sorted(members[n.key])} if n.key in members else {}),
			**({"kept": True} if n.key in kept else {}), **({"goes_to": gone[n.key]} if gone.get(n.key) else {})) for n in nets]}
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		json.dump(data, f, ensure_ascii=False, indent="\t")
		f.write("\n")


def record(current, run_regions):
	"""The data of curated/<kind>/region-ids.json with the regions of a run (<kind>-regions.json "regions")
	that it does not have yet. An entry that is there is never changed."""
	data = json.loads(json.dumps(current)) if current else {"about": ABOUT, "format": FORMAT, "regions": []}
	known = check(data)
	for r in run_regions:
		if not r.get("kept") and r["key"] not in known and r["id"] not in known.values():
			data["regions"].append({"id": r["id"], "key": r["key"]})
			known[r["key"]] = r["id"]
	data["regions"].sort(key=lambda e: e["id"])
	return data


def dumps(data):
	lines = ",\n".join("\t\t" + json.dumps(e, ensure_ascii=False) for e in data["regions"])
	return (f"{{\n\t\"about\": {json.dumps(data.get('about', ABOUT), ensure_ascii=False)},\n\t\"format\": {FORMAT},\n"
		f"\t\"regions\": [\n{lines}\n\t]\n}}\n")
