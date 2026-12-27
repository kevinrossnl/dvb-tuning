"""Colombia, terrestrial: the channels per municipality of the television plan of ANE, the regulator of the spectrum, kept in
curated/terrestrial/co-channel-plan.json (_nationalplan.py).

Resolution 399 of 5 June 2026, appendix F of annex 4 of resolution 105 of 2020 (Diario Oficial 53.518, 10 June 2026, pages 47 to
87): 7358 rows for 1121 municipalities, islands and areas that are no municipality. It is a plan, no measurement: a channel is assigned or
planned. The channels for a future private national network ("Nacional privado futuro": 1127 rows, 33 of them without a channel) are
"planned": in the feed, in no list. Six more rows without a channel are left out.
A municipality has every channel once. The annex does not name the system. The lists are per department (curated/terrestrial/regions.json:
fold, areas of the feed).
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "CO"
FILE = "curated/terrestrial/co-channel-plan.json"
PAGE = "https://normograma.mintic.gov.co/mintic/compilacion/docs/resolucion_ane_0399_2026.htm"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("co-ane", COUNTRY, TERRESTRIAL, "ANE, television plan of resolution 399 of 2026 (entered by hand)", PAGE, PAGE, "json", MB, parse,
	"an official text, which may be reproduced (Law 23 of 1982, article 41); only facts are taken",
	"Source: Agencia Nacional del Espectro (ANE), Colombia, resolution 399 of 2026", maintainers=True, basis="plan")
