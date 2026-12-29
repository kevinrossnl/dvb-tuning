"""Morocco, terrestrial: HACA (Haute Autorité de la Communication Audiovisuelle, the regulator), "Fréquences TNT": the PDF of the
frequencies assigned to digital television, linked on https://www.haca.ma/fr/node/1434 (a new edition can have another address, so
the link of the page is followed). robots.txt allows both, with Crawl-delay 10 (the fetch keeps it).

Two tables: per site MUX 1 and MUX 2, which the heading calls DVB-T, and per site MUX 3, DVB-T2. A cell is "618 MHz/39". Only facts
are taken: the site, the frequency and the system of the heading. A cell whose channel is not the one of its frequency is a
mistake in the document and nothing says which of the two is right: it is not in the lists, the feed keeps it as "implausible".

A site in Western Sahara gets the code ISO 3166-1 has for that area (docs/how-it-works/cables-terrestrial.md, "Countries").

Frequencies that are assigned are a plan, no measurement. One network per site, named as the document names it; it gives no
region or province. A document with other headings, a row that is not understood or a site that is there twice is refused, so the previous
feed stays.
"""
import re

from ..common import MB, SYSTEM_DVB_T, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, any_values, channel_of, left_out, terrestrial_values
from ..network_feed import make_line

COUNTRY = "MA"
WESTERN_SAHARA = {"Laayoune", "Boujdour", "Boukraa", "Dakhla", "Smara"}  # ISO 3166-1 has a code of its own for this area: EH
PAGE = "https://www.haca.ma/fr/node/1434"
LINK = r'href="([^"]*/Fr[^"/]*TNT[^"/]*\.pdf)"'
TITLE = re.compile(r"Fréquences assignées pour la diffusion (des deux multiplex \(DVB-T\)|du multiplex \(DVB-T2\))")
SYSTEMS = {"des deux multiplex (DVB-T)": SYSTEM_DVB_T, "du multiplex (DVB-T2)": SYSTEM_DVB_T2}
COLUMNS = {SYSTEM_DVB_T: re.compile(r"^\s*Multiplex n°1\s+Multiplex n°2\s*$", re.M), SYSTEM_DVB_T2: re.compile(r"^\s*Multiplex n°3 \(DVB-T2\)\s*$", re.M)}
CELLS = {SYSTEM_DVB_T: 2, SYSTEM_DVB_T2: 1}
CELL = re.compile(r"(\d{3}) MHz ?/ ?(\d{2})(?!\d)")
# The look ahead refuses a text of more than one line at once, not once per cell.
ROW = re.compile(r"(?=.*\Z)\s*(\S(?:.*?\S)?)\s{2,}(\d{3} MHz.*)")


def tables(text):
	"""{system: the text of its table}. ValueError unless there is exactly one table per system, with its columns."""
	parts = TITLE.split(text)
	if parts[1::2] != list(SYSTEMS):
		raise ValueError("not the two tables of DVB-T and DVB-T2 (has the document changed?)")
	found = {SYSTEMS[title]: body for title, body in zip(parts[1::2], parts[2::2])}
	for system, body in found.items():
		if not COLUMNS[system].search(body) or len(set(re.findall(r"Multiplex n°\d", body))) != CELLS[system]:
			raise ValueError("other multiplex columns than expected (has the document changed?)")
	return found


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	out = []
	for system, body in tables(text).items():
		sites = set()
		for raw in body.splitlines():
			if not re.search(r"\d\s*MHz", raw):
				continue
			row = ROW.fullmatch(raw)
			cells = CELL.findall(row.group(2)) if row else []
			if len(cells) != CELLS[system] or CELL.sub("", row.group(2)).strip():
				raise ValueError(f"a row that is not understood: {raw.strip()[:80]!r} (has the document changed?)")
			name = row.group(1)
			if name in sites:
				raise ValueError(f"the site {name[:60]!r} is there twice (has the document changed?)")
			sites.add(name)
			country = "EH" if name in WESTERN_SAHARA else COUNTRY
			for mhz, channel in ((int(a), int(b)) for a, b in cells):
				khz = mhz * 1000
				if channel_of(khz, COUNTRY) != channel:
					left_out(stats, "cells left out: the channel is not the one of the frequency", "implausible",
						make_line(TERRESTRIAL, country, name, any_values(khz, COUNTRY, system)),
						"the channel number is not the one of the frequency", channel=channel)
					continue
				out.append(make_line(TERRESTRIAL, country, name, terrestrial_values(khz=khz, system=system, country=COUNTRY)))
		if not sites:
			raise ValueError("a table without sites (has the document changed?)")
	return out


FEED = FeedSource("ma-haca", COUNTRY, TERRESTRIAL, "HACA, frequencies assigned to digital television (PDF)", PAGE, PAGE, "pdf", 4 * MB,
	parse, "terms of haca.ma: electronic reproduction with the source and \"droits réservés\" named, non-commercial use only; "
	"only facts are taken", "Source: HACA (www.haca.ma), droits réservés", pattern=LINK, basis="plan")
