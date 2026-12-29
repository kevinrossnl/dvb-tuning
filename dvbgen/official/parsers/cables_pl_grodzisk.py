"""Poland, cable: Grodziska Spółdzielnia Mieszkaniowa (GSM, a housing cooperative), "Telewizja kablowa GSM" (HTML).

The page gives the values for a search by hand below "Dane do odbioru telewizji cyfrowej DVB-C": the frequencies in one line ("częstotliwości w
MHz –346, 354, ..."), "symbol rate – 6900" and "QAM – 256". One network, one line per frequency: a full list. No network ID. The page does
not name its town.
"""
import html
import re

from ..common import CABLE, MB, FeedSource
from . import _scanvalues
from ._scanvalues import number

COUNTRY = "PL"
PAGE = "https://gsm-grodzisk.pl/strona/telewizja-kablowa-gsm/"
TAG = re.compile(r"<[^<>]{0,5000}>")
HEAD = "Dane do odbioru telewizji cyfrowej DVB-C"
FREQUENCIES = re.compile(r"częstotliwości w MHz ?[–-] ?(\d{3}(?:, ?\d{3}){1,100}) symbol rate\b")
SYMBOL_RATE = re.compile(r"\bsymbol rate ?[–-] ?(\d{4})\b")
MODULATION = re.compile(r"\bQAM ?[–-] ?(\d{2,3})\b")


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]; ValueError when the page has another form."""
	text = " ".join(html.unescape(TAG.sub(" ", _scanvalues.text_of(data))).split())
	lists = FREQUENCIES.findall(text)
	if text.count(HEAD) != 1 or len(lists) != 1:
		raise ValueError("no single line with the frequencies for DVB-C (has the page changed?)")
	freqs = [int(f) for f in re.findall(r"\d{3}", lists[0])]
	if len(set(freqs)) != len(freqs) or any((f - freqs[0]) % 8 for f in freqs):
		raise ValueError("a frequency is there twice, or not on the raster of the others (has the page changed?)")
	rate, qam = number(text, SYMBOL_RATE, "symbol rate"), number(text, MODULATION, "modulation")
	return [_scanvalues.line(COUNTRY, "Grodziska Spółdzielnia Mieszkaniowa", f * 1000, rate, qam) for f in sorted(freqs)]


FEED = FeedSource("pl-grodzisk", COUNTRY, CABLE, "Grodziska Spółdzielnia Mieszkaniowa, Telewizja kablowa GSM (HTML)", PAGE, PAGE, "html", 4 * MB, parse,
	"no terms of use on the page (© Grodziska Spółdzielnia Mieszkaniowa); only facts are taken", "Source: Grodziska Spółdzielnia Mieszkaniowa", basis="operator")
