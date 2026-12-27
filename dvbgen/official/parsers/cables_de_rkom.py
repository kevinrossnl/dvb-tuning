"""Germany, cable: R-KOM, "Kanalbelegungsplan KabelTV" (PDF), one for each of Regensburg, Straubing and Deggendorf with Plattling, delivered by the maintainers (FEED.maintainers).

A row per channel, some lines high. It starts at "digital"; in the lines from there to the next "digital" are its channel and MHz ("S24 330,00", also "602, 00"), the
programmes, and for a channel in use "QAM 256" and the symbol rate ("6.900", in kBd). An empty channel has "digital frei", one of them still with its modulation. One network per plan, one line per
channel in use: a full list.

Nothing is guessed: ValueError, and the feed of before stays, for a row without exactly one channel and MHz that fit each other, a channel that is there twice, one in use without
one modulation and symbol rate, a missing plan or one of another place, or another number of channels in use than MIN to MAX.
"""
import re

from .. import fetch
from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "DE"
PAGE = "https://www.r-kom.de/downloads"
PLACES = {"regensburg": "R-KOM Regensburg", "straubing": "R-KOM Straubing", "deggendorf": "R-KOM Deggendorf"}
MIN, MAX = 25, 70
HEAD = re.compile(r"Frequenznutzung\s+(\w+)")
START = re.compile(r"^\s*(?:[DSE]\d{1,3}\s+\d{3},\s?\d{2}\s+)?digital\s", re.M)
CHANNEL = re.compile(r"^\s*([DSE])(\d{1,3})\b", re.M)
MHZ = re.compile(r"(?<!\S)(\d{3}),\s?00(?!\S)")
VALUES = re.compile(r"\bQAM\s?(\d{2,3})\s+(\d)\.(\d{3})\s*$", re.M)
FREE = re.compile(r"\bdigital\s+frei\s*$", re.M)
RASTER = {"S": (21, 306), "E": (21, 474)}  # the channel and MHz the 8 MHz raster starts with; D is named after its MHz


def channel_mhz(letter, number):
	return number if letter == "D" else RASTER[letter][1] + 8 * (number - RASTER[letter][0])


def lines_of(text, name):
	"""text: pdftotext -layout of one plan. -> [Line], one per channel in use."""
	starts = [m.start() for m in START.finditer(text)]
	if CHANNEL.search(text[:starts[0] if starts else None]):
		raise ValueError("a channel above the first row (has the document changed?)")
	seen, found = set(), {}
	for at, end in zip(starts, [*starts[1:], len(text)]):
		row = text[at:end]
		channels, mhz = [channel_mhz(c, int(n)) for c, n in CHANNEL.findall(row)], [int(x) for x in MHZ.findall(row)]
		if len(mhz) != 1 or channels != mhz or mhz[0] in seen:
			raise ValueError(f"a row with the channels of {channels} and the frequencies {mhz} MHz")
		seen.add(mhz[0])
		values = VALUES.findall(row)
		free = FREE.search(row)
		if len(values) > 1 or not free and not values or row.count("QAM") != len(values):
			raise ValueError(f"not clear whether {mhz[0]} MHz is in use, or with what modulation")
		if not free:
			(qam, a, b), = values
			if int(qam) not in QAM or int(a + b) not in (6875, 6900):
				raise ValueError(f"{a + b} kBd and {qam}-QAM are no values of a German cable network")
			found[mhz[0]] = (int(a + b), int(qam))
	if not MIN <= len(found) <= MAX:
		raise ValueError(f"{len(found)} channels in use instead of {MIN} to {MAX} (has the document changed?)")
	return [make_line(CABLE, COUNTRY, name, cable_values(mhz * 1000, *found[mhz])) for mhz in sorted(found)]


def parse(files, stats):
	"""files: {file name: path} of the PDF files. -> [Line]; ValueError when a plan is missing, there twice or not of a place of PLACES."""
	found = {}
	for file, path in sorted(files.items()):
		with open(path, "rb") as f:
			text = fetch.pdf_text(f.read())
		head = HEAD.search(text)
		place = head[1].lower() if head else ""
		if place not in PLACES or place in found:
			raise ValueError(f"{file}: no plan of one of the places, or a second one ({place or 'no heading'})")
		try:
			found[place] = lines_of(text, PLACES[place])
		except ValueError as e:
			raise ValueError(f"{place}: {e}") from None
	if set(found) != set(PLACES):
		raise ValueError(f"no plan of {', '.join(sorted(set(PLACES) - set(found)))}")
	return [line for place in PLACES for line in found[place]]


FEED = FeedSource("de-rkom", COUNTRY, CABLE, "R-KOM, Kanalbelegungsplan KabelTV of three areas (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© R-KOM; only facts are taken", "Source: R-KOM", pattern=r'href="([^"]*kanalbelegungsplan[^"]*)"', multi=True, maintainers=True, basis="operator")
