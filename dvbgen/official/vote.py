"""Whether the cable and terrestrial feeds of official sources vote, and what would change if they did.

The setting is the environment variable CABLES_TERRESTRIAL_FEEDS_VOTE (repository variable of the results workflow):
"on" lets the feeds vote in cables.xml and terrestrial.xml, anything else (the default "off") keeps them out of the
output. Either way every run reports per feed what would change if it voted ("if it votes: +N / -N / ≠N"), so the
setting can be switched on after the feeds have run next to the output for a while. Weights: common.WEIGHTS (an
official terrestrial list 2, a cable provider's scan values 1.5).

How a feed votes (the vote itself is the one of dvbgen/networks.py, unchanged; this module only prepares the lines):
- a feed line is a source line of its network like any other, with the weight of its feed;
- a feed states only some values (cable: frequency, symbol rate, modulation; terrestrial: frequency, bandwidth,
  sometimes the system). A value the feed does not state is no vote: it is listed in
  the observation's `unstated`, dvbgen/networks.py decide() leaves the feed out of the vote on that field, the
  provenance does not name the feed for it, and the feed's own file (sources/<type>/<feed>.xml) has enigma2's default
  ("auto") there. Neither "auto" nor the output's value is counted for the feed: that would let a feed that says nothing
  about a field outvote a source that does, or confirm the output with its own value. Where the output already has the
  transponder (same network, PLP, within 1 MHz), its values are still copied into the observation, but only so that the
  feed line joins the same group as that line (combine.cluster measures the distance on all values); they do not vote.
  A field nobody in the group states gets enigma2's default. A terrestrial feed that names another system than that
  line (DVB-T against DVB-T2, SYSTEM_FIELDS) does vote "auto" for the values that belong to a system (modulation, code
  rates, guard interval, transmission mode, hierarchy) unless it states them: the values of the other system are wrong
  for the system it names. The provenance does not name the feed for them (unattribute), as the feed did not give them;
- a feed never takes a frequency out: it can confirm a line, add a line or a network, and take part in the vote of the
  values it states (with the vote's own rules: another bandwidth, for example, is another line next to it). Cable
  only: the open lists can have one frequency twice with another modulation, and the vote on the official value can make one
  line of them. Such a line is "merged" (difference()), not removed: a line with its frequency and symbol rate is left. In terrestrial two
  lines of one frequency (DVB-T and DVB-T2, two PLPs) are both real, so there every line less counts as removed. A feed
  whose vote would take a line out of the output (counted per feed before the vote) does not vote in that run, and if
  the feeds together would still remove a line, none of them votes (named in the report). Separately from the vote,
  a complete official list (FeedSource.complete) makes the lines that only the open lists give in its regions
  unconfirmed (dvbgen/official/complete.py), and a line above the broadcasting band of its country leaves unless
  a feed of that country lists it (dvbgen/bandlimits.py).
"""
import os
from dataclasses import replace

from .. import deliveries
from ..model import ATSC, TERRESTRIAL, CableTransponder, Observation
from .common import WEIGHTS

SETTING = "CABLES_TERRESTRIAL_FEEDS_VOTE"
ON = ("on", "1", "true", "yes")
KIND = "networkfeed"  # the source type of a feed in dvbgen/__main__.py
TOLERANCE_KHZ = 1000
SAME_RATE = 5000  # symbols/s: a rounded symbol rate, never 6875 and 6900 kS/s
# The values that belong to a system (DVB-T, DVB-T2: enigma2's System_DVB_T, System_DVB_T2): taken from the output
# only when the feed names no other system than the output line (terrestrial).
SYSTEMS = (0, 1)
SYSTEM_FIELDS = {TERRESTRIAL: ("constellation", "code_rate_hp", "code_rate_lp", "guard_interval", "transmission_mode",
	"hierarchy_information")}


def voting(environ=None):
	"""True when the feeds vote (SETTING on); default off."""
	return str((os.environ if environ is None else environ).get(SETTING, "off")).strip().lower() in ON


def weight(header, delivery):
	"""The weight of a feed when it votes: fixed per delivery system (common.WEIGHTS), not the weight_hint of the file."""
	return WEIGHTS[delivery]


def _plp(tp):
	return getattr(tp, "plp_id", 0)


def _near(tp, candidates):
	return [c for c in candidates if _plp(c) == _plp(tp) and abs(c.frequency - tp.frequency) <= TOLERANCE_KHZ]


def _other_system(line, have):
	"""Whether the feed line names another system (DVB-T, DVB-T2) than the output line have."""
	stated = line.values.get("system")
	return stated in SYSTEMS and getattr(have, "system", None) in SYSTEMS and stated != have.system


def prepare(name, lines, delivery, output=None):
	"""observations() and, per observation, the values the feed left at "auto" because it names another system than
	the output line: -> (observations, {index: (field, ...)})."""
	from .network_feed import attributes
	names = [k for part in attributes(delivery) for k in part]
	out, auto = [], {}
	for i, line in enumerate(lines):
		tp = line.transponder()
		net = (output or {}).get(line.network)
		have = _near(tp, net.transponders) if net else []
		skip = ()
		if have:
			def fit(c):
				return (-sum(getattr(c, k) == v for k, v in line.values.items()), abs(c.frequency - tp.frequency))
			nearest = min(have, key=fit)
			if _other_system(line, nearest):
				skip = tuple(k for k in SYSTEM_FIELDS.get(delivery, ()) if k not in line.values)
				if skip:
					auto[i] = skip
			fill = {k: v for k, v in vars(nearest).items() if k not in line.values and k not in skip}
			tp = replace(tp, **fill)  # for the grouping only: these values do not vote (unstated)
		unstated = tuple(k for k in names if k not in line.values and k not in skip)
		out.append(Observation(source=name, position=0, satellite=net.name if net else line.name, transponder=tp, index=i,
			delivery=delivery, network=line.network, unstated=unstated))
	return out, auto


def observations(name, lines, delivery, output=None):
	"""The lines of a feed as observations of source name. output: {network key: model.Network} of the output without
	the feeds: a stated value stays and votes; an unstated one is no vote (Observation.unstated) and is copied from the
	transponder the output has there (the one with the most values in common) only for the grouping; the values of a
	system are "auto" (and vote) when the feed names another system than that line (SYSTEM_FIELDS); a network the output
	has keeps its name (the feed does not rename it)."""
	return prepare(name, lines, delivery, output)[0]


def unattribute(result, previews):  # NOSONAR - returns its argument, changed in place, so calls can be chained
	"""The provenance of result (a NetworkResult with the feeds that vote) names a feed only for values it gave: the
	values it left at "auto" because it names another system than the output line (prepare) are not its values. The
	output does not change. -> result."""
	marks = {}
	for p in previews:
		if p["may_vote"]:
			for i, fields in p.get("auto", {}).items():
				marks[(p["source"], i)] = fields
	if not marks:
		return result
	for c in result.clusters:
		for o in c.observations:
			for k in marks.get((o.source, o.index), ()):
				if o.source in c.provenance.get(k, ()):
					c.provenance[k] = [s for s in c.provenance[k] if s != o.source]
	return result


def _by_maintainers(preview):
	from . import registry
	s = registry.BY_NAME.get(preview["source"])
	return s is not None and s.maintainers


def by_network(networks):
	return {n.key: n for n in networks}


def _merged(tp, after):
	"""Whether a cable line that is gone is one with a line that is left: the same frequency and symbol rate (within the tolerance of
	the vote for a rounded value), another modulation."""
	return isinstance(tp, CableTransponder) and any(abs(x.symbol_rate - tp.symbol_rate) <= SAME_RATE for x in _near(tp, after))


def difference(before, after, keys=None):
	"""Lines added, removed, merged (_merged(): cable only) and with other values from before to after (lists of model.Network), and
	networks with another name, per network key (only keys, when given). -> {"added", "removed", "merged", "changed", "renamed",
	"networks": {key: {"added", "removed", "merged", "changed", "name": (old, new) or None}}}."""
	old = {n.key: n for n in before if keys is None or n.key in keys}
	new = {n.key: n for n in after if keys is None or n.key in keys}
	total = {"added": 0, "removed": 0, "merged": 0, "changed": 0, "renamed": 0, "networks": {}}
	for key in sorted(set(old) | set(new)):
		a = list(old[key].transponders) if key in old else []
		b = list(new[key].transponders) if key in new else []
		row = {"added": 0, "removed": 0, "merged": 0, "changed": 0, "name": None}
		matched, rest = set(), []
		for tp in a:  # the same transponder first, then the nearest one with other values
			same = next((x for x in b if id(x) not in matched and vars(x) == vars(tp)), None)
			if same is not None:
				matched.add(id(same))
			else:
				rest.append(tp)
		for tp in rest:
			near = [x for x in _near(tp, b) if id(x) not in matched]
			if not near:
				row["merged" if _merged(tp, b) else "removed"] += 1
				continue
			best = min(near, key=lambda x: abs(x.frequency - tp.frequency))
			matched.add(id(best))
			row["changed"] += 1
		row["added"] = sum(1 for x in b if id(x) not in matched)
		if key in old and key in new and old[key].name != new[key].name:
			row["name"] = (old[key].name, new[key].name)
			total["renamed"] += 1
		if row["added"] or row["removed"] or row["merged"] or row["changed"] or row["name"]:
			total["networks"][key] = row
		for k in ("added", "removed", "merged", "changed"):
			total[k] += row[k]
	return total


def plan(found, base, feeds, delivery, config, combine):
	"""What every feed would change, and the observations of the feeds that may vote.

	found: the observations of the other sources; base: their result (networks.combine); feeds: [(path, header,
	lines)] (feeds.read_folder); combine(observations, config) -> NetworkResult. -> (previews, observations, weights):
	previews [{"feed", "source", "header", "lines", "weight", "difference", "may_vote", "auto", "waits"}] (auto: see prepare;
	waits: a feed of the lists per state or province without a lower limit in guard-baseline.json, so nobody saw a whole delivery yet),
	the observations of the feeds whose vote removes nothing, and their weights."""
	from . import guard
	output = by_network(base.networks)
	limits = guard.read_baseline(guard.BASELINE) if delivery == ATSC else {}
	previews, obs, weights = [], [], {}
	for path, header, lines in feeds:
		name = header.get("source") or os.path.splitext(os.path.basename(path))[0]
		w = weight(header, delivery)
		mine, auto = prepare(name, lines, delivery, output)
		keys = {line.network for line in lines}
		others = [o for o in found if o.network in keys]
		cfg = replace(config, weights={**config.weights, name: w}, kinds={**config.kinds, name: KIND})
		without = combine(others, config).networks
		with_feed = combine(others + mine, cfg).networks
		diff = difference(without, with_feed, keys)
		waits = delivery == ATSC and path not in limits
		may = diff["removed"] == 0 and not waits
		previews.append({"feed": path, "source": name, "header": header, "lines": lines, "weight": w, "difference": diff,
			"may_vote": may, "auto": auto, "waits": waits})
		if may:
			obs += mine
			weights[name] = w
	return previews, obs, weights


def feed_sources(previews):
	"""{source name: (origin, licence)} of the feeds that vote (may_vote), for their per-source files
	(sources/cables|terrestrial/<name>.xml of the results branch, networks.write_per_source)."""
	from . import registry
	out = {}
	for p in previews:
		if not p["may_vote"]:
			continue
		s = registry.BY_NAME.get(p["source"])
		by = "the maintainers" if s is not None and s.maintainers else "the workflow cables-terrestrial-sources"
		title = s.title if s is not None else p["source"]
		origin = f"[{title}]({s.page}), feed {p['feed']} of {by}" if s is not None else f"feed {p['feed']}"
		header = p["header"]
		licence = "; ".join(x for x in (header.get("terms"), header.get("attribution")) if x) or "the terms of that source"
		out[p["source"]] = (origin, licence)
	return out


def why_not(preview, on):
	"""Why a feed has no vote in this run, or None."""
	if preview.get("waits"):
		return "no whole delivery has been seen yet: guard-baseline.json has no lower limit for it"
	if not preview["may_vote"]:
		return "its vote would remove lines"
	return None if on else "the lists of official sources have no vote in this run"


def numbers(preview, on):
	"""What the report says about a feed, as plain JSON values: "changes" is what its vote alone would change."""
	from . import registry
	s = registry.BY_NAME.get(preview["source"])
	header, why = preview["header"], why_not(preview, on)
	return {"source": preview["source"], "country": s.country if s else None, "maintainers": _by_maintainers(preview),
		"read": (header.get("source_fetched") or header.get("generated") or "?")[:10], "votes": why is None, "why_not": why,
		"units": len({line.network for line in preview["lines"]}), "lines": len(preview["lines"]),
		"changes": {k: preview["difference"][k] for k in ("added", "removed", "merged", "changed", "renamed")}}


def markdown(delivery, previews, networks, on, note=None, compare=None):
	"""The report section of the feeds of one delivery system. networks: the output (model.Network); on: whether the
	feeds voted; note: why they did not although the setting is on; compare: dvbgen/official/compare.py."""
	from . import compare as comparing
	from ..markdown_text import escape
	from ..report_pages import network_name
	compare = compare or comparing
	names = {**{line.network: line.name for p in previews for line in p["lines"]}, **{n.key: n.name for n in networks}}
	kind = deliveries.get(delivery)
	file = kind.filename
	state = ("they vote (setting " + SETTING + " on)" if on else
		"they do not vote yet (setting " + SETTING + " off): the output is the same as without them")
	lines = [f"## {kind.title} feeds of official sources", "",
		f"Feeds made from the lists of regulators, network operators and providers: weekly by the workflow "
		f"cables-terrestrial-sources, and by the maintainers for the pages a workflow can not read (inputs/feeds/"
		f"{kind.folder}/, marked \"maintainers\"; sources, terms and attribution in "
		f"docs/sources/cables-terrestrial-official.md): {state}. All of them have the same weight and rules. "
		f"Weight when they vote: {WEIGHTS[delivery]:g}; the vote of a feed never removes a frequency: it confirms or adds "
		"lines and votes on the values it states; two cable lines of one frequency can become one (\"merged\") (a complete list can make other lines unconfirmed: \"complete official "
		"lists\" above). \"If it votes\": what the feed alone would change in this run's output "
		"(+ lines added, − lines removed, ≠ lines with other values; networks renamed), per network only for a feed that does "
		"not vote.", ""]
	if note:
		lines += [f"- {note}", ""]
	if not previews:
		return lines + ["No feeds in this run.", ""]
	lines += [f"| Feed | Downloaded | Networks | Lines | Same network in {file} | new | different | same | auto in the file "
		f"| only in {file} | If it votes: + / − / ≠ lines (networks renamed) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
	for p in previews:
		r = compare.compare(p["lines"], networks, delivery)
		d = p["difference"]
		fetched = (p["header"].get("source_fetched") or p["header"].get("generated") or "?")[:10]
		vote = f"+{d['added']} / −{d['removed']} / ≠{d['changed']} ({d['renamed']})" + (f", {d['merged']} merged" if d["merged"] else "")
		if not p["may_vote"]:
			vote += (" — no lower limit yet (guard-baseline.json): does not vote" if p.get("waits")
				else " — would remove lines: does not vote")
		by = " (maintainers)" if _by_maintainers(p) else ""
		lines.append(f"| {p['source']}{by} | {fetched} | {r['networks']} | {r['lines']} | {r['matched_networks']} | {r['new']} | "
			f"{r['different']} | {r['same']} | {r['auto']} | {r['only_in_file']} | {vote} |")
	lines.append("")
	for p in previews:
		rows = p["difference"]["networks"]
		attribution = p["header"].get("attribution") or ""
		lines.append(f"- {p['source']}: {attribution}" + (f"; terms: {p['header']['terms']}" if p["header"].get("terms") else ""))
		if not rows or not why_not(p, on):  # what a feed that votes would change is in the lists already
			continue
		lines += ["", "<details>", f"<summary>{p['source']}: the {len(rows)} networks that would change if it voted</summary>", "",
			"| Network | + | − | merged | ≠ | Name |", "|---|---|---|---|---|---|"]
		for key, row in rows.items():
			name = f"{row['name'][0]} → {row['name'][1]}" if row["name"] else ""
			lines.append(f"| {escape(network_name(names.get(key, key), key))} | {row['added']} | {row['removed']} | {row['merged']} | {row['changed']} | {escape(name)} |")
		lines += ["", "</details>", ""]
	lines.append("")
	return lines
