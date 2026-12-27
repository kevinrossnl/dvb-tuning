"""The lists per country and per position (docs/how-it-works/lists-per-country.md): every published list cut into parts that
a receiver downloads and puts together again, so a box gets only the countries and positions it uses.

	formats/enigma2/terrestrial/_common.xml, terrestrial/<cc>.xml   the regions without a country, one file per country
	formats/enigma2/cables/_common.xml, cables/<cc>.xml             the same for the cable providers
	formats/enigma2/cables/_common-short.xml                        only CableBruteforce Kurz (SHORT_NAMES): the
	                                                                default search list of a box that takes countries
	formats/enigma2/satellites/<position>.xml                       one file per orbital position (19.2e.xml, 30.0w.xml)
	formats/enigma2/index.json                                      every part with its checksum and counts (INDEX)

The country of a network is its countrycode (alpha-3, written by dvbgen/formats/networkxml.py from the network key
<CC>-<name>); a network without one (the "XX" networks of dvbgen/countries.py) is in the common part. Every part is a
complete file: the declaration and the comment of the full list, its root, the networks of the part. The common part
and the countries in the order of the index give back the full list byte for byte (merge()), so the checks of the
full list (scripts/checks/previous.py, 10 %) cover every part.

index.json has a fixed layout (one part per line, keys in a fixed order, format_index), so the shell client reads it
with grep and sed (tests/results/test_parts.py checks this contract).

A full cables.xml or terrestrial.xml above the size the receivers accept (LIMIT) is frozen (freeze): the last version
below it stays published for the receivers that only know the full list, the parts stay current, and the index says
so ("frozen": true); a new client then puts "all" together from the parts. The run no longer stops for that one list.
"""
import hashlib
import json
import os
import re
import shutil

from . import countries, deliveries
from .formats import satxml

ENIGMA2 = "formats/enigma2"
INDEX = "index.json"
PLAN = "channelplan"  # the blocks of dvbgen/official/channelplan.py xml(), only in terrestrial.xml
FORMAT = 1
MERGE = "common-then-parts-in-index-order"
COMMON = "_common"
COMMON_SHORT = "_common-short"
# kind -> (file, root element, element of a network or satellite)
KINDS = {d.folder: (d.filename, d.root, d.element) for d in deliveries.DELIVERIES if d.parts}
NETWORK_KINDS = tuple(d.folder for d in deliveries.NETWORKS if d.parts)
# The common part a box that takes countries gets by default: only the short
# brute-force list for cable; "extended search lists" on the box takes the whole common part.
SHORT_NAMES = {"cables": ("CableBruteforce Kurz",)}
LIMIT = 2 * 1024 * 1024  # the largest list a receiver accepts (dvbgen/published.py LIST_LIMITS)
PART_LIMIT = 2 * 1024 * 1024  # every part, and so every list of one country, stays below it as well
MERGED_LIMIT = 4 * 1024 * 1024  # the largest list a new client puts together itself ("all" from the parts)
COMMON_BUDGET = 300 * 1024  # the common part: a warning from 90 % of it (it is in every list of a box)
# The brake per country (scripts/checks/previous.py): more than this share and at least COUNTRY_MIN_LOST of the
# networks of one country gone in one run stops the publication, even when the whole list stays within its 10 %.
COUNTRY_MAX_LOST = 0.10
COUNTRY_MIN_LOST = 5
PART_KEYS = ("kind", "code", "group", "name", "alpha3", "position", "path", "sha256", "bytes", "networks", "transponders")
CODE = re.compile(r"^(_common|_common-short|[a-z]{2}|\d{1,3}\.\d[ew])$")


def sha256(data):
	return hashlib.sha256(data).hexdigest()


def position_code(pos):
	"""19.2e for 192, 30.0w for -300 (the form of the plugin's format_position, in small letters)."""
	pos = int(pos)
	if pos > 1800:
		pos -= 3600
	return "%.1f%s" % (abs(pos) / 10.0, "w" if pos < 0 else "e")


def split(text, kind):
	"""-> (head, [(attributes of the opening line, block text)], tail) of a list in the layout of the generator (one
	element per line, tab-indented, the root on a line of its own). ValueError for anything else."""
	_file, root, element = KINDS[kind]
	lines = text.splitlines(True)
	try:
		start = lines.index("<%s>\n" % root)
	except ValueError:
		raise ValueError("%s: no line <%s>" % (kind, root))
	if not lines or lines[-1] != "</%s>\n" % root:
		raise ValueError("%s: does not end with the line </%s>" % (kind, root))
	head, tail = "".join(lines[:start + 1]), lines[-1]
	blocks, i, end = [], start + 1, len(lines) - 1
	opening, closing = "\t<%s " % element, "\t</%s>\n" % element
	while i < end:
		line = lines[i]
		if line.startswith("\t<%s " % PLAN):  # a channel plan: a block of the common part, no region
			j = lines.index("\t</%s>\n" % PLAN, i)
			blocks.append((None, "".join(lines[i:j + 1])))
			i = j + 1
			continue
		if not line.startswith(opening):
			raise ValueError("%s: line %d is no <%s> element: %r" % (kind, i + 1, element, line[:60]))
		attrs = {k: v for k, v in re.findall(r'\s([a-z_]+)="([^"]*)"', line)}
		if line.rstrip("\n").endswith("/>"):
			blocks.append((attrs, line))
			i += 1
			continue
		j = i + 1
		while j < end and lines[j] != closing:
			if not lines[j].startswith("\t\t"):
				raise ValueError("%s: line %d is not inside <%s>" % (kind, j + 1, element))
			j += 1
		if j >= end:
			raise ValueError("%s: <%s> at line %d is not closed" % (kind, element, i + 1))
		blocks.append((attrs, "".join(lines[i:j + 1])))
		i = j + 1
	return head, blocks, tail


def _group_key(kind, attrs):
	"""-> (code, group, alpha3, position) of a block."""
	if kind == "satellites":
		pos = int(attrs.get("position", "0"))
		return position_code(pos), "position", "", pos
	alpha3 = attrs.get("countrycode", "").upper()
	code = countries.ALPHA3.get(alpha3)
	if not code:
		return COMMON, "common", "", None
	return code.lower(), "country", alpha3, None


def make_parts(text, kind):
	"""-> list of parts {"code", "group", "name", "alpha3", "position", "data" (bytes), "networks", "transponders",
	"names"} of a list, in the order of the list (the common part first when the list has one), plus the short common
	part of SHORT_NAMES right after it."""
	head, blocks, tail = split(text, kind)
	order, groups = [], {}
	for attrs, block in blocks:
		code, group, alpha3, pos = _group_key(kind, attrs) if attrs is not None else (COMMON, "common", "", None)
		if code not in groups:
			groups[code] = {"code": code, "group": group, "alpha3": alpha3, "position": pos, "blocks": [], "names": []}
			order.append(code)
		groups[code]["blocks"].append(block)
		if attrs is not None:
			groups[code]["names"].append(attrs.get("name", ""))
	if COMMON in groups:
		order.remove(COMMON)
		order.insert(0, COMMON)
	out = []
	for code in order:
		g = groups[code]
		out.append(_part(kind, head, tail, g["blocks"], g["names"], code, g["group"], g["alpha3"], g["position"]))
		if code == COMMON and kind in SHORT_NAMES:
			keep = [(b, n) for b, n in zip(g["blocks"], g["names"]) if n in SHORT_NAMES[kind]]
			if keep:
				out.append(_part(kind, head, tail, [b for b, _n in keep], [n for _b, n in keep], COMMON_SHORT,
					"common-short", "", None))
	return out


def _part(kind, head, tail, blocks, names, code, group, alpha3, position):
	data = (head + "".join(blocks) + tail).encode("utf-8")
	transponders = sum(b.count("<transponder ") for b in blocks)
	if group == "country":
		name = countries.plugin.COUNTRIES.get(code.upper(), code.upper())
	elif group == "position":
		name = names[0] if len(names) == 1 else " / ".join(names)
	else:
		name = "Search lists of every country" if kind == "cables" else "Lists of every country"
		if group == "common-short":
			name = "Short search list of every country"
	return {"code": code, "group": group, "name": name, "alpha3": alpha3, "position": position, "data": data,
		"networks": len(names), "transponders": transponders, "names": names}


def merge(parts_data):
	"""The list put together from parts (bytes, in the order given): the head and the root of the first, the elements
	of every part, the closing root. What the receivers do (clients/common/channel_lists_update.py merge_parts and the
	awk of clients/shell/channel-lists-update.sh)."""
	head = tail = None
	body = []
	for data in parts_data:
		text = data.decode("utf-8")
		lines = text.splitlines(True)
		root_at = next(i for i, line in enumerate(lines) if line.startswith("<") and not line.startswith(("<?", "<!--")))
		if head is None:
			head, tail = "".join(lines[:root_at + 1]), lines[-1]
		body.append("".join(lines[root_at + 1:-1]))
	return (head + "".join(body) + tail).encode("utf-8") if head is not None else b""


def part_path(kind, code):
	return "%s/%s.xml" % (kind, code)


def created_of(data):
	"""The time in the head of a list (bytes), without the commit next to it."""
	return satxml.created_text(data[:4096].decode("utf-8", "replace"))


def _json(value):
	return json.dumps(value, ensure_ascii=False)


def part_line(kind, p):
	"""One line of index.json: the keys of PART_KEYS in this order."""
	entry = {"kind": kind, "code": p["code"], "group": p["group"], "name": p["name"], "alpha3": p["alpha3"],
		"position": p["position"], "path": part_path(kind, p["code"]), "sha256": sha256(p["data"]),
		"bytes": len(p["data"]), "networks": p["networks"], "transponders": p["transponders"]}
	return "{" + ", ".join("%s: %s" % (_json(k), _json(entry[k])) for k in PART_KEYS) + "}"


def format_index(created, lists, part_lines, zones, neighbours):
	"""The text of index.json: lists {kind: entry of the full list}, part_lines from part_line, in merge order."""
	out = ['{"format": %d, "created": %s, "merge": %s,' % (FORMAT, _json(created), _json(MERGE)), '"lists": {']
	kinds = [k for k in KINDS if k in lists]
	for n, kind in enumerate(kinds):
		out.append("%s: %s%s" % (_json(kind), _json(lists[kind]), "," if n < len(kinds) - 1 else ""))
	out.append("},")
	out.append('"parts": [')
	for n, line in enumerate(part_lines):
		out.append(line + ("," if n < len(part_lines) - 1 else ""))
	out.append("],")
	out.append('"zones": %s,' % _json(zones))
	out.append('"neighbours": %s' % _json(neighbours))
	out.append("}")
	return "\n".join(out) + "\n"


def zones():
	"""time zone -> country (alpha-2, small letters), the built-in table of the plugin (countries.py TIMEZONES), for the
	shell client on a box without zone.tab."""
	return {z: c.lower() for z, c in sorted(countries.plugin.TIMEZONES.items())}


def neighbours(codes):
	"""country -> its neighbours that have a part too (countries.py NEIGHBOURS), small letters."""
	have = set(codes)
	out = {}
	for code in sorted(have):
		near = [c.lower() for c in countries.plugin.NEIGHBOURS.get(code.upper(), ()) if c.lower() in have]
		if near:
			out[code] = near
	return out


def _read(path):
	with open(path, "rb") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		return f.read()


def _write(path, data):
	os.makedirs(os.path.dirname(path), exist_ok=True)  # NOSONAR - path from the caller (command line or workflow), not from external data
	with open(path, "wb") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
		f.write(data)


def write(out, previous=None, say=print):
	"""Write the parts and index.json of the lists in OUT/formats/enigma2/ (the layout of the results branch; run after
	the checks of the lists and dvbgen/layout.py apply, before the checksums), and freeze a full cables.xml or
	terrestrial.xml above LIMIT (previous: the folder with previous-<kind>.xml and frozen-<kind>.xml of the run before,
	see rebuild_previous). A list that is not in the layout of the generator gets no parts (a warning; the receivers
	take the full list). -> the index as a dict."""
	folder = os.path.join(out, *ENIGMA2.split("/"))
	lists, lines, codes = {}, [], set()
	created = ""
	for kind, (name, _root, _element) in KINDS.items():
		path = os.path.join(folder, name)
		if not os.path.exists(path):
			continue
		data = _read(path)
		created = created or created_of(data)
		try:
			parts = make_parts(data.decode("utf-8"), kind)
			if merge([p["data"] for p in parts if p["group"] != "common-short"]) != data:
				raise ValueError("the parts do not give back the full list")
		except (ValueError, UnicodeDecodeError) as e:
			# never stops the run: the receivers then take the full list, as before
			say("warning: %s: no parts (%s)" % (name, e))
			continue
		target = os.path.join(folder, kind)
		if os.path.isdir(target):
			shutil.rmtree(target)
		for p in parts:
			_write(os.path.join(folder, *part_path(kind, p["code"]).split("/")), p["data"])
			lines.append(part_line(kind, p))
			if p["group"] == "country":
				codes.add(p["code"])
		entry = {"path": name, "sha256": sha256(data), "bytes": len(data),
			"networks": sum(p["networks"] for p in parts if p["group"] != "common-short"),
			"transponders": sum(p["transponders"] for p in parts if p["group"] != "common-short"),
			"frozen": False, "current_sha256": sha256(data), "current_bytes": len(data)}
		if kind in NETWORK_KINDS and len(data) > LIMIT:
			frozen = frozen_source(previous, kind)
			if frozen is None:
				say("error: %s is %d bytes, above the %d bytes the receivers accept, and there is no previous version "
					"below it to freeze" % (name, len(data), LIMIT))
			else:
				old = _read(frozen)
				_write(path, old)
				entry.update(sha256=sha256(old), bytes=len(old), frozen=True, frozen_created=created_of(old))
				entry["networks"], entry["transponders"] = _counts(old.decode("utf-8"), kind)
				entry["current_networks"] = sum(p["networks"] for p in parts if p["group"] != "common-short")
				entry["current_transponders"] = sum(p["transponders"] for p in parts if p["group"] != "common-short")
				say("warning: %s is %d bytes, above the %d bytes the receivers accept: the version of %s stays "
					"published for older clients; the parts are current" % (name, len(data), LIMIT, entry["frozen_created"]))
				note_frozen(out, name, entry["frozen_created"])
		lists[kind] = entry
		common = next((p for p in parts if p["code"] == COMMON), None)
		if common is not None and len(common["data"]) > 0.9 * COMMON_BUDGET:
			say("warning: %s/%s.xml is %d bytes, more than 90 %% of its budget of %d bytes (it is in the list of every box "
				"that takes countries)" % (kind, COMMON, len(common["data"]), COMMON_BUDGET))
		if previous and common is not None:
			for new in new_common(previous, kind, common["names"]):
				say("warning: %s: %s is new in the common part (no country): give it a country in curated/%s/names.json, "
					"or leave it for every country" % (name, new, kind))
	text = format_index(created, lists, lines, zones(), neighbours(codes))
	_write(os.path.join(folder, INDEX), text.encode("utf-8"))
	return json.loads(text)


def _counts(text, kind):
	_head, blocks, _tail = split(text, kind)
	return sum(a is not None for a, _b in blocks), sum(b.count("<transponder ") for _a, b in blocks)


def frozen_source(previous, kind):
	"""The file to keep published for a list above LIMIT: the frozen one of the run before, else its full list when that
	was below LIMIT; None when there is none."""
	if not previous:
		return None
	name = KINDS[kind][0]
	for candidate in ("frozen-" + name, "previous-" + name):
		path = os.path.join(previous, candidate)
		if os.path.exists(path) and os.path.getsize(path) <= LIMIT:
			return path
	return None


FROZEN_NOTE = ("**{name} is frozen**: the full list grew past the {limit} MiB that older receivers accept, so the version "
	"of {created} stays here for them. The lists per country (formats/enigma2/{kind}/) are current: update the "
	"plugin or channel-lists-update.sh to get them.")


def note_frozen(out, name, created):
	"""The README and CHANGES.md of the branch say that a full list is frozen (older clients show no other text)."""
	text = FROZEN_NOTE.format(name=name, limit=LIMIT // (1024 * 1024), created=created or "an earlier run",
		kind=name[:-4])
	for file_name in ("README.md", "CHANGES.md"):
		path = os.path.join(out, file_name)
		if not os.path.exists(path):
			continue
		with open(path, encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			lines = f.read().split("\n")
		at = 2 if file_name == "README.md" and lines and lines[0].startswith("# ") else 0
		lines[at:at] = [text, ""]
		with open(path, "w", encoding="utf-8") as f:  # NOSONAR - path from the caller (command line or workflow), not from external data
			f.write("\n".join(lines))


def new_common(previous, kind, names):
	"""Names of the common part that the index of the run before did not have in it (a network that came in without
	a country): reported, so the common part does not grow unnoticed."""
	path = os.path.join(previous, "previous-" + INDEX)
	folder = os.path.join(previous, "previous-enigma2")
	try:
		index = load_index(_read(path))
		old = _read(os.path.join(folder, part_path(kind, COMMON)))
	except (OSError, ValueError):
		return []
	if not any(p["kind"] == kind and p["code"] == COMMON for p in index["parts"]):
		return []
	_head, blocks, _tail = split(old.decode("utf-8"), kind)
	before = {a.get("name") for a, _b in blocks if a is not None}
	return [n for n in names if n not in before]


PART_PATH = re.compile(r"(?:%s)/[A-Za-z0-9_][A-Za-z0-9._-]*\.xml" % "|".join(KINDS))  # the only files an index names


def load_index(data):
	"""index.json of a run (also of an earlier one, from the results branch). Every part must name a file
	<kind>/<name>.xml inside the lists folder (PART_PATH), as part_path writes it: nothing up a folder or absolute."""
	index = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
	if not isinstance(index, dict) or index.get("format") != FORMAT or not isinstance(index.get("parts"), list):
		raise ValueError("not an index of format %d" % FORMAT)
	for p in index["parts"]:
		path = p.get("path") if isinstance(p, dict) else None
		if not isinstance(path, str) or not PART_PATH.fullmatch(path):
			raise ValueError("a part with the path %r: not <kind>/<name>.xml" % (str(path)[:80],))
	return index


def parts_of(index, kind, groups=("common", "country", "position")):
	return [p for p in index["parts"] if p.get("kind") == kind and p.get("group") in groups]


def current_list(folder, kind):
	"""The current full list of kind in a folder of the layout (formats/enigma2/ inside): the published file, or the
	parts put together when the index says it is frozen. None when there is no such list."""
	base = os.path.join(folder, *ENIGMA2.split("/"))
	name = deliveries.by_folder(kind).filename
	path = os.path.join(base, name)
	if not os.path.exists(path):
		return None
	if kind not in KINDS:
		return _read(path)  # a kind without parts is never frozen
	try:
		index = load_index(_read(os.path.join(base, INDEX)))
	except (OSError, ValueError):
		return _read(path)
	if not (index.get("lists", {}).get(kind) or {}).get("frozen"):
		return _read(path)
	return merge([_read(os.path.join(base, *p["path"].split("/"))) for p in parts_of(index, kind)])


def rebuild_previous(source, open_dir, say=print):
	"""Before the checks: the previous formats/enigma2/ of the results branch (source) -> open_dir/previous-<kind>.xml as
	the current previous version (the parts put together when the full list was frozen; the frozen file then as
	open_dir/frozen-<kind>.xml), and the previous index and parts for new_common. -> the kinds that were frozen."""
	frozen = []
	try:
		index = load_index(_read(os.path.join(source, INDEX)))
	except (OSError, ValueError):
		return frozen
	shutil.copyfile(os.path.join(source, INDEX), os.path.join(open_dir, "previous-" + INDEX))
	keep = os.path.join(open_dir, "previous-enigma2")
	if os.path.abspath(keep) != os.path.abspath(source):
		for kind in NETWORK_KINDS:
			common = os.path.join(source, *part_path(kind, COMMON).split("/"))
			if os.path.exists(common):
				_write(os.path.join(keep, *part_path(kind, COMMON).split("/")), _read(common))
	for kind in NETWORK_KINDS:
		entry = index.get("lists", {}).get(kind) or {}
		name = KINDS[kind][0]
		if not entry.get("frozen") or not os.path.exists(os.path.join(source, name)):
			continue
		try:
			current = merge([_read(os.path.join(source, *p["path"].split("/"))) for p in parts_of(index, kind)])
		except (OSError, StopIteration) as e:
			say("warning: %s: the parts of the previous run can not be read (%s); compared with the frozen list" % (name, e))
			continue
		if sha256(current) != entry.get("current_sha256"):
			say("warning: %s: the parts of the previous run do not match its index; compared with the frozen list" % name)
			continue
		shutil.copyfile(os.path.join(source, name), os.path.join(open_dir, "frozen-" + name))
		_write(os.path.join(open_dir, "previous-" + name), current)
		frozen.append(kind)
	return frozen


def countries_of(data, kind):
	"""{country (alpha-2, "" for none): {network name: the names it had before}} of a cables.xml or terrestrial.xml."""
	_head, blocks, _tail = split(data.decode("utf-8") if isinstance(data, bytes) else data, kind)
	out = {}
	for attrs, _block in blocks:
		if attrs is None:  # a channel plan
			continue
		code = countries.ALPHA3.get(attrs.get("countrycode", "").upper(), "")
		out.setdefault(code, {})[attrs.get("name", "")] = attrs.get("oldnames", "").split("|")
	return out


def country_losses(new, old, kind, names_of=None):
	"""The brake per country: [(country, lost, of)] for every country that loses more than COUNTRY_MAX_LOST and at least
	COUNTRY_MIN_LOST of its networks (by name) from old to new. A network with another name has the old one in "oldnames".
	names_of: a dict that gets {country: [name that is gone]} of them."""
	a, b = countries_of(old, kind), countries_of(new, kind)
	out = []
	for code, names in sorted(a.items()):
		if not code:
			continue
		now = b.get(code, {})
		gone = set(names) - set(now) - {old_name for former in now.values() for old_name in former}
		if len(gone) >= COUNTRY_MIN_LOST and len(gone) > COUNTRY_MAX_LOST * len(names):
			out.append((code, len(gone), len(names)))
			if names_of is not None:
				names_of[code] = sorted(gone)
	return out


def check(folder):
	"""-> problems (text) of the parts and index.json in a results folder: the index parses and has the fixed layout,
	every part exists with its checksum, size and counts, the parts give back the current full list, every part is
	below LIMIT and the current list below MERGED_LIMIT, every part is in formats/enigma2/SHA256SUMS."""
	base = os.path.join(folder, *ENIGMA2.split("/"))
	path = os.path.join(base, INDEX)
	if not os.path.exists(path):
		return []
	problems = []
	raw = _read(path)
	try:
		index = load_index(raw)
	except ValueError as e:
		return ["%s/%s: %s" % (ENIGMA2, INDEX, e)]
	problems += ["%s/%s: %s" % (ENIGMA2, INDEX, p) for p in contract_problems(raw.decode("utf-8"))]
	sums = {}
	try:
		for line in _read(os.path.join(base, "SHA256SUMS")).decode("utf-8").splitlines():
			bits = line.split("  ", 1)
			if len(bits) == 2:
				sums[bits[1]] = bits[0]
	except OSError:
		problems.append("%s/SHA256SUMS: missing" % ENIGMA2)
	for p in index["parts"]:
		rel = p.get("path", "")
		file = os.path.join(base, *rel.split("/"))
		if not os.path.exists(file):
			problems.append("%s/%s: listed in the index, missing" % (ENIGMA2, rel))
			continue
		data = _read(file)
		if sha256(data) != p.get("sha256") or len(data) != p.get("bytes"):
			problems.append("%s/%s: checksum or size differ from the index" % (ENIGMA2, rel))
		if sums and sums.get(rel) != p.get("sha256"):
			problems.append("%s/SHA256SUMS: %s missing or with another checksum" % (ENIGMA2, rel))
		if len(data) > PART_LIMIT:
			problems.append("%s/%s: %d bytes, above the %d bytes a receiver accepts" % (ENIGMA2, rel, len(data), PART_LIMIT))
		try:
			n, t = _counts(data.decode("utf-8"), p["kind"])
		except (ValueError, KeyError, UnicodeDecodeError) as e:
			problems.append("%s/%s: %s" % (ENIGMA2, rel, e))
			continue
		if (n, t) != (p.get("networks"), p.get("transponders")):
			problems.append("%s/%s: %d elements and %d transponders, the index says %s and %s" % (ENIGMA2, rel, n, t,
				p.get("networks"), p.get("transponders")))
	for kind, entry in index.get("lists", {}).items():
		if kind not in KINDS:
			problems.append("%s/%s: unknown list %s" % (ENIGMA2, INDEX, kind))
			continue
		try:
			current = merge([_read(os.path.join(base, *p["path"].split("/"))) for p in parts_of(index, kind)])
		except (OSError, StopIteration):
			continue  # named above
		if sha256(current) != entry.get("current_sha256"):
			problems.append("%s: the parts in the order of the index do not give back the current %s" % (ENIGMA2, KINDS[kind][0]))
		if len(current) > MERGED_LIMIT:
			problems.append("%s: the current %s is %d bytes, above the %d bytes a client puts together" % (ENIGMA2,
				KINDS[kind][0], len(current), MERGED_LIMIT))
		full = os.path.join(base, KINDS[kind][0])
		if os.path.exists(full) and sha256(_read(full)) != entry.get("sha256"):
			problems.append("%s/%s: the checksum differs from the index" % (ENIGMA2, KINDS[kind][0]))
		if not entry.get("frozen") and entry.get("sha256") != entry.get("current_sha256"):
			problems.append("%s/%s: not frozen, yet not the current list" % (ENIGMA2, KINDS[kind][0]))
	return problems


PART_LINE = re.compile(r'^\{"kind": "(' + "|".join(KINDS) + r')", "code": "([^"]+)", "group": '
	r'"(common|common-short|country|position)", "name": "(?:[^"\\]|\\.)*", "alpha3": "([A-Z]{3})?", "position": '
	r'(-?\d+|null), "path": "([a-z]+/[^"/]+\.xml)", "sha256": "[0-9a-f]{64}", "bytes": \d+, "networks": \d+, '
	r'"transponders": \d+\},?$')


def contract_problems(text):
	"""The fixed layout the shell client relies on: every part on one line of PART_LINE, the zones and the neighbours
	each on one line of their own; nothing else mentions "kind"."""
	problems = []
	lines = text.split("\n")
	in_parts = False
	for n, line in enumerate(lines, 1):
		if line == '"parts": [':
			in_parts = True
			continue
		if in_parts and line == "],":
			in_parts = False
			continue
		if in_parts:
			m = PART_LINE.match(line)
			if not m:
				problems.append("line %d is not one part in the fixed layout" % n)
			elif not CODE.match(m.group(2)) or m.group(6) != "%s/%s.xml" % (m.group(1), m.group(2)):
				problems.append("line %d: code %r and path %r do not fit" % (n, m.group(2), m.group(6)))
		elif '"kind": ' in line:
			problems.append("line %d: a part outside the parts" % n)
	for key in ("zones", "neighbours"):
		if sum(1 for line in lines if line.startswith('"%s": {' % key)) != 1:
			problems.append('"%s" is not on one line of its own' % key)
	return problems
