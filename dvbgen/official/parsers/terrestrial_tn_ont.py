"""Tunisia, terrestrial: ONT (Office National de la Télédiffusion), the network operator, search page of its frequencies, kind "MUX TNT", every place at once.
robots.txt answers a program with HTTP 403, so the maintainers deliver the feed (FEED.maintainers).

What is read is their text file, tabs between the cells: the heading of the table (governorate, delegation, programme, station, channel), then a line per
place. One network per governorate, with the channels of the stations that serve its places. The page does not say DVB-T or DVB-T2, so that stays open.
On 2026-12-24 it had 20 of the 24 governorates: Kebili, Medenine, Tataouine and Tozeur were not in it.

Nothing is guessed: ValueError, and the feed of before stays, for another heading, a name that is no governorate, a programme other than the digital
bouquet (the same table also has FM and analogue television), a cell that is not one or two UHF channels, or fewer than MIN_ROWS rows or MIN_AREAS governorates.
"""
import re

from ..common import MB, TERRESTRIAL, FeedSource, ascii_text, terrestrial_values
from ..network_feed import make_line

COUNTRY = "TN"
PAGE = "https://www.telediffusion.net.tn/rech_freq2.php"
AREAS = ("Ariana", "Beja", "Ben Arous", "Bizerte", "Gabes", "Gafsa", "Jendouba", "Kairouan", "Kasserine", "Kebili", "Kef", "Mahdia", "Manouba", "Medenine",
	"Monastir", "Nabeul", "Sfax", "Sidi Bouzid", "Siliana", "Sousse", "Tataouine", "Tozeur", "Tunis", "Zaghouan")
MIN_AREAS, MIN_ROWS = 16, 180
HEADING = ("gouvern", "delegation", "chaine", "station", "frequence|canal")
PROGRAMME = "bouquet numerique tnt"


def plain(text):
	return re.sub(r"[^a-z0-9]+", " ", ascii_text(text).lower()).strip()


def area(name):
	"""The governorate as in AREAS: "Le Kef" is Kef, "L'Ariana" Ariana, "LA MANOUBA" Manouba."""
	key = re.sub(r"^(?:le |la |l |el )", "", plain(name)).replace("mannouba", "manouba")
	found = next((a for a in AREAS if a.lower() == key), None)
	if found is None:
		raise ValueError(f"{name[:40]!r} is no governorate")
	return found


def channels(cell):
	"""The UHF channels of a cell: "45", or "37/28" for a station with two."""
	if not re.fullmatch(r"\d\d(?:\s*[/,;-]\s*\d\d)?", cell.strip()):
		raise ValueError(f"{cell[:40]!r} is no UHF channel (has the page changed?)")
	found = [int(x) for x in re.findall(r"\d\d", cell)]
	if not all(21 <= c <= 60 for c in found):
		raise ValueError(f"{cell[:40]!r} is no UHF channel")
	return found


def parse(data, stats):
	"""data: the text file (bytes or text). -> [Line]."""
	text = data.decode("utf-8") if isinstance(data, bytes) else data
	head, *rows = [line.split("\t") for line in text.splitlines() if line.strip()] or [[]]
	if len(head) != len(HEADING) or not all(re.search(w, plain(c)) for w, c in zip(HEADING, head)):
		raise ValueError("another heading than governorate, delegation, programme, station and channel (has the page changed?)")
	found = set()
	for row in rows:
		if len(row) != len(HEADING) or plain(row[2]) != PROGRAMME:
			raise ValueError(f"a row that is not of the digital bouquet: {' | '.join(row)[:80]!r}")
		found.update((area(row[0]), c) for c in channels(row[4]))
	names = {name for name, _ in found}
	if len(rows) < MIN_ROWS or len(names) < MIN_AREAS:
		raise ValueError(f"only {len(rows)} rows in {len(names)} governorates, at least {MIN_ROWS} in {MIN_AREAS} expected")
	if len(names) < len(AREAS):
		stats[f"governorates that are not in the list: {', '.join(a for a in AREAS if a not in names)}"] += len(AREAS) - len(names)
	return [make_line(TERRESTRIAL, COUNTRY, name, terrestrial_values(channel=c, country=COUNTRY)) for name, c in sorted(found)]


FEED = FeedSource("tn-ont", COUNTRY, TERRESTRIAL, "ONT, search page of the frequencies, MUX TNT", PAGE, PAGE, "tsv", 2 * MB, parse,
	"no terms for the content found; only facts are taken", "Source: Office National de la Télédiffusion (ONT), Tunisia", maintainers=True, basis="operator")
