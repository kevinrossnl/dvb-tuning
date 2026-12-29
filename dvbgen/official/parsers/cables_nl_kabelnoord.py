"""Netherlands, cable: Kabelnoord, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "NL"
PAGE = "https://www.kabelnoord.nl/nieuws/algemeen/netwerkcode-9100"


def parse(data, stats):
	return _startvalues.parse(data, stats, "nl-kabelnoord")


FEED = FeedSource("nl-kabelnoord", COUNTRY, CABLE, "Kabelnoord, Netwerkcode 9100 (news page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"disclaimer: no copying of any part of the site without consent (© Kabelnoord); only facts are taken", "Source: Kabelnoord", start_values=True, maintainers=True,
	basis="operator")
