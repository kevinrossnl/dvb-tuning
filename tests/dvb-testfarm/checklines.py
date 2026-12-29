"""What in_image/inside.sh and vdr/inside.sh say: one line `@@ ID ok|fail|skip|info NOTE` for every check."""
import re

LINE = re.compile(r"^@@ (\S+) (ok|fail|skip|info)\b ?(.*)$", re.MULTILINE)


def read(text):
	"""-> {id: (outcome, note)}. A check that comes twice counts with its worst outcome."""
	found = {}
	for name, outcome, note in LINE.findall(text):
		if found.get(name, ("",))[0] != "fail":
			found[name] = (outcome, note.strip())
	return found


def table(text, columns):
	"""The rows of a table with tabs, without the lines that start with #. A row with too few columns is a mistake."""
	rows = [line.split("\t") for line in text.splitlines() if line and line[0] != "#"]
	for row in rows:
		if len(row) != columns:
			raise ValueError("%d columns instead of %d: %s" % (len(row), columns, "\t".join(row)))
	return rows


def known(text, image):
	"""{check: reason} of the failures of this image that somebody looked at (known-failures.example.tsv)."""
	return {check: reason for name, check, reason in table(text, 3) if name in (image, "*")}


def judge(found, accepted):
	"""-> (the failures that nobody knows, the known ones that do not fail any more)."""
	failed = {name: note for name, (outcome, note) in found.items() if outcome == "fail"}
	new = {name: note for name, note in failed.items() if name not in accepted}
	return new, [name for name in accepted if found.get(name, ("",))[0] == "ok"]
