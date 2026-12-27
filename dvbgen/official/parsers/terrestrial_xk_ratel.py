"""Kosovo, terrestrial: the channels of the allotment plan for 470 to 694 MHz, kept by hand in curated/terrestrial/xk-channel-plan.json
(_nationalplan.py).

The plan is that of the regulator RATEL (Official Gazette of the Republic of Serbia 103/2024 of 24 December 2024). Table 2, pages 439 and 440, has
three rows for Kosovo: one with five channels (MUX1 to MUX5) and two for a part of it with one channel each (MUX6). Table 3 has the same
channels at two sites. DVB-T2 (section 4.3). It is a plan of 2024, no measurement: no other source confirms that anything is on
air on these channels. The areas of Serbia are in terrestrial_rs_ratel.py; the two lists are not put together.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan
from .terrestrial_rs_ratel import PAGE

COUNTRY = "XK"
FILE = "curated/terrestrial/xk-channel-plan.json"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("xk-ratel", COUNTRY, TERRESTRIAL, "RATEL, allotment plan for 470 to 694 MHz, the rows for Kosovo (entered by hand)", PAGE, PAGE,
	"json", MB, parse, "only facts are taken", "Source: Official Gazette of the Republic of Serbia 103/2024 of 24 December 2024 (RATEL)",
	maintainers=True, basis="plan")
