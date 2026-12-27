#!/usr/bin/env python3
"""Check the new satellites.xml, cables.xml, terrestrial.xml or atsc.xml the way every receiver will, before it is published: the
value checks of the plugin (clients/common/channel_lists_update.py, validate_satellites / validate_network) and the deviation
check against the previous version (deviation / network_deviation; satellites.xml from the history branch, cables.xml
and terrestrial.xml from the results branch). A file a receiver would refuse, or one that differs too much from the
previous version, is not published: more than 10 % of its positions (providers, regions) missing, more than 25 % fewer
or more than twice as many transponders, or (the workflow only, not on the box) more than MAX_CHANGED (10 %) of the
transponders of the previous version with other values (one feed with wrong values, such as swapped FECs, keeps every
line and passes the counts; dvbgen/changes.py and dvbgen/network_changes.py pair the lines as CHANGES.md does).

	checks/previous.py NEW.XML [PREVIOUS.XML] [--force]

The kind of file comes from the name of NEW.XML: cables.xml, terrestrial.xml and atsc.xml (also previous-cables.xml, ...) are
checked as such, any other name as a satellites.xml.

Without PREVIOUS.XML (or when it does not exist: the first run) only the value checks run. --force publishes a big
change anyway (the workflow's input "force", for a change that is meant). Exit code 1 when the file must not be
published, else 0. In a GitHub workflow the findings are shown as annotations.

Before going public (curated/launch.json "pre_launch": true; another file with the
environment variable LAUNCH_FILE): nothing is live, so for cables.xml and terrestrial.xml the deviation of the counts
(providers or regions missing, also per country, and the number of transponders) is reported as a warning and the file
is published; what receivers refuse and the mass value changes still stop it, and satellites.xml keeps every
check, as does atsc.xml. At the launch the flag is set to false (docs/maintainers/when-public.md).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "clients" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import channel_lists_update as receiver  # noqa: E402
from dvbgen import deliveries, parts  # noqa: E402
from dvbgen.formats import enigma2  # noqa: E402

MAX_CHANGED = 0.10  # share of the transponders of the previous version that may get other values in one run
LAUNCH = Path(__file__).resolve().parents[2] / "curated" / "launch.json"


def pre_launch():
	"""True while curated/launch.json (or LAUNCH_FILE) says "pre_launch": true."""
	path = Path(os.environ.get("LAUNCH_FILE") or LAUNCH)
	try:
		return json.loads(path.read_text(encoding="utf-8")).get("pre_launch") is True
	except (OSError, ValueError, AttributeError):
		return False


OTHER_MAX_LOST = 0.25  # of the lists or of the transponders of a file check_other() compares


def check_other(args, d, say, force):
	"""A network list the receivers do not install: read as enigma2 reads it, below the size of the other lists, and at
	most OTHER_MAX_LOST of its lists or transponders gone since the previous version. -> exit code."""
	data = Path(args[0]).read_bytes()
	try:
		reading = enigma2.READERS[d.key](data)
	except ValueError as e:
		say("error", f"{args[0]}: {e}; not published")
		return 1
	names, count = {name for name, _, _ in reading.networks}, sum(map(len, reading.transponders.values()))
	if len(data) > receiver.NET_MAX_BYTES or not count or reading.problems:
		say("error", f"{args[0]}: {len(data)} bytes, {count} transponders, {len(reading.problems)} problems: not published"
			+ "".join(f"; {p}" for p in reading.problems[:3]))
		return 1
	print(f"{args[0]}: {len(names)} {d.units}, {count} transponders")
	if len(args) < 2 or not Path(args[1]).is_file():
		print("no previous version: only the value checks")
		return 0
	before = enigma2.READERS[d.key](Path(args[1]).read_bytes())
	old, old_count = {name for name, _, _ in before.networks}, sum(map(len, before.transponders.values()))
	if len(old - names) <= OTHER_MAX_LOST * len(old) and count >= (1 - OTHER_MAX_LOST) * old_count:
		print(f"close enough to the previous version ({args[1]})")
		return 0
	reason = f"{len(old - names)} of the {len(old)} {d.units} missing, {count} transponders after {old_count}"
	say("warning" if force else "error", f"differs a lot from the previous version, "
		f"{'published anyway (force)' if force else 'not published'}: {reason}")
	return 0 if force else 1


def changed_values(new_path, previous_path, kind):
	"""(lines with other values, lines in the previous version): the transponders that CHANGES.md lists as changed."""
	if kind:
		from dvbgen import network_changes as netchanges
		from dvbgen.formats import networkxml
		delivery = receiver.NETWORK_FILES[kind]["delivery"]
		old, new = networkxml.read(str(previous_path), delivery), networkxml.read(str(new_path), delivery)
		entries = netchanges.compare(old, new, delivery)
	else:
		from dvbgen import changes
		from dvbgen.formats import satxml
		old, new = satxml.read(str(previous_path)), satxml.read(str(new_path))
		entries = changes.compare(old, new)
	total = sum(len(x.transponders) for x in old)
	return sum(len(e["changed"]) for e in entries), total


def value_reason(new_path, previous_path, kind):
	"""The reason to stop for too many value changes, or ""."""
	changed, total = changed_values(new_path, previous_path, kind)
	if total and changed / total > MAX_CHANGED:
		return (f"{changed} of the {total} transponders with other values ({100 * changed / total:.1f} %, more than "
			f"{100 * MAX_CHANGED:g} %)")
	return ""


def main(argv):
	args = [a for a in argv if a != "--force"]
	force = "--force" in argv
	if not args or args[0].startswith("-") or len(args) > 2:
		print(__doc__)
		return 2
	annotate = os.environ.get("GITHUB_ACTIONS") == "true"

	def say(level, text):
		print(f"::{level}::{text}" if annotate else f"{level}: {text}")

	other = next((d for d in deliveries.NETWORKS if Path(args[0]).name.endswith(d.filename)
		and d.folder not in receiver.NETWORK_FILES), None)
	if other:  # a list the receiver tool of this repository does not install yet
		return check_other(args, other, say, force)
	data = Path(args[0]).read_bytes()
	kind = next((k for k in receiver.NETWORK_FILES if Path(args[0]).name.endswith(receiver.NETWORK_FILES[k]["file"])), None)
	if kind and len(data) > receiver.NET_MAX_BYTES:
		say("warning", f"{args[0]} is {len(data)} bytes, above the {receiver.NET_MAX_BYTES} bytes the receivers accept: "
			"the full list stays frozen at the last version below it, the lists per country are published (dvbgen/parts.py)")
	try:
		info = (receiver.validate_network(data, kind, max_bytes=parts.MERGED_LIMIT) if kind
			else receiver.validate_satellites(data))
	except receiver.UploadError as e:
		say("error", f"receivers would refuse {args[0]}: {e}; not published")
		return 1
	if kind:
		# the lists of possible channels are calculated, so they are there also when every source is missing
		found = info["networks"] - data.count(b':possible" ')
		least = receiver.NET_MIN_NETWORKS
		if kind == "terrestrial" and found < least:
			say("error", f"{args[0]} has {found} {receiver.NETWORK_FILES[kind]['networks']} next to the lists of possible channels, at least {least} expected; not published")
			return 1
		print(f"{args[0]}: {info['networks']} {receiver.NETWORK_FILES[kind]['networks']}, {info['transponders']} transponders")
	else:
		print(f"{args[0]}: {info['satellites']} satellites, {info['transponders']} transponders, {len(info['positions'])} positions")
	previous = Path(args[1]) if len(args) == 2 else None
	if previous is None or not previous.is_file():
		print("no previous version: only the value checks")
		return 0
	reason = (receiver.network_deviation(info, previous.read_bytes(), kind) if kind
		else receiver.deviation(info, previous.read_bytes()))
	if not reason and kind in parts.KINDS:  # atsc.xml has no lists per country
		try:
			gone = {}
			lost = parts.country_losses(data, previous.read_bytes(), kind, gone)
		except ValueError as e:
			lost = []
			say("warning", f"the countries could not be compared with the previous version ({e})")
		if lost:
			reason = "; ".join(f"{lost_n} of the {of} {receiver.NETWORK_FILES[kind]['networks']} of {code} missing ({', '.join(gone[code][:5])}{', ...' if lost_n > 5 else ''})"
				for code, lost_n, of in lost) + (f" (more than {100 * parts.COUNTRY_MAX_LOST:g} % and at least "
				f"{parts.COUNTRY_MIN_LOST} of one country)")
	if reason and kind in parts.KINDS and pre_launch():
		say("warning", f"differs a lot from the previous version, published anyway because the project is not public "
			f"yet (curated/launch.json pre_launch; before going public): {reason}")
		reason = ""
	if not reason:
		try:
			reason = value_reason(args[0], previous, kind)
		except (ValueError, OSError) as e:
			say("warning", f"the values could not be compared with the previous version ({e}); counts only")
	if not reason:
		print(f"close enough to the previous version ({previous})")
		return 0
	if force:
		say("warning", f"differs a lot from the previous version, published anyway (force): {reason}")
		return 0
	say("error", f"differs too much from the previous version, not published: {reason}. Receivers would ask before "
		"installing it. Check the sources; if the change is meant, run the workflow by hand with force.")
	return 1


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
