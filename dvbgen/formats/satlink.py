"""EXPERIMENTAL: the Ku band satellites of a run as user_db.bin, the "User DB" of the satellite meter Satlink ST-6986.
Format, limits and what is not certain: docs/data/formats/satlink.md.

The file replaces the whole database of the meter, so it is complete in itself: the two records for DVB-T and DVB-C, the
satellites with a universal LNB and their transponders, and no channels. Numbers are little endian:

	header (64 bytes)   *^_^*DB(^o^), the length of what follows, size and number of the satellite, transponder and channel
	                    records, 8 zeros, the CRC-32/MPEG-2 of the rest, 12 zeros
	per satellite       its record (68 bytes), the number of transponders, and per transponder its record (40 bytes) and
	                    the number of its channels (0)

The same kind of file is used by receivers and meters of other makes, with other record sizes: a file for one model does not
fit another. "python3 -m dvbgen.formats.satlink BACKUP" says whether a backup has the sizes above. It changes nothing.

Satellites and transponders share one row of numbers, in the order of the file. Every value is one of the lists, a count,
or a constant below. The meter was seen to hold 89 satellite and 1669 transponder records; more is not known to fit, so
the satellites nearest to 10 degrees east come first. satellites.txt says what came in and what did not.
"""
import os
import re
import struct
import sys
from dataclasses import dataclass

from ..checks import degrees, real_position, split_name
from ..model import MODULATIONS, SYSTEMS
from ..official.common import ascii_text
from .packing import pack
from .vdr import ksym, scrambled

ARCHIVE = "satlink.tar.gz"
FILE = "user_db.bin"
LIST = "satellites.txt"
MAGIC = b"*^_^*DB(^o^)"
HEADER = struct.Struct("<12s7I8xI12x")
COUNT = struct.Struct("<I")


@dataclass(frozen=True)
class Model:
	"""What differs per model: the records, and the most it was seen to hold."""
	satellite: struct.Struct  # number, tone and DiSEqC (0: off), position and LNB type, high LNB, low LNB, kind, name
	transponder: struct.Struct  # MHz, kS/s, polarization, number, band, number of the satellite
	channel_size: int
	max_satellites: int  # records, with those of DVB-T and DVB-C
	max_transponders: int
	max_per_satellite: int
	max_name: int

	@property
	def sizes(self):
		return self.satellite.size, self.transponder.size, self.channel_size


# The only one, as the only one that was tested on a device.
MODEL = Model(struct.Struct("<HHIHHI52s"), struct.Struct("<HxxIxBHxBH24x"), 200, 89, 1669, 96, 16)
LOW_LNB, HIGH_LNB, HIGH_BAND = 9750, 10600, 11700  # MHz
FREQUENCIES = range(10700, 12751)  # MHz
SYMBOL_RATES = range(2000, 45001)  # kS/s, from the manual, as the modulations: it names no 32APSK, multistream or T2MI
MODULATION = {SYSTEMS["DVB-S"]: (MODULATIONS["auto"], MODULATIONS["QPSK"]),
	SYSTEMS["DVB-S2"]: tuple(MODULATIONS[m] for m in ("QPSK", "8PSK", "16APSK"))}
VERTICAL, WEST, POSITION_BIT, TWO_BANDS = 0x40, 0x8000, 15, 1 << 11
SATELLITE_KIND = 1210 << 5  # the same in every satellite record; probably the first Unicable frequency (1210 MHz)
# The first two records of every database of the meter, also of an empty one: name, position (1/100 degree), LNB, kind.
FIXED = (("DVB-T/T2", 0, 5150, 0x01800000), ("DVB-C", 911, 5150, 0x02000000))
NEAREST = 100  # tenths of a degree east: the satellites nearest to it come first


def _crc_table():
	out = []
	for value in range(256):
		value <<= 24
		for _ in range(8):
			value = (value << 1 ^ (0x04C11DB7 if value & 0x80000000 else 0)) & 0xFFFFFFFF
		out.append(value)
	return out


CRC_TABLE = _crc_table()


def checksum(data):
	"""CRC-32/MPEG-2."""
	crc = 0xFFFFFFFF
	for byte in data:
		crc = (crc << 8 & 0xFFFFFFFF) ^ CRC_TABLE[crc >> 24 ^ byte]
	return crc


# --- the lists: what comes in ---------------------------------------------------------------------------------------------
def transponder(tp):
	"""-> ((MHz, kS/s, vertical), why the meter can not take it or None). Left is written as H and right as V: the same LNB
	voltage, as in the lists of the meter."""
	key = ((tp.frequency + 500) // 1000, ksym(tp.symbol_rate), tp.polarization % 2)
	if tp.t2mi_plp_id is not None or tp.t2mi_pid is not None:
		return key, "T2MI"
	if scrambled(tp):
		return key, "scrambled"
	if tp.is_id is not None and tp.is_id >= 0:
		return key, "multistream"
	if tp.modulation not in MODULATION[tp.system]:
		return key, "modulation"
	return key, None if key[1] in SYMBOL_RATES else "symbol rate"


def _same(a, b):
	"""One signal for the meter: the same polarization, at most 3 MHz and 2 % of the symbol rate apart."""
	return a[2] == b[2] and abs(a[0] - b[0]) <= 3 and abs(a[1] - b[1]) <= max(50, b[1] // 50)


def _transponders(tps, left):
	"""The sorted keys of the transponders of one position; what does not come in is counted in left."""
	found = []  # [key, why not]
	for tp in tps:
		key, why = transponder(tp)
		if key[0] not in FREQUENCIES:
			continue  # another band
		old = next((o for o in found if _same(key, o[0])), None)
		if old is None:
			found.append([key, why])
		else:
			left["duplicate"] = left.get("duplicate", 0) + 1
			if old[1] and not why:
				old[:] = key, None
	for _, why in found:
		if why:
			left[why] = left.get(why, 0) + 1
	return sorted(key for key, why in found if not why)


def short_name(name):
	"""'Thor 5/6/7 & Intelsat 10-02' -> 'Thor 5/6/7': ASCII, at most MODEL.max_name characters, whole words."""
	name = re.sub(r"\s+", " ", re.sub(r"[^ -~]", " ", ascii_text(name))).strip()
	for mark in (" & ", "/", " "):
		while len(name) > MODEL.max_name and mark in name:
			name = name.rsplit(mark, 1)[0]
	return name[:MODEL.max_name].strip()


def _own_name(name, tenths, taken):
	"""A name no other satellite of the file has: with its position when it has none or another has it already."""
	if not name or name in taken:
		label = degrees(tenths)
		name = f"{name[:MODEL.max_name - len(label) - 1].strip()} {label}".strip()
	taken.add(name)
	return name


def choose(positions):
	"""positions: {tenths: (name, keys)}. -> ({the same, that come in}, {tenths: why not}). A satellite comes in whole or
	not at all."""
	taken, out = {}, {}
	for tenths in sorted(positions, key=lambda p: (abs(p - NEAREST), p)):
		keys = positions[tenths][1]
		if not keys:
			out[tenths] = "no transponder the meter can take"
		elif len(keys) > MODEL.max_per_satellite:
			out[tenths] = f"more than {MODEL.max_per_satellite} transponders"
		elif len(taken) + len(FIXED) == MODEL.max_satellites or sum(len(k) for _, k in taken.values()) + len(keys) > MODEL.max_transponders:
			out[tenths] = "no room"
		else:
			taken[tenths] = positions[tenths]
	return dict(sorted(taken.items())), out


# --- the file -------------------------------------------------------------------------------------------------------------
def _satellite(number, name, position, lnb, kind):
	"""position: 1/100 degree, west negative. lnb: (low, high) MHz."""
	value = abs(position) | (WEST if position < 0 else 0)
	return MODEL.satellite.pack(number, 0, value << POSITION_BIT | (TWO_BANDS if lnb[0] != lnb[1] else 0), lnb[1], lnb[0], kind,
		name.encode("ascii").decode().encode("utf-16-le"))


def database(satellites):
	"""user_db.bin for [(name, position in 1/100 degree, [(MHz, kS/s, vertical)])]."""
	records = [(name, position, (lnb, lnb), kind, ()) for name, position, lnb, kind in FIXED]
	records += [(name, position, (LOW_LNB, HIGH_LNB), SATELLITE_KIND, keys) for name, position, keys in satellites]
	total = sum(len(r[-1]) for r in records)
	if len(records) > MODEL.max_satellites or total > MODEL.max_transponders:
		raise ValueError(f"{len(records)} satellites and {total} transponders are too many")
	body, number = bytearray(), 0
	for name, position, lnb, kind, keys in records:
		if len(name) > MODEL.max_name or len(keys) > MODEL.max_per_satellite or abs(position) > 18000:
			raise ValueError(f"{name!r} does not fit")
		above = number
		body += _satellite(above, name, position, lnb, kind) + COUNT.pack(len(keys))
		number += 1
		for frequency, symbol_rate, vertical in keys:
			if frequency not in FREQUENCIES or symbol_rate not in SYMBOL_RATES:
				raise ValueError(f"{name}: {frequency} MHz, {symbol_rate} kS/s does not fit")
			body += MODEL.transponder.pack(frequency, symbol_rate, VERTICAL if vertical else 0, number,
				2 if frequency >= HIGH_BAND else 0, above) + COUNT.pack(0)
			number += 1
	return HEADER.pack(MAGIC, len(body), MODEL.satellite.size, len(records), MODEL.transponder.size, total, MODEL.channel_size, 0,
		checksum(body)) + bytes(body)


def read(data):
	"""The satellites of a file of this module, as database() takes them. ValueError when a byte is not as it writes it."""
	try:
		if not data.startswith(MAGIC):
			raise ValueError("does not start as a User DB")
		at, out = HEADER.size, []
		for _ in range(HEADER.unpack_from(data)[3]):
			_, _, bands, _, _, _, name = MODEL.satellite.unpack_from(data, at)
			(count,), at = COUNT.unpack_from(data, at + MODEL.satellite.size), at + MODEL.satellite.size + COUNT.size
			value, keys = bands >> POSITION_BIT, []
			for _ in range(count):
				frequency, symbol_rate, polarization, *_ = MODEL.transponder.unpack_from(data, at)
				keys.append((frequency, symbol_rate, polarization // VERTICAL))
				at += MODEL.transponder.size + COUNT.size
			out.append((name.decode("utf-16-le").rstrip("\0"), (value & ~WEST) * (-1 if value & WEST else 1), keys))
		if database(out[len(FIXED):]) != data:
			raise ValueError("a count, a number, the checksum or a constant is wrong")
	except (struct.error, UnicodeError) as e:
		raise ValueError(f"not readable ({e})") from e
	return out[len(FIXED):]


def _list(taken, out, positions, left):
	"""satellites.txt."""
	def line(tenths, text):
		name, keys = positions[tenths]
		return f"{degrees(tenths):>7}  {name:<{MODEL.max_name}}  {len(keys):>3}{text}"

	lines = [f"Satellites in {FILE}, from west to east, with their number of transponders:", "", *(line(t, "") for t in taken)]
	if out:
		lines += ["", "Satellites left out, with the number of transponders the meter can take:", "",
			*(line(t, f"  {out[t]}") for t in sorted(out))]
	if left:
		lines += ["", "Transponders left out: " + ", ".join(f"{n} {why}" for why, n in sorted(left.items()))]
	return "\n".join(lines) + "\n"


def export(satellites):
	"""-> ({file name: text or bytes}, {reason: transponders left out}); without any transponder only the README."""
	groups, left, positions, names = {}, {}, {}, set()
	for sat in satellites:
		tps = [tp for tp in sat.transponders if (tp.frequency + 500) // 1000 in FREQUENCIES]
		if tps:
			groups.setdefault(real_position(sat), []).append((split_name(sat.name)[2], tps))
	for tenths, group in sorted(groups.items()):
		keys = _transponders([tp for _, tps in group for tp in tps], left)
		positions[tenths] = _own_name(short_name(group[0][0]), tenths, names), keys
	taken, out = choose(positions)
	files = {"README.md": README}
	if taken:
		files[FILE] = database([(name, tenths * 10, keys) for tenths, (name, keys) in taken.items()])
		files[LIST] = _list(taken, out, positions, left)
	no_room = sum(len(positions[t][1]) for t in out)
	return files, {**left, **({"no room": no_room} if no_room else {})}


WARNING = """## EXPERIMENTAL: read this first

- Tested on one Satlink ST-6986 with firmware 3.26 only. **Do not load it on another model.**
- **It replaces everything in the database of the meter:** all channels, all satellites and transponders, and all settings
  per satellite (LNB, DiSEqC, motor).
- Receivers and meters of other makes use the same kind of file, but with other record sizes. A file that looks the same can
  still be wrong for your model.
- **Make a backup of `User DB` first**, and keep it.
- In USB Upgrade choose only `User DB`. **Never choose `All Code` or `Maincode`.**
- **Keep the power and the USB stick connected** until it is done. The manual warns that the meter may not start again
  otherwise.
- You use it at your own risk. This project gives no guarantee.
- It is not made, checked or endorsed by Satlink.
"""

README = f"""# Transponder list for the Satlink ST-6986

{WARNING}
`{FILE}` has the Ku band satellites and transponders of this run for the satellite meter Satlink ST-6986. `{LIST}` says
which satellites are in it, and which are not. `{ARCHIVE}` has all files in one download.

## Load it

1. Connect the meter to its power supply.
2. Put an empty USB stick (FAT32) in the meter. Make a backup: `Setting` > `USB Backup` > `User DB` > `Start`.
3. Copy that backup to your computer and keep it. It is your way back.
4. Check the [record sizes](https://github.com/kevinrossnl/dvb-tuning/blob/main/docs/users/satlink.md#check-your-backup) of your
   backup. They must be 68, 40 and 200. Other numbers? Stop: this file is not for your meter.
5. Put `{FILE}` of this folder on the stick, with this name. Remove the backup from the stick, so that you can not mix them up.
6. Load it: `Setting` > `USB Upgrade` > `User DB`, choose the file, `Start`. Wait until it is done.

## After loading

- **DiSEqC is off for every satellite.** Is there more than one satellite on your cable? Then set the port of each one. Without
  it you get no signal, or that of another satellite.
- **The LNB is universal** (9750 and 10600 MHz) for every satellite. Change it when yours is another one. This is often so
  outside Europe.
- **There are no channels.** Scan a satellite or a transponder to get them.
- The motor is off, and there are no C band satellites and no DVB-T or DVB-C channels.

## Go back

Load your own backup in the same way: `USB Upgrade` > `User DB`. That does not work? `Factory Setting` in the menu resets all
settings and the database.

## What is in it

- At most {MODEL.max_satellites - len(FIXED)} satellites and {MODEL.max_transponders} transponders: it is not known whether more fit. The satellites nearest to 10 degrees east come first.
- Left out: a symbol rate below 2000 or above 45000 kS/s, 32APSK, multistream, T2MI and scrambled (PLS) transponders.
- Also left out: transponders that only the channel list HansSettings knows. Its licence, CC BY-NC 4.0, does not allow free
  reuse.

The same steps with more help: `docs/users/satlink.md` of the main branch; the format: `docs/data/formats/satlink.md`. Licence of these files: GPL-2.0-or-later, the same terms as
satellites.xml (see the README of the branch).
"""


# --- the check ----------------------------------------------------------------------------------------------------------
def validate_folder(directory):
	"""read() for user_db.bin, and satellites.txt next to it; another file is a problem. -> (files checked, problems)."""
	names = sorted(os.listdir(directory))
	problems = [f"{n}: not a file of the Satlink folder" for n in names if n not in (FILE, LIST, "README.md", "SHA256SUMS", ARCHIVE)]
	if (FILE in names) != (LIST in names):
		problems.append(f"{FILE} and {LIST} belong together")
	if FILE not in names:
		return 0, problems
	with open(os.path.join(directory, FILE), "rb") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		data = f.read()
	try:
		if not read(data):
			problems.append(f"{FILE}: no satellites")
	except ValueError as e:
		problems.append(f"{FILE}: {e}")
	return 1, problems


def archive(directory):
	"""directory/satlink.tar.gz with the other files under satlink/. -> its path."""
	return pack(directory, "satlink", ARCHIVE)


# --- a backup of a meter --------------------------------------------------------------------------------------------------
def record_sizes(data):
	"""(satellite, transponder, channel): the record sizes in the header of a backup, of any model."""
	if len(data) < HEADER.size or not data.startswith(MAGIC):
		raise ValueError("not a User DB")
	return HEADER.unpack_from(data)[2:8:2]


def main(argv):
	"""satlink.py BACKUP: whether its record sizes are those of this format. -> 0 the same, 1 not, 2 a wrong command line."""
	if len(argv) != 1:
		print(main.__doc__, file=sys.stderr)
		return 2
	try:
		with open(argv[0], "rb") as f:
			sizes = record_sizes(f.read(HEADER.size))
	except (OSError, ValueError) as e:
		print(f"{argv[0]}: {e}", file=sys.stderr)
		return 1
	print("record sizes {}, {} and {}: ".format(*sizes) + ("the same as in this format. That is no guarantee for another model or firmware."
		if sizes == MODEL.sizes else "NOT those of this format ({}, {} and {}). Do not load its file.".format(*MODEL.sizes)))
	return 0 if sizes == MODEL.sizes else 1


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
