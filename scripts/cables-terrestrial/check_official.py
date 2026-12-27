#!/usr/bin/env python3
"""Compare terrestrial.xml with the official transmitter lists of a few countries (information only, never a vote).

	cables-terrestrial/check_official.py fetch OUT_DIR [--feeds DIR]
		the input of "check" in OUT_DIR: the feeds of the sources only the maintainers can read (ČTÚ, Ofcom), copied from DIR
		(inputs/feeds/ of this repository). No source is asked: the others have a feed of the workflow
		cables-terrestrial-sources (Source.workflow_feed: FI, ES), which "check" reads from its --feeds. Never fails the run.
	cables-terrestrial/check_official.py check TERRESTRIAL_XML OFFICIAL_DIR [--report README.md] [--json out.json] [--previous PREVIOUS.json]
			[--feeds FEEDS_DIR]
		per country: the frequencies (channels) the regulator lists against the ones of that country in
		terrestrial.xml; the differences are appended to the report as the section "Official terrestrial frequencies".
		--feeds: the unpacked feeds of the run (cables-terrestrial/sources.py unpack): the state of every terrestrial
		feed goes to the JSON too ("feeds"), so it names every source of the run once.

The sources, their terms and the attribution they ask for are in dvbgen/official/ (docs/sources/attribution.md).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import official  # noqa: E402


def option(argv, name, default=None):
	if name in argv:
		i = argv.index(name)
		value = argv[i + 1]
		del argv[i:i + 2]
		return value
	return default


def main(argv):
	if not argv or argv[0] not in ("fetch", "check"):
		print(__doc__)
		return 2
	command, argv = argv[0], argv[1:]
	if command == "fetch":
		feeds = option(argv, "--feeds")
		index = official.collect(argv[0], feeds)
		for country, entry in sorted(index.get("sources", {}).items()):
			print(f"official {country}: " + (f"error {entry['error']}" if entry.get("error")
				else entry.get("date") or "from the feed of the workflow"))
		return 0
	report, json_out, previous_path = option(argv, "--report"), option(argv, "--json"), option(argv, "--previous")
	result = official.check(argv[0], argv[1], option(argv, "--feeds"))
	previous = None
	if previous_path and os.path.exists(previous_path):
		try:
			with open(previous_path, encoding="utf-8") as f:
				previous = json.load(f)
		except ValueError:
			previous = None
	text = "\n".join(official.markdown(result, previous)) + "\n"
	if report:
		with open(report, "a", encoding="utf-8") as f:
			f.write("\n" + text)
	else:
		print(text)
	if json_out:
		with open(json_out, "w", encoding="utf-8") as f:
			json.dump(result, f, indent=1, ensure_ascii=False)
			f.write("\n")
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
