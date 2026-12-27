"""Germany, cable: PŸUR (Tele Columbus), "Transportstrombelegung/Frequenzliste" of the backbone network (PDF), linked from
the page of the channel lists (the address has the date of the edition, so the link is taken from the page at every run).

Two columns of blocks, one per transport stream: "Kanal: S21 (306 MHz)" (or "D514 (514 MHz)"), TSID, ONID, "Const.: 256 QAM",
"Symb.: 6.900 Msym/s". One network ("PYUR", the network cables.xml has), one line per frequency: a full list. A few
frequencies are there more than once (other regional programmes in the same place, and the page of the radio
programmes), with their own TSID, so the lines have no TSID. The document says that it is valid for the upgraded
backbone network only. The page also links a list of Berlin; its edition of June 2026 has the same frequencies, so it is not read.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "DE"
PAGE = "https://www.pyur.com/privat/fernsehen/senderliste"
CHANNEL = re.compile(r"Kanal:\s{0,20}[A-Z]{1,2}\d{1,3}\s{0,5}\((\d{3}) MHz\)")
MODULATION = re.compile(r"Const\.:\s{0,20}(\d{2,3}) QAM")
SYMBOL_RATE = re.compile(r"Symb\.:\s{0,20}(\d)[.,](\d{3}) Msym/s")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	freqs = sorted({int(f) for f in CHANNEL.findall(text)})
	qams = {int(q) for q in MODULATION.findall(text)}
	rates = {int(a + b) for a, b in SYMBOL_RATE.findall(text)}
	if not freqs:
		raise ValueError("no channels with a frequency (has the document changed?)")
	# the columns of the text can not be told apart safely, so one modulation and one symbol rate must hold for all
	if len(qams) != 1 or len(rates) != 1 or not qams <= set(QAM):
		raise ValueError(f"not one modulation and symbol rate: {sorted(qams)}, {sorted(rates)} (has the document changed?)")
	qam, rate = qams.pop(), rates.pop()
	return [make_line(CABLE, COUNTRY, "PYUR", cable_values(mhz * 1000, rate, qam)) for mhz in freqs]


FEED = FeedSource("de-pyur", COUNTRY, CABLE, "PŸUR, Frequenzliste Backbone (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"no licence stated (© Tele Columbus AG); only facts are taken", "Source: PŸUR (Tele Columbus AG)",
	pattern=r'href="((?:https:)?//assets\.ctfassets\.net/[^"]*/Frequenzliste_Backbone_[^"/]*\.pdf)"', basis="operator")
