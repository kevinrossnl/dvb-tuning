"""Germany, terrestrial: dvb-t2hd.de (the DVB-T2 HD project of ARD, ZDF and freenet TV), "DVB-T2 Standort- und
Kanalübersicht" (PDF).

The text of the PDF (pdftotext -layout) has one row per transmitter site: Bundesland (with the neighbouring state in
brackets for some sites), the ARD broadcaster, the site name, the polarisation and the channels of the multiplexes
(ARD, ARD/Dritte, ZDF, freenet TV 1-3; "30+46" = two channels). The column widths differ per page, and only the set of
channels per site matters here, so the channels are taken in the order of the row. A row whose channels continue on the
next line (a second line with only a polarisation and channels) gets them too. One network per site
("DE-<site>"), one line per channel; system DVB-T2 (the document is the DVB-T2 list), bandwidth 8 MHz. The area of a
site (dvbgen/regions.py) is the Bundesland of its row (STATES; the neighbouring state in brackets is not used).
"""
import re
from collections import Counter

from ..common import MB, NOT_UNDERSTOOD, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "DE"
NAMES = {"BB": "Brandenburg", "BE": "Berlin", "BW": "Baden-Württemberg", "BY": "Bayern", "HB": "Bremen", "HE": "Hessen",
	"HH": "Hamburg", "MV": "Mecklenburg-Vorpommern", "NI": "Niedersachsen", "NW": "Nordrhein-Westfalen",
	"RP": "Rheinland-Pfalz", "SH": "Schleswig-Holstein", "SL": "Saarland", "SN": "Sachsen", "ST": "Sachsen-Anhalt",
	"TH": "Thüringen"}
STATES = "|".join(NAMES)
ROW = re.compile(r"^\s{0,3}(" + STATES + r")(?:\s*\([A-Z]{2,3}\))?\s+([A-Za-z]{2,4})\s+(\S.*)$")
REST = re.compile(r"^(.*?\S)\s{2,}(?:(H/V|H|V)\s+)?([\d+][\d+\s]*)$")  # NOSONAR - polynomial at worst; page text of a size limit, in CI only
CONTINUATION = re.compile(r"^\s+(?:(H/V|H|V)\s+)?(\d{1,2}(?:\+\d{1,2})?(?:\s+\d{1,2}(?:\+\d{1,2})?)*)\s*$")
STAND = re.compile(r"Stand:\s*(\d{1,2})\.(\d{1,2})\.(\d{4})")


def stand(text):
	"""The date of the list ("Stand: 03.11.2026") as ISO date, or None."""
	m = STAND.search(text)
	return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


def rows(text):
	"""-> [(site, [channels])] in the order of the document."""
	return [(site, chans) for site, chans, _ in sites(text)]


def sites(text, stats=None):
	"""-> [(site, [channels], Bundesland)] in the order of the document. A row of a site without readable channels is counted
	in stats."""
	stats = Counter() if stats is None else stats
	out = []
	last = None
	for raw in text.replace("\f", "\n").splitlines():
		m = ROW.match(raw)
		if m:
			r = REST.match(m.group(3).rstrip())
			if not r:
				stats[NOT_UNDERSTOOD] += 1
				last = None
				continue
			site = re.sub(r"\s+", " ", r.group(1)).strip()
			found = [int(x) for x in re.findall(r"\d+", r.group(3))]
			last = (site, found, NAMES[m.group(1)])
			out.append(last)
			continue
		c = CONTINUATION.match(raw)
		if c and last is not None:
			last[1].extend(int(x) for x in re.findall(r"\d+", c.group(2)))
			continue
		if raw.strip():
			last = None
	return out


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	found = sites(text, stats)
	if not found:
		raise ValueError("no transmitter rows in the text (has the layout of the PDF changed?)")
	set_day(stats, stand(text))
	out = []
	for site, chans, state in found:
		for ch in chans:
			values = terrestrial_values(channel=ch, system=SYSTEM_DVB_T2)
			if values is None:
				stats["channels left out: not a European UHF/VHF channel"] += 1
				continue
			out.append(make_line(TERRESTRIAL, COUNTRY, site, values, area=state))
	return out


FEED = FeedSource("de-dvbt2hd", COUNTRY, TERRESTRIAL, "DVB-T2 HD, DVB-T2 Standort- und Kanalübersicht (PDF)",
	"https://www.dvb-t2hd.de/downloads", "https://www.dvb-t2hd.de/downloads", "pdf", 10 * MB, parse,
	"no licence stated (© DVB-T2 HD initiative, \"ohne Gewähr\"); only facts are taken",
	"Source: DVB-T2 HD (dvb-t2hd.de, ARD Digital)",
	pattern=r'href="(/files/[^"]*DVB-T2_Standort-_und_Kanaluebersicht_\d{4}\.pdf)"')
