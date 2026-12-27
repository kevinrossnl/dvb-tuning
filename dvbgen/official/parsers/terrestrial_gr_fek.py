"""Greece, terrestrial: the channels per allotment area of the frequency map of digital terrestrial television, kept by hand
in curated/terrestrial/gr-channel-plan.json (_nationalplan.py).

Joint ministerial decision 18/2020 (Government Gazette, ΦΕΚ, B 1752 of 7 May 2020), annex A, page 18107: 32 areas in 31 rows
(18 and 19, Attica and Athens, are one). Evros also has channels 36 and 47: annex A3 (page 18110) names those where annex A has 39 and 43.
It is a plan, no measurement. The system is not stated: DVB-T2 is allowed since 2026, with no dates set per area.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "GR"
FILE = "curated/terrestrial/gr-channel-plan.json"
PAGE = "https://search.et.gr/el/simple-search/?selectYear=2020&selectIssue=2&documentNumber=1752"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("gr-fek", COUNTRY, TERRESTRIAL, "Government Gazette (ΦΕΚ) B 1752/2020, frequency map of terrestrial television (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "an official text of the state (Law 2121/1993, article 2 paragraph 5: no copyright); only facts are taken",
	"Source: Government Gazette of Greece (ΦΕΚ) B 1752/7.5.2020", maintainers=True, basis="plan")
