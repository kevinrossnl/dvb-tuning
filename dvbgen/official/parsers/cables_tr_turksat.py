"""Turkey, cable: Türksat KabloTV, "Frekans Listesi" (HTML), one list for the whole country.

A table with a row per programme: No, Kanal, Tip, Frekans ("530 MHz 256 QAM", also "298 Mhz 256 QAM") and the analogue channel. A
programme that is only analogue has "-" as its frequency. The page has no symbol rate and no network ID, and a cable tuner needs a symbol
rate. The newspaper Posta gave it on 24 January 2018, with the settings for a search (RATE_PAGE): RATE. Türksat does not confirm it.

ValueError, and the feed of before stays, for another table, another modulation, a frequency not on the raster of 8 MHz, or another number of
frequencies than MIN to MAX.
"""
import re

from ..common import CABLE, MB, FeedSource, cable_values, html_tables, left_out
from ..network_feed import make_line

COUNTRY = "TR"
PAGE = "https://www.turksatkablo.com.tr/Frekans-Listesi"
RATE_PAGE = "https://www.posta.com.tr/yasam/kablotvde-kanal-siralamasi-degisiyor-1375002"  # read by hand on 2026-12-29
RATE = 6900  # kBd, from RATE_PAGE
QAM = 256
MIN, MAX = 15, 60
HEAD = ["No", "Kanal", "Tip", "Frekans"]
VALUE = re.compile(r"(\d{3}) ?MHz ?(\d{2,3}) ?QAM", re.I)


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]."""
	tables = [t["rows"] for t in html_tables(data) if t["rows"] and [c for c, _ in t["rows"][0]][:4] == HEAD]
	if len(tables) != 1:
		raise ValueError("no single table with the columns " + ", ".join(HEAD) + " (has the page changed?)")
	found = set()
	for row in tables[0][1:]:
		value = " ".join(row[3][0].split()) if len(row) > 3 else ""
		m = VALUE.fullmatch(value)
		if m and int(m[2]) == QAM:
			found.add(int(m[1]))
		elif m:
			raise ValueError(f"another modulation than {QAM}-QAM (has the page changed?)")
		else:
			left_out(stats, "programmes without a digital frequency" if value in ("", "-") else "rows not understood")
	if not MIN <= len(found) <= MAX:
		raise ValueError(f"{len(found)} frequencies instead of {MIN} to {MAX} (has the page changed?)")
	if any((f - 298) % 8 or not 110 <= f <= 862 for f in found):
		raise ValueError("a number that is no frequency of the raster (has the page changed?)")
	return [make_line(CABLE, COUNTRY, "Türksat KabloTV", cable_values(f * 1000, RATE, QAM)) for f in sorted(found)]


FEED = FeedSource("tr-turksat", COUNTRY, CABLE, "Türksat KabloTV, Frekans Listesi (HTML)", PAGE, PAGE, "html", 4 * MB, parse,
	"no terms for the list found (© Türksat); only facts are taken; the symbol rate is not from Türksat but from the newspaper Posta (24 January 2018), "
	"not confirmed by Türksat",
	"Source: Türksat KabloTV (symbol rate: Posta, not confirmed by Türksat)", basis="operator")
