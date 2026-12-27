"""Serbia, terrestrial: the channels per allotment area of the six national multiplexes, kept by hand in
curated/terrestrial/rs-channel-plan.json (_nationalplan.py).

The allotment plan for 470 to 694 MHz of the regulator RATEL (Official Gazette of the Republic of Serbia 103/2024 of 24 December 2024,
pages 429 to 454), table 2 on pages 439 and 440: 14 areas with six channels each, the same as in the transmitters of table 3. DVB-T2
(section 4.3). It is a plan, no measurement: it does not say which multiplexes are on air. The channels it has for Kosovo are in
a file of their own (terrestrial_xk_ratel.py).
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "RS"
FILE = "curated/terrestrial/rs-channel-plan.json"
PAGE = "https://www.ratel.rs/storage/upload/2024/12/Pravilnik-plan-raspodele-frekvencija-%281%29.pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("rs-ratel", COUNTRY, TERRESTRIAL, "RATEL, allotment plan for 470 to 694 MHz (entered by hand)", PAGE, PAGE, "json", MB, parse,
	"only facts are taken", "Source: Official Gazette of the Republic of Serbia 103/2024 of 24 December 2024 (RATEL)", maintainers=True,
	basis="plan")
