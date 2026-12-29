"""The start frequency of cable networks whose provider publishes only that, kept by hand in curated/cables/start-values.json, one entry
per network (the modules that import this one). Nearly every feed has one; a provider with several networks has an entry for each (nl-delta):

	{"feed": "dk-glenten", "country": "DK", "name": "Glenten", "frequency": 434000, "symbol_rate": 6875, "qam": 256,
	 "network_id": 1, "url": "https://...", "dated": "YYYY-MM-DD" | null, "note": "...", "checked": "YYYY-MM-DD"}

One network with one line, for a network scan: the receiver finds the other frequencies through the network information table. The name
of the list says so ("Glenten (start frequency)", dvbgen/networks.py start_name()), so nobody takes it for a full list, and the feed is no
complete list. "network_id" only when the provider gives one. "places": the places of
the network as the page names them, when the name does not have them all; nothing reads them. An entry without a symbol rate is refused: it is never guessed.

Nothing is fetched: a maintainer compares the entry with the page, sets "checked" and writes the feed again
(docs/sources/cables-notes.md).
"""
import json

from ..common import CABLE, QAM, cable_values
from ..network_feed import make_line

FORMAT = 1
FILE = "curated/cables/start-values.json"
NUMBERS = {"frequency": (110000, 1100000), "symbol_rate": (1000, 7200)}


def entries(data, feed):
	"""The entries of a feed in the text or bytes of the file; ValueError when it is not that file or a value is missing or wrong."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the start values are not JSON") from None
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("networks"), list):
		raise ValueError(f"not the file of start values (format {FORMAT})")
	found = [e for e in doc["networks"] if e.get("feed") == feed]
	if not found or len({e.get("name") for e in found}) != len(found):
		raise ValueError(f"{feed}: no entry, or a name twice")
	for e in found:
		_check(e, f"{feed}: {e.get('name')}")
	return found


def _check(e, what):
	for key, (low, high) in NUMBERS.items():
		if type(e.get(key)) is not int or not low <= e[key] <= high:
			raise ValueError(f"{what}: {key} {e.get(key)!r} is not possible")
	if e.get("qam") not in QAM:
		raise ValueError(f"{what}: QAM {e.get('qam')!r} is not a cable modulation")
	nid = e.get("network_id")
	if nid is not None and (type(nid) is not int or not 0 < nid <= 0xFFFF):
		raise ValueError(f"{what}: network ID {nid!r} is not possible")


def parse(data, stats, feed):
	"""data: the text or bytes of the file. -> [Line], one per entry."""
	from ...networks import start_name  # not at the top: dvbgen/networks.py reads this package
	return [make_line(CABLE, e["country"], start_name(e["name"]), cable_values(e["frequency"], e["symbol_rate"], e["qam"]),
		nid=e.get("network_id")) for e in entries(data, feed)]
