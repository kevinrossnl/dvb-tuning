"""Denmark, cable: Jordrup Antenneforening, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "DK"
PAGE = "https://jordrup.dk/jordrup-antenneforening/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "dk-jordrup")


FEED = FeedSource("dk-jordrup", COUNTRY, CABLE, "Jordrup Antenneforening (page of the association): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Jordrup Antenneforening); only facts are taken", "Source: Jordrup Antenneforening", start_values=True, maintainers=True,
	basis="operator")
