#!/usr/bin/env python3
"""Keep transponders that left satellites.xml until they have been missing long enough (dvbgen/retention.py).

	satellites/keep_missing.py apply OUT_DIR --previous PREVIOUS.xml [--state satellites-retention.json] [--days N] [--today YYYY-MM-DD]
		[--names curated/satellites/names.json]
	satellites/keep_missing.py annotate OUT_DIR

apply (after combine): adds the transponders of PREVIOUS.xml that are missing from OUT_DIR/satellites.xml back, until
they have been missing on N different days in a row (default: REMOVE_AFTER_DAYS, else 3), in the order of --names
(dvbgen/names.py; without it, or for positions it does not list, by position); writes the new state to
OUT_DIR/satellites-retention.json, adds the kept transponders to OUT_DIR/satellites-provenance.json (without sources, with "kept_days") and
the section "Kept for now" to OUT_DIR/README.md, and a row per line to the page of its position. Without PREVIOUS.xml (first run) nothing is kept. The state says of every line
that was removed why (dvbgen/removals.py): from the file "combine" left in OUT_DIR, and the last sources from the provenance in
previous-results/ next to PREVIOUS.xml.
annotate (after `dvbgen changes`): adds what was kept to OUT_DIR/CHANGES.md and
OUT_DIR/satellites-changes.json ("kept": transponders kept for now, "remove_after_days").
"""
import json
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dvbgen import names, provenance, removals, report_pages as pages, retention  # noqa: E402
from dvbgen.model import Transponder  # noqa: E402
from dvbgen.formats import satxml  # noqa: E402
from dvbgen.line_text import full_line  # noqa: E402


def option(argv, name, default=None):
	return argv[argv.index(name) + 1] if name in argv else default


def load_json(path, default):
	try:
		with open(path, encoding="utf-8") as f:
			return json.load(f)
	except (OSError, ValueError, TypeError):
		return default


def apply(out, argv):
	days = int(option(argv, "--days", os.environ.get("REMOVE_AFTER_DAYS") or retention.DEFAULT_DAYS))
	today = date.fromisoformat(option(argv, "--today")) if option(argv, "--today") else None
	previous_path, state_path = option(argv, "--previous"), option(argv, "--state")
	xml_path = os.path.join(out, "satellites.xml")
	text = Path(xml_path).read_text(encoding="utf-8")
	new = satxml.parse(text)
	previous = satxml.read(previous_path) if previous_path and os.path.exists(previous_path) else []
	state = load_json(state_path, {}) if state_path else {}
	sats, new_state, kept, removed = retention.apply(previous, new, state, days, today,
		last=removals.last_sources(previous_path, "satellites", "position"))
	why = removals.take_missing(out)
	for r in removed:
		found = why(r["position"], Transponder(**r["values"]))
		r.update(found, last_sources=r.get("last_sources") or found.get("listed_by") or [])
	new_state["kept"], new_state["removed"] = kept, removed
	listed = names.read(option(argv, "--names"), "satellites")
	if listed is not None:
		by = {s.position: s for s in sats}
		sats = [by[p] for p in names.order(by, [e["position"] for e in listed])]
	if kept:
		Path(xml_path).write_text(satxml.format(sats, header=satxml.header_line(text)), encoding="utf-8")
		provenance.add_kept(os.path.join(out, provenance.file_name("satellites")), kept)
	with open(os.path.join(out, "satellites-retention.json"), "w", encoding="utf-8") as f:
		json.dump(new_state, f, indent=1, ensure_ascii=False)
		f.write("\n")
	for e in new_state["missing"]:  # "Waiting to be removed" on the page of the position
		line = Transponder(**e["transponder"])
		pages.add("satellites", pages.satellite_code(e["position"], line.frequency), "kept", ("Position", "Line", "Waiting", "Last listed by"),
			[(pages.position_name(e["position"], line.frequency), full_line(line), f"day {len(e['days'])} of {days}",
				", ".join(e.get("last_sources") or []) or None)])
	if os.path.exists(os.path.join(out, "README.md")):
		with open(os.path.join(out, "README.md"), "a", encoding="utf-8") as f:
			f.write("\n" + "\n".join(retention.report_markdown(kept, removed, days)) + "\n")
	print(f"kept {len(kept)} missing transponders for now, removed {len(removed)} after {days} days")
	return 0


def annotate(out):
	state = load_json(os.path.join(out, "satellites-retention.json"), {})
	kept = state.get("kept", [])
	days = state.get("remove_after_days", retention.DEFAULT_DAYS)
	block = retention.changes_markdown(kept, days)
	if block:
		with open(os.path.join(out, "CHANGES.md"), "a", encoding="utf-8") as f:
			f.write(block)
	path = os.path.join(out, "satellites-changes.json")
	data = load_json(path, None)
	if isinstance(data, dict):
		data["kept"] = len(kept)
		data["remove_after_days"] = days
		with open(path, "w", encoding="utf-8") as f:
			json.dump(data, f, indent=1, ensure_ascii=False)
			f.write("\n")
	return 0


def main(argv):
	if len(argv) < 2 or argv[0] not in ("apply", "annotate"):
		print(__doc__)
		return 2
	return apply(argv[1], argv[2:]) if argv[0] == "apply" else annotate(argv[1])


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
