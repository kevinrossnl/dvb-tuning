"""Germany, cable: Antenne Hohenmölsen (AVH, Saxony-Anhalt), "Digitale Fernsehprogramme" (PDF), linked from the front page (the address has
the month of the edition, so the link is taken from the page at every run).

One table row per frequency: MHz, the transponder of Astra it comes from, modulation, symbol rate ("6.900", also "6900"), programmes. Long
cells also have lines above and below the row. One network, one line per frequency in use: a full list. A frequency that is "reserviert"
for later is left out.
"""
import re

from ..common import CABLE, MB, FeedSource, left_out
from ..dated import set_day
from ._channelblocks import strict_lines

COUNTRY = "DE"
PAGE = "https://www.antenne-hohenmoelsen.de/"
ROW = re.compile(r"^ {1,8}(\d{3}) +(?:\d{1,3} +)?(\d{2,3}) +(\d)\.?(\d{3})(?:$| +(.*))")
START = re.compile(r"^ {1,8}\d{3}(?!\S)")  # what looks like a row: a number of three digits in the first column
STAND = re.compile(r"\bStand:{0,2} (\d{2}) ?- ?(\d{4})\b")
RESERVED = "reserviert"
LEAST = 30


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	if not re.search(r"AVH\s+[–-]\s+Digitale Fernsehprogramme\s+\(DVB-C\)", text):
		raise ValueError("not the list of the digital television programmes")
	rows, reserved = [], 0
	for row in text.replace("\f", "").splitlines():
		if not START.match(row):
			continue
		m = ROW.match(row)
		if not m:
			raise ValueError(f"a row that is not understood: {row.strip()[:60]!r}")
		values = (int(m[1]), int(m[3] + m[4]), int(m[2]))
		if (values[0] - 306) % 8 or values[0] in [r[0] for r in rows]:
			raise ValueError(f"{values[0]} MHz is there twice, or is no channel")
		if RESERVED in (m[5] or ""):
			reserved += 1
			line, = strict_lines(COUNTRY, "Antenne Hohenmölsen", [values])
			left_out(stats, "left out: reserved for later", "planned", line, "the list keeps it free for a programme to come")
			continue
		rows.append(values)
	if text.count(RESERVED) != reserved or len(rows) < LEAST:
		raise ValueError(f"{len(rows)} frequencies in use, {reserved} reserved (has the document changed?)")
	set_day(stats, *(f"{year}-{month}" for month, year in STAND.findall(text)))
	return strict_lines(COUNTRY, "Antenne Hohenmölsen", rows)


FEED = FeedSource("de-hohenmoelsen", COUNTRY, CABLE, "Antenne Hohenmölsen, Digitale Fernsehprogramme (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"imprint: copies only for personal, non-commercial use, other use of its works with written consent (© Antenne Hohenmölsen); only facts are taken",
	"Source: Antenne Hohenmölsen",
	pattern=r'href="([^"<>\s]{0,120}/AVH%20-%20Digitale%20Fernsehprogramme%20[^"<>\s/]{1,40}\.pdf)"', basis="operator")
