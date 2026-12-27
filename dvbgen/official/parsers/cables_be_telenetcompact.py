"""Belgium, cable: Telenet, "Compact signaal instellen op je tv" (help page), delivered by the maintainers (FEED.maintainers).

The page has the values for a television without a box: "Frequentie: 290.000 kHz of 290 Mhz", "Modulatie: 256 QAM", "Symboolfrequentie: 6.875".
One line for the network "Telenet" (BE-telenet): the start frequency of a network scan, no list. The network ID depends on the region (two on the
page), so it is not written. The PDF of be-telenet has another start frequency; a page that gives the one of that PDF is refused, so one value of
the provider is never counted twice.
"""
import re

from ..common import CABLE, MB, FeedSource
from . import _scanvalues
from ._scanvalues import number

COUNTRY = "BE"
PAGE = "https://www2.telenet.be/residential/nl/klantenservice/tv-en-entertainment/installatie/compact-signaal-instellen-op-je-tv/"
FREQUENCY = re.compile(r"\bFrequentie:\s{0,5}(\d{2,3}[.,]?\d{3})\s?kHz", re.I)
SYMBOL_RATE = re.compile(r"\bSymboolfrequentie:\s{0,5}(\d[.,]?\d{3})\b", re.I)
MODULATION = re.compile(r"\bModulatie:\s{0,5}(\d{2,3})\s?QAM", re.I)
OF_THE_PDF = 322000  # kHz, cables_be_telenet.py


def parse(data, stats):
	"""data: the text of the page (bytes or text). -> [Line], one."""
	text = _scanvalues.text_of(data)
	khz = number(text, FREQUENCY, "frequency")
	if khz == OF_THE_PDF:
		raise ValueError("the start frequency is the one of the PDF (be-telenet): not counted twice")
	return [_scanvalues.line(COUNTRY, "Telenet", khz, number(text, SYMBOL_RATE, "symbol rate"), number(text, MODULATION, "modulation"))]


FEED = FeedSource("be-telenetcompact", COUNTRY, CABLE, "Telenet, \"Compact signaal instellen op je tv\" (help page): start frequency only", PAGE, PAGE, "txt",
	MB, parse, "© Telenet BV; only facts are taken", "Source: Telenet", start_values=True, maintainers=True, basis="operator")
