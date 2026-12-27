"""Åland, terrestrial: the two multiplexes from the mast of Smedsböle, kept by hand in
curated/terrestrial/ax-channel-plan.json (_nationalplan.py).

The page of the broadcaster Ålands Radio och TV (2026): Mux A on channel 25 (506 MHz) and Mux C on channel 28 (530 MHz), both
DVB-T2. It names no other television channel.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "AX"
FILE = "curated/terrestrial/ax-channel-plan.json"
PAGE = "https://alandsradio.ax/om-bolaget/frekvenser"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("ax-artv", COUNTRY, TERRESTRIAL, "Ålands Radio och TV, television frequencies (entered by hand)", PAGE, PAGE, "json", MB, parse,
	"© Ålands Radio & TV Ab; no licence stated; only facts are taken", "Source: Ålands Radio och TV", maintainers=True, basis="operator")
