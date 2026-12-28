"""Germany, cable: Telekom Zuhause Kabel (cable television in the flats of housing companies), "Programmübersicht" per region (five PDFs with a fixed address, dated).

Two columns of programmes with MHz and channel ("266 D266", "338 S25", "474 K21"); the last number is the place in the list of the television ("Senderplatz") and no
frequency. One network per region, one line per frequency: a full list. The regions differ in the two channels with local programmes (370 and 386 MHz), so they are not one.
The editions have different dates, and a feed has one day only, so none is kept.

Only the list of West has the values for a tuner: "Folgende Einstellungen gelten für alle digitalen Kanäle: 256QAM sowie 6,9 MSymb./s". The other four get its symbol
rate, without the modulation, and only while they are the same signal: at least AGREE of the programmes that West has too are on the same frequencies.

Nothing is guessed: ValueError, and the feed of before stays, for a missing or other document, a channel that does not fit its MHz or has none beside it, values
that are not in the list of West once, a region that no longer agrees with it, or another number of frequencies than MIN to MAX.
"""
import re

from .. import fetch
from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "DE"
PAGE = "https://ebs01.telekom.de/resout/senderlisten/"
WEST = "West"
REGIONS = {"Nord": "Nord", "Ost": "Ost", "Mitte": "Mitte", WEST: WEST, "Sued": "Süd"}  # the name in the document number: the region
MIN, MAX = 35, 60
AGREE = 0.95
CODE = re.compile(r"^\s*PL-(\w+)-01; Stand: \d{2}\.\d{2}\.\d{4}\b", re.M)
VALUES = re.compile(r"gelten für alle digitalen Kanäle: (\d{2,3})QAM sowie (\d),(\d) MSymb\./s")
CHANNEL = re.compile(r"(?<!\S)[DSK]\d{2,3}(?!\S)")
CELL = re.compile(r"(?<!\S)(\d{3})\s+([DSK])(\d{2,3})(?!\S)")
PROGRAMME = re.compile(r"(\S(?:(?!\s{2}).)*)\s{2,}(\d{3})\s+[DSK]\d{2,3}(?!\S)")
FIRST = {"S": (21, 306), "K": (21, 474)}  # the channel and MHz the 8 MHz raster starts with; D is named after its MHz


def channel_mhz(letter, number):
	return number if letter == "D" else FIRST[letter][1] + 8 * (number - FIRST[letter][0])


def frequencies(text):
	"""The MHz of one list, sorted."""
	cells = [(int(mhz), letter, int(n)) for mhz, letter, n in CELL.findall(text)]
	if len(cells) != len(CHANNEL.findall(text)):
		raise ValueError("a channel without a frequency beside it (has the document changed?)")
	for mhz, letter, n in cells:
		if channel_mhz(letter, n) != mhz:
			raise ValueError(f"channel {letter}{n} is not on {mhz} MHz")
	found = sorted({mhz for mhz, _, _ in cells})
	if not MIN <= len(found) <= MAX or not 110 <= found[0] <= found[-1] <= 862:
		raise ValueError(f"{len(found)} frequencies instead of {MIN} to {MAX} (has the document changed?)")
	return found


def programmes(text):
	"""{programme: its MHz}."""
	out = {}
	for name, mhz in PROGRAMME.findall(text):
		out.setdefault(name, set()).add(mhz)
	return out


def same_signal(text, west):
	"""True when a list has at least AGREE of the programmes it shares with West on the same frequencies."""
	here, there = programmes(text), programmes(west)
	both = here.keys() & there.keys()
	return len(both) >= 100 and sum(here[n] == there[n] for n in both) >= AGREE * len(both)


def parse(files, stats):
	"""files: {file name: path} of the PDF files. -> [Line]."""
	texts = {}
	for file, path in sorted(files.items()):
		with open(path, "rb") as f:
			text = fetch.pdf_text(f.read())
		codes = set(CODE.findall(text))
		region = codes.pop() if len(codes) == 1 else ""
		if region not in REGIONS or region in texts:
			raise ValueError(f"{file}: no list of one of the regions, or a second one ({region or 'no document number'})")
		texts[region] = text
	if set(texts) != set(REGIONS):
		raise ValueError(f"no list of {', '.join(r for r in REGIONS if r not in texts)}")
	values = set(VALUES.findall(texts[WEST]))
	if len(values) != 1:
		raise ValueError("not one modulation and symbol rate in the list of West (has the document changed?)")
	(qam, whole, tenth), = values
	qam, rate = int(qam), int(whole + tenth) * 100
	if qam not in QAM or rate != 6900:
		raise ValueError(f"{rate} kBd and {qam}-QAM are no values of a German cable network")
	out = []
	for region, name in REGIONS.items():
		try:
			found = frequencies(texts[region])
		except ValueError as e:
			raise ValueError(f"{region}: {e}") from None
		if not same_signal(texts[region], texts[WEST]):
			raise ValueError(f"{region}: other frequencies than West, so its symbol rate is not known")
		out += [make_line(CABLE, COUNTRY, f"Telekom Zuhause Kabel {name}", cable_values(mhz * 1000, rate, qam if region == WEST else None)) for mhz in found]
	return out


FEED = FeedSource("de-telekom", COUNTRY, CABLE, "Telekom Zuhause Kabel, Programmübersicht of five regions (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"no terms of use stated (© Telekom Deutschland GmbH); only facts are taken; the symbol rate of four regions is from the list of the fifth, West",
	"Source: Telekom Deutschland GmbH", multi=True, files=tuple((f"PL-{r}-01.pdf", f"{PAGE}PL-{r}-01.pdf") for r in REGIONS), basis="operator")
