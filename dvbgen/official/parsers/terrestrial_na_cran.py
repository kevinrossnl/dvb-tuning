"""Namibia, terrestrial: the channels per site of the frequency channelling plan for digital terrestrial television, kept by hand in
curated/terrestrial/na-channel-plan.json (_nationalplan.py).

General Notice 808 in Government Gazette 8771 of 31 October 2025, pages 2 to 6: 183 rows (site, frequency, channel), 68 sites. Two
rows are there twice (Klein Windhoek 530 MHz, Kongola 538 MHz). Channels 5 to 9 are in VHF band III, 8 MHz wide. It is a plan, no
measurement, and names no system.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "NA"
FILE = "curated/terrestrial/na-channel-plan.json"
PAGE = "https://www.cran.na/wp-content/uploads/2025/11/8771-Gen-N808-31-Oct-2025.pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("na-cran", COUNTRY, TERRESTRIAL, "CRAN, frequency channelling plan for digital terrestrial television (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© CRAN; no licence stated; a regulation in the Government Gazette; only facts are taken",
	"Source: Communications Regulatory Authority of Namibia (CRAN), Government Gazette 8771 of 31 October 2025", maintainers=True,
	basis="plan")
