#!/usr/bin/env python3
"""The cable and terrestrial feeds of official sources (dvbgen/official/, docs/sources/cables-terrestrial-official.md).

	cables-terrestrial/sources.py fetch OUT_DIR [--only NAME,...] [--requests FILE] [--previous ZIP]
		download every source (robots.txt first, Crawl-delay, one request at a time, size limits; a refusal or bot
		check is reported and never worked around) into OUT_DIR with index.json. Never fails the run. A source is asked
		at most once a week: only when the record of requests (FILE, OUT_DIR/requests.json of the last run) and the
		feeds of the last run (ZIP) show that its last request, failed ones too, is long enough ago, or when it is new
		(a changed parser waits for that week too); OUT_DIR/requests.json is the new record. --only: ask these sources now and no
		others (at-rtr still never more than once in 7 days); a name that is no source of the workflow is an error.
	cables-terrestrial/sources.py export RAW_DIR OUT_DIR [--previous ZIP] [--baseline FILE] [--force]
		one feed per source (OUT_DIR/cables/<name>.json, OUT_DIR/terrestrial/<name>.json) and the zip for the cache
		branch (OUT_DIR/cables-terrestrial-feeds.zip); a feed the guard refuses keeps the previous one (from ZIP) and is
		listed in OUT_DIR/refused.txt; a source that could not be fetched and a feed with rows the parser did not understand
		in OUT_DIR/alerts.txt.
	cables-terrestrial/sources.py unpack ZIP|- DIR [--maintainers FEEDS_DIR]
		every cable and terrestrial feed into DIR (only what the feed reader accepts), for scripts/results/compare.sh: the
		feeds of the zip of the cache branch (- or a missing file: none) and, with --maintainers (inputs/feeds/ of this
		repository), the feeds the maintainers deliver (such as ČTÚ and Ofcom).
	cables-terrestrial/sources.py compare FEEDS_DIR [--cables FILE] [--terrestrial FILE] [--label TEXT]
		the feeds next to a cables.xml / terrestrial.xml (markdown; information only).
	cables-terrestrial/sources.py summary OUT_DIR/index.json
		the state of every feed of an export as a markdown table (the job summary of the workflow).
	cables-terrestrial/sources.py baseline FEEDS_DIR [--out FILE]
		write the guard baseline (dvbgen/official/guard-baseline.json) from feeds that are right (by hand).

Workflow cables-terrestrial-sources.yml runs fetch and export weekly (not the sources the maintainers deliver); the
results workflow runs unpack (both kinds of feeds, the same weights and rules), and
scripts/results/compare.sh gives the feeds to the generator (`python3 -m dvbgen networks --feeds`), which reports them and lets
them vote only with the setting CABLES_TERRESTRIAL_FEEDS_VOTE on (dvbgen/official/vote.py).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen.formats import networkxml  # noqa: E402
from dvbgen.official import compare, feeds, guard, registry  # noqa: E402


def option(argv, name, default=None):
	if name in argv:
		i = argv.index(name)
		value = argv[i + 1]
		del argv[i:i + 2]
		return value
	for arg in argv:  # --name=value: a value typed by a person, one argument whatever it holds
		if arg.startswith(name + "="):
			argv.remove(arg)
			return arg[len(name) + 1:]
	return default


def flag(argv, name):
	if name in argv:
		argv.remove(name)
		return True
	return False


def summary(path):
	"""The feeds of an export's index.json as a markdown table, and what the parsers counted (rows left out and why); no "::"
	from a note reaches the log."""
	with open(path, encoding="utf-8") as f:
		entries = json.load(f).get("feeds", {})
	rows = ["| Feed | State | Networks | Lines | Note |", "|---|---|---|---|---|"]
	for name, e in entries.items():
		cells = [name, e.get("state", ""), e.get("networks", ""), e.get("transponders", ""), e.get("note", "")]
		rows.append("| " + " | ".join(guard.log_text(c).replace("|", "/") for c in cells) + " |")
	counted = [f"- {name}: " + guard.log_text("; ".join(f"{n} {what}" for what, n in e["counts"].items()))
		for name, e in entries.items() if e.get("counts")]
	if counted:
		rows += ["", "<details>", "<summary>What the parsers left out or counted</summary>", "", *counted, "", "</details>"]
	return "\n".join(rows)


def main(argv):
	if not argv or argv[0] not in ("fetch", "export", "unpack", "compare", "baseline", "summary"):
		print(__doc__)
		return 2
	command, argv = argv[0], argv[1:]
	if command == "fetch":
		only = option(argv, "--only")
		requests, previous = option(argv, "--requests"), option(argv, "--previous")
		names = {n.strip() for n in only.split(",") if n.strip()} if only else set()
		unknown = sorted(names - {s.name for s in registry.WORKFLOW})
		if unknown or (only and not names):
			print("not a source this workflow asks: " + guard.log_text(", ".join(unknown) or "(empty)") + " (known: "
				+ ", ".join(sorted(s.name for s in registry.WORKFLOW)) + ")")
			return 2
		feeds.fetch(argv[0], only=names or None, requests=requests, previous=previous)
		return 0
	if command == "export":
		previous, baseline = option(argv, "--previous"), option(argv, "--baseline", guard.BASELINE)
		feeds.export(argv[0], argv[1], previous, baseline, flag(argv, "--force"))
		return 0
	if command == "unpack":
		maintainers = option(argv, "--maintainers")
		zip_path = argv[0] if argv[0] != "-" and os.path.exists(argv[0]) else None
		try:
			n = feeds.unpack(zip_path, argv[1], maintainers=maintainers)
		except ValueError as e:
			print(f"::error::{e}", file=sys.stderr)
			return 1
		print(f"{n} cable/terrestrial feeds")
		return 0
	if command == "summary":
		print(summary(argv[0]))
		return 0
	found = feeds.read_folder(argv[0])
	if command == "baseline":
		guard.write_baseline({path: lines for path, _, lines in found}, option(argv, "--out", guard.BASELINE))
		return 0
	files = {"cable": option(argv, "--cables"), "terrestrial": option(argv, "--terrestrial")}
	label = option(argv, "--label", "cables.xml / terrestrial.xml")
	results = []
	for path, header, lines in found:
		file = files.get(header["delivery"])
		if file and os.path.exists(file):
			results.append((path, header["delivery"], compare.compare(lines, networkxml.read(file, header["delivery"]), header["delivery"])))
	print("\n".join(compare.markdown(results, label)))
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
