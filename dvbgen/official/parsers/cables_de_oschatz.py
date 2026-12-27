"""Germany, cable: Oschatz (Oschatzer Wohnstätten), folder "Kabelfernsehanlage Oschatz" (PDF), delivered by the maintainers (FEED.maintainers).

A folder with several tables next to and below each other. The head of a table has "Symbolrate: 6900 - QAM 64" and, above its column of frequencies,
"(Kanal)"; the column has "338 MHz" and mostly the channel below it. So a frequency belongs to the lowest head above it whose "(Kanal)" is
in the same column. One network, one line per frequency: a full list, of television and radio.

Nothing is guessed: ValueError, and the feed of before stays, for a frequency without such a head, one with two symbol rates or modulations, a number of heads that does not
fit the "(Kanal)" of their line, frequencies less than 8 MHz apart, or another number of frequencies than MIN to MAX.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "DE"
PAGE = "https://www.oschatz-wohnen.de/service/kabelfernsehen"
MIN, MAX = 25, 60
WIDTH = 10  # characters a frequency may be beside the "(Kanal)" of its head
HEAD = re.compile(r"Symbolrate:?\s{1,3}(\d{4})\s{1,3}(?:-\s{1,3})?QAM:?\s{1,3}(\d{2,3})\b")
COLUMN = re.compile(r"\(Kanal\)")
FREQUENCY = re.compile(r"(?<!\S)(\d{3}) MHz\b")


def middle(m):
	return (m.start() + m.end()) / 2


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	found = {}
	for page in text.split("\f"):
		heads = []  # (middle of the column, (symbol rate, QAM)), the lowest one last
		for line in page.splitlines():
			values = [(int(m[1]), int(m[2])) for m in HEAD.finditer(line)]
			columns = [middle(m) for m in COLUMN.finditer(line)]
			if len(values) != len(columns):
				raise ValueError(f"{len(values)} heads and {len(columns)} columns in one line (has the document changed?)")
			heads += zip(columns, values)
			for m in FREQUENCY.finditer(line):
				above = [v for at, v in heads if abs(at - middle(m)) <= WIDTH]
				if not above:
					raise ValueError(f"{m[0]} is below no head (has the document changed?)")
				if found.setdefault(int(m[1]), above[-1]) != above[-1]:
					raise ValueError(f"{m[0]} has two symbol rates or modulations")
	if not MIN <= len(found) <= MAX:
		raise ValueError(f"{len(found)} frequencies instead of {MIN} to {MAX} (has the document changed?)")
	mhz = sorted(found)
	if not (110 <= mhz[0] and mhz[-1] <= 862) or min(b - a for a, b in zip(mhz, mhz[1:])) < 8:
		raise ValueError("a number that is no cable frequency, or two less than 8 MHz apart (has the document changed?)")
	if any(qam not in QAM or rate not in (6875, 6900) for rate, qam in found.values()):
		raise ValueError("a symbol rate or modulation no German cable network has")
	return [make_line(CABLE, COUNTRY, "Oschatzer Wohnstätten", cable_values(f * 1000, *found[f])) for f in mhz]


FEED = FeedSource("de-oschatz", COUNTRY, CABLE, "Oschatzer Wohnstätten, Kabelfernsehanlage Oschatz (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© Oschatzer Wohnstätten GmbH; only facts are taken", "Source: Oschatzer Wohnstätten GmbH", maintainers=True, basis="operator")
