"""Netherlands, cable: the frequencies of Ziggo that are in use since the change of 2025, entered by hand in
curated/cables/nl-ziggo-in-use.json. Not from Ziggo: a member of a forum wrote them down in July 2025, and Ziggo does not confirm them.

A network of its own next to "Ziggo", which has the start frequency of the help page (cables_nl_ziggo.py) and every possible channel: this one is
short, so a search is quick, and who misses a channel takes the long one. One line per frequency, and two for 474 MHz: the former networks of
UPC and Ziggo have another symbol rate there.

A maintainer compares the file with the page, sets "checked" and writes the feed again (docs/sources/cables-notes.md).
"""
from ..common import CABLE, MB, FeedSource
from ._frequencylist import lines_of, read_list

COUNTRY = "NL"
PAGE = "https://www.providerforum.nl/topics/ziggo-zenderaanbod-technische-wijzigingen.90406/page-87"


def parse(data, stats):
	"""data: the text or bytes of the file. -> [Line]. ValueError when it is not that file."""
	doc, rows = read_list(data, COUNTRY)
	qam_of = {mhz: qam for mhz, _, qam in rows}
	other = [(mhz, rate, qam_of.get(mhz)) for rate, found in doc["other_symbol_rates"].items() for mhz in found]
	if any(qam is None or int(rate) == doc["symbol_rate"] for _, rate, qam in other):
		raise ValueError("another symbol rate for a frequency that is not in the list, or the same one")
	return lines_of(COUNTRY, doc["name"], rows, stats) + lines_of(COUNTRY, doc["name"], other, stats)


FEED = FeedSource("nl-ziggoinuse", COUNTRY, CABLE, "Ziggo, the frequencies in use in July 2025 (a post on a forum, not Ziggo)", PAGE, PAGE, "json", MB,
	parse, "terms of the forum not read; only facts are taken; not confirmed by Ziggo", "Source: a member of providerforum.nl (unofficial)",
	maintainers=True)
