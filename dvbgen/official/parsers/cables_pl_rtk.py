"""Poland, cable: RTK Nowy Sącz, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "PL"
PAGE = "https://rtk.pl/wsparcie-techniczne/zmiana-czestotliwosci/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "pl-rtk")


FEED = FeedSource("pl-rtk", COUNTRY, CABLE, "RTK Nowy Sącz, change of the frequencies (page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© RTK Nowy Sącz); only facts are taken", "Source: RTK Nowy Sącz", start_values=True, maintainers=True, basis="operator")
