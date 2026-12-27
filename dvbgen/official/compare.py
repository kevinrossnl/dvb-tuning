"""A feed next to a cables.xml / terrestrial.xml (the output of this run, or the file of oe-alliance or OpenPLi):
information for the report, never a change of a feed or of the output.

Per feed:
- networks with the same key in the file (dvbgen/networks.py network_key of both names) and, in those, the lines of
  the feed that the file does not have (no line within 1 MHz: "new"), that it has with other values (only the values
  the feed states: symbol rate and modulation for cable, bandwidth and system for terrestrial: "different"; auto in
  the file where the feed states a value: "auto in the file"), and the lines of the file the feed does not have;
- networks of the feed that the file does not have at all, with their lines;
- per country: the frequencies of the feed that no network of that country in the file has.
"""
from collections import defaultdict

from .. import deliveries
from .common import ATSC, CABLE, TERRESTRIAL

COMPARED = {CABLE: ("symbol_rate", "modulation"), TERRESTRIAL: ("bandwidth", "system"), ATSC: ("modulation", "system")}
# enigma2's "auto" of a value: a line of the file with auto there is not different (counted as "auto in the file");
# none for cable, where an automatic modulation in the file counts as different
AUTO = {CABLE: {}, TERRESTRIAL: {"bandwidth": 3, "system": -1}, ATSC: {"modulation": 0}}


def _fits(tp, line, delivery):
	"""-> "same", "auto" (the file has auto where the feed states a value) or None (different)."""
	state = "same"
	auto = deliveries.pick(delivery, AUTO)
	for k in deliveries.pick(delivery, COMPARED):
		if k not in line.values or getattr(tp, k) == line.values[k]:
			continue
		if k in auto and auto[k] == getattr(tp, k):
			state = "auto"
			continue
		return None
	return state


def compare(lines, networks, delivery):
	"""lines: [network_feed.Line]; networks: [model.Network] (dvbgen/networkxml.read, or the generator's result). -> dict of counts."""
	by_key = {n.key: n for n in networks}
	country_freqs = defaultdict(set)
	for n in networks:
		for tp in n.transponders:
			country_freqs[n.key.split("-", 1)[0]].add(tp.frequency)
	result = {"networks": len({l.network for l in lines}), "lines": len(lines), "matched_networks": 0, "new": 0,
		"different": 0, "same": 0, "auto": 0, "only_in_file": 0, "unmatched_networks": 0, "unmatched_lines": 0,
		"not_in_country": 0, "matched": []}
	grouped = defaultdict(list)
	for l in lines:
		grouped[l.network].append(l)
	for key, group in sorted(grouped.items()):
		net = by_key.get(key)
		cc = key.split("-", 1)[0]
		result["not_in_country"] += sum(1 for l in group if not any(abs(f - l.frequency) <= 1000 for f in country_freqs[cc]))
		if net is None:
			result["unmatched_networks"] += 1
			result["unmatched_lines"] += len(group)
			continue
		result["matched_networks"] += 1
		row = {"network": key, "file_name": net.name, "new": 0, "different": 0, "same": 0, "auto": 0, "only_in_file": 0}
		for l in group:
			near = [t for t in net.transponders if abs(t.frequency - l.frequency) <= 1000]
			fits = [_fits(t, l, delivery) for t in near]
			if not near:
				row["new"] += 1
			elif "same" in fits:
				row["same"] += 1
			elif "auto" in fits:
				row["auto"] += 1
			else:
				row["different"] += 1
		row["only_in_file"] = sum(1 for t in net.transponders if not any(abs(t.frequency - l.frequency) <= 1000 for l in group))
		for k in ("new", "different", "same", "auto", "only_in_file"):
			result[k] += row[k]
		result["matched"].append(row)
	return result


def markdown(results, file_label):
	"""results: [(feed name, delivery, compare() result)]. -> lines of markdown."""
	out = [f"### Compared with {file_label}", "",
		"| Feed | Networks | Lines | Same key in the file | new | different | same | auto in the file | only in the file | networks not in the file (lines) | lines on a frequency no network of the country has |",
		"|---|---|---|---|---|---|---|---|---|---|---|"]
	for name, _, r in results:
		out.append(f"| {name} | {r['networks']} | {r['lines']} | {r['matched_networks']} | {r['new']} | {r['different']} | "
			f"{r['same']} | {r['auto']} | {r['only_in_file']} | {r['unmatched_networks']} ({r['unmatched_lines']}) | {r['not_in_country']} |")
	out.append("")
	return out
