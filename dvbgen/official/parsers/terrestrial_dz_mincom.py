"""Algeria, terrestrial: the channels per wilaya, kept by hand in curated/terrestrial/dz-channel-plan.json (_nationalplan.py).

From two lists of the Ministry of Communication with the digital stations in service: 27 of medium and high power and 49 relay stations, with their
wilaya, power, channel and the date they came on the air (2010 to 2014).

- One network per wilaya, with the channels of its stations. Boundaries are those of the lists: Timimoun is in Adrar and Ain Salah in Tamanrasset.
- The lists do not say DVB-T or DVB-T2, so that stays open. Channels of 8 MHz.
- Left out: Bouzaréah on channel 24, "to be transferred". The same station has channel 32 since May 2014.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "DZ"
FILE = "curated/terrestrial/dz-channel-plan.json"
PAGE = "https://www.ministerecommunication.gov.dz/fr/node/216"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("dz-mincom", COUNTRY, TERRESTRIAL, "Ministry of Communication, digital terrestrial stations in service (entered by hand)", PAGE, PAGE, "json", MB, parse,
	"no terms on the two pages (© Ministère de la Communication); only facts are taken", "Source: Ministère de la Communication, Algeria", maintainers=True)
