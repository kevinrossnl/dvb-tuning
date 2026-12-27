"""Croatia, terrestrial: the channel of the national multiplexes M1 and M2 in each of the nine digital regions (D1-D9)
and of the two local networks (Zagreb, Sveta Nedelja), kept in curated/terrestrial/hr-channel-plan.json.

There is no list a program may read. The values are from two public PDFs and an overview: HAKOM (the regulator), "Plan
digitalne televizije 2019, raspodjela kanala" (the channel per network and region), and the coverage table of the pay-TV
service EVOtv (Hrvatski Telekom, file of 25 February 2021: the channels per transmitter site). M1 and M2 are the same in
both for every region. The channel of the local network of Zagreb (22) is in the plan. The channel overview of the network
operator OIV (its public reception map) has these 19 channels too (compared on 2026-12-22) and is the only source of the
local network of Sveta Nedelja (43). robots.txt excludes it and its terms allow copying for personal use only, so no
workflow fetches it. Not taken: the pay multiplexes (the two documents differ)
and the local network of Šibenik (only planned).

One network per digital region, with the number of the plan and its main town as the name; DVB-T2 (HAKOM: only DVB-T2
since the end of 2020), 8 MHz. Nothing is fetched (FEED.maintainers): after the monthly comparison with the overview the maintainers set "checked" and write inputs/feeds/terrestrial/hr-hakom.json again
(docs/sources/cables-terrestrial-by-hand.md, "HR"). Only facts are taken; no licence is stated.
"""
import json

from ..common import MB, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values
from ..network_feed import make_line

COUNTRY = "HR"
FILE = "curated/terrestrial/hr-channel-plan.json"
PAGE = "https://hakom.hr/UserDocsImages/dokumenti/2021/Plan_digitalne_televizije-2019-raspodjela_kanala.pdf"
FORMAT = 1


def parse(data, stats):
	"""data: the text or bytes of FILE. -> [Line]. ValueError when it is not that file or a channel is none."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the channel plan is not JSON") from None
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("country") != COUNTRY or not doc.get("regions"):
		raise ValueError("not the channel plan of Croatia (format %d)" % FORMAT)
	out = []
	for region in doc["regions"]:
		for network, channel in region["channels"].items():
			values = terrestrial_values(channel=channel, system=SYSTEM_DVB_T2, country=COUNTRY)
			if values is None:
				raise ValueError(f"{region['region']} {network}: {channel!r} is no channel")
			stats[f"lines of {network}"] += 1
			out.append(make_line(TERRESTRIAL, COUNTRY, region["name"], values))
	return out


FEED = FeedSource("hr-hakom", COUNTRY, TERRESTRIAL, "HAKOM, channel plan of digital television per region (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© HAKOM, © Hrvatski Telekom, © OIV; no licence stated; only facts are taken",
	"Source: HAKOM (Hrvatska regulatorna agencija za mrežne djelatnosti), Hrvatski Telekom, OIV (Odašiljači i veze)", maintainers=True,
	basis="plan")
