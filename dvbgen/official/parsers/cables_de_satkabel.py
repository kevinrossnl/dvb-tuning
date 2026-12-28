"""Germany, cable: SAT-Kabel (Burgstädt, Saxony), "Kanalbelegung" (PDF), one for each place with a network of its own.

A block per channel with its frequency, symbol rate and modulation (_channelblocks.py). One network per place, one line per channel with
programmes: a full list. Also the channels marked "Testkanal" that have programmes: they are on the air, but the provider does not
promise their reception. The symbol rate is per channel: some have 6111 or 6875.
"""
from .. import fetch
from ..common import CABLE, MB, FeedSource
from ._channelblocks import lines_of_blocks

COUNTRY = "DE"
PAGE = "https://sat-kabel.de/support/kanalbelegungen/"
FILES = "https://synology.skdatahub.de/Kanalbelegungen/"
# file: (its name at the source, what the top of the document says, the name of the network)
PLACES = {
	"adelsberg.pdf": ("Adelsberg", "Chemnitz – Adelsberg", "SAT-Kabel Chemnitz-Adelsberg"),
	"geithain.pdf": ("Geithain", "04643 Geithain", "SAT-Kabel Geithain"),
	"niederfrohna.pdf": ("Niederfrohna", "09243 Niederfrohna", "SAT-Kabel Niederfrohna"),
	"wittgensdorf-chemnitzer-str.pdf": ("Wittgensdorf_Chemnitzer_Str", "Wittgensdorf - Chemnitzer Straße", "SAT-Kabel Wittgensdorf Chemnitzer Str."),
	"wittgensdorf-herzogshoehe.pdf": ("Wittgensdorf_Herzogsh%C3%B6he", "Wittgensdorf - Herzogshöhe", "SAT-Kabel Wittgensdorf Herzogshöhe"),
	"wittgensdorf-oberdorf.pdf": ("Wittgensdorf_Oberdorf", "Wittgensdorf - Oberdorf", "SAT-Kabel Wittgensdorf Oberdorf"),
	"wittgensdorf-steinberg.pdf": ("Wittgensdorf_Steinberg", "Wittgensdorf - Steinberg", "SAT-Kabel Wittgensdorf Steinberg"),
}
LEAST = 20


def parse(files, stats):
	"""files: {file name: path} of the PDF files. -> [Line]; ValueError when one is missing or not understood."""
	if set(files) != set(PLACES):
		raise ValueError(f"not the documents of the places: {', '.join(sorted(set(files) ^ set(PLACES)))}")
	out = []
	for file, (_, place, name) in PLACES.items():
		with open(files[file], "rb") as f:
			text = fetch.pdf_text(f.read())
		try:
			out += lines_of_blocks(text, COUNTRY, name, place, stats, LEAST)
		except ValueError as e:
			raise ValueError(f"{file}: {e}") from None
	return out


FEED = FeedSource("de-satkabel", COUNTRY, CABLE, "SAT-Kabel, Kanalbelegungen of seven places (PDF)", PAGE, PAGE, "pdf", 10 * MB, parse,
	"imprint: copies only for personal, non-commercial use, other use of its works with written consent (© SAT-Kabel); only facts are taken",
	"Source: SAT-Kabel", multi=True, files=tuple((file, f"{FILES}{at_source}_digital.pdf") for file, (at_source, _, _) in PLACES.items()),
	basis="operator")
