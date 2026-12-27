"""Reading the cell texts of an old Excel file (.xls: BIFF8 in an OLE2 compound file), standard library only. Enough
for a simple table: strings (shared string table and inline labels), numbers (NUMBER, RK, MULRK); no formulas, dates
or formats. Limits on everything (the file comes from a third party): its size, the number of sectors, records,
strings and cells; a malformed file raises ValueError.
"""
import struct

LIMIT = 16 * 1024 * 1024
MAX_CELLS = 200000
MAX_TABLE = 2000000  # Rows x columns of the table of one sheet (one cell far down and right made millions)
ENDOFCHAIN, FREESECT = 0xFFFFFFFE, 0xFFFFFFFF
MAGIC = bytes.fromhex("d0cf11e0a1b11ae1")


def _stream(data, name):
	"""The bytes of a stream of the compound file (a regular stream, or a small one in the mini stream)."""
	if len(data) > LIMIT or len(data) < 512 or data[:8] != MAGIC:
		raise ValueError("not an OLE2 compound file (or too large)")
	shift = struct.unpack_from("<H", data, 30)[0]
	if shift not in (9, 12):
		raise ValueError("unexpected sector size")
	size = 1 << shift
	n_fat, first_dir = struct.unpack_from("<I", data, 44)[0], struct.unpack_from("<I", data, 48)[0]
	cutoff = struct.unpack_from("<I", data, 56)[0]
	n_difat = struct.unpack_from("<I", data, 72)[0]
	if n_difat:
		raise ValueError("a file this large (DIFAT sectors) is not expected")
	sectors = (len(data) - size) // size

	def sector(i):
		if i >= sectors:
			raise ValueError("sector outside the file")
		return data[size + i * size:size + (i + 1) * size]

	fat_sectors = [x for x in struct.unpack_from("<109I", data, 76)[:n_fat]]
	fat = []
	for s in fat_sectors:
		fat += struct.unpack(f"<{size // 4}I", sector(s))

	def chain(start):
		out, seen, i = [], set(), start
		while i != ENDOFCHAIN:
			if i in seen or i >= len(fat) or len(seen) > sectors:
				raise ValueError("the .xls file is damaged or cut off (broken sector chain): download it again")
			seen.add(i)
			out.append(sector(i))
			i = fat[i]
		return b"".join(out)

	directory = chain(first_dir)
	for off in range(0, len(directory), 128):
		entry = directory[off:off + 128]
		length = struct.unpack_from("<H", entry, 64)[0]
		if length < 2 or length > 64:
			continue
		if entry[:length - 2].decode("utf-16-le", "replace") == name:
			start, stream_size = struct.unpack_from("<II", entry, 116)
			if stream_size >= cutoff:
				return chain(start)[:stream_size]
			# a small stream: 64-byte sectors in the mini stream (the stream of the root entry), chained by the mini FAT
			mini = chain(struct.unpack_from("<I", directory, 116)[0])
			minifat_start = struct.unpack_from("<I", data, 60)[0]
			minifat = struct.unpack(f"<{len(chain(minifat_start)) // 4}I", chain(minifat_start)) if minifat_start != ENDOFCHAIN else ()
			out, seen, i = [], set(), start
			while i != ENDOFCHAIN:
				if i in seen or i >= len(minifat) or (i + 1) * 64 > len(mini):
					raise ValueError("broken mini sector chain")
				seen.add(i)
				out.append(mini[i * 64:(i + 1) * 64])
				i = minifat[i]
			return b"".join(out)[:stream_size]
	raise ValueError(f"no stream {name}")


def _records(stream):
	off = 0
	while off + 4 <= len(stream):
		rtype, length = struct.unpack_from("<HH", stream, off)
		yield rtype, stream[off + 4:off + 4 + length]
		off += 4 + length


def _rk(value):
	if value & 2:
		number = value >> 2
		if number & (1 << 29):
			number -= 1 << 30
	else:
		number = struct.unpack("<d", struct.pack("<Q", (value & 0xFFFFFFFC) << 32))[0]
	return number / 100 if value & 1 else number


def _number_text(number):
	return str(int(number)) if float(number).is_integer() else str(number)


class _Reader:
	"""Reads unicode strings that may continue in the next CONTINUE record (the SST)."""

	def __init__(self, parts):
		self.parts, self.part, self.off = parts, 0, 0

	def _need(self):
		while self.off >= len(self.parts[self.part]):
			self.part += 1
			self.off = 0
			if self.part >= len(self.parts):
				raise ValueError("string table ends early")

	def take(self, n):
		out = b""
		while n:
			self._need()
			chunk = self.parts[self.part][self.off:self.off + n]
			out += chunk
			self.off += len(chunk)
			n -= len(chunk)
		return out

	def string(self):
		count = struct.unpack("<H", self.take(2))[0]
		flags = self.take(1)[0]
		runs = struct.unpack("<H", self.take(2))[0] if flags & 8 else 0
		ext = struct.unpack("<I", self.take(4))[0] if flags & 4 else 0
		chars, wide = [], flags & 1
		while count:
			self._need()
			if self.off == 0:  # the characters go on (or start) in a new CONTINUE record: it has its own flags byte
				wide = self.take(1)[0] & 1
				self._need()
			avail = (len(self.parts[self.part]) - self.off) // (2 if wide else 1)
			n = max(1, min(count, avail))
			raw = self.take(n * (2 if wide else 1))
			chars.append(raw.decode("utf-16-le" if wide else "latin-1"))
			count -= n
		self.take(runs * 4 + ext)
		return "".join(chars)


def _label(body, off):
	count, flags = struct.unpack_from("<HB", body, off)
	raw = body[off + 3:off + 3 + count * (2 if flags & 1 else 1)]
	return raw.decode("utf-16-le" if flags & 1 else "latin-1")


def _read_sst(parts, count):
	reader, out = _Reader(parts), []
	for _ in range(min(count, MAX_CELLS)):
		out.append(reader.string())
	return out


def sheets(data):
	"""{sheet name: [rows]} of an .xls file, a row a list of cell texts by column ("" for empty cells)."""
	stream = _stream(data, "Workbook")
	names, sst, sst_parts, sst_count, cells, sheet = [], [], None, 0, {}, -1
	for rtype, body in _records(stream):
		if sst_parts is not None:
			if rtype == 0x003C:  # CONTINUE of the shared string table
				sst_parts.append(body)
				continue
			sst, sst_parts = _read_sst(sst_parts, sst_count), None
		if rtype == 0x0085 and len(body) > 8:  # BOUNDSHEET: the name has a one-byte length
			count, flags = body[6], body[7]
			raw = body[8:8 + count * (2 if flags & 1 else 1)]
			names.append(raw.decode("utf-16-le" if flags & 1 else "latin-1"))
		elif rtype == 0x00FC and len(body) >= 8:  # SST
			sst_count, sst_parts = struct.unpack_from("<I", body, 4)[0], [body[8:]]
		elif rtype == 0x0809 and len(body) >= 4 and struct.unpack_from("<H", body, 2)[0] == 0x10:  # BOF of a sheet
			sheet += 1
			cells[sheet] = {}
		elif sheet >= 0 and rtype in (0x00FD, 0x0204, 0x0203, 0x027E, 0x00BD) and len(body) >= 6:
			if sum(len(c) for c in cells.values()) > MAX_CELLS:
				raise ValueError("too many cells")
			row, col = struct.unpack_from("<HH", body, 0)
			if rtype == 0x00FD:  # LABELSST
				cells[sheet][(row, col)] = ("sst", struct.unpack_from("<I", body, 6)[0])
			elif rtype == 0x0204:  # LABEL
				cells[sheet][(row, col)] = ("text", _label(body, 6))
			elif rtype == 0x0203:  # NUMBER
				cells[sheet][(row, col)] = ("text", _number_text(struct.unpack_from("<d", body, 6)[0]))
			elif rtype == 0x027E:  # RK
				cells[sheet][(row, col)] = ("text", _number_text(_rk(struct.unpack_from("<I", body, 6)[0])))
			else:  # MULRK: several RK cells of one row
				last_col = struct.unpack_from("<H", body, len(body) - 2)[0]
				for i, c in enumerate(range(col, min(last_col, col + 255) + 1)):
					rk = struct.unpack_from("<I", body, 4 + i * 6 + 2)[0]
					cells[sheet][(row, c)] = ("text", _number_text(_rk(rk)))
	out = {}
	for i, found in cells.items():
		name = names[i] if i < len(names) else str(i)
		if not found:
			out[name] = []
			continue
		height, width = max(r for r, _ in found) + 1, max(c for _, c in found) + 1
		if height * width > MAX_TABLE:
			raise ValueError(f"sheet {name!r}: a table of {height} x {width} cells, more than {MAX_TABLE}")
		rows = [[""] * width for _ in range(height)]
		for (r, c), (kind, value) in found.items():
			if kind == "sst":
				value = sst[value] if value < len(sst) else ""
			rows[r][c] = str(value).strip()
		out[name] = rows
	return out
