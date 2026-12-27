"""Sweden, cable: Köpings Kabel-TV, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "SE"
PAGE = "https://koping.net/tv/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "se-koping")


FEED = FeedSource("se-koping", COUNTRY, CABLE, "Köpings Kabel-TV, TV (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Köpings Kabel-TV); only facts are taken", "Source: Köpings Kabel-TV", start_values=True, maintainers=True,
	basis="operator")
