"""Belarus, terrestrial: the channels per transmitter site of Beltelecom, the operator of the network, kept by hand in
curated/terrestrial/by-channel-plan.json (_nationalplan.py).

From the table of the transmitters on the site of Beltelecom (name, type of station, channel, frequency, multiplex), which shows one
multiplex in one region (oblast) at a time: 284 rows, read on 2026-12-23. The region is the area of a site. The table names no system and has
no date. Six stations are of the type RTPS, one per region; the others are automatic relays (ARTPS). The six keep a region of
their own ("main" in curated/terrestrial/regions.json), the relays are in the list of their region.

Kept by hand and not fetched every week: the whole table takes more than thirty pages, and a list of more than fifteen rows repeats rows on its
second page and leaves others out, so they have to be looked up by name (docs/sources/cables-terrestrial-by-hand.md, "BY").
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "BY"
FILE = "curated/terrestrial/by-channel-plan.json"
PAGE = "https://beltelecom.by/coverage-maps-table"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("by-beltelecom", COUNTRY, TERRESTRIAL, "Beltelecom, table of the television transmitters (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© Beltelecom; no licence stated; only facts are taken", "Source: Beltelecom", maintainers=True,
	basis="operator")
