"""Lesotho, terrestrial: the sites of Lesotho Television that are on air, kept by hand in curated/terrestrial/ls-channel-plan.json
(_nationalplan.py).

The licence of Lesotho Television, published by the regulator LCA, of 19 July 2022, pages 3 and 4: 20 rows with site, frequency and
status. Taken are the eleven rows "ON AIR" (Mafeteng is there twice). The other sites were off air, vandalised or without
power, so the country gets a scan list too: channels 21 to 58, the highest one of the table. The system is not stated.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "LS"
FILE = "curated/terrestrial/ls-channel-plan.json"
PAGE = "https://lca.org.ls/wp-content/uploads/2022/07/lesotho-television-final-LICENSE-DOCUMENT-2022-19-July-2022-Public.pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("ls-lca", COUNTRY, TERRESTRIAL, "LCA, licence of Lesotho Television: the sites on air (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© LCA; no licence stated; only facts are taken",
	"Source: Lesotho Communications Authority (LCA)", maintainers=True)
