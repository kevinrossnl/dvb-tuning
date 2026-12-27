"""South Africa, terrestrial: the channels of multiplexes 1 and 2 per province, kept by hand in curated/terrestrial/za-channel-plan.json
(_nationalplan.py).

The Radio Frequency Spectrum Assignment Plan for 470 to 694 MHz (Government Gazette 43341 of 22 May 2020), annexures A and B (pages 79
to 83): 182 and 100 transmitters, each with the channel of the first phase and the final one of its single-frequency network, DVB-T2.
The tables are images with an unusable text layer, so they were read from the pages. A province has the channels of both phases:
the plan does not say how far a site is. It is a plan, no measurement. Multiplexes 3 to 7 are not in the tables, so the country gets
a scan list (21 to 48) and no list of the channels in use.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "ZA"
FILE = "curated/terrestrial/za-channel-plan.json"
PAGE = "https://www.gov.za/sites/default/files/gcis_document/202005/43341gen284s.pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("za-icasa", COUNTRY, TERRESTRIAL, "ICASA, frequency assignment plan for 470 to 694 MHz: multiplexes 1 and 2 (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© GCIS; use for non-commercial informational or reference purposes (gov.za/terms-and-conditions-use); only facts are taken",
	"Source: Independent Communications Authority of South Africa (ICASA), Government Gazette 43341 of 22 May 2020", maintainers=True,
	basis="plan")
