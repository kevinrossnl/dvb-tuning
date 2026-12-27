"""Hungary, terrestrial: NMHH (Nemzeti Média- és Hírközlési Hatóság, the regulator), the registers of broadcasting
stations with a valid licence, in English on english.nmhh.hu (HTML tables, "Last updated" on the page; also as PDF):

- "Stations in the national network of digital television broadcast (DVB-T and DVB-T2)": one table per country-wide
  network (A and B DVB-T, C, D and E DVB-T2; the caption of the table says which), with site, channel, polarisation;
- "Local and regional DVB-T in operations": one table of local stations, with site, channel, polarisation and the
  name of the programme (not read).

One network per site ("HU-<site>", as the regions of terrestrial.xml are named after sites), one line per channel;
system from the caption of the table (DVB-T or DVB-T2), bandwidth from the band (UHF: 8 MHz). The pages are read
directly (two fixed addresses); the PDF copies are not needed.
"""
import re

from ..common import MB, SYSTEM_DVB_T, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, html_tables, terrestrial_values
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "HU"
NATIONAL = ("https://english.nmhh.hu/article/185570/"
	"Stations_in_the_national_network_of_digital_television_broadcast_DVBT_and_DVBT2")
LOCAL = "https://english.nmhh.hu/article/185569/Local_and_regional_DVBT_in_operations"
UPDATED = re.compile(r"Last updated:\s*(\d{1,2} [A-Z][a-z]+ \d{4})")


def updated(text):
	"""The "Last updated" date of a page, as the page writes it, or None."""
	m = UPDATED.search(text if isinstance(text, str) else text.decode("utf-8", "replace"))
	return m.group(1) if m else None


def system_of(caption, local):
	"""DVB-T2 or DVB-T from the caption of a table ("DVB-T2 stations in operation ..."); the local page has only DVB-T."""
	if re.search(r"DVB-T2", caption):
		return SYSTEM_DVB_T2
	if re.search(r"DVB-T\b", caption) or local:
		return SYSTEM_DVB_T
	return None


def lines_of_page(data, local, stats):
	out = []
	for table in html_tables(data):
		rows = [[text for text, _ in row] for row in table["rows"]]
		header = next((r for r in rows if "Site" in r and "Channel" in r), None)
		if header is None:
			continue
		site_col, channel_col = header.index("Site"), header.index("Channel")
		system = system_of(table["caption"], local)
		for row in rows:
			if row is header or len(row) <= max(site_col, channel_col) or not re.fullmatch(r"\d+", row[0].strip()):
				continue
			site = re.sub(r"\s+", " ", row[site_col]).strip()
			try:
				channel = int(row[channel_col].strip())
			except ValueError:
				channel = None
			values = terrestrial_values(channel=channel, system=system)
			if not site or values is None:
				stats["rows left out: no site or no European channel"] += 1
				continue
			out.append(make_line(TERRESTRIAL, COUNTRY, site, values))
	return out


def parse(files, stats):
	"""files: {file name: path} of the two pages. -> [Line]; ValueError when a page has no station rows."""
	out, dates = [], []
	for name in ("national.html", "local.html"):
		if name not in files:
			raise ValueError(f"{name} missing")
		with open(files[name], "rb") as f:
			page = f.read()
		lines = lines_of_page(page, name == "local.html", stats)
		dates.append(updated(page))
		if not lines:
			raise ValueError(f"{name}: no station rows (Site, Channel)")
		out += lines
	set_day(stats, *dates)
	return out


FEED = FeedSource("hu-nmhh", COUNTRY, TERRESTRIAL,
	"NMHH, registers of DVB-T/DVB-T2 broadcasting stations (national networks A-E, local and regional; HTML)", NATIONAL,
	NATIONAL, "html", 4 * MB, parse,
	"no licence stated (© NMHH, Nemzeti Média- és Hírközlési Hatóság); a public register; only facts are taken",
	"Source: NMHH (Nemzeti Média- és Hírközlési Hatóság)", multi=True,
	files=(("national.html", NATIONAL), ("local.html", LOCAL)),
	# complete: the national networks A-E and the local and regional stations; the only lines it would remove are above 694 MHz (from before the 700 MHz move); guard baseline
	complete=True)
