"""Finland, cable: MPY (Mikkeli), "kanavaniput ja taajuudet" (PDF): the channel bundles of its network with their frequencies. The site
answers a program with a browser check, so the maintainers deliver the feed (FEED.maintainers).

One network ("MPY", FI-mpy), one line per frequency: a full list. A frequency is a number with "MHz" behind it, or a number below the
heading "Taajuus ... MHz" of a table. One symbol rate, one QAM and one network ID (when it is there) hold for all of them.

The edition of 11/2025: channel bundles 1 to 37 without 33, so 36 frequencies, 6875, 256-QAM, network ID 191. Nothing is guessed:
ValueError, and the feed of before stays, for two symbol rates, modulations or network IDs, no symbol rate or modulation, a number that is no cable frequency, frequencies less than
8 MHz apart, or another number of them than MIN to MAX.
"""
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values
from ..network_feed import make_line

COUNTRY = "FI"
PAGE = "https://mpy.fi/wp-content/uploads/2022/09/mpy_ktv_kanavaniput_taajuudet_uusin.pdf"
MIN, MAX = 30, 45
WITH_UNIT = re.compile(r"(?<![\d.,])(\d{2,3})(?:[.,]0{1,3})?\s?MHz", re.I)
HEAD = re.compile(r"taajuu\w*\s*(?:[(/]\s*)?MHz\)?", re.I)
NUMBER = re.compile(r"(?<![\d.,])(\d{3})(?:[.,]0{1,3})?(?![\d.,])")
SYMBOL_RATE = re.compile(r"(?<!\d)(6[.,]?\d{3}|6[.,]9)(?!\d)")
MODULATION = re.compile(r"(?<!\d)(\d{2,3})[\s-]?QAM\b|\bQAM[\s-]?(\d{2,3})(?!\d)", re.I)
NETWORK_ID = re.compile(r"network[\s-]?ID\W{0,3}(\d{1,5})(?!\d)", re.I)


def one(values, what):
	if len(values) != 1:
		raise ValueError(f"{len(values)} values for the {what} instead of one (has the document changed?)")
	return next(iter(values))


def symbol_rate(text):
	"""The one symbol rate of a text in kBd ("6875", "6,875" or "6.9")."""
	return one({int(re.sub(r"[.,]", "", x).ljust(4, "0")) for x in SYMBOL_RATE.findall(text)}, "symbol rate")


def modulation(text):
	return one({int(a or b) for a, b in MODULATION.findall(text)}, "modulation")


def column(text):
	"""The numbers below the heading "Taajuus ... MHz" of a table, page by page."""
	out, at = [], None
	for line in re.split(r"[\n\f]", text):
		m = HEAD.search(line)
		if m:
			at = (m.start() - 4, m.end() + 4)
		elif at:
			out += [int(n.group(1)) for n in NUMBER.finditer(line) if at[0] <= n.start() and n.end() <= at[1]]
	return out


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	rate, qam = symbol_rate(text), modulation(text)
	if qam not in QAM or rate not in (6875, 6900):
		raise ValueError(f"{rate} kBd and {qam}-QAM are no values of a Finnish cable network")
	found = sorted({int(x) for x in WITH_UNIT.findall(HEAD.sub("", text))} | set(column(text)))
	if not MIN <= len(found) <= MAX:
		raise ValueError(f"{len(found)} frequencies instead of {MIN} to {MAX} (has the document changed?)")
	if not (100 <= found[0] and found[-1] <= 862) or min(b - a for a, b in zip(found, found[1:])) < 8:
		raise ValueError("a number that is no cable frequency, or two less than 8 MHz apart (has the document changed?)")
	ids = {int(x) for x in NETWORK_ID.findall(text)}
	nid = one(ids, "network ID") if ids else None
	return [make_line(CABLE, COUNTRY, "MPY", cable_values(mhz * 1000, rate, qam), nid=nid) for mhz in found]


FEED = FeedSource("fi-mpy", COUNTRY, CABLE, "MPY, kanavaniput ja taajuudet (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"no terms for the content found; only facts are taken", "Source: MPY", maintainers=True, basis="operator")
