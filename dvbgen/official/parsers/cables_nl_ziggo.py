"""Netherlands, cable: Ziggo, the help page "Frequentiewijziging" (what to fill in when the TV asks for new settings):
"Frequentie: 474 MHz", "NetwerkID: 5555 ... 4444 ... 6666 ... 3333" (per kind of customer, with or without smartcard),
"Modulatie: QAM256", "Symboolsnelheid: 6900 kSymbols/sec".

robots.txt of ziggo.nl disallows every page outside /content/dam/ for automated requests, so the workflow does not read
it: the maintainers deliver the feed cables/nl-ziggo.json, made from its text with this parser (FEED.maintainers).

One network ("NL-ziggo"), one line: the start frequency with the symbol rate and modulation of the page, for a network
scan (enigma2 finds the other transponders through the network information table). The network IDs depend on the kind
of customer, not on a region, so the line has none. No licence stated (© Ziggo / VodafoneZiggo); only facts.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "NL"
PAGE = "https://www.ziggo.nl/klantenservice/televisie-radio/frequentiewijziging"
FREQUENCY = re.compile(r"Frequentie\s*(?::\s*)?(\d{3}(?:[.,]\d+)?)\s*MHz", re.I)
MODULATION = re.compile(r"Modulatie\s*(?::\s*)?(?:QAM\s*(?:-\s*)?(\d{2,3})|(\d{2,3})\s*(?:-\s*)?QAM)", re.I)
SYMBOL_RATE = re.compile(r"Symbo(?:ol|l)\s*(?:snelheid|rate|frequentie)\s*(?::\s*)?(\d{4})", re.I)
NETWORK_ID = re.compile(r"Netwerk\s*(?:-\s*)?ID\s*(?::\s*)?(\d{4,5})", re.I)


def values(text):
	"""(kHz, QAM, symbol rate kS/s, network IDs) of the page text; ValueError when a value is missing or the page gives
	two different ones."""
	found = []
	for name, pattern in (("frequency", FREQUENCY), ("modulation", MODULATION), ("symbol rate", SYMBOL_RATE)):
		hits = {next(g for g in (m if isinstance(m, tuple) else (m,)) if g) for m in pattern.findall(text)}
		if len(hits) != 1:
			raise ValueError(f"Ziggo: {len(hits)} different values for the {name} (has the page changed?)")
		found.append(hits.pop())
	khz = round(float(found[0].replace(",", ".")) * 1000)
	qam, rate = int(found[1]), int(found[2])
	if qam not in QAM or not 40000 <= khz <= 1100000 or not 1000 <= rate <= 7200:
		raise ValueError(f"Ziggo: {khz} kHz QAM{qam} {rate} kS/s is no cable transponder")
	nids = sorted({int(n) for n in NETWORK_ID.findall(text)} | {int(n) for n in re.findall(r"\b(\d{4})\s+voor\s+(?:particuliere|zakelijke)", text)})
	return khz, qam, rate, nids


def parse(text, stats):
	"""text: the text of the page (str or bytes). -> [Line]."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	khz, qam, rate, nids = values(text)
	stats["network IDs on the page (per kind of customer, not written)"] += len(nids)
	return [make_line(CABLE, COUNTRY, "Ziggo", cable_values(khz, rate, qam))]


FEED = FeedSource("nl-ziggo", COUNTRY, CABLE, "Ziggo, Frequentiewijziging (help page, the settings when the TV asks)",
	PAGE, PAGE, "html", 2 * MB, parse, "no licence stated (© VodafoneZiggo); only facts are taken", "Source: Ziggo",
	start_values=True, maintainers=True, basis="operator")
