"""Slovenia, cable: Telemach, guide of its D3 module (PDF), delivered by the maintainers (FEED.maintainers).

The guide has one set of values for a television that finds nothing by itself: "Frekvenca: 434000kHz", "Modulacija: 64 QAM", "Simbolna hitrost: 6875",
"ID omrežja (ONID): 501". One network with one line: the start frequency of a network scan, no list, and the name says so
(dvbgen/networks.py start_name()).
"""
import re

from ..common import CABLE, MB, FeedSource
from . import _scanvalues
from ._scanvalues import number

COUNTRY = "SI"
PAGE = "https://telemach.si/wp-content/uploads/2020/08/D3cam-navodila.pdf"
FREQUENCY = re.compile(r"Frekvenca:\s{0,5}(\d{6})\s?kHz", re.I)
SYMBOL_RATE = re.compile(r"Simbolna hitrost:\s{0,5}(\d{4})\b", re.I)
MODULATION = re.compile(r"Modulacija:\s{0,5}(\d{2,3})\s?QAM", re.I)
NETWORK_ID = re.compile(r"ID omrežja(?: \(ONID\))?:\s{0,5}(\d{1,5})\b", re.I)


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line], one."""
	from ...networks import start_name  # not at the top: dvbgen/networks.py reads this package
	return [_scanvalues.line(COUNTRY, start_name("Telemach"), number(text, FREQUENCY, "frequency"), number(text, SYMBOL_RATE, "symbol rate"),
		number(text, MODULATION, "modulation"), number(text, NETWORK_ID, "network ID"))]


FEED = FeedSource("si-telemach", COUNTRY, CABLE, "Telemach, guide of the D3 module (PDF): start frequency only", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© Telemach; only facts are taken", "Source: Telemach", start_values=True, maintainers=True, basis="operator")
