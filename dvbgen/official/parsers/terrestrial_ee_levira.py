"""Estonia, terrestrial: Levira (AS Levira, the network operator of the Digilevi multiplexes), "Digilevi saatejaamad"
(PDF, saatejaamad.pdf, linked from digilevi.ee as the technical information on the transmitters; edition "1.juuli 2025").

Per transmitter site (numbered, "Tallinn,Teletorn", "Haapsalu, Uuemõisa") one row per multiplex: channel ("E28"),
centre frequency (MHz), multiplex (MUX1, 2, 3, 4, 6, 7), antenna height, ERP, direction, polarisation and a remark.
Only facts are taken: the site, the frequency and the system. The remark "DVB-T2" (MUX7) gives the system DVB-T2; the
other multiplexes are not marked in the document, so their system stays auto. A row with the remark "edastus ajutiselt
peatatud" (transmission stopped for the time being) is left out and counted. The channel must be the channel of the
frequency (UHF, 8 MHz), else the row is left out.

One network per site ("EE-<site>", the parts of the name joined: "Tallinn Teletorn"), as the regions of the open lists
are named. The document names no county, so the lines have no area. No licence stated (© AS Levira); only facts.
"""
import re

from ..common import any_values, left_out, MB, NOT_UNDERSTOOD, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, terrestrial_values, uhf_frequency
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "EE"
URL = "https://levira.com/hubfs/Transmitter%20documents/saatejaamad.pdf"
PAGE = "https://digilevi.ee/saatejaamad/"
SITE = re.compile(r"\s*\d{1,3}\s+(?=\S)")
LATITUDE = re.compile(r"\s\s\d{1,2}\s*[˚°º]")
ROW = re.compile(r"\bE\s?(\d{2})\s+(\d{3}(?:[,.]\d+)?)\s+MUX\s?(\d{1,2})\b(.*)$")
LIKE_A_ROW = re.compile(r"(?:\bE\s?\d{1,2}|(?<!\S)\d{3}(?:[,.]\d{1,3})?)\s.*\bMUX\s?\d", re.I)  # a channel or a frequency, then a multiplex
STOPPED = re.compile(r"ajutiselt\s+peatatud", re.I)
STAND = re.compile(r"saatejaamad\s*/\s*(\d{1,2}\.\s*\w+\s+\d{4})", re.I)


def site_name(text):
	"""'Tallinn,Teletorn' -> 'Tallinn Teletorn', 'Haapsalu, Uuemõisa' -> 'Haapsalu Uuemõisa'."""
	return re.sub(r"\s+", " ", re.sub(r"[,/]", " ", str(text or ""))).strip()


def site_of(line):
	"""The site of the first row of its table: number, name, two blanks or more, latitude. None for any other line."""
	number = SITE.match(line)
	latitude = number and LATITUDE.search(line, number.end())
	return site_name(line[number.end():latitude.start()]) if latitude else None


def stand(text):
	m = STAND.search(text)
	return m.group(1) if m else None


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	out, site = [], None
	for raw in text.splitlines():
		site = site_of(raw) or site
		row = ROW.search(raw)
		if not row:
			if LIKE_A_ROW.search(raw):
				stats[NOT_UNDERSTOOD] += 1
			continue
		if site is None:
			stats["rows left out: no site before the row"] += 1
			continue
		channel, mhz, remark = int(row.group(1)), row.group(2).replace(",", "."), row.group(4)
		if STOPPED.search(remark):
			left_out(stats, "rows left out: transmission stopped for the time being", "inactive",
				make_line(TERRESTRIAL, COUNTRY, site, any_values(round(float(mhz) * 1000), COUNTRY)), "stopped for the time being")
			continue
		khz = round(float(mhz) * 1000)
		if uhf_frequency(channel) != khz:
			left_out(stats, "rows left out: channel and frequency do not agree", "implausible",
				make_line(TERRESTRIAL, COUNTRY, site, any_values(khz, COUNTRY)), "the frequency is not the one of the channel", channel=channel)
			continue
		system = SYSTEM_DVB_T2 if re.search(r"DVB-?T2", remark) else None
		out.append(make_line(TERRESTRIAL, COUNTRY, site, terrestrial_values(khz=khz, system=system)))
	if not out:
		raise ValueError("no transmitter rows in the text (has the document changed?)")
	set_day(stats, stand(text))
	return out


FEED = FeedSource("ee-levira", COUNTRY, TERRESTRIAL, "Levira, Digilevi saatejaamad (PDF)", PAGE, URL, "pdf", 10 * MB,
	parse, "no licence stated (© AS Levira); only facts are taken", "Source: Levira (AS Levira)", basis="operator")
