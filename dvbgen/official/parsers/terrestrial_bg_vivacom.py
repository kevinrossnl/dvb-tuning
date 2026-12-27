"""Bulgaria, terrestrial: the channel of each of the twelve single-frequency networks (SFN zones), kept by hand in
curated/terrestrial/bg-channel-plan.json (_nationalplan.py).

From the guide for viewers of Vivacom, the operator of the network: a PDF of January 2021, pages 7 to 9 (channel and
frequency per zone; a receiver for DVB-T). The city of Sofia has a second channel, 27, with private programmes. The modes
are not in it (auto).
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "BG"
FILE = "curated/terrestrial/bg-channel-plan.json"
PAGE = "https://vivacom.bg/download/terms/kak-da-priemame-cifrova-efirna-tv/1522"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("bg-vivacom", COUNTRY, TERRESTRIAL, "Vivacom, how to receive digital terrestrial TV: channel per zone (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© Vivacom; only facts are taken", "Source: Vivacom", maintainers=True, basis="operator")
