"""Poland, terrestrial: UKE (Urząd Komunikacji Elektronicznej, the regulator), "Wykaz pozwoleń radiowych – stacje
telewizyjne": the radio licences of the digital TV transmitters (DVB-T, DVB-T2 and 5G Broadcast) as CSV files linked at
the bottom of the page. The page links two files with the date of the edition in their names: pozwolenia_ntc_h_<date>.csv
(every licence, also those that have ended: the history) and pozwolenia_ntc_r_<date>.csv (the licences in force); only
the second is read, its link taken from the page at every run. ";"-separated, Windows-1250, CRLF.

Re-use (UKE page "Ponowne wykorzystanie informacji"): allowed with the source, the date the information was made and
the date it was fetched named, and a note that it was processed; no Creative Commons licence. The feed names UKE, the
date of the edition (in the file name) and the date of the fetch (source_fetched), and says that the data are processed.
Only facts are taken: the station, its voivodeship, the centre frequency and the emission system.

Columns used (by their header): Status; Nazwa multipleksu; Kanał/blok częstotliwościowy; Czestotliwość środkowa [MHz];
Nazwa stacji; Województwo; System emisji. Left out: experimental licences (status "Eksperymentalnie", "Zmiana
eksperym." or a multiplex named "... eksperyment"), 5G Broadcast, revocations ("Uchylenie") and any other status than a
licence ("Pozwolenie") or its change ("Zmiana"). A few rows of the file have the cells after the address one place to
the right or left (an extra or missing ";"): the voivodeship and the system are looked for in the cells next to their
column too; a row whose system is still not found keeps system auto.

One network per town ("PL-<town>"), as the regions of the open lists are named after towns: the station names are
"<town> <site>" ("Wrocław Ślęża", "WROCŁAW / Sky Tower", "Kielce ul. Hubalczyków"), and the town is the part before
" / ", or the first word, or the first two where the second belongs to the town name ("Jelenia Góra", "Busko Zdrój",
"Nowy Sącz"). The area of the line (dvbgen/regions.py) is the voivodeship the town's rows name most. The system is the
one of the licence (DVB-T or DVB-T2); "DVB-T/T2", or two licences of one town and frequency with different systems,
leave it auto. Bandwidth from the band (VHF band III 7 MHz, UHF 8 MHz).
"""
import csv
import io
import re
from collections import Counter, defaultdict

from ..common import any_values, left_out, MB, SYSTEM_DVB_T, SYSTEM_DVB_T2, TERRESTRIAL, FeedSource, compact, terrestrial_values, uhf_frequency
from ..network_feed import clean_name, make_line

COUNTRY = "PL"
PAGE = "https://bip.uke.gov.pl/pozwolenia-radiowe/wykaz-pozwolen-radiowych-tresci/stacje-telewizyjne,5.html"
PATTERN = r'href="(/download/gfx/bip/pl/[^"]*/pozwolenia_ntc_r_[0-9-]+\.csv)"'
TERMS = ("UKE re-use terms (bip.uke.gov.pl, Ponowne wykorzystanie informacji): re-use allowed with the source, the "
	"date the information was made and the date it was fetched; processed (only facts are taken)")
ATTRIBUTION = "Source: UKE (Urząd Komunikacji Elektronicznej), processed"
COLUMNS = {"status": "Status", "mux": "Nazwa multipleksu", "channel": "Kanał/blok częstotliwościowy",
	"mhz": "Czestotliwość środkowa [MHz]", "station": "Nazwa stacji", "area": "Województwo", "system": "System emisji"}
LICENCES = ("pozwolenie", "zmiana")  # a licence and a change of it
SYSTEMS = {"dvbt": SYSTEM_DVB_T, "dvbt2": SYSTEM_DVB_T2, "dvbtt2": None}
VOIVODESHIPS = ("Dolnośląskie", "Kujawsko-Pomorskie", "Lubelskie", "Lubuskie", "Łódzkie", "Małopolskie", "Mazowieckie",
	"Opolskie", "Podkarpackie", "Podlaskie", "Pomorskie", "Śląskie", "Świętokrzyskie", "Warmińsko-Mazurskie",
	"Wielkopolskie", "Zachodniopomorskie")
AREAS = {compact(v): v for v in VOIVODESHIPS}  # also "SLASKIE", "malopolskie"
# The second word of a town of two words (the first word alone is the town otherwise)
TOWN_SECOND = {"zdrój", "sącz", "wielkopolski", "wielkopolskie", "mazowiecki", "mazowiecka", "dolny", "górny",
	"śląskie", "beskidzka", "miasto", "ruda", "wieś", "wielka", "wlk.", "górka", "dolna", "górna", "duży", "wyżne",
	"szlacheckie"}
# "Góra" ends the name of these towns only ("Koszalin Góra Chełmska" is a site of Koszalin)
GORA_TOWNS = {"jelenia", "zielona", "kamienna", "kobyla", "łysa"}
EDITION = re.compile(r"pozwolenia_ntc_r_(\d{4}-\d{2}-\d{2})\.csv")


def town(station):
	"""The town of a station name: 'WROCŁAW / Sky Tower' -> 'Wrocław', 'Jelenia Góra Śnieżne Kotły' -> 'Jelenia Góra',
	'Kielce  EC' -> 'Kielce', 'RTCN Zielona Góra/Jemiołów' -> 'Zielona Góra'."""
	text = re.sub(r"\s+", " ", str(station or "")).strip()
	text = re.sub(r"^RTCN\s+", "", text)
	text = text.split("/", 1)[0].strip()
	words = text.split(" ")
	two = len(words) > 1 and (words[1].lower() in TOWN_SECOND or (words[1].lower() == "góra" and words[0].lower() in GORA_TOWNS))
	name = " ".join(words[:2]) if two else words[0]
	return " ".join(w.title() if w.isupper() and len(w) > 1 else w for w in name.split(" "))


def _decode(data):
	try:
		return data.decode("utf-8-sig")
	except UnicodeDecodeError:
		return data.decode("cp1250", "replace")


def _near(row, col, test, spread):
	"""The first cell at col, then col±1 .. col±spread, for which test(cell) is not None: (value, shifted)."""
	for d in [0] + [s for k in range(1, spread + 1) for s in (k, -k)]:
		i = col + d
		if 0 <= i < len(row):
			value = test(row[i].strip())
			if value is not None:
				return value, d != 0
	return None, False


def _system(text):
	"""-> enigma2 system, None (DVB-T/T2: auto), "5g", or the marker "" for a cell that is no system."""
	key = compact(text)
	if key in SYSTEMS:
		return SYSTEMS[key] if SYSTEMS[key] is not None else "auto"
	if key.startswith("5g"):
		return "5g"
	return None


def _area(text):
	return AREAS.get(compact(text))


def edition(name):
	"""The date of the edition from the file name (pozwolenia_ntc_r_2026-12-13.csv), or None."""
	m = EDITION.search(str(name or ""))
	return m.group(1) if m else None


def _left(cell):
	"""The line of a row that is left out, or None without a station or frequency."""
	try:
		khz = round(float(cell("mhz").replace(",", ".")) * 1000)
	except ValueError:
		khz = uhf_frequency(int(cell("channel")) if cell("channel").isdigit() else None)
	name = town(cell("station"))
	return make_line(TERRESTRIAL, COUNTRY, name, any_values(khz, COUNTRY)) if name and khz else None


def parse(data, stats):
	"""data: pozwolenia_ntc_r_<date>.csv (bytes). -> [Line]."""
	rows = list(csv.reader(io.StringIO(_decode(data)), delimiter=";"))
	if not rows:
		raise ValueError("an empty file")
	head = [c.strip() for c in rows[0]]
	missing = [c for c in COLUMNS.values() if c not in head]
	if missing:
		raise ValueError(f"no column(s) {', '.join(missing)} (has the file changed?)")
	col = {k: head.index(v) for k, v in COLUMNS.items()}
	found = defaultdict(set)  # (town, kHz) -> systems
	areas = defaultdict(Counter)
	for row in rows[1:]:
		if not any(c.strip() for c in row):
			continue
		cell = lambda k: row[col[k]].strip() if col[k] < len(row) else ""
		status, mux = cell("status").lower(), cell("mux").lower()
		line = _left(cell)  # for a row that is left out
		if "eksperym" in status or "eksperyment" in mux:
			left_out(stats, "rows left out: experimental licence", "test", line, "an experimental licence", multiplex=clean_name(cell("mux")))
			continue
		if not status.startswith(LICENCES):
			left_out(stats, "rows left out: no licence in force (revocation or other status)", "inactive", line,
				"no licence in force", multiplex=clean_name(cell("mux")))
			continue
		spread = max(1, len(row) - len(head)) if len(row) != len(head) else 1
		system, shifted = _near(row, col["system"], _system, spread)
		if system == "5g" or "5g" in mux:
			left_out(stats, "rows left out: 5G Broadcast", "data", line, "5G Broadcast, no DVB signal", multiplex=clean_name(cell("mux")))
			continue
		if system is None or shifted:
			stats["rows with the system in another column or none"] += 1
		try:
			khz = round(float(cell("mhz").replace(",", ".")) * 1000)
		except ValueError:
			khz = None
		channel = int(cell("channel")) if cell("channel").isdigit() else None
		if not khz or not (174000 <= khz <= 230000 or 470000 <= khz <= 862000):
			khz = uhf_frequency(channel)
		name = town(cell("station"))
		if not name or not khz:
			stats["rows left out: no station or no TV frequency"] += 1
			continue
		found[(name, khz)].add(system if system in (SYSTEM_DVB_T, SYSTEM_DVB_T2) else None)
		area, _ = _near(row, col["area"], _area, spread)
		if area:
			areas[name][area] += 1
	out = []
	for (name, khz), systems in sorted(found.items()):
		system = systems.pop() if len(systems) == 1 else None
		values = terrestrial_values(khz=khz, system=system)
		area = areas[name].most_common(1)[0][0] if areas[name] else None
		out.append(make_line(TERRESTRIAL, COUNTRY, name, values, area=area))
	if not out:
		raise ValueError("no TV licences in the file (has it changed?)")
	return out


FEED = FeedSource("pl-uke", COUNTRY, TERRESTRIAL, "UKE, Wykaz pozwoleń radiowych – stacje telewizyjne (CSV of the "
	"licences in force)", PAGE, PAGE, "csv", 4 * MB, parse, TERMS, ATTRIBUTION, pattern=PATTERN,
	# 162 of its 236 places are local stations with one channel each (a list of licences, dvbgen/official/complete.py).
	# complete (in a test run 9 lines of the open lists in 8 regions left; the official source is the truth); guard baseline
	local_sites="a list of licences in force: most places are local stations with a single channel", complete=True)
