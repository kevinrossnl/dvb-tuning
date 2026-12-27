"""Finland, terrestrial: Traficom (Finnish Transport and Communications Agency), open data API, TV stations (OData
JSON). Both a feed and the check of terrestrial.xml read it.

Fields used: Municipality, StationName ("Mux-A Konginkangas"), Frequency (Hz) or else ChannelNumber, Latitude and
Longitude. Feed: one network per station, as the open lists group them (2026-12-21): "<municipality> <station>"
("Äänekoski Konginkangas"), or the municipality alone when the station has its name; the municipality is the area of
the line; one line per frequency. The API lists the stations of a bilingual municipality a second time under the
Swedish name (Espoo, then Esbo: same station, frequency and coordinates); only the first row counts. The API does not
say DVB-T or DVB-T2: the system stays auto.
"""
import json
import re

from ..common import MB, TERRESTRIAL, FeedSource, Source, add, empty, terrestrial_values, whole
from ..network_feed import make_line

COUNTRY = "FI"
PAGE = "https://opendata.traficom.fi/swagger/ui/index#/TVAsematiedot"
URL = ("https://opendata.traficom.fi/api/v13/TVAsematiedot?$select=Municipality,StationName,ChannelNumber,Frequency,"
	"Latitude,Longitude")
TERMS = "Traficom open data: free use with attribution"
ATTRIBUTION = "Source: Traficom (Finnish Transport and Communications Agency)"


def parse(data, stats):
	"""data: the OData JSON (bytes). -> [Line]."""
	doc = json.loads(data.decode("utf-8"))
	items = doc.get("value") if isinstance(doc, dict) else None
	if not isinstance(items, list):
		raise ValueError("no OData value list")
	out = []
	seen = set()
	for item in items:
		if not isinstance(item, dict):
			stats["rows left out: not an object"] += 1
			continue
		municipality = str(item.get("Municipality") or "").strip()
		station = station_name(item.get("StationName"))
		same = (station, item.get("Frequency"), item.get("ChannelNumber"), item.get("Latitude"), item.get("Longitude"))
		if station and same in seen:
			stats["rows left out: the same station again (Swedish name of the municipality)"] += 1
			continue
		seen.add(same)
		region = network_name(municipality, station) if municipality else ""
		hz = item.get("Frequency")
		channel = item.get("ChannelNumber")
		khz = int(hz) // 1000 if isinstance(hz, (int, float)) and not isinstance(hz, bool) and hz > 0 else None
		values = terrestrial_values(khz=khz) if khz else terrestrial_values(channel=channel if isinstance(channel, int) else None)
		if not region or values is None:
			stats["rows left out: no municipality or no frequency in a TV band"] += 1
			continue
		out.append(make_line(TERRESTRIAL, COUNTRY, region, values, area=municipality))
	return out


def station_name(text):
	"""The station of a StationName without the multiplex or operator in front ("Mux-A Hetta", "Elisa-Snåre")."""
	return re.sub(r"^(Mux-\S+\s+|Elisa-)", "", str(text or "").strip()).strip()


def network_name(municipality, station):
	"""The region of a station: "<municipality> <station>", or the municipality alone when the station has its name."""
	from ...networks import network_key
	if not station or network_key(COUNTRY, station) == network_key(COUNTRY, municipality):
		return municipality
	return f"{municipality} {station}"


def read(path):
	"""The check of terrestrial.xml: StationName ("Mux-A Alajärvi"), Municipality, ChannelNumber, Frequency (Hz)."""
	data = empty()
	with open(path, encoding="utf-8") as f:
		items = json.load(f).get("value", [])
	for item in items:
		hz = item.get("Frequency")
		khz = int(hz) // 1000 if isinstance(hz, (int, float)) and hz else None
		site = item.get("Municipality") or re.sub(r"^Mux-\S+\s+", "", item.get("StationName") or "")
		add(data, str(site).strip(), whole(item.get("ChannelNumber")), khz)
	return data


# Not complete yet: since 2026-12-21 the feed groups per station like the open lists (116 of their 198 Finnish
# regions have the key of a station; the rest are stations Traficom no longer lists); see
# docs/sources/cables-terrestrial-official.md "Complete lists" before FeedSource.complete is set.
FEED = FeedSource("fi-traficom", COUNTRY, TERRESTRIAL, "Traficom open data API, TV stations (TVAsematiedot, OData JSON)",
	PAGE, URL, "json", 20 * MB, parse, TERMS, ATTRIBUTION)
CHECK = Source(COUNTRY, "Traficom", PAGE, "traficom.json", TERMS, ATTRIBUTION, direct=(URL,), read=read,
	workflow_feed=FEED.feed)
