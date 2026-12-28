"""Germany, cable: Großantennengemeinschaft Burgstädt (GAG, Saxony), "Digitalprogramme" for Lunzenau (PDF, dated).

A block per channel with its frequency and modulation; the symbol rate and network ID are at the top (_channelblocks.py). One network, one
line per channel with programmes: a full list for Lunzenau. Also the two channels marked "Testkanal", as those of cables_de_satkabel.py.
The town of Burgstädt has a list of its own, which is not read.
"""
import re

from ..common import CABLE, MB, FeedSource
from ..dated import set_day
from ._channelblocks import lines_of_blocks

COUNTRY = "DE"
PAGE = "https://gag-burgstaedt.de/programm.html"
URL = "https://gag-burgstaedt.de/kanalbelegungen/digital_tvl.pdf"
NID = re.compile(r"\bNetwork ID: (\d{1,5})\b")
SINCE = re.compile(r"\bgültig ab (\d{2})\.(\d{2})\.(\d{4})\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	nids = {int(n) for n in NID.findall(text)}
	if len(nids) != 1 or max(nids) > 0xFFFF:
		raise ValueError("not one network ID (has the document changed?)")
	lines = lines_of_blocks(text, COUNTRY, "GAG Burgstädt Lunzenau", "Lunzenau", stats, 30, nid=nids.pop())
	set_day(stats, *("-".join(reversed(d)) for d in SINCE.findall(text)))
	return lines


FEED = FeedSource("de-burgstaedt", COUNTRY, CABLE, "GAG Burgstädt, Digitalprogramme Lunzenau (PDF)", PAGE, URL, "pdf", 10 * MB, parse,
	"imprint: downloads and copies only for personal, non-commercial use (© GAG Burgstädt); only facts are taken",
	"Source: Großantennengemeinschaft Burgstädt", basis="operator")
