"""Germany, cable: Stadtwerke Engen, "Technische Programmliste" (PDF), linked from the page of the cable television (the
address has the date of the edition, so the link is taken from the page at every run).

Per frequency the programmes, once with "330 6900 256QAM S24" (MHz, symbol rate, modulation, channel). One network, one line
per frequency: a full list. The text of the PDF repeats the values of the first group on other pages, where the page does
not show them; that adds no line. Only the television and radio programmes, no frequencies of the internet service.
"""
import re

from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of

COUNTRY = "DE"
PAGE = "https://www.stadtwerke-engen.de/produkte/kabelfernsehen/"
ROW = re.compile(r"\s(\d{3})\s{1,20}(\d{4})\s{1,20}(\d{2,3})QAM\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	return lines_of(COUNTRY, "Stadtwerke Engen", ROW.findall(text), stats)


FEED = FeedSource("de-engen", COUNTRY, CABLE, "Stadtwerke Engen, Technische Programmliste (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"imprint: the content of the site may not be copied or passed on for commercial purposes (© Stadtwerke Engen GmbH); only facts are taken",
	"Source: Stadtwerke Engen GmbH",
	pattern=r'href="((?:https://www\.stadtwerke-engen\.de)?/wp-content/uploads/[^"]*Technische-Programmliste-Engen[^"/]*\.pdf)"',
	basis="operator")
