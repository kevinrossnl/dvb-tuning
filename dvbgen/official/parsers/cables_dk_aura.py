"""Denmark, cable: AURA, the start frequency of a network scan, kept by hand in curated/cables/start-values.json
(_startvalues.py). One line, no list of its frequencies."""
from ..common import CABLE, MB, FeedSource
from . import _startvalues

COUNTRY = "DK"
PAGE = "https://www.aura.dk/viden/tv-streaming/kabel-tv/"


def parse(data, stats):
	return _startvalues.parse(data, stats, "dk-aura")


FEED = FeedSource("dk-aura", COUNTRY, CABLE, "AURA, Kabel-TV (help page): start frequency only", PAGE, PAGE, "json", MB, parse,
	"no licence stated (© AURA); only facts are taken", "Source: AURA", start_values=True, maintainers=True, basis="operator")
