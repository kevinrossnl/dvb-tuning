"""Netherlands, cable: CAI Harderwijk, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "NL"
PAGE = "https://www.caiharderwijk.nl/ons-cai-netwerk/veelgestelde-vragen/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "nl-harderwijk")


FEED = FeedSource("nl-harderwijk", COUNTRY, CABLE, "CAI Harderwijk, Veelgestelde vragen (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"terms of the site not read (© CAI Harderwijk); only facts are taken", "Source: CAI Harderwijk", start_values=True, maintainers=True,
	basis="operator")
