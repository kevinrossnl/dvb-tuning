"""Iran, terrestrial: the channels per town, kept by hand in curated/terrestrial/ir-channel-plan.json (_nationalplan.py).

From ostaniha, a Telegram channel of volunteers who follow the provincial programmes of IRIB: its list of Azar 1405 (November and December 2026), with a
message per town. **Not confirmed by IRIB:** no page of the broadcaster with the channels could be read.

- One network per town, with the channels of all its transmitters: the list only numbers them. Two at the edge of Tehran have a name of their own.
- The channels are of five packages. Only the message about Tehran says that 1 and 2 are DVB-T and 3 to 5 DVB-T2; that it is so everywhere is derived.
  So only Tehran has systems, the other towns "DVB-T or T2".
- Channels of 8 MHz. A transmitter that the messages report as off is left out.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "IR"
FILE = "curated/terrestrial/ir-channel-plan.json"
PAGE = "https://t.me/s/ostaniha/11090"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("ir-ostaniha", COUNTRY, TERRESTRIAL,
	"ostaniha, list of volunteers of November and December 2026, not confirmed by IRIB (entered by hand)", PAGE, PAGE, "json", MB, parse,
	"no terms found; only facts are taken", "Source: the Telegram channel ostaniha (volunteers), list of Azar 1405, not confirmed by IRIB", maintainers=True)
