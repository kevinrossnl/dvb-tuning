"""Austria, cable: AiNet (Judenburg, Styria), "Kabel-TV Frequenzliste" (PDF, dated), linked from the download page (the address is a
number with a key of the edition, so the link is taken from the page at every run).

Columns of programmes with channel and frequency ("C21   474", "S37   434"), and once the values of the network ("Symbolrate: 6900",
"Modulation: 256 QAM", "Netzwerk ID: 1", "Startfrequenz: 474 MHz"). One network ("AiNet Telekommunikations-Netzwerk", as in the open
lists), one line per frequency: a full list, with the frequencies of radio, of Sky and of the programmes without a name. A row whose channel and
frequency do not fit (a slip in the document) is left out.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values, left_out
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "AT"
PAGE = "https://www.ainet.at/download"
CELL = re.compile(r"([CS])(\d{2})\s{1,40}(\d{3})\b")
MARK = re.compile(r"[CS]\d{2}(?=\s|$)")  # a channel; the longest names touch it
VALUES = {"symbol rate": re.compile(r"Symbolrate: (\d{4})\b"), "modulation": re.compile(r"Modulation: (\d{2,3}) QAM\b"),
	"network ID": re.compile(r"Netzwerk ID: (\d{1,5})\b"), "start frequency": re.compile(r"Startfrequenz: (\d{3}) MHz\b")}
STAND = re.compile(r"Stand: ([^\W\d_]{3,9} \d{4})\b")


def channel_mhz(band, number):
	"""The centre frequency of a channel of this network (MHz), an 8 MHz raster; None for no channel."""
	if band == "C":
		return 306 + 8 * number if 21 <= number <= 69 else None
	return 138 + 8 * number if 21 <= number <= 41 else None


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	values = {}
	for name, pattern in VALUES.items():
		found = set(pattern.findall(text))
		if len(found) != 1:
			raise ValueError(f"{len(found)} values for the {name} (has the document changed?)")
		values[name] = int(found.pop())
	if values["modulation"] not in QAM or values["network ID"] > 0xFFFF:
		raise ValueError(f"QAM {values['modulation']} / network ID {values['network ID']} not valid")
	cells = CELL.findall(text)
	if not cells or len(cells) != len(MARK.findall(text)):
		raise ValueError("a channel without a frequency next to it (has the document changed?)")
	out = []
	for mhz, band, number in sorted({(int(mhz), band, int(n)) for band, n, mhz in cells}):
		line = make_line(CABLE, COUNTRY, "AiNet Telekommunikations-Netzwerk", cable_values(mhz * 1000, values["symbol rate"], values["modulation"]),
			nid=values["network ID"])
		if channel_mhz(band, number) != mhz:
			left_out(stats, "left out: channel and frequency do not agree", "implausible", line,
				"the frequency is not the one of the channel", channel=f"{band}{number:02d}")
			continue
		out.append(line)
	if values["start frequency"] * 1000 not in {line.frequency for line in out}:
		raise ValueError("the start frequency is not in the list (has the document changed?)")
	stand = STAND.search(text)
	set_day(stats, stand and stand.group(1))
	return out


FEED = FeedSource("at-ainet", COUNTRY, CABLE, "AiNet, Kabel-TV Frequenzliste (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"no terms of use stated (© AiNet); only facts are taken", "Source: AiNet",
	pattern=r'<h3>Kabel-TV Frequenzliste</h3>(?:(?!<h[1-6])[\s\S]){0,1000}?href="(/web/content/\d{1,9}(?:\?unique=[0-9a-f]{1,64})?)"', basis="operator")
