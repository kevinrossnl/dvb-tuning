"""Germany, cable: wilhelm.tel (Norderstedt, Hamburg), "Digitale TV-Senderliste mit Frequenzen" (PDF, dated).

One row per programme: name, languages, frequency (MHz), LCN, bouquet; at the bottom of every page "QAM Symbolrate:
6900 kB". One network ("wilhelm.tel"), one line per frequency in use: a full list. The document says QAM, not which, so
the lines have no modulation. The open lists have the provider under its former name (WTNET), on another raster (393, 401
... MHz instead of 394, 402 ...), so this is a network of its own.
"""
import re

from ..common import CABLE, MB, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "DE"
URL = "https://www.wilhelm-tel.de/fileadmin/user_upload/Documents/Fernsehen/Digitale_Senderliste_mit_Frequenzen.pdf"
ROW = re.compile(r"\s(\d{3})\s{1,40}\d{1,4}\s{1,20}(?:FreeTV|HaiD|Pay-TV)\b")
SYMBOL_RATE = re.compile(r"Symbolrate:\s{0,5}(\d{4})\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	rates = {int(r) for r in SYMBOL_RATE.findall(text)}
	if len(rates) != 1:
		raise ValueError(f"not one symbol rate: {sorted(rates)} (has the document changed?)")
	rate = rates.pop()
	freqs = sorted({int(m.group(1)) for m in map(ROW.search, text.splitlines()) if m})
	if not freqs:
		raise ValueError("no programmes with a frequency (has the document changed?)")
	out = []
	for mhz in freqs:
		if not 110 <= mhz <= 1100:
			stats["frequencies left out: outside the cable band"] += 1
			continue
		out.append(make_line(CABLE, COUNTRY, "wilhelm.tel", cable_values(mhz * 1000, rate)))
	return out


FEED = FeedSource("de-wilhelmtel", COUNTRY, CABLE, "wilhelm.tel, Digitale TV-Senderliste mit Frequenzen (PDF)", URL, URL,
	"pdf", 10 * MB, parse, "no licence stated (© wilhelm.tel GmbH); only facts are taken", "Source: wilhelm.tel", basis="operator")
