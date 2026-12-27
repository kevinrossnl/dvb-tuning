"""The report of satellites.xml: the summary of the run (markdown()) and the rows of the pages per position
(reports/satellites/<position>.md, dvbgen/report_pages.py).

The pages are about the list as it is published, but only `dvbgen combine` knows what every source said, and after it the
retention still keeps lines that would leave. So the rows are made in two steps:

	markdown(result)               in combine: the summary, and what the sources said of every line, kept (_keep_run())
	finish(satellites, waiting)    with the finished list (scripts/satellites/check_output.py): the rows on their pages
	numbers()                      after that, in any process of the run: the totals, for a page about the whole list

On a page: "Positions" (lines, how many wait, which sources), "Sources disagree" (every field, with the weight of every
value and which sources are one vote), "Not in the list" (every line some source has, and why it is not in) and "Check
these lines" (dvbgen/plausibility.py, dvbgen/checks.py, and what receivers and polarizations contradict). Receiver scans
are a number there, never a name.
"""
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import asdict

from . import deliveries, list_ages, report_pages
from .checks import PAGE_COLUMNS, band_of, position_label
from .markdown_text import cell, escape as _esc
from .combine import DEFAULT_T2MI_PID, _units
from .model import FEC, MODULATIONS, OPTIONAL, POL_LETTERS, SYSTEMS, Transponder, band, main_band

NAMES = {
	"fec_inner": {v: k for k, v in FEC.items()},
	"system": {v: k for k, v in SYSTEMS.items()},
	"modulation": {v: k for k, v in MODULATIONS.items()},
}


def _places(result):
	"""position -> its name in every report (checks.position_label()), by the band most of its lines are in."""
	lines = defaultdict(list)
	for c in result.clusters:
		lines[c.position].append(c.transponder or c.observations[0].transponder)
	return {p: position_label(p, main_band(tps)) for p, tps in lines.items()}


def _value(name, value):
	if value is None:
		return "-"
	if name in NAMES:
		return NAMES[name].get(value, str(value))
	if name == "symbol_rate":
		return f"{value // 1000}"
	if name == "frequency":
		return f"{value // 1000}"
	return str(value)


def _tp(c):
	t = c.transponder or c.observations[0].transponder
	return f"{report_pages.position_name(c.position, t.frequency)} {t.label()}"


# Sections with more rows than this are folded (<details>): the page stays short and every section stays reachable.
FOLD_ROWS = 10


def _section(title, intro, header, rows, fold=FOLD_ROWS):
	"""## title (count), an optional line of explanation, and the table; folded when it is long. rows: table lines."""
	count = len(rows)
	lines = [f"## {title} ({count})", ""]
	if intro:
		lines += [intro, ""]
	if not rows:
		return lines + ["None.", ""]
	table = header + rows
	if count > fold:
		return lines + ["<details>", f"<summary>Show the {count} rows</summary>", ""] + table + ["", "</details>", ""]
	return lines + table + [""]


def markdown(result):
	"""The summary of the run; the rows of the pages per position wait for finish()."""
	_keep_run(result)
	places = _places(result)
	lines = ["# satellites.xml: differences between sources", ""]
	total = len(result.clusters)
	included = sum(c.included for c in result.clusters)
	conflicts = [c for c in result.clusters if c.conflicts]
	lines.append(f"Satellites (satellites.xml): sources {', '.join(_esc(s) for s in _grouped(result.sources))}. Transponders: {total}, in the output: {included}, with disagreements: {len(conflicts)}.")
	lines.append("")

	gate_state = getattr(result, "gate", "")
	if gate_state:
		lines += [f"Position gate: {cell(gate_state)}.", ""]
		rows = [f"| {position_label(p, r['band'])} | {r['transponders']} | {', '.join(_esc(s) for s in r['sources'])} | {_esc(r['why'])} |"
			for p, r in sorted(result.review.items())]
		lines += _section("Positions to review", "New positions (not in the previous output) without an active "
			"geostationary object or ITU filing nearby are not in satellites.xml. A maintainer checks them and approves a "
			"real one in curated/satellites/positions-allowlist.json (docs/maintainers/).",
			["| Position | Transponders | Sources | Why |", "|---|---|---|---|"], rows)
	lines += ["## Per source", "", "Every line a source gives counts here, also the ones that are not in the list. The page about the quality per source "
		"counts only the lines in the list, so its numbers are lower.", "", "| Source | Transponders | Only in this source | In the minority on a field |", "|---|---|---|---|"]
	lines += [f"| {_esc(s)} | {n['lines']} | {n['alone']} | {n['outvoted']} |" for s, n in source_numbers(result).items()]
	lines.append("")

	if result.moved:
		rows = [f"| {_esc(source)} | {position_label(old, places[new].split()[1])} | {places[new]} |" for (source, old), new in sorted(result.moved.items(), key=lambda kv: (kv[0][0], kv[0][1]))]
		lines += _section("Positions aligned", "Positions of a source that were moved to the position the other sources use.",
			["| Source | Position | Aligned to |", "|---|---|---|"], rows)

	# Receiver scans are one column (a column per receiver made the report grow with every scan).
	plain = [s for s in result.sources if "/" not in s]
	scans = len(result.sources) - len(plain)
	named = [(p, names) for p, names in sorted(result.positions.items()) if len(set(names.values())) > 1]
	rows = [f"| {places[p]} | " + " | ".join([_esc(names.get(s, "")) for s in plain] + ([_receiver_names(names)] if scans else []))
		+ " |" for p, names in named]
	columns = [_esc(s) for s in plain] + ([f"receiver scans ({scans})"] if scans else [])
	lines += _section("Satellite names that differ", "", ["| Position | " + " | ".join(columns) + " |",
		"|---|" + "---|" * len(columns)], rows)

	plain = [s for s in plain if s not in result.confirm_only]  # a confirming source has only the positions it reads
	missing = [(p, names) for p, names in sorted(result.positions.items()) if any(s not in names for s in plain)]
	rows = [f"| {places[p]} | {_esc(next(iter(names.values())))} | {', '.join(_esc(s) for s in plain if s not in names)} |" for p, names in missing]
	lines += _section("Positions missing in a source", "Receiver scans are not listed: a scan only has the positions of its "
		"dish.", ["| Position | Name | Missing in |", "|---|---|---|"], rows)

	lines += _section("Proposals from receivers", proposals_intro(result),
		["| Transponder | Receiver reports | In the output | Receivers |", "|---|---|---|---|"], proposal_rows(result))

	summary = getattr(result, "signal", None)
	if summary is not None:
		lines += signal_section(summary, places)

	if getattr(result, "corrections", None) is not None:
		from . import corrections as corr
		rows = [f"| {e['action']} | {position_label(e['where'], band(e['transponder']['frequency']))} | {_esc(corr.describe('satellite', e['transponder']))} | {cell(e['reason'])} | "
			f"{cell(e['evidence'])} | {_esc(e['effect'])} |" for e in result.corrections]
		lines += _section("Maintainers' corrections", "curated/satellites/corrections.json: corrections the maintainers made by "
			"hand, each with its reason and evidence. \"add\": the line as it should be, a vote of the source "
			f"\"{corr.SOURCE}\" with weight {corr.WEIGHT:g}, more than all other sources together (it wins every field and "
			"confirms the line alone; provenance/satellites/ names it). \"remove\": the matching lines are left out "
			"(they leave after REMOVE_AFTER_DAYS days, like any line).",
			["| Action | Position | Line | Reason | Evidence | Effect |", "|---|---|---|---|---|---|"], rows)

	unnamed = getattr(result, "unnamed", None)
	if unnamed is not None:
		rows = [f"| {places[p]} | {_esc(name)} |" for p, name in sorted(unnamed.items())]
		lines += _section("Satellite names not in curated/satellites/names.json", "These positions are not in the maintainers' "
			"list of names, order and flags: the name comes from the previous output, else the heaviest "
			"source; flags 1. A maintainer adds them to curated/satellites/names.json (docs/maintainers/).",
			["| Position | Name used |", "|---|---|"], rows)

	return "\n".join(lines)


def _grouped(sources):
	"""Source names with all receiver scans as one "receiver scans (n)"."""
	plain = [s for s in sources if "/" not in s]
	n = len(sources) - len(plain)
	return plain + ([f"receiver scans ({n})"] if n else [])


def source_numbers(result):
	"""{source: {"lines", "alone" (no other source has the line), "outvoted" (fields another value won)}}, in the list or
	not; all receiver scans are one source."""
	lines, alone, outvoted = Counter(), Counter(), Counter()
	for c in result.clusters:
		shown = {_shown(s) for s in c.sources}
		lines.update(shown)
		alone.update(shown if len(shown) == 1 else ())
		for votes in c.conflicts.values():
			outvoted.update({_shown(s) for v in votes[1:] for s in v.sources})
	return {s: {"lines": lines[s], "alone": alone[s], "outvoted": outvoted[s]} for s in sorted(lines)}


def _receiver_names(names, shown=3):
	"""The names receivers give a position, each once, at most shown of them; not a name made of that of the receiver."""
	found = sorted({v for s, v in names.items() if "/" in s and v and s not in v})
	text = "; ".join(_esc(v) for v in found[:shown])
	return text + (f"; and {len(found) - shown} more" if len(found) > shown else "")


def signal_section(summary, places):
	"""The section "Signal values of receiver scans" (dvbgen/signal.py): what the margins did in this run."""
	intro = (f"{summary.scans} receiver scan{'s' if summary.scans != 1 else ''} with signal values (docs/how-it-works/signal-values.md, "
		"\"Signal values\"). The margin is the SNR the receiver measured minus the SNR the modulation and code rate need. "
		f"Locks with a small margin weigh less ({summary.edge} in this run); a lock below the SNR it needs is no vote, only a "
		"proposal (listed below). A missing line only counts as not seen by a scan that locked another transponder of the "
		"same position, polarization and LNB band with a good margin.")
	if summary.uncalibrated:
		intro += (" Read as without signal values, because most of their SNR readings are below what the locked carriers "
			f"need: {', '.join(_esc(s) for s in summary.uncalibrated)}.")
	rows = [f"| {_esc(source)} | {places[position]} {_esc(label)} | below by {-m:g} dB |"
		for source, position, label, m in summary.below]
	rows += [f"| {_esc(source)} | {places[position]} {_esc(label)} | {n:g} dB for an 80 cm dish, other accounts {mid:g} dB |"
		for source, position, label, n, mid in summary.unlikely]
	return _section("Signal values of receiver scans", intro + " Values that do not fit the dish size the receiver gives "
		"(more than 8 dB from the other accounts, for the same dish size) are listed for a check; they change nothing.",
		["| Receiver | Transponder | Margin |", "|---|---|---|"], rows)


def proposals_intro(result):
	text = ("One receiver account that is not trusted (curated/trusted-receivers.json) changes nothing in satellites.xml: "
		"what it reports differently is listed here. A scan of a second account (or a trusted one) confirms it; a "
		"maintainer can also approve it by hand. A transponder that only the receivers of one account report (trusted or "
		"not) needs a second account: it is listed here as \"would add it\".")
	gone = getattr(result, "expired", [])
	if gone:
		text += (f" Not counted because the scan is older than 90 days or has no scan date: "
			f"{', '.join(_esc(s) for s in gone)}.")
	return text


def _line(t):
	return (f"{_value('frequency', t.frequency)} {POL_LETTERS[t.polarization]} {_value('symbol_rate', t.symbol_rate)} "
		f"{_value('system', t.system)} {_value('modulation', t.modulation)} {_value('fec_inner', t.fec_inner)}")


FIELD_NAMES = {"fec_inner": "FEC", "symbol_rate": "symbol rate", "is_id": "MIS", "pls_mode": "PLS mode", "pls_code": "PLS code",
	"t2mi_plp_id": "T2MI PLP", "t2mi_pid": "T2MI PID"}


def full_line(t):
	"""A transponder with every value: 12399 H 30000 DVB-S2 8PSK 3/4, then its stream and scrambling values."""
	return _line(t) + "".join(f" {FIELD_NAMES[k]} {getattr(t, k)}" for k in OPTIONAL if getattr(t, k) is not None)


def proposal_rows(result):
	"""Rows of "Proposals from receivers": per transponder the fields one account that is not trusted reports otherwise,
	and transponders receivers would add."""
	rows = []
	for c in sorted((c for c in result.clusters if getattr(c, "proposals", None)),
			key=lambda c: (c.position, c.transponder.frequency if c.transponder else 0)):
		fields = {k: v for k, v in c.proposals.items() if k != "included"}
		sources = sorted({s for votes in c.proposals.values() for v in votes for s in v.sources})
		if fields:
			said = "; ".join(f"{name} {_value(name, v.value)}" for name, votes in fields.items() for v in votes)
			out = "; ".join(f"{name} {_value(name, getattr(c.transponder, name))}" for name in fields)
		else:
			said, out = "this transponder", ("not in it" if not c.included else "in it")
		if "included" in c.proposals and not c.included:
			said += " (would add it)"
		rows.append(f"| {_tp(c)} | {said} | {out} | {', '.join(_esc(s) for s in sources)} |")
	return rows


def satellite_sources(result):
	"""position -> {source: how many lines of the output it has} (all receiver scans together)."""
	per = defaultdict(Counter)
	for c in result.clusters:
		if c.included:
			per[c.position].update({_shown(s) for s in c.sources})
	return dict(per)


def satellite_days(result):
	"""position -> the text of "Last changed": the day each source gives itself (dvbgen/list_ages.py), then the day of the newest
	receiver scan, which is a measurement and says so."""
	days, scans = list_ages.of_satellites(result.clusters, result.config), defaultdict(set)
	scanned = (result.config.scanned if result.config is not None else None) or {}
	for c in result.clusters:
		if c.included:
			scans[c.position] |= {scanned.get(s) for s in c.sources if "/" in s} - {None, ""}
	return {p: "; ".join([list_ages.text(days.get(p, {}))] + ([f"received {max(scans[p])}"] if scans[p] else [])) for p in {**days, **scans}}


# --- the pages per position ---

RECEIVERS = "receiver scans"
RUN_FILE = "satellites-run.json"  # in the folder of the rows (report_pages.ENV): what waits for finish(), then the numbers
POSITION = deliveries.by_folder("satellites").unit.capitalize()
CHECK_COLUMNS = (POSITION, *PAGE_COLUMNS)
LEFT_OUT_COLUMNS = (POSITION, "Line", "Why", "Sources (weight)")


def _shown(source):
	return RECEIVERS if "/" in source else source


def _names(sources):
	"""Source names as a page shows them: the receiver scans as a number."""
	return ", ".join(_grouped(sorted(set(sources))))


def _weight(value):
	return f"{round(value, 2):g}"


def _one_vote(sources, weight=None):
	"""Sources that are one vote, with their weight: "sat-si + receiver-si = one vote, counted once: 1.5"."""
	names = _grouped(sorted(set(sources)))
	return " + ".join(names) + (" = one vote, counted once" if len(names) > 1 else "") \
		+ (f": {_weight(weight)}" if weight is not None else "")


def values_text(name, votes, config=None, proposals=()):
	"""The cell "Values" of a field the sources disagree on, the value of the output first and bold: every value with its
	weight and what that is made of. Sources that are one vote (Vote.parts) are one item with one weight; a source whose
	origin voted for another value says so."""
	chose = {voter: vote for vote in votes for voter, weight, _ in vote.parts if weight > 0}
	confirming = config.confirm_only if config is not None else ()
	out = []
	for i, vote in enumerate(votes):
		voters = defaultdict(lambda: [0.0, []])
		for voter, weight, sources in vote.parts:
			voters[voter][0] += weight
			voters[voter][1] += sources
		items = []
		for voter, (weight, sources) in sorted(voters.items(), key=lambda kv: (-kv[1][0], kv[0])):
			if weight > 0:
				items.append(_one_vote(sources, weight if len(voters) > 1 else None))
			elif voter in chose:
				items.append(f"{' + '.join(_grouped(sorted(set(sources))))}: 0, these sources have one vote and chose "
					f"{_field_value(name, chose[voter].value)}")
			else:
				items.append(f"{' + '.join(_grouped(sorted(set(sources))))}: 0"
					+ (", it only confirms" if set(sources) <= set(confirming) else ""))
		value = _esc(_field_value(name, vote.value))
		tie = f", tie: {vote.tie_break} decides" if vote.tie_break else ""
		out.append((f"**{value}**" if i == 0 else value) + _esc(f" ({_weight(vote.weight)}{tie}; {'; '.join(items)})"))
	out += [_esc(f"{_field_value(name, v.value)} (0; {_names(v.sources)}: only a proposal, a second account must report it)")
		for v in proposals]
	return report_pages.Markdown(" · ".join(out))


def _counted(c, config):
	"""(cell "Sources (weight)", total weight) of a line, as the decision to list it counts them."""
	units = _units(c.observations, config)
	voters = defaultdict(set)
	for s in c.sources:
		voters[config.groups.get(s) or config.joint.get(s) or s].add(s)
	return ("; ".join(_one_vote(sources, units.get(voter, 0.0)) for voter, sources in sorted(voters.items())), sum(units.values()))


def why(c, result):
	"""(reason in a few words, the rest of the sentence) for a line that is not in the list."""
	config = result.config
	for p in result.polarization:
		if p.left_out is c:
			other = next(s for s in p.sides if s is not c)
			return "other polarization", f"{p.why}; {other.transponder.label()} is in the list"
	if c.reason.startswith(("removed by", "the same transponder as")):
		return ("correction" if c.reason.startswith("removed") else "double"), c.reason
	if c.position in result.review and "to review" in c.reason:
		return "new position", f"{result.review[c.position]['why']}; a maintainer checks it"
	names = set(c.sources)
	if names and all(config.groups.get(s) for s in names):
		return "one receiver account", "only receivers report it, and at least 2 accounts must count"
	if names and names <= config.confirm_only:
		return "only confirms", f"{', '.join(sorted(names))} only confirms what another source lists"
	needed = f"needed {_weight(config.single_source_weight)}"
	if config.min_sources <= len(result.sources):
		needed += f" or {config.min_sources} sources"
	rest = f"weight {_weight(_counted(c, config)[1])}, {needed}"
	return "too few sources", rest


def _checks(result):
	"""[(position, Transponder, line, check, why)] of what the sources contradict in the list."""
	out = []
	for p in result.polarization:
		if p.left_out is None:
			a, b = p.sides
			sides = "; ".join(f"{c.transponder.label()}: {_names(c.sources)}" for c in p.sides)
			out.append((p.position, a.transponder, f"{full_line(a.transponder)} and {full_line(b.transponder)}",
				"two polarizations of what may be one carrier", f"{p.why} ({sides})"))
	for u in result.unseen or ():
		n = len(u.trusted) + u.others
		out.append((u.position, u.output, full_line(u.output), "no receiver sees the line LyngSat has here",
			f"{', '.join(u.sources)}: {full_line(u.line)}; {n} receiver scan{'s' if n != 1 else ''} of this position"))
	return out


def _run_file():
	folder = os.environ.get(report_pages.ENV)
	return os.path.join(folder, RUN_FILE) if folder else None


def _keep_run(result):
	"""Keep what the sources said for finish(); nothing without the folder of a run (report_pages.add())."""
	path = _run_file()
	if not path or result.config is None:
		return
	lines = []
	for c in sorted(result.clusters, key=lambda c: (c.position, c.transponder.frequency, c.transponder.polarization)):
		lone = {k: v for k, v in c.proposals.items() if k != "included"}
		fields = [k for k in vars(c.transponder) if k in c.conflicts or k in lone]
		if c.included and not fields:
			continue
		entry = {"position": c.position, "transponder": asdict(c.transponder), "included": c.included, "disagree":
			[[FIELD_NAMES.get(k, k), values_text(k, c.conflicts.get(k) or [_only_vote(c, k, result.config)], result.config, lone.get(k, ()))]
				for k in fields]}
		if not c.included:
			entry["why"], entry["sources"] = why(c, result), _counted(c, result.config)[0]
		lines.append(entry)
	per = Counter(len(origins(c.sources)) for c in result.clusters if c.included)
	run = {"lines": lines, "sources": satellite_sources(result), "changed": satellite_days(result),
		"checks": [[p, t.frequency, *rest] for p, t, *rest in _checks(result)],
		"numbers": {"sources": source_numbers(result),
			"origins": dict(sorted(per.items()))}}
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a fixed name
		json.dump(run, f, ensure_ascii=False)


def _only_vote(c, name, config):
	"""The one vote of a field that only a proposal contradicts."""
	from .combine import _vote, _voters
	return _vote(name, _voters(name, c.observations, config), config)[0]


def _load_run():
	path = _run_file()
	if not path or not os.path.exists(path):
		return None
	with open(path, encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a fixed name
		return json.load(f)


def waiting(path):
	"""{position: [Transponder]} of the lines the retention keeps, from its state (satellites-retention.json)."""
	out = defaultdict(list)
	if os.path.exists(path):
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			for e in json.load(f).get("missing", []):
				out[e["position"]].append(Transponder(**e["transponder"]))
	return dict(out)


def finish(satellites, kept=None):
	"""Add the rows of combine to the pages, now the list is finished. satellites: the published list; kept: waiting(). A
	line that left but still waits is in the list, so it is not under "Not in the list". -> False when combine kept
	nothing (no folder of a run)."""
	from .retention import pairs
	run, kept = _load_run(), kept or {}
	if run is None:
		return False
	reasons, by_position = Counter(), defaultdict(list)
	for e in run["lines"]:
		e["transponder"] = Transponder(**e["transponder"])
		by_position[e["position"]].append(e)
	for position, entries in by_position.items():
		out = [e for e in entries if not e["included"]]
		still = pairs(kept.get(position, []), [e["transponder"] for e in out])
		for i, e in enumerate(out):
			e["waits"] = i in still
	for e in run["lines"]:
		t, position = e["transponder"], e["position"]
		place, code = report_pages.position_name(position, t.frequency), report_pages.satellite_code(position, t.frequency)
		state = "" if e["included"] else " (waits to be removed)" if e["waits"] else " (not in the list)"
		report_pages.add("satellites", code, "disagree", (POSITION, "Line", "Field", "Values (weight; sources)"),
			[(place, full_line(t) + state, name, report_pages.Markdown(text)) for name, text in e["disagree"]])
		if not e["included"] and not e["waits"]:
			reason, rest = e["why"]
			reasons[reason] += 1
			report_pages.add("satellites", code, "left_out", LEFT_OUT_COLUMNS,
				[(place, full_line(t), f"{reason}: {rest}", e["sources"])])
	for position, frequency, line, check, reason in run["checks"]:
		report_pages.add("satellites", report_pages.satellite_code(position, frequency), "check", CHECK_COLUMNS,
			[(report_pages.position_name(position, frequency), line, check, reason)])
	for sat in satellites:
		label = position_label(sat.position, band_of(sat))
		counts = run["sources"].get(str(sat.position), {})
		text = ", ".join(f"{name} {n}" for name, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
		report_pages.add("satellites", label.split()[0].lower(), "overview", (POSITION, "Satellite", "Lines", "Last changed",
			"Waiting to be removed", "Sources (lines)"), [(label, sat.name, len(sat.transponders), run["changed"].get(str(sat.position), list_ages.NOT_KNOWN),
			len(kept.get(sat.position, [])), text or "-")])
	run["numbers"].update(positions=len(satellites), lines=sum(len(s.transponders) for s in satellites),
		waiting=sum(map(len, kept.values())), left_out_why=dict(reasons.most_common()))
	with open(_run_file(), "w", encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a fixed name
		json.dump({"numbers": run["numbers"], "left_out": [[e["position"], asdict(e["transponder"])] for e in run["lines"]
			if not e["included"] and not e["waits"]]}, f, ensure_ascii=False)
	return True


def left_out_lines():
	"""[(position, Transponder)] of the rows finish() added to "Not in the list"."""
	return [(position, Transponder(**t)) for position, t in (_load_run() or {}).get("left_out", ())]


def count_left_out(reasons):
	"""Add rows of "Not in the list" that come from somewhere else ({reason: rows}) to left_out_why of numbers()."""
	run = _load_run()
	if run is None or "left_out_why" not in run["numbers"]:
		return
	run["numbers"]["left_out_why"] = dict((Counter(run["numbers"]["left_out_why"]) + Counter(reasons)).most_common())
	with open(_run_file(), "w", encoding="utf-8") as f:  # NOSONAR - a folder of compare.sh and a fixed name
		json.dump(run, f, ensure_ascii=False)


def numbers():
	"""The totals of satellites.xml in this run, after finish(); {} without them. The rows of the pages are counted from the
	pages, so a total is always the sum of the headings:

	positions, lines, waiting     of the published list
	pages                         how many pages there are
	disagree, left_out, check     the rows of that part on all pages together
	left_out_why                  {reason: lines}
	sources                       {source: {"lines", "alone" (no other source has it), "outvoted"}}, lines also of those not
	                              in the list; all receiver scans are one
	origins                       {how many independent origins: lines of the list}"""
	found = (_load_run() or {}).get("numbers", {})
	if "positions" not in found:
		return {}
	pages = [parts for (kind, _), parts in report_pages.pages().items() if kind == "satellites"]
	rows = Counter({part: sum(len(p[part].rows) for p in pages if part in p) for part in ("disagree", "left_out", "check")})
	return {**found, "pages": len(pages), **rows}


def pages_markdown(n):
	"""The section "Per position" of the summary, from numbers()."""
	return [f"## Per position ({n['pages']})", "",
		f"satellites.xml has {n['lines']} lines on {n['positions']} positions; {n['waiting']} of them wait to be removed. Every "
		"row is on the page of its position in reports/satellites/. ", "", "| On the pages | Rows |", "|---|---|",
		*(f"| {report_pages.PARTS[part]} | {n[part]} |" for part in ("disagree", "left_out", "check")), "",
		"| Not in the list, because | Lines |", "|---|---|", *(f"| {_esc(k)} | {v} |" for k, v in n["left_out_why"].items()), ""]


def origins(sources):
	"""The independent sources of a line: receiver scans are one together, the corrections are none."""
	return {"receiver scans" if "/" in s else s for s in sources if s != "corrections"}


def _field_value(name, value):
	if name == "t2mi_pid" and value is None:
		return f"{DEFAULT_T2MI_PID} (default)"
	return _value(name, value)


def _anchor(heading):
	"""The id GitHub gives a heading: lower case, punctuation removed, spaces become -."""
	return "-".join(re.sub(r"[^\w\- ]", "", heading.strip().lower()).split(" "))


DETAILS_FOLDER = "reports"
DETAIL_BYTES = 16 * 1024  # a folded table longer than this goes to its own file in DETAILS_FOLDER
README_BUDGET = 400 * 1024  # GitHub shows a README up to 500 KiB; below this budget nothing else moves
TYPES = tuple((d.filename, d.folder) for d in deliveries.DELIVERIES)
DETAILS = re.compile(r"<details>\n<summary>(?P<summary>[^\n]*)</summary>\n(?P<body>.*?)\n</details>\n?", re.S)


def section_type(h2, h3):
	"""The delivery type of a part of the report: the file a ### heading names, else the file of the ## heading
	("Plausibility: cables.xml (3)") or its first word (Cable..., Terrestrial..., Official terrestrial...), else satellites."""
	for heading in (h3, h2):
		for name, kind in TYPES:
			if re.search(rf"(?<![\w.-]){re.escape(name)}(?![\w.-])", heading):
				return kind
	title = h2.lstrip("# ").lower()
	for d in deliveries.NETWORKS:
		if title.startswith((d.key, f"official {d.key}")):
			return d.folder
	return "satellites"  # by design: the headings of the satellite sections do not name their type


def _slug(text):
	text = re.sub(r"\(\d+\)", "", text.lower())
	words = [w for w in re.split(r"[^a-z0-9]+", text) if w and not w.isdigit() and w not in ("show", "the", "other", "of", "rows")]
	return "-".join(words)


DETAIL_WORDS = 6  # at most this many words after the type in the name of a file of report/
DETAIL_CHARS = 54  # and at most this many characters (with "-<n>" and ".md" at most 60, dvbgen/published.py)
UNIT = re.compile(r"^(?:show )?(?:the )?(?:other )?\d+(?: of \d+)? ([a-z]+)\b")


def detail_name(kind, h2, h3, summary):
	"""The name of a file of report/: the type, then the words of the ## and ### headings (without the type)
	and of the summary only the word after its count ("Show the 1029 lines": lines), at most DETAIL_WORDS words. The
	summary is a sentence and never part of the name."""
	d = deliveries.by_folder(kind)
	drop = {kind, "xml"} | ({d.key} if d.networks else set())  # the type is in front already
	unit = UNIT.match(summary.strip().lower())
	parts = (h2, h3) + ((unit.group(1),) if unit else ())
	words = [w for part in parts for w in _slug(part).split("-") if w and w not in drop]
	words = list(dict.fromkeys(words))[:DETAIL_WORDS]
	while len(words) > 1 and len("-".join([kind] + words)) > DETAIL_CHARS:
		words.pop()
	return "-".join([kind] + words)


def detail_title(h2, h3):
	"""The heading of a file of report/: the ## heading, then the ### heading without the part it repeats
	("Terrestrial (terrestrial.xml)" and "Terrestrial: kept for now (1037)": "Terrestrial (terrestrial.xml): kept for
	now (1037)")."""
	top, sub = h2[3:].strip(), h3[4:].strip()
	if not sub:
		return top
	first = top.split(" (")[0].split(":")[0].strip().lower()
	head, sep, rest = sub.partition(": ")
	if sep and head.strip().lower() == first:
		sub = rest
	return f"{top}: {sub}"


def _move_details(ordered, folder):
	"""Move long folded tables (<details>) to files in folder/reports/, longest first: every one longer than
	DETAIL_BYTES, then more while the report is longer than README_BUDGET. Each file is named with its type first
	(satellites-, cables-, terrestrial-) and the README links to it. -> the sections with the links."""
	import os
	blocks = []  # (length, section index, match)
	for i, section in enumerate(ordered):
		for m in DETAILS.finditer(section):
			blocks.append((len(m.group(0).encode()), i, m))
	total = sum(len(s.encode()) for s in ordered)
	chosen = []
	for length, i, m in sorted(blocks, key=lambda b: (-b[0], b[1], b[2].start())):
		if length <= DETAIL_BYTES and total <= README_BUDGET:
			break
		chosen.append((i, m))
		total -= length
	if not chosen:
		return ordered
	target = os.path.join(folder, DETAILS_FOLDER)
	os.makedirs(target, exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	used, out = set(), list(ordered)
	for i in sorted({i for i, _ in chosen}):
		section = ordered[i]
		h2 = section.splitlines()[0]
		pieces, last = [], 0
		for m in sorted((m for j, m in chosen if j == i), key=lambda m: m.start()):
			h3 = ([line for line in section[:m.start()].splitlines() if line.startswith("### ")] or [""])[-1]
			kind = section_type(h2, h3)
			name = detail_name(kind, h2, h3, m.group("summary"))
			unique, n = name, 2
			while unique in used:
				unique, n = f"{name}-{n}", n + 1
			used.add(unique)
			title = detail_title(h2, h3)
			with open(os.path.join(target, unique + ".md"), "w", encoding="utf-8") as f:  # NOSONAR - slug of a report heading ([a-z0-9-])
				f.write(f"# {title}\n\n{m.group('summary')}. Part of the [report](../README.md).\n\n{m.group('body').strip()}\n")
			said = re.sub(r"^Show (the )?", "", m.group("summary"))
			said = said[:1].upper() + said[1:]
			pieces += [section[last:m.start()], f"{said}: [{DETAILS_FOLDER}/{unique}.md]({DETAILS_FOLDER}/{unique}.md)\n"]
			last = m.end()
		out[i] = "".join(pieces) + section[last:]
	return out


LIST_FILES = deliveries.FILES
INTRO = ("What this run made from all sources for enigma2 receivers: {lists}. Below: where the sources differ, what "
	"changed, what was checked and the sources of every list.")


def _join(names):
	return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def title(lists):
	"""The first line of the results README for the lists of the run: "# Results: satellites.xml, cables.xml
	and terrestrial.xml" (only the lists that were written)."""
	return "# Results: " + _join([n for n in LIST_FILES if n in lists] or ["satellites.xml"])


def _retitle(head, files):
	"""head with the title of the lists among files and a line about what the report covers; unchanged when
	files names none of the lists."""
	lists = [n for n, _ in files or () if n in LIST_FILES]
	lines = head.split("\n")
	if not lists or not lines or not lines[0].startswith("# "):
		return head
	return "\n".join([title(lists), "", INTRO.format(lists=_join([n for n in LIST_FILES if n in lists]))] + lines[1:])


def arrange(text, files=None, licence=None, details=None):
	"""The finished report (after scripts/results/compare.sh appended "## Run"): Run and "Output check" move up under the summary line, followed by links to the files, the licence line and a list of
	contents. files: [(name, description)] for the Files list. details: the folder of the report; when given, long
	folded tables go to files in its subfolder reports/ (_move_details), so the README stays readable on GitHub."""
	parts = re.split(r"(?m)^(?=## )", text)
	head, sections = _retitle(parts[0], files), parts[1:]
	run = [s for s in sections if s.startswith("## Run")]
	check = [s for s in sections if s.startswith("## Output check")]
	rest = [s for s in sections if s not in run and s not in check]
	ordered = run + check + rest
	if details is not None:
		ordered = _move_details(ordered, str(details))
	out = [head.rstrip("\n"), ""]
	if files:
		out += ["Files: " + " · ".join(f"[{name}]({name}) ({desc})" for name, desc in files), ""]
	if licence:
		out += [f"Licence: {licence}", ""]
	titles = [s.splitlines()[0][3:].strip() for s in ordered]
	out += ["Contents: " + " · ".join(f"[{t}](#{_anchor(t)})" for t in titles), ""]
	return "\n".join(out) + "\n" + "".join(s.rstrip("\n") + "\n\n" for s in ordered).rstrip("\n") + "\n"
