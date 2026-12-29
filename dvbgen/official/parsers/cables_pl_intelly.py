"""Poland, cable: Intelly, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "PL"
PAGE = "https://www.arkusnet.pl/pomoc/telewizja/wsparcie-techniczne-3"


def parse(data, stats):
	return _startvalues.parse(data, stats, "pl-intelly")


FEED = FeedSource("pl-intelly", COUNTRY, CABLE, "Intelly, technical support for television (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© intelly.pl); only facts are taken", "Source: Intelly", start_values=True, maintainers=True, basis="operator")
