"""Austria, cable: Salzburg AG (CableLink TV), "Senderliste" (HTML).

The page has the values of the network ("Netzwerkfrequenz: 474 MHz", "Symbolrate: 6.900", "Netzwerk ID: 00001",
"Modulation: 256 QAM") and per programme its frequency ("474 MHz", the unit in a span of its own; radio programmes also on FM, "103,4" or "104").
One network ("Salzburg AG", the network cables.xml has), one line per cable frequency, with the network ID. The page says
that the list is valid for the regions Tennengau and Salzburg Stadt.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "AT"
PAGE = "https://www.salzburg-ag.at/internet-tv-telefon/fuer-privat/tv/senderliste.html"
START = re.compile(r"Netzwerkfrequenz:\s{0,5}(\d{3}) MHz")
SYMBOL_RATE = re.compile(r"Symbolrate:\s{0,5}(\d)\.(\d{3})\b")
NETWORK_ID = re.compile(r"Netzwerk ID:\s{0,5}(\d{1,5})\b")
MODULATION = re.compile(r"Modulation:\s{0,5}(\d{2,3}) QAM")
FREQUENCY = re.compile(r'(?<![\d.,])(\d{3})\s{1,5}<span class="station-list__frequency-unit">MHz')
FM_END = 110  # MHz: the FM band ends at 108


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]."""
	text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	start, rate, nid, qam = (p.search(text) for p in (START, SYMBOL_RATE, NETWORK_ID, MODULATION))
	if not (start and rate and nid and qam):
		raise ValueError("not all values of the network on the page (has the page changed?)")
	symbol_rate, network_id, modulation = int(rate.group(1) + rate.group(2)), int(nid.group(1)), int(qam.group(1))
	if modulation not in QAM or network_id > 0xFFFF:
		raise ValueError(f"QAM {modulation} / network ID {network_id} not valid")
	freqs = {int(f) for f in FREQUENCY.findall(text)}
	freqs = sorted(f for f in freqs if FM_END <= f <= 1100)
	if len(freqs) < 2 or int(start.group(1)) not in freqs:
		raise ValueError("no frequencies per programme (has the page changed?)")
	return [make_line(CABLE, COUNTRY, "Salzburg AG", cable_values(f * 1000, symbol_rate, modulation), nid=network_id)
		for f in freqs]


FEED = FeedSource("at-salzburgag", COUNTRY, CABLE, "Salzburg AG, Senderliste (HTML)", PAGE, PAGE, "html", 5 * MB, parse,
	"no licence stated (© Salzburg AG); only facts are taken", "Source: Salzburg AG", basis="operator")
