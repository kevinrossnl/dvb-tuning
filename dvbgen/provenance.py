"""Which source gave which value: one entry per line of a list.

While a run is made the entries of a kind of list are one file, <kind>-provenance.json in the flat output of
scripts/results/compare.sh. The layout step (dvbgen/layout.py) makes the published files of it, one per country or
position: provenance/<kind>/<code>.json (schemas/provenance.schema.json, FORMAT). Everything that makes, reads or checks
them is here, so the form of the files can change in one place:

	satellites(result)                 the entries of satellites.xml (combine.Result)
	networks(result, nets, ...)        the entries of cables.xml, terrestrial.xml or atsc.xml (networks.NetworkResult)
	write(path, entries)               write the file of one kind in the flat output
	add_kept(path, kept)               add the satellite lines the retention keeps to that file
	publish(out, folder)               make the published files of it
	read(path)                         the entries of a flat file or of a folder of published files, [] without a usable one
	of_results(results, folder)        the entries of a kind ("cables") in a results folder
	problems(results, delivery, ...)   whether they describe exactly the published list (dvbgen/published.py)

An entry, the same from every reader: "position" or "network" and "name", "transponder" (the label of the line), "line" (the
label and every value, line_text()), "sources", "fields" ({field: sources that gave the value of the list}), "disputed"
(the fields the sources disagree on) and "votes" ({disputed field: [{"value", "weight", "sources"}], the winner first},
the weights as the vote used them: the sources of one origin or one joint source have one weight together). "changed"
({source: {"date"[, "or_earlier"]}}, with_days()) is of the whole network, the same in each of its entries.
"""
import dataclasses
import json
import os
import re
import shutil
from collections import Counter, defaultdict
from functools import lru_cache

from . import deliveries
from .model import CABLE, SATELLITE, TERRESTRIAL

FORMAT = 1
_GROUP = {False: ("satellites", "position"), True: ("networks", "key")}  # as in <kind>-changes-full.json
# The label a line starts with (Transponder.label() of every kind); what follows it are the other values.
_LABELS = {SATELLITE: re.compile(r"\d+ [HVLR](?: MIS -?\d+)?(?: PLP -?\d+)?"), CABLE: re.compile(r"\d+ MHz \d+ kS/s")}
_CHANNEL = re.compile(r"[\d.]+ MHz(?: PLP \d+)?")
_WEIGHT_DIGITS = 4


# --- the lines and values as text ---

def value(delivery, name, given):
	"""A value of a vote: a number in the unit of the list (frequency, symbol rate, stream IDs), the name of an enum value
	("3/4", "QAM256", "auto"), None when the sources give none."""
	if given is None or name in ("frequency", "centre_frequency", "frequency_hz", "symbol_rate"):
		return given
	if delivery == SATELLITE:
		from . import changes
		names = {"fec_inner": changes.FEC_NAMES, "system": changes.SYSTEM_NAMES, "modulation": changes.MODULATION_NAMES}
		return names[name].get(given, str(given)) if name in names else given
	from .networks import VALUE_NAMES, value_name
	return value_name(delivery, name, given) if name in VALUE_NAMES[delivery] else given


def line_text(delivery, tp):
	"""A line of a list with its values: "12399 H 30000 DVB-S2 8PSK 3/4", "474 MHz 6900 kS/s QAM64". It starts with the label
	of the line; a value that is enigma2's default is left out, except the main ones. Two lines of one network with the same
	text only differ below the MHz or the kS/s."""
	if delivery == SATELLITE:
		main = [str(tp.symbol_rate // 1000)] + [value(delivery, f, getattr(tp, f)) for f in ("system", "modulation", "fec_inner")]
		extra = [f"{text} {getattr(tp, f)}" for f, text in (("pls_mode", "PLS mode"), ("pls_code", "PLS code"), ("t2mi_pid", "T2MI PID"))
			if getattr(tp, f) is not None]
		return " ".join([tp.label()] + main + extra)
	from .networks import field_name
	default = {f.name: f.default for f in dataclasses.fields(type(tp))}
	shown = {CABLE: ("modulation",), TERRESTRIAL: ("bandwidth", "system", "constellation")}.get(delivery, ("system", "modulation"))
	rest = [k for k in vars(tp) if k not in shown and k not in ("frequency", "centre_frequency", "frequency_hz", "symbol_rate", "plp_id")
		and getattr(tp, k) != default[k]]
	return " ".join([tp.label()] + [str(value(delivery, k, getattr(tp, k))) for k in shown if k == "modulation" or getattr(tp, k) != default[k]]
		+ [f"{field_name(k)} {value(delivery, k, getattr(tp, k))}" for k in rest])


def label_of(delivery, line):
	"""The label a line_text() starts with."""
	found = _LABELS.get(delivery, _CHANNEL).match(line)
	return found.group(0) if found else line


# --- the entries ---

def _votes(delivery, conflicts, names):
	"""The disputed fields of a line for the entry: every value with the weight and the sources the vote gave it, the winner
	first (combine.Cluster.conflicts). names: how the sources are named."""
	return {k: [{"value": value(delivery, k, v.value), "weight": round(v.weight, _WEIGHT_DIGITS), "sources": names(v.sources)} for v in votes]
		for k, votes in sorted(conflicts.items())}


def satellites(result):
	"""Per transponder in the output: which sources gave which field."""
	out = []
	for c in result.clusters:
		if not c.included:
			continue
		out.append({
			"position": c.position,
			"transponder": c.transponder.label(),
			"line": line_text(SATELLITE, c.transponder),
			"frequency": c.transponder.frequency,  # the label has whole MHz: two transponders can have the same
			"symbol_rate": c.transponder.symbol_rate,
			"sources": c.sources,
			"fields": {k: v for k, v in c.provenance.items() if v},
			"disputed": sorted(c.conflicts),
			"votes": _votes(SATELLITE, c.conflicts, lambda names: sorted(set(names))),
			**({"tie_break": dict(sorted(c.tie_breaks.items()))} if c.tie_breaks else {}),
		})
	return out


def who(sources, config):
	"""Source names for the provenance file: receiver scans only as a number, "receiver scans (n)" (a cable or
	terrestrial scan tells where a receiver is, so no account or receiver is named, as in the report)."""
	receivers = {s for s in sources if config is not None and config.groups.get(s)}
	plain = sorted(s for s in set(sources) if s not in receivers)
	return plain + ([f"receiver scans ({len(receivers)})"] if receivers else [])


def _of_line(delivery, tp):
	"""What an entry says about its line. The label of a cable line rounds the frequency and the symbol rate, so they are there too."""
	exact = {"frequency": tp.frequency, "symbol_rate": tp.symbol_rate} if delivery in (SATELLITE, CABLE) else {}
	return {"transponder": tp.label(), "line": line_text(delivery, tp), **exact}


def networks(result, nets, kept=(), regrouped=None, proven=None):
	"""Per transponder of the output (nets, after the retention), exactly one entry per line under the name of its network
	in the output: which sources gave which field; a line kept by the retention has no sources and "kept_days"
	(the days it has been missing). Receiver scans are counted, never named. regrouped (dvbgen/regions.py): a line of a
	country or area list names the sites it comes from ("from", and "sites" with their names and own sources); a region it
	folded into a list has no lines of this run any more, only the ones the retention keeps under its old name. proven
	(dvbgen/list_systems.py): a line that lost its system has one entry with the sources of all lines it stands for, without
	the values that are open now."""
	name = {n.key: n.name for n in nets}
	present = {(n.key, t.label()) for n in nets for t in n.transponders}
	if regrouped is not None:
		left = {n.key for n in regrouped.networks}
		present = {(key, label) for key, label in present if key in left}
	from .list_systems import stays

	def named(sources):
		return who(sources, result.config)
	out, open_now = [], defaultdict(list)
	for c in result.clusters:
		joined = next((j for j in proven.lines.get(c.position, ()) if c.transponder in j.before), None) if proven and c.included else None
		if joined:
			if (c.position, joined.line.label()) in present:
				open_now[(c.position, id(joined))].append((joined, c))
			if not stays(c.transponder):
				continue
		if not c.included or (c.position, c.transponder.label()) not in present:
			continue
		out.append({"network": c.position, "name": name.get(c.position, ""), **_of_line(result.delivery, c.transponder),
			"sources": who(c.sources, result.config), "fields": {k: who(v, result.config) for k, v in c.provenance.items() if v},
			"disputed": sorted(c.conflicts), "votes": _votes(result.delivery, c.conflicts, named)})
	for (key, _), found in open_now.items():
		line, open_values = found[0][0].line, found[0][0].open_values
		fields = defaultdict(set)
		for _, c in found:
			for k, v in c.provenance.items():
				if v and k not in open_values:
					fields[k] |= set(v)
		# a line that stands for several: the votes of one whose winner is the value of the line
		conflicts = {k: votes for _, c in reversed(found) for k, votes in c.conflicts.items()
			if k not in open_values and votes[0].value == getattr(line, k)}
		out.append({"network": key, "name": name.get(key, ""), **_of_line(result.delivery, line),
			"sources": who(set().union(*(c.sources for _, c in found)), result.config),
			"fields": {k: who(v, result.config) for k, v in fields.items()},
			"disputed": sorted(conflicts), "votes": _votes(result.delivery, conflicts, named)})
	if regrouped is not None:
		out += _list_entries(result, nets, regrouped, kept, proven)
	for k in kept:
		out.append({"network": k.get("network"), "name": name.get(k.get("network"), ""), "transponder": k.get("transponder", ""),
			"sources": [], "fields": {}, "disputed": [], "kept_days": k.get("days")})
	return out


def _list_entries(result, nets, rg, kept=(), proven=None):
	"""The entries for the lines of a generated list (country or area list): the sources
	of all its sites together, "from" (the sites it comes from) and "sites" (per site its key, its name, its own
	sources and, where they disagree on a value of the line of that site, their votes). A folded site has no entries of its own: it is not in the output, its lines are in "sites" of the
	lists it went to, and in sources/terrestrial/<feed>.xml. A line the retention keeps in a list (kept: networks.retain(),
	for example one a complete list made unconfirmed) gets its entry with kept_days from networks(),
	not one here. proven (dvbgen/list_systems.py): a line that lost its system stands for all lines of before, and no source is
	named for the values that are open now."""
	out = []
	held = {(k.get("network"), k.get("transponder")) for k in kept}
	clusters = [c for c in result.clusters if c.included]
	names = {n.key: n.name for n in result.networks}
	by_site = defaultdict(list)
	for c in clusters:
		by_site[c.position].append(c)
	for n in nets:
		if n.key not in rg.generated:
			continue
		for t in n.transponders:
			if (n.key, t.label()) in held:
				continue
			joined = proven.joined(n.key, t) if proven else None
			plps = {x.plp_id for x in joined.before} if joined else {t.plp_id}
			found = [c for k in rg.members[n.key] for c in by_site[k]
				if c.transponder.centre_frequency == t.centre_frequency and c.transponder.plp_id in plps]
			fields_ = defaultdict(set)
			for c in found:
				for k, v in c.provenance.items():
					if not joined or k not in joined.open_values:
						fields_[k] |= set(v)
			sites, votes = defaultdict(set), defaultdict(dict)
			for c in found:
				sites[c.position] |= set(c.sources)
				for k, v in _votes(result.delivery, c.conflicts, lambda names: who(names, result.config)).items():
					votes[c.position].setdefault(k, v)
			out.append({"network": n.key, "name": n.name, **_of_line(result.delivery, t),
				"sources": who(set().union(*[set(c.sources) for c in found]), result.config) if found else [],
				"fields": {k: who(v, result.config) for k, v in fields_.items() if v}, "disputed": [],
				"from": sorted(sites),
				"sites": [{"network": k, "name": rg.folded.get(k) or names.get(k, ""), "sources": who(sites[k], result.config),
					**({"votes": votes[k]} if k in votes else {})} for k in sorted(sites)]})
	return out


def with_days(entries, days_of):
	"""The entries with "changed", {source: {"date"[, "or_earlier"]}}: when the content of the list last changed at
	each source that says so. days_of: function(network key or satellite position) -> {source: list_ages.Day}."""
	for e in entries:
		found = days_of(e["network"] if "network" in e else e["position"])
		if found:
			e["changed"] = {source: day.as_json() for source, day in sorted(found.items())}
	return entries


# --- the flat file of a run ---

def write(path, entries):
	"""Write the entries of one kind of list in the flat output."""
	with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		json.dump(entries, f, ensure_ascii=False)


def add_kept(path, kept):
	"""Add the satellite lines the retention keeps (dvbgen/retention.py: position, transponder, days) to the file at path:
	an entry without sources, with "kept_days"."""
	write(path, read(path) + [{"position": k["position"], "transponder": k["transponder"], "sources": [], "fields": {},
		"disputed": [], "kept_days": k["days"]} for k in kept])


def file_name(folder):
	"""The name of the file of a kind of list (folder: "satellites", "cables", ...) in the flat output."""
	return f"{folder}-provenance.json"


# --- the published files ---

@lru_cache(maxsize=None)
def _field_names(delivery):
	"""The fields the sources vote on, in the order of the entries."""
	from .combine import FIELDS, rules_for
	return ("frequency",) + tuple(FIELDS) if delivery == SATELLITE else tuple(rules_for(delivery).FIELDS)


def _agreed(entry, field):
	"""The sources of a field when nothing else is said: those of the winning value, else all of the line."""
	votes = (entry.get("votes") or {}).get(field)
	return votes[0]["sources"] if votes else entry.get("sources") or []


def _pack(entry, delivery, n):
	"""An entry as the published file has it: without what follows from the rest of it."""
	fields, disputed = entry.get("fields") or {}, entry.get("disputed") or []
	votes = entry.get("votes") or {}
	out = {"line": entry["line"], **({"n": n} if n > 1 else {}),
		**{k: entry[k] for k in ("frequency", "symbol_rate") if entry.get(k) is not None}, "sources": entry.get("sources") or []}
	names = list(_field_names(delivery)) + [f for f in fields if f not in _field_names(delivery)]
	other = {f: fields.get(f, []) for f in names if fields.get(f, []) != _agreed(entry, f)} if out["sources"] else {}
	if other:
		out["fields"] = other
	if disputed:
		out["disputed"] = {f: votes.get(f, []) for f in disputed}
	if entry.get("tie_break"):
		out["tie_break"] = entry["tie_break"]
	if entry.get("sites") is not None:
		together = defaultdict(list)  # most sites of a line have the same sources: named once
		for s in entry["sites"]:
			together[tuple(s["sources"])].append(s["network"])
		out["sites"] = [{"sources": list(sources), "keys": keys} for sources, keys in together.items()]
		votes = {s["network"]: s["votes"] for s in entry["sites"] if s.get("votes")}
		if votes:
			out["sites_disputed"] = votes
	if entry.get("kept_days") is not None:
		out["kept_days"] = entry["kept_days"]
	return out


def _unpack(line, delivery, where, site_names):
	"""The entry of a line of a published file: the opposite of _pack(). site_names: those of the file."""
	votes, sources = line.get("disputed") or {}, line.get("sources") or []
	entry = {**where, "transponder": label_of(delivery, str(line.get("line"))), "line": line.get("line"),
		**{k: line[k] for k in ("frequency", "symbol_rate") if k in line}, "sources": sources,
		"disputed": sorted(votes), "votes": {k: v for k, v in votes.items() if v}}
	other = line.get("fields") or {}
	names = [*_field_names(delivery), *(f for f in other if f not in _field_names(delivery))] if sources else []
	entry["fields"] = {f: who_gave for f in names for who_gave in [other.get(f, _agreed(entry, f))] if who_gave}
	if "sites" in line:
		of_site = line.get("sites_disputed") or {}
		entry["sites"] = sorted(({"network": k, "name": site_names.get(k, ""), "sources": s["sources"], **({"votes": of_site[k]} if k in of_site else {})}
			for s in line["sites"] for k in s["keys"]), key=lambda s: s["network"])
		entry["from"] = [s["network"] for s in entry["sites"]]
	entry.update({k: line[k] for k in ("tie_break", "kept_days") if k in line})
	return entry


def _code(entry, delivery):
	"""The code of the published file of an entry; a ValueError for a key that is none."""
	from . import report_pages
	if delivery == SATELLITE:
		code = report_pages.satellite_code(entry["position"], int(entry["transponder"].split(" ", 1)[0]) * 1000)
	else:
		code = report_pages.code_of(entry["network"])
	if not (report_pages.POSITION if delivery == SATELLITE else report_pages.COUNTRY).fullmatch(code):
		raise ValueError(f"provenance: {code!r} is no country or position")
	return code


def _complete(entries, delivery, found):
	"""The entries with what the retention does not say of the lines it keeps (their values), looked up in the list: the lines with that label
	that no other entry has. In the order of the list; the lines of one label stay in the order of the entries.
	-> ([entry], {position: satellite name})."""
	group = "network" if delivery != SATELLITE else "position"
	key_of = {}
	for e in entries:
		key_of.setdefault(e.get("name"), e.get("network"))
	taken = Counter((e.get(group), e["line"]) for e in entries if e.get("line"))
	place, free, names = {}, defaultdict(list), {}
	for one in found:
		key = one.position if delivery == SATELLITE else key_of.get(one.name, one.key)
		names[key] = one.name
		for tp in one.transponders:
			about = _of_line(delivery, tp)
			place.setdefault((key, about["transponder"]), len(place))
			if taken[(key, about["line"])]:
				taken[(key, about["line"])] -= 1
			else:
				free[(key, about["transponder"])].append(about)
	out = []
	for e in entries:
		if not e.get("line"):
			lines = free[(e.get(group), e["transponder"])]
			e = {**e, **(lines.pop(0) if lines else {"line": e["transponder"]})}
		out.append(e)
	return sorted(out, key=lambda e: place.get((e.get(group), e["transponder"]), len(place))), names


def _dump(head, group, lists):
	"""The text of a published file: a line of text per line of the list, so a difference between two versions can be read."""
	text = json.dumps(head, ensure_ascii=False, indent=1)[:-2] + f',\n "{group}": ['
	for i, (about, lines) in enumerate(lists):
		text += ("," if i else "") + "\n  " + json.dumps(about, ensure_ascii=False)[:-1] + ', "lines": [\n   '
		text += ",\n   ".join(json.dumps(e, ensure_ascii=False) for e in lines) + "\n  ]}"
	return text + "\n ]\n}\n"


def store(target, delivery, entries, head=None, names=None):
	"""Write the published files of entries in the folder target, in place of the ones there. head: {"generated",
	"commit"} of the run; names: {position: name}. -> the number of files."""
	head = head or {}
	group, key = _GROUP[delivery != SATELLITE]
	files, sites, count = defaultdict(dict), defaultdict(dict), Counter()
	for e in entries:
		where = e["position"] if delivery == SATELLITE else e["network"]
		line = e.get("line") or e["transponder"]
		count[(where, line)] += 1
		name = (names or {}).get(where, "") if delivery == SATELLITE else e.get("name", "")
		code = _code(e, delivery)
		about, lines = files[code].setdefault(where, ({key: where, "name": name}, []))
		if e.get("changed"):
			about["changed"] = e["changed"]
		sites[code].update((s["network"], s["name"]) for s in e.get("sites") or [])
		lines.append(_pack({**e, "line": line}, delivery, count[(where, line)]))
	if os.path.isdir(target):
		shutil.rmtree(target)
	os.makedirs(target)  # NOSONAR - path from the caller (command line or workflow), not from external data
	for code, lists in files.items():
		with open(os.path.join(target, f"{code}.json"), "w", encoding="utf-8") as f:  # NOSONAR - a checked code
			f.write(_dump({"format": FORMAT, "generated": head.get("generated"), "commit": head.get("commit"),
				"delivery": delivery, "code": code, **({"site_names": dict(sorted(sites[code].items()))} if sites[code] else {})},
				group, lists.values()))
	return len(files)


def publish(out, folder):
	"""Make the published files of a kind of list of the flat file, in a results folder with the lists in their place
	(dvbgen/layout.py apply()); the flat file goes. -> the number of files."""
	from . import layout, run_info
	from .outputs import output_for
	delivery = deliveries.by_folder(folder)
	flat, listed = os.path.join(out, file_name(folder)), layout.find(out, delivery.filename)
	found = output_for(delivery.key).read(listed) if os.path.exists(listed) else []
	entries, names = _complete(read(flat), delivery.key, found)
	number = store(path_of(out, folder), delivery.key, entries, run_info.read(out), names)
	os.remove(flat)  # NOSONAR - folder from the caller, one of the fixed names of the lists
	return number


def _load(path):
	"""A file as JSON; None without a path, without the file or when it is none."""
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			return json.load(f)
	except (OSError, ValueError, TypeError):
		return None


def _published(folder):
	"""[(code, content)] of a folder of published files, by the names of the files."""
	return [(n[:-5], _load(os.path.join(folder, n))) for n in sorted(os.listdir(folder)) if n.endswith(".json")]


def _entries(data):
	"""The entries of the content of a published file; a ValueError when it has another form."""
	try:
		if data["format"] != FORMAT:
			raise ValueError("another format")
		delivery = deliveries.get(data["delivery"]).key
		group, key = _GROUP[delivery != SATELLITE]
		return [_unpack(line, delivery, {**({"position": one[key]} if delivery == SATELLITE else {"network": one[key], "name": one["name"]}),
				**({"changed": one["changed"]} if one.get("changed") else {})}, data.get("site_names") or {})
			for one in data[group] for line in one["lines"]]
	except (KeyError, TypeError, AttributeError, IndexError) as e:
		raise ValueError(f"not in the form of a provenance file ({type(e).__name__}: {e})") from None


def read(path):
	"""The entries of the flat file of a kind, or of the folder with its published files; [] without a usable one."""
	if not path or not os.path.isdir(path):
		data = _load(path)
		return [e for e in data if isinstance(e, dict)] if isinstance(data, list) else []
	out = []
	for _, data in _published(path):
		try:
			out += _entries(data)
		except ValueError:
			continue
	return out


def path_of(results, folder):
	"""The folder with the files of a kind of list in a copy of the results branch."""
	from . import layout
	return os.path.join(results, layout.PROVENANCE, folder)


def of_results(results, folder):
	"""The entries of a kind of list in a copy of the results branch; [] without usable files."""
	return read(path_of(results, folder))


def problems(results, delivery, lines, names=None):
	"""What is wrong with the files of a published list (delivery: deliveries.Delivery): one entry per line of the list, with its
	values and under the name the list gives the network, every entry once and in the file of its country or position, and an
	entry without sources says why. lines: Counter of (position or name, line_text()) of the list; names: the names of its
	networks (None: satellites). -> [text]."""
	path, listed = path_of(results, delivery.folder), delivery.filename
	what = f"provenance/{delivery.folder}"
	if not os.path.isdir(path):
		return [f"{what}: missing next to {listed}"] if lines else []
	found, entries = [], []
	for code, data in _published(path):
		try:
			mine = _entries(data)
		except ValueError as e:
			found.append(f"{what}/{code}.json: {e}")
			continue
		if (data.get("delivery"), data.get("code")) != (delivery.key, code) or {_code(e, delivery.key) for e in mine} != {code}:
			found.append(f"{what}/{code}.json: has lines or a head of another file")
		entries += mine
	got = Counter((e.get("position" if names is None else "name"), e.get("line")) for e in entries)
	total = sum(lines.values())
	if len(entries) != total:
		found.append(f"{what}: {len(entries)} entries for {total} lines of {listed}")
	if names is not None:
		mine = {e.get("name") for e in entries}
		extra, absent = sorted(n for n in mine - names if n), sorted(names - mine)
		if extra:
			found.append(f"{what}: {len(extra)} names that {listed} does not have, for example " + ", ".join(extra[:3]))
		if absent:
			found.append(f"{what}: {len(absent)} names of {listed} without an entry, for example " + ", ".join(absent[:3]))
	differ = sum(((got - lines) + (lines - got)).values())
	if differ and len(entries) == total:
		found.append(f"{what}: {differ} entries do not match a line of {listed}")
	# 0 days: a line that stays because its source is missing (retention.keep hold)
	silent = sum(1 for e in entries if not e.get("sources") and e.get("kept_days") is None)
	if silent:
		found.append(f"{what}: {silent} entries without sources that do not say why (kept_days)")
	return found
