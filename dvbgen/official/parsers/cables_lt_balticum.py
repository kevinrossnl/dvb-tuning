"""Lithuania, cable: Balticum TV, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "LT"
PAGE = "https://www.balticum.lt/file/manual/Failai/skaitmenines-tv-derinimas-mieste.pdf"


def parse(data, stats):
	return _startvalues.parse(data, stats, "lt-balticum")


FEED = FeedSource("lt-balticum", COUNTRY, CABLE, "Balticum TV, tuning of digital television in the city (PDF): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Balticum TV); only facts are taken", "Source: Balticum TV", start_values=True, maintainers=True,
	basis="operator")
