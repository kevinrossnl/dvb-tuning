"""Poland, cable: Petrus, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "PL"
PAGE = "https://petrus.pl/strona/pomoc-cam/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "pl-petrus")


FEED = FeedSource("pl-petrus", COUNTRY, CABLE, "Petrus, tuning with a CAM module (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Petrus); only facts are taken", "Source: Petrus", start_values=True, maintainers=True, basis="operator")
