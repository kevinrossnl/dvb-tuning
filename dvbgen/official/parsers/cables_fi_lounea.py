"""Finland, cable: Lounea (cable TV in south-western Finland and other towns), "Kanavaniput & taajuudet Kaapeli-TV"
(PDF), linked from the support page "Lounean kaapeli-tv:n tekniset tiedot ja alueelliset sisällöt" (the address has
the year and month of the edition, so the link is taken from the page at every run: the only .pdf on it).

After the channel bundles, "Kanavanippujen taajuudet alueilla" has per area (a list of towns) a table Mux / Taajuus /
Symbolinop. / Modulaatio: every multiplex with frequency (MHz), symbol rate (6.875 MBd) and QAM. One network per area
("Lounea <first town of the area>", FI-lounea<town>), one line per multiplex: a full list, not only start values.
"""
import re

from ..common import CABLE, MB, NOT_UNDERSTOOD, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "FI"
PAGE = ("https://lounea.fi/fi/tuki-ja-ohjeet/palveluiden-kayttoohjeet-vikatilanteet/"
	"lounean-kaapeli-tvn-tekniset-tiedot-ja-alueelliset-sisallot/")
START = "Kanavanippujen taajuudet alueilla"
ROW = re.compile(r"^\s*(\d{1,2})\s+(\d{2,3})\s*MHz\s+(\d)[.,](\d{1,3})\s*MBd\s+(\d{2,3})\s*Qam\s*$", re.I)
# A row of a table in another notation ("34  562,5 MHz ..."): counted, never the name of the next area.
BROKEN_ROW = re.compile(r"^\s*\d{1,2}\s+\d.*(?:MHz|MBd|Qam)", re.I)
HEAD = re.compile(r"^\s*Mux\s+Taajuus", re.I)
PAGE_NUMBER = re.compile(r"^\s+\d{1,2}\s*$")


def areas(text, stats):
	"""-> [(list of towns, [(MHz, kBd, QAM)])] in the order of the document."""
	i = text.find(START)
	if i < 0:
		raise ValueError(f"no section {START!r} (has the document changed?)")
	out, towns, rows = [], [], None
	for raw in text[i + len(START):].replace("\f", "\n").splitlines():
		m = ROW.match(raw)
		if m:
			if rows is None:
				rows = []
				out.append((towns, rows))
			rows.append((int(m.group(2)), int(m.group(3)) * 1000 + int(m.group(4).ljust(3, "0")), int(m.group(5))))
			continue
		if not raw.strip() or HEAD.match(raw) or PAGE_NUMBER.match(raw):
			continue
		if BROKEN_ROW.match(raw):
			stats[NOT_UNDERSTOOD] += 1
			continue
		if rows is not None:  # a new area after a table
			towns, rows = [], None
		if len(raw.strip()) > 300 or not re.search(r"[A-Za-zÄÖÅäöå]", raw):
			continue
		towns += [t.strip() for t in raw.split(",") if t.strip()]
	return [(t, r) for t, r in out if t and r]


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	found = areas(text, stats)
	if not found:
		raise ValueError("no frequency tables per area (has the document changed?)")
	out = []
	for towns, rows in found:
		if towns[0].lower().startswith(("eräät", "paikalliset", "oman alueen")):
			continue
		name = f"Lounea {towns[0]}"
		for mhz, kbd, qam in rows:
			if qam not in QAM or not 40 <= mhz <= 1100:
				stats["multiplexes left out: no cable QAM or frequency"] += 1
				continue
			out.append(make_line(CABLE, COUNTRY, name, cable_values(mhz * 1000, kbd, qam)))
	return out


FEED = FeedSource("fi-lounea", COUNTRY, CABLE, "Lounea, Kanavaniput & taajuudet Kaapeli-TV (PDF)", PAGE, PAGE, "pdf",
	10 * MB, parse, "no licence stated (© Lounea Oy); only facts are taken", "Source: Lounea",
	pattern=r'href="(https://lounea\.fi/wp-content/uploads/[^"]*\.pdf)"')
