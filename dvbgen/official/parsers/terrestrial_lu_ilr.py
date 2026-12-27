"""Luxembourg, terrestrial: the one multiplex left, kept by hand in curated/terrestrial/lu-channel-plan.json
(_nationalplan.py).

The list of the television transmitters of the regulator ILR (edition of 1 October 2026) has one: Dudelange, channel 27,
DVB-T. Channel 24 of the edition of 2024 is gone.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "LU"
FILE = "curated/terrestrial/lu-channel-plan.json"
PAGE = "https://www.ilr.lu/publications/liste-des-emetteurs-de-programmes-de-television/"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("lu-ilr", COUNTRY, TERRESTRIAL, "ILR, list of the television transmitters (entered by hand)", PAGE, PAGE, "json", MB,
	parse, "© ILR; reproduction for non-commercial purposes when the source is named (ilr.lu/mentions-legales); only facts are taken",
	"Source: Institut Luxembourgeois de Régulation (ILR)", maintainers=True)
