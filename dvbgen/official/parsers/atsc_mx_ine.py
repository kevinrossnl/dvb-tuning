"""Mexico, ATSC: the television stations of the national catalogue of INE, as one list per state of the channels received there
(dvbgen/official/stationlists.py).

The electoral institute INE keeps the "Catálogo Nacional de estaciones de radio y canales de televisión": every station that must
broadcast the time of the State. PAGE links it as an XLSX file per year, made anew after the monthly updates, each time under another
name. The file is refused to a program (HTTP 403), so the maintainers deliver the feed, made from the newest
catalogue (FEED.maintainers).

The catalogue has a sheet per state with every station that is seen or heard there ("Emisoras que se ven y escuchan en la entidad"), also those
of its neighbours; so a station is on several sheets, and it counts for each of these states. The state a station is in ("Estado /
Domiciliada") only tells stations apart. A sheet that is not of a state, such as those of the two metropolitan areas (ZMLL, ZMVM), makes no
list: its stations must all be on the sheet of a state too, else the file is refused. The columns are found by their names: that one, "Medio", "Siglas", "Frecuencia / Canal" and "Frecuencia / Canal Virtual" (the monthly reports of INE say "Entidad" for the first).
The channel is the physical one, on which a station transmits; the virtual one is only what a receiver shows, and is not used.

- In the lists: digital stations (call sign with -TDT), every channel once per state. A station with several programmes has a row for each: the
  first one with its channel (35), the others with a number behind it (35.2). Such a number only counts next to the row of the first one, else it
  may be a virtual channel in the wrong column.
- Not in the lists, kept in the feed with a status: analogue stations (call sign with -TV), stations the file calls ATSC 3.0, and
  channels outside the plan of the country (curated/atsc/plan.json).
- No sign that a station is off the air and no transmitter site is read: a list is for a whole state, and no place receives all of it.
- The names of the licence holders are not read.
- What is taken and what is not: docs/sources/atsc-notes.md.

Nothing is guessed: ValueError, and the feed of before stays, without one table with these columns, for a state that is not one of
the 32, for a station that is only on a sheet of no state, when television is missing in more than two states, or when more than 2 % of the television stations can not be read.
"""
import io
import re
import zipfile
from xml.etree import ElementTree as ET

from ...model import ATSC
from ..common import MB, FeedSource, ascii_text, left_out, xlsx_sheets
from ..stationlists import MEXICO

COUNTRY = "MX"
PAGE = "https://www.ine.mx/actores-politicos/administracion-tiempos-estado/catalogo-medios-aprobados/"
# plain(heading) -> what the column is; of two names for the channel the first one that is there counts
CHANNEL = ("canal fisico", "frecuencia canal fisico", "frecuencia canal", "canal")
STATE = ("estado domiciliada", "entidad", "entidad federativa", "estado")
VIRTUAL = ("frecuencia canal virtual", "canal virtual")
CALL, MEDIUM = ("siglas",), ("medio",)
HEAD_ROWS = 30  # the heading is in the first rows of a sheet, below its title
CALL_SIGN = re.compile(r"X[EH][A-Z0-9]{1,8}-?(TDT|TV)")
NEXT_SYSTEM = re.compile(r"\batsc 3\b|\bnextgen\b")
MIN_STATES = 30  # of 32
MAX_UNREADABLE = 0.02
# other names for a state, as plain() leaves them
ALIASES = {"distrito federal": "CMX", "ciudad de mexico": "CMX", "mexico": "MEX", "estado de mexico": "MEX", "coahuila de zaragoza": "COA",
	"michoacan de ocampo": "MIC", "veracruz de ignacio de la llave": "VER", "queretaro de arteaga": "QUE"}


def plain(text):
	"""Lower case without accents, everything else than letters and digits as one space."""
	return re.sub(r"[^a-z0-9]+", " ", ascii_text(text).lower()).strip()


STATES = {**{plain(name): code for code, name in MEXICO.areas.items() if code not in ("CMX", "MEX")}, **ALIASES}


def _columns(row):
	"""{what: column} of a heading, or None when the row is none."""
	names = [plain(x) for x in row]
	found = {}
	for what, wanted in (("state", STATE), ("call", CALL), ("channel", CHANNEL), ("virtual", VIRTUAL), ("medium", MEDIUM)):
		there = [n for n in wanted if n in names]
		if there:
			if names.count(there[0]) > 1:
				raise ValueError(f"the column {there[0]!r} is there twice")
			found[what] = names.index(there[0])
	return found if {"state", "call", "channel", "virtual"} <= set(found) else None


def _television(row):
	return any(CALL_SIGN.fullmatch(x.strip().upper()) for x in row)


def _rows(data):
	"""[(name of the sheet, {what: cell}, text of the row)] below the heading of every sheet; ValueError for a sheet with stations but without the heading."""
	try:
		sheets = xlsx_sheets(io.BytesIO(data))
	except (zipfile.BadZipFile, KeyError, IndexError, ET.ParseError, AttributeError) as e:
		raise ValueError(f"not a workbook that can be read ({type(e).__name__})") from None
	out = []
	for name, rows in sheets.items():
		at, columns = next(((i, c) for i, c in enumerate(map(_columns, rows[:HEAD_ROWS])) if c), (None, None))
		if columns is None:
			if any(_television(r) for r in rows):
				raise ValueError(f"sheet {name[:40]!r} has television stations but not the columns Entidad, Siglas, Frecuencia / Canal and "
					"Frecuencia / Canal Virtual")
			continue
		for row in rows[at + 1:]:
			out.append((name, {what: row[i].strip() if i < len(row) else "" for what, i in columns.items()}, plain(" ".join(row))))
	return out


def _station(cells):
	"""(state, call sign, channel, whether it is a further programme, whether it is analogue) of a row, None for a row that is not
	television; ValueError for one that can not be read."""
	name = cells["call"].upper().replace(" ", "")
	call = CALL_SIGN.fullmatch(name)
	medium = plain(cells.get("medium", ""))
	television = medium.startswith(("tele", "tv", "tdt")) if medium else bool(call)
	if not television and not call:
		return None
	number = re.fullmatch(r"(\d{1,2})(?:\.(\d+))?", cells["channel"])
	if not television or not call or not number or not cells["state"]:
		raise ValueError("a television row without a call sign, a physical channel or a state")
	return cells["state"], name, int(number.group(1)), bool((number.group(2) or "").strip("0")), call.group(1) == "TV"


def parse(data, stats):
	"""data: the XLSX file (bytes). -> [Line], one per channel and state."""
	stations, first, unreadable = {}, set(), set()  # a station is on the sheet of every state that sees it: once here
	seen, others = {}, {}  # state, or name of a sheet that is of none -> the stations on it
	for sheet, cells, text in _rows(data):
		try:
			found = _station(cells)
		except ValueError:
			unreadable.add(tuple(sorted(cells.items())))
			continue
		if found:
			name, call, channel, further, analogue = found
			state = STATES.get(plain(name))
			if state is None:
				raise ValueError(f"{name[:40]!r} is not a state of Mexico")
			status = "analogue" if analogue else "unsupported" if NEXT_SYSTEM.search(text) else None
			stations[state, call, channel] = stations.get((state, call, channel)) or status
			if not further:
				first.add((state, call, channel))
			area = STATES.get(plain(sheet))
			(seen if area else others).setdefault(area or sheet, set()).add((state, call, channel))
	unreadable |= set(stations) - first
	total = len(first) + len(unreadable)
	if unreadable:
		stats["television stations left out: no call sign, physical channel or state that can be read"] += len(unreadable)
	if len(unreadable) > MAX_UNREADABLE * total:
		raise ValueError(f"{len(unreadable)} of {total} television stations can not be read")
	in_a_state = set().union(*seen.values())
	for sheet, there in sorted(others.items()):
		only = sorted(call for _, call, _ in there - in_a_state)
		if only:
			raise ValueError(f"sheet {sheet[:40]!r} is not of a state and has stations that are on no sheet of a state: {', '.join(only[:5])}")
	usable, out, rest = set(MEXICO.channels()), {}, {}
	for area, there in sorted(seen.items()):
		for station in sorted(there & first):
			_, call, channel = station
			status = stations[station] if channel in usable else "implausible"
			if status is None:
				out[area, channel] = MEXICO.line(area, channel)
			else:
				rest.setdefault((area, channel, status), call)
	missing = sorted(set(MEXICO.areas) - {state for state, _ in out})
	if len(MEXICO.areas) - len(missing) < MIN_STATES:
		raise ValueError(f"no digital television in {len(missing)} of {len(MEXICO.areas)} states: not the whole catalogue")
	notes = {"analogue": "analogue station (NTSC)", "unsupported": "ATSC 3.0", "implausible": "a channel outside the television band of the country"}
	for (state, channel, status), call in sorted(rest.items()):
		if (state, channel) in out:
			continue  # a digital station that is received there is on it too
		try:
			line = MEXICO.line(state, channel)
		except ValueError:
			line = None  # no television channel at all
		left_out(stats, f"channels left out: {notes[status]}", status, line, notes[status], station=call)
	return [line for _, line in sorted(out.items())]


FEED = FeedSource("mx-ine", COUNTRY, ATSC, "INE, national catalogue of radio stations and television channels (XLSX)", PAGE, PAGE, "xlsx", 20 * MB,
	parse, "no licence stated with the catalogue; only facts are taken", "Source: Instituto Nacional Electoral (INE), Mexico, Catalogo Nacional de "
	"estaciones de radio y canales de television (ine.mx)", maintainers=True)
