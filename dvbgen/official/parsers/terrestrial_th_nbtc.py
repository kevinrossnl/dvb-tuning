"""Thailand, terrestrial: NBTC (the regulator), open data "technical database of the digital television stations", through its interface.

Written from the public manual of the interface and its list of fields; no real answer has been read with it yet. One request: POST with
{"token": <key>, "station_number": "All"}. The answer has "responseMessage" ("status": "Success" or "Failed", "description") and
"stationDetail": {station_id: record}. Read per station: station_number ("1.00": the main station of area 1, "1.02": a supplementary one), the
English name and the TV channels of the five multiplexes (station_mux1 to station_mux5). Not read: the address, the coordinates, the
operators, the antenna and the power.

The key is the secret KEY of the workflow (docs/maintainers/configuration.md): only in the body of the request, never in a URL, the log or a
file (feeds.fetch). Without it the source waits and nothing fails.

One region per main station, with the channels of its supplementary stations (the same number before the dot) and its name; an area without
a main station is "Station <number>". The interface does not name the system: DVB-T2, the standard Thailand chose for digital television
(ITU, "DTT Thailand", 2015). 8 MHz channels. A channel above 48 (the 700 MHz band, taken back from television) is not for the lists.
"""
import json
import re

from ..common import MB, NOT_UNDERSTOOD, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, left_out, terrestrial_values
from ..network_feed import make_line

COUNTRY = "TH"
KEY = "NBTC_API_TOKEN"  # the environment variable with the key
PAGE = "https://datacatalog.nbtc.go.th/dataset/cb3ba0c5-29b9-4189-a35c-632680c31526"
URL = "https://bcstandard.nbtc.go.th/dtv_station/api/get_dtv.php"
NUMBER = re.compile(r"(\d{1,4})\.(\d{1,3})")
CHANNELS = [f"station_mux{n}" for n in range(1, 6)]
NO_CHANNEL = ("", "-", "0", "None")  # the manual does not say how a missing multiplex is written
LAST_UHF = 69  # a number above it is no TV channel
REFUSED = ("Invalid Token", "Token Not Found")


def request(key):
	"""The body of the one request."""
	return json.dumps({"token": key, "station_number": "All"}).encode("utf-8")


def stations(data):
	"""The records of the answer. ValueError with words of our own: the answer is never repeated."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the answer is not JSON") from None
	said = doc.get("responseMessage") if isinstance(doc, dict) else None
	said = said if isinstance(said, dict) else {}
	if said.get("description") in REFUSED:
		raise ValueError(f"the key is not accepted (is {KEY} still the one of the manual?)")
	found = doc.get("stationDetail") if said.get("status") == "Success" else None
	found = list(found.values()) if isinstance(found, dict) else found
	if not isinstance(found, list) or not found or not all(isinstance(s, dict) for s in found):
		raise ValueError("no stations in the answer (has the interface changed?)")
	return found


def parse(data, stats):
	"""data: the answer (bytes or text). -> [Line]."""
	areas = {}  # number of the area -> [(number after the dot, record)]
	for s in stations(data):
		m = NUMBER.fullmatch(str(s.get("station_number")).strip())
		if not m:
			stats[NOT_UNDERSTOOD] += 1
			continue
		areas.setdefault(int(m.group(1)), []).append((int(m.group(2)), s))
	out = []
	for area, found in sorted(areas.items()):
		main = next((s for part, s in found if part == 0), {})
		name = " ".join(str(main.get("station_name_eng") or "").split()) or f"Station {area}"
		for _, s in sorted(found, key=lambda x: x[0]):
			for field in CHANNELS:
				text = str(s.get(field)).strip()
				if text in NO_CHANNEL:
					continue
				if not text.isascii() or not text.isdigit() or int(text) > LAST_UHF:
					stats[NOT_UNDERSTOOD] += 1
					continue
				values = terrestrial_values(channel=int(text), system=SYSTEM_DVB_T2, country=COUNTRY)
				if values:
					out.append(make_line(TERRESTRIAL, COUNTRY, name, values))
				else:
					left_out(stats, "channels left out: outside the band of television", "implausible", make_line(TERRESTRIAL, COUNTRY, name,
						{"centre_frequency": (306 + 8 * int(text)) * 1000000, "system": SYSTEM_DVB_T2}), "outside the band of television")
	if not out:
		raise ValueError("no channels in the answer (has the interface changed?)")
	return out


FEED = FeedSource("th-nbtc", COUNTRY, TERRESTRIAL, "NBTC, open data: technical database of the digital television stations (JSON)", PAGE, URL, "json", 5 * MB,
	parse, "Open Data Common, no restriction on access", "Source: NBTC, Thailand (datacatalog.nbtc.go.th)", key=KEY, request=request)
