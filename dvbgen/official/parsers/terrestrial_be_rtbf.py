"""Belgium, terrestrial: the one channel left, kept by hand in curated/terrestrial/be-channel-plan.json (_nationalplan.py).

RTBF, the public broadcaster of the French-speaking part, sends its programmes on channel 42 with DVB-T2 (its page, as of
2023). In Flanders VRT ended DVB-T on 1 December 2018
(https://www.vrt.be/nl/over-ons/nieuws-over-vrt/vrt-stopt-op-1-december-met-haar-dvb-t-signaal).
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "BE"
FILE = "curated/terrestrial/be-channel-plan.json"
PAGE = "https://www.rtbf.be/tnt"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("be-rtbf", COUNTRY, TERRESTRIAL, "RTBF, TNT: the channel of its multiplex (entered by hand)", PAGE, PAGE, "json", MB,
	parse, "© RTBF; only facts are taken", "Source: RTBF", maintainers=True, basis="operator")
