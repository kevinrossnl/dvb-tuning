"""Finland, cable: Elisa, "Elisa Kaapeli-TV:n verkkomääritykset" (HTML): a table MUX / MHz / Kanavat, and above it the values
of every multiplex: "Modulaatio: QAM256", "Symbolinopeus: 6900".

One network ("Elisa", FI-elisa: the network cables.xml has), one line per multiplex: a full list, also with a multiplex that has no
programmes at the moment. The programmes are not read.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values, html_tables
from ..network_feed import make_line

COUNTRY = "FI"
PAGE = "https://elisa.fi/asiakaspalvelu/tv-palvelut/verkkomaaritykset/"
MODULATION = re.compile(r"Modulaatio:\s{0,5}(?:<b>)?QAM\s?(\d{2,3})\b")
SYMBOL_RATE = re.compile(r"Symbolinopeus:\s{0,5}(?:<b>)?(\d{4})\b")


def one_value(pattern, text, what):
	"""The one value of the pattern in the text, as a whole number; ValueError for none or two different ones."""
	values = {int(v) for v in pattern.findall(text)}
	if len(values) != 1:
		raise ValueError(f"{len(values)} different values for the {what} (has the page changed?)")
	return values.pop()


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]."""
	text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	qam, rate = one_value(MODULATION, text, "modulation"), one_value(SYMBOL_RATE, text, "symbol rate")
	if qam not in QAM:
		raise ValueError(f"QAM {qam} is not a cable modulation")
	freqs = set()
	for table in html_tables(text):
		rows = [[cell for cell, _ in row] for row in table["rows"]]
		if not rows or [c.lower() for c in rows[0][:2]] != ["mux", "mhz"]:
			continue
		for row in rows[1:]:
			if len(row) < 2 or not re.fullmatch(r"\d{3}", row[1]) or not 110 <= int(row[1]) <= 1100:
				stats["rows left out: no frequency"] += 1
				continue
			freqs.add(int(row[1]))
	if not freqs:
		raise ValueError("no table MUX / MHz on the page (has it changed?)")
	return [make_line(CABLE, COUNTRY, "Elisa", cable_values(f * 1000, rate, qam)) for f in sorted(freqs)]


FEED = FeedSource("fi-elisa", COUNTRY, CABLE, "Elisa, Kaapeli-TV:n verkkomääritykset (HTML)", PAGE, PAGE, "html", 4 * MB, parse,
	"no licence stated (© Elisa Oyj); only facts are taken", "Source: Elisa Oyj", basis="operator")
