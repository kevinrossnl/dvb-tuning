"""Germany, cable: Stadtwerke Barmstedt, "Senderliste Digital" (PDF), delivered by the maintainers (FEED.maintainers).

A block per frequency: a line with the channel and the MHz ("D114 114", "S21 306", "K60 786"), then a row per programme that ends in its type, symbol
rate and modulation ("TV 6900 QAM256"). One network, one line per frequency: a full list. A block can go on after a page break.

Nothing is guessed: ValueError, and the feed of before stays, for a channel that does not fit its MHz, a block without a programme or with two symbol
rates or modulations, a programme above the first block, or another number of frequencies than MIN to MAX. A row that ends in another way is counted
(NOT_UNDERSTOOD).
"""
import re

from ..common import CABLE, MB, NOT_UNDERSTOOD, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "DE"
PAGE = "https://www.stadtwerke-barmstedt.de/fileadmin/user_upload/PDF/Xitylight/Senderliste_digital.pdf"
MIN, MAX = 25, 70
HEAD = re.compile(r"^\s*([DSK])(\d{1,3})\s+(\d{3})(?!\S)")
ROW = re.compile(r"\s(?:TV|Radio|Hörfunk)\s+(\d{4})\s+QAM\s?(\d{2,3})\s*$", re.I)
LIKE_A_ROW = re.compile(r"\bQAM|\s\d{4}\s*$")
FIRST = {"S": (21, 306), "K": (21, 474)}  # the channel and MHz the 8 MHz raster of S21-S41 and K21-K69 starts with


def mhz_of(letter, number):
	"""The MHz of a channel; the list names those below S21 by their frequency (D114)."""
	if letter == "D":
		return number
	channel, mhz = FIRST[letter]
	return mhz + 8 * (number - channel)


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	found, at = {}, None
	for line in text.splitlines():
		head = HEAD.match(line)
		if head:
			at = int(head[3])
			if at != mhz_of(head[1], int(head[2])) or not 110 <= at <= 862:
				raise ValueError(f"channel {head[1]}{head[2]} is not on {at} MHz")
			found.setdefault(at, set())
			continue
		row = ROW.search(line)
		if row and at is None:
			raise ValueError("a programme above the first frequency (has the document changed?)")
		if row:
			found[at].add((int(row[1]), int(row[2])))
		elif at and LIKE_A_ROW.search(line):
			stats[NOT_UNDERSTOOD] += 1
	if not MIN <= len(found) <= MAX:
		raise ValueError(f"{len(found)} frequencies instead of {MIN} to {MAX} (has the document changed?)")
	out = []
	for mhz, values in sorted(found.items()):
		if len(values) != 1:
			raise ValueError(f"{mhz} MHz has {len(values)} symbol rates and modulations instead of one")
		(rate, qam), = values
		if qam not in QAM or rate not in (6875, 6900):
			raise ValueError(f"{mhz} MHz: {rate} kBd and {qam}-QAM are no values of a German cable network")
		out.append(make_line(CABLE, COUNTRY, "Stadtwerke Barmstedt", cable_values(mhz * 1000, rate, qam)))
	return out


FEED = FeedSource("de-barmstedt", COUNTRY, CABLE, "Stadtwerke Barmstedt, Senderliste Digital (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© Stadtwerke Barmstedt; only facts are taken", "Source: Stadtwerke Barmstedt", maintainers=True, basis="operator")
