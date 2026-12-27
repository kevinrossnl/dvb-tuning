"""Ireland, terrestrial: 2RN (RTÉ Transmission Network, the operator of the Saorview network), "Digital Television
Transmission Network" (PDF "From September 2019", Rev. 1.2), linked as the Saorview frequencies document on
https://2rn.ie/saorview-digital-tv/. robots.txt allows everything with Crawl-Delay 20 (the fetch keeps it).

Two tables, "Main Stations" and "Relay Stations": per site its county, the channel of MUX 1 and of MUX 2, the aerial
polarity and the maximum ERP. Only facts are taken: the site, its county and the two channels (UHF, 8 MHz; the system
is not stated: auto). The edition is after the 700 MHz clearance (every channel 21-48); checked on 2026-12-21 against
the open lists: the channels of all main stations and the relays looked at are the same.

One network per site, named as the open lists name them: a main station by its site ("Three Rock", "Kippure"), a relay
by its county and site ("Cork Bantry"); Dungarvan, a relay of this list (10 kW), is a main station in the open lists and
named by its site as they do (MAIN_SITES). The county is the area of the line. No licence stated (© 2RN); only facts.

Complete: both multiplexes at each of its 66 sites; on 2026-12-21 every line of the open
lists in the 64 regions it shares with them was in it. Guard baseline in guard-baseline.json.
"""
import re

from ..common import MB, NOT_UNDERSTOOD, TERRESTRIAL, FeedSource, terrestrial_values
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "IE"
PAGE = "https://2rn.ie/saorview-digital-tv/"
URL = "https://2rn.ie/wp-content/uploads/2022/07/2RN-DTT-Television-Transmission-Network-Sept-2019-Rev.1.2.pdf"
ROW = re.compile(r"^\s*(\S.*?\S)\s{2,}([A-Z][A-Za-z]+)\s+(\d{2})\s+(\d{2})\s+(?:H|V|V\s*&\s*H|H\s*&\s*V)\s+\d+(?:\.\d+)?\s*$")
MAIN_SITES = {"Dungarvan"}  # relays of the list that the open lists name as a main station, by their site
STAND = re.compile(r"From\s+([A-Z][a-z]+\s+\d{4})")


def stand(text):
	m = STAND.search(text)
	return m.group(1) if m else None


def like_a_row(raw):
	"""A name, and then two channels or a channel and a polarity: a station, also when ROW can not read it."""
	channels = len(re.findall(r"(?<!\S)\d{2}(?!\S)", raw))
	return bool(re.match(r"\s*[^\W\d]", raw)) and (channels > 1 or channels == 1 and bool(re.search(r"\b[HV]\b", raw)))


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	if "Main Stations" not in text or "Relay Stations" not in text:
		raise ValueError("no tables of main and relay stations (has the document changed?)")
	out, section = [], None
	for raw in text.splitlines():
		if "Main Stations" in raw:
			section = "main"
			continue
		if "Relay Stations" in raw:
			section = "relay"
			continue
		m = ROW.match(raw)
		if not m or section is None:
			if section and like_a_row(raw):
				stats[NOT_UNDERSTOOD] += 1
			continue
		site = m.group(1).title() if m.group(1).isupper() else m.group(1)
		site = re.sub(r"\s+", " ", site)
		county = m.group(2)
		name = site if section == "main" or site in MAIN_SITES else f"{county} {site}"
		for channel in (int(m.group(3)), int(m.group(4))):
			values = terrestrial_values(channel=channel) if 21 <= channel <= 69 else None
			if values is None:
				stats["channels left out: not a UHF channel"] += 1
				continue
			out.append(make_line(TERRESTRIAL, COUNTRY, name, values, area=county))
	if not out:
		raise ValueError("no stations in the text (has the document changed?)")
	set_day(stats, stand(text))
	return out


FEED = FeedSource("ie-2rn", COUNTRY, TERRESTRIAL, "2RN, Digital Television Transmission Network (PDF, from September 2019)",
	PAGE, URL, "pdf", 10 * MB, parse, "no licence stated (© 2RN, RTÉ Transmission Network DAC); only facts are taken",
	"Source: 2RN",
	# complete: both multiplexes at every site; docs/sources/cables-terrestrial-official.md
	complete=True, basis="operator")
