"""Germany, cable: Dachau CityCom, "Kabel TV-/Radio-Senderliste" (PDF), linked from the download page (the address has the date
of the edition, so the link is taken from the page at every run).

"Technische Daten für Sendersuchlauf": symbol rate, modulation and network ID, the same for the whole network; then tables of the
programmes with their frequency (free ones, the package Kabel-HD, all by frequency, radio). One network, one line per
frequency. The document says that the network also has the programmes of Sky, but gives no frequencies for them, so the list
need not be complete.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "DE"
PAGE = "https://www.dachau-citycom.de/service-hilfe/downloadcenter"
SCAN = tuple(re.compile(p) for p in (r"Symbolrate:\s{0,9}(\d[.,]?\d{3})\b", r"Modulation:\s{0,9}QAM\s?(\d{2,3})\b", r"Netz-ID:\s{0,9}(\d{1,5})\b"))
TABLES = "Senderübersicht"
FREQUENCY = re.compile(r"(?:^|\s{2})([1-8]\d{2})(?=\s{2}|\s*$)", re.M)  # NOSONAR - the alternatives are grouped: two blanks, or the end of the line (a cell of its own, not a number in a name)


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	values = []
	for pattern in SCAN:
		hits = {int(re.sub(r"[.,]", "", v)) for v in pattern.findall(text)}
		if len(hits) != 1:
			raise ValueError("not one symbol rate, modulation and network ID (has the document changed?)")
		values.append(hits.pop())
	rate, qam, nid = values
	freqs = sorted({int(f) for f in FREQUENCY.findall(text.partition(TABLES)[2])})
	if not freqs or qam not in QAM:
		raise ValueError("no programmes with a frequency (has the document changed?)")
	out = []
	for mhz in freqs:
		if mhz % 8 != 2:  # the 8 MHz raster of the network: 266, 274 ...
			stats["numbers left out: no channel of the raster"] += 1
			continue
		out.append(make_line(CABLE, COUNTRY, "Dachau CityCom", cable_values(mhz * 1000, rate, qam), nid=nid))
	return out


FEED = FeedSource("de-dachau", COUNTRY, CABLE, "Dachau CityCom, Kabel TV-/Radio-Senderliste (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"imprint: the content of the site may not be copied or passed on for commercial purposes (© Dachau CityCom GmbH); only facts are taken",
	"Source: Dachau CityCom GmbH",
	pattern=r'href="((?:https://www\.dachau-citycom\.de)?/fileadmin/[^"]*/Senderlisten/[^"/]*TV-Radio-Senderliste[^"/]*\.pdf)"',
	basis="operator")
