"""Norway, terrestrial: NTV (Norges Televisjon), the network operator, the stations of its coverage map: name and channels of every transmitter and
gap filler. The map has no list to download, so the maintainers deliver the feed (FEED.maintainers).

What is read is their text file, tabs between the cells: kind, name, channels, latitude and longitude. The place is not in the feed.

Nearly every transmitter has four channels, one per multiplex. A gap filler has one; it is a site of its own, "<name> (gap filler)". The map names no
county, so the county of every site is in "areas" of curated/terrestrial/regions.json, with the main stations in "main". A new site has no county until it is
added there: it is in the list of the whole country, and the report names it. The map does not say DVB-T or DVB-T2, so that stays open.

Nothing is guessed: ValueError, and the feed of before stays, for another heading, another kind of station, a cell that is no list of channels 21 to 48, fewer
than MIN_TRANSMITTERS, or too few of them with MULTIPLEXES channels.
"""
from collections import defaultdict

from ..common import MB, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import make_line

COUNTRY = "NO"
PAGE = "https://ntv.no/sjekk-dekningskart/"
HEADING = ["kind", "name", "channels", "latitude", "longitude"]
TRANSMITTER, GAP_FILLER = "transmitter", "gap filler"
FIRST, LAST, MULTIPLEXES = 21, 48, 4
MIN_TRANSMITTERS = 350
SMALL = {"I", "PÅ"}  # words that stay small in a name


def title(name):
	"""The name as people write it; the map has nearly all in capitals: "HOV I LAND" is Hov i Land."""
	words = name.split()
	return " ".join(w.lower() if n and w in SMALL else w.capitalize() if w.isupper() else w for n, w in enumerate(words))


def stations(text):
	"""{kind: {name: {channels}}}; a name that is there twice as the same kind is one site."""
	head, *rows = [line.split("\t") for line in text.splitlines() if line.strip()] or [[]]
	if head != HEADING:
		raise ValueError("another heading than kind, name, channels, latitude and longitude (has the map changed?)")
	out = {TRANSMITTER: defaultdict(set), GAP_FILLER: defaultdict(set)}
	for row in rows:
		channels = row[2].split(",") if len(row) == len(HEADING) else []
		if not channels or row[0] not in out or not row[1].strip() or not all(c.isdecimal() and FIRST <= int(c) <= LAST for c in channels):
			raise ValueError(f"a row that can not be read: {' | '.join(row)[:80]!r}")
		out[row[0]][title(row[1])].update(map(int, channels))
	return out


def parse(data, stats):
	"""data: the text file (bytes or text). -> [Line]."""
	found = stations(data.decode("utf-8") if isinstance(data, bytes) else data)
	sites = found[TRANSMITTER]
	if len(sites) < MIN_TRANSMITTERS or sum(len(c) == MULTIPLEXES for c in sites.values()) < 0.9 * len(sites):
		raise ValueError(f"{len(sites)} transmitters, at least {MIN_TRANSMITTERS} expected, nearly all with {MULTIPLEXES} channels (has the map changed?)")
	names = {**sites, **{f"{site} (gap filler)": channels for site, channels in found[GAP_FILLER].items()}}
	return [make_line(TERRESTRIAL, COUNTRY, name, terrestrial_values(channel=c, country=COUNTRY)) for name, channels in sorted(names.items()) for c in sorted(channels)]


FEED = FeedSource("no-ntv", COUNTRY, TERRESTRIAL, "NTV, the stations of the coverage map", PAGE, PAGE, "tsv", 2 * MB, parse,
	"no terms for the content found; only facts are taken", "Source: Norges Televisjon (NTV)", maintainers=True, basis="operator")
