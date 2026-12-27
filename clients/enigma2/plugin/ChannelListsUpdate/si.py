"""What the provider broadcasts about a transponder itself: the row of a transponder in the NIT (EN 300 468, table 0x40) that
describes this very transponder. No enigma2 here: the plugin gives the demux number and calls poll() from its timer.

	reader = Reader([demux])            # opens the filters (PAT, NIT of the own network); never raises: ok is False
	reader.poll()                       # every ~200 ms: reads what is there, never waits
	row = reader.own_row(tp)            # the row of the tuned transponder, or None
	reader.announced()                  # every row of the network, for the frequencies that are not in the list
	reader.close()

Only the PAT header (the TSID) and the delivery system descriptors of the NIT are looked at: no services, no network name,
nothing about encryption. A row has the numbers of enigma2, in the form of "si" in the description of an upload
(docs/plugin/what-is-uploaded.md, dvbgen/receiver_si.py):

	satellite    {"type": "s", "tsid", "onid", "nid", "pos", "freq" (kHz), "pol", "sr", "fec", "sys", "mod" [, "isid", "pls"]}
	cable        {"type": "c", "tsid", "onid", "nid", "freq" (kHz), "sr", "fec", "mod"}
	terrestrial  {"type": "t", "tsid", "onid", "nid", "sys" [, "freq" (Hz), "bw", "con", "hp", "lp", "gi", "tm", "hi", "plp", "t2id"]}
"""
import os
import platform
import struct
import time

PAT_PID, NIT_PID = 0, 16
PAT, NIT_ACTUAL = 0x00, 0x40
SATELLITE_DELIVERY, CABLE_DELIVERY, TERRESTRIAL_DELIVERY, S2_DELIVERY, EXTENSION, T2_DELIVERY = 0x43, 0x44, 0x5A, 0x79, 0x7F, 0x04
FOLDER = "/dev/dvb/adapter0"
REPEAT = 10.5  # seconds: every section of a NIT comes at least once in 10 s (EN 300 468, TR 101 211)
SLOW_REPEAT = 20.0  # seconds: but not everywhere (28.2E, December 2026: about 17 s)
PAT_GAP = 0.6  # seconds without a PAT: the tuner is (being) moved to another transponder
SILENT = 5.0  # seconds: a demux without a PAT while another one has one is not used by the scan
MAX_DEMUXES = 16
MAX_READS = 32  # sections per filter and poll
POSITION_TOLERANCE = 5  # tenths of a degree, as enigma2 takes a row for the position it was found on (lib/dvb/scan.cpp)


# --- the tables --------------------------------------------------------------------------------------------------

def _crc_table():
	table = []
	for i in range(256):
		c = i << 24
		for _unused in range(8):
			c = ((c << 1) ^ 0x04C11DB7 if c & 0x80000000 else c << 1) & 0xFFFFFFFF
		table.append(c)
	return table


_CRC = _crc_table()


def crc32(data):
	"""CRC-32/MPEG-2: 0 over a whole section with its CRC."""
	crc = 0xFFFFFFFF
	for byte in data:
		crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC[(crc >> 24) ^ byte]
	return crc


def section_ok(section):
	"""A whole, undamaged long section that is in force now."""
	return len(section) >= 12 and len(section) == 3 + ((section[1] & 0x0F) << 8 | section[2]) and bool(section[5] & 1) and crc32(section) == 0


def descriptors(data):
	"""[(tag, payload)]; a last one that is cut off is left out."""
	out, pos = [], 0
	while pos + 2 <= len(data):
		end = pos + 2 + data[pos + 1]
		if end > len(data):
			break
		out.append((data[pos], data[pos + 2:end]))
		pos = end
	return out


def _bcd(data, digits=None):
	"""BCD bytes as a number; ValueError when a digit is none (seen on the air: position "19e2")."""
	text = data.hex()
	return int(text if digits is None else text[:digits], 10)


def satellite(data):
	if len(data) != 11:
		raise ValueError("wrong length")
	flags = data[6]
	position = _bcd(data[4:6])
	return {"type": "s", "pos": position if flags & 0x80 else -position, "freq": _bcd(data[0:4]) * 10, "pol": flags >> 5 & 3,
		"sr": _bcd(data[7:11], 7) * 100, "fec": _fec(data[10] & 0x0F), "sys": flags >> 2 & 1, "mod": flags & 3}


def _fec(value):
	return value if value <= 9 else 0  # 15 (none) and the reserved ones: not known


def s2_streams(data):
	"""The stream selection of an S2 descriptor: {} without one."""
	out, pos = {}, 1
	if data and data[0] & 0x80 and len(data) >= pos + 3:
		out["pls"] = (data[pos] & 0x03) << 16 | data[pos + 1] << 8 | data[pos + 2]
		pos += 3
	if data and data[0] & 0x40 and len(data) > pos:
		out["isid"] = data[pos]
	return out


def cable(data):
	if len(data) != 11:
		raise ValueError("wrong length")
	return {"type": "c", "freq": _bcd(data[0:4]) // 10, "sr": _bcd(data[7:11], 7) * 100, "fec": _fec(data[10] & 0x0F),
		"mod": data[6] if data[6] <= 5 else 0}


def _hertz(data):
	"""A centre frequency in steps of 10 Hz as {"freq": Hz}; {} when it is left open (0 or all ones)."""
	value = struct.unpack(">I", data)[0]
	return {} if value in (0, 0xFFFFFFFF) else {"freq": value * 10}


def terrestrial(data):
	if len(data) < 7:
		raise ValueError("wrong length")
	row = {"type": "t", "sys": 0, "con": data[5] >> 6, "hi": data[5] >> 3 & 3, "hp": data[5] & 7, "lp": data[6] >> 5,
		"gi": data[6] >> 3 & 3, "tm": data[6] >> 1 & 3}
	if data[4] >> 5 in T_BANDWIDTH:
		row["bw"] = T_BANDWIDTH[data[4] >> 5]
	for key, most, auto in (("con", 2, 3), ("hp", 4, 5), ("lp", 4, 5), ("tm", 1, 2)):  # reserved values: enigma2's auto
		if row[key] > most:
			row[key] = auto
	row.update(_hertz(data[0:4]))
	return row


T_BANDWIDTH = {0: 0, 1: 1, 2: 2, 3: 4}  # enigma2: 0 8 MHz, 1 7, 2 6, (3 auto), 4 5, 5 1.712, 6 10
T2_BANDWIDTH = {0: 0, 1: 1, 2: 2, 3: 4, 4: 6, 5: 5}
T2_GUARD = {0: 0, 1: 1, 2: 2, 3: 3, 4: 5, 5: 6, 6: 7}
T2_MODE = {0: 0, 1: 1, 2: 3, 3: 4, 4: 5, 5: 6}


def terrestrial2(data):
	"""T2_delivery_system_descriptor (after its extension tag): the short form has only the PLP and the T2 system."""
	if len(data) < 3:
		raise ValueError("wrong length")
	row = {"type": "t", "sys": 1, "plp": data[0], "t2id": data[1] << 8 | data[2]}
	if len(data) < 5:
		return row
	for key, table, value in (("bw", T2_BANDWIDTH, data[3] >> 2 & 15), ("gi", T2_GUARD, data[4] >> 5), ("tm", T2_MODE, data[4] >> 2 & 7)):
		if value in table:
			row[key] = table[value]
	several, pos, found = data[4] & 1, 5, []
	while pos + 3 <= len(data):
		pos += 2  # the cell: never kept, it says where the transmitter is
		if several:
			count, pos = data[pos], pos + 1
		else:
			count = 4
		found += [data[i:i + 4] for i in range(pos, min(pos + count, len(data)) - 3, 4)]
		pos += count
		if pos >= len(data):
			break
		pos += 1 + data[pos]
	if len(set(found)) == 1:  # more frequencies: the network has more transmitters, none of them is "the" one
		row.update(_hertz(found[0]))
	return row


READERS = {SATELLITE_DELIVERY: satellite, CABLE_DELIVERY: cable, TERRESTRIAL_DELIVERY: terrestrial}


def network_rows(section):
	"""The rows of one NIT section. A damaged descriptor costs only its own row."""
	end = len(section) - 4
	start = 10 + ((section[8] & 0x0F) << 8 | section[9])
	rows = []
	if start + 2 > end:
		return rows
	pos, stop = start + 2, min(end, start + 2 + ((section[start] & 0x0F) << 8 | section[start + 1]))
	while pos + 6 <= stop:
		loop_end = pos + 6 + ((section[pos + 4] & 0x0F) << 8 | section[pos + 5])
		if loop_end > stop:
			break
		ids = {"tsid": section[pos] << 8 | section[pos + 1], "onid": section[pos + 2] << 8 | section[pos + 3],
			"nid": section[3] << 8 | section[4]}
		found = descriptors(section[pos + 6:loop_end])
		streams = next((s2_streams(d) for tag, d in found if tag == S2_DELIVERY), {})
		for tag, payload in found:
			try:
				if tag in READERS:
					row = READERS[tag](payload)
				elif tag == EXTENSION and payload[:1] == bytes((T2_DELIVERY,)):
					row = terrestrial2(payload[1:])
				else:
					continue
			except (ValueError, IndexError, struct.error):
				continue
			row.update(ids)
			if row["type"] == "s":
				row.update(streams)
			rows.append(row)
		pos = loop_end
	return rows


# --- which row is of the tuned transponder ------------------------------------------------------------------------

def signed(pos):
	return pos - 3600 if pos > 1800 else pos


def same_carrier(row, tp):
	"""Whether a satellite row lies on the carrier of tp (a dict with frequency, polarisation, symbol_rate): the same
	polarisation, and the frequency within half the symbol rate, at least 3 MHz."""
	allowed = max(3000, tp["symbol_rate"] // 2000)
	return row["type"] == "s" and row["pol"] == tp["polarisation"] and abs(row["freq"] - tp["frequency"]) <= allowed


def own_network_row(rows, tsid, tp):
	"""own_row for a cable (tp type 1) or terrestrial (2) transponder. A terrestrial network often names no frequency, a nominal
	one or that of another transmitter: then the row goes without its frequency, the one of the lock is the right one."""
	if tp["type"] == 1:
		fit = [r for r in rows if r["type"] == "c" and r["tsid"] == tsid and abs(r["freq"] - tp["frequency"]) <= 1000]
		return dict(fit[0]) if fit else None
	fit = [r for r in rows if r["type"] == "t" and r["tsid"] == tsid and tp.get("system", -1) in (-1, r["sys"])]
	near = [r for r in fit if abs(r.get("freq", 0) - tp["frequency"]) <= 1000000]
	if near:
		return dict(near[0])
	return {k: v for k, v in fit[0].items() if k != "freq"} if fit else None


def own_row(rows, tsid, tp):
	"""The row with this TSID that describes tp, with the position tp was tuned on; None when there is none: a row
	with another position, polarisation or frequency is an old or wrong one."""
	if tp.get("type", 0) != 0:
		return own_network_row(rows, tsid, tp)
	position = signed(tp["orbital_position"])
	fit = [r for r in rows if r["tsid"] == tsid and same_carrier(r, tp) and abs(r["pos"] - position) <= POSITION_TOLERANCE
		and r.get("isid", tp.get("is_id", -1)) in (tp.get("is_id", -1), -1)]
	if not fit:
		return None
	return dict(min(fit, key=lambda r: abs(r["freq"] - tp["frequency"])), pos=position)


def rows_of_scan(text, rows):
	"""The rows of a full scan: for every satellite line of its lamedb5 text the row with its TSID and ONID that describes
	it. rows: {TSID: rows}."""
	out = []
	for line in text.splitlines():
		head, sep, rest = line.partition(",s:")
		if not sep or not head.startswith("t:"):
			continue
		tsid, onid = (int(x, 16) for x in head.split(":")[2:4])
		v = [int(x) for x in rest.split(",", 1)[0].split(":")]
		tp = {"frequency": v[0], "symbol_rate": v[1], "polarisation": v[2], "orbital_position": v[4]}
		row = own_row([r for r in rows.get(tsid, ()) if r["onid"] == onid and "isid" not in r], tsid, tp)
		if row is not None and row not in out:
			out.append(row)
	return out


# --- reading ------------------------------------------------------------------------------------------------------

def _request(write, number, size):
	"""The number of an ioctl of the demux ('o'); MIPS has other direction bits than ARM."""
	if platform.machine().lower().startswith("mips"):
		direction = 4 if write else 1
		return direction << 29 | size << 16 | ord("o") << 8 | number
	return (1 if write else 0) << 30 | size << 16 | ord("o") << 8 | number


def filter_block(pid, table):
	"""struct dmx_sct_filter_params: this table of this PID, the CRC checked by the driver, started at once."""
	return struct.pack("=H48s2xII", pid, bytes((table,)) + bytes(15) + b"\xff" + bytes(31), 0, 1 | 4)


def open_filter(path, pid, table, size):
	import fcntl
	fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
	try:
		fcntl.ioctl(fd, _request(False, 45, 0), size)  # DMX_SET_BUFFER_SIZE
		fcntl.ioctl(fd, _request(True, 43, 60), filter_block(pid, table))  # DMX_SET_FILTER
	except Exception:
		os.close(fd)
		raise
	return fd


def demuxes(folder=FOLDER):
	"""The demux numbers of the box."""
	try:
		return sorted(int(n[5:]) for n in os.listdir(folder) if n.startswith("demux") and n[5:].isdigit())[:MAX_DEMUXES]
	except OSError:
		return []


class Demux:
	"""The two filters of one demux and what came in."""

	def __init__(self, number, folder, opener):
		path = "%s/demux%d" % (folder, number)
		self.pat = opener(path, PAT_PID, PAT, 16 * 1024)
		try:
			self.nit = opener(path, NIT_PID, NIT_ACTUAL, 256 * 1024)
		except Exception:
			os.close(self.pat)
			raise
		self.tsid = None
		self.last_pat = 0

	def close(self):
		for fd in (self.pat, self.nit):
			try:
				os.close(fd)
			except OSError:
				pass


class Reader:
	"""numbers: the demux of a tuned channel (single: everything that comes in is of one transponder), or every demux of
	the box while enigma2 scans itself and does not tell which one it uses. The source of a demux is never changed."""

	def __init__(self, numbers, single=True, folder=FOLDER, opener=open_filter, clock=time.monotonic):
		self.single = single
		self.clock = clock
		self.started = clock()
		self.error = ""
		self.demuxes = []
		self.pending = []  # single: sections of before the first PAT
		self.seen = set()
		self.rows = {}  # TSID -> the rows that came with it
		for number in numbers:
			try:
				self.demuxes.append(Demux(number, folder, opener))
			except Exception as e:  # not there, busy, no more filters: without this demux
				self.error = "%s: %s" % (type(e).__name__, e)

	@property
	def ok(self):
		return bool(self.demuxes)

	def _read(self, fd):
		out = []
		for _unused in range(MAX_READS):
			try:
				data = os.read(fd, 4096)
			except OSError as e:  # nothing more, or the buffer ran over: go on with what comes next
				if isinstance(e, BlockingIOError):
					break
				continue
			if not data:
				break
			out.append(data)
		return out

	def poll(self):
		"""Reads what has come in. -> whether there is something new."""
		now, new = self.clock(), False
		for d in self.demuxes:
			tsids = {s[3] << 8 | s[4] for s in self._read(d.pat) if len(s) >= 12}
			if tsids:
				d.last_pat = now
				d.tsid = tsids.pop() if len(tsids) == 1 else None  # two: moved to another one meanwhile
			elif d.tsid is not None and not self.single and now - d.last_pat > PAT_GAP:
				d.tsid = None
			sections = self._read(d.nit)
			if self.single:
				sections, self.pending = self.pending + sections, []
				if d.tsid is None:
					self.pending = sections[-64:]
					continue
			elif d.tsid is None:
				continue
			for section in sections:
				key = (d.tsid, section)
				if key in self.seen or not section_ok(section) or section[0] != NIT_ACTUAL:
					continue
				self.seen.add(key)
				rows = self.rows.setdefault(d.tsid, [])
				rows += [r for r in network_rows(section) if r not in rows]
				new = True
		if not self.single and now - self.started > SILENT and any(d.last_pat for d in self.demuxes):
			for d in [d for d in self.demuxes if not d.last_pat]:
				self.demuxes.remove(d)
				d.close()
		return new

	def own_row(self, tp):
		"""The row of the tuned transponder (single)."""
		tsid = self.demuxes[0].tsid if self.demuxes else None
		return None if tsid is None else own_row(self.rows.get(tsid, ()), tsid, tp)

	def given_up(self):
		"""Whether the own row will not come any more (single): the network was heard without it, or nothing in a long time."""
		passed = self.clock() - self.started
		return passed > SLOW_REPEAT or passed > REPEAT and bool(self.rows)

	def announced(self):
		"""Every row that came in, each once."""
		out = []
		for rows in self.rows.values():
			out += [r for r in rows if r not in out]
		return out

	def close(self):
		for d in self.demuxes:
			d.close()
		self.demuxes = []
