"""Netherlands, cable: SKP Pijnacker, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "NL"
PAGE = "https://skpnet.nl/support/instellen-televisiezenders-digitale-televisie/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "nl-skp")


FEED = FeedSource("nl-skp", COUNTRY, CABLE, "SKP Pijnacker, Instellen televisiezenders (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"disclaimer of the site not read (© SKP); only facts are taken", "Source: SKP", start_values=True, maintainers=True,
	basis="operator")
