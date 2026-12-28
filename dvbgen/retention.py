"""When a transponder or satellite leaves satellites.xml.

Without this, a transponder disappeared in the first run in which its sources no longer weighed enough: one source
that could not be downloaded, a feed that missed a line or a receiver scan that was withdrawn was enough to remove a
transponder that still exists, and the next run brought it back. Now a transponder of the previous output that is
missing from the new one is kept for a while and removed only when it has been missing in the runs of
REMOVE_AFTER_DAYS different days in a row (default 3; a day counts once, however many runs it has). When it comes back
in between, the count starts again. A satellite leaves when its last transponder leaves.

"Missing" means: no transponder of the new output on the same position is paired with it. Lines are paired one to one
(pairs(): identical lines first, then the nearest), only with the same polarization, MIS and PLP, a frequency within
FREQ_TOLERANCE (the tolerance of "changed" in CHANGES.md) and symbol rates at most MAX_SYMBOL_RATE_RATIO apart (the
rule of the clustering, combine.SatelliteRules); so one remaining line near the same frequency no longer hides a
neighbour that left. A transponder that moved further than that is new, and the old one is kept until its days
are over.

The state is satellites-retention.json (state/ on the results branch): per missing transponder its values, the satellite it was
on, the days it was missing and the sources that listed it last, which no file of a later run has. CHANGES.md lists the transponders that are kept for now (scripts/satellites/keep_missing.py) and, as
usual, the ones that were finally removed, each with its reason (dvbgen/removals.py).
"""
from dataclasses import asdict, dataclass, replace
from datetime import date

from .markdown_text import escape as md_escape
from .model import Transponder

FORMAT = 1
DEFAULT_DAYS = 3
FREQ_TOLERANCE = 2000  # kHz, the same as dvbgen/changes.py


def _same(a, b):
	return (a.polarization == b.polarization and a.is_id == b.is_id and a.t2mi_plp_id == b.t2mi_plp_id
		and abs(a.frequency - b.frequency) <= FREQ_TOLERANCE)


def distance(a, b):
	"""How different two lines are, None when they cannot be the same transponder (see the module text)."""
	if not _same(a, b):
		return None
	from .combine import SatelliteRules
	d = abs(a.frequency - b.frequency) / 1000
	if a.symbol_rate and b.symbol_rate:
		high, low = max(a.symbol_rate, b.symbol_rate), min(a.symbol_rate, b.symbol_rate)
		if high > low * SatelliteRules.MAX_SYMBOL_RATE_RATIO:
			return None
		d += 10 * (high - low) / high
	return d + 0.5 * (a.system != b.system) + 0.3 * (a.fec_inner != b.fec_inner) + 0.2 * (a.modulation != b.modulation)


def pairs(old, new):
	"""The lines of old and new (transponders of one position) that are the same transponder, one to one: identical
	lines first, then the nearest (distance()), then the order in the files. -> {index in new: index in old}."""
	candidates = []
	for i, a in enumerate(old):
		for j, b in enumerate(new):
			d = distance(a, b)
			if d is not None:
				candidates.append((a != b, d, i, j))
	out, used = {}, set()
	for _, _, i, j in sorted(candidates):
		if i in used or j in out:
			continue
		used.add(i)
		out[j] = i
	return out


@dataclass(frozen=True)
class Lines:
	"""How the lines of one kind of list are kept (keep()): satellites here, cable, terrestrial and ATSC networks in
	dvbgen/networks.py retain()."""
	group: str  # the attribute that tells the groups apart (Satellite.position, Network.key)
	group_field: str  # its name in the state: "position", "network"
	name_field: str  # the name of the group in the state: "satellite", "name"
	pairs: object  # (old lines, new lines) -> {index in new: index in old}
	distance: object  # (line, line) -> how different, None when they can not be the same
	make: object  # the values of the state -> a line


def _state_entry(entries, before, tp, lines):
	"""The entry of the state for a missing line: the identical line, else the nearest one that can be the same and is
	written differently in the previous output (a rule changed in between). entries: those of the group, as (entry, line);
	before: the lines of the group in the previous output. An entry with a line of its own there is not for a neighbour."""
	best, best_d = None, None
	for entry, other in entries:
		if other == tp:
			return entry
		d = lines.distance(tp, other) if other not in before else None
		if d is not None and (best_d is None or d < best_d):
			best, best_d = entry, d
	return best


def keep(previous, new, lines, state, days, today, elsewhere=None, refused=None, hold=None, last=None):
	"""The one retention of every kind of list: a line of previous that new does not have stays until it has been
	missing on `days` different days. previous, new: lists of Satellite or Network; lines: Lines. elsewhere(group, tp):
	True for a line that another group has now; refused(tp): True for a line that must not be kept at all;
	hold(group): True for a group that says nothing about what left (its source is missing): its lines stay and no day is counted;
	last(group key, label): the sources a line had in the run before (removals.last_sources()), kept in the state from the first day
	it is missing.
	-> ({key: group with the kept lines, in the order of new, then of previous}, new state, kept, removed)."""
	today = (today or date.today()).isoformat()
	state = state or {}
	new_by = {getattr(g, lines.group): g for g in new}
	out = {k: replace(g, transponders=list(g.transponders)) for k, g in new_by.items()}
	missing, kept, removed = [], [], []
	for old in previous:
		key = getattr(old, lines.group)
		now = new_by.get(key)
		paired = set(lines.pairs(old.transponders, now.transponders).values()) if now is not None else set()
		entries = [(e, lines.make(e["transponder"])) for e in state.get("missing", []) if e.get(lines.group_field) == key]
		for i, tp in enumerate(old.transponders):
			if i in paired or (elsewhere is not None and elsewhere(old, tp)):
				continue
			entry = _state_entry(entries, old.transponders, tp, lines)
			seen = list(entry.get("days", [])) if entry else []
			waits = hold is not None and hold(old)
			if today not in seen and not waits:
				seen.append(today)
			where = {lines.group_field: key, lines.name_field: old.name}
			sources = (entry or {}).get("last_sources") or (last(key, tp.label()) if last else [])
			known = {"last_sources": sources} if sources else {}
			info = {**where, "transponder": tp.label(), "days": len(seen), **known}
			if (len(seen) >= max(days, 1) and not waits) or (refused is not None and refused(tp)):
				removed.append({**info, "values": asdict(tp)})
				continue
			target = out.get(key)
			if target is None:
				target = out[key] = replace(old, transponders=[])
			if tp in target.transponders:
				continue  # the previous output had this line twice: once is enough
			target.transponders.append(tp)
			kept.append(info)
			missing.append({**where, "transponder": asdict(tp), "days": seen, **known})
	return out, {"format": FORMAT, "updated": today, "remove_after_days": days, "missing": missing}, kept, removed


SATELLITE_LINES = Lines("position", "position", "satellite", pairs, distance, lambda values: Transponder(**values))


def apply(previous, new, state=None, days=DEFAULT_DAYS, today=None, last=None):
	"""previous, new: lists of Satellite. -> (satellites, new state, kept, removed).

	kept and removed are lists of {"position", "satellite", "transponder" (label), "days"}: the transponders kept in
	the output for now and the ones removed in this run because they were missing long enough ("values": all their values).
	"last_sources": the sources that listed them, when known; last: as for keep()."""
	out, new_state, kept, removed = keep(previous, new, SATELLITE_LINES, state, days, today, last=last)
	for sat in out.values():
		sat.transponders.sort(key=lambda t: (t.frequency, t.polarization))
	return [out[p] for p in sorted(out) if out[p].transponders], new_state, kept, removed


def changes_markdown(kept, days):
	"""Block for CHANGES.md: what is kept for now. (What was removed is in the list of its satellite, with the reason.)"""
	out = []
	if kept:
		out += ["", f"<details><summary>Kept for now: {len(kept)} transponders no longer confirmed by enough sources "
			f"(removed after {days} days)</summary>", ""]
		out += [f"- {md_escape(r['satellite'])}: {r['transponder']} (day {r['days']} of {days})" for r in kept]
		out += ["", "</details>"]
	return "\n".join(out) + ("\n" if out else "")


def report_markdown(kept, removed, days):
	"""Section of the report."""
	lines = [f"## Kept for now ({len(kept)})", "",
		f"Transponders of the previous output that their sources no longer support enough. They stay until they have "
		f"been missing on {days} different days in a row (repository variable REMOVE_AFTER_DAYS)."
		+ (f" Removed in this run after {days} days: {len(removed)}." if removed else ""), ""]
	if not kept:
		return lines + ["None.", ""]
	table = ["| Position | Satellite | Transponder | Missing on days |", "|---|---|---|---|"]
	esc = lambda t: str(t).replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")
	table += [f"| {r['position']} | {esc(r['satellite'])} | {r['transponder']} | {r['days']} of {days} |" for r in kept]
	if len(kept) > 10:
		return lines + ["<details>", f"<summary>Show the {len(kept)} rows</summary>", ""] + table + ["", "</details>", ""]
	return lines + table + [""]
