"""Romania, terrestrial: Radiocom (Societatea Națională de Radiocomunicații S.A., the state network operator), the
transmitters of the national multiplex MUX 1 (PDF, lista_emitatoare_dvbt2.pdf, linked from its page "DVB-T2 Televiziune
Digitală"; the edition of January 2021: the 228 transmitters put into use from November 2019 to December 2020).

Per row a number, the county (județ), the site, the allotment, the power (kW), the UHF channel and the date it was put
into use. Only facts are taken: the site, the county as the area of the line, and the channel (8 MHz). The page calls the
list that of the "DVB-T2 MUX1" project, so the system is DVB-T2; it states no PLP and no modes. pdftotext breaks the names
of two counties (Bistrița-Năsăud, Caraș-Severin) and long site names over two lines: a row is everything up to the next
number.

One network per site ("RO-<site>"). robots.txt allows the page and the file. No other multiplexes: not complete. The terms
of the site do not mention re-use (© Radiocom); only facts.
"""
import re

from ..common import MB, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import make_line

COUNTRY = "RO"
URL = "https://www.radiocom.ro/wp-content/materiale/lista_emitatoare_dvbt2.pdf"
PAGE = "https://www.radiocom.ro/despre-noi/dvb-t2-televiziune-digitala/"
HEAD = "MUX1 RADIOCOM"
COUNTIES = ("Alba", "Arad", "Argeș", "Bacău", "Bihor", "Bistrița-Năsăud", "Botoșani", "Brașov", "Brăila", "București", "Buzău",
	"Caraș-Severin", "Călărași", "Cluj", "Constanța", "Covasna", "Dâmbovița", "Dolj", "Galați", "Giurgiu", "Gorj", "Harghita",
	"Hunedoara", "Ialomița", "Iași", "Ilfov", "Maramureș", "Mehedinți", "Mureș", "Neamț", "Olt", "Prahova", "Satu Mare",
	"Sălaj", "Sibiu", "Suceava", "Teleorman", "Timiș", "Tulcea", "Vaslui", "Vâlcea", "Vrancea")
BROKEN = {c.split("-")[0]: c for c in COUNTIES if "-" in c}  # first part -> county, on two lines in the document
NUMBER = re.compile(r"\d{1,3}\.(?=\s)")
VALUES = re.compile(r"(\d{1,2}) (\d{1,3}(?:,\d+)?) (\d{1,2}) (\d\d\.\d\d\.\d{4})$")  # allotment, kW, channel, date
CEDILLA = str.maketrans("şţŞŢ", "șțȘȚ")


def rows(text):
	"""[[line, ...]]: the lines of every numbered row, without its number."""
	out = []
	for raw in text.translate(CEDILLA).splitlines():
		line = raw.strip()
		number = NUMBER.match(line)
		if number:
			out.append([line[number.end():]])
		elif line and out:
			out[-1].append(line)
	return out


def cells_of(row):
	"""-> ([(name, first of its line), ...] in reading order, the match of the values or None). Columns are two blanks or
	more apart."""
	names, values = [], None
	for line in row:
		cells = [c.strip() for c in line.split("  ") if c.strip()]
		if values is None:
			for i in range(len(cells)):
				values = VALUES.match(" ".join(" ".join(cells[i:]).split()))
				if values:
					cells = cells[:i]
					break
		names += [(c, i == 0) for i, c in enumerate(cells)]
	return names, values


def county_and_site(names):
	"""names of cells_of: Bistrița, Bistrița Heniu, Năsăud -> ('Bistrița-Năsăud', 'Bistrița Heniu'); (None, None) when it does
	not fit. The county is the first name of a line: of the row, or of its second line when the site begins above it."""
	texts = [name for name, _ in names]
	for i, (name, first) in enumerate(names):
		county = BROKEN.get(name, name)
		second = county.split("-")[1] if name in BROKEN else None
		if not first or county not in COUNTIES or (second and second not in texts[i + 1:]):
			continue
		if second:
			texts.pop(texts.index(second, i + 1))
		texts.pop(i)
		return county, " ".join(texts) or None
	return None, None


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	if HEAD not in " ".join(text.split()):
		raise ValueError(f"no heading {HEAD!r} in the text (has the document changed?)")
	out = []
	for row in rows(text):
		names, values = cells_of(row)
		if values is None:
			stats["rows left out: values missing"] += 1
			continue
		county, site = county_and_site(names)
		if not site:
			stats["rows left out: no county or site"] += 1
			continue
		channel = int(values.group(3))
		if not 21 <= channel <= 69:
			stats["rows left out: no UHF channel"] += 1
			continue
		out.append(make_line(TERRESTRIAL, COUNTRY, site, terrestrial_values(channel=channel, system=SYSTEM_DVB_T2), area=county))
	if not out:
		raise ValueError("no transmitter rows in the text (has the document changed?)")
	return out


FEED = FeedSource("ro-radiocom", COUNTRY, TERRESTRIAL, "Radiocom, transmitters of the DVB-T2 multiplex MUX 1 (PDF)", PAGE, URL,
	"pdf", 10 * MB, parse, "re-use not mentioned in the terms of the site (© Societatea Națională de Radiocomunicații S.A.); "
	"only facts are taken", "Source: Radiocom (Societatea Națională de Radiocomunicații S.A.)", basis="operator")
