"""Switzerland, cable: breitband.ch, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "CH"
PAGE = "https://www.breitband.ch/sendersuchlauf"


def parse(data, stats):
	return _startvalues.parse(data, stats, "ch-breitband")


FEED = FeedSource("ch-breitband", COUNTRY, CABLE, "breitband.ch, Sendersuchlauf (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© ImproWare AG (breitband.ch)); only facts are taken", "Source: ImproWare AG (breitband.ch)", start_values=True, maintainers=True,
	basis="operator")
