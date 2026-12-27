"""Switzerland, cable: Leucom, "Digital-TV Suchlauf" (help page), delivered by the maintainers (FEED.maintainers).

The page gives the values of a manual search for two networks, each below its own heading: the Stafag area and Eschlikon ("Netzwerk-ID", "Frequenz" or
"Netzwerk-Frequenz", "Symbolrate", "QAM"). One network with one line for each: the start frequency of a network scan, no list, and the
name says so (dvbgen/networks.py start_name()). A section without all four values, or with a value twice, is refused.
"""
import re

from ..common import CABLE, MB, FeedSource
from . import _scanvalues
from ._scanvalues import number

COUNTRY = "CH"
PAGE = "https://www.leucom.ch/faqs/digital-tv/"
AREAS = {"Stafag": "Leucom, Stafag", "Eschlikon": "Leucom, Eschlikon"}
HEAD = re.compile(r"^[ \t]*Sendersuchlauf\b.*$", re.M)
NETWORK_ID = re.compile(r"^\s*Netzwerk-ID:\s{0,5}(\d{1,5})\s*$", re.M)
FREQUENCY = re.compile(r"^\s*(?:Netzwerk-)?Frequenz:\s{0,5}(\d{6})\b", re.M)
SYMBOL_RATE = re.compile(r"^\s*Symbolrate:\s{0,5}(\d{4})\b", re.M)
MODULATION = re.compile(r"^\s*QAM(?:-Modulation)?:\s{0,5}(\d{2,3})\b", re.M)


def parse(data, stats):
	"""data: the text of the page (bytes or text). -> [Line], one per network."""
	from ...networks import start_name  # not at the top: dvbgen/networks.py reads this package
	text = _scanvalues.text_of(data)
	heads = list(HEAD.finditer(text))
	found = {}
	for at, head in enumerate(heads):
		section = text[head.end():heads[at + 1].start() if at + 1 < len(heads) else len(text)]
		if not NETWORK_ID.search(section):  # the table of contents, and the sections per brand of television
			continue
		area = [a for a in AREAS if a in head[0]]
		if len(area) != 1 or area[0] in found:
			raise ValueError(f"values below an unknown heading: {head[0].strip()[:60]!r} (has the page changed?)")
		found[area[0]] = _scanvalues.line(COUNTRY, start_name(AREAS[area[0]]), number(section, FREQUENCY, "frequency"),
			number(section, SYMBOL_RATE, "symbol rate"), number(section, MODULATION, "modulation"), number(section, NETWORK_ID, "network ID"))
	if set(found) != set(AREAS):
		raise ValueError(f"no values for {', '.join(sorted(set(AREAS) - set(found)))} (has the page changed?)")
	return [found[a] for a in AREAS]


FEED = FeedSource("ch-leucom", COUNTRY, CABLE, "Leucom, Digital-TV Suchlauf (help page): start frequencies only", PAGE, PAGE, "txt", MB, parse,
	"© Leucom; only facts are taken", "Source: Leucom", start_values=True, maintainers=True, basis="operator")
