"""Austria, cable: Magenta Telekom (the former UPC cable networks), "TV CI+ Modul Quickguide" (PDF).

The quick guide lists per region the network ID and the start frequency of a cable scan ("Basisfrequenz") and, for all
regions, the symbol rate and QAM. One network per region ("AT-magenta<region>", name "Magenta <region>"), one line: the
start frequency with that symbol rate and modulation, and the network ID of that region (enigma2 finds the other
transponders through the network information table). The guide is dated ("Stand April 2019"); the parser gives
that date to the feed.
"""
import re

from ..common import left_out, CABLE, MB, QAM, FeedSource, cable_values
from ..dated import set_day
from ..network_feed import make_line

COUNTRY = "AT"
LABEL = r"([A-ZÄÖÜ](?:[^\s:]|\s(?=\S)){2,60})"  # words with single spaces between them
FREQ = re.compile(r"^\s*" + LABEL + r"\s*:\s*(\d{3})\s+(\d{6})\s*$")
NID = re.compile(r"(?:^|(?<=\s\s))" + LABEL + r"\s*:\s*(\d{5})\s*$")
RATE = re.compile(r"Symbolrate:\s*(\d{4})\s*,\s*QAM-Modulation:\s*(\d{2,3})")
STAND = re.compile(r"Stand\s+([A-Za-zäöü]+\s+\d{4})")


def region(label):
	"""A label of the guide without "Region" and the "and surroundings" words, for matching the two tables:
	"Wien und Region Wien Umgebung" and "Wien + Region Wien Umgebung" -> "Wien"."""
	text = re.sub(r"^Region\s+", "", label.strip())
	text = re.sub(r"\s*(?:\+|und)\s+(?:Region\s+)?(?:Wien\s+)?Umgebung\b", "", text)  # NOSONAR - polynomial at worst; page text of a size limit, in CI only
	text = re.sub(r"\s*(?:\+|und)\s+Umgebung\b", "", text)  # NOSONAR - polynomial at worst; page text of a size limit, in CI only
	return re.sub(r"\s+", " ", text).strip(" ,")


def stand(text):
	m = STAND.search(text)
	return m.group(1) if m else None


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	rate = RATE.search(text)
	if not rate:
		raise ValueError("no symbol rate and QAM in the text (has the guide changed?)")
	symbol_rate, qam = int(rate.group(1)), int(rate.group(2))
	if qam not in QAM:
		raise ValueError(f"QAM {qam} is not a cable modulation")
	nids, freqs = {}, []
	for raw in text.splitlines():
		line = raw.replace("\t", " ")
		m = FREQ.match(line)
		if m:
			mhz, khz = int(m.group(2)), int(m.group(3))
			if khz != mhz * 1000:
				left_out(stats, "regions left out: MHz and kHz do not agree", "implausible", make_line(CABLE, COUNTRY,
					f"Magenta {region(m.group(1))}", cable_values(khz, symbol_rate, qam)), "MHz and kHz do not agree", mhz=mhz)
				continue
			freqs.append((region(m.group(1)), khz))
			continue
		m = NID.search(line)
		if m:
			nids[region(m.group(1))] = int(m.group(2))
	if not freqs:
		raise ValueError("no start frequencies in the text (has the guide changed?)")
	set_day(stats, stand(text))
	out = []
	for name, khz in freqs:
		if not 40000 <= khz <= 1100000:
			stats["regions left out: frequency outside the cable band"] += 1
			continue
		nid = nids.get(name)
		if nid is None or nid > 0xFFFF:
			stats["regions without a network ID"] += 1
			nid = None
		out.append(make_line(CABLE, COUNTRY, f"Magenta {name}", cable_values(khz, symbol_rate, qam), nid=nid))
	return out


URL = "https://www.magenta.at/content/dam/magenta_at/pdfs/consumer/faq/Kurzanleitung_Magenta_CI-Modul.pdf"
FEED = FeedSource("at-magenta", COUNTRY, CABLE, "Magenta Telekom, TV CI+ Modul Quickguide (PDF)", URL, URL, "pdf",
	10 * MB, parse, "no licence stated (© T-Mobile Austria GmbH); only facts are taken",
	"Source: Magenta Telekom (T-Mobile Austria GmbH)", start_values=True)
