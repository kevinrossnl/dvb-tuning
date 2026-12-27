#!/usr/bin/env python3
"""opkg feed index of .ipk files: writes Packages and Packages.gz.

	opkg_index.py OUTDIR PACKAGE.ipk [...]

The index lists, per package, the fields of its control file that opkg uses (Package, Version, Depends, Architecture,
Maintainer, Description, Section, Priority, License, Source) plus Filename (the file name of the ipk, next to the index),
Size, MD5Sum and SHA256sum. Standard library only; the same packages give the same files.
"""
import gzip
import hashlib
import io
import os
import sys
import tarfile

FIELDS = ("Package", "Version", "Depends", "Section", "Priority", "Maintainer", "License", "Architecture", "Source",
	"Description")


def ar_members(data):
	if not data.startswith(b"!<arch>\n"):
		raise ValueError("not an ar archive (.ipk)")
	pos, out = 8, {}
	while pos + 60 <= len(data):
		name = data[pos:pos + 16].decode().strip().rstrip("/")
		size = int(data[pos + 48:pos + 58].decode().strip())
		out[name] = data[pos + 60:pos + 60 + size]
		pos += 60 + size + (size % 2)
	return out


def control_fields(data):
	members = ar_members(data)
	if "control.tar.gz" not in members:
		raise ValueError("no control.tar.gz in the package")
	with tarfile.open(fileobj=io.BytesIO(members["control.tar.gz"])) as tar:
		member = next((m for m in tar.getmembers() if m.name in ("./control", "control")), None)
		if member is None:
			raise ValueError("no control file in the package")
		text = tar.extractfile(member).read().decode("utf-8")
	fields, last = {}, None
	for line in text.splitlines():
		if line[:1] in (" ", "\t") and last:
			fields[last] += "\n" + line
		elif ":" in line:
			last, value = line.split(":", 1)
			fields[last.strip()] = value.strip()
	for key in ("Package", "Version", "Architecture"):
		if not fields.get(key):
			raise ValueError(f"the control file has no {key}")
	return fields


def entry(path):
	with open(path, "rb") as f:
		data = f.read()
	fields = control_fields(data)
	lines = [f"{k}: {fields[k]}" for k in FIELDS if fields.get(k)]
	lines += [f"Filename: {os.path.basename(path)}", f"Size: {len(data)}", f"MD5Sum: {hashlib.md5(data, usedforsecurity=False).hexdigest()}",
		f"SHA256sum: {hashlib.sha256(data).hexdigest()}"]
	return "\n".join(lines) + "\n"


def write_index(outdir, paths):
	text = "\n".join(entry(p) for p in sorted(paths, key=os.path.basename))
	os.makedirs(outdir, exist_ok=True)
	with open(os.path.join(outdir, "Packages"), "w", encoding="utf-8") as f:
		f.write(text)
	raw = io.BytesIO()
	with gzip.GzipFile(filename="Packages", fileobj=raw, mode="wb", mtime=0) as gz:
		gz.write(text.encode("utf-8"))
	with open(os.path.join(outdir, "Packages.gz"), "wb") as f:
		f.write(raw.getvalue())
	return text


def main(argv):
	if len(argv) < 2:
		print(__doc__)
		return 2
	try:
		print(write_index(argv[0], argv[1:]), end="")
	except (OSError, ValueError) as e:
		print(f"error: {e}", file=sys.stderr)
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
