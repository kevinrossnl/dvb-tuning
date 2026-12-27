"""Cyprus, terrestrial: the four channels of the DVB-T2 platform of the private broadcasters and a scan list, kept by hand in
curated/terrestrial/cy-channel-plan.json (_nationalplan.py).

Since 1 July 2026 the platform is on channels 35 and 48 in the whole island and on 23 and 26 in the free area of
Famagusta, as the news site Dialogos wrote that day; no page of the operator or the ministry with the channels was found.
The public broadcaster is not listed apart (docs/sources/cables-terrestrial-by-hand.md), nor is the DVB-T platform of before
(channels 21 and 30), which was to end on 10 October 2026. So the list of the whole country is a scan list with every UHF
channel, 21 to 48: those lines are the channel plan, not from the article.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "CY"
FILE = "curated/terrestrial/cy-channel-plan.json"
PAGE = "https://dialogos.com.cy/tileoptikes-sychnotites-ti-allaxe-apo-simera/"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("cy-dvbt2", COUNTRY, TERRESTRIAL, "Dialogos, the channels of the DVB-T2 platform (entered by hand)", PAGE, PAGE,
	"json", MB, parse, "© Dialogos; only facts are taken", "Source: Dialogos", maintainers=True)
