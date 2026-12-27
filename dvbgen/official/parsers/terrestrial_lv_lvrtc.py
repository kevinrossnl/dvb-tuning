"""Latvia, terrestrial: LVRTC (Latvijas Valsts radio un televīzijas centrs, the state network operator), "Program
broadcasting areas": the HTML table "Digital TV broadcasting stations and frequency channels" (21 stations, the
channel of Network 1 to Network 6 per station; an empty cell: the network is not at that station). robots.txt allows
the page (it only disallows /wp-content/uploads/).

Only facts are taken: the station and the channels (UHF, 8 MHz). The table does not say DVB-T or DVB-T2: the system
stays auto. One network per station ("LV-<station>"), the suffix "RTS" (radio and television station) left out of the
name ("Rīga RTS" -> "Rīga"), as the regions of the open lists are named. No county: no area. No licence stated
(© LVRTC); only facts.
"""
import re

from ..common import MB, TERRESTRIAL, FeedSource, html_tables, terrestrial_values
from ..network_feed import make_line

COUNTRY = "LV"
URL = "https://www.lvrtc.lv/en/services/tv-broadcasting/free-broadcasting/program-broadcasting-areas/"
HEAD = "broadcasting station"


def station_name(text):
	"""'Rīga RTS' -> 'Rīga', 'Viļaka (Aizpurve)' -> 'Viļaka Aizpurve'."""
	text = re.sub(r"\bRTS\b", "", str(text or ""))
	return re.sub(r"\s+", " ", re.sub(r"[()]", " ", text)).strip()


def parse(data, stats):
	"""data: the page (bytes). -> [Line]."""
	table = next((t for t in html_tables(data) if t["rows"] and t["rows"][0]
		and t["rows"][0][0][0].strip().lower() == HEAD), None)
	if table is None:
		raise ValueError("no table of broadcasting stations on the page (has it changed?)")
	head = [c for c, _ in table["rows"][0]]
	if not any(h.lower().startswith("network") for h in head[1:]):
		raise ValueError("no network columns in the table (has it changed?)")
	out = []
	for row in table["rows"][1:]:
		cells = [c for c, _ in row]
		name = station_name(cells[0]) if cells else ""
		if not name:
			continue
		for cell in cells[1:len(head)]:
			if not cell.strip():
				continue
			channel = int(cell) if cell.strip().isdigit() else None
			values = terrestrial_values(channel=channel) if channel and 21 <= channel <= 69 else None
			if values is None:
				stats["cells left out: no UHF channel"] += 1
				continue
			out.append(make_line(TERRESTRIAL, COUNTRY, name, values))
	if not out:
		raise ValueError("no channels in the table (has the page changed?)")
	return out


FEED = FeedSource("lv-lvrtc", COUNTRY, TERRESTRIAL, "LVRTC, digital TV broadcasting stations and frequency channels "
	"(HTML)", URL, URL, "html", 2 * MB, parse, "no licence stated (© VAS Latvijas Valsts radio un televīzijas centrs); "
	"only facts are taken", "Source: LVRTC (Latvijas Valsts radio un televīzijas centrs)", basis="operator")
