"""Ukraine, cable: Maxnet (Kharkiv), "Digital television DVB-C" (HTML): the settings of its digital channels ("Symbol rate - 6875",
"256 QAM") and the frequencies for manual tuning ("in Megahertz: 274, 282, ...").

One network ("Maxnet"), one line per frequency for manual tuning. The page also gives 514 MHz as the first and 314 MHz as the last
frequency of a scan; 514 is not among those for manual tuning, so it is no line.
"""
import html
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "UA"
PAGE = "https://maxnet.ua/en/b2c/tsifrovoye-tv/"
TAG = re.compile(r"<[^<>]{0,5000}>")
SYMBOL_RATE = re.compile(r"\bSymbol rate - (\d{4})\b")
MODULATION = re.compile(r"\bModulation [^.]{0,100}- (\d{2,3}) QAM\b")
FREQUENCIES = re.compile(r"\bmanual tuning in Megahertz: (\d{3}(?:, \d{3}){0,200})\.(?!\d)")


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]; ValueError when the page has another form."""
	text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	text = " ".join(html.unescape(TAG.sub(" ", text)).split())
	rates, qams, lists = {int(r) for r in SYMBOL_RATE.findall(text)}, {int(q) for q in MODULATION.findall(text)}, set(FREQUENCIES.findall(text))
	if len(rates) != 1 or len(qams) != 1 or not qams <= set(QAM) or len(lists) != 1:
		raise ValueError("no single symbol rate, modulation and list of frequencies on the page (has it changed?)")
	rate, qam, freqs = rates.pop(), qams.pop(), [int(f) for f in lists.pop().split(", ")]
	if len(set(freqs)) != len(freqs) or not all(110 <= f <= 1100 for f in freqs):
		raise ValueError("a frequency is there twice or is no frequency of a cable network (has the page changed?)")
	return [make_line(CABLE, COUNTRY, "Maxnet", cable_values(f * 1000, rate, qam)) for f in sorted(freqs)]


FEED = FeedSource("ua-maxnet", COUNTRY, CABLE, "Maxnet, Digital television DVB-C (HTML)", PAGE, PAGE, "html", 4 * MB, parse,
	"no licence stated (© LLC MAXNET); only facts are taken", "Source: Maxnet", basis="operator")
