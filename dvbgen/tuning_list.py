"""The lists as JSON for receivers and other programs, "dvb-tuning-list" (docs/data/tuning-list.md, schema:
schemas/tuning-list.schema.json). A DRAFT in development: version 0, status "draft", folder json-draft/; anything can still change.

	json-draft/index.json                    every list (ID, name, country) and every file with its checksum
	json-draft/<kind>/<country>.json         terrestrial, cables and atsc; xx: the lists without a country
	json-draft/satellites/<position>.json    one orbital position, a list per band
	json-draft/channel-plans.json            the television channel plans

The website has them, with the sources of every line next to it (dvbgen/tuning_site.py).

Values are words and whole numbers (Hz, symbols per second). A value that is not known is left out, and so is a value that the
standard of its system does not have (check()): the line stays, because its frequency can still be right.
"""
import hashlib
import json
import os
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict

from . import dataset
from .checks import degrees
from .countries import NO_COUNTRY, alpha2
from .gate import real_tenths
from .model import band
from .official import channelplan

FORMAT, VERSION, STATUS, ROOT = "dvb-tuning-list", 0, "draft", "json-draft"


class NoIds(ValueError):
	"""A list without the IDs that networkxml.annotate() puts in it."""


KINDS = ("satellites", "cables", "terrestrial", "atsc")
# Disputed areas follow ISO 3166 (docs/data/tuning-list.md, "Countries"). The country is that of the xml list.
ALSO_FOR = {"il:palestine": ["ps"]}

_SYSTEM_NOTE = re.compile(r" \((?:Europe|Australia|New Zealand) DVB-T(?:/T2|2)?\)$")  # what enigma2 needs in a name (channelplan.shown())
_S_FEC = {1: "1/2", 2: "2/3", 3: "3/4", 4: "5/6", 5: "7/8", 6: "8/9", 7: "3/5", 8: "4/5", 9: "9/10", 10: "6/7"}
_T_FEC = {0: "1/2", 1: "2/3", 2: "3/4", 3: "5/6", 4: "7/8", 6: "6/7", 7: "8/9", 8: "3/5", 9: "4/5"}
_QAM = {1: "16qam", 2: "32qam", 3: "64qam", 4: "128qam", 5: "256qam"}
# Of an enigma2 list: attribute -> (field, {code: word}). A code that is not here ("auto") is left out.
WORDS = {
	"satellites": {"system": ("system", {0: "dvb-s", 1: "dvb-s2"}), "polarization": ("polarization", dict(enumerate("HVLR"))),
		"modulation": ("modulation", {1: "qpsk", 2: "8psk", 3: "16qam", 4: "16apsk", 5: "32apsk"}), "fec_inner": ("fec", _S_FEC),
		"rolloff": ("roll_off", {0: "0.35", 1: "0.25", 2: "0.20"}), "pilot": ("pilot", {0: "off", 1: "on"})},
	"cables": {"system": ("annex", {1: "c"}), "modulation": ("modulation", _QAM), "fec_inner": ("fec", _S_FEC)},
	"terrestrial": {"system": ("system", {0: "dvb-t", 1: "dvb-t2"}),
		"bandwidth": ("bandwidth", {0: 8000000, 1: 7000000, 2: 6000000, 4: 5000000, 5: 1712000, 6: 10000000}),
		"constellation": ("modulation", {0: "qpsk", 1: "16qam", 2: "64qam", 4: "256qam"}),
		"code_rate_hp": ("fec", _T_FEC), "code_rate_lp": ("fec_lp", _T_FEC),
		"transmission_mode": ("fft", {0: "2k", 1: "8k", 3: "4k", 4: "1k", 5: "16k", 6: "32k"}),
		"guard_interval": ("guard", {0: "1/32", 1: "1/16", 2: "1/8", 3: "1/4", 5: "1/128", 6: "19/128", 7: "19/256"}),
		"hierarchy_information": ("hierarchy", {0: "none", 1: "1", 2: "2", 3: "4"})},
	"atsc": {"system": ("system", {0: "atsc", 1: "dvb-c-b"}), "modulation": ("modulation", {**_QAM, 6: "8vsb", 7: "16vsb"})}}

# EN 302 307-1 table 12, and what EN 302 307-2 (DVB-S2X) adds to the modulations enigma2 knows (table 17a, code rates of _S_FEC)
S2_FEC = {"qpsk": "1/2 2/3 3/4 5/6 8/9 3/5 4/5 9/10", "8psk": "3/5 2/3 3/4 5/6 8/9 9/10", "16apsk": "2/3 3/4 4/5 5/6 8/9 9/10",
	"32apsk": "3/4 4/5 5/6 8/9 9/10"}
S2X_FEC = {"16apsk": "3/5", "32apsk": "2/3"}
ALL_GUARDS = {"1/128", "1/32", "1/16", "19/256", "1/8", "19/128", "1/4"}
DVB_T_GUARDS = {"1/32", "1/16", "1/8", "1/4"}
T2_GUARDS = {"32k": ALL_GUARDS - {"1/4"}, "16k": ALL_GUARDS, "8k": ALL_GUARDS, "4k": DVB_T_GUARDS, "2k": DVB_T_GUARDS,
	"1k": DVB_T_GUARDS - {"1/32"}}  # TS 102 755 table 68


def check(kind, line):
	"""Leave the values out of a line that the standard of its system does not have. -> [(field, value, standard)]"""
	out = []

	def drop(field, standard):
		if field in line:
			out.append((field, line.pop(field), standard))

	def only(field, allowed, standard):
		if line.get(field, next(iter(allowed))) not in allowed:
			drop(field, standard)
	system = line.get("system")
	if system == "dvb-s":
		only("modulation", ("qpsk",), "EN 300 421 4.5")
		only("fec", ("1/2", "2/3", "3/4", "5/6", "7/8"), "EN 300 421 table 2")
		only("roll_off", ("0.35",), "EN 300 421 4.5")
		for field in ("stream", "pls", "pilot"):
			drop(field, "EN 300 421")
	elif system in ("dvb-s2", "dvb-s2x"):
		only("modulation", tuple(S2_FEC), "EN 302 307-1 table 12")
		modulation, fec = line.get("modulation"), line.get("fec")
		if modulation and fec and fec not in S2_FEC[modulation].split():
			if fec in S2X_FEC.get(modulation, "").split():
				line["system"] = "dvb-s2x"
			else:
				drop("fec", "EN 302 307-1 table 12")
	elif kind == "cables":
		drop("fec", "EN 300 429 7")
	elif system == "dvb-t":
		drop("plp", "EN 300 744")
		only("modulation", ("qpsk", "16qam", "64qam"), "EN 300 744 4.3.5")
		only("fec", ("1/2", "2/3", "3/4", "5/6", "7/8"), "EN 300 744 table 2")
		only("guard", DVB_T_GUARDS, "EN 300 744 table 5")
		only("fft", ("2k", "8k"), "EN 300 744 4.4")
		only("bandwidth", (8000000, 7000000, 6000000, 5000000), "EN 300 744 4.1")
	elif system == "dvb-t2":
		only("fec", ("1/2", "3/5", "2/3", "3/4", "4/5", "5/6"), "TS 102 755 table 7")
		if line.get("hierarchy") == "none":
			del line["hierarchy"]
		drop("hierarchy", "TS 102 755")
		drop("fec_lp", "TS 102 755")
		only("guard", T2_GUARDS.get(line.get("fft"), ALL_GUARDS), "TS 102 755 table 68")
		only("bandwidth", (8000000, 7000000, 6000000, 5000000, 1712000), "TS 102 755 table 66")
	elif kind == "terrestrial":  # DVB-T or DVB-T2, not known which
		only("bandwidth", (8000000, 7000000, 6000000, 5000000, 1712000), "TS 102 755 table 66")
	elif kind == "atsc":
		if system == "atsc":
			only("modulation", ("8vsb", "16vsb"), "ATSC A/53 part 2")
		else:  # cable: annex B is 64QAM and 256QAM, annex D has VSB
			only("modulation", ("64qam", "256qam", "8vsb", "16vsb"), "ITU-T J.83 table 1")
	if kind == "terrestrial" and line.get("hierarchy", "none") == "none" and system != "dvb-t2":
		line.pop("fec_lp", None)  # EN 300 744 4.6.2.7: one code rate without hierarchy; no fault, only of no use
	return out


def line_of(kind, a):
	"""The line of a transponder of an enigma2 list (its attributes), before check()."""
	n = {k: int(v) for k, v in a.items()}
	frequency = n.pop("centre_frequency", None) or n.pop("frequency") * (1000 if kind in ("satellites", "cables") else 1)
	out = {"frequency": frequency}
	if kind == "cables":
		out["system"] = "dvb-c"
	if kind == "atsc":
		out["system"] = "dvb-c-b" if n.get("modulation", 0) in _QAM else "atsc"
	for attribute, (field, words) in WORDS[kind].items():
		if n.get(attribute) in words:
			out[field] = words[n[attribute]]
	if "symbol_rate" in n:
		out["symbol_rate"] = n["symbol_rate"]
	if n.get("plp_id") is not None:
		out["plp"] = n["plp_id"]
	if n.get("is_id", -1) >= 0:
		out["stream"] = n["is_id"]
	if n.get("pls_code") and n.get("pls_mode", 1) == 1:
		out["pls"] = n["pls_code"]
	if n.get("t2mi_plp_id", -1) >= 0:
		out["t2mi"] = {"plp": n["t2mi_plp_id"], **({"pid": n["t2mi_pid"]} if "t2mi_pid" in n else {})}
	order = ("system", "frequency", "polarization", "symbol_rate", "bandwidth", "modulation", "fec", "fec_lp", "roll_off", "pilot", "fft",
		"guard", "hierarchy", "annex", "plp", "stream", "pls", "t2mi")
	return {k: out[k] for k in order if k in out}


def type_of(ident, kind):
	if kind == "satellites":
		return "satellite"
	if ident.endswith((":in-use", ":possible")):
		return ident.rsplit(":", 1)[1]
	if ident.startswith("xx:"):
		return "search"
	if kind == "cables":
		return "provider"
	return "area" if ":area:" in ident else "site"


def atsc_list(name):
	"""-> (country or NO_COUNTRY, ID, type) of a list of atsc.xml, which has no country and no ID: both follow from its name."""
	place, colon, rest = name.partition(": ")
	country = (alpha2(place) if colon else None) or NO_COUNTRY
	cc = country.lower()
	if country == NO_COUNTRY:
		return country, "xx:atsc:" + re.sub("[^a-z0-9]+", "", name.lower()), "search"
	if rest == "all channels, scan list":
		return country, f"{cc}:possible", "possible"
	part = re.sub(r"(, (stations|receivable channels)|, scan list.*)$", "", rest)
	key = "".join(c for c in unicodedata.normalize("NFKD", part.lower()) if c.isascii() and c.isalnum())
	return country, f"{cc}:atsc:{key}", "search" if ", scan list" in rest else "area"


def lists_of(kind, text):
	"""An enigma2 list with the IDs in it (networkxml.annotate()) -> ({file name: [list]}, [(list ID, frequency, field, value, standard)]).
	"_xml" of a list, its name or position in the enigma2 list, is not written."""
	files, dropped = defaultdict(list), []
	for net in ET.fromstring(text):
		if net.tag == channelplan.TAG:
			continue
		lines = [line_of(kind, t.attrib) for t in net]
		if not lines:
			continue
		name = net.get("name")
		if kind == "satellites":
			position = int(net.get("position"))
			khz = lines[0]["frequency"] // 1000
			group = degrees(real_tenths(position, khz)).lower()
			entry = {"id": f"sat:{group}:{band(khz).lower()}", "name": name, "type": "satellite", "enigma2_position": position, "_xml": position}
		else:
			if kind == "atsc":
				country, ident, what = atsc_list(name)
			else:
				country, ident = alpha2(net.get("countrycode")) or NO_COUNTRY, net.get("id")
				if not ident:
					raise NoIds(f"{kind}: {name} has no ID")
				what = type_of(ident, kind)
			group = country.lower()
			entry = {"id": ident, "name": _SYSTEM_NOTE.sub("", name), "type": what, "_xml": name}
			if entry["name"] != name:
				entry["enigma2_name"] = name
			if net.get("channelplan"):
				entry["channel_plan"] = net.get("channelplan")
			if ident in ALSO_FOR:
				entry["also_for"] = ALSO_FOR[ident]
			if net.get("oldnames"):
				entry["old_names"] = net.get("oldnames").split("|")
		for line in lines:
			dropped += [(entry["id"], line["frequency"], *d) for d in check(kind, line)]
		entry["transponders"] = lines
		files[group].append(entry)
	return files, dropped


def head(**more):
	return {"format": FORMAT, "version": VERSION, "status": STATUS, "licence": dataset.LICENCE, **more}


def _dumps(value):
	return json.dumps(value, ensure_ascii=False)


def place(kind, group):
	return {"position": group} if kind == "satellites" else {"country": group}


def lines_text(start, lists, field):
	"""A file with every line of a list on a line of its own, so a difference between two versions is readable. lists: [(the other
	fields, [line])]; field: the name of the lines."""
	out = [_dumps(start)[:-1] + ', "lists": [']
	for i, (fields, lines) in enumerate(lists):
		out.append(_dumps(fields)[:-1] + f', "{field}": [')
		out += [_dumps(t) + ("," if n + 1 < len(lines) else "") for n, t in enumerate(lines)]
		out.append("]}" + ("," if i + 1 < len(lists) else ""))
	return "\n".join(out) + "\n]}\n"


def file_text(kind, group, entries):
	return lines_text(head(kind=kind, **place(kind, group)), [({k: v for k, v in e.items() if k not in ("transponders", "_xml")}, e["transponders"])
		for e in entries], "transponders")


def plans():
	out = []
	for plan in sorted({*channelplan.PLANS.values()}, key=lambda p: p.id):
		out.append({"id": plan.id, "bands": [{"first": b.first, "last": b.last, "frequency": (b.base + b.first * b.width) * 1000, "step": b.width * 1000}
			for b in sorted(plan.bands, key=lambda b: b.low)], **({"channels": [{"number": n, "frequency": khz * 1000} for n, khz in plan.extra]}
			if plan.extra else {})})
	return out


def write(texts, out, generated="", changed=None):
	"""texts: {kind: enigma2 list}; changed: {kind: {name of a list there: the day it last changed at its sources}}. Write json-draft/ in the folder out. -> {"files", "lists", "dropped", "entries": {kind: {file: [list]}}}"""
	index, dropped, entries = head(generated=generated, files=[], lists=[]), [], {}
	ids = set()

	def put(path, text):
		raw = dataset.write_file(os.path.join(out, ROOT, *path.split("/")), text)
		return {"path": path, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
	for kind in KINDS:
		if kind not in texts:
			continue
		files, left_out = lists_of(kind, texts[kind])
		entries[kind] = files
		dropped += [(kind, *d) for d in left_out]
		for group in sorted(files):
			path = f"{kind}/{group}.json"
			for entry in files[group]:
				day = (changed or {}).get(kind, {}).get(entry["_xml"])
				if day:
					entry["changed"] = day
			index["files"].append({"kind": kind, **place(kind, group),
				**put(path, file_text(kind, group, files[group]))})
			for entry in files[group]:
				if (kind, entry["id"]) in ids:
					raise ValueError(f"{kind}: two lists have the ID {entry['id']}")
				ids.add((kind, entry["id"]))
				index["lists"].append({"id": entry["id"], "name": entry["name"], "type": entry["type"], "path": path,
					**({"also_for": entry["also_for"]} if "also_for" in entry else {}),
					**({"enigma2_position": entry["enigma2_position"]} if "enigma2_position" in entry else {}),
					**({"changed": entry["changed"]} if "changed" in entry else {}), "transponders": len(entry["transponders"])})
	index["files"].append({"kind": "channel-plans", **put("channel-plans.json", json.dumps(head(kind="channel-plans", plans=plans()), indent=1) + "\n")})
	put("index.json", json.dumps(index, ensure_ascii=False, indent=1) + "\n")
	return {"files": len(index["files"]) + 1, "lists": len(index["lists"]), "dropped": dropped, "entries": entries}
