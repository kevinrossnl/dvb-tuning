"""Slovenia, terrestrial: the channels of multiplex A (RTV Slovenija), the only national DVB-T multiplex, in its three
programme areas (vzhod, center, zahod), kept by hand in curated/terrestrial/si-channel-plan.json.

The channels in use are those of the transmitter list of RTV Slovenija of 2026-12-22 (27, 28, 29, 32 and 39). The three
areas and their main channels are from two other public lists; the other channels of an area follow from where the
transmitters are. The list itself names no areas. One network per area: first the channel of the main transmitters, then those of the small transmitters. 8 MHz,
DVB-T (the title of the list, and the regulator AKOS: https://arhiv.akos-rs.si/digital-tv-networks); the modes are not in
the sources (auto).

Nothing is fetched (FEED.maintainers): a maintainer compares the file with the list, sets "checked" and writes
inputs/feeds/terrestrial/si-rtvslo.json again (docs/sources/cables-terrestrial-by-hand.md, "SI"). Only facts are taken.
"""
import json

from ..common import MB, SYSTEM_DVB_T, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import make_line

COUNTRY = "SI"
FILE = "curated/terrestrial/si-channel-plan.json"
PAGE = "https://www.rtvslo.si/oz/oddajniki/dvbt"
FORMAT = 1


def parse(data, stats):
	"""data: the text or bytes of FILE. -> [Line]. ValueError when it is not that file or a channel is none."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the channel plan is not JSON") from None
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("country") != COUNTRY or not doc.get("areas"):
		raise ValueError("not the channel plan of Slovenia (format %d)" % FORMAT)
	out = []
	for area in doc["areas"]:
		for channel in [area["main"], *area["relays"]]:
			values = terrestrial_values(channel=channel, system=SYSTEM_DVB_T, country=COUNTRY)
			if values is None:
				raise ValueError(f"{area['area']}: {channel!r} is no channel")
			stats["lines of main transmitters" if channel == area["main"] else "lines of relays"] += 1
			out.append(make_line(TERRESTRIAL, COUNTRY, area["name"], values))
	return out


FEED = FeedSource("si-rtvslo", COUNTRY, TERRESTRIAL, "RTV Slovenija, DVB-T transmitters of multiplex A (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© RTV Slovenija; only facts are taken",
	"Source: RTV Slovenija (channels); dvbt.uporabi.net and satbroadcasts.com (areas)", maintainers=True, basis="operator")
