"""The checks before a new cable/terrestrial feed replaces the previous one (the rules of the satellite feeds, for
feeds with networks instead of positions).

A new feed is refused (the previous one stays) when it has
- no transponders or networks at all (also with force: that is never a change that is meant);
- more than MAX_UNREAD of its rows not understood by the parser (common.NOT_UNDERSTOOD), or MAX_UNREAD_COMPLETE for a list
  that is complete for its country: what is missing there makes the lines of other lists unconfirmed;
- more than MAX_DROP fewer transponders or networks than the previous feed, or than the fixed baseline
  (dvbgen/official/guard-baseline.json, section "networks", written by `scripts/cables-terrestrial/sources.py
  baseline`; a row of small drops is stopped there). The section "feeds" of that file is the baseline of the satellite
  feeds the maintainers deliver (inputs/feeds/*.json), which their export checks: one file for both;
- more than MAX_GROWTH more transponders or networks than the previous feed;
- more than MAX_CHURN of the previous transponders gone, new, or with other values (the same transponder: same
  network and PLP, frequency within 1 MHz; values: every attribute of the line and its IDs).
Growth and churn are only compared when the previous feed has at least MIN_FOR_RATIO transponders: a provider with one
start frequency that gets a second one is no collapse. force lets everything else through (a change that is meant).
"""
import json
import os

from .network_feed import counts

MAX_DROP = 0.15
MAX_GROWTH = 0.25  # more than 25 % more transponders or networks than now: no normal week either
MAX_CHURN = 0.10  # share of the current transponders that is gone, that is new, or that has other values
MAX_UNREAD = 0.05
MAX_UNREAD_COMPLETE = 0.01
BASELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "guard-baseline.json")


def log_text(text):
	"""Text from a page or a file for the workflow log: one line, and no "::" that could start a workflow command
	(::add-mask::, ::error:: ...) at the start of that line or after a line break."""
	text = "".join(" " if c in "\r\n\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029" else c for c in str(text))
	while "::" in text:
		text = text.replace("::", ": :")
	return text

MIN_FOR_RATIO = 10
SECTION = "networks"


def compare(new, old, base=None):
	"""new, old, base: counts ({"transponders", "networks"}) or None. -> reason or ''."""
	if not new.get("transponders") or not new.get("networks"):
		return "no transponders or networks at all"
	reasons = []
	for what, ref in (("the previous feed", old), ("the baseline", base)):
		for key, n in (ref or {}).items():
			if n and new.get(key, 0) < (1 - MAX_DROP) * n:
				reasons.append("%d %s instead of %d in %s (more than %d%% fewer)" % (new.get(key, 0), key, n, what, int(MAX_DROP * 100)))
	for key, n in (old or {}).items():
		if n >= MIN_FOR_RATIO and new.get(key, 0) > (1 + MAX_GROWTH) * n:
			reasons.append("%d %s instead of %d (more than %d%% more)" % (new.get(key, 0), key, n, int(MAX_GROWTH * 100)))
	return "; ".join(reasons)


def _values(line):
	return (tuple(sorted(line.values.items())), line.tsid, line.nid)


def churn(new_lines, old_lines):
	"""-> reason or '' (see the module text)."""
	if len(old_lines) < MIN_FOR_RATIO:
		return ""
	index = {}
	for x in new_lines:
		index.setdefault((x.network, x.values.get("plp_id", 0)), []).append(x)
	matched, gone, changed = set(), 0, 0
	for o in old_lines:
		near = [x for x in index.get((o.network, o.values.get("plp_id", 0)), ()) if abs(x.frequency - o.frequency) <= 1000]
		if not near:
			gone += 1
			continue
		matched.update(id(x) for x in near)
		if not any(_values(x) == _values(o) for x in near):
			changed += 1
	added = sum(1 for x in new_lines if id(x) not in matched)
	reasons = []
	for n, what in ((gone, "of the previous transponders are gone"), (added, "new transponders (of the previous number)"),
			(changed, "of the previous transponders have other values")):
		if n > MAX_CHURN * len(old_lines):
			reasons.append("%d%% %s, more than %d%%" % (round(100 * n / len(old_lines)), what, int(MAX_CHURN * 100)))
	return "; ".join(reasons)


def unread(rows, lines, complete=False):
	"""rows: the number of rows the parser did not understand, next to the lines it did read. -> reason or ''."""
	limit = MAX_UNREAD_COMPLETE if complete else MAX_UNREAD
	if rows <= limit * (rows + len(lines)):
		return ""
	return f"{rows} rows not understood next to {len(lines)} lines (more than {limit * 100:g}%)"


def read_baseline(path):
	if not path or not os.path.exists(path):
		return {}
	with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		return json.load(f).get(SECTION) or {}


def write_baseline(feeds, path, out=print):
	"""feeds: {file name: [Line]}: writes the section "networks" of the baseline file, the others stay."""
	data = {}
	if os.path.exists(path):
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			data = json.load(f)
	data[SECTION] = {name: counts(lines) for name, lines in sorted(feeds.items())}
	for name, c in data[SECTION].items():
		out(f"baseline {name}: {c['transponders']} transponders, {c['networks']} networks")
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		f.write(json.dumps(data, indent="\t", ensure_ascii=False) + "\n")


def check(name, new_lines, old_lines, base=None, force=False, out=print, not_understood=0, complete=False):
	"""-> reason (refused) or '' (accepted, also with force). not_understood, complete: see unread."""
	reason = compare(counts(new_lines), counts(old_lines) if old_lines else None, base)
	if not new_lines:
		return reason
	reason = "; ".join(r for r in (unread(not_understood, new_lines, complete), reason) if r)
	if not reason and old_lines:
		reason = churn(new_lines, old_lines)
	if reason and force:
		out(f"::warning::{name}: accepted anyway (force): {log_text(reason)}")
		return ""
	return reason
