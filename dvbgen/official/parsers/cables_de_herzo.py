"""Germany, cable: Herzo Media (Herzogenaurach, Bavaria), "Programmbelegung HERZOkabel Digital" (PDF, dated).

Two columns of blocks, each under "K21- 474 MHz - 6.900 - Qam 256" (channel, frequency, symbol rate, modulation): first the free
programmes, then those of Sky and HD+. So a frequency can have a second block, with the same values. One network, one line per frequency: a
full list. The last page tells what changed; the frequencies in its sentences are not read.
"""
import re

from ..common import CABLE, MB, FeedSource
from ..dated import set_day
from ._channelblocks import channel_mhz, strict_lines

COUNTRY = "DE"
PAGE = "https://www.herzomedia.de/de/leistungen/tv/programmbelegung/"
URL = "https://www.herzomedia.de/files/user_upload/herzomedia/download/HERZOkabel%20Programmbelegung/Programmbelegung%20Herzo%20Media.pdf"
TITLE = "Programmbelegung HERZOkabel Digital"
BLOCK = re.compile(r"(?<!\S)([SK])(\d{2}) ?- (\d{3}) MHz - (\d)\.(\d{3}) - Qam (\d{2,3})(?!\S)")
MARKS = (re.compile(r"(?<!\S)[A-Z]\d{1,3} ?- "), re.compile(r"MHz -"), re.compile(r"- Qam\b"))  # each once per block
DAY = re.compile(r"^\s+(\d{2})\.(\d{2})\.(\d{4})$", re.M)  # at the foot of every page
LEAST = 30


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	blocks = BLOCK.findall(text)
	if TITLE not in text or any(len(mark.findall(text)) != len(blocks) for mark in MARKS):
		raise ValueError("a block without channel, frequency, symbol rate and modulation (has the document changed?)")
	rows = []
	for band, number, mhz, a, b, qam in blocks:
		if channel_mhz(band, int(number)) != int(mhz):
			raise ValueError(f"{band}{number} is not at {mhz} MHz")
		rows.append((int(mhz), int(a + b), int(qam)))
	lines = strict_lines(COUNTRY, "Herzo Media", rows)
	if len(lines) < LEAST:
		raise ValueError(f"{len(lines)} frequencies, fewer than {LEAST} (has the document changed?)")
	set_day(stats, *("-".join(reversed(d)) for d in DAY.findall(text)))
	return lines


FEED = FeedSource("de-herzo", COUNTRY, CABLE, "Herzo Media, Programmbelegung HERZOkabel (PDF)", PAGE, URL, "pdf", 10 * MB, parse,
	"terms not read: the imprint did not answer (© Herzo Media GmbH & Co. KG); only facts are taken", "Source: Herzo Media GmbH & Co. KG", basis="operator")
