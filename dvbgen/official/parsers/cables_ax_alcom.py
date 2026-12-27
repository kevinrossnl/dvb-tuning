"""Åland Islands, cable: Ålcom, "Kanalplatser Kabel-TV" (HTML): a table Frekvens / Kanalnamn / TSID / Kanaler, and above it the
values of every multiplex: "Symbolrate 6,9 MBd", "Constellation: 256QAM".

One network ("Alcom"), one line per multiplex with its TSID: a full list, also with a multiplex that has no programmes at the
moment. The programmes are not read.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values, html_tables
from ..network_feed import make_line

COUNTRY = "AX"
PAGE = "https://www.alcom.ax/foretag/tv/kanalplatser-kabel-tv"
SYMBOL_RATE = re.compile(r"Symbolrate:?\s{0,5}(\d)[.,](\d{1,3})\s{0,5}MBd\b", re.I)
MODULATION = re.compile(r"Constellation:?\s{0,5}(\d{2,3})\s?QAM\b", re.I)


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]."""
	text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	rates = {int(whole + part.ljust(3, "0")) for whole, part in SYMBOL_RATE.findall(text)}
	qams = {int(q) for q in MODULATION.findall(text)}
	if len(rates) != 1 or len(qams) != 1 or not qams <= set(QAM):
		raise ValueError("no single symbol rate and modulation on the page (has it changed?)")
	rate, qam = rates.pop(), qams.pop()
	found = {}
	for table in html_tables(text):
		rows = [[cell for cell, _ in row] for row in table["rows"]]
		if not rows or len(rows[0]) < 3 or not rows[0][0].startswith("Frekvens") or rows[0][2] != "TSID":
			continue
		for row in rows[1:]:
			if len(row) < 3 or not re.fullmatch(r"\d{3}", row[0]) or not 110 <= int(row[0]) <= 1100 or not re.fullmatch(r"\d{1,5}", row[2]):
				stats["rows left out: no frequency and TSID"] += 1
				continue
			if found.setdefault(int(row[0]), int(row[2])) != int(row[2]):
				raise ValueError(f"{row[0]} MHz has two transport streams")
	if not found:
		raise ValueError("no table Frekvens / Kanalnamn / TSID on the page (has it changed?)")
	return [make_line(CABLE, COUNTRY, "Alcom", cable_values(f * 1000, rate, qam), tsid=tsid) for f, tsid in sorted(found.items())]


FEED = FeedSource("ax-alcom", COUNTRY, CABLE, "Ålcom, Kanalplatser Kabel-TV (HTML)", PAGE, PAGE, "html", 4 * MB, parse,
	"no licence stated (© Ålcom); only facts are taken", "Source: Ålcom", basis="operator")
