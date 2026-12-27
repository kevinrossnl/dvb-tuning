"""Bulgaria, cable: Vivacom, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "BG"
PAGE = "https://www.vivacom.bg/bg/files/21039-instrukcija-za-preskanirane.pdf"


def parse(data, stats):
	return _startvalues.parse(data, stats, "bg-vivacomcable")


FEED = FeedSource("bg-vivacomcable", COUNTRY, CABLE, "Vivacom, rescan instructions for cable television (PDF): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© Vivacom); only facts are taken", "Source: Vivacom", start_values=True, maintainers=True, basis="operator")
