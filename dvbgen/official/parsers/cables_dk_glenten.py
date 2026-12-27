"""Denmark, cable: Glenten, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "DK"
PAGE = "https://glenten.dk/om-glenten/guides/kanalsoegning-paa-tv-trin-for-trin-til-samsung-lg-m-fl/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "dk-glenten")


FEED = FeedSource("dk-glenten", COUNTRY, CABLE, "Glenten, Kanalsøgning på TV (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Glenten); only facts are taken", "Source: Glenten", start_values=True, maintainers=True, basis="operator")
