"""Hungary, cable: Tarr, "Újrahangolás" (retuning, HTML).

The page gives the values for every receiver, one set for the whole network: "Kezdőfrekvencia: 370MHz", "Moduláció: 256QA" (256-QAM, cut
off on the page), "Jelátviteli sebesség: 6875kS/s", "Hálózati azonosító: 102". One network with one line and the network ID: the start
frequency of a network scan, not a list, and the name says so (dvbgen/networks.py start_name()).
"""
import html
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "HU"
PAGE = "https://www.tarr.hu/lakossagi/ujrahangolas"
SCRIPT = re.compile(r"<(script|style)\b.*?</\1\s*>", re.S | re.I)
TAG = re.compile(r"<[^<>]*>")
FREQUENCY = re.compile(r"Kezdőfrekvencia:\s{0,5}(\d{2,4})\s?MHz")
MODULATION = re.compile(r"Moduláció:\s{0,5}(\d{2,3})[ -]?QA")
SYMBOL_RATE = re.compile(r"Jelátviteli sebesség:\s{0,5}(\d{4})\s?kS/s")
NETWORK_ID = re.compile(r"Hálózati azonosító:\s{0,5}(\d{1,5})\b")


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line], one."""
	from ...networks import start_name  # not at the top: dvbgen/networks.py reads this package
	text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	text = html.unescape(TAG.sub(" ", SCRIPT.sub(" ", text)))
	found = []
	for pattern in (FREQUENCY, SYMBOL_RATE, MODULATION, NETWORK_ID):
		values = {int(v) for v in pattern.findall(text)}
		if len(values) != 1:
			raise ValueError(f"{len(values)} different values for {pattern.pattern.split(':')[0]} (has the page changed?)")
		found.append(values.pop())
	mhz, rate, qam, nid = found
	if qam not in QAM or not 110 <= mhz <= 1100 or not 1000 <= rate <= 7200 or not 0 < nid <= 0xFFFF:
		raise ValueError(f"{mhz} MHz, {rate} kS/s, QAM {qam}, network ID {nid}: no cable transponder")
	return [make_line(CABLE, COUNTRY, start_name("Tarr"), cable_values(mhz * 1000, rate, qam), nid=nid)]


FEED = FeedSource("hu-tarr", COUNTRY, CABLE, "Tarr, Újrahangolás (HTML)", PAGE, PAGE, "html", 5 * MB, parse,
	"no licence stated (© TARR Kft.); only facts are taken", "Source: Tarr", start_values=True, basis="operator")
