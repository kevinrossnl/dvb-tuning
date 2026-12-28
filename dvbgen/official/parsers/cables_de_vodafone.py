"""Germany, cable: Vodafone, "DVB-C/2026 (nach der Umbelegung)" of the Vodafone-Kabel-Helpdesk (HTML), delivered by the maintainers (FEED.maintainers).

Not a page of Vodafone: volunteers keep it, who say that they have nothing to do with the company. No frequencies were found on the pages of Vodafone. From July 2025 to
June 2026 its whole network (the former Kabel Deutschland, Unitymedia and Kabel BW) went to one plan, the one on this page. One row per channel: "S26 / 346 MHz / 256QAM",
the provider and the programmes. One network, one line per channel: a full list.

The page has no symbol rate, which a cable tuner needs: it is the one another page of the same site gives for every television channel (SYMBOL_RATE).

Nothing is guessed: ValueError, and the feed of before stays, for another page (also the plan of before the change), a row that is not read, a channel that does not
fit its MHz or is there twice, or another number of channels than MIN to MAX.
"""
import re

from ..common import CABLE, MB, FeedSource, cable_values, html_tables
from ..network_feed import make_line

COUNTRY = "DE"
NAME = "Vodafone Deutschland"  # the key is DE-vodafone; Czechia has a list "Vodafone" too
PAGE = "https://helpdesk.vodafonekabelforum.de/wiki/DVB-C/2026_%28nach_der_Umbelegung%29"
SYMBOL_RATE = 6900  # kBd: https://helpdesk.vodafonekabelforum.de/sendb/belegung-84.html
MIN, MAX = 22, 40
TITLE = re.compile(r"<h1\b[^>]*>(?:\s|<[^>]*>)*DVB-C/(?:2026 \(nach der Umbelegung\)|202[7-9]|20[3-9]\d)(?:\s|<[^>]*>)*</h1>")
HEAD = "Technische Parameter"
AREAS = ["Vodafone Deutschland", "Vodafone West"]  # the second line of the heading, above the programmes
ROW = re.compile(r"([SE])(\d{2}) / (\d{3}) MHz / (64|256)QAM")
FIRST = {"S": (21, 306), "E": (21, 474)}  # the channel and MHz the 8 MHz raster starts with


def parse(data, stats):
	"""data: the bytes or text of the page. -> [Line]."""
	text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	if not TITLE.search(text):
		raise ValueError("not the page of the plan after the change (has the address changed?)")
	found = [t["rows"] for t in html_tables(text) if t["rows"] and t["rows"][0] and t["rows"][0][0][0] == HEAD]
	if len(found) != 1:
		raise ValueError(f"{len(found)} tables of channels instead of one (has the page changed?)")
	out = {}
	for n, row in enumerate(found[0][1:]):
		cell = row[0][0] if row else ""
		if n == 0 and [c[0] for c in row] == AREAS:
			continue
		m = ROW.fullmatch(cell)
		if not m:
			raise ValueError(f"a row that is no channel: {cell[:40]!r}")
		channel, mhz = FIRST[m[1]]
		if mhz + 8 * (int(m[2]) - channel) != int(m[3]) or int(m[3]) in out:
			raise ValueError(f"channel {m[1]}{m[2]} is not on {m[3]} MHz, or is there twice")
		out[int(m[3])] = int(m[4])
	if not MIN <= len(out) <= MAX:
		raise ValueError(f"{len(out)} channels instead of {MIN} to {MAX} (has the page changed?)")
	return [make_line(CABLE, COUNTRY, NAME, cable_values(mhz * 1000, SYMBOL_RATE, qam)) for mhz, qam in sorted(out.items())]


FEED = FeedSource("de-vodafone", COUNTRY, CABLE, "Vodafone-Kabel-Helpdesk (volunteers, not Vodafone), DVB-C after the change of 2025/2026", PAGE, PAGE, "html", 2 * MB, parse,
	"imprint: texts and pictures of the authors may only be used with their consent; only facts are taken; the symbol rate is from the pages per town of the same site",
	"Source: Vodafone-Kabel-Helpdesk (unofficial)", maintainers=True)
