"""Monaco, cable: Monaco Telecom, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "MC"
PAGE = "https://monaco-telecom.mc/en/support-mt/television-support/the-universal-television-service-support/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "mc-monacotelecom")


FEED = FeedSource("mc-monacotelecom", COUNTRY, CABLE, "Monaco Telecom, universal television service (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Monaco Telecom); only facts are taken", "Source: Monaco Telecom", start_values=True, maintainers=True,
	basis="operator")
