"""Moldova, cable: IDC (Interdnestrcom), "steps for migrating" (PDF of January 2015), linked on its page with instructions for television. The site
breaks off the connection of a program, so the maintainers deliver the feed (FEED.maintainers).

One network ("IDC", MD-idc), one line per row of the table on page 9, which is for a television with a tuner of its own: bundle, frequency, modulation and
symbol rate, 23 rows. The rows from 320.5 to 416.5 MHz are in MHz, those from 554 to 626 MHz in kHz. Both blocks are DVB-C: the instructions for the DVB-C
receiver start its search on 400.5 MHz, and the table gives all rows the same modulation and symbol rate.

Nothing is guessed: ValueError, and the feed of before stays, for a row that can not be read, a bundle that is there twice, a value that is no cable
frequency, frequencies less than 8 MHz apart, another number of rows than MIN to MAX, or when the frequency of the network table (NIT) is not one of them.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "MD"
PAGE = "https://idc.md/support/tv/instructions"
MIN, MAX = 18, 35
ROW = re.compile(r"^\s*Ствол\s+(\d{1,2})\s+(?:(\d{3})[.,](\d)0?|(\d{6}))\s+(\d{2,3})\s?QAM\s+(6[89]\d\d)\s*$")
NIT = re.compile(r"Частота NIT\s+(\d{6})\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	rows = {}
	for line in text.splitlines():
		if not line.strip().startswith("Ствол"):
			continue
		m = ROW.match(line)
		if not m or int(m[5]) not in QAM:
			raise ValueError(f"a row of the table that can not be read: {line.strip()[:80]!r}")
		if int(m[1]) in rows:
			raise ValueError(f"bundle {m[1]} is there twice")
		rows[int(m[1])] = (int(m[4]) if m[4] else int(m[2]) * 1000 + int(m[3]) * 100, int(m[6]), int(m[5]))
	if not MIN <= len(rows) <= MAX:
		raise ValueError(f"{len(rows)} rows instead of {MIN} to {MAX} (has the document changed?)")
	found = sorted(rows.values())
	khz = [f for f, _rate, _qam in found]
	if not (110000 <= khz[0] and khz[-1] <= 862000) or min(b - a for a, b in zip(khz, khz[1:])) < 8000:
		raise ValueError("a number that is no cable frequency, or two less than 8 MHz apart (has the document changed?)")
	nit = {int(x) for x in NIT.findall(text)}
	if not nit or not nit <= set(khz):
		raise ValueError("the frequency of the network table is not in the table (has the document changed?)")
	return [make_line(CABLE, COUNTRY, "IDC", cable_values(*values)) for values in found]


FEED = FeedSource("md-idc", COUNTRY, CABLE, "IDC (Interdnestrcom), steps for migrating (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"no terms for the content found (© IDC, all rights reserved); only facts are taken", "Source: IDC (idc.md)", maintainers=True, basis="operator")
