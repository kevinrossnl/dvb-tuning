"""Taiwan, terrestrial: the channels of television in the radio frequency supply plan of the Ministry of Digital Affairs
(MODA), kept by hand in curated/terrestrial/tw-channel-plan.json (_nationalplan.py).

The plan (無線電頻率供應計畫, February 2025, a regulation of the ministry) has six bands of 6 MHz "for the use of terrestrial
television": 530-536, 542-548, 554-560, 566-572, 578-584 and 590-596 MHz, for the whole country. It names no system.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "TW"
FILE = "curated/terrestrial/tw-channel-plan.json"
PAGE = "https://www-api.moda.gov.tw/File/Get/moda/zh-tw/Mrbx00R7mtGIJje"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("tw-moda", COUNTRY, TERRESTRIAL, "MODA, radio frequency supply plan: the bands of terrestrial television (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "a regulation of the ministry, no terms in the document; only facts are taken",
	"Source: Ministry of Digital Affairs (MODA), Taiwan", maintainers=True, basis="plan")
