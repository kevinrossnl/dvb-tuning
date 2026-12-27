"""Georgia, terrestrial: the channels of the three commercial multiplexes per broadcasting zone, kept by hand in
curated/terrestrial/ge-channel-plan.json (_nationalplan.py).

From the annexes of the licences of the regulator (GNCC): channel and frequency per transmitter site, 69 sites in every annex.
MUX B: decision of 3 September 2020; MUX D: decision of 8 July 2021, which also gives every site its zone (1 to 15); MUX E: the annex
of the licence of 17 June 2025. The sites 43 to 50 have no power and no coordinates and are to be built later: their channels are
"planned", in the feed and in no list, so zone 15, which has no other site, is no region. One region per zone, with the channels of its sites. The public multiplex has a licence of its own that is not in these
documents, so the list of the whole country is a scan list. A licence is a plan, no measurement. The annexes do not name the system.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "GE"
FILE = "curated/terrestrial/ge-channel-plan.json"
PAGE = "https://comcom.ge/uploads/other/6/6219.pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("ge-comcom", COUNTRY, TERRESTRIAL, "GNCC, annexes of the licences of MUX B, D and E (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© Communications Commission; no licence stated; only facts are taken",
	"Source: Georgian National Communications Commission (GNCC)", maintainers=True, basis="plan")
