"""Netherlands, cable: DELTA, the start frequency of its 21 networks, kept by hand in curated/cables/start-values.json
(_startvalues.py). One feed, with one line for each network: no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "NL"
PAGE = "https://www.delta.nl/klantenservice/televisie/frequenties-en-netwerkwaarden/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "nl-delta")


FEED = FeedSource("nl-delta", COUNTRY, CABLE, "DELTA, Frequenties en netwerkwaarden (help page): start frequencies only", PAGE, PAGE, "json", MB, parse,
	"disclaimer: no copying, and no storing in a database, without consent (© DELTA); only facts are taken", "Source: DELTA", start_values=True, maintainers=True,
	basis="operator")
