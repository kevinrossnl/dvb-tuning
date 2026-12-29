"""Poland, cable: Telpol, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "PL"
PAGE = "https://telpol.net.pl/strefa-abonenta/1438-zmiana-czestotliwosci-nadawania-niektorych-kanalow"


def parse(data, stats):
	return _startvalues.parse(data, stats, "pl-telpol")


FEED = FeedSource("pl-telpol", COUNTRY, CABLE, "Telpol, change of the frequency of some channels (page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Telpol); only facts are taken", "Source: Telpol", start_values=True, maintainers=True, basis="operator")
