"""Romania, cable: Digi, guide for scanning with one brand of television (PDF), delivered by the maintainers (FEED.maintainers).

The guide has "Frecvenţă: 306000 KHz" and "Frecvenţă symbol: 6900 KS/s"; modulation and network ID stay on automatic, so they are not written. One line for the network
"DigiTV" of the open lists (RO-digitv): the start frequency of a network scan, no list. The picture beside the text shows another frequency as an example;
only the text counts.
"""
import re

from ..common import CABLE, MB, FeedSource, cable_values
from ..network_feed import make_line
from ._scanvalues import number

COUNTRY = "RO"
PAGE = "https://www.digi.ro/grila"
FREQUENCY = re.compile(r"Frecven[tţț][aă]:\s{0,5}(\d{6})\s?kHz", re.I)
SYMBOL_RATE = re.compile(r"Frecven[tţț][aă] (?:symbol|simbol):\s{0,5}(\d{4})\s?kS/s", re.I)


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line], one."""
	khz, rate = number(text, FREQUENCY, "frequency"), number(text, SYMBOL_RATE, "symbol rate")
	if not 110000 <= khz <= 862000 or rate not in (6875, 6900):
		raise ValueError(f"{khz} kHz with {rate} kBd is no line of a Romanian cable network")
	return [make_line(CABLE, COUNTRY, "DigiTV", cable_values(khz, rate))]


FEED = FeedSource("ro-digi", COUNTRY, CABLE, "Digi, guide for scanning (PDF): start frequency only", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© Digi Romania S.A.; only facts are taken", "Source: Digi Romania", start_values=True, maintainers=True, basis="operator")
