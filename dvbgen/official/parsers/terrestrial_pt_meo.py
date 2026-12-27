"""Portugal, terrestrial: MEO (the operator of the Portuguese DTT network, TDT), the list of transmitters of the page
"Emissores" (tdt.telecom.pt/emissores). The page is a JavaScript application; its data are the JSON of
servicos.apps.meo.pt/Services/TDTService.svc/emissores, read directly (no browser).

Fields used: Canal (the channel), Frequencia ("582-590 MHz": the band of the channel, checked against the channel),
DataAtualizacao (the date of the data). Not read: the coordinates and the name of each station. Every record is dated
31-05-2022 (after the 700 MHz clearance; checked 2026-12-17): the parser reports the newest date, so the report shows
how old the list is.

Portugal has one DTT multiplex, broadcast on another channel per area. One network for the country ("Portugal",
PT-portugal: the region terrestrial.xml has) with one line per channel in use: a receiver scans the channels of the
country, and 261 networks of one line each (one per station) would not help it. System auto (the list does not say;
Portugal broadcasts DVB-T), bandwidth from the band (UHF: 8 MHz).
"""
import json
import re

from ..common import any_values, left_out, MB, TERRESTRIAL, FeedSource, terrestrial_values, uhf_frequency
from ..network_feed import make_line

COUNTRY = "PT"
PAGE = "https://tdt.telecom.pt/emissores"
URL = "https://servicos.apps.meo.pt/Services/TDTService.svc/emissores"
BAND = re.compile(r"^\s*(\d{3})\s*-\s*(\d{3})\s*MHz\s*$")


def parse(data, stats):
	"""data: the JSON (bytes). -> [Line]."""
	try:
		records = json.loads(data.decode("utf-8-sig"))
	except ValueError as e:
		raise ValueError(f"not JSON: {e}") from None
	if not isinstance(records, list) or not records:
		raise ValueError("not a list of transmitters")
	out, dates = [], set()
	for r in records:
		if not isinstance(r, dict) or "Canal" not in r:
			raise ValueError("a record without Canal (has the service changed?)")
		channel = r.get("Canal")
		channel = channel if isinstance(channel, int) and not isinstance(channel, bool) else None
		values = terrestrial_values(channel=channel)
		m = BAND.match(str(r.get("Frequencia") or ""))
		if values is None or (m and uhf_frequency(channel) != (int(m.group(1)) + 4) * 1000):
			left_out(stats, "stations left out: no European channel, or the band does not fit the channel", "implausible",
				make_line(TERRESTRIAL, COUNTRY, "Portugal", any_values((int(m.group(1)) + 4) * 1000, COUNTRY)) if m else None,
				"the frequency is not the one of the channel", channel=channel)
			continue
		if r.get("DataAtualizacao"):
			dates.add(str(r["DataAtualizacao"]))
		out.append(make_line(TERRESTRIAL, COUNTRY, "Portugal", values))
	if dates:
		newest = max(dates, key=lambda d: tuple(reversed(d.split("-"))))
		stats[f"stations, newest date of the data {newest[:10]}"] += len(out)
	return out


FEED = FeedSource("pt-meo", COUNTRY, TERRESTRIAL, "MEO, TDT transmitters (the JSON of tdt.telecom.pt/emissores)", PAGE, URL,
	"json", 2 * MB, parse, "no licence stated (© MEO - Serviços de Comunicações e Multimédia, S.A.); only facts are taken",
	"Source: MEO (TDT, tdt.telecom.pt)", basis="operator")
