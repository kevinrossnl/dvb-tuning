"""Netherlands, terrestrial: Rijksinspectie Digitale Infrastructuur (RDI, the regulator), "Overzicht DAB+ en DVB-T2
zenders": the transmitter list as text ("zenderlijst-totaal-<date>.txt", ";"-separated, CRLF), linked from the document
page (the file name has the date of the edition, so the link is taken from the page at every run). rdi.nl is under CC0
1.0 (rdi.nl/service/copyright).

Columns: Opstelpunt (the site); Coord OL; Coord NB; Kanaal; Bandgrenzen; ERP(kW); Eff.Hoogte; Polarisatie; Provincie.
The list has the DAB+ transmitters (channels 5A-13F, band III) next to the DVB-T2 transmitters (UHF channels 21-48):
only the rows with a whole channel number in UHF are taken. DVB-T2 is the only terrestrial television technique in the
Netherlands (the page says so), so the system is DVB-T2; bandwidth 8 MHz. The list has no multiplex or operator column.

One network per site ("NL-<site>", as the regions of terrestrial.xml are named after towns). A site with two masts or
a mast name ("Den Haag 1", "Den Haag 2", "Amsterdam_Hemweg", "Utrecht - Galghenwer") is one network named after the
town: a number at the end, and what follows "_" or " - ", are left out of the name. The area of a site
(dvbgen/regions.py) is its Provincie.
"""
import re

from ..common import MB, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import make_line

COUNTRY = "NL"
PAGE = "https://www.rdi.nl/documenten/2024/08/13/overzicht-dab-en-dvb-t2-zenders"
COLUMNS = ("Opstelpunt", "Kanaal")


def site_name(text):
	"""'Den Haag 1' -> 'Den Haag', 'Amsterdam_Hemweg' -> 'Amsterdam', 'Utrecht - Galghenwer' -> 'Utrecht',
	'TJERKGAAST' -> 'Tjerkgaast'."""
	text = re.split(r"_| - ", str(text or ""), maxsplit=1)[0]
	text = re.sub(r"\s+\d+$", "", re.sub(r"\s+", " ", text).strip())  # NOSONAR - polynomial at worst; page text of a size limit, in CI only
	return text.title() if text.isupper() else text


def parse(data, stats):
	"""data: the text file (bytes). -> [Line]."""
	text = data.decode("utf-8-sig", "replace")
	rows = [line.split(";") for line in text.splitlines() if line.strip()]
	if not rows or not all(c in [x.strip() for x in rows[0]] for c in COLUMNS):
		raise ValueError(f"no header with {', '.join(COLUMNS)} (has the file changed?)")
	head = [x.strip() for x in rows[0]]
	site_col, channel_col = head.index("Opstelpunt"), head.index("Kanaal")
	province_col = head.index("Provincie") if "Provincie" in head else None
	out = []
	for row in rows[1:]:
		if len(row) <= max(site_col, channel_col):
			stats["rows left out: too few columns"] += 1
			continue
		channel = row[channel_col].strip()
		if not re.fullmatch(r"\d{2}", channel):
			stats["rows left out: DAB+ (band III channel)"] += 1
			continue
		values = terrestrial_values(channel=int(channel), system=SYSTEM_DVB_T2)
		site = site_name(row[site_col])
		if not site or values is None or not 21 <= int(channel) <= 69:
			stats["rows left out: no site or no UHF channel"] += 1
			continue
		province = row[province_col].strip() if province_col is not None and province_col < len(row) else ""
		out.append(make_line(TERRESTRIAL, COUNTRY, site, values, area=province or None))
	if not out:
		raise ValueError("no DVB-T2 rows in the file (has it changed?)")
	return out


FEED = FeedSource("nl-rdi", COUNTRY, TERRESTRIAL, "RDI, Overzicht DAB+ en DVB-T2 zenders (text file, the DVB-T2 rows)", PAGE,
	PAGE, "txt", 2 * MB, parse, "CC0 1.0 (rdi.nl/service/copyright); only facts are taken",
	"Source: Rijksinspectie Digitale Infrastructuur (RDI)",
	pattern=r'href="(https://www\.rdi\.nl/[^"]*/overzicht-dab-en-dvb-t2-zenders/[^"/]*\.txt)"',
	# complete (2026-12-21): every multiplex at every site (5 or 6 channels at each of the 51 sites of
	# 2026-12-20), guard baseline in guard-baseline.json; docs/sources/cables-terrestrial-official.md "Complete lists"
	complete=True)
