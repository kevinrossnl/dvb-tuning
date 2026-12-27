"""France, terrestrial: the frequency plans of Arcom, the regulator, for the deployment of the UHD network R9 in 2024, kept
by hand in curated/terrestrial/fr-channel-plan.json: per transmitter site the channel of the networks R1, R2, R4, R6, R7,
of the local network and of R9.

Seven PDFs of one page each, 23 January to 18 July 2024, with the plan before ("actuel") and after ("futur") the change:
the values are those after it. It is a plan, no measurement, and it holds only the sites that got R9, not every site of the
country. R3 stopped on 6 June 2025 and is left out. R9 was planned at every one of these sites and has been taken off air
at a part of them since; the plans do not say where, so its channel stays in the list.

One network per region of the file ("regions"): neighbouring sites with the same channels for R2, R4, R6 and R7, which are
planned per area, while R1 and R9 differ from site to site: the region has the channels of all its sites. check() refuses
what can not be right: a channel outside 21-48, a channel twice at one site or another R2, R4, R6 or R7 in one region
without a "note" that says why, a site in no region or in two.

DVB-T2 for R9, DVB-T for the others; a channel that is R9 at one site and another network at another site of the region is
auto (DVB-T/T2); the PDFs themselves name no system. 8 MHz. The plans give channels, no frequencies: the lines have the offset of +166 kHz that the open lists
have for every French channel. Nothing is fetched (FEED.maintainers; docs/sources/cables-terrestrial-by-hand.md, "FR").
"""
import json
import re

from ..common import MB, SYSTEM_DVB_T, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values, uhf_frequency
from ..network_feed import make_line

COUNTRY = "FR"
FILE = "curated/terrestrial/fr-channel-plan.json"
PAGE = "https://arcom.fr/sites/default/files/2024-07/00-Plan-de-Frequences-Deploiement-du-18-juillet.pdf"
FORMAT = 1
CHANNELS = range(21, 49)  # UHF below 694 MHz
OFFSET_KHZ = 166
AREA_NETWORKS = ("R2", "R4", "R6", "R7")  # one channel per area
UHD = "R9"
NETWORKS = ("R1", *AREA_NETWORKS, UHD, "local")
CODE = re.compile(r"A?\d{4,5}")


def _check_site(site, documents):
	where = f"{site['code']} {site['name']}"
	if not CODE.fullmatch(site["code"]):
		raise ValueError(f"{where}: no station code")
	if site["document"] not in documents:
		raise ValueError(f"{where}: the document {site['document']} is not in documents")
	if not site["channels"] or not set(site["channels"]) <= set(NETWORKS):
		raise ValueError(f"{where}: the networks are {', '.join(NETWORKS)}, not {', '.join(site['channels'])}")
	channels = list(site["channels"].values())
	for channel in channels:
		if channel not in CHANNELS or isinstance(channel, bool):
			raise ValueError(f"{where}: {channel!r} is no channel from 21 to 48")
	if len(set(channels)) != len(channels) and not site.get("note"):
		raise ValueError(f"{where}: a channel twice, without a note")


def check(doc):
	"""ValueError for a plan file that can not be right (see the module text)."""
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("country") != COUNTRY or not doc.get("sites") or not doc.get("regions"):
		raise ValueError("not the channel plan of France (format %d)" % FORMAT)
	sites = {}
	for site in doc["sites"]:
		_check_site(site, doc["documents"])
		if site["code"] in sites:
			raise ValueError(f"the site {site['code']} is there twice")
		sites[site["code"]] = site
	names, used = set(), set()
	for region in doc["regions"]:
		if region["name"] in names or not region["sites"]:
			raise ValueError(f"{region['name']}: twice, or without sites")
		names.add(region["name"])
		for code in region["sites"]:
			if code not in sites or code in used:
				raise ValueError(f"{region['name']}: the site {code} is unknown or in two regions")
			used.add(code)
		area = {tuple(sites[c]["channels"].get(n) for n in AREA_NETWORKS) for c in region["sites"]}
		if len(area) > 1 and not region.get("note"):
			raise ValueError(f"{region['name']}: other channels for {', '.join(AREA_NETWORKS)} in one region, without a note")
	if set(sites) - used:
		raise ValueError(f"in no region: {', '.join(sorted(set(sites) - used))}")


def parse(data, stats):
	"""data: the text or bytes of FILE. -> [Line]. ValueError when it is not that file or it can not be right."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the channel plan is not JSON") from None
	check(doc)
	sites = {s["code"]: s for s in doc["sites"]}
	out = []
	for region in doc["regions"]:
		systems = {}
		for code in region["sites"]:
			stats["sites"] += 1
			for network, channel in sites[code]["channels"].items():
				systems.setdefault(channel, set()).add(SYSTEM_DVB_T2 if network == UHD else SYSTEM_DVB_T)
		for channel, found in sorted(systems.items()):
			system = min(found) if len(found) == 1 else None
			stats["channels with DVB-T and DVB-T2 in one region"] += system is None
			values = terrestrial_values(uhf_frequency(channel, COUNTRY) + OFFSET_KHZ, system=system, country=COUNTRY)
			out.append(make_line(TERRESTRIAL, COUNTRY, region["name"], values))
	return out


FEED = FeedSource("fr-arcom", COUNTRY, TERRESTRIAL, "Arcom, frequency plans of digital television of 2024 (entered by hand)",
	PAGE, PAGE, "json", MB, parse, "© Arcom; no licence stated; only facts are taken",
	"Source: Arcom (Autorité de régulation de la communication audiovisuelle et numérique)", maintainers=True, basis="plan")
