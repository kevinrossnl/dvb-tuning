"""Images in the repository carry pixels only: no text, EXIF, XMP, IPTC, ICC-less extras or content credentials
(C2PA/JUMBF) that a screenshot tool or an editor can add, and no names of tools in their bytes. Every PNG, JPEG, SVG
and WebP is checked; a new image that fails: save it again without metadata (for a PNG, keep only the chunks of
PNG_CHUNKS, e.g. with Pillow: Image.open(p).save(p) without pnginfo)."""
import re
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXTENSIONS = (".png", ".jpg", ".jpeg", ".svg", ".webp")
# Chunks of the image itself (critical chunks, transparency, colour and pixel size); text, eXIf, iCCP, time and any
# private chunk (such as caBX of content credentials) are refused.
PNG_CHUNKS = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND", b"bKGD", b"gAMA", b"cHRM", b"sRGB", b"sBIT", b"pHYs"}
# JPEG: SOI/EOI, frames, tables, scan and restart markers; of the application segments only JFIF (APP0) and Adobe
# (APP14). APP1 (EXIF, XMP), APP2 (ICC, FlashPix), APP11 (JUMBF/C2PA), APP13 (IPTC) and COM are refused.
JPEG_ALLOWED_APP = {0xE0, 0xEE}
# WebP: the image chunks; EXIF, XMP and any unknown chunk are refused.
WEBP_CHUNKS = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}
# Names of tools that should not be in a public image (spelled backwards here so this file does not contain them).
WORDS = tuple(w[::-1] for w in ("edualc", "ciporhtna", "ap2c", "fbmuj"))
SVG_METADATA = re.compile(rb"<(metadata|rdf:|x:xmpmeta|sodipodi:|inkscape:)|xmlns:(dc|cc|rdf|xmp)=", re.I)


def images():
	try:
		names = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.split(b"\0")
		paths = [ROOT / n.decode() for n in names if n]
	except (OSError, subprocess.CalledProcessError):
		paths = [p for p in ROOT.rglob("*") if ".git" not in p.parts]
	return sorted(p for p in paths if p.suffix.lower() in EXTENSIONS and p.is_file())


def png_problems(data):
	if not data.startswith(b"\x89PNG\r\n\x1a\n"):
		return ["not a PNG"]
	problems, i = [], 8
	while i + 8 <= len(data):
		length, kind = struct.unpack(">I4s", data[i:i + 8])
		if kind not in PNG_CHUNKS:
			problems.append(f"chunk {kind.decode('latin-1')}")
		i += 12 + length
		if kind == b"IEND":
			break
	if i != len(data):
		problems.append("data after IEND")
	return problems


def jpeg_problems(data):
	if not data.startswith(b"\xff\xd8"):
		return ["not a JPEG"]
	problems, i = [], 2
	while i + 4 <= len(data):
		if data[i] != 0xFF:
			return problems + ["broken marker"]
		marker = data[i + 1]
		if marker == 0xD9:
			break
		if 0xD0 <= marker <= 0xD7 or marker == 0x01:
			i += 2
			continue
		length = struct.unpack(">H", data[i + 2:i + 4])[0]
		if marker == 0xFE or (0xE0 <= marker <= 0xEF and marker not in JPEG_ALLOWED_APP):
			problems.append(f"segment {marker:02X}")
		if marker == 0xDA:  # start of scan: the entropy-coded data runs up to the next marker that is not 00 or RSTn
			j = i + 2 + length
			while j + 1 < len(data) and not (data[j] == 0xFF and data[j + 1] not in (0x00, *range(0xD0, 0xD8))):
				j += 1
			i = j
			continue
		i += 2 + length
	return problems


def webp_problems(data):
	if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
		return ["not a WebP"]
	problems, i = [], 12
	while i + 8 <= len(data):
		kind, length = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
		if kind not in WEBP_CHUNKS:
			problems.append(f"chunk {kind.decode('latin-1')}")
		i += 8 + length + (length & 1)
	return problems


def svg_problems(data):
	return ["metadata"] if SVG_METADATA.search(data) else []


def problems(name, data):
	suffix = Path(name).suffix.lower()
	found = {".png": png_problems, ".jpg": jpeg_problems, ".jpeg": jpeg_problems, ".webp": webp_problems,
		".svg": svg_problems}[suffix](data)
	lower = data.lower()
	return found + [f"contains {w!r}" for w in WORDS if w.encode() in lower]


@pytest.mark.parametrize("path", images(), ids=lambda p: str(p.relative_to(ROOT)))
def test_image_has_no_metadata(path):
	assert problems(path.name, path.read_bytes()) == []


def test_there_are_images_to_check():
	assert any(p.name == "whats-new.png" for p in images())


def chunk(kind, body):
	return struct.pack(">I", len(body)) + kind + body + b"\0\0\0\0"


PNG = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"\0" * 13) + chunk(b"IDAT", b"x") + chunk(b"IEND", b"")


def test_png_with_text_or_private_chunks_is_refused():
	assert png_problems(PNG) == []
	head, tail = PNG[:33], PNG[33:]
	for kind in (b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"caBX", b"iCCP", b"tIME"):
		assert png_problems(head + chunk(kind, b"Software\0x") + tail) == [f"chunk {kind.decode()}"]
	assert png_problems(PNG + b"extra") == ["data after IEND"]
	assert problems("a.png", head + chunk(b"bKGD", WORDS[0].title().encode()) + tail) == [f"contains {WORDS[0]!r}"]


def test_jpeg_with_exif_xmp_or_content_credentials_is_refused():
	jfif = b"\xff\xe0\x00\x10JFIF\0\x01\x01\0\0\x01\0\x01\0\0"
	scan = b"\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00" + b"\x12\xff\x00\x34" + b"\xff\xd9"
	assert jpeg_problems(b"\xff\xd8" + jfif + scan) == []
	for marker, body in ((0xE1, b"Exif\0\0"), (0xE1, b"http://ns.adobe.com/xap/1.0/\0"), (0xEB, b"JP\0\0jumb"),
			(0xED, b"Photoshop 3.0\0"), (0xFE, b"comment")):
		segment = bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body
		assert jpeg_problems(b"\xff\xd8" + jfif + segment + scan) == [f"segment {marker:02X}"]


def test_webp_with_exif_or_xmp_is_refused():
	def webp(*chunks):
		body = b"WEBP" + b"".join(k + struct.pack("<I", len(v)) + v + b"\0" * (len(v) & 1) for k, v in chunks)
		return b"RIFF" + struct.pack("<I", len(body)) + body
	assert webp_problems(webp((b"VP8L", b"abc"))) == []
	assert webp_problems(webp((b"VP8X", b"0" * 10), (b"VP8L", b"abc"), (b"EXIF", b"x"), (b"XMP ", b"y"))) == [
		"chunk EXIF", "chunk XMP "]


def test_svg_with_metadata_is_refused():
	assert svg_problems(b'<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>') == []
	assert svg_problems(b'<svg><metadata><rdf:RDF/></metadata></svg>') == ["metadata"]
	assert svg_problems(b'<svg xmlns:dc="http://purl.org/dc/elements/1.1/"/>') == ["metadata"]
