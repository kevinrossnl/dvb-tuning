"""What changed in cables.xml or terrestrial.xml since the previous output, for users and programs (the counterpart of
dvbgen/changes.py for satellite):

- cables-changes.json / terrestrial-changes.json (results branch): the same form as satellites-changes.json, with
  "networks" (cable providers, terrestrial regions) instead of "satellites"; as_json has every line, keep_last_run
  (dvbgen/changes.py) keeps that as <type>-changes-full.json and makes the small file a receiver shows as "what's new";
- a section "## Cable (cables.xml)" / "## Terrestrial (terrestrial.xml)" in CHANGES.md.

A network is known by the name enigma2 shows (unique in a file). A line of the old file and one of the new file are the
same transponder when they have the same PLP (terrestrial) and frequencies within the tolerance of the vote
(combine.CableRules / TerrestrialRules.TOLERANCE_KHZ, 1 MHz): each line pairs with at most one line, the nearest first
(identical lines before all others). A pair with other values, also another frequency, is "changed" ("474.167 MHz
frequency 474 → 474.166667 MHz"); a line without a pair is "new" or "removed", so "removed" means gone, as for the
retention (networks.retain). Lines of one frequency and PLP that were joined ("DVB-T" and "DVB-T2" became "DVB-T or T2") are
not removed, the frequency is still there: "changed" names how many lines it had and has ("177.5 MHz lines 2 → 1"). Lines
are named by their label (frequency and symbol rate for cable, frequency and PLP for terrestrial).
"""
from . import deliveries
from .changes import MAX_NETWORKS_MD, lines_with_reasons, plural, rest_is_in
from .markdown_text import escape as md_escape

FORMAT = 1
FILES = deliveries.values("filename", networks=True)
CHANGES_NAMES = {d.key: f"{d.folder}-changes-full.json" for d in deliveries.NETWORKS}
TITLES = deliveries.values("title", networks=True)
WHAT = deliveries.values("unit", networks=True)
SKIP = {"plp_id"}  # the same in a pair
LINES = "lines"  # how many lines a frequency has, next to the fields of a transponder (the plugin translates the word)
FREQUENCY = deliveries.values("frequency_field", networks=True)


def _fields(tp):
	return {k: v for k, v in vars(tp).items() if k not in SKIP}


def _mhz(delivery, value):
	"""A frequency with every digit it has: kHz (cable) or Hz (terrestrial) -> "474.166667"."""
	digits = {1000: 3, 1: 6}[deliveries.get(delivery).frequency_unit]
	text = f"{value / 10 ** digits:.{digits}f}".rstrip("0")
	return text.rstrip(".")


def _difference(a, b, delivery):
	"""The values of b that differ from a, the frequency first."""
	from .networks import field_name, value_name
	freq = FREQUENCY[delivery]
	x, y = _fields(a), _fields(b)
	out = [f"frequency {_mhz(delivery, x[freq])} → {_mhz(delivery, y[freq])} MHz"] if x[freq] != y[freq] else []
	return out + [f"{field_name(k)} {value_name(delivery, k, x.get(k))} → {value_name(delivery, k, y[k])}"
		for k in y if k != freq and x.get(k) != y[k]]


def pairs(old, new, delivery):
	"""The lines of old and new (lists of transponders of one network) that are the same transponder: same key of the
	vote (PLP), frequencies within its tolerance; one to one, identical lines first, then the nearest (then the fewest
	other values, then the order in the files). -> {index in new: index in old}."""
	from .combine import DELIVERY_RULES
	rules = DELIVERY_RULES[delivery]
	candidates = []
	for i, a in enumerate(old):
		for j, b in enumerate(new):
			df = abs(a.frequency - b.frequency)
			if rules.key(a) == rules.key(b) and df <= rules.TOLERANCE_KHZ:
				candidates.append((vars(a) != vars(b), abs(getattr(a, FREQUENCY[delivery]) - getattr(b, FREQUENCY[delivery])),
					len(_difference(a, b, delivery)), i, j))
	out, used = {}, set()
	for _, _, _, i, j in sorted(candidates):
		if i in used or j in out:
			continue
		used.add(i)
		out[j] = i
	return out


def joined(old, new, paired, delivery):
	"""The lines of old without a pair whose frequency and key of the vote (PLP) new still has: several lines became fewer.
	-> ({index in old}, {index in new of the first line of that frequency: "lines 2 → 1"})."""
	from .combine import DELIVERY_RULES

	def place(tp):
		return getattr(tp, FREQUENCY[delivery]), DELIVERY_RULES[delivery].key(tp)
	before, after = [place(tp) for tp in old], [place(tp) for tp in new]
	left = {i for i, p in enumerate(before) if i not in paired.values() and p in after}
	return left, {after.index(p): f"{LINES} {before.count(p)} → {after.count(p)}" for p in {before[i] for i in left}}


def compare(old, new, delivery, left=None):
	"""old, new: lists of model.Network; left: removals.Regions, for the reasons ("why") and where a region went ("now_in": [(ID, name)]).
	-> entries in the order of the files (country, then name)."""
	before = {n.name: n for n in old or []}
	after = {n.name: n for n in new or []}
	entries = []
	from .networks import _order
	names = sorted(set(before) | set(after), key=lambda n: _order(after.get(n) or before[n]))
	for name in names:
		o, n = before.get(name), after.get(name)
		otps = list(o.transponders) if o else []
		ntps = list(n.transponders) if n else []
		paired = pairs(otps, ntps, delivery)
		merged, fewer = joined(otps, ntps, paired, delivery)
		changed, added = [], []
		for j, b in enumerate(ntps):
			if j not in paired:
				added.append(b.label())
				continue
			diff = _difference(otps[paired[j]], b, delivery) + ([fewer[j]] if j in fewer else [])
			if diff:
				changed.append(f"{b.label()} " + ", ".join(diff))
		kept = set(paired.values()) | merged
		gone = [a for i, a in enumerate(otps) if i not in kept]
		removed = [a.label() for a in gone]
		if not (added or removed or changed):
			continue
		status = "new" if o is None else "removed" if n is None else "changed"
		entries.append({"key": (n or o).key, "name": name, "status": status, "new": added, "removed": removed,
			"changed": changed, "transponders": len(ntps)})
		if left is not None and gone:
			into = left.now_in(o.key) if n is None else []
			whys = [left.why(o.key, a, into) for a in gone]
			if n is not None and any(w["reason"] == "region_moved" for w in whys):
				into = left.now_in(o.key)
			entries[-1].update(why=whys, **({"now_in": [left.name(k) for k in into]} if into else {}))
	return entries


def lines(e, delivery):
	if e["status"] == "removed":
		return [f"Removed from {FILES[delivery]}."]
	return [f"New: {t}" for t in e["new"]] + [f"Removed: {t}" for t in e["removed"]] + [f"Changed: {t}" for t in e["changed"]]


def summary(entries, delivery, limit=3):
	if not entries:
		return "No changes."
	def phrase(e):
		if e["status"] == "new":
			return f"new {WHAT[delivery]} {e['name']} ({plural(e['transponders'], 'transponder')})"
		if e["status"] == "removed":
			return f"{e['name']} removed"
		parts = [f"{len(e[k])} {k}" for k in ("new", "removed", "changed") if e[k]]
		return f"{', '.join(parts)} transponders on {e['name']}"
	more = len(entries) - limit
	text = f"{plural(len(entries), WHAT[delivery])} changed: " + ", ".join(phrase(e) for e in entries[:limit])
	return text + (f", and {more} more." if more > 0 else ".")


def first_summary(first, delivery):
	return f"First version: {plural(first[0], WHAT[delivery])}, {plural(first[1], 'transponder')}."


def markdown(entries, delivery, first=None):
	"""The section of CHANGES.md: at most MAX_NETWORKS_MD networks with their lines, the rest counted (the full JSON has
	them). first: (networks, transponders) when there was no previous file."""
	out = [f"## {TITLES[delivery]} ({FILES[delivery]})", ""]
	if first is not None:
		return "\n".join(out + [first_summary(first, delivery)]) + "\n"
	if not entries:
		return "\n".join(out + ["No changes."]) + "\n"
	out += [f"**{md_escape(summary(entries, delivery))}**", ""]
	for e in entries[:MAX_NETWORKS_MD]:
		out += [f"### {md_escape(e['name'])}", ""] + [f"- {md_escape(line)}" for line in lines_with_reasons(e, lines(e, delivery))] + [""]
	more = entries[MAX_NETWORKS_MD:]
	if more:
		n = sum(len(e["new"]) + len(e["removed"]) + len(e["changed"]) for e in more)
		out += [f"And {plural(len(more), WHAT[delivery])} more with {plural(n, 'changed transponder')}: every line with its "
			f"reason is in {rest_is_in(CHANGES_NAMES[delivery])}.", ""]
	return "\n".join(out).rstrip() + "\n"


def as_json(entries, delivery, first=None, generated=""):
	counts = {"networks": len(entries), "new_networks": sum(e["status"] == "new" for e in entries),
		"removed_networks": sum(e["status"] == "removed" for e in entries),
		"new_transponders": sum(len(e["new"]) for e in entries),
		"removed_transponders": sum(len(e["removed"]) for e in entries),
		"changed_transponders": sum(len(e["changed"]) for e in entries)}
	nets = []
	for e in entries:
		nets.append({"key": e["key"], "name": e["name"], "status": e["status"], "new": len(e["new"]),
			"removed": len(e["removed"]), "changed": len(e["changed"]), "lines": lines(e, delivery),
			**({"now_in": [ident for ident, _ in e["now_in"]]} if e.get("now_in") else {}), **({"why": e["why"]} if e.get("why") else {})})
	return {"format": FORMAT, "delivery": delivery, "file": FILES[delivery], "generated": generated,
		"summary": first_summary(first, delivery) if first is not None else summary(entries, delivery),
		"first_version": first is not None, "counts": counts, "networks": nets}
