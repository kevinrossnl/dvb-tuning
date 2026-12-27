#!/usr/bin/env python3
"""Checksums of the results.

	results/version.py sums OUT_DIR
		writes OUT_DIR/SHA256SUMS: the SHA-256 of every file of OUT_DIR (in the layout of the results branch,
		dvbgen/layout.py), in the format of sha256sum (`sha256sum -c SHA256SUMS` checks them). The
		folders of OWN_SUMS (every format, provenance/, reports/) have a SHA256SUMS of their own (the receivers check
		what they install against formats/enigma2/SHA256SUMS, next to the files), which SHA256SUMS lists instead of
		their files. First MAIN_FILES (when they are there), then all others in name order: the shell client reads
		only the first 64 KB (dvbgen/published.py checks that). Always run, as the last step before publishing.
"""
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import layout  # noqa: E402

SUMS = "SHA256SUMS"
OWN_SUMS = layout.OWN_SUMS  # folders with a SHA256SUMS of their own
# The files the receivers install or look up, first in SHA256SUMS.
MAIN_FILES = layout.RECEIVER_FILES


def sha256(path):
	h = hashlib.sha256()
	with open(path, "rb") as f:
		for chunk in iter(lambda: f.read(65536), b""):
			h.update(chunk)
	return h.hexdigest()


def _all_files(folder):
	found = []
	for root, dirs, files in os.walk(folder):
		dirs.sort()
		for n in files:
			found.append(os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/"))
	return sorted(found)


def files_to_sum(out):
	"""The files SHA256SUMS lists: MAIN_FILES first, then every other file (a folder of OWN_SUMS only by its own
	SHA256SUMS), never SHA256SUMS itself."""
	names = [n for n in MAIN_FILES if os.path.isfile(os.path.join(out, n))]
	for n in _all_files(out):
		own = next((d for d in OWN_SUMS if n.startswith(d + "/")), None)
		if n in names or n == SUMS or (own and n != f"{own}/{SUMS}"):
			continue
		names.append(n)
	return names


def sums(out, names=None):
	"""-> text of SHA256SUMS for the files of OUT_DIR (or the given names, relative to OUT_DIR)."""
	return "".join(f"{sha256(os.path.join(out, n))}  {n}\n" for n in (files_to_sum(out) if names is None else names))


def write_sums(out):
	"""The SHA256SUMS of every folder of OWN_SUMS (every file of that folder), then the one at the top."""
	for folder in OWN_SUMS:
		path = os.path.join(out, *folder.split("/"))
		if os.path.isdir(path):
			text = sums(path, [n for n in _all_files(path) if n != SUMS])
			with open(os.path.join(path, SUMS), "w", encoding="utf-8") as f:
				f.write(text)
	text = sums(out)
	with open(os.path.join(out, SUMS), "w", encoding="utf-8") as f:
		f.write(text)
	return text


def main(argv):
	if len(argv) != 2 or argv[0] != "sums":
		print(__doc__)
		return 2
	write_sums(argv[1])
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
