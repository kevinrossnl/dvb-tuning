"""Uzbekistan, terrestrial: Uzdigital TV, the network operator, "Список частот для сканирования телеканалов" (list of the
frequencies to scan): an HTML table of the transmitter places per region, with the channels of the social package and of two
commercial packages. robots.txt allows everything.

A cell is "42 ТВК (DVB-Т – 642 МГц)": TV channel, system, frequency; some have two. Only facts are taken. The page has no date.

- Channel and frequency that do not agree: not in the lists, as nothing says which of the two is right; the feed keeps the line as
  "implausible". A range (566-574 MHz) is the channel between its edges.
- System: only a cell that says "DVB-T" or "DVB-T2" in full has one. "Т", "Т 2" and nothing stay "DVB-T or T2".
- Two asterisks after a cell are not explained on the page: the channel is taken as the others.

One network per region of the table, with the channels of all its places, as the open lists have them; the names are the ones that
give the network keys of those lists, so the regions stay the same ones. A channel with another system at another place of the
region has none. A page with other columns, an unknown region or a cell that is not understood is refused, so the previous
feed stays.
"""
import re

from ..common import MB, SYSTEM_DVB_T, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, any_values, channel_of, html_tables, left_out, terrestrial_values
from ..network_feed import make_line

COUNTRY = "UZ"
URL = "https://uzdtv.uz/ru/instructions/spisok-chastot-dlya-skanirovanie-telekanalov"
HEAD = ["Социальный пакет", "1 Коммерческий пакет", "2 Коммерческий пакет"]
CITY = "Ташкент"  # the first rows, before the first region
REGIONS = {CITY: "Tashkent", "Ташкентская область": "Tashkent Region", "Андижанская область": "Andijan", "Ферганская область": "Fergana",
	"Навойинская область": "Navoi", "Бухарская область": "Bukhara", "Джизакская область": "Djizak", "Наманганская область": "Namangan",
	"Сырдарьинская область": "Syrdarya", "Кашкадарьинская область": "Kashkadarya", "Хорезмская область": "Khoresm",
	"Самаркандская область": "Samarkand", "Республика Каракалпакстан": "Karakalpakstan"}
# The letter T is Cyrillic or Latin; "ТВК" once stands for "МГц"; one closing bracket is missing.
CELL = re.compile(r"(\d{2})\s*[ТT]ВК\s*\(([^()\d]*(?:2\s*(?:[-–]\s*)?)?)(\d{3})(?:\s*[-–]\s*(\d{3}))?\s*(?:МГц|[ТT]ВК)\)?\s*(?:\*\*)?")


def system_of(label):
	"""DVB-T2 or DVB-T when the label says so in full, else None."""
	label = re.sub(r"\s", "", label.replace("Т", "T"))
	return SYSTEM_DVB_T2 if "DVB-T2" in label else SYSTEM_DVB_T if "DVB-T" in label else None


def cell(text):
	"""[(channel, MHz, system or None)] of a cell. ValueError for a cell with anything else in it."""
	if CELL.sub("", text).strip():
		raise ValueError(f"a cell that is not understood: {text[:80]!r} (has the page changed?)")
	return [(int(channel), (int(low) + int(high or low)) // 2, system_of(label)) for channel, label, low, high in CELL.findall(text)]


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]."""
	table = next((t for t in html_tables(data) if t["rows"] and [c for c, _ in t["rows"][0][1:]] == HEAD), None)
	if table is None:
		raise ValueError("no table with the three packages on the page (has it changed?)")
	found, region, place = {}, None, None
	for row in table["rows"][1:]:
		cells = [c for c, _ in row]
		if not any(cells):
			continue
		if not CELL.match(cells[0]):  # the first cell has a name; without one the row goes on with the place above
			place = cells.pop(0)
			if not any(cells) or place == CITY:
				if place not in REGIONS:
					raise ValueError(f"an unknown region: {place[:60]!r} (has the page changed?)")
				region = REGIONS[place]
		if region is None:
			raise ValueError("a place without a region (has the page changed?)")
		for channel, mhz, system in (c for text in cells for c in cell(text)):
			khz = mhz * 1000
			if channel_of(khz, COUNTRY) != channel:
				left_out(stats, "cells left out: the channel is not the one of the frequency", "implausible",
					make_line(TERRESTRIAL, COUNTRY, region, any_values(khz, COUNTRY, system)),
					"the channel number is not the one of the frequency", channel=channel, site=place)
				continue
			found.setdefault((region, khz), set()).add(system)
	if not found:
		raise ValueError("no channels in the table (has the page changed?)")
	return [make_line(TERRESTRIAL, COUNTRY, name, terrestrial_values(khz=khz, country=COUNTRY,
		system=next(iter(systems)) if len(systems) == 1 else None)) for (name, khz), systems in found.items()]


FEED = FeedSource("uz-uzdtv", COUNTRY, TERRESTRIAL, "Uzdigital TV, list of the frequencies to scan (HTML, no date)", URL, URL, "html", 2 * MB,
	parse, "© Uzdigital TV, all rights reserved; only facts are taken", "Source: Uzdigital TV (uzdtv.uz)", basis="operator")
