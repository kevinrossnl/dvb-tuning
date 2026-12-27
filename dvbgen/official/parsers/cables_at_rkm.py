"""Austria, cable: RKM (Regional Kabel-TV Mölltal, Carinthia), "TV Programmübersicht" (PDF), linked from the television page (the
address has the date of the edition, so the link is taken from the page at every run).

One row per programme: name, channel, frequency ("S 24  330,00 MHz"), symbol rate and modulation. One network ("RKM Mölltal"), one line
per frequency. The document leaves the programmes of Sky out, so a frequency with only those is not in it.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "AT"
PAGE = "https://www.rkm.at/fernsehen-radio"
ROW = re.compile(r"\b[SC] ?\d{1,2}\s{1,20}(\d{3}),(\d{2}) MHz\s{1,20}(\d{4})\s{1,20}QAM (\d{2,3})\b")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]; ValueError when a frequency has two different values."""
	rows, found = ROW.findall(text), {}
	for mhz, part, rate, qam in rows:
		khz, values = int(mhz) * 1000 + int(part) * 10, (int(rate), int(qam))
		if values[1] not in QAM or not 110000 <= khz <= 1100000:
			raise ValueError(f"{khz} kHz with QAM{qam} is no line of a cable network")
		if found.setdefault(khz, values) != values:
			raise ValueError(f"{khz} kHz has two symbol rates or modulations")
	if not rows or len(rows) != sum("MHz" in line for line in text.splitlines()):
		raise ValueError("a row with a frequency can not be read (has the document changed?)")
	return [make_line(CABLE, COUNTRY, "RKM Mölltal", cable_values(khz, rate, qam)) for khz, (rate, qam) in sorted(found.items())]


FEED = FeedSource("at-rkm", COUNTRY, CABLE, "RKM Regional Kabel-TV Mölltal, TV Programmübersicht (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"no licence stated (© RKM Regional Kabel-TV Mölltal); only facts are taken", "Source: RKM Regional Kabel-TV Mölltal",
	pattern=r'href="(/sites/default/files/\d{4}-\d{2}/\d{8}-TV-Programmuebersicht-Digital\.pdf)"', basis="operator")
