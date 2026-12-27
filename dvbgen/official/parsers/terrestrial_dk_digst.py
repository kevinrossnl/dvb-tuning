"""Denmark, terrestrial: Digitaliseringsstyrelsen (the frequency authority), the annexes of the two licences of the
terrestrial network: H101936 (the multiplex of DR, one channel per site) and H100169 (the four multiplexes of Boxer, now
Norlys). Two PDFs with a page per transmitter and channel: the site ("ENS referencenavn for sendepositionen"), the
service area, coordinates, antenna height, centre frequency (MHz), channel, power, polarization and antenna diagram.

Only facts are taken: the site and the frequency (UHF, 8 MHz). The channel must be the channel of the frequency, else the
page is left out and counted. The annexes do not say DVB-T or DVB-T2: the system stays auto. The annexes write names in
capitals with ae and oe ("KOEBENHAVN VEST"): one network per site with the Danish letters ("DK-kobenhavnvest",
"København Vest"). No county: no area. The annexes are of 27 May and 1 June 2020, the plan after the 700 MHz clearance;
a licence does not prove that a transmitter is on air. No licence of the data stated (© Digitaliseringsstyrelsen).
"""
import re

from .. import fetch
from ..common import MB, TERRESTRIAL, FeedSource, any_values, left_out, terrestrial_values, uhf_frequency
from ..network_feed import make_line

COUNTRY = "DK"
DR = "https://digst.dk/media/pn3norwv/bilag1_dr.pdf"
BOXER = "https://digst.dk/media/kvwd0ner/bilag1_boxer_20200616.pdf"
FILES = (("dr.pdf", DR), ("boxer.pdf", BOXER))
SITE = re.compile(r"sendepositionen {2,}(\S[^\n]*)")
FREQUENCY = re.compile(r"Centerfrekvens +(\d{3}(?:[.,]\d+)?) +MHz")
CHANNEL = re.compile(r"\n *Kanal +(\d{2})\b")


def site_name(text):
	"""'KOEBENHAVN VEST' -> 'København Vest' (no site of the annexes has an ae or oe that is not æ or ø)."""
	text = re.sub(r"\s+", " ", text).strip().lower().replace("ae", "æ").replace("oe", "ø")
	return " ".join(word[:1].upper() + word[1:] for word in text.split(" "))


def lines_of(text, stats):
	"""text: pdftotext -layout of one annex, a page per transmitter and channel. -> [Line]."""
	out = []
	for page in text.split("\f"):
		if not page.strip():
			continue
		site, frequency, channel = (p.search(page) for p in (SITE, FREQUENCY, CHANNEL))
		if not (site and frequency and channel):
			stats["pages left out: no site, frequency or channel"] += 1
			continue
		name, khz = site_name(site.group(1)), round(float(frequency.group(1).replace(",", ".")) * 1000)
		if uhf_frequency(int(channel.group(1))) != khz:
			left_out(stats, "pages left out: channel and frequency do not agree", "implausible",
				make_line(TERRESTRIAL, COUNTRY, name, any_values(khz, COUNTRY)), "the frequency is not the one of the channel",
				channel=int(channel.group(1)))
			continue
		out.append(make_line(TERRESTRIAL, COUNTRY, name, terrestrial_values(khz=khz)))
	return out


def parse(files, stats):
	"""files: {file name: path} of the two annexes. -> [Line]; ValueError when one is missing or has no transmitters."""
	out = []
	for name, _ in FILES:
		if name not in files:
			raise ValueError(f"{name} missing")
		with open(files[name], "rb") as f:
			lines = lines_of(fetch.pdf_text(f.read()), stats)
		if not lines:
			raise ValueError(f"{name}: no transmitter pages (has the document changed?)")
		out += lines
	return out


FEED = FeedSource("dk-digst", COUNTRY, TERRESTRIAL, "Digitaliseringsstyrelsen, annexes of the licences of the terrestrial "
	"TV network (PDF, 2020)", DR, DR, "pdf", 20 * MB, parse,
	"no licence stated (© Digitaliseringsstyrelsen); annexes of public licences; only facts are taken",
	"Source: Digitaliseringsstyrelsen (digst.dk)", multi=True, files=FILES)
