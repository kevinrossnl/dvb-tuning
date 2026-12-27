"""Germany, cable: Antennengemeinschaft Dittersdorf (Amtsberg, Saxony), "Kanalbelegungen" (PDF), entered by hand in
curated/cables/de-dittersdorf.json: the address has the month of the edition and the document is laid out by hand, so no
workflow fetches it.

One network, one line per digital channel with the symbol rate and modulation of the document. Left out, as the file says:
analogue television, DAB+, FM radio, free channels and the channels of the test cameras. A maintainer compares the file with the
document, sets "checked" and writes the feed again (docs/sources/cables-notes.md).
"""
import json

from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of

COUNTRY = "DE"
PAGE = "https://www.antennengemeinschaft-dittersdorf.de/kanaele.htm"
URL = "https://www.antennengemeinschaft-dittersdorf.de/downloads/2026-03_Kanalbelegungen.pdf"
FORMAT = 1


def parse(data, stats):
	"""data: the text or bytes of the file. -> [Line]. ValueError when it is not that file."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the channel list is not JSON") from None
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("country") != COUNTRY:
		raise ValueError(f"not a cable channel list of {COUNTRY} (format {FORMAT})")
	rows = [(mhz, doc["symbol_rate"], qam) for qam, freqs in doc["frequencies"].items() for mhz in freqs]
	if len({mhz for mhz, _, _ in rows}) != len(rows):
		raise ValueError("a frequency is there twice")
	return lines_of(COUNTRY, doc["name"], rows, stats)


FEED = FeedSource("de-dittersdorf", COUNTRY, CABLE, "Antennengemeinschaft Dittersdorf, Kanalbelegungen (entered by hand)", PAGE, URL, "json",
	MB, parse, "no terms of use stated; only facts are taken", "Source: Antennengemeinschaft Dittersdorf", maintainers=True,
	basis="operator")
