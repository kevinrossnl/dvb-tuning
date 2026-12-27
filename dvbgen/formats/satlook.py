"""EXPERIMENTAL: transponder lists (*.smd) for the satellite meters Satlook Micro of Emitor, one per part of the world.
Format, models, limits and what is not certain: docs/data/formats/satlook.md.

A meter has room for 100 transponders and 5 EasyFind profiles of 6 transponders, so a list of the whole world does not fit. Every
file of REGIONS has the satellites above one part of the world. A file is text, a line per position of the memory:

	 &&<Pos:001>55 41 73 ...    a space, the position (001-105) and 48 bytes in hexadecimal, each with a space after it, CR CR LF

Positions 1 to 100 are transponders (_entry()), 101 to 105 the profiles (_profile()); the version and the date of the list are in
position 101. Only DVB-S: every model takes it, and a DVB-S line is the same for all of them.
"""
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from ..checks import degrees, real_position, split_name
from ..model import MODULATIONS, SYSTEMS
from ..official.common import ascii_text
from . import evidence
from .kaffeine import day
from .packing import pack
from .vdr import ksym

ARCHIVE = "satlook.tar.gz"
LIST = "satellites.txt"
VERSION = "dvbgen"  # at most 8 characters, so not the name of the repository; the meter shows it with the date in Setup > Version


@dataclass(frozen=True)
class Region:
	name: str  # <name>.smd
	title: str
	west: int  # tenths of a degree, west negative; both ends belong to it
	east: int
	bands: tuple = ("Ku", "C")
	scans: bool = False  # the scans of receivers count: most of them come from here
	america: bool = False  # the LNBs of America (_lnb())


REGIONS = (
	Region("europe", "Europe", -300, 450, ("Ku",), scans=True),
	Region("middle-east-africa", "Middle East and Africa", -300, 750),
	Region("asia-pacific", "Asia and the Pacific", 450, 1800),
	Region("americas", "North and South America", -1400, -300, america=True),
)
POSITIONS, PROFILES, PRESETS, PER_SATELLITE = 100, 5, 6, 4  # the meter puts transponder 1 in a preset that is empty
SIZE, FREE = 48, b"\xff" * 48
BANDS = {"Ku": range(10700, 12751), "C": range(3400, 4201)}  # MHz
HIGH_BAND = 11700
IF_RANGE = range(920, 2151)  # MHz, what the meter tunes
SYMBOL_RATES = range(2000, 45001)  # kS/s
FAST = 10000  # kS/s: from here a carrier is easy to find and to align on
LOCK = 5  # MHz: the meter can also lock on a carrier this far from the frequency it was given
FEC = {1: 0, 2: 1, 3: 2, 4: 3, 10: 4, 5: 5}  # fec_inner of the lists: 1/2, 2/3, 3/4, 5/6, 6/7, 7/8
FEC_TEXT = ("1/2", "2/3", "3/4", "5/6", "6/7", "7/8")
MODULATION = (MODULATIONS["auto"], MODULATIONS["QPSK"])
# Number of the LNB type -> local oscillator in the low and the high band (MHz).
UNIVERSAL, LINEAR, CIRCULAR, C_BAND = 1, 7, 10, 13
LNBS = {UNIVERSAL: (9750, 10600), LINEAR: (10750, 10750), CIRCULAR: (11250, 11250), C_BAND: (5150, 5150)}


@dataclass(frozen=True, order=True)
class Entry:
	name: str  # at most 8 characters
	frequency: int  # MHz
	symbol_rate: int  # kS/s
	vertical: int  # 1: vertical or right, 13 V; 0: horizontal or left, 18 V
	fec: int  # index in FEC_TEXT
	lnb: int  # key of LNBS

	@property
	def high(self):
		"""1 with the 22 kHz tone: the high band of a universal LNB."""
		return int(self.lnb == UNIVERSAL and self.frequency >= HIGH_BAND)

	@property
	def intermediate(self):
		return abs(self.frequency - LNBS[self.lnb][self.high])


# --- the file -------------------------------------------------------------------------------------------------------------
def _entry(e):
	rate = (e.symbol_rate * 1024 + 500) // 1000
	if len(e.name) > 8 or e.intermediate not in IF_RANGE or e.symbol_rate not in SYMBOL_RATES or e.fec not in range(len(FEC_TEXT)):
		raise ValueError(f"{e} does not fit")
	out = bytearray(FREE)
	out[0] = 0x55  # DVB
	out[1:10] = e.name.encode("ascii").ljust(9, b"\0")
	out[11:13] = e.intermediate.to_bytes(2, "big")
	out[13:16] = 1 - e.vertical, e.high, e.fec
	out[16:18] = rate.to_bytes(2, "big")
	out[22] = e.lnb
	out[23:25] = e.frequency.to_bytes(2, "big")
	return bytes(out)


def _read_entry(data):
	return Entry(data[1:10].split(b"\0")[0].decode("ascii"), int.from_bytes(data[23:25], "big"),
		(int.from_bytes(data[16:18], "big") * 1000 + 512) // 1024, 1 - data[13], data[15], data[22])


def _profile(name, presets):
	if len(name) > 8 or len(presets) > PRESETS or any(p not in range(1, POSITIONS) for p in presets):
		raise ValueError(f"profile {name!r} does not fit")
	out = bytearray(FREE)
	out[0:9] = name.encode("ascii").ljust(9, b"\0")
	out[9:9 + len(presets)] = bytes(presets)
	return out


def smd(entries, profiles, date):
	"""The text of a file. entries: [Entry]; profiles: [(name, [position in the memory])]; date: YYYYMMDD."""
	if len(entries) > POSITIONS or len(profiles) > PROFILES or not re.fullmatch(r"\d{8}", date):
		raise ValueError(f"{len(entries)} transponders, {len(profiles)} profiles or the date {date!r} do not fit")
	lines = [_entry(e) for e in entries] + [FREE] * (POSITIONS - len(entries))
	named = [_profile(*p) for p in profiles] + [_profile("", ()) for _ in range(PROFILES - len(profiles))]
	named[0][16:32] = VERSION.encode("ascii").ljust(8, b"\0") + date.encode("ascii")
	lines += [bytes(p) for p in named]
	return "".join(f" &&<Pos:{n:03d}>" + "".join(f"{b:02X} " for b in line) + "\r\r\n" for n, line in enumerate(lines, 1))


LINE = re.compile(r" &&<Pos:(\d{3})>((?:[0-9A-F]{2} ){48})\r\r\n")


def read(text):
	"""(entries, profiles, date) of a file of this module, as smd() takes them. ValueError when a byte is not as it writes it."""
	data = [bytes.fromhex(m.group(2)) for m in LINE.finditer(text)]
	if len(data) != POSITIONS + PROFILES:
		raise ValueError(f"{len(data)} positions instead of {POSITIONS + PROFILES}")
	try:
		entries = [_read_entry(d) for d in data[:POSITIONS] if d != FREE]
		profiles = [(d[:9].split(b"\0")[0].decode("ascii"), [p for p in d[9:9 + PRESETS] if p != 0xFF]) for d in data[POSITIONS:]]
		profiles, date = [p for p in profiles if p != ("", [])], data[POSITIONS][24:32].decode("ascii")
		same = smd(entries, profiles, date) == text
	except (KeyError, OverflowError, UnicodeError) as e:
		raise ValueError(f"not readable ({e!r})") from e
	if not same:
		raise ValueError("a position, a value or a constant is wrong")
	if any(p > len(entries) for _, presets in profiles for p in presets):
		raise ValueError("a profile names an empty position")
	return entries, profiles, date


# --- the lists: what comes in -----------------------------------------------------------------------------------------------
@dataclass
class Orbit:
	"""The satellites of one orbital position in one band."""
	tenths: int
	band: str
	name: str
	size: int  # transponders of any kind: how much there is to receive
	lines: list  # (MHz, kS/s, polarization, fec, Evidence), DVB-S the meter can take
	signals: list  # (MHz, polarization) of every DVB-S carrier: what the meter could lock on


def _why_not(tp, key):
	"""Why the meter can not take a line, or None."""
	if tp.system != SYSTEMS["DVB-S"]:
		return "DVB-S2"
	if tp.modulation not in MODULATION:
		return "modulation"
	if key[1] not in SYMBOL_RATES:
		return "symbol rate"
	return None if tp.fec_inner in FEC else "FEC"


def _same(a, b):
	"""One signal for the meter: the same LNB voltage, at most 3 MHz and 2 % of the symbol rate apart."""
	return a[2] % 2 == b[2] % 2 and abs(a[0] - b[0]) <= 3 and abs(a[1] - b[1]) <= max(50, b[1] // 50)


def orbits(satellites, known=None):
	"""-> ([Orbit] from west to east, {reason: transponders left out})."""
	found, left = {}, Counter()
	for sat in satellites:
		tenths, name = real_position(sat), split_name(sat.name)[2]
		for tp in sat.transponders:
			key = (tp.frequency + 500) // 1000, ksym(tp.symbol_rate), tp.polarization, FEC.get(tp.fec_inner), (known or {}).get(evidence.key(sat, tp), evidence.NONE)
			band = next((b for b, mhz in BANDS.items() if key[0] in mhz), None)
			if band is None:
				continue
			orbit = found.setdefault((tenths, band), Orbit(tenths, band, name, 0, [], []))
			orbit.size += 1
			if tp.system == SYSTEMS["DVB-S"]:
				orbit.signals.append((key[0], key[2]))
			why = _why_not(tp, key) or ("duplicate" if any(_same(key, old) for old in orbit.lines) else None)
			if why:
				left[why] += 1
			else:
				orbit.lines.append(key)
	return [o for _, o in sorted(found.items())], left


def place(tenths):
	"""'19E' for 19.2E, '23E' for 23.5E, '5E' for 4.8E: the position as names of satellites have it."""
	return f"{(abs(tenths) + 4) // 10}{'W' if tenths < 0 else 'E'}"


def short_name(orbit):
	"""'Astra19E', 'SES4 22W', 'SES4C22W' (C band), 'Niles 7W': what fits of the first name, and the position."""
	name = re.sub(r"[^0-9A-Za-z]", "", ascii_text(re.split(r"[/&]", orbit.name)[0]))
	where = ("C" if orbit.band == "C" else "") + place(orbit.tenths).rjust(3)
	return name[:8 - len(where)].ljust(8 - len(where)) + where


def _lnb(region, band, polarization):
	if band == "C":
		return C_BAND
	if not region.america:
		return UNIVERSAL
	return CIRCULAR if polarization >= 2 else LINEAR


@dataclass(frozen=True)
class Pick:
	entry: Entry
	also: tuple  # tenths of a degree of the other satellites the meter could lock on with this entry


class Rivals:
	"""The DVB-S carriers above a region, to see which transponder is only on one satellite. The symbol rate does not count: the
	meter finds that by itself. DVB-S2 does not count either: the Micro+ and the G2 can not lock on it."""

	def __init__(self, region, found):
		self.at = defaultdict(set)
		self.region = region
		for orbit in _above(region, found):
			for mhz, polarization in orbit.signals:
				for near in range(mhz - LOCK, mhz + LOCK + 1):
					self.at[near, polarization % 2, _lnb(region, orbit.band, polarization)].add(orbit.tenths)

	def of(self, orbit, entry):
		return tuple(sorted(self.at[entry.frequency, entry.vertical, entry.lnb] - {orbit.tenths}))


def _above(region, found):
	return [o for o in found if region.west <= o.tenths <= region.east and o.band in region.bands]


def _picks(region, orbit, rivals):
	"""Up to PER_SATELLITE entries of a satellite, the best first:

	1. a fast carrier: easy to find;
	2. one that no other satellite has: a lock then says that this is the satellite;
	3. one of every combination of band and voltage before a second one: together they test the whole installation;
	4. one a receiver found (only where the scans come from), then the one most sources have, then one with channels: it is really
	   there, and it stays;
	5. the nearest to the middle of the band, so that the same lists always give the same choice."""
	groups, middle = defaultdict(list), (IF_RANGE[0] + IF_RANGE[-1]) // 2
	for mhz, rate, polarization, fec, known in orbit.lines:
		entry = Entry(short_name(orbit), mhz, rate, polarization % 2, fec, _lnb(region, orbit.band, polarization))
		if entry.intermediate in IF_RANGE:
			also = rivals.of(orbit, entry)
			quality = not (known.scanned and region.scans), -known.sources, not known.channels, abs(entry.intermediate - middle)
			groups[entry.high, -entry.vertical].append((rate < FAST, bool(also), quality, entry, also))
	ranked = [(slow, shared, n, quality, entry, also) for group in groups.values()
		for n, (slow, shared, quality, entry, also) in enumerate(sorted(group))]
	return [Pick(entry, also) for *_, entry, also in sorted(ranked)][:PER_SATELLITE]


def choose(region, found):
	"""-> [(Orbit, [Pick])] from west to east: every satellite of the region gets one transponder, then every one a second, and so
	on until the memory is full. The satellites with the most transponders go first."""
	rivals = Rivals(region, found)
	here = [(o, _picks(region, o, rivals)) for o in _above(region, found)]
	order = sorted((x for x in here if x[1]), key=lambda x: (-x[0].size, x[0].tenths, x[0].band))
	turns = [i for n in range(PER_SATELLITE) for i, (_, picks) in enumerate(order) if n < len(picks)][:POSITIONS]
	count = Counter(turns)
	return sorted(((o, sorted(picks[:count[i]], key=lambda p: (p.entry.frequency, p.entry.vertical)))
		for i, (o, picks) in enumerate(order) if count[i]), key=lambda x: (x[0].tenths, x[0].band))


def _span(orbits_):
	"""'13E-28E' -> '13-28E', '5W-9E': at most 8 characters."""
	first, last = place(orbits_[0].tenths), place(orbits_[-1].tenths)
	if first == last:
		return first
	return f"{first[:-1] if first[-1] == last[-1] else first}-{last}"


def profiles(taken):
	"""The EasyFind profiles: the satellites from west to east in parts, and of every part the six with the most transponders. A
	preset is a transponder no other satellite has when there is one, and never the last position (a preset is 1 to 99). The last
	preset fills up what is left."""
	presets, at = [], 1
	for orbit, picks in taken:
		can = [(bool(p.also), p.entry.symbol_rate < FAST, n) for n, p in enumerate(picks, at) if n < POSITIONS]
		at += len(picks)
		if can:
			presets.append((orbit, min(can)[-1]))
	out = []
	for part in _parts(presets):
		best = sorted(sorted(part, key=lambda x: (-x[0].size, x[0].tenths))[:PRESETS], key=lambda x: x[1])
		places = [at for _, at in best]
		out.append((_span([o for o, _ in best]), places + places[-1:] * (PRESETS - len(places))))
	return out


def _parts(presets):
	"""At most PROFILES parts, from west to east. When they have room for all satellites, every part is full and neighbours can have a
	satellite in common."""
	count = min(PROFILES, -(-len(presets) // PRESETS))
	if len(presets) > PROFILES * PRESETS:
		return [presets[n * len(presets) // count:(n + 1) * len(presets) // count] for n in range(count)]
	starts = [n * (len(presets) - PRESETS) // (count - 1) for n in range(count)] if count > 1 else [0] * count
	return [presets[at:at + PRESETS] for at in starts]


def _text(region, taken, chosen):
	rows = [(orbit, pick) for orbit, picks in taken for pick in picks]
	lines = [f"{region.title}: {region.name}.smd, {degrees(region.west)} to {degrees(region.east)}, {len(taken)} satellites, {len(rows)} transponders,",
		f"{sum(not p.also for _, p in rows)} of them on one satellite only", ""]
	for at, (orbit, pick) in enumerate(rows, 1):
		e, also = pick.entry, f"  also: {', '.join(map(degrees, pick.also))}" if pick.also else ""
		lines.append(f"  {at:>3}  {e.name:<8}  {degrees(orbit.tenths):>7}  {e.frequency:>5} {'V' if e.vertical else 'H'}  {e.symbol_rate:>5}  "
			f"{FEC_TEXT[e.fec]}  {orbit.name}{also}")
	return "\n".join([*lines, "", *(f"  EasyFind {name}: positions {', '.join(map(str, presets))}" for name, presets in chosen)]) + "\n"


LIST_HEAD = """Position in the memory, name, orbital position, MHz, polarization (H also for left, V also for right), kS/s, FEC, satellites.

"also": the meter can lock on these satellites too with the same settings. So a lock there does not prove that the dish points to the
right one: look at the name and the orbital position the meter shows. All others are on one satellite only, as far as the lists know.

"""


def export(satellites, header=None, known=None):
	"""-> ({file name: text}, {reason: transponders left out}); without any transponder only the README. known: the evidence per
	transponder (dvbgen/formats/evidence.py)."""
	found, left = orbits(satellites, known)
	files, texts, date = {"README.md": README}, [], day(header).replace("-", "")
	for region in REGIONS:
		taken = choose(region, found)
		if taken:
			chosen = profiles(taken)
			files[f"{region.name}.smd"] = smd([p.entry for _, picks in taken for p in picks], chosen, date)
			texts.append(_text(region, taken, chosen))
	if texts:
		files[LIST] = LIST_HEAD + "\n".join(texts)
	return files, dict(left)


WARNING = """## EXPERIMENTAL: read this first

- **For the Satlook Micro+, Micro G2 and Micro HD of Emitor only.** Emitor describes one file for these three. Tested on
  one Micro G2 with firmware smG2HD-125-EU: the list loads and comes back the same, and the meter found
  Astra 19.2E and 28.2E with it. No other model was tried.
- **It does not fit the Satlook Lite, the Satlook Digital NIT, the Satlook Color HD or a Combolook.** The Satlook Micro HD Color is
  not known.
- **It replaces all 100 transponders and the 5 EasyFind profiles of the meter.** So make a backup first, and keep it.
- Use a full battery or the charger, and do not pull out the cable while it sends.
- You use it at your own risk. This project gives no guarantee.
- It is not made, checked or endorsed by Emitor.
"""

README = f"""# Transponder lists for the Satlook Micro

{WARNING}
## Which file

The meter has room for 100 transponders, so there is one file per part of the world. Take the one for the place where you stand.

| File | For | Orbital positions | Bands |
|---|---|---|---|
""" + "".join(f"| `{r.name}.smd` | {r.title} | {degrees(r.west)} to {degrees(r.east)} | {' and '.join(r.bands)} |\n" for r in REGIONS) + f"""
`{LIST}` says what is in every file. `{ARCHIVE}` has all files in one download.

## Load it

1. Connect the RS232 cable to the meter and the computer. Turn the meter on, and leave it in the menu.
2. Start the program Emitor Editor of the [manufacturer](https://www.emitor.se/emitor_support_sd1.htm).
3. Make a backup: `Load from Satlook`, then `Save`. Not `Save Text File`: the meter can not read that back.
4. Open the file of your part of the world, and choose `Send to Satlook`. Wait for `Send Complete`.

To go back, open your backup and send it in the same way.

## What is in it

- **Only DVB-S.** The Micro+ and the G2 can not receive DVB-S2.
- At most {PER_SATELLITE} transponders per satellite. Every satellite gets one before another gets a second.
- **Preferably transponders that are on one satellite only**, so that a lock tells you that the dish points to the right one. Where that
  is not possible, `{LIST}` names the other satellites after "also". Then look at the name and the orbital position the meter shows.
- The names end with the orbital position: `Astra19E`. A `C` before it is C band: `SES4C22W`.
- Five EasyFind profiles of six satellites, from west to east, with the names of their part of the sky: `13-28E`.
- **A satellite in the list is not always one you can receive.** Many beams cover only a part of the region.
- LNB: universal for Ku band and 5150 MHz for C band. In `americas.smd` Ku band has 10750 MHz, and 11250 MHz for circular
  polarization. Is yours another one? Then change the LNB type in the meter.
- Left out: transponders that only the channel list HansSettings knows. Its licence, CC BY-NC 4.0, does not allow free reuse.

More help: `docs/users/satlook.md` of the main branch; the format: `docs/data/formats/satlook.md`. Licence of these files:
GPL-2.0-or-later, the same terms as satellites.xml (see the README of the branch).
"""


# --- the check ----------------------------------------------------------------------------------------------------------
def validate_folder(directory):
	"""read() for every .smd file, and satellites.txt next to them; another file is a problem. -> (files checked, problems)."""
	names = sorted(os.listdir(directory))
	lists = [n for n in names if n in {f"{r.name}.smd" for r in REGIONS}]
	problems = [f"{n}: not a file of the Satlook folder" for n in names if n not in (*lists, LIST, "README.md", "SHA256SUMS", ARCHIVE)]
	if bool(lists) != (LIST in names):
		problems.append(f"the lists and {LIST} belong together")
	for name in lists:
		try:
			with open(os.path.join(directory, name), encoding="ascii", newline="") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
				if not read(f.read())[0]:
					problems.append(f"{name}: no transponders")
		except ValueError as e:
			problems.append(f"{name}: {e}")
	return len(lists), problems


def archive(directory):
	"""directory/satlook.tar.gz with the other files under satlook/. -> its path."""
	return pack(directory, "satlook", ARCHIVE)
