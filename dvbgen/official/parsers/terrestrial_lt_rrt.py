"""Lithuania, terrestrial: RRT (Ryšių reguliavimo tarnyba, the regulator), page "Radijas ir televizija": the HTML tables
of the digital terrestrial television networks (the public broadcaster's LRT network, the commercial networks LRTC1 and
LRTC2, the south-eastern regional network, and the local and regional stations), with per row the channel ("21
(474,0)": channel and MHz) and the transmitter sites that use it (a list of towns, one single frequency group).

Only the page is read: robots.txt of rrt.lt disallows /upload/, where the licences and coverage maps of the page are, so
none of those is fetched. One network per site ("LT-<town>"): each site of a row gets the channel of that row, so a
town has the channels of every network it is in. Not read: the programmes. System auto (the tables do not say; the
networks are DVB-T), bandwidth from the band (UHF: 8 MHz).
"""
import re

from ..common import any_values, left_out, MB, TERRESTRIAL, FeedSource, html_tables, terrestrial_values, uhf_frequency
from ..network_feed import make_line

COUNTRY = "LT"
PAGE = "https://rrt.lt/veiklos-sritys/elektroniniai-rysiai/radijo-spektras/radijas-ir-televizija"
CHANNEL = re.compile(r"^\s*(\d{2})\s*\(\s*(\d{3})(?:[,.]\d)?\s*\)")
HEADER = "Televizijos kanalas"


def sites(text):
	"""'Papliauškų k. (Elektrėnų sav.), Trakai' -> ['Papliauškų k.', 'Trakai']."""
	text = re.sub(r"\([^)]*\)", "", str(text or ""))
	return [re.sub(r"\s+", " ", s).strip() for s in text.split(",") if s.strip()]


def parse(data, stats):
	"""data: the page (bytes). -> [Line]."""
	out = []
	tables = 0
	for table in html_tables(data):
		rows = [[text for text, _ in row] for row in table["rows"]]
		if not rows or not rows[0] or not rows[0][0].startswith(HEADER):
			continue
		tables += 1
		for row in rows[1:]:
			m = CHANNEL.match(row[0]) if row else None
			if not m or len(row) < 2:
				continue  # a heading row ("LRTC1 tinklas")
			channel = int(m.group(1))
			values = terrestrial_values(channel=channel)
			if values is None or uhf_frequency(channel) != int(m.group(2)) * 1000:
				reason = "rows left out: no European channel, or the MHz do not fit the channel"
				names = sites(row[1]) or [None]
				for site in names:
					left_out(stats, reason, "implausible", make_line(TERRESTRIAL, COUNTRY, site, any_values(int(m.group(2)) * 1000, COUNTRY))
						if site else None, "the frequency is not the one of the channel", channel=channel)
				stats[reason] -= len(names) - 1  # one row
				continue
			for site in sites(row[1]):
				out.append(make_line(TERRESTRIAL, COUNTRY, site, values))
	if not tables or not out:
		raise ValueError("no tables of television channels on the page (has it changed?)")
	return out


FEED = FeedSource("lt-rrt", COUNTRY, TERRESTRIAL, "RRT, digital terrestrial television networks (HTML tables)", PAGE, PAGE,
	"html", 4 * MB, parse, "no licence stated (© Ryšių reguliavimo tarnyba); only facts are taken",
	"Source: RRT (Ryšių reguliavimo tarnyba)")
