"""Czech Republic, terrestrial: ČTÚ (Český telekomunikační úřad, the regulator), register of TV transmitter licences,
CSV export. Both a feed and the check of terrestrial.xml read it.

GitHub Actions gets HTTP 403 for ctu.gov.cz/robots.txt and a browser check (zCAPTCHA) for the pages (2026-12-17), which
is never worked around: the maintainers deliver the feed terrestrial/cz-ctu.json in inputs/feeds/ (FEED.maintainers),
made from the CSV export (robots.txt allows it) with the parser below. The check of terrestrial.xml reads that feed (read_feed).

Columns used: Jméno (site), Kanál (channel), N_ID, TS_ID (hexadecimal, "0x3140"). Feed: one network per site
("CZ-<site>"), one line per channel of that site, with the transport stream and network ID of the register. The
column Typ says "DVB-T" for every line, also for the networks that broadcast DVB-T2 since the 2020-2021 switchover, so
it is not used: the system stays auto (DVB-T/T2). Bandwidth from the band (UHF: 8 MHz).
"""
import csv
import io

from ..common import MB, TERRESTRIAL, FeedSource, Source, add, empty, feed_sites, terrestrial_values, whole
from ..network_feed import make_line

COUNTRY = "CZ"
PAGE = "https://ctu.gov.cz/vyhledavaci-databaze/prehled-televiznich-vysilacu?op=Hledat"
URL = "https://ctu.gov.cz/vyhledavaci-databaze/prehled-televiznich-vysilacu/export/csv?op=Hledat"
TERMS = "© ČTÚ; ČTÚ open data terms: share, use and cite, also commercially, with the source named"
ATTRIBUTION = "Source: ČTÚ (Český telekomunikační úřad)"


def _hex(text):
	try:
		v = int(str(text).strip(), 16)
	except (TypeError, ValueError):
		return None
	return v if 0 <= v <= 0xFFFF else None


def parse(data, stats):
	"""data: the CSV (bytes). -> [Line]."""
	text = data.decode("utf-8-sig")
	reader = csv.DictReader(io.StringIO(text))
	needed = {"Jméno", "Kanál", "N_ID", "TS_ID"}
	if not reader.fieldnames or not needed <= set(reader.fieldnames):
		raise ValueError(f"CSV without the columns {', '.join(sorted(needed))}")
	out = []
	for row in reader:
		site = (row.get("Jméno") or "").strip()
		try:
			channel = int((row.get("Kanál") or "").strip())
		except ValueError:
			channel = None
		values = terrestrial_values(channel=channel)
		if not site or values is None:
			stats["rows left out: no site or no European channel"] += 1
			continue
		out.append(make_line(TERRESTRIAL, COUNTRY, site.title(), values, tsid=_hex(row.get("TS_ID")), nid=_hex(row.get("N_ID"))))
	return out


def read_feed(path):
	"""The check of terrestrial.xml from the feed of the maintainers (terrestrial/cz-ctu.json): the name of every
	network (the site, as Jméno) and the channel of every line."""
	return feed_sites(path)


def read(path):
	"""The check of terrestrial.xml: Jméno (site), Kanál (channel) of the CSV; a feed (.json) is read with read_feed."""
	if str(path).endswith(".json"):
		return read_feed(path)
	data = empty()
	with open(path, encoding="utf-8-sig", newline="") as f:
		for row in csv.DictReader(f):
			add(data, (row.get("Jméno") or "").strip(), whole(row.get("Kanál")))
	return data


# Not complete (2026-12-18): 187 of its 281 sites have a single channel (the feed of 2026-12-17), and at large
# sites (Sušice - Svatobor: 642 MHz only, oe-alliance 514, 554 and 578 MHz) the other multiplexes are missing; until
# that is understood it must not make lines unconfirmed (FeedSource.complete stays False).
FEED = FeedSource("cz-ctu", COUNTRY, TERRESTRIAL, "ČTÚ, register of TV transmitter licences (CSV export)", PAGE, URL,
	"csv", 5 * MB, parse, TERMS, ATTRIBUTION, maintainers=True)
CHECK = Source(COUNTRY, "ČTÚ", PAGE, "ctu.json", "© ČTÚ; ČTÚ open data terms (share, use, cite, also commercially)",
	ATTRIBUTION, read=read, feed=FEED.feed)
