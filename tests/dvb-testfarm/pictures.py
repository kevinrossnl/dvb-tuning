"""Pictures of the TV next to those of the user guide. Only the standard library."""
import struct
import zlib

VISIBLE = 8  # of 255, in one colour


def read_png(data):
	"""-> (width, height, RGB bytes) of an 8-bit RGB or RGBA picture without interlace; what is transparent is dropped."""
	at, packed, head = 8, b"", None
	while at < len(data):
		size, kind = struct.unpack(">I4s", data[at:at + 8])
		body = data[at + 8:at + 8 + size]
		at += 12 + size
		if kind == b"IHDR":
			head = struct.unpack(">IIBBBBB", body)
		elif kind == b"IDAT":
			packed += body
	width, height, depth, colour, _compression, _filter, interlace = head
	if depth != 8 or colour not in (2, 6) or interlace:
		raise ValueError("only 8-bit RGB(A) without interlace")
	step = 3 if colour == 2 else 4
	raw, stride = zlib.decompress(packed), width * step
	above, out = bytearray(stride), bytearray()
	for y in range(height):
		start = y * (stride + 1)
		how, row = raw[start], bytearray(raw[start + 1:start + 1 + stride])
		if how:
			for i in range(stride):
				a = row[i - step] if i >= step else 0
				b, c = above[i], above[i - step] if i >= step else 0
				if how == 4:
					da, db, dc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
					guess = a if da <= db and da <= dc else b if db <= dc else c
				else:
					guess = (a, b, (a + b) >> 1)[how - 1]
				row[i] = (row[i] + guess) & 255
		above = row
		if step == 4:
			row = bytearray(row)
			del row[3::4]
		out += row
	return width, height, bytes(out)


def differences(whole, part):
	"""How many pixels of part look different in the middle of whole, where the plugin puts its screens. An odd height is
	rounded one way or the other, so the best of the two counts. Both as read_png gives them."""
	width, height, pixels = whole
	small_width, small_height, wanted = part
	left, top = (width - small_width) // 2, (height - small_height) // 2
	if left < 0 or top < 0:
		raise ValueError("the part is larger than the whole")

	def at(first):
		if first + small_height > height:
			return small_width * small_height
		cut = b"".join(pixels[((first + row) * width + left) * 3:((first + row) * width + left + small_width) * 3] for row in range(small_height))
		return sum(any(abs(a - b) > VISIBLE for a, b in zip(cut[i:i + 3], wanted[i:i + 3])) for i in range(0, len(wanted), 3)
			if cut[i:i + 3] != wanted[i:i + 3])
	return min(at(top), at(top + 1))
