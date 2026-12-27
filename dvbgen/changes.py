"""What changed between two satellites.xml files, in plain language for users.

	python3 -m dvbgen changes --old OLD.xml --new NEW.xml [--provenance satellites-provenance.json] [--out CHANGES.md] [--json satellites-changes.json]

Markdown: one summary line ("3 satellites changed: 2 new transponders on Astra 19.2E, ..."), then per satellite a short
list ("New: 12188 H (DVB-S2, 29900)", "Removed: ...", "Changed: 11914 H symbol rate 27500 -> 29900"). Technical values
(FEC, modulation, MIS/PLS/T2MI) are only named when they changed. The sources of new and changed transponders are in a
collapsed <details> block. The JSON (format in docs/data/changes.md) has every line; keep_last_run makes from it the small file the receivers
read (for_receivers: metadata/satellites-changes.json) and keeps it whole as satellites-changes-full.json.
"""
import json
import os
import re

from . import deliveries, provenance, removals
from .markdown_text import escape as md_escape
from .model import FEC, MODULATIONS, POL_LETTERS, SYSTEMS, band

FORMAT = 1
MAX_LINES = 20  # per satellite in the file the receivers read (for_receivers); the full file has every line
MAX_SATELLITES_MD = 100  # satellites with their lines in CHANGES.md; the rest are counted, the changelog has them all
MAX_NETWORKS_MD = 100  # the same for providers, regions and lists

FEC_NAMES = {v: k for k, v in FEC.items()}
SYSTEM_NAMES = {v: k for k, v in SYSTEMS.items()}
MODULATION_NAMES = {v: k for k, v in MODULATIONS.items()}
FIELDS = (  # (attribute, label, how to show a value)
	("symbol_rate", "symbol rate", lambda v: str(v // 1000)),
	("fec_inner", "FEC", lambda v: FEC_NAMES.get(v, str(v))),
	("system", "system", lambda v: SYSTEM_NAMES.get(v, str(v))),
	("modulation", "modulation", lambda v: MODULATION_NAMES.get(v, str(v))),
	("pls_mode", "PLS mode", str),
	("pls_code", "PLS code", str),
	("t2mi_pid", "T2MI PID", str),
)
POSITION_PREFIX = re.compile(r"^\s*(\d{1,3}(?:\.\d)?\s?[EW])\b\s*")
BAND_PREFIX = re.compile(r"^(C|Ku|Ka)-band\s+", re.I)


def degrees(position):
	"""Display position of a satellites.xml position (tenths, west negative, C band +1 and Ka band +2 step away)."""
	return f"{abs(position) / 10:.1f}{'W' if position < 0 else 'E'}"


def display_name(sat):
	"""'19.2E Astra 1KR/1L/1M/1N' -> 'Astra 1KR/1L/1M/1N 19.2E', '177.0W C-band NSS 9' -> 'NSS 9 177.0W (C-band)':
	the name first, then the position, then the band when the file names it."""
	name = sat.name or ""
	m = POSITION_PREFIX.match(name)
	where = m.group(1).replace(" ", "") if m else degrees(sat.position)
	rest = name[m.end():] if m else name
	b = BAND_PREFIX.match(rest)
	suffix = f" ({b.group(1)}-band)" if b else ""
	rest = rest[b.end():] if b else rest
	return (f"{rest} {where}" if rest else where) + suffix


def key(tp):
	return (tp.frequency, tp.polarization, tp.is_id, tp.t2mi_plp_id)


def label(tp):
	text = f"{tp.frequency // 1000} {POL_LETTERS[tp.polarization]}"
	if tp.is_id is not None:
		text += f" MIS {tp.is_id}"
	if tp.t2mi_plp_id is not None:
		text += f" PLP {tp.t2mi_plp_id}"
	return text


def short(tp):
	return f"{label(tp)} ({SYSTEM_NAMES.get(tp.system, tp.system)}, {tp.symbol_rate // 1000})"


def differences(old, new):
	"""-> list of 'symbol rate 27500 → 29900' for the fields that changed."""
	out = []
	if old.frequency != new.frequency:
		whole = old.frequency // 1000 != new.frequency // 1000
		out.append("frequency " + " → ".join(str(t.frequency // 1000) if whole else f"{t.frequency / 1000:.3f}" for t in (old, new)))
	for attr, name, show in FIELDS:
		a, b = getattr(old, attr), getattr(new, attr)
		if a != b:
			out.append(f"{name} {'none' if a is None else show(a)} → {'none' if b is None else show(b)}")
	return out


def source_group(name):
	"""Receiver scans are named <account>/<receiver>; users only need to know it was a receiver scan."""
	return "receiver scans" if "/" in name else name


def load_provenance(path):
	"""(position, label) -> sorted source groups, from the provenance of satellites.xml (dvbgen/provenance.py)."""
	return {(e.get("position"), e.get("transponder")): sorted({source_group(s) for s in e.get("sources", [])})
		for e in provenance.read(path)}


def _paired(old, new):
	"""The lines of two versions of a satellite: (added, removed, [(old line, new line)] of the same transponder with other
	values). One to one, as the retention pairs them (retention.pairs()): several lines on one frequency are each their own."""
	from .retention import pairs
	left, added = sorted(old, key=_line_order), []
	for tp in sorted(new, key=_line_order):  # the identical lines first: most of a list, and cheap
		if tp in left:
			left.remove(tp)
		else:
			added.append(tp)
	found = pairs(left, added)
	return ([tp for j, tp in enumerate(added) if j not in found], [tp for i, tp in enumerate(left) if i not in found.values()],
		[(left[i], added[j]) for j, i in found.items()])


def compare(old_sats, new_sats, provenance=None, why=None):
	"""-> list of satellite entries (dicts), west to east, only satellites with a change. why(position, transponder): the reason
	of a removed line (removals.from_state()); without it the entries have no "why"."""
	provenance = provenance or {}
	old_by, new_by = {s.position: s for s in old_sats}, {s.position: s for s in new_sats}
	out = []
	for position in sorted(set(old_by) | set(new_by)):
		o, n = old_by.get(position), new_by.get(position)
		sat = n or o
		entry = {"position": position, "name": display_name(sat), "sat_name": sat.name, "band": band_of(sat),
			"status": "changed", "new": [], "removed": [], "changed": [], "sources": {}}
		if o is None:
			entry["status"] = "new"
		elif n is None:
			entry["status"] = "removed"
		elif o.name != n.name:
			entry["renamed_from"] = display_name(o)
		added, removed, pairs = _paired(o.transponders if o else [], n.transponders if n else [])
		changed = [(new, differences(old, new)) for old, new in pairs]
		entry["new"] = [short(t) for t in sorted(added, key=key_of)]
		entry["removed"] = [short(t) for t in sorted(removed, key=key_of)]
		if why is not None and removed:
			entry["why"] = [removals.finish(short(t), found, found.get("last_sources")) for t in sorted(removed, key=key_of)
				for found in [why(position, t)]]
		entry["changed"] = [f"{label(t)} " + ", ".join(d) for t, d in sorted(changed, key=lambda c: key_of(c[0]))]
		for t in added + [t for t, _ in changed]:
			src = provenance.get((position, t.label()))
			if src:
				entry["sources"][label(t)] = src
		if entry["status"] != "changed" or entry["new"] or entry["removed"] or entry["changed"] or "renamed_from" in entry:
			out.append(entry)
	return out


def band_of(sat):
	return band(sat.transponders[0].frequency) if sat.transponders else ""


def sort_key(k):
	return (k[0], k[1], -1 if k[2] is None else k[2], -1 if k[3] is None else k[3])


def key_of(tp):
	return sort_key(key(tp))


def _line_order(tp):
	"""The order of the lines whatever their order in the file."""
	return key_of(tp) + tuple(-1 if getattr(tp, f[0]) is None else getattr(tp, f[0]) for f in FIELDS)


def plural(n, word):
	return f"{n} {word}" + ("" if n == 1 else "s")


def entry_phrase(e):
	if e["status"] == "new":
		return f"new satellite {e['name']} ({plural(len(e['new']), 'transponder')})"
	if e["status"] == "removed":
		return f"{e['name']} removed"
	parts = []
	if e["new"]:
		parts.append(f"{len(e['new'])} new")
	if e["removed"]:
		parts.append(f"{len(e['removed'])} removed")
	if e["changed"]:
		parts.append(f"{len(e['changed'])} changed")
	if parts:
		count = len(e["new"]) + len(e["removed"]) + len(e["changed"])
		text = ", ".join(parts) + (" transponder" if count == 1 else " transponders") + f" on {e['name']}"
	else:
		text = e["name"]
	if "renamed_from" in e:
		text += f" (renamed from {e['renamed_from']})" if parts else f" renamed (was {e['renamed_from']})"
	return text


def summary(entries, limit=3):
	if not entries:
		return "No changes."
	phrases = [entry_phrase(e) for e in entries[:limit]]
	more = len(entries) - limit
	text = f"{plural(len(entries), 'satellite')} changed: " + ", ".join(phrases)
	return text + (f", and {more} more." if more > 0 else ".")


def lines(e):
	if e["status"] == "removed":
		return ["Removed from satellites.xml."]
	out = []
	if "renamed_from" in e:
		out.append(f"Renamed (was {e['renamed_from']}).")
	out += [f"New: {t}" for t in e["new"]]
	out += [f"Removed: {t}" for t in e["removed"]]
	out += [f"Changed: {t}" for t in e["changed"]]
	return out


def lines_with_reasons(e, plain):
	"""The lines of an entry (plain: those of lines()) for CHANGES.md: behind a removed line its reason; of a satellite or network that is
	gone every reason once, with its lines, and where it went."""
	whys = e.get("why") or []
	out, waiting = [], {}
	for w in whys:
		waiting.setdefault(f"Removed: {w['line']}", []).append(w)
	for line in plain:
		found = waiting.get(line)
		out.append(f"{line}. {removals.text(found.pop(0))}" if found else line)
	now_in = e.get("now_in") or []
	if e["status"] == "removed":
		if now_in:
			out[-1] += " Now in: " + "; ".join(name for _, name in now_in) + "."
		out += removals.grouped([w for w in whys if not (now_in and w["reason"] == removals.MOVED)])
	elif now_in:
		out.append("Now in: " + "; ".join(name for _, name in now_in) + ".")
	return out


def rest_is_in(name):
	"""Where CHANGES.md sends a reader for what it only counts; name: the full changes file."""
	from .run_info import repository
	return f"`metadata/{name}`, and to read in the [changelog]({repository()}/tree/history/changelog) of the history branch"


def rest_markdown(data, names=None):
	"""The satellites or networks CHANGES.md only counts, as it writes the others. data: a full changes file; names: {ID: name} of
	the regions, for where one is now. The sources of new and changed lines are those of the whole satellite there."""
	limit = MAX_SATELLITES_MD if "satellites" in data else MAX_NETWORKS_MD
	return items_markdown((data.get("satellites") or data.get("networks") or [])[limit:], names)


def items_markdown(items, names=None):
	"""Entries of a full changes file as Markdown: a heading and the lines with their reasons."""
	out = []
	for item in items:
		e = {**item, "now_in": [(i, (names or {}).get(i, i)) for i in item.get("now_in", ())]}
		out += [f"### {md_escape(item['name'])}", "", *(f"- {md_escape(line)}" for line in lines_with_reasons(e, list(item["lines"])))]
		if item.get("sources"):
			out.append(f"- Sources of the new and changed lines: {md_escape(', '.join(item['sources']))}")
		out.append("")
	return "\n".join(out)


def markdown(entries, heading_level=3, first=None):
	"""The changes as Markdown (CHANGES.md): at most MAX_SATELLITES_MD satellites with their lines, the rest counted (the
	full JSON has them). first: (satellites, transponders) when there was no previous version."""
	if first is not None:
		return f"First version: {plural(first[0], 'satellite')}, {plural(first[1], 'transponder')}.\n"
	if not entries:
		return "No changes.\n"
	out = [f"**{md_escape(summary(entries))}**", ""]
	hashes = "#" * heading_level
	for e in entries[:MAX_SATELLITES_MD]:
		out.append(f"{hashes} {md_escape(e['name'])}")
		out.append("")
		out += [f"- {md_escape(line)}" for line in lines_with_reasons(e, lines(e))]
		if e["sources"]:
			out += ["", "<details><summary>Sources</summary>", ""]
			out += [f"- {md_escape(tp)}: {md_escape(', '.join(src))}" for tp, src in e["sources"].items()]
			out += ["", "</details>"]
		out.append("")
	more = entries[MAX_SATELLITES_MD:]
	if more:
		n = sum(len(e["new"]) + len(e["removed"]) + len(e["changed"]) for e in more)
		out += [f"And {plural(len(more), 'satellite')} more with {plural(n, 'changed transponder')}: every line with its "
			f"reason is in {rest_is_in(full_name(CHANGES_FILES[0]))}.", ""]
	return "\n".join(out).rstrip() + "\n"


def created(text):
	m = re.search(r"File created on ([^\n]*?)(?:, commit [0-9a-f]+)?\s*\n", text or "")  # NOSONAR - polynomial at worst; one line or a short header
	return m.group(1).strip() if m else ""


def as_json(entries, old_created="", new_created="", first=None, generated=""):
	"""Machine-readable form with every line (docs/data/changes.md; keep_last_run writes it as satellites-changes-full.json
	and the small form for the receivers as satellites-changes.json). generated: date and time of the run."""
	counts = {"satellites": len(entries),
		"new_transponders": sum(len(e["new"]) for e in entries),
		"removed_transponders": sum(len(e["removed"]) for e in entries),
		"changed_transponders": sum(len(e["changed"]) for e in entries),
		"new_satellites": sum(e["status"] == "new" for e in entries),
		"removed_satellites": sum(e["status"] == "removed" for e in entries),
		"renamed_satellites": sum("renamed_from" in e for e in entries)}
	sats = []
	for e in entries:
		item = {"position": e["position"], "name": e["name"], "status": e["status"],
			"new": len(e["new"]), "removed": len(e["removed"]), "changed": len(e["changed"]), "lines": lines(e)}
		if "renamed_from" in e:
			item["renamed_from"] = e["renamed_from"]
		if e.get("why"):
			item["why"] = e["why"]
		if e["sources"]:
			item["sources"] = sorted({s for src in e["sources"].values() for s in src})
		sats.append(item)
	out = {"format": FORMAT, "generated": generated, "old_created": old_created, "new_created": new_created,
		"summary": summary(entries) if first is None else markdown([], first=first).strip(),
		"first_version": first is not None, "counts": counts, "satellites": sats}
	return out


def published(previous):
	"""The list the users have, for the comparison: the last published one when the run started from another list of before
	(scripts/results/restore_lists.py: "published..." next to "previous..."), else previous."""
	folder, name = os.path.split(previous or "")
	other = os.path.join(folder, name.replace("previous", "published", 1))
	return other if name.startswith("previous") and os.path.exists(other) else previous


def run(old_path, new_path, provenance_path=None, generated=None, state_path=None):
	"""-> (markdown text, json dict) for two files; old_path may be missing (first version). generated: date and time
	of the run for satellites-changes.json (default: now, UTC). state_path: the retention state of this run, with the reasons of the
	removed lines (scripts/satellites/keep_missing.py); without it there are none in the changes."""
	if generated is None:
		from datetime import datetime, timezone
		generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
	from .formats import satxml
	started_from, old_path = old_path, published(old_path)
	with open(new_path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		new_text = f.read()
	new_sats = satxml.parse(new_text)
	try:
		with open(old_path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			old_text = f.read()
	except (OSError, TypeError):
		old_text = None
	if old_text is None:
		first = (len(new_sats), sum(len(s.transponders) for s in new_sats))
		return markdown([], first=first), as_json([], "", created(new_text), first=first, generated=generated)
	why = removals.from_state(state_path) if state_path and os.path.exists(state_path) else None
	if why and old_path != started_from:  # a list of before was put back: a line it does not have left for that reason
		had, of_state = {(s.position, t) for s in satxml.read(started_from) for t in s.transponders}, why

		def why(position, tp):
			return of_state(position, tp) if (position, tp) in had else {"reason": removals.PUT_BACK}
	entries = compare(satxml.parse(old_text), new_sats, load_provenance(provenance_path), why)
	return markdown(entries), as_json(entries, created(old_text), created(new_text), generated=generated)


# --- the last change ---
#
# The changes files (satellites-changes.json, cables-changes.json, terrestrial-changes.json) and CHANGES.md of the
# results branch keep the last run that changed something, not the last run: a run without a
# change keeps the file of before and only sets "checked", the time of the run that compared last. A file whose
# "checked" equals its "generated" describes the run that wrote it; an older file without "checked" counts as such too.

CHANGES_FILES = tuple(f"{folder}-changes.json" for folder in deliveries.FOLDERS)
CHANGES_MD = "CHANGES.md"
# Keys of satellites-changes.json that describe the state of this run, not the change (scripts/satellites/keep_missing.py)
CURRENT_KEYS = ("kept", "remove_after_days")
CHECKED_LINE = re.compile(r"^Last change: [^\n]*\n\n?")


def has_changes(data):
	"""Does a changes file describe a change (the first version counts as one)?"""
	if not isinstance(data, dict):
		return False
	counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
	return bool(data.get("first_version")) or any(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in counts.values())


def from_this_run(data):
	"""Does the changes file describe the run that last checked it (no "checked": an older file, always)?"""
	return isinstance(data, dict) and data.get("checked", data.get("generated")) == data.get("generated")


def run_summary(data):
	"""The summary for the Run section of the report: what changed in this run."""
	if from_this_run(data):
		return data.get("summary") or ""
	return f"no changes in this run (last change {data.get('generated')})"


def checked_line(generated, checked):
	if generated == checked:
		return f"Last change: {generated} (this run).\n\n"
	return f"Last change: {generated}. Checked again: {checked}, no changes since.\n\n"


def keep_last(new, previous):
	"""-> the changes file to publish: new (this run's) when it has a change or there is no usable previous file with a
	change, else previous with "checked" (the time of new) and the keys of CURRENT_KEYS of new."""
	checked = new.get("generated")
	if has_changes(new) or not has_changes(previous) or previous.get("format") != new.get("format"):
		return dict(new, checked=checked)
	out = dict(previous, checked=checked)
	for k in CURRENT_KEYS:
		if k in new:
			out[k] = new[k]
		else:
			out.pop(k, None)
	return out


# --- the file the receivers read and the full details ---
#
# A receiver reads metadata/<type>-changes.json for "what's new" and stops at 256 KB (clients/common/
# channel_lists_update.py CHANGES_MAX_BYTES, the plugin's changes.MAX_BYTES). One run can change thousands of
# terrestrial regions (a new national feed), so that file is a bounded extract (for_receivers): every top-level key
# (generated, checked, summary, counts, kept, ...), at most RECEIVER_MAX_ITEMS satellites or networks in the order of the
# file, without the reasons (FULL_ONLY), at most MAX_LINES lines each and RECEIVER_MAX_LINES in all; "not_listed" counts the satellites or networks left
# out and "full_file" names the file with every line, <type>-changes-full.json (published next to it, never read by a
# receiver). When it would still be larger than RECEIVER_MAX_BYTES, fewer lines are kept, then fewer satellites or
# networks, until it fits: the counts always stay.

RECEIVER_MAX_BYTES = 128 * 1024  # well below the 256 KB the receivers read
RECEIVER_MAX_ITEMS = 200  # satellites or networks listed (the receiver tool keeps 200 networks)
RECEIVER_MAX_LINES = 1000  # lines in all
RECEIVER_MAX_TEXT = 200  # characters of a line (what the receivers show of it)
RECEIVER_MAX_NAME = 100  # characters of a name
ITEM_KEYS = ("satellites", "networks")
FULL_SUFFIX = "-full.json"
FULL_ONLY = ("why",)  # keys of a satellite or network only the full file has
EXTRACT_KEYS = ("not_listed", "full_file")  # keys only the extract has


def full_name(name):
	"""'terrestrial-changes.json' -> 'terrestrial-changes-full.json'."""
	return name[:-len(".json")] + FULL_SUFFIX


def _clip(value, limit):
	return value[:limit] if isinstance(value, str) else value


def _dump(data):
	return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def for_receivers(full, name):
	"""The small changes file of full (a changes file with every line) for the receivers, at most RECEIVER_MAX_BYTES
	as written by keep_last_run. name: the file name of the extract (satellites-changes.json)."""
	key = next((k for k in ITEM_KEYS if isinstance(full.get(k), list)), None)
	base = {k: v for k, v in full.items() if k not in EXTRACT_KEYS}
	base["full_file"] = "metadata/" + full_name(name)
	if key is None:
		return base
	items = [i for i in full[key] if isinstance(i, dict)]
	max_items, max_lines = RECEIVER_MAX_ITEMS, RECEIVER_MAX_LINES
	while True:
		listed, left = [], max_lines
		for item in items[:max_items]:
			all_lines = [_clip(l, RECEIVER_MAX_TEXT) for l in item.get("lines") or [] if isinstance(l, str)]
			keep = all_lines[:max(0, min(MAX_LINES, left))]
			left -= len(keep)
			small = {k: v for k, v in item.items() if k not in FULL_ONLY + ("more_lines",)}
			small.update(name=_clip(item.get("name", ""), RECEIVER_MAX_NAME), lines=keep)
			more = len(all_lines) - len(keep) + (item.get("more_lines") if isinstance(item.get("more_lines"), int) else 0)
			if more:
				small["more_lines"] = more
			listed.append(small)
		out = dict(base)
		out[key] = listed
		out["not_listed"] = len(items) - len(listed)
		if len(_dump(out).encode("utf-8")) <= RECEIVER_MAX_BYTES or max_items == 0:
			return out
		if max_lines > 0:
			max_lines //= 2
		else:
			max_items //= 2


def _read_json(path):
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			data = json.load(f)
	except (OSError, ValueError):
		return None
	return data if isinstance(data, dict) else None


def keep_last_run(out, previous_dir):
	"""Apply keep_last to the changes files of the results folder out (with previous_dir/previous-<type>-changes-full.json,
	else previous-<type>-changes.json, of the previous run, the results branch) and CHANGES.md; each result is written
	whole as <type>-changes-full.json and as the extract for the receivers (for_receivers) as <type>-changes.json.
	CHANGES.md: the new one when any file changed in this run, else the previous
	one (previous_dir/previous-CHANGES.md); its first line says when the last change was and when it was checked.
	-> {file: True when the file of this run was kept, False when the previous one}."""
	done, changed, last = {}, False, {}
	for name in CHANGES_FILES:
		path, full_path = os.path.join(out, name), os.path.join(out, full_name(name))
		new = _read_json(path)
		if new is not None and "full_file" in new:  # run again on its own output: the extract, the full file is next to it
			new = _read_json(full_path) or new
		if new is None:
			continue
		previous = None
		if previous_dir:  # the full file of before; the receivers' file of a branch that had no full file yet
			previous = (_read_json(os.path.join(previous_dir, "previous-" + full_name(name)))
				or _read_json(os.path.join(previous_dir, "previous-" + name)))
		result = keep_last(new, previous)
		result = {k: v for k, v in result.items() if k not in EXTRACT_KEYS}
		done[name] = from_this_run(result)
		changed = changed or (done[name] and has_changes(result))
		last[name] = result
		with open(full_path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write(_dump(result))
		with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write(_dump(for_receivers(result, name)))
	md = os.path.join(out, CHANGES_MD)
	if os.path.exists(md):
		checked = next((d["checked"] for d in last.values() if d.get("checked")), "")
		old = None
		if not changed and previous_dir and any(has_changes(d) for d in last.values()):
			try:
				with open(os.path.join(previous_dir, "previous-" + CHANGES_MD), encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
					old = f.read()
			except OSError:
				old = None
		if old is not None:
			m = re.match(r"^Last change: ([^.(]*?)(?: \(this run\))?\.", old)
			generated = m.group(1).strip() if m else max((d["generated"] for d in last.values() if has_changes(d)), default=checked)
			text = checked_line(generated, checked) + CHECKED_LINE.sub("", old, count=1)
			done[CHANGES_MD] = False
		else:
			with open(md, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
				text = checked_line(checked, checked) + CHECKED_LINE.sub("", f.read(), count=1)
			done[CHANGES_MD] = True
		with open(md, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write(text)
	return done
