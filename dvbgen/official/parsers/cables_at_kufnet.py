"""Austria, cable: KufNet, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "AT"
PAGE = "https://www.kufnet.at/en/faqs/tv-faqs/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "at-kufnet")


FEED = FeedSource("at-kufnet", COUNTRY, CABLE, "KufNet, TV FAQs (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Stadtwerke Kufstein); only facts are taken", "Source: Stadtwerke Kufstein", start_values=True, maintainers=True,
	basis="operator")
