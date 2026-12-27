"""Gibraltar, terrestrial: the one television channel of Gibraltar Freeview, kept by hand in curated/terrestrial/gi-channel-plan.json
(_nationalplan.py).

An announcement of the network operator Gibraltar Freeview, in the Gibraltar Chronicle of 24 September 2020: on 29 September 2020 channel 56 is shut
down and its services (GBC HD and GBC SD) go to channel 30. It names no system. Nothing newer that confirms the channel was found on
2026-12-23.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "GI"
FILE = "curated/terrestrial/gi-channel-plan.json"
PAGE = "https://www.chronicle.gi/gib-freeview-announces-channel-changes/"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("gi-freeview", COUNTRY, TERRESTRIAL, "Gibraltar Freeview, announcement of 2020 in the Gibraltar Chronicle (entered by hand)", PAGE, PAGE,
	"json", MB, parse, "© Gibraltar Chronicle; only facts are taken", "Source: Gibraltar Freeview, in the Gibraltar Chronicle of 24 September 2020",
	maintainers=True, basis="operator")
