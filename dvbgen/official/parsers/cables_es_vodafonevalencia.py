"""Spain, cable: the frequencies of Vodafone (the former ONO) in Burjassot, near Valencia, entered by hand in
curated/cables/es-vodafone-valencia.json. Not from Vodafone: a member of a forum scanned the cable with a meter on 26 August 2026, and
Vodafone does not confirm the list.

A network of its own, because other cities may have other frequencies. A maintainer compares the file with the page, sets "checked" and writes
the feed again (docs/sources/cables-notes.md).
"""
from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of, read_list

COUNTRY = "ES"
PAGE = "https://bandaancha.eu/foros/listado-frecuencias-canales-vodafone-tv-1760853"


def parse(data, stats):
	"""data: the text or bytes of the file. -> [Line]. ValueError when it is not that file."""
	doc, rows = read_list(data, COUNTRY)
	return lines_of(COUNTRY, doc["name"], rows, stats)


FEED = FeedSource("es-vodafonevalencia", COUNTRY, CABLE, "Vodafone Spain, a scan in Burjassot near Valencia, August 2026 (a post on a forum, not Vodafone)", PAGE,
	PAGE, "json", MB, parse, "the legal notice of the forum has no rule about copying facts; only facts are taken; not confirmed by Vodafone",
	"Source: a member of bandaancha.eu (unofficial)", maintainers=True)
