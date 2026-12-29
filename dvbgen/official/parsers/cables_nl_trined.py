"""Netherlands, cable: TriNed, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "NL"
PAGE = "https://trined.nl/particulier/instellingen/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "nl-trined")


FEED = FeedSource("nl-trined", COUNTRY, CABLE, "TriNed, Instellingen (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"terms of the site not read (© TriNed); only facts are taken", "Source: TriNed", start_values=True, maintainers=True,
	basis="operator")
