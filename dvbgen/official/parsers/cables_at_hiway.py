"""Austria, cable: HiWay (Stadtwerke Kapfenberg, Styria), "Kabel TV Digital Programme" (PDF per network), linked from one page.

Two columns of programmes: number, name, frequency (MHz). Under the table of some networks is a line with the values of the
network ("Netzwerkfrequenz: 306 MHz | Symbolrate: 6900 | Netzwerk ID: 111 | Modulation: 256 QAM"). Only the lists with that line
are read. They are those of Kapfenberg and of Frohnleiten, with the same frequencies, so they are one network ("HiWay", as in
the open lists), one line per frequency. Two lists with other frequencies are refused: then they are two networks, and each
needs a name. The lists of Fölz and Vordernberg have no such line and other frequencies, so they are left out. The other PDF
files of the page have no table of programmes and are not read either.
"""
import re

from .. import fetch
from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "AT"
PAGE = "https://www.hiway.at/programmlisten.html"
TITLE = "Kabel TV Digital Programme"
VALUES = re.compile(r"Netzwerkfrequenz: (\d{3}) MHz \| Symbolrate: (\d{4}) \| Netzwerk ID: (\d{1,5}) \| Modulation: (\d{2,3}) QAM")
# A number of three digits with a column of its own. The numbers of the programmes stay below the first frequency.
CELL = re.compile(r"(?<=\s\s)([3-9]\d\d)(?=\s|$)")


def lines_of(text):
	"""text: pdftotext -layout of one list. -> [Line], or None without the values of the network."""
	values = {tuple(map(int, m)) for m in VALUES.findall(text)}
	if not values:
		return None
	if len(values) > 1:
		raise ValueError("two sets of values for one network")
	(start, rate, nid, qam), = values
	freqs = {int(mhz) for mhz in CELL.findall(text)}
	wrong = sorted(f for f in freqs if (f - 306) % 8 or f > 862)
	if qam not in QAM or nid > 0xFFFF or wrong or start not in freqs:
		raise ValueError(f"not the frequencies of a cable network (start {start} MHz, QAM{qam}, off the raster: {wrong[:5]})")
	return [make_line(CABLE, COUNTRY, "HiWay", cable_values(mhz * 1000, rate, qam), nid=nid) for mhz in sorted(freqs)]


def parse(files, stats):
	"""files: {file name: path} of the PDF files. -> [Line]; ValueError without a list that has the values of its network."""
	found = []
	for name, path in sorted(files.items()):
		with open(path, "rb") as f:
			text = fetch.pdf_text(f.read())
		if TITLE not in text:
			stats["files left out: no list of programmes"] += 1
			continue
		try:
			lines = lines_of(text)
		except ValueError as e:
			raise ValueError(f"{name}: {e} (has the document changed?)") from None
		if lines is None:
			stats["lists left out: without symbol rate and network ID"] += 1
			continue
		if found and lines != found:
			raise ValueError(f"{name}: other frequencies or values than the list before it (two networks now?)")
		found = lines
	if not found:
		raise ValueError("no list with the values of its network (has the document changed?)")
	return found


FEED = FeedSource("at-hiway", COUNTRY, CABLE, "HiWay, Kabel TV Digital Programme (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"the imprint calls the content free to use (\"frei nutzbar\"), without a licence; only facts are taken", "Source: HiWay (Stadtwerke Kapfenberg)",
	pattern=r'href="([^"\s<>]{1,300}\.pdf)"', multi=True, basis="operator")
