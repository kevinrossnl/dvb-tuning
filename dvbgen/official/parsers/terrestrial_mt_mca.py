"""Malta, terrestrial: the one free multiplex, kept by hand in curated/terrestrial/mt-channel-plan.json (_nationalplan.py).

MCA, the regulator, decision MCA/D/23-4884 of 3 March 2023 ("Review of Must Carry Obligations"), section 4.2: the public broadcaster PBS runs one multiplex
for the channels of general interest, unencrypted and in DVB-T; note 50 names channel 43. The pay platform of GO ended in February 2023.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "MT"
FILE = "curated/terrestrial/mt-channel-plan.json"
PAGE = "https://www.mca.org.mt/sites/default/files/Review%20of%20Must%20Carry%20Obligations%20-%20Decision%20Notice%20-%203%20March%202023_0.pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("mt-mca", COUNTRY, TERRESTRIAL, "MCA, decision of March 2023: the channel of the free multiplex (entered by hand)", PAGE, PAGE, "json", MB,
	parse, "the document states no terms; only facts are taken", "Source: Malta Communications Authority (MCA), decision MCA/D/23-4884", maintainers=True)
