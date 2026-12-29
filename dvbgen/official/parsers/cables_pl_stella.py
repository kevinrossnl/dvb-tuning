"""Poland, cable: Stella, "Wykaz kanałów cyfrowych" (PDF with a fixed address, dated).

The list of programmes gives a number ("TS") per programme. The table "Parametry sygnału cyfrowego" next to the radio stations has the
channel and the frequency of every number: "8 K21 474 16". Below it are the values for all of them: "Modulacja: QAM64, SR: 6900 kS/s,
Network ID: 65281". One network, one line per row of the table: a full list. The document does not say that "TS" is the transport stream ID,
so it is not taken as one.

Nothing is guessed: ValueError, and the feed of before stays, for a row that is missing or there twice, or a channel that does not fit its MHz.
"""
import re

from ..common import CABLE, MB, FeedSource
from ..dated import set_day
from . import _scanvalues
from ._scanvalues import number

COUNTRY = "PL"
URL = "https://www.stella.net.pl/files/wykaz-programow-telewizyjnych-i-radiowych-dtv.pdf"
TITLE = "Wykaz kanałów cyfrowych"
TABLE = "Parametry sygnału cyfrowego"
DAY = re.compile(re.escape(TITLE) + r"[ \t]+(\d{1,2})\.(\d{1,2})\.(\d{4}) r\.")
CHANNEL = re.compile(r"(?<!\S)[SK]\d{1,2}(?!\S)")
ROW = re.compile(r"(?<!\S)(\d{1,3})[ \t]+([SK])(\d{1,2})[ \t]+(\d{3})[ \t]+(\d{1,3})[ \t]*$", re.M)
SYMBOL_RATE = re.compile(r"\bSR: ?(\d{4}) kS/s")
MODULATION = re.compile(r"\bModulacja: ?QAM ?(\d{2,3})\b")
NETWORK_ID = re.compile(r"\bNetwork ID: ?(\d{1,5})\b")
FIRST = {"S": (1, 114), "K": (21, 474)}  # the channel and MHz the 8 MHz raster starts with
LEAST = 30


def rows_of(text):
	"""The MHz of the table, in its order."""
	rows = ROW.findall(text)
	if len(rows) != len(CHANNEL.findall(text)):
		raise ValueError("a channel without its number and frequency (has the document changed?)")
	if [int(r[0]) for r in rows] != list(range(1, len(rows) + 1)) or len({r[4] for r in rows}) != len(rows):
		raise ValueError("a row of the table is missing or there twice (has the document changed?)")
	out = []
	for _, band, channel, mhz, _ in rows:
		first, start = FIRST[band]
		if int(channel) < first or start + 8 * (int(channel) - first) != int(mhz):
			raise ValueError(f"channel {band}{channel} is not at {mhz} MHz")
		out.append(int(mhz))
	if len(out) < LEAST or len(set(out)) != len(out):
		raise ValueError(f"{len(set(out))} frequencies in {len(out)} rows, or fewer than {LEAST} (has the document changed?)")
	return out


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	top, found, table = text.partition(TABLE)
	if TITLE not in top or not found:
		raise ValueError("not the channel list with its table of frequencies (has the document changed?)")
	rate, qam, nid = number(table, SYMBOL_RATE, "symbol rate"), number(table, MODULATION, "modulation"), number(table, NETWORK_ID, "network ID")
	lines = [_scanvalues.line(COUNTRY, "Stella", mhz * 1000, rate, qam, nid) for mhz in rows_of(table)]
	day = DAY.search(top)
	set_day(stats, day and f"{day[3]}-{int(day[2]):02d}-{int(day[1]):02d}")
	return lines


FEED = FeedSource("pl-stella", COUNTRY, CABLE, "Stella, Wykaz kanałów cyfrowych (PDF)", URL, URL, "pdf", 10 * MB, parse,
	"no licence stated in the document (© Stella); only facts are taken", "Source: Stella", basis="operator")
