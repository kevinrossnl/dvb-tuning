"""Germany, cable: komro (Rosenheim, Penzberg and Engelsberg), "komro Senderliste" (PDF), delivered by the maintainers (FEED.maintainers).

The table "TV Sender nach Frequenz" has a row per television programme: MHz, name and HD or SD, in two columns per page. The other tables have the same
programmes by name and the radio stations, with their MHz at the end or before the language. "Technische Daten für den Sendersuchlauf" gives one symbol rate,
one modulation and one network ID for the network, and its first and last frequency. One network, one line per frequency; it has the name of the open
lists, "komro Rosenheim".

Nothing is guessed: ValueError, and the feed of before stays, when a frequency of the other tables is not in the first one, a frequency is
outside the range the document gives or not on the 8 MHz raster, a value is not there once, or for another number of frequencies than MIN to MAX.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line
from ._scanvalues import number

COUNTRY = "DE"
PAGE = "https://www.komro.net/sites/default/files/downloads/komro_senderliste_rosenheim.pdf"
NAME = "komro Rosenheim"
MIN, MAX = 20, 45
ROW = re.compile(r"(?<!\S)(\d{3})\s{2,}\S(?:(?!\s{3}).)*\s{2,}(?:HD|SD)(?!\S)")
MHZ = re.compile(r"(?<=\s\s)(\d{3})(?!\S)")
SYMBOL_RATE = re.compile(r"^\W*Symbolrate:\s{0,5}(\d[.,]?\d{3})\s*$", re.M)
MODULATION = re.compile(r"^\W*Modulation:\s{0,5}QAM\s?(\d{2,3})\s*$", re.M)
NETWORK_ID = re.compile(r"^\W*Netz-ID:\s{0,5}(\d{1,5})\s*$", re.M)
FIRST = re.compile(r"Erste TV-Frequenz:\s{0,5}(\d{3})\s?MHz")
LAST = re.compile(r"Letzte TV-Frequenz:\s{0,5}(\d{3})\s?MHz")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	rate, qam, nid = number(text, SYMBOL_RATE, "symbol rate"), number(text, MODULATION, "modulation"), number(text, NETWORK_ID, "network ID")
	first, last = number(text, FIRST, "first frequency"), number(text, LAST, "last frequency")
	if qam not in QAM or rate not in (6875, 6900) or not 0 < nid <= 0xFFFF:
		raise ValueError(f"{rate} kBd, {qam}-QAM and network ID {nid} are no values of a German cable network")
	rows, others = set(), set()
	for line in text.splitlines():
		rows |= {int(m) for m in ROW.findall(line)}
		others |= {int(m) for m in MHZ.findall(ROW.sub(" ", line))}
	if not MIN <= len(rows) <= MAX:
		raise ValueError(f"{len(rows)} frequencies instead of {MIN} to {MAX} (has the document changed?)")
	if not others or not others <= rows:
		raise ValueError(f"frequencies of the other tables that the first one does not have: {sorted(others - rows)[:8]}")
	if min(rows) != first or max(rows) > last or any((mhz - first) % 8 for mhz in rows):
		raise ValueError(f"a frequency outside {first} to {last} MHz or not on the raster (has the document changed?)")
	return [make_line(CABLE, COUNTRY, NAME, cable_values(mhz * 1000, rate, qam), nid=nid) for mhz in sorted(rows)]


FEED = FeedSource("de-komro", COUNTRY, CABLE, "komro, Senderliste (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© komro GmbH; only facts are taken", "Source: komro GmbH", maintainers=True, basis="operator")
