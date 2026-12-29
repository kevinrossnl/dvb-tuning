"""Belgium, cable: the frequencies of VOO in the area of Namur (the former Inatel) in January 2020, entered by hand in
curated/cables/be-voo-namur.json. Not from VOO: a member of a forum gave them for an enigma2 receiver, and VOO does not confirm them. They are old.

A network of its own next to "VOO", which has the start frequency of the guide (cables_be_voo.py) and every possible channel: this one is
short, so a search is quick, and who misses a channel takes the long one.
"""
from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of, read_list

COUNTRY = "BE"
PAGE = "https://forum.adsl-bc.org/viewtopic.php?t=91067&start=100"


def parse(data, stats):
	"""data: the text or bytes of the file. -> [Line]. ValueError when it is not that file."""
	doc, rows = read_list(data, COUNTRY)
	return lines_of(COUNTRY, doc["name"], rows, stats)


FEED = FeedSource("be-voonamur", COUNTRY, CABLE, "VOO, the frequencies near Namur in January 2020 (a post on a forum, not VOO)", PAGE, PAGE, "json", MB, parse,
	"no rule about copying found on the forum; only facts are taken; not confirmed by VOO", "Source: a member of forum.adsl-bc.org (unofficial)",
	maintainers=True)
