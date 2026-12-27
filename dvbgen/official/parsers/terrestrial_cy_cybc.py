"""Cyprus, terrestrial: the public broadcaster CyBC (RIK), its page with the frequencies, table "Station, Channel" (Σταθμός, Κανάλι). The maintainers deliver the feed (FEED.maintainers).

Every station has one or more channels of the same multiplex, and most of them are on one channel. A list per station would be some eighty lists of one line, so
there is one region for the whole island with every channel of the table. The platform of the private broadcasters is another source (terrestrial_cy_dvbt2.py).
The page does not say DVB-T or DVB-T2, so that stays open.

Two more tables follow on the page: the satellite, and the transmitters in Greece that carry the programme of CyBC. They are not read: another heading ends the table.

Nothing is guessed: ValueError, and the feed of before stays, without the table, for a row that is no station with channels 21 to 48, or for fewer than MIN_ROWS
rows or more than MAX_CHANNELS channels.
"""
import re

from ..common import MB, TERRESTRIAL, FeedSource, ascii_text, terrestrial_values
from ..network_feed import make_line

COUNTRY = "CY"
NAME = "Cyprus: public broadcaster"
PAGE = "https://corporate.rik.cy/sixnotites/"
HEADING = re.compile(r"^\s*Σταθμ[οό][ςσ]\s*\t\s*Καν[αά]λι\s*$", re.I)
ROW = re.compile(r"^(?=.*[^\W\d_])[^\t]+\t\s*(\d\d(?:\s*,\s*\d\d)*)\s*$")
END = re.compile(r"^[^\t\d]+\t[^\t\d]+$")  # the heading of the next table
FIRST, LAST, MIN_ROWS, MAX_CHANNELS = 21, 48, 60, 8


def parse(data, stats):
	"""data: the text of the page, tabs between the cells of a table (bytes or text). -> [Line]."""
	lines = (data.decode("utf-8") if isinstance(data, bytes) else data).splitlines()
	start = [n for n, line in enumerate(lines) if HEADING.match(line)]
	if len(start) != 1:
		raise ValueError("the table with the stations and their channels is not there (has the page changed?)")
	found, rows = set(), 0
	for line in lines[start[0] + 1:]:
		if not line.strip() or END.match(line):
			break
		m = ROW.match(line)
		channels = [int(c) for c in re.findall(r"\d\d", m[1])] if m else []
		if not channels or not all(FIRST <= c <= LAST for c in channels):
			raise ValueError(f"row {rows + 1} of the table can not be read: {ascii_text(line)[:40]!r}")
		rows += 1
		found.update(channels)
	if rows < MIN_ROWS or len(found) > MAX_CHANNELS:
		raise ValueError(f"{rows} stations on {len(found)} channels, at least {MIN_ROWS} on at most {MAX_CHANNELS} expected (has the page changed?)")
	stats["stations read"] += rows
	return [make_line(TERRESTRIAL, COUNTRY, NAME, terrestrial_values(channel=c, country=COUNTRY)) for c in sorted(found)]


FEED = FeedSource("cy-cybc", COUNTRY, TERRESTRIAL, "CyBC (RIK), channels of its transmitters", PAGE, PAGE, "txt", MB, parse,
	"© Cyprus Broadcasting Corporation, for personal use; only facts are taken", "Source: Cyprus Broadcasting Corporation (CyBC/RIK)", maintainers=True, basis="operator")
