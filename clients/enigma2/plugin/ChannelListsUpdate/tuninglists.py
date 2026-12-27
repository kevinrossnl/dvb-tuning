"""The JSON lists (json-draft/, docs/data/tuning-list.md) as parts of the enigma2 lists. A TEST: the format is a draft. Only
used when json_draft is set in the settings file (docs/plugin/json-test.md). Standard library only, no enigma2.

part() gives a part of a list as formats/enigma2/<kind>/<code>.xml has it, so everything after the download (the checks, the
comparison with the list on the box, the installation) is the same. What the JSON has not is what the standard of a system does
not have, such as a code rate for DVB-C, and the flags of a few cable providers.
"""
import hashlib
import json
import re
from xml.sax.saxutils import quoteattr

FORMAT, VERSION = "dvb-tuning-list", 0
MAX_BYTES = 4 * 1024 * 1024
PATH = re.compile(r"(?:satellites|cables|terrestrial)/[a-z0-9][a-z0-9.]*\.json")
ROOTS = {"satellites": ("satellites", "sat", 1), "cables": ("cables", "cable", 9), "terrestrial": ("locations", "terrestrial", 5)}

_S_FEC = {"1/2": 1, "2/3": 2, "3/4": 3, "5/6": 4, "7/8": 5, "8/9": 6, "3/5": 7, "4/5": 8, "9/10": 9, "6/7": 10}
_T_FEC = {"1/2": 0, "2/3": 1, "3/4": 2, "5/6": 3, "7/8": 4, "6/7": 6, "8/9": 7, "3/5": 8, "4/5": 9}
_QAM = {"16qam": 1, "32qam": 2, "64qam": 3, "128qam": 4, "256qam": 5}
# field -> (attribute of enigma2, {word: code}, the code when the field is not there: None = no attribute). A system or a value
# that is not here leaves the transponder out (rule 5 of the format).
WORDS = {
	"satellites": {"polarization": ("polarization", {"H": 0, "V": 1, "L": 2, "R": 3}, None), "fec": ("fec_inner", _S_FEC, 0),
		"system": ("system", {"dvb-s": 0, "dvb-s2": 1, "dvb-s2x": 1}, None),
		"modulation": ("modulation", {"qpsk": 1, "8psk": 2, "16qam": 3, "16apsk": 4, "32apsk": 5}, 0),
		"roll_off": ("rolloff", {"0.35": 0, "0.25": 1, "0.20": 2}, None), "pilot": ("pilot", {"off": 0, "on": 1}, None)},
	"cables": {"fec": ("fec_inner", _S_FEC, 0), "modulation": ("modulation", _QAM, 0), "annex": ("system", {"a": 0, "c": 1}, None),
		"system": (None, {"dvb-c": 0}, None)},
	"terrestrial": {"bandwidth": ("bandwidth", {8000000: 0, 7000000: 1, 6000000: 2, 5000000: 4, 1712000: 5, 10000000: 6}, 3),
		"modulation": ("constellation", {"qpsk": 0, "16qam": 1, "64qam": 2, "256qam": 4}, 3), "fec": ("code_rate_hp", _T_FEC, None),
		"fec_lp": ("code_rate_lp", _T_FEC, None),
		"guard": ("guard_interval", {"1/32": 0, "1/16": 1, "1/8": 2, "1/4": 3, "1/128": 5, "19/128": 6, "19/256": 7}, None),
		"fft": ("transmission_mode", {"2k": 0, "8k": 1, "4k": 3, "1k": 4, "16k": 5, "32k": 6}, None),
		"hierarchy": ("hierarchy_information", {"none": 0, "1": 1, "2": 2, "4": 3}, None), "system": ("system", {"dvb-t": 0, "dvb-t2": 1}, None)}}


class BadJson(ValueError):
	"""The JSON can not be used; the text says why."""


def _object(data, path):
	try:
		found = json.loads(data.decode("utf-8"))
	except (ValueError, RecursionError) as e:
		raise BadJson("%s: no JSON (%s)" % (path, e))
	if not isinstance(found, dict) or found.get("format") != FORMAT or found.get("version") != VERSION:
		raise BadJson("%s: not %s version %d" % (path, FORMAT, VERSION))
	if not isinstance(found.get("lists"), list) or not all(isinstance(x, dict) for x in found["lists"]):
		raise BadJson("%s: no lists" % path)
	return found


def _whole(value, low, high):
	if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
		raise BadJson("not a number from %d to %d: %.40r" % (low, high, value))
	return value


def transponder(kind, t):
	"""The attributes of a <transponder>, or None for one that enigma2 does not know (another system or value)."""
	if kind == "terrestrial":
		out = [("centre_frequency", _whole(t.get("frequency"), 1, 10 ** 10))]
	else:
		out = [("frequency", _whole(t.get("frequency"), 1000, 10 ** 11) // 1000), ("symbol_rate", _whole(t.get("symbol_rate"), 1, 10 ** 9))]
	for field, (attribute, words, missing) in WORDS[kind].items():
		if field in t:
			if isinstance(t[field], (dict, list)) or t[field] not in words:
				return None
			code = words[t[field]]
		else:
			code = missing
		if code is not None and attribute:
			out.append((attribute, code))
	if kind == "terrestrial" and "plp" in t:
		out.append(("plp_id", _whole(t["plp"], 0, 255)))
	if kind == "satellites":
		if "stream" in t:
			out.append(("is_id", _whole(t["stream"], 0, 255)))
		if "pls" in t:
			out += [("pls_mode", 1), ("pls_code", _whole(t["pls"], 0, 262142))]
		if "t2mi" in t:
			out.append(("t2mi_plp_id", _whole(t["t2mi"].get("plp"), 0, 255)))
			if "pid" in t["t2mi"]:
				out.append(("t2mi_pid", _whole(t["t2mi"]["pid"], 0, 8191)))
	return out


def xml(kind, lists, alpha3=""):
	"""The lists as an enigma2 list in the layout of the parts (bytes)."""
	root, element, flags = ROOTS[kind]
	out = ['<?xml version="1.0" encoding="UTF-8"?>\n', "<%s>\n" % root]
	for one in lists:
		name = one.get("enigma2_name") or one.get("name")
		if not isinstance(name, str) or not name or not isinstance(one.get("transponders"), list):
			raise BadJson("a list without a name or transponders")
		attributes = [("name", name), ("flags", flags)]
		if kind == "satellites":
			attributes.append(("position", _whole(one.get("enigma2_position"), -1810, 1810)))
		else:
			attributes += [("countrycode", alpha3)] if alpha3 else []
			attributes += [("id", one["id"])] + ([("channelplan", one["channel_plan"])] if "channel_plan" in one else [])
			attributes += [("oldnames", "|".join(one["old_names"]))] if one.get("old_names") else []
		out.append("\t<%s %s>\n" % (element, " ".join("%s=%s" % (k, quoteattr(str(v), {'"': "&quot;"})) for k, v in attributes)))
		for t in one["transponders"]:
			found = transponder(kind, t)
			if found:
				out.append("\t\t<transponder %s />\n" % " ".join('%s="%s"' % kv for kv in found))
		out.append("\t</%s>\n" % element)
	out.append("</%s>\n" % root)
	return "".join(out).encode("utf-8")


class Source:
	"""json-draft/ in a folder of the box or behind an https address. read: function(address) -> bytes."""

	def __init__(self, base, read):
		self.base, self.read = base.rstrip("/"), read
		self.index = _object(self.read(self.base + "/index.json"), "index.json")
		files = self.index.get("files")
		if not isinstance(files, list) or not all(isinstance(f, dict) for f in files):
			raise BadJson("index.json: no files")
		self.files = {f.get("path"): f for f in files}
		self.kept = {}

	def lists(self, path):
		"""The lists of a file, checked against the checksum in the index."""
		if not isinstance(path, str) or not PATH.fullmatch(path) or path not in self.files:
			raise BadJson("not in the index: %.60r" % (path,))
		if path not in self.kept:
			data = self.read(self.base + "/" + path)
			if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != self.files[path].get("sha256"):
				raise BadJson("%s does not match the index" % path)
			self.kept[path] = _object(data, path)["lists"]
		return self.kept[path]

	def part(self, kind, part):
		"""part: an entry of formats/enigma2/index.json for a country or a position -> its xml (bytes), the same number of lists
		and transponders. BadJson when the JSON has not all of it."""
		if kind == "satellites":
			paths = [e.get("path") for e in self.index["lists"] if e.get("enigma2_position") == part["position"]]
			if len(paths) != 1:
				raise BadJson("position %s is not once in the index" % part["position"])
			lists = [one for one in self.lists(paths[0]) if one.get("enigma2_position") == part["position"]]
		else:
			lists = self.lists("%s/%s.json" % (kind, part["code"]))
		data = xml(kind, lists, part.get("alpha3") or "")
		if (len(lists), data.count(b"\t\t<transponder ")) != (part["networks"], part["transponders"]):
			raise BadJson("%s %s: not as many lists and transponders as the xml has" % (kind, part["code"]))
		return data
