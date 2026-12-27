"""Estonia, cable: Elisa, the help page of its cable service "Klassik" (HTML): the multiplexes ("MUX1 – 266 MHz – kanalid 1 - 9") and
the values of all of them ("QAM 256", "6,875 Msym/s", first and last frequency).

One network ("Elisa", EE-elisa: the network cables.xml has), one line per multiplex: a full list. Elisa has this service among its older
television services. The programme numbers are not read.
"""
import html
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "EE"
PAGE = "https://www.elisa.ee/et/abi/abikeskus/televisioon/vanemad-tv-teenused/klassik/klassik-kaabliga-teenuse-lisainfo"
TAG = re.compile(r"<[^<>]{0,5000}>")
MUX = re.compile(r"\bMUX(\d{1,2})\s{0,5}[–-]\s{0,5}(\d{3})\s{0,5}MHz")
MODULATION = re.compile(r"modulatsiooniviisi\s{1,5}QAM\s{0,5}(\d{2,3})\b")
SYMBOL_RATE = re.compile(r"Sümbolite kiirus on\s{1,5}(\d),(\d{3})\s{0,5}Msym/s")
ENDS = re.compile(r"(?:Algsagedus|Lõppsagedus) on\s{1,5}(\d{3})000\b")


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]."""
	text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	text = html.unescape(TAG.sub(" ", text))
	rates, qams = {int(a + b) for a, b in SYMBOL_RATE.findall(text)}, {int(q) for q in MODULATION.findall(text)}
	if len(rates) != 1 or len(qams) != 1 or not qams <= set(QAM):
		raise ValueError("no single symbol rate and modulation on the page (has it changed?)")
	rate, qam = rates.pop(), qams.pop()
	found = {}
	for number, mhz in MUX.findall(text):
		if found.setdefault(int(number), int(mhz)) != int(mhz):
			raise ValueError(f"MUX{number} has two frequencies")
	freqs = sorted(set(found.values()))
	if not freqs or {freqs[0], freqs[-1]} != {int(e) for e in ENDS.findall(text)}:
		raise ValueError("the multiplexes do not go from the first to the last frequency of the page (has it changed?)")
	return [make_line(CABLE, COUNTRY, "Elisa", cable_values(f * 1000, rate, qam)) for f in freqs]


FEED = FeedSource("ee-elisa", COUNTRY, CABLE, "Elisa, Klassik kaabliga teenuse lisainfo (HTML)", PAGE, PAGE, "html", 4 * MB, parse,
	"no licence stated (© Elisa Eesti AS); only facts are taken", "Source: Elisa Eesti", basis="operator")
