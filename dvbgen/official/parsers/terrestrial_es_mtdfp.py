"""Spain, terrestrial: MTDFP (Ministerio para la Transformación Digital y de la Función Pública), station lists of the
national DTT multiplexes ("Estaciones de ámbito estatal"), one ODS file per multiplex (RGE1, RGE2 of RTVE; MPE1-MPE5
of the private broadcasters), each with a sheet of the multiplex's own stations and one of the coverage extension
stations ("_extensión", the relays the regions run for the same multiplex). Both a feed and the check of
terrestrial.xml read them.

Columns used: Provincia, Centro (the site), Canal (the channel). Feed: one network per province ("ES-<province>"), one
line per channel used in that province by any national multiplex: the lists have about 4000 sites, most of them small
relays (a few watts) with one or two channels, so a network per site would give thousands of networks of one or two
lines; a province is what a receiver scans (the channels of its province) and close to the regions of terrestrial.xml
(which groups by autonomous community). Province names with an article ("Coruña (A)", "Rioja (La)") are written in the
usual order ("A Coruña", "La Rioja"), so the two spellings of La Rioja in the lists are one network. The lists say
neither DVB-T nor DVB-T2 (Spain broadcasts DVB-T): system auto; bandwidth from the band (UHF: 8 MHz).
The check of terrestrial.xml uses the sites (Centro).

Two feeds: "es-mtdfp", the national multiplexes ("Estaciones de ámbito estatal"), and "es-mtdfpregional", the
multiplexes of the autonomous communities ("Estaciones de ámbito autonómico": one ODS file per community, the same
columns), with the same networks (one per province), so a province gets the channels of both. Not read: the local
multiplexes ("ámbito local": one PDF per community with the planned channel per demarcación, a plan of concessions
rather than what is on air).
"""
import os
import re
import zipfile
from xml.etree import ElementTree

from ..common import MB, TERRESTRIAL, FeedSource, Source, add, empty, ods_rows, terrestrial_values, whole
from ..network_feed import make_line

COUNTRY = "ES"
PAGE = ("https://digital.gob.es/telecomunicaciones-infraestructuras-digitales/areas-interes/espectro-radioelectrico/"
	"servicio-radiodifusion-sonora-tv/estaciones-television-digital/estaciones-td-ambito-estatal")
ATTRIBUTION = "Source: Ministerio para la Transformación Digital y de la Función Pública"
ARTICLE = re.compile(r"^(.*\S)\s*\((A|As|O|Os|La|Las|El|Los|Les|L'|Illes)\)$")


def province_name(text):
	"""'Coruña (A)' -> 'A Coruña', 'Balears (Illes)' -> 'Illes Balears'; other names as they are."""
	text = re.sub(r"\s+", " ", str(text or "")).strip()
	m = ARTICLE.match(text)
	return f"{m.group(2)} {m.group(1)}" if m else text


def lines_of_rows(rows, stats):
	"""rows: lists of cell texts of one file (all sheets, in order). -> [Line]."""
	out, header = [], None
	for cells in rows:
		if "Canal" in cells and "Centro" in cells and "Provincia" in cells:
			header = {k: cells.index(k) for k in ("Provincia", "Centro", "Canal")}
			continue
		if header is None or len(cells) <= max(header.values()) \
				or not (cells[header["Centro"]].strip() or cells[header["Canal"]].strip()):
			continue  # titles (the extension sheet's title follows the header of the first sheet) and empty rows
		province = province_name(cells[header["Provincia"]])
		site = cells[header["Centro"]].strip()
		try:
			channel = int(cells[header["Canal"]].strip())
		except ValueError:
			channel = None
		values = terrestrial_values(channel=channel)
		if not province or not site or values is None:
			stats["rows left out: no province, site or European channel"] += 1
			continue
		out.append(make_line(TERRESTRIAL, COUNTRY, province, values))
	return out


def parse(files, stats):
	"""files: {file name: path of the ODS file}. -> [Line]; ValueError when a file has no station rows."""
	if not files:
		raise ValueError("no ODS files")
	out = []
	for name, path in sorted(files.items()):
		try:
			lines = lines_of_rows(ods_rows(path), stats)
		except (zipfile.BadZipFile, ElementTree.ParseError, KeyError) as e:
			raise ValueError(f"{name}: not an ODS file ({type(e).__name__})") from None
		if not lines:
			raise ValueError(f"{name}: no station rows (Provincia, Centro, Canal)")
		out += lines
	return out


def read(folder):
	"""The check of terrestrial.xml: the ODS files of a folder; Centro (site), Canal (channel)."""
	data = empty()
	for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
		if not name.endswith(".ods"):
			continue
		header = None
		for cells in ods_rows(os.path.join(folder, name)):
			if "Canal" in cells and "Centro" in cells:
				header = cells
				continue
			if header and len(cells) > header.index("Canal"):
				add(data, cells[header.index("Centro")], whole(cells[header.index("Canal")]))
	return data


FEED = FeedSource("es-mtdfp", COUNTRY, TERRESTRIAL, "MTDFP, stations of the national DTT multiplexes (one ODS file per multiplex)",
	PAGE, PAGE, "ods", 10 * MB, parse,
	"general reuse conditions of the Spanish public sector (Ley 37/2007, Real Decreto 1495/2011; digital.gob.es/nota-legal,"
	" datos.gob.es/aviso-legal): commercial and non-commercial reuse, the source cited, the meaning not changed",
	ATTRIBUTION, pattern=r'href="(/content/dam/[^"]*/tdestatal/[^"/]*\.ods)"', multi=True)
REGIONAL_PAGE = PAGE.replace("estaciones-td-ambito-estatal", "estaciones-td-ambito-autonomico")
FEED_REGIONAL = FeedSource("es-mtdfpregional", COUNTRY, TERRESTRIAL,
	"MTDFP, stations of the regional DTT multiplexes of the autonomous communities (one ODS file per community)",
	REGIONAL_PAGE, REGIONAL_PAGE, "ods", 10 * MB, parse, FEED.terms, ATTRIBUTION,
	pattern=r'href="(/content/dam/[^"]*/tdautonomico/[^"/]*\.ods)"', multi=True)
CHECK = Source(COUNTRY, "MTDFP", PAGE, "es", "Spanish public sector reuse conditions (Ley 37/2007, datos.gob.es/aviso-legal)",
	ATTRIBUTION, index=PAGE, pattern=r'href="(/content/dam/[^"]*/tdestatal/[^"]*\.ods)"', read=read,
	workflow_feed=FEED.feed)
