"""Finland, cable: Kaisanet (Kajaani), "Kaapeli-TV kanavat" (PDF), delivered by the maintainers (FEED.maintainers).

A row per programme: "MUX 4  234  <programme>  <place>", with the frequency in MHz. The document has no symbol rate and no modulation, and a cable tuner
needs a symbol rate. A post on darkball.net of 10 December 2020 (RATE_PAGE) has the settings of this network, with one symbol rate for its 32
frequencies (210 to 458 MHz): RATE. It does not say where they come from, and Kaisanet does not confirm them. So only the frequencies that are in that
post too become a line, with that symbol rate and without a modulation; the others are counted and left out until a source gives their symbol rate.

ValueError, and the feed of before stays, for a multiplex with two frequencies, a frequency with two multiplexes or not on the 8 MHz raster, or
another number of multiplexes than MIN to MAX.
"""
import re

from ..common import CABLE, MB, FeedSource, cable_values, left_out
from ..network_feed import make_line

COUNTRY = "FI"
PAGE = "https://www.kaisanet.fi/tv-viihde/kaapeli-tv/"
MIN, MAX = 25, 50
RATE_PAGE = "https://darkball.net/plex-fritzbox-6490-cable-ja-kaisanetin-kaapeli-tv"  # read by hand on 2026-12-27
RATE = 6875  # kBd, from RATE_PAGE
KNOWN = range(210, 459, 8)  # MHz, the frequencies of RATE_PAGE
ROW = re.compile(r"^\s*MUX\s{1,3}(\d{1,2})\s+(\d{3})(?!\S)", re.M)


def parse(text, stats):
	"""text: pdftotext -layout of the PDF. -> [Line]."""
	found = {}
	for mux, mhz in ROW.findall(text):
		if found.setdefault(int(mux), int(mhz)) != int(mhz):
			raise ValueError(f"multiplex {mux} has two frequencies")
	if not MIN <= len(found) <= MAX:
		raise ValueError(f"{len(found)} multiplexes instead of {MIN} to {MAX} (has the document changed?)")
	mhz = sorted(found.values())
	if len(set(mhz)) != len(mhz) or not (110 <= mhz[0] and mhz[-1] <= 862) or any((f - 210) % 8 for f in mhz):
		raise ValueError("a frequency of two multiplexes, or a number that is no frequency of the raster (has the document changed?)")
	for _ in [f for f in mhz if f not in KNOWN]:
		left_out(stats, "frequencies without a symbol rate")
	return [make_line(CABLE, COUNTRY, "Kaisanet", cable_values(f * 1000, RATE)) for f in mhz if f in KNOWN]


FEED = FeedSource("fi-kaisanet", COUNTRY, CABLE, "Kaisanet, Kaapeli-TV kanavat (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"© Kaisanet Oy; only facts are taken; the symbol rate is not from Kaisanet but from a post on darkball.net (10 December 2020), not confirmed by Kaisanet",
	"Source: Kaisanet (symbol rate: darkball.net, not confirmed by Kaisanet)", maintainers=True, basis="operator")
