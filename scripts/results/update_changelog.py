#!/usr/bin/env python3
"""The changelog of the history branch: the whole text of every change per month, and a list of the last runs.

	update_changelog.py BEFORE OUT CHANGES.md satellites-changes.json "2026-12-13 12:00 UTC" [--also cables-changes.json ...] [--max 100]

BEFORE: a folder with CHANGELOG.md and changelog/ of the branch (missing: the first run). OUT gets the files that are new or changed:

- changelog/<YYYY-MM>.md: CHANGES.md of every run of that month that changed something, newest first, with every satellite and region
  (CHANGES.md itself counts what is past its limit; the full changes file next to the *-changes.json has them). A file that would
  grow past MAX_BYTES is closed and the next one is <YYYY-MM>-2.md, -3.md, ...; one run that is larger goes on in the files after it.
- CHANGELOG.md: one line per run, newest first, with a link to its entry. At most --max runs; the older ones are in changelog/.

CHANGES.md has a section per file (## Satellites, ## Cable, ## Terrestrial, ## ATSC); in the changelog they sit one level under
the date of the run. A run without changes in any of the files (--also: a missing file is skipped) writes nothing but CHANGELOG.md as it was;
a changes file whose "checked" differs from its "generated" is the last change of an earlier run, kept by a run without
changes, and counts as no change. Unless that change is newer than the newest entry: then the earlier run published on
the results branch, but not on the history branch, and its change is added now.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen.changes import full_name, has_changes, items_markdown, md_escape, rest_markdown  # noqa: E402

INDEX = "CHANGELOG.md"
FOLDER = "changelog"
MAX_BYTES = 400 * 1024  # of one file of changelog/: GitHub shows no Markdown above 512 KB
TITLE = ("# Changelog of satellites.xml, cables.xml, terrestrial.xml and atsc.xml\n\nThe last {limit} runs that changed something, newest first. "
	"Every run, month by month: [changelog/](changelog/).\n")
LINE = re.compile(r"^- \[([^\]]+)\]\(changelog/")
COUNTS = (("new", "new_transponders"), ("removed", "removed_transponders"), ("changed", "changed_transponders"))


def runs_of(index):
	"""The lines of the runs in CHANGELOG.md, newest first."""
	return [line for line in (index or "").splitlines() if LINE.match(line)]


def demote(md):
	"""Headings one level down when the text has sections of its own (## Satellites, ...), so they sit under the date."""
	if not ("\n" + md).count("\n## "):
		return md
	return "\n".join("#" + line if line.startswith("#") else line for line in md.splitlines()) + "\n"


def file_of(change):
	return str(change.get("file") or "satellites.xml")


def missed(change, runs):
	"""Is this kept change of a list newer than the newest run of the changelog (dates as text: 2026-12-13 12:00 UTC)?"""
	if not has_changes(change):
		return False
	return str(change.get("generated", "")) > (LINE.match(runs[0]).group(1) if runs else "")


def section(change, names):
	"""The whole change of a list, for a run whose CHANGES.md does not have it."""
	out = f"**{md_escape(change.get('summary', ''))}** (changed in the run of {change['generated']})\n"
	items = items_markdown(change.get("satellites") or change.get("networks") or [], names)
	return f"{out}\n{items}" if items else out


def name_missed(md, change, names):
	"""CHANGES.md of a run that changed other lists says "No changes." for this one: its change instead."""
	heading = rf"^(## [^\n]*\({re.escape(file_of(change))}\)\n\n)No changes\.$"
	return re.sub(heading, lambda m: m.group(1) + section(change, names), md, flags=re.M)


def whole(md, change, names):
	"""CHANGES.md with every satellite or region of a list instead of the line that counts the ones it does not name."""
	name = full_name(file_of(change).replace(".xml", "-changes.json"))
	return re.sub(rf"^And [^\n]*`metadata/{re.escape(name)}`[^\n]*$", lambda m: rest_markdown(change, names).rstrip() or m.group(0), md, flags=re.M)


def short(changes):
	"""What a run changed, in one line: "satellites 3 removed; terrestrial 12 new, 5 changed"."""
	out = []
	for c in changes:
		counts = c.get("counts") or {}
		found = [f"{counts[key]} {word}" for word, key in COUNTS if counts.get(key)]
		what = "first version" if c.get("first_version") else ", ".join(found) or "other names"
		out.append(f"{file_of(c).removesuffix('.xml')} {what}")
	return "; ".join(out)


def anchor(when):
	"""The anchor GitHub gives the heading of a run."""
	return re.sub(r"[^\w -]", "", when.lower()).replace(" ", "-")


def part_name(month, number):
	return f"{FOLDER}/{month}.md" if number == 1 else f"{FOLDER}/{month}-{number}.md"


def month_title(month, number):
	if number == 1:
		return f"# Changes of {month}\n\nNewest first. [The last runs](../{INDEX}).\n"
	before = part_name(month, number - 1).split("/")[1]
	return f"# Changes of {month}, part {number}\n\nNewest first. [The part before]({before}) · [the last runs](../{INDEX}).\n"


def size(text):
	return len(text.encode("utf-8"))


def pieces(entry, room):
	"""An entry in pieces of at most room bytes, cut in front of a heading, else between two lines. A piece after the first says
	of which run and which list it is the rest."""
	head, out, now, part_of = entry.split("\n", 1)[0], [], "", ""
	for block in re.split(r"(?m)^(?=#{2,4} )", entry):
		if now and size(now + block) > room:
			out.append(now)
			now = f"{head}, continued\n\n" + (f"{part_of}, continued\n\n" if part_of and not block.startswith("### ") else "")
		if block.startswith("### "):
			part_of = block.split("\n", 1)[0]
		for line in block.splitlines(keepends=True) if size(now + block) > room else [block]:
			if size(now + line) > room and now.strip():
				out.append(now)
				now = f"{head}, continued\n\n" + (f"{part_of}, continued\n\n" if part_of else "")
			now += line
	return [*out, now]


def add_to_month(before, month, entry, max_bytes=MAX_BYTES):
	"""-> [(path, text)] of the files of the month that get the entry, on top: the last one of the month, or a next one when it is full.
	An entry that is larger than a whole file goes on in the files after it. before: {path: text} of changelog/."""
	number = 1
	while part_name(month, number + 1) in before:
		number += 1
	old = before.get(part_name(month, number), "")
	title = month_title(month, number)
	body = old[len(title):] if old.startswith(title) else old
	if old and size(title + "\n" + entry + body) > max_bytes:
		number, body = number + 1, ""
	if size(month_title(month, number) + "\n" + entry + body) <= max_bytes:
		return [(part_name(month, number), month_title(month, number) + "\n" + entry + body)]
	found = pieces(entry, max_bytes - size(month_title(month, number + 99)) - 100)  # 100: the line to the next file
	out = []
	for i, piece in enumerate(found):
		path = part_name(month, number + i)
		link = f"\nContinued in [the next file]({part_name(month, number + i + 1).split('/')[1]}).\n" if i + 1 < len(found) else ""
		out.append((path, month_title(month, number + i) + "\n" + piece.rstrip("\n") + "\n" + link))
	return out


def update(before, changes_md, changes, when, limit=100, max_bytes=MAX_BYTES, names=None):
	"""before: {path: text} of the branch; changes: the full changes files of the run; names: {ID: name} of the regions.
	-> {path: text}, the files to write."""
	index = before.get(INDEX, "")
	runs, own = runs_of(index), []
	for c in changes:
		if c.get("checked", c.get("generated")) == c.get("generated"):
			own += [c] if has_changes(c) else []
		elif missed(c, runs):
			own.append(c)
			changes_md = name_missed(changes_md, c, names)
		# else: the last change of an earlier run, kept and checked again: it is in the changelog already
	title = TITLE.format(limit=limit)
	if not own:
		return {INDEX: index or title}
	md = re.sub(r"^Last change: [^\n]*\n\n?", "", changes_md, count=1)  # the date is the heading of the entry
	for c in own:
		md = whole(md, c, names)
	files = add_to_month(before, when[:7], f"## {when}\n\n{demote(md).strip()}\n", max_bytes)
	runs.insert(0, f"- [{when}]({files[0][0]}#{anchor(when)}): {short(own)}")
	return {**dict(files), INDEX: title + "\n" + "\n".join(runs[:limit]) + "\n"}


def read_before(folder):
	paths = [Path(folder) / INDEX, *sorted((Path(folder) / FOLDER).glob("*.md"))]
	return {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8") for p in paths if p.is_file()}


def read_change(path):
	"""The changes file at path; next to the one for the receivers is the full one, with every line and its reason."""
	path = Path(path)
	full = path.with_name(full_name(path.name))
	return json.loads((full if full.is_file() else path).read_text(encoding="utf-8"))


def region_names(paths):
	"""{ID: name} from the regions files next to the changes files."""
	out = {}
	for path in paths:
		regions = Path(path).with_name(Path(path).name.replace("-changes.json", "-regions.json"))
		if regions.name.endswith("-regions.json") and regions.is_file():
			out.update((r["id"], r["name"]) for r in json.loads(regions.read_text(encoding="utf-8"))["regions"])
	return out


def main(argv):
	limit = 100
	also = []
	while "--also" in argv:
		i = argv.index("--also")
		also.append(argv[i + 1])
		del argv[i:i + 2]
	if "--max" in argv:
		i = argv.index("--max")
		limit = int(argv[i + 1])
		del argv[i:i + 2]
	if len(argv) != 5 or not re.match(r"^\d{4}-\d{2}-\d{2} ", argv[4]):
		print(__doc__, file=sys.stderr)
		return 2
	before, out, md_path, json_path, when = argv
	changes = [read_change(json_path)]
	for path in also:
		try:
			changes.append(read_change(path))
		except OSError:
			continue
	for path, text in update(read_before(before), Path(md_path).read_text(encoding="utf-8"), changes, when, limit,
			names=region_names([json_path, *also])).items():
		target = Path(out) / path
		target.parent.mkdir(parents=True, exist_ok=True)
		target.write_text(text, encoding="utf-8")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
