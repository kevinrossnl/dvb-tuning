"""Why a line left a list, and where a region went: the "why" and "now_in" of <type>-changes-full.json and the sentence
behind a removed line in CHANGES.md and the changelog (docs/data/changes.md).

A reason is a dict: "line" (as in "lines" of the changes file), "reason" (one of REASONS), "last_sources" (the sources that listed
it in the last run in which it had enough of them) and, when they say more:

	source      the official list that does not have it (complete_list), with "read", the day it was read
	listed_by   the sources that still list it: always with too_few_sources (without it nobody does), else when they are
	            not the last_sources
	weight      what those sources weigh together, and "needed", what a line needs (too_few_sources)
	limit_mhz   the highest frequency of its country (above_band)
	note        the maintainers' own words (correction), the line it is one with now (same_line), or why no channel of the country is there (not_in_use)

"list_put_back": the maintainers put a list of before back, which does not have the line (scripts/results/restore_lists.py).

The last sources come from the provenance of the run before, on the day a line is missing for the first time; from then on they are
in state/<type>-retention.json with the days it was missing (dvbgen/retention.py). Receivers are never named.

For satellites the reasons are made by the command "combine", which knows the vote, and used by keep_missing.py, which
knows the days: MISSING is the file between them, never published.
"""
import json
import os
from dataclasses import asdict

from .combine import DELIVERY_RULES, group_strength
from .corrections import SOURCE as CORRECTIONS
from .model import Transponder

TOO_FEW, COMPLETE, ABOVE_BAND, NOT_IN_USE, CORRECTION, MOVED, SAME_LINE, PUT_BACK = REASONS = (
	"too_few_sources", "complete_list", "above_band", "not_in_use", "correction", "region_moved", "same_line", "list_put_back")
RECEIVERS = "receiver scans"
CORRECTED = f"removed by the {CORRECTIONS}: "  # combine.apply_removals()
MISSING = "satellites-missing.json"
PREVIOUS_RESULTS = "previous-results"  # the folders of the results branch of before, next to the previous lists


def public(sources):
	"""The names of sources as a reader may see them: receivers only as RECEIVERS."""
	return sorted({RECEIVERS if "/" in s or s.startswith(RECEIVERS) else s for s in sources or ()})


# --- the last sources ---

def last_sources(previous, folder, where):
	"""(group, label) -> the sources of a line in the run before, [] when they are not known. previous: the path of a list of before;
	its results are in PREVIOUS_RESULTS next to it. folder: "satellites", "cables", ...; where: "position" or "network"."""
	from . import provenance
	known = {}
	if previous:
		for e in provenance.of_results(os.path.join(os.path.dirname(previous), PREVIOUS_RESULTS), folder):
			known.setdefault((e.get(where), e.get("transponder")), set()).update(e.get("sources") or ())
	return lambda group, label: public(known.get((group, label)))


# --- the vote ---

def _weight(c, config):
	"""What the sources of a cluster weigh together for inclusion (combine._inclusion()); None when only receivers have it: accounts
	count then, not weight."""
	plain, joint, grouped = 0.0, {}, {}
	for o in c.observations:
		if config.groups.get(o.source):
			grouped.setdefault(config.groups[o.source], []).append(o)
		elif config.joint.get(o.source):
			joint.setdefault(config.joint[o.source], []).append(o)
		else:
			plain += config.weight(o)
	if not plain and not joint:
		return None
	return plain + sum(config.joint_weight(name, obs) for name, obs in joint.items()) + sum(group_strength(obs, config)[0] for obs in grouped.values())


def of_cluster(c, config):
	"""The reason of a line whose nearest line in the vote is cluster c."""
	listed = public(c.sources)
	if c.included:
		return {"reason": SAME_LINE, "listed_by": listed, "note": c.transponder.label()}
	if c.reason.startswith(CORRECTED):
		return {"reason": CORRECTION, "listed_by": listed, "note": c.reason[len(CORRECTED):]}
	if c.reason.startswith("the same transponder as "):  # combine.leave_out_doubles()
		return {"reason": SAME_LINE, "listed_by": listed, "note": c.reason[len("the same transponder as "):]}
	weight, needed = _weight(c, config), config.single_source_weight
	return {"reason": TOO_FEW, "listed_by": listed, **({"weight": round(weight, 2), "needed": needed} if weight is not None and weight < needed else {})}


def _nearest(tp, clusters, distance):
	"""The cluster a line of before belongs to: the nearest that can be the same line, one that is not in the list first."""
	best = None
	for i, c in enumerate(clusters):
		d = distance(tp, c.transponder) if c.transponder is not None else None
		if d is not None and (best is None or (d, c.included, i) < best[0]):
			best = ((d, c.included, i), c)
	return best[1] if best else None


# --- satellites ---

def of_satellites(result, config, previous):
	"""The reasons of the lines of previous (list of Satellite) that result (combine.Result, voted with config) does not have: [{"position",
	"transponder" (its values), and the reason}]."""
	from .retention import distance, pairs
	new, clusters = {s.position: s for s in result.satellites}, {}
	for c in result.clusters:
		clusters.setdefault(c.position, []).append(c)
	out = []
	for sat in previous:
		now = new.get(sat.position)
		paired = set(pairs(sat.transponders, now.transponders).values()) if now else set()
		for i, tp in enumerate(sat.transponders):
			if i not in paired:
				c = _nearest(tp, clusters.get(sat.position, ()), distance)
				out.append({"position": sat.position, "transponder": asdict(tp), **(of_cluster(c, config) if c else {"reason": TOO_FEW})})
	return out


def write_missing(folder, rows):
	with open(os.path.join(folder, MISSING), "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		json.dump(rows, f)


def take_missing(folder):
	"""The reasons the command "combine" left in folder, and the file is gone: (position, Transponder) -> reason."""
	path = os.path.join(folder, MISSING)
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			rows = json.load(f)
		os.remove(path)  # NOSONAR - path from the caller (command line or workflow), not from external data
	except (OSError, ValueError):
		rows = []
	known = [((r.pop("position"), Transponder(**r.pop("transponder"))), r) for r in rows]
	return lambda position, tp: next((dict(r) for at, r in known if at == (position, tp)), {"reason": TOO_FEW})


def from_state(path):
	"""(position, Transponder) -> the reason of a line the retention removed in this run: "removed" of satellites-retention.json."""
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			rows = json.load(f).get("removed", [])
	except (OSError, ValueError, AttributeError):
		rows = []
	keys = ("reason", "source", "read", "listed_by", "weight", "needed", "limit_mhz", "note", "last_sources")
	known = [((r.get("position"), Transponder(**r["values"])), {k: r[k] for k in keys if k in r}) for r in rows if r.get("values")]
	return lambda position, tp: next((dict(w) for at, w in known if at == (position, tp)), {"reason": TOO_FEW})


# --- cable, terrestrial, ATSC ---

class Networks:
	"""The reasons of one run of cables.xml, terrestrial.xml or atsc.xml: of(). result: networks.NetworkResult;
	authority: (complete.check(), complete.apply(), ...) or None; band: bandlimits.apply() or None; regrouped: regions.Regrouped
	or None; nets: the networks of this run before the retention."""

	def __init__(self, result, nets, authority=None, band=None, regrouped=None):
		self.config, self.rules, self.delivery = result.config, DELIVERY_RULES[result.delivery], result.delivery
		self.live = {n.key: n for n in nets}
		self.moved = regrouped.moved if regrouped else {}
		self.members = regrouped.members if regrouped else {}
		self.clusters, self.why, self.refused = {}, {}, {}
		for c in result.clusters:
			self.clusters.setdefault(c.position, []).append(c)
		for source, key, label in result.out_of_range:
			self.refused.setdefault((key, label), set()).add(source)
		read = {}
		if authority:
			read = {f["source"]: f["date"] for f in authority[0]}
			for u in authority[1]["unconfirmed"]:
				self.why[(u["network"], u["transponder"])] = self._complete(u["feed"], read)
		for u in regrouped.unconfirmed if regrouped else ():
			self.why[(u["network"], u["transponder"])] = self._complete(u["feed"], read)
		for d in band["dropped"] if band else ():
			self.why[(d["network"], d["transponder"])] = {"reason": ABOVE_BAND, "limit_mhz": d["limit"]}
		for d in band["unused"] if band else ():
			self.why[(d["network"], d["transponder"])] = {"reason": NOT_IN_USE,
				**({"note": f"The television there is {d['system']}, which a DVB-T tuner can not receive."} if d["system"] else {})}
		for d in band["no_channel"] if band else ():
			self.why[(d["network"], d["transponder"])] = {"reason": NOT_IN_USE, "note": "No TV channel of the country has this frequency."}

	@staticmethod
	def _complete(feed, read):
		return {"reason": COMPLETE, "source": feed, **({"read": read[feed]} if read.get(feed) else {})}

	def _distance(self, a, b):
		d = abs(a.frequency - b.frequency)
		return d if self.rules.key(a) == self.rules.key(b) and d <= self.rules.TOLERANCE_KHZ else None

	def _in(self, key, tp):
		return key in self.live and any(self._distance(tp, t) is not None for t in self.live[key].transponders)

	def _of_region(self, key, tp):
		c = _nearest(tp, self.clusters.get(key, ()), self._distance)
		if c is None:
			return None
		named = self.why.get((key, c.transponder.label()))
		return dict(named, listed_by=public(c.sources)) if named else of_cluster(c, self.config)

	def of(self, key, tp, into=()):
		"""Why the list does not have line tp of network key any more. into: the keys of the regions it went to, when it is gone."""
		from .checks import in_band
		if not into and self._in(key, tp):
			near = min((t for t in self.live[key].transponders if self._distance(tp, t) is not None), key=lambda t: self._distance(tp, t))
			return {"reason": SAME_LINE, "note": near.label()}
		if any(self._in(k, tp) for k in into or self.moved.get(key, ())):
			return {"reason": MOVED}
		if not in_band(self.delivery, tp.frequency):
			return {"reason": ABOVE_BAND, "listed_by": public(self.refused.get((key, tp.label())))}
		# a list of a country or area has the lines of its regions: a reason that is more than "too few" says most
		found = [w for w in (self._of_region(k, tp) for k in dict.fromkeys((key, *self.members.get(key, ())))) if w]
		if not found:
			return {"reason": TOO_FEW}
		best = min(found, key=lambda w: (w["reason"] == SAME_LINE, w["reason"] == TOO_FEW))
		same = [w for w in found if w["reason"] == best["reason"]]
		return dict(best, listed_by=sorted(set().union(*(w.get("listed_by", ()) for w in same))))


def finish(line, why, last):
	"""The entry of "why" for a line: its name first, only what is known; last: its last sources."""
	last = why.get("last_sources") or last or why.get("listed_by") or []
	out = {"line": line, "reason": why["reason"], **{k: why[k] for k in ("source", "read") if why.get(k)}, "last_sources": list(last)}
	if why.get("listed_by") and (why["reason"] == TOO_FEW or why["listed_by"] != out["last_sources"]):
		out["listed_by"] = list(why["listed_by"])
	out.update({k: why[k] for k in ("weight", "needed", "limit_mhz", "note") if why.get(k) is not None})
	return out


class Regions:
	"""What the changes need to know about what left (network_changes.compare()): the reason of a line and where a region went.
	found: Networks; last: last_sources(); removed: the lines the retention removed in this run; ids: {key: ID}; before: the rows
	of the regions file of the run before; nets: the networks of the list; leaving: the keys that are only there for the retention; put_back: the networks of a list of before
	this run started from instead of the published one."""

	def __init__(self, found, last, removed=(), ids=None, before=(), nets=(), leaving=(), put_back=None):
		self.found, self.last, self.ids = found, last, ids or {}
		self.kept_last = {(r["network"], r["transponder"]): r.get("last_sources") for r in removed}
		self.before = {r["key"]: r for r in before}
		self.names = {n.key: n.name for n in nets if n.key not in leaving}
		self.put_back = {(n.key, t.label()) for n in put_back for t in n.transponders} if put_back is not None else None

	def now_in(self, key):
		"""The keys of the regions a region went to: itself under another name, the ones this run folded it into, else the
		one it is in as far as that can still be seen (region_ids.goes_to())."""
		from .region_ids import goes_to
		if key in self.names:
			return [key]
		into = [k for k in self.found.moved.get(key, ()) if k in self.names]
		if into or not self.ids:
			return into
		ident = goes_to(key, self.ids, list(self.names), self.found.members, {}, self.before)
		return [k for k in self.names if self.ids[k] == ident][:1] if ident else []

	def name(self, key):
		return self.ids.get(key, key), self.names[key]

	def why(self, key, tp, into=()):
		last = self.kept_last.get((key, tp.label())) or self.last(key, tp.label())
		if self.put_back is not None and (key, tp.label()) not in self.put_back:
			return finish(tp.label(), {"reason": PUT_BACK}, last)
		return finish(tp.label(), self.found.of(key, tp, into), last)


# --- in words ---

def _and(names):
	return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


def number(value):
	return f"{value:g}"


def text(why):
	"""The reason of a line as sentences, for CHANGES.md and the changelog."""
	last, reason = why.get("last_sources") or [], why["reason"]
	now = why.get("listed_by") or (last if reason != TOO_FEW else [])
	listed = f" Listed by {_and(now)}." if now else ""
	if reason == COMPLETE:
		read = f" (read {why['read']})" if why.get("read") else ""
		return f"Not in the complete official list of {why['source']}{read}.{listed}"
	if reason == ABOVE_BAND:
		limit = f"Above {why['limit_mhz']} MHz, the end of the TV band there." if why.get("limit_mhz") else "Outside the TV bands."
		return limit + listed
	if reason == NOT_IN_USE:
		return why.get("note", "This channel is no longer in use there.") + listed
	if reason == CORRECTION:
		return f"Taken out by the maintainers: {why.get('note', '').rstrip('.')}."
	if reason == MOVED:
		return "The region went to another one, which has it."
	if reason == SAME_LINE:
		return f"It is one line with {why['note']} now." if why.get("note") else "It is one line with another one now."
	if reason == PUT_BACK:
		return "The maintainers put a list of before back, which does not have it."
	if not now:
		return "No source lists it any more." + (f" Last listed by {_and(last)}." if last else "")
	weight = f" (weight {number(why['weight'])}, needed {number(why['needed'])})" if "weight" in why else ""
	stopped = [s for s in last if s not in now]
	return (f"Too few sources: only {_and(now)} still list{'s' if len(now) == 1 and now[0] != RECEIVERS else ''} it{weight}."
		+ (f" {_and(stopped)} stopped." if stopped else ""))


def grouped(whys):
	"""The lines of a region or satellite that is gone, those with the same reason together: ["474 MHz, 482 MHz: No source ..."]."""
	by = {}
	for w in whys:
		by.setdefault(text(w), []).append(w["line"])
	return [f"{', '.join(lines)}: {why}" for why, lines in by.items()]
