"""Russia, terrestrial: RTRS (Российская телевизионная и радиовещательная сеть, the operator of the two national
multiplexes), the regional pages "Сеть эфирного телевещания": https://<region>.rtrs.ru/tv/efirnoe-televeshchanie/,
one subdomain per regional branch (the list: REGIONS).

The regional sites answer only addresses of some countries (HTTP 403 from GitHub Actions); that is never worked
around. robots.txt of the regional sites allows /tv/. The maintainers deliver the feed terrestrial/ru-rtrs.json,
made with this parser, so FEED.maintainers.

Each page has per district a table (in the HTML, closed) with the columns Пункт установки (site), Район (district),
Канал/Станция (multiplex РТРС-1 or РТРС-2) and ТВК/Частота, МГц ("59 (778)": UHF channel and its centre frequency).
The input is the text of the page with the closed tables after it, one row per line, a tab between the cells.

Feed: one network per site, one line per frequency, the RTRS region (oblast, krai, republic) as the area of the line
(the area lists of terrestrial.xml are one per region; the sites are the detail of the country file). A site name
that is in two districts of one region gets its district: "Ярополец (Рузский)". Frequency: UHF 8 MHz, channel N is
306 + 8N MHz; when the cell gives the MHz of another channel, that one
is used; a MHz that is no channel at all ("30 (456)") is a typing error: the channel is used (both counted). DVB-T2 (both RTRS multiplexes are DVB-T2).

Terms: © РТРС; no open licence stated: only facts are taken (site, channel, frequency). Not complete (the regional
and local multiplexes of other operators are not on these pages): FEED.complete stays False.
"""
import re
from urllib.parse import urlsplit

from ..common import any_values, left_out, MB, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import Line, clean_name

# Cyrillic -> Latin for the network key only (the name stays as the source writes it): the generator's keys are ASCII
# and drop letters without an ASCII form, so a Cyrillic name would have no key of its own.
_LATIN = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m",
	"n", "o", "p", "r", "s", "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))

COUNTRY = "RU"
PAGE = "https://moscow.rtrs.ru/tv/efirnoe-televeshchanie/"
URL = PAGE
TERMS = "© РТРС (ФГУП «Российская телевизионная и радиовещательная сеть»); no open licence stated; only facts are taken"
ATTRIBUTION = "Source: RTRS (Российская телевизионная и радиовещательная сеть)"
HEAD = ("Пункт установки", "Район", "Канал/Станция", "ТВК")
# The multiplexes of RTRS (DVB-T2). The pages also list other stations under Канал/Станция (regional TV, analogue
# channels such as "Самарское губернское телевидение" or "ТНТ"): their system is not given, so they are left out.
MUXES = ("РТРС-1", "РТРС-2")

# The subdomains of the regional branches -> the region. From public search
# results of rtrs.ru subdomains (2026-12-21); the first read of the maintainers shows which ones answer.
REGIONS = {
	"moscow": "Moscow", "mosoblast": "Moscow Oblast", "spb": "Saint Petersburg", "lenoblast": "Leningrad Oblast",
	"kaliningrad": "Kaliningrad Oblast", "pskov": "Pskov Oblast", "novgorod": "Novgorod Oblast", "murmansk": "Murmansk Oblast",
	"karelia": "Karelia", "arhangelsk": "Arkhangelsk Oblast", "nao": "Nenets Autonomous Okrug", "komi": "Komi",
	"vologda": "Vologda Oblast", "tver": "Tver Oblast", "smolensk": "Smolensk Oblast", "bryansk": "Bryansk Oblast",
	"kaluga": "Kaluga Oblast", "tula": "Tula Oblast", "orel": "Oryol Oblast", "kursk": "Kursk Oblast",
	"belgorod": "Belgorod Oblast", "voronezh": "Voronezh Oblast", "lipetsk": "Lipetsk Oblast", "tambov": "Tambov Oblast",
	"ryazan": "Ryazan Oblast", "vladimir": "Vladimir Oblast", "ivanovo": "Ivanovo Oblast", "yaroslavl": "Yaroslavl Oblast",
	"kostroma": "Kostroma Oblast", "nnovgorod": "Nizhny Novgorod Oblast", "chuvashia": "Chuvashia", "mari-el": "Mari El",
	"tatariya": "Tatarstan", "udmurtiya": "Udmurtia", "kirov": "Kirov Oblast", "perm": "Perm Krai", "ufa": "Bashkortostan",
	"orenburg": "Orenburg Oblast", "samara": "Samara Oblast", "ulyanovsk": "Ulyanovsk Oblast", "penza": "Penza Oblast",
	"saratov": "Saratov Oblast", "volgograd": "Volgograd Oblast", "astrakhan": "Astrakhan Oblast", "kalmykiya": "Kalmykia",
	"rostov": "Rostov Oblast", "krasnodar": "Krasnodar Krai", "crimea": "Republic of Crimea", "sevastopol": "Sevastopol",
	"adygeya": "Adygea", "stavropol": "Stavropol Krai",
	"cherkessk": "Karachay-Cherkessia", "nalchik": "Kabardino-Balkaria", "osetia": "North Ossetia-Alania",
	"ingushetia": "Ingushetia", "chechnia": "Chechnya", "dagestan": "Dagestan", "moris": "Mordovia",  # moris: not confirmed
	"ekburg": "Sverdlovsk Oblast", "chelyabinsk": "Chelyabinsk Oblast", "kurgan": "Kurgan Oblast", "tyumen": "Tyumen Oblast",
	"hmao": "Khanty-Mansi Autonomous Okrug", "yanao": "Yamalo-Nenets Autonomous Okrug", "omsk": "Omsk Oblast",
	"novosibirsk": "Novosibirsk Oblast", "tomsk": "Tomsk Oblast", "kemerovo": "Kemerovo Oblast", "altai": "Altai Krai",
	"gorny": "Altai Republic", "krasnoyarsk": "Krasnoyarsk Krai", "abakan": "Khakassia", "tyva": "Tuva",
	"irkutsk": "Irkutsk Oblast", "ulan-ude": "Buryatia", "chita": "Zabaykalsky Krai", "yakutia": "Sakha (Yakutia)",
	"amur": "Amur Oblast", "eao": "Jewish Autonomous Oblast", "khabarovsk": "Khabarovsk Krai", "vladivostok": "Primorsky Krai",
	"sakhalin": "Sakhalin Oblast", "magadan": "Magadan Oblast", "kamchatka": "Kamchatka Krai", "chukotka": "Chukotka",
}

# Listed as published by the source (its regional sites and their names); the territory is disputed: read and
# listed with this note, no further statement.
DISPUTED = {"crimea", "sevastopol"}


def uhf_mhz(channel):
	"""The centre frequency (MHz) of a UHF channel (21-69, 8 MHz), None outside."""
	return 306 + 8 * channel if isinstance(channel, int) and 21 <= channel <= 69 else None


def cell_frequency(text):
	"""'59 (778)', '36 / 594', '43 (650 МГц)' -> (channel, MHz); '33' -> (33, None); anything else -> (None, None)."""
	m = re.fullmatch(r"(\d{1,2})(?:\s*[(/]\s*(\d{2,4}(?:[.,]\d+)?)(?:\s*(?:МГц|MHz))?(?:\s*\))?)?", str(text or "").strip(), re.I)
	if not m:
		return None, None
	mhz = round(float(m.group(2).replace(",", "."))) if m.group(2) else None
	return int(m.group(1)), mhz


def latin(text):
	"""'Богатищево' -> 'bogatishchevo' (lower case; other letters unchanged)."""
	return "".join(_LATIN.get(ch, ch) for ch in str(text).lower())


def site_line(name, values, area):
	"""A line of the feed: the network key from the Latin form of the name and its region (the same village name is in
	many regions: Михайловка in 20 of the first read), the name as the source writes it."""
	from ...networks import network_key
	return Line(TERRESTRIAL, network_key(COUNTRY, latin(f"{name} {area}")), clean_name(name), dict(values), None, None,
		area=clean_name(area) or None)


def region_named(text):
	"""The region the page names ("Ваш регион Республика Мордовия?" at its top), None without one."""
	m = re.search(r"^Ваш регион\s+([^\s?][^?\n]*)\?[^\S\n]*$", str(text), re.M)
	return clean_name(m.group(1)) if m else None


def region_of(url):
	"""The region of a page by its subdomain (REGIONS), else the subdomain itself."""
	sub = (urlsplit(url).hostname or "").split(".")[0]
	return REGIONS.get(sub, sub)


def _rows(text):
	"""The rows of the tables of a page: [(site, district, multiplex, frequency cell)], from every header row on."""
	out = []
	col = None
	for line in str(text).splitlines():
		cells = [c.strip() for c in line.split("\t")]
		if len(cells) >= 3 and cells[0].startswith(HEAD[0]):
			head = cells
			try:
				col = [next(i for i, c in enumerate(head) if c.startswith(h)) for h in HEAD]
			except StopIteration:
				col = None
			continue
		if col is None:
			continue
		if len(cells) < 2:
			col = None if not line.strip() else col
			continue
		get = lambda i: cells[i] if i < len(cells) else ""  # noqa: E731  (a last empty cell: the tab is not kept)
		out.append(tuple(get(i) for i in col))
	return out


def parse(data, stats):
	"""data: {page URL: text of the page with its closed tables}. -> [Line]. ValueError when no page has the
	table."""
	rows = []  # (region, site, district, multiplex, frequency cell)
	seen = {}  # the rows of a page -> its index in kept: a branch that serves two regions has one page (moscow, mosoblast)
	kept = []
	for url, text in data.items():
		found = _rows(text)
		if not found:
			stats["pages without the table"] += 1
			continue
		stats["pages read"] += 1
		key = tuple(sorted(found))
		if key in seen:
			stats["pages with the same tables as another page (one kept)"] += 1
			region, same = kept[seen[key]]
			kept[seen[key]] = (f"{region} / {region_named(text) or region_of(url)}", same)
			continue
		seen[key] = len(kept)
		kept.append((region_named(text) or region_of(url), found))
	for region, found in kept:
		rows += [(region,) + r for r in found]
	if not rows:
		raise ValueError("no table with the columns %s on any page" % ", ".join(HEAD))
	stats["table rows"] += len(rows)
	districts = {}
	for region, site, district, mux, _freq in rows:
		if mux.replace(" ", "") in MUXES:
			districts.setdefault((region, site), set()).add(district)
	out = []
	for region, site, district, mux, freq in rows:
		if mux.replace(" ", "") not in MUXES:
			channel, mhz = cell_frequency(freq)
			khz = 1000 * (mhz or uhf_mhz(channel) or 0)
			line = site_line(site, any_values(khz, COUNTRY), region) if site and khz else None
			left_out(stats, "rows left out: not an RTRS multiplex (РТРС-1, РТРС-2)", "regional", line,
				"a multiplex of another broadcaster", multiplex=clean_name(mux))
			continue
		channel, mhz = cell_frequency(freq)
		if not site or (channel is None and mhz is None):
			stats["rows left out: no channel or frequency"] += 1
			continue
		calc = uhf_mhz(channel)
		if mhz and calc and mhz != calc and (mhz - 306) % 8:
			stats["rows: the MHz of the cell is no channel (the channel of the cell is used)"] += 1
			mhz = None
		elif mhz and calc and mhz != calc:
			stats["rows: the MHz of the cell differs from the channel (the MHz of the cell is used)"] += 1
		use = mhz or calc
		values = terrestrial_values(khz=use * 1000, system=SYSTEM_DVB_T2) if use and 470 <= use <= 862 else None
		if values is None:
			line = site_line(site, any_values(use * 1000, COUNTRY), region) if use else None
			left_out(stats, "rows left out: no frequency in UHF", "implausible", line, "a frequency outside UHF")
			continue
		name = f"{site} ({district})" if len(districts[(region, site)]) > 1 and district else site
		out.append(site_line(name, values, region))
	return out


FEED = FeedSource("ru-rtrs", COUNTRY, TERRESTRIAL, "RTRS, network of digital terrestrial TV per region (HTML tables)",
	PAGE, URL, "html", 8 * MB, parse, TERMS, ATTRIBUTION, maintainers=True, basis="operator")
