"""Austria, cable: kabelplus (formerly Kabelsignal; Lower Austria and Burgenland), "Programmliste TV-Programme digital"
(PDF, dated).

The line under the title has the values of every transponder ("QAM 256, Symbolrate 6.900, ID 222"); then two columns of
programmes: name, HD, place, frequency (MHz), kind. One network ("Kabelsignal Austria", the network cables.xml has), one
line per frequency of a television programme, with the network ID: a full list of the television transponders. The radio programmes
under the table are not read (FM frequencies stand next to the digital ones).
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "AT"
URL = "https://www.kabelplus.at/kabelplus/media/Drucksorten/Programmlisten/Programme-digital_Sendeplatz.pdf"
VALUES = re.compile(r"QAM (\d{2,3}), Symbolrate (\d)\.(\d{3}), ID (\d{1,5})\b")
PROGRAMME = re.compile(r"\s(\d{1,3})\s{1,20}(\d{3})\s{1,20}(?=[A-Z])")  # place, frequency, kind
RADIO = re.compile(r"RADIO-PROGRAMME")


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	m = VALUES.search(text)
	if not m:
		raise ValueError("no line with QAM, symbol rate and network ID (has the document changed?)")
	qam, rate, nid = int(m.group(1)), int(m.group(2) + m.group(3)), int(m.group(4))
	if qam not in QAM or nid > 0xFFFF:
		raise ValueError(f"QAM {qam} / network ID {nid} not valid")
	television = RADIO.split(text[m.end():], maxsplit=1)[0]
	freqs = sorted({int(f) for _, f in PROGRAMME.findall(television)})
	if not freqs:
		raise ValueError("no programmes with a frequency (has the document changed?)")
	out = []
	for mhz in freqs:
		if not 110 <= mhz <= 1100:
			stats["frequencies left out: outside the cable band"] += 1
			continue
		out.append(make_line(CABLE, COUNTRY, "Kabelsignal Austria", cable_values(mhz * 1000, rate, qam), nid=nid))
	return out


FEED = FeedSource("at-kabelplus", COUNTRY, CABLE, "kabelplus, Programmliste TV-Programme digital (PDF)", URL, URL, "pdf",
	10 * MB, parse, "no licence stated (© kabelplus GmbH); only facts are taken", "Source: kabelplus", basis="operator")
