"""Poland, cable: Promax, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "PL"
PAGE = "https://www.promax.media.pl/wp-content/uploads/2020/11/Przyklady_skanowania_pasma.pdf"


def parse(data, stats):
	return _startvalues.parse(data, stats, "pl-promax")


FEED = FeedSource("pl-promax", COUNTRY, CABLE, "Promax, examples of scanning (PDF): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Promax); only facts are taken", "Source: Promax", start_values=True, maintainers=True, basis="operator")
