"""Poland, cable: Play (the former UPC cable networks), "Moduł CI+ 4K" (help page, HTML).

The table "Wyszukiwanie kanałów" gives per voivodeship the network ID and the frequency of a network scan ("mazowieckie", "43 152", "554 000"
kHz). One network per voivodeship with one line: a start frequency, no list, and the name says so (dvbgen/networks.py start_name()). Two rows
also name towns of another voivodeship that belong to them; those words are not in the name.

The page has no symbol rate and no modulation. Both are constants here, from the manual of the same module, edition of 1 July 2024, which the page links.
"""
import re

from ..common import CABLE, MB, FeedSource, html_tables
from . import _scanvalues

COUNTRY = "PL"
PAGE = "https://www.play.pl/pomoc/aum/telewizja/modul-ci-plus-4k"
SYMBOL_RATE, MODULATION = 6900, 256  # the manual of the module, 2024-07-01
HEAD = ["Województwo", "Identyfikator sieci (Network ID)", "Częstotliwość (KHz)"]
REGIONS = {"dolnośląskie", "kujawsko-pomorskie", "lubelskie", "lubuskie", "łódzkie", "małopolskie", "mazowieckie", "opolskie", "podkarpackie", "podlaskie",
	"pomorskie", "śląskie", "świętokrzyskie", "warmińsko-mazurskie", "wielkopolskie", "zachodniopomorskie"}
ALSO = re.compile(r" \(dotyczy również [^()]{1,200}\)$")
NETWORK_ID = re.compile(r"\d{2} ?\d{3}")
FREQUENCY = re.compile(r"\d{3} ?000")


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line], one per voivodeship; ValueError when the table is not there or a row is not understood."""
	from ...networks import start_name  # not at the top: dvbgen/networks.py reads this package
	tables = [[[text for text, _ in row] for row in t["rows"]] for t in html_tables(data)]
	tables = [rows for rows in tables if rows and rows[0] == HEAD]
	if len(tables) != 1:
		raise ValueError(f"{len(tables)} tables with the values per voivodeship instead of one (has the page changed?)")
	out, seen = [], set()
	for row in tables[0][1:]:
		region = ALSO.sub("", row[0]) if row else ""
		if len(row) != 3 or region not in REGIONS or not NETWORK_ID.fullmatch(row[1]) or not FREQUENCY.fullmatch(row[2]):
			raise ValueError(f"a row that is not understood: {' | '.join(row)[:80]!r} (has the page changed?)")
		nid, khz = int(row[1].replace(" ", "")), int(row[2].replace(" ", ""))
		if region in seen or nid in seen:
			raise ValueError(f"{region} or its network ID {nid} is there twice")
		seen |= {region, nid}
		out.append(_scanvalues.line(COUNTRY, start_name(f"Play {region.title()}"), khz, SYMBOL_RATE, MODULATION, nid))
	if not out:
		raise ValueError("no voivodeships in the table (has the page changed?)")
	return out


FEED = FeedSource("pl-play", COUNTRY, CABLE, "Play, Moduł CI+ 4K (help page): start frequencies only", PAGE, PAGE, "html", 5 * MB, parse,
	"no licence stated (© P4 Sp. z o.o.); only facts are taken; the symbol rate and modulation are not on the page but in the manual of the same module of 2024-07-01",
	"Source: Play (P4 Sp. z o.o.)", start_values=True, basis="operator")
