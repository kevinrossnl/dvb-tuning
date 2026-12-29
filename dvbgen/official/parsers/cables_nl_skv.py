"""Netherlands, cable: SKV (Veendam), the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "NL"
PAGE = "https://www.skv.nl/zenderlijst/Zenderlijst_Basis+Plus%202026.pdf"


def parse(data, stats):
	return _startvalues.parse(data, stats, "nl-skv")


FEED = FeedSource("nl-skv", COUNTRY, CABLE, "SKV, Zenderlijst 2026 (PDF): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no terms in the document (© SKV); only facts are taken", "Source: SKV", start_values=True, maintainers=True,
	basis="operator")
