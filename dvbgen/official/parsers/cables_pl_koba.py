"""Poland, cable: Koba, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "PL"
PAGE = "https://www.koba.pl/porady/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "pl-koba")


FEED = FeedSource("pl-koba", COUNTRY, CABLE, "Koba, advice for DVB-C (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© KOBA Sp. z o.o.); only facts are taken", "Source: Koba", start_values=True, maintainers=True, basis="operator")
