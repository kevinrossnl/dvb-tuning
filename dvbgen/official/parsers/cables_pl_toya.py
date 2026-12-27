"""Poland, cable: Toya, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "PL"
PAGE = "https://toya.net.pl/dokumenty/pobierz/instrukcja-modulu-cam-toya-ci"


def parse(data, stats):
	return _startvalues.parse(data, stats, "pl-toya")


FEED = FeedSource("pl-toya", COUNTRY, CABLE, "Toya, instructions for the CI+ module (PDF): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Toya); only facts are taken", "Source: Toya", start_values=True, maintainers=True, basis="operator")
