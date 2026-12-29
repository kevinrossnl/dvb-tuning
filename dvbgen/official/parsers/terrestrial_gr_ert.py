"""Greece, terrestrial: ERT, the public broadcaster, "Κέντρα εκπομπής και συχνότητες επίγειου Τ/Ο σήματος" (transmitter sites and
frequencies): one HTML table with per site the prefecture (νομός) and the channel and MHz of its two multiplexes. Small sites have MUX 1 only.

- Only the multiplexes of ERT. Those of Digea are in the frequency map (terrestrial_gr_fek.py), so this list is not complete.
- System: the page names none, and DVB-T2 is allowed since 2026: "DVB-T or T2", as in the frequency map.
- Channel and MHz must agree; a pair that does not is no line of the lists (the feed keeps it as "implausible").
- One network per site, with the prefecture as its area, in English; an island in brackets behind the prefecture is left out. The names of the sites are in Latin letters.
  A name that two prefectures have gets its prefecture. A site with the name of an area of the frequency map (Kastellorizo, Metaxas, Nafplio,
  Plaka, Thasos) is one region with it.

A page with other columns or an unknown prefecture is refused, so the previous feed stays.
"""
import re
from collections import defaultdict

from ..common import MB, NOT_UNDERSTOOD, TERRESTRIAL, FeedSource, any_values, html_tables, left_out, terrestrial_values, uhf_frequency
from ..network_feed import make_line

COUNTRY = "GR"
PAGE = "https://www.ert.gr/tv/kentra-ekpompis-kai-syxnotites-epigeiou-t-o-simatos/"
MHZ = "ΣΥΧΝΟΤΗΤΑ (MHz)"
HEAD = ["Α/Α", "ΝΟΜΟΣ", "ΚΕΝΤΡΟ ΕΚΠΟΜΠΗΣ", "ΚΑΝΑΛΙ (MUX 1)", MHZ, "ΚΑΝΑΛΙ (MUX 2)", MHZ]
PREFECTURES = {"ΑΙΤΩΛΟΑΚΑΡΝΑΝΙΑΣ": "Aetolia-Acarnania", "ΑΡΓΟΛΙΔΟΣ": "Argolis", "ΑΡΚΑΔΙΑΣ": "Arcadia", "ΑΡΤΑΣ": "Arta", "ΑΤΤΙΚΗΣ": "Attica",
	"ΑΧΑΪΑΣ": "Achaea", "ΒΟΙΩΤΙΑΣ": "Boeotia", "ΓΡΕΒΕΝΩΝ": "Grevena", "ΔΡΑΜΑΣ": "Drama", "ΔΩΔΕΚΑΝΗΣΟΥ": "Dodecanese", "ΕΒΡΟΥ": "Evros",
	"ΕΥΒΟΙΑΣ": "Euboea", "ΕΥΡΥΤΑΝΙΑΣ": "Evrytania", "ΖΑΚΥΝΘΟΥ": "Zakynthos", "ΗΛΕΙΑΣ": "Elis", "ΗΜΑΘΙΑΣ": "Imathia", "ΗΡΑΚΛΕΙΟΥ": "Heraklion",
	"ΘΑΣΟΥ": "Thasos", "ΘΕΣΠΡΩΤΙΑΣ": "Thesprotia", "ΘΕΣΣΑΛΙΑΣ-ΣΠΟΡΑΔΕΣ": "Sporades", "ΘΕΣΣΑΛΟΝΙΚΗΣ": "Thessaloniki", "ΙΩΑΝΝΙΝΩΝ": "Ioannina",
	"ΚΑΒΑΛΑΣ": "Kavala", "ΚΑΡΔΙΤΣΑΣ": "Karditsa", "ΚΑΣΤΟΡΙΑΣ": "Kastoria", "ΚΕΡΚΥΡΑΣ": "Corfu", "ΚΕΦΑΛΛΗΝΙΑΣ": "Kefalonia", "ΚΙΛΚΙΣ": "Kilkis",
	"ΚΟΖΑΝΗΣ": "Kozani", "ΚΟΡΙΝΘΙΑΣ": "Corinthia", "ΚΥΚΛΑΔΩΝ": "Cyclades", "ΛΑΚΩΝΙΑΣ": "Laconia", "ΛΑΡΙΣΑΣ": "Larissa", "ΛΑΣΙΘΙΟΥ": "Lasithi",
	"ΛΕΣΒΟΥ": "Lesbos", "ΛΕΥΚΑΔΑΣ": "Lefkada", "ΜΑΓΝΗΣΙΑΣ": "Magnesia", "ΜΕΣΣΗΝΙΑΣ": "Messenia", "ΞΑΝΘΗΣ": "Xanthi", "ΠΕΛΛΑΣ": "Pella",
	"ΠΙΕΡΙΑΣ": "Pieria", "ΠΡΕΒΕΖΑΣ": "Preveza", "ΡΕΘΥΜΝΟΥ": "Rethymno", "ΡΟΔΟΠΗΣ": "Rhodope", "ΣΑΜΟΥ": "Samos", "ΣΕΡΡΩΝ": "Serres",
	"ΤΡΙΚΑΛΩΝ": "Trikala", "ΦΘΙΩΤΙΔΑΣ": "Phthiotis", "ΦΛΩΡΙΝΑΣ": "Florina", "ΦΩΚΙΔΑΣ": "Phocis", "ΧΑΛΚΙΔΙΚΗΣ": "Chalkidiki", "ΧΑΝΙΩΝ": "Chania",
	"ΧΙΟΥ": "Chios"}
# Greek capitals -> Latin (as ELOT 743 for the letters of the names on the page), two letters first
_PAIRS = {"ΟΥ": "OU", "ΓΓ": "NG", "ΓΧ": "NCH", "ΓΞ": "NX"}
_LETTERS = dict(zip("ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩΪΫ", ["A", "V", "G", "D", "E", "Z", "I", "TH", "I", "K", "L", "M", "N", "X", "O", "P", "R", "S", "T",
	"Y", "F", "CH", "PS", "O", "I", "Y"]))


def latin(name):
	"""'ΧΟΡΤΙΑΤΗΣ' -> 'Chortiatis', 'ΒΑΘΥ (ΣΑΜΟΣ)' -> 'Vathy (Samos)', 'MONTE SMITH' -> 'Monte Smith'."""
	text = re.sub(r"(?<!\w)ΜΠ", "B", name)
	text = re.sub("(?<=[ΑΕ])Υ(?=[ΘΚΞΠΣΤΦΧΨ])", "F", text)
	text = re.sub("(?<=[ΑΕ])Υ", "V", text)
	text = re.sub("|".join(_PAIRS), lambda m: _PAIRS[m.group()], text)
	return "".join(_LETTERS.get(c, c) for c in text).title()


def pairs(cells):
	"""[(channel, kHz)] of the cells behind the name: MUX 1 and, when it is there, MUX 2 ("37.0", "602.0"). ValueError for anything else."""
	while cells and not cells[-1]:
		cells = cells[:-1]
	if len(cells) not in (2, 4) or not all(re.fullmatch(r"\d{2,3}(\.0+)?", c) for c in cells):
		raise ValueError("no channel and MHz")
	numbers = [int(c.split(".")[0]) for c in cells]
	return [(channel, mhz * 1000) for channel, mhz in zip(numbers[::2], numbers[1::2])]


def parse(data, stats):
	"""data: the page (bytes or text). -> [Line]."""
	rows = next((t["rows"] for t in html_tables(data) if t["rows"] and [c for c, _ in t["rows"][0]] == HEAD), None)
	if rows is None:
		raise ValueError("no table with the channels of MUX 1 and MUX 2 on the page (has it changed?)")
	sites, where = [], defaultdict(set)
	for row in rows[1:]:
		cells = [c for c, _ in row]
		prefecture = re.sub(r"\s*\(.*", "", cells[1]) if len(cells) > 2 else ""
		if len(cells) > 2 and prefecture not in PREFECTURES:
			raise ValueError(f"an unknown prefecture: {cells[1][:60]!r} (has the page changed?)")
		try:
			found = pairs(cells[3:])
		except ValueError:
			stats[NOT_UNDERSTOOD] += 1
			continue
		name, area = latin(cells[2]), PREFECTURES[prefecture]
		where[name].add(area)
		sites.append((name, area, found))
	out = []
	for name, area, found in sites:
		name = f"{name} ({area})" if len(where[name]) > 1 else name
		for channel, khz in found:
			if uhf_frequency(channel, COUNTRY) != khz:
				left_out(stats, "channels left out: the MHz is not the one of the channel", "implausible",
					make_line(TERRESTRIAL, COUNTRY, name, any_values(khz, COUNTRY), area=area), "the frequency is not the one of the channel", channel=channel)
				continue
			out.append(make_line(TERRESTRIAL, COUNTRY, name, terrestrial_values(channel=channel, country=COUNTRY), area=area))
	if not out:
		raise ValueError("no channels in the table (has the page changed?)")
	return out


FEED = FeedSource("gr-ert", COUNTRY, TERRESTRIAL, "ERT, transmitter sites and frequencies of its two multiplexes (HTML)", PAGE, PAGE, "html", 4 * MB, parse,
	"© ERT, no terms for the table found; only facts are taken", "Source: ERT (Ελληνική Ραδιοφωνία Τηλεόραση, ert.gr)", basis="operator")
