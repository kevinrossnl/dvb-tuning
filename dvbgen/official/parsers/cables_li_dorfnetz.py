"""Liechtenstein, cable: Dorfnetz (the cable network of TV-COM AG), "TV-Senderliste mit Frequenzen" (PDF), linked from
the downloads page (the address has the upload month and the date of the list, so the link is taken from the page at
every run).

Per programme the channel with its frequency in MHz ("S30 (378)", "CH28 (530)"; once without brackets), and one line
with the values of the network: "Netzwerk-ID:335 | QAM:QAM256 | Symbolrate:6900". One network ("Kabel Dorfnetz",
LI-kabeldorfnetz: the network cables.xml has), one line per frequency in use, with that symbol rate, QAM and network
ID: a full list. Not read: the programmes and the contact lines of the document.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "LI"
PAGE = "https://dorfnetz.li/downloads/"
CHANNEL = re.compile(r"\b(?:S|CH|K)\d{1,2}\s+\(?(\d{3})\)?(?=\s|$)")
NETWORK = re.compile(r"Netzwerk-ID:\s*(\d{1,5})\s*\|\s*QAM:\s*QAM\s*(\d{2,3})\s*\|\s*Symbolrate:\s*(\d{4})", re.I)


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	m = NETWORK.search(text)
	if not m:
		raise ValueError("no line with network ID, QAM and symbol rate (has the document changed?)")
	nid, qam, rate = int(m.group(1)), int(m.group(2)), int(m.group(3))
	if qam not in QAM or nid > 0xFFFF:
		raise ValueError(f"QAM {qam} / network ID {nid} not valid")
	freqs = sorted({int(f) for f in CHANNEL.findall(text)})
	if not freqs:
		raise ValueError("no channels with a frequency (has the document changed?)")
	out = []
	for mhz in freqs:
		if not 40 <= mhz <= 1100:
			stats["frequencies left out: outside the cable band"] += 1
			continue
		out.append(make_line(CABLE, COUNTRY, "Kabel Dorfnetz", cable_values(mhz * 1000, rate, qam), nid=nid))
	return out


FEED = FeedSource("li-dorfnetz", COUNTRY, CABLE, "Dorfnetz (TV-COM AG), TV-Senderliste mit Frequenzen (PDF)", PAGE, PAGE,
	"pdf", 10 * MB, parse, "no licence stated (© TV-COM AG); only facts are taken", "Source: Dorfnetz (TV-COM AG)",
	pattern=r'href="(https://dorfnetz\.li/wp-content/uploads/[^"]{0,100}Senderliste[^"]{0,100}Frequenz[^"]{0,100}\.pdf)"')
