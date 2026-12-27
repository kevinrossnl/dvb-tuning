"""Finland, cable: Telia, "Telia Playn ja kaapeli-tv:n kanavapaikat ja -taajuudet" (HTML): per channel bundle a small
table Taajuus / Modulaatio / Symbolinopeus ("266 MHz", "256 QAM", "SR: 6900") and the channels in it (not read).

One network ("Telia", FI-telia: the network cables.xml has), one line per bundle frequency: a full list.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values, html_tables
from ..network_feed import make_line

COUNTRY = "FI"
PAGE = "https://www.telia.fi/asiakastuki/tv-ja-viihde/kanavapaikat"
FREQ = re.compile(r"^\s*(\d{2,3})\s*MHz\s*$", re.I)
MOD = re.compile(r"^\s*(\d{2,3})\s*-?\s*QAM\s*$", re.I)  # NOSONAR - polynomial at worst; page text of a size limit, in CI only
RATE = re.compile(r"^\s*(?:SR:?\s*)?(\d{4})\s*$", re.I)


def parse(data, stats):
	"""data: the page (bytes). -> [Line]."""
	out = []
	for table in html_tables(data):
		rows = [[text for text, _ in row] for row in table["rows"]]
		if not rows or [c.lower() for c in rows[0][:3]] != ["taajuus", "modulaatio", "symbolinopeus"]:
			continue
		for row in rows[1:]:
			if len(row) < 3:
				continue
			f, m, r = FREQ.match(row[0]), MOD.match(row[1]), RATE.match(row[2])
			if not (f and m and r) or int(m.group(1)) not in QAM:
				stats["rows left out: not frequency, QAM and symbol rate"] += 1
				continue
			out.append(make_line(CABLE, COUNTRY, "Telia", cable_values(int(f.group(1)) * 1000, int(r.group(1)), int(m.group(1)))))
	if not out:
		raise ValueError("no tables Taajuus / Modulaatio / Symbolinopeus on the page (has it changed?)")
	return out


FEED = FeedSource("fi-telia", COUNTRY, CABLE, "Telia, kaapeli-tv:n kanavapaikat ja -taajuudet (HTML)", PAGE, PAGE, "html",
	4 * MB, parse, "no licence stated (© Telia Finland Oyj); only facts are taken", "Source: Telia Finland", basis="operator")
