"""Monaco, terrestrial: the two multiplexes of the transmitter Mont Agel, kept by hand in curated/terrestrial/mc-channel-plan.json
(_nationalplan.py).

Not from the operator, Monaco Media Diffusion: a member of a forum wrote on 23 November 2023 that the channels 35 and 30 are DVB-T, and that
channel 30 is sometimes off for weeks. A page about TV Monaco of 2026 names channel 35 only.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "MC"
FILE = "curated/terrestrial/mc-channel-plan.json"
PAGE = "https://www.regardtv.net/t7980-tvmonaco"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("mc-montagel", COUNTRY, TERRESTRIAL, "Monaco, the channels of Mont Agel (a post on a forum of 2023, not the operator)", PAGE, PAGE, "json", MB,
	parse, "terms of the forum not read; only facts are taken; not confirmed by the operator", "Source: a member of regardtv.net (unofficial)", maintainers=True)
