#!/usr/bin/env python3
"""The release notes of one version: its entry in the "Changes" section of docs/plugin/releases.md.

	release_notes.py VERSION [FILE]   (default docs/plugin/releases.md)

An entry is a list item that starts with "- VERSION " (or "- VERSION:"), with its indented continuation lines.
Indented items ("  - ...") stay items of their own in the notes, after an empty line; the continuation lines of a line
or an item are joined to it. Exit code 1 when the version has no entry, so a release without notes fails.
"""
import os
import re
import sys

README = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "plugin", "releases.md")


def notes(version, text):
	m = re.search(r"^## Changes\n(.*?)(?=(?:^## )|\Z)", text, re.M | re.S)
	if not m:
		return None
	lines, found = [], False
	for line in m.group(1).splitlines():
		if line.startswith("- "):
			if found:
				break
			found = re.match(r"- " + re.escape(version) + r"[ :]", line + " ") is not None
			if found:
				lines.append(line[2:])
		elif found:
			if not line.strip():
				break
			if line.strip().startswith("- "):
				if not any(l.startswith("- ") for l in lines):
					lines.append("")
				lines.append(line.strip())
			else:
				lines[-1] += " " + line.strip()
	return "\n".join(lines) if lines else None


def main(argv):
	if not argv:
		print(__doc__)
		return 2
	version = argv[0].lstrip("v")
	with open(argv[1] if len(argv) > 1 else README, encoding="utf-8") as f:
		text = notes(version, f.read())
	if not text:
		print(f"error: no entry for {version} under Changes in docs/plugin/releases.md", file=sys.stderr)
		return 1
	print(text)
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
