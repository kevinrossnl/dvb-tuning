"""Belgium, cable: Telenet (Flanders, Brussels), "Hoe stem ik de zenders af op mijn Samsung-tv?" (PDF).

The scan instructions give one start frequency with symbol rate and QAM for a network scan (the network ID depends on
the region or the postcode, so it is not written): "Frequentie de waarde 322000", "Modulatie de waarde 256QAM",
"Symboolfrequentie de waarde 6875". One network ("BE-telenet"), one line.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "BE"
PATTERNS = (re.compile(r"Frequentie\s+de\s+waarde\s+(\d{6})"), re.compile(r"Modulatie\s+de\s+waarde\s+(\d{2,3})\s*QAM"),
	re.compile(r"Symboolfrequentie\s+de\s+waarde\s+(\d{4})"))


def start_line(text, patterns, country, name):
	"""The one start transponder of a provider's scan instructions: each pattern (frequency kHz, QAM, symbol rate
	kS/s) must give one value; ValueError otherwise (the document changed)."""
	found = []
	for p in patterns:
		values = {int(v) for v in p.findall(text)}
		if len(values) != 1:
			raise ValueError(f"{name}: {len(values)} different values for {p.pattern[:30]} (has the document changed?)")
		found.append(values.pop())
	khz, qam, rate = found
	if qam not in QAM or not 40000 <= khz <= 1100000:
		raise ValueError(f"{name}: {khz} kHz QAM{qam} is no cable transponder")
	return [make_line(CABLE, country, name, cable_values(khz, rate, qam))]


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	return start_line(text, PATTERNS, COUNTRY, "Telenet")


URL = "https://www2.telenet.be/content/dam/www-telenet-be/klantenservice/kijken/zenderszoekensamsung.pdf"
FEED = FeedSource("be-telenet", COUNTRY, CABLE, "Telenet, \"Hoe stem ik de zenders af op mijn Samsung-tv?\" (PDF)", URL, URL,
	"pdf", 10 * MB, parse, "no licence stated (© Telenet BV); only facts are taken", "Source: Telenet", start_values=True,
	basis="operator")
