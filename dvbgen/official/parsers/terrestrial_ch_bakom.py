"""Switzerland, terrestrial: BAKOM (Bundesamt für Kommunikation), the regulator, "DVB-T Betriebsdaten der Schweiz": the operating data of the transmitters
of digital television (PDF, a new edition a few times a year, linked on its page of the transmitter sites). The address of an edition has its date and
another code every time, so the maintainers deliver the feed (FEED.maintainers).

The national network of SRG ended in June 2019. What is left are local multiplexes: in October 2026 five rows, three multiplexes on channels 31 and 34 at
three sites, one of them in France for the region of Geneva. One region per site, every channel once (a multiplex can have a row per polarization).

DVB-T or DVB-T2 is not stated per multiplex: "DVB-T" is only in the title, as the name of the service. So that stays open.

Nothing is guessed: ValueError, and the feed of before stays, for another title or heading, a row that can not be read, a channel outside 21 to 48, no row at
all, or a site that is not in SITES. A site is known by its Swiss coordinates, because its name goes over two lines of the table; a new one gets its name here.
"""
import re

from ..common import MB, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import make_line

COUNTRY = "CH"
PAGE = "https://www.bakom.admin.ch/de/standorte-von-sendeanlagen"
SITES = {
	(2754815, 1239015): "Altstätten (Hoher Kasten)",
	(2499102, 1142962): "Gingins (La Barillette)",
	(2503398, 1111191): "Genève (Monnetier-Mornex)",
}
TITLE = re.compile(r"DVB-T\s+Betriebsdaten\s+der\s+Schweiz")
HEADING = re.compile(r"Kanal\s+Pol\.\s+ERP\s+AGL\s+Longitude\s+Latitude\s+Coord X\s+Coord Y")
COORDINATES = re.compile(r"\b(2\d{6})\s+(1\d{6})\b")
ROW = re.compile(r"\s(\d\d)\s+[HV]\s+-?\d+(?:\.\d+)?\s+\d+\s+\d+\.\d+\s+\d+\.\d+\s+(2\d{6})\s+(1\d{6})\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	if not TITLE.search(text) or not HEADING.search(text):
		raise ValueError("not the operating data of digital television, or another heading (has the document changed?)")
	found = set()
	for line in text.splitlines():
		if not COORDINATES.search(line):
			continue
		m = ROW.search(line)
		if not m or not 21 <= int(m[1]) <= 48:
			raise ValueError(f"a row that can not be read: {' '.join(line.split())[:80]!r}")
		site = SITES.get((int(m[2]), int(m[3])))
		if site is None:
			raise ValueError(f"a site that has no name here yet, at {m[2]} {m[3]}")
		found.add((site, int(m[1])))
	if not found:
		raise ValueError("no row of a transmitter (has the document changed?)")
	return [make_line(TERRESTRIAL, COUNTRY, site, terrestrial_values(channel=c, country=COUNTRY)) for site, c in sorted(found)]


FEED = FeedSource("ch-bakom", COUNTRY, TERRESTRIAL, "BAKOM, operating data of the transmitters of digital television (PDF)", PAGE, PAGE, "pdf", 5 * MB, parse,
	"© Bundesamt für Kommunikation (disclaimer.admin.ch); only facts are taken", "Source: Bundesamt für Kommunikation (BAKOM)", maintainers=True)
