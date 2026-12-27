"""Germany, cable: RFT kabel (Brandenburg an der Havel, Potsdam and other towns), "Senderliste" (PDF, dated).

Per frequency ("SK. 24 / 330 MHz", "K. 21 / 474 MHz") the programmes, each with symbol rate and modulation. One network
("RFT Kabel Brandenburg", the network cables.xml has), one line per frequency with the values of its programmes: a full
list for the towns the document names.
"""
import re

from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of

COUNTRY = "DE"
URL = "https://www.rftkabel.de/files/content/Downloads%20NEU/Senderliste/Senderliste-BRB.pdf"
CHANNEL = re.compile(r"/\s{0,5}(\d{3}) MHz\b")
VALUES = re.compile(r"\s(\d{4})\s{1,20}QAM (\d{2,3})\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	rows, mhz = [], None
	for row in text.splitlines():
		m = CHANNEL.search(row)
		if m:
			mhz = m.group(1)
		v = VALUES.search(row)
		if v and mhz is not None:
			rows.append((mhz, *v.groups()))
	return lines_of(COUNTRY, "RFT Kabel Brandenburg", rows, stats)


FEED = FeedSource("de-rftkabel", COUNTRY, CABLE, "RFT kabel, Senderliste (PDF)", URL, URL, "pdf", 10 * MB, parse,
	"no licence stated (© RFT Kabel Brandenburg GmbH); only facts are taken", "Source: RFT Kabel Brandenburg GmbH", basis="operator")
