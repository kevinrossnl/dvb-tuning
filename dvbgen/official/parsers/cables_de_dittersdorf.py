"""Germany, cable: Antennengemeinschaft Dittersdorf (Amtsberg, Saxony), "Kanalbelegungen" (PDF), entered by hand in
curated/cables/de-dittersdorf.json: the address has the month of the edition and the document is laid out by hand, so no
workflow fetches it.

One network, one line per digital channel with the symbol rate and modulation of the document. Left out, as the file says:
analogue television, DAB+, FM radio, free channels and the channels of the test cameras. A maintainer compares the file with the
document, sets "checked" and writes the feed again (docs/sources/cables-notes.md).
"""
from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of, read_list

COUNTRY = "DE"
PAGE = "https://www.antennengemeinschaft-dittersdorf.de/kanaele.htm"
URL = "https://www.antennengemeinschaft-dittersdorf.de/downloads/2026-03_Kanalbelegungen.pdf"


def parse(data, stats):
	"""data: the text or bytes of the file. -> [Line]. ValueError when it is not that file."""
	doc, rows = read_list(data, COUNTRY)
	return lines_of(COUNTRY, doc["name"], rows, stats)


FEED = FeedSource("de-dittersdorf", COUNTRY, CABLE, "Antennengemeinschaft Dittersdorf, Kanalbelegungen (entered by hand)", PAGE, URL, "json",
	MB, parse, "no terms of use stated; only facts are taken", "Source: Antennengemeinschaft Dittersdorf", maintainers=True,
	basis="operator")
