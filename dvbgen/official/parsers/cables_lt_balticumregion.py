"""Lithuania, cable: Balticum TV outside the city, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "LT"
PAGE = "https://www.balticum.lt/file/manual/Failai/skaitmenines-tc-derinimas-uzmiestyje.pdf"


def parse(data, stats):
	return _startvalues.parse(data, stats, "lt-balticumregion")


FEED = FeedSource("lt-balticumregion", COUNTRY, CABLE, "Balticum TV, tuning of digital television outside the city (PDF): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Balticum TV); only facts are taken", "Source: Balticum TV", start_values=True, maintainers=True,
	basis="operator")
