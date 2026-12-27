"""United States, ATSC: the FCC's licensed television stations, as one list of channels per state (dvbgen/official/usstates.py).

FEED, fetched by the workflow: the API of the FCC's public inspection files (https://publicfiles.fcc.gov/developer; free,
no key). The host has no robots.txt. One request for the list of all stations (facility/getall) and one per
state (facility/search/<postal code>), 57 in all. The first list has a frequency per station, but for more than a quarter
of them it is the one of before the change of the band, or none; only the search gives the channel in use (rfChannel). The
first list is the check: every active station in it must be in the answer for its state, or the round is not whole and the
feed of before stays. A state may have no station (usstates.MAY_BE_EMPTY: American Samoa, the Northern Mariana Islands): it then
has no list, and an answer that says so, or no page for it, does not end the round.

- In it: full-power stations and Class A stations. Not in it: low power stations and translators (they keep no public file),
  except the 14 low power stations with analogue radio on channel 6, which must send ATSC 3.0.
- It does not say which stations send ATSC 3.0 (only); the feed of the TV Query does (usstates.atsc3_only).
- The answers also have the names, addresses and telephone numbers of contact persons. reduce() keeps none of that: only
  what KEPT names is written to disk.

FEED_QUERY, delivered by the maintainers: the TV Query of the FCC (every station, also low power and translators, with a mark
for ATSC 3.0). Its host refuses automated requests, so the maintainers deliver the feed. The format of
the feed: docs/how-it-works/atsc.md, "The lists per state".
"""
import json
import re

from ...model import ATSC
from .. import usstates
from ..common import MB, FeedSource, left_out

COUNTRY = "US"
PAGE = "https://publicfiles.fcc.gov/developer"
API = "https://publicfiles.fcc.gov/api/service"
TOTAL = "stations.json"
KEPT = ("id", "callSign", "communityState", "activeInd", "service", "status", "rfChannel")
SERVICES = {"Digital TV", "Digital Class A TV"}
LOW_POWER = "Low Power Digital TV"
ON_AIR = {"LICENSED", "LICENSED AND REDUCED POWER"}
OFF_AIR = {"LICENSED AND SILENT", "CP OFF AIR"}


def reduce(data):
	"""The answer of the API with only the stations and of them only KEPT (JSON bytes); ValueError for another answer."""
	doc = json.loads(data)
	if not isinstance(doc, dict) or doc.get("status") != "OK" or not isinstance(doc.get("results"), dict):
		raise ValueError("not an answer of the API with status OK")
	results = doc["results"]
	if "facilityList" in results:
		found = results["facilityList"] or None  # the list of all stations is never empty
	elif isinstance(results.get("globalSearchResults"), dict):
		found = results["globalSearchResults"].get("tvFacilityList") or []  # a state without a station: parse() knows whether that is right
	else:
		found = None
	if not isinstance(found, list) or not all(isinstance(x, dict) and x.get("id") for x in found):
		raise ValueError("no television stations in the answer")
	return json.dumps({"stations": [{k: str(x[k]) for k in KEPT if x.get(k) is not None} for x in found]}, indent=1).encode()


def _stations(path):
	with open(path, encoding="utf-8") as f:
		return {x["id"]: x for x in json.load(f)["stations"]}


def parse(files, stats):
	"""files: {file name: path}, TOTAL and state-<postal code>.json as reduce() leaves them. -> [Line], one per station;
	ValueError when the round is not whole."""
	if TOTAL not in files:
		raise ValueError("the list of all stations is missing")
	active = {i: x for i, x in _stations(files[TOTAL]).items() if x.get("activeInd") == "Y"}
	states, found = {x.get("communityState") for x in active.values()}, {}
	for state in sorted(states & set(usstates.STATES)):
		name = f"state-{state}.json"
		if name not in files:
			raise ValueError(f"the answer for {state} is missing")
		here = _stations(files[name])
		missing = sorted(i for i, x in active.items() if x["communityState"] == state and i not in here)
		if missing:
			raise ValueError(f"{state}: {len(missing)} stations of the list of all stations are not in its answer")
		found.update((i, x) for i, x in here.items() if i in active and x.get("communityState") == state)
	usable, out = set(usstates.channels()), []
	for x in active.values():
		if x.get("communityState") not in usstates.STATES:
			stats["stations left out: a state without a list"] += 1
	for i, x in sorted(found.items()):
		channel = x.get("rfChannel", "")
		if not re.fullmatch(r"\d{1,2}", channel) or int(channel) not in usable:
			stats["stations left out: no television channel (radio, or no channel given)"] += 1
			continue
		line = usstates.line(x["communityState"], int(channel))
		if x.get("service") == LOW_POWER:
			left_out(stats, "stations left out: low power on channel 6, ATSC 3.0", "unsupported", line,
				"low power station with analogue radio, must send ATSC 3.0", station=x.get("callSign"))
		elif x.get("status") in OFF_AIR:
			left_out(stats, "stations left out: silent", "inactive", line, "the licence is there, the station is silent",
				station=x.get("callSign"))
		elif x.get("service") not in SERVICES or x.get("status") not in ON_AIR:
			left_out(stats, "stations left out: an unknown service or status", "unlisted", line, "a service or status this parser does not know",
				station=x.get("callSign"))
		else:
			out.append(line)
	if not out:
		raise ValueError("no stations")
	return out


FEED = FeedSource("us-fcc", COUNTRY, ATSC, "FCC, public inspection files: licensed full-power and Class A television stations (JSON API)",
	PAGE, PAGE, "json", 20 * MB, parse,
	"free for everyone under the API terms of service of the FCC (fcc.gov/general/api-terms-service); the source must be named",
	"Source: Federal Communications Commission, Public Inspection Files (publicfiles.fcc.gov)", multi=True,
	files=((TOTAL, f"{API}/tv/facility/getall"), *((f"state-{s}.json", f"{API}/facility/search/{s}") for s in sorted(usstates.STATES))),
	max_files=1 + len(usstates.STATES), may_miss=tuple(f"state-{s}.json" for s in usstates.MAY_BE_EMPTY), reduce=reduce)
QUERY_PAGE = "https://www.fcc.gov/media/television/tv-query"
FEED_QUERY = FeedSource("us-fcctvq", COUNTRY, ATSC, "FCC, TV Query: every licensed television station, also low power and translators",
	QUERY_PAGE, QUERY_PAGE, "txt", 20 * MB, None, "station data of a US federal agency; no licence stated on the page",
	"Source: Federal Communications Commission, TV Query (fcc.gov)", maintainers=True)
