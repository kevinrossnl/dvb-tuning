"""Vietnam, terrestrial: the channels per zone of the channel plan of digital television for 470 to 694 MHz, kept in
curated/terrestrial/vn-channel-plan.json (_nationalplan.py).

Circular 27/2026/TT-BKHCN of the Ministry of Science and Technology (MST) of 31 May 2026 (Official Gazette 333), in force since
16 July 2026: channels 21 to 32 for the whole country and two or three more in each of five zones (article 3.2). It is a plan, no
measurement: a channel of before must be changed by 31 December 2028, and channels 38 to 48 may stay in use until then and after that from
year to year (articles 3.3, 3.4 and 5). So the country gets a scan list (21 to 48) and no list of the channels in use. The circular does
not name the system.

The file gives the zones and their provinces. The feed is read from the PDF itself: a newer edition with the same zones changes the
channels of the feed, not of this file.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "VN"
FILE = "curated/terrestrial/vn-channel-plan.json"
PAGE = "https://congbao.chinhphu.vn/van-ban/thong-tu-so-27-2026-tt-bkhcn-469693.htm"
URL = "https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/6/27-bkhcn.pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("vn-mst", COUNTRY, TERRESTRIAL, "MST, channel plan of digital television for 470 to 694 MHz (Circular 27/2026/TT-BKHCN)", PAGE, URL, "json", MB, parse,
	"free to publish again when congbao.chinhphu.vn is named; only facts are taken",
	"Source: congbao.chinhphu.vn, Circular 27/2026/TT-BKHCN (Official Gazette of Vietnam 333)", maintainers=True, basis="plan")
