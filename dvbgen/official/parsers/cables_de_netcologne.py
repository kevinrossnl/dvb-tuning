"""Germany, cable: NetCologne (Cologne, Bonn, Aachen), "Ihre digitalen Programme auf einen Blick" (PDF, dated).

Two columns of programmes with channel and frequency ("S26/346", "K22/482"). One network ("NetCologne", the network
cables.xml has), one line per frequency: a full list. The document has no modulation, so the lines have none, and no symbol
rate, which a cable tuner needs: it is the one oe-alliance gives for every line of the same network (SYMBOL_RATE), so it is no
confirmation of it. A row whose channel and frequency do not fit (a slip in the document) is left out.
"""
import re

from ..common import CABLE, MB, FeedSource, cable_values, left_out
from ..network_feed import make_line

COUNTRY = "DE"
URL = ("https://www.netcologne.de/cms/api/fileadmin/user_upload/privatkunden/pdf/programmbelegungen-senderlisten/"
	"digitale-kanalbelegung.pdf")
SYMBOL_RATE = 6900  # kBd, from the list of NetCologne in the cables.xml of oe-alliance
CELL = re.compile(r"\b([SK])(\d{2})/(\d{3})\b")


def channel_mhz(band, number):
	"""The centre frequency of a channel of this network (MHz), an 8 MHz raster in every band; None for no channel."""
	if band == "K":
		return 306 + 8 * number if 21 <= number <= 69 else None
	if 2 <= number <= 10:
		return 97 + 8 * number
	return 138 + 8 * number if 21 <= number <= 41 else None


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	cells = sorted({(int(mhz), band, int(n)) for band, n, mhz in CELL.findall(text)})
	if not cells:
		raise ValueError("no programmes with a channel and frequency (has the document changed?)")
	out = []
	for mhz, band, number in cells:
		line = make_line(CABLE, COUNTRY, "NetCologne", cable_values(mhz * 1000, SYMBOL_RATE))
		if channel_mhz(band, number) != mhz:
			left_out(stats, "left out: channel and frequency do not agree", "implausible", line,
				"the frequency is not the one of the channel", channel=f"{band}{number:02d}")
			continue
		out.append(line)
	return out


FEED = FeedSource("de-netcologne", COUNTRY, CABLE, "NetCologne, digitale Kanalbelegung (PDF)", URL, URL, "pdf", 10 * MB, parse,
	"no licence stated (© NetCologne GmbH); only facts are taken; the symbol rate is from the list of this network in oe-alliance",
	"Source: NetCologne (symbol rate: oe-alliance)", basis="operator")
