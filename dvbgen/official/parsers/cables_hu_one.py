"""Hungary, cable: One (the network of the former UPC and Vodafone), guide of its Mediacard (PDF), delivered by the maintainers (FEED.maintainers).

The steps for a television give one set of values: "Frekvencia beírása: 346000 KHz", "Jelsebesség megadása: 6.9 MS/s vagy 6900 kS/s", "Moduláció
megadása: QAM 64". One network with one line: the start frequency of a network scan, no list, and the name says so (dvbgen/networks.py start_name()).
The guide has a table with a network ID per town; the frequency is the same for all, so there is one network without a network ID.
"""
import re

from ..common import CABLE, MB, FeedSource
from . import _scanvalues
from ._scanvalues import number

COUNTRY = "HU"
PAGE = "https://multimedia.one.hu/pdf/one/beuzemeles/tv/One-VF-MEDIACARD-hasznalati-utmutato-65x100-Online.pdf"
FREQUENCY = re.compile(r"Frekvencia beírása:\s{0,5}(\d{6})\s?kHz", re.I)
SYMBOL_RATE = re.compile(r"\b(\d{4})\s?kS/s")
MODULATION = re.compile(r"Moduláció megadása:\s{0,5}QAM\s?(\d{2,3})\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line], one."""
	from ...networks import start_name  # not at the top: dvbgen/networks.py reads this package
	return [_scanvalues.line(COUNTRY, start_name("One"), number(text, FREQUENCY, "frequency"), number(text, SYMBOL_RATE, "symbol rate"),
		number(text, MODULATION, "modulation"))]


FEED = FeedSource("hu-one", COUNTRY, CABLE, "One, guide of the Mediacard (PDF): start frequency only", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© One Magyarország; only facts are taken", "Source: One Magyarország", start_values=True, maintainers=True, basis="operator")
