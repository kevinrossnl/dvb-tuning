"""QR codes as PNG images without extra packages: qrcodegen.py (Project Nayuki, MIT) makes the symbol, this module
writes a black and white PNG with zlib and struct."""
import struct
import zlib

try:
	from .qrcodegen import QrCode
except ImportError:  # loaded as a plain module (tests)
	from qrcodegen import QrCode


def matrix(text, ecc=QrCode.Ecc.MEDIUM):
	"""-> list of rows of booleans (True = dark module), without the quiet zone."""
	qr = QrCode.encode_text(text, ecc)
	return [[qr.get_module(x, y) for x in range(qr.get_size())] for y in range(qr.get_size())]


def _chunk(kind, data):
	return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)


def png(text, size=None, scale=8, border=4):
	"""PNG (8-bit greyscale) of the QR code of text. size: the largest width in pixels; the module size is then the
	largest whole number that fits (at least 1), so the modules stay sharp. border: quiet zone in modules (4 is the
	standard). -> bytes"""
	rows = matrix(text)
	count = len(rows) + 2 * border
	if size:
		scale = max(1, size // count)
	width = count * scale
	raw = bytearray()
	light = b"\xff" * scale
	for y in range(count):
		line = bytearray()
		r = y - border
		for x in range(count):
			c = x - border
			dark = 0 <= r < len(rows) and 0 <= c < len(rows) and rows[r][c]
			line += b"\x00" * scale if dark else light
		for _ in range(scale):
			raw += b"\x00" + line  # filter type 0
	header = struct.pack(">IIBBBBB", width, width, 8, 0, 0, 0, 0)
	return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + _chunk(b"IEND", b"")


def write_png(path, text, size=None, scale=8, border=4):
	import os
	import tempfile
	data = png(text, size, scale, border)
	# mode 600 (the URL in the code carries a key) through a unique temporary file: never through a link on a fixed name
	fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".qr-", suffix=".png")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(data)
		os.replace(tmp, path)
	except BaseException:
		try:
			os.remove(tmp)
		except OSError:
			pass
		raise
	return path
