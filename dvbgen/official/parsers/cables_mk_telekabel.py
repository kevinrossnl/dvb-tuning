"""North Macedonia, cable: Telekabel, "Фреквенции по градови" (frequencies per town): a page per town
(telekabel.com.mk/frekvencii-<town>/, linked from the index page) with, under "ДИГИТАЛНИ", the digital multiplexes:
their frequency in MHz in bold ("498", "714 MHz") and the channels of each (not read), then the analogue channels
("АНАЛОГНИ", not read). The page "Премиум канали" adds per town the frequencies of the Arena multiplexes (written as
"602 000 Hz": kHz) and the symbol rate and QAM of the platform ("Symbol rate 6900 и QAM 256"), which the town pages do
not repeat; Prilep and Negotino have no town page of their own and are only on the premium page.

One network per town ("Telekabel <town>", MK-telekabel<town>, as cables.xml), one line per multiplex frequency, all with
the symbol rate and QAM of the premium page.
"""
import bisect
import html
import os
import re

from ..common import CABLE, MB, QAM, FeedSource, cable_values, compact, html_tables
from ..network_feed import make_line

COUNTRY = "MK"
INDEX = "https://telekabel.com.mk/frekvencii-po-gradovi/"
PREMIUM = "https://telekabel.com.mk/premium-kanali/"
DIGITAL, ANALOGUE = "ДИГИТАЛНИ", "АНАЛОГНИ"
MUX = re.compile(r"^(\d{3})(?:\s*MHz)?$", re.I)
RATE = re.compile(r"Symbol ?rate ?(\d{4}) ?\S{0,20} ?QAM ?(\d{2,3})", re.I)  # in a text with single blanks
# [^–\n]: a town name ends at the line end ([^–]*? ran over line ends, quadratic on a page without the dash)
PREMIUM_LINE = re.compile(r"^[^\S\n]?([^\d–\s-][^–\n]*?)[^\S\n]?[–-][^\S\n]?(\d{3})[^\S\n]?000[^\S\n]?Hz", re.M)  # in lines with single blanks
LATIN = str.maketrans({"А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Ѓ": "Gj", "Е": "E", "Ж": "Zh", "З": "Z",
	"Ѕ": "Dz", "И": "I", "Ј": "J", "К": "K", "Л": "L", "Љ": "Lj", "М": "M", "Н": "N", "Њ": "Nj", "О": "O", "П": "P",
	"Р": "R", "С": "S", "Т": "T", "Ќ": "Kj", "У": "U", "Ф": "F", "Х": "H", "Ц": "C", "Ч": "Č", "Џ": "Dž", "Ш": "Š",
	"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ѓ": "gj", "е": "e", "ж": "zh", "з": "z", "ѕ": "dz", "и": "i",
	"ј": "j", "к": "k", "л": "l", "љ": "lj", "м": "m", "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r", "с": "s",
	"т": "t", "ќ": "kj", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "č", "џ": "dž", "ш": "š"})


def town_latin(text):
	"""'Св.Николе' -> 'Sveti Nikole', 'Штип' -> 'Štip' (Macedonian Cyrillic to Latin; the network key drops the
	accents)."""
	text = re.sub(r"^Св\.\s*", "Свети ", str(text).strip())
	return re.sub(r"\s+", " ", text.translate(LATIN)).strip()


def town_muxes(data):
	"""The multiplex frequencies (MHz) of a town page: the bold numbers between ДИГИТАЛНИ and АНАЛОГНИ."""
	found = []
	for table in html_tables(data):
		inside = False
		for row in table["rows"]:
			for text, bold in row:
				if text.startswith(DIGITAL):
					inside = True
				elif text.startswith(ANALOGUE):
					inside = False
				elif inside and bold and MUX.match(text):
					found.append(int(MUX.match(text).group(1)))
		if found:
			return found
	return found


def premium(text):
	"""-> ((symbol rate kS/s, QAM), {town: [MHz]}) of the premium page (text of the page)."""
	rate = RATE.search(" ".join(text.split()))
	if not rate:
		raise ValueError("no symbol rate and QAM on the premium page (has it changed?)")
	towns = {}
	for m in PREMIUM_LINE.finditer(re.sub(r"[^\S\n]+", " ", text)):
		for town in re.split(r"\s+и\s+", m.group(1)):  # NOSONAR - polynomial at worst; page text of a size limit, in CI only
			name = town_latin(town)
			if name and re.fullmatch(r"[A-Za-zČŠŽčšž ]{2,40}", name):
				towns.setdefault(name, []).append(int(m.group(2)))
	return (int(rate.group(1)), int(rate.group(2))), towns


HIDDEN = re.compile(r"<(script|style)\b", re.I)


def _without(page, start, end_of):
	"""page with a blank for every part from a match of start to its end, end_of(match) (None: no end, left as it is)."""
	out, at = [], 0
	for m in start.finditer(page):
		end = end_of(m) if m.start() >= at else None
		if end is not None:
			out += [page[at:m.start()], " "]
			at = end
	return "".join(out) + page[at:]


def _visible(page):
	"""The text of a page without its scripts, styles and tags; every part of the page is read once."""
	ends = {name: [m.end() for m in re.finditer(f"</{name}>", page, re.I)] for name in ("script", "style")}

	def hidden_end(m):
		found = ends[m.group(1).lower()]
		i = bisect.bisect_left(found, m.end())
		return found[i] if i < len(found) else None
	page = re.sub(r"<br\s*/?>|</p>|</li>|</div>", "\n", _without(page, HIDDEN, hidden_end), flags=re.I)
	return _without(page, re.compile("<(?!>)"), lambda m: page.find(">", m.end()) + 1 or None)


def _text(data):
	cells = [text for table in html_tables(data) for row in table["rows"] for text, _ in row]
	page = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
	return "\n".join(cells) + "\n" + _visible(page)


def parse(files, stats):
	"""files: {file name: path}: the town pages (frekvencii-<town>.html) and premium-kanali.html. -> [Line]."""
	if "premium-kanali.html" not in files:
		raise ValueError("the premium page is missing")
	with open(files["premium-kanali.html"], "rb") as f:
		(rate, qam), extra = premium(html.unescape(_text(f.read())))
	if qam not in QAM:
		raise ValueError(f"QAM {qam} is not a cable modulation")
	towns = {}
	for name, path in sorted(files.items()):
		m = re.fullmatch(r"frekvencii-([a-z-]+)\.html", os.path.basename(name))
		if not m:
			continue
		with open(path, "rb") as f:
			muxes = town_muxes(f.read())
		if not muxes:
			stats["town pages without digital multiplexes"] += 1
			continue
		towns[m.group(1).replace("-", " ").title()] = muxes
	if not towns:
		raise ValueError("no town page with digital multiplexes (has the layout changed?)")
	for town, muxes in extra.items():
		key = next((t for t in towns if compact(t) == compact(town)), town)
		towns.setdefault(key, []).extend(muxes)
	out = []
	for town, muxes in sorted(towns.items()):
		for mhz in sorted(set(muxes)):
			if not 40 <= mhz <= 1100:
				stats["frequencies left out: outside the cable band"] += 1
				continue
			out.append(make_line(CABLE, COUNTRY, f"Telekabel {town}", cable_values(mhz * 1000, rate, qam)))
	return out


FEED = FeedSource("mk-telekabel", COUNTRY, CABLE, "Telekabel, frequencies per town and premium channels (HTML)", INDEX, INDEX,
	"html", 2 * MB, parse, "no licence stated (© Telekabel DOOEL); only facts are taken", "Source: Telekabel",
	pattern=r'href="((?:https://telekabel\.com\.mk)?/frekvencii-(?!po-gradovi/)[a-z-]+/)"', multi=True,
	files=(("premium-kanali.html", PREMIUM),))
