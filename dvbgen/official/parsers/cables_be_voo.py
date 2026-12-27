"""Belgium, cable: VOO (Wallonia, Brussels), CI+ user guide (PDF, FR/NL/DE).

One start frequency with symbol rate and QAM for a network scan: "Fréquence (KHz): 330000", "Modulation (QAM): 64",
"Taux de symbole KS/s: 6875". One network ("BE-voo"), one line.
"""
import re

from .cables_be_telenet import start_line
from ..common import CABLE, MB, FeedSource

COUNTRY = "BE"
PATTERNS = (re.compile(r"Fr[ée]quence\s*\(KHz\)\s*:\s*(\d{6})", re.I), re.compile(r"Modulation\s*\(QAM\)\s*:\s*(\d{2,3})", re.I),
	re.compile(r"Taux\s+de\s+symbole\s+KS/s\s*:\s*(\d{4})", re.I))


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	return start_line(text, PATTERNS, COUNTRY, "VOO")


URL = "https://assistance.voo.be/content/dam/voo/support/documents/2201_VOO_CI+_UG_FR_NL_DE.pdf"
FEED = FeedSource("be-voo", COUNTRY, CABLE, "VOO, CI+ user guide (PDF)", URL, URL, "pdf", 10 * MB, parse,
	"no licence stated (© VOO SA); only facts are taken", "Source: VOO", start_values=True, basis="operator")
