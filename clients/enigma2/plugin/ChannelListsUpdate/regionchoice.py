"""The region (terrestrial) and provider (cable) set in a tuner, kept across lists with other names. No enigma2 here:
the plugin (plugin.py RegionChoice), the command line tool and the removal of the package use it.

enigma2 keeps the choice of a tuner by name (docs/plugin/region-choice.md) and silently takes the first entry of the
list when the name is not in it. The lists of this project name the regions after the official source, the image's list
does not. So at every start the plugin compares the name of every tuner with the list enigma2 has loaded and, when it
is not there, looks it up in the table of the project (terrestrial-region-map.json and terrestrial-regions.json of the
results, saved here as <kind>-region-table.json), in whichever direction the loaded list asks for.

What is remembered per tuner ("regions" in state.json, {kind: {slot: entry}}):
	current  the name the tuner has now
	other    the name it had with the other list (before the last conversion): the way back is exact, also after a
	         merge or a split
	by       "plugin" (converted), "user" (chosen in the tuner setup; never replaced while the list has it)
	how      how the last conversion was found: one of the constants below
	country  after BACK: which of the two names is the list of the whole country, taken because the region was not there
	ask      the regions to choose from (a split region that has not been asked about yet)
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

KINDS = ("terrestrial", "cables")
FILES = {"terrestrial": "terrestrial.xml", "cables": "cables.xml"}
# The attributes below config.Nims.<slot>: OpenATV, then OpenPLi, OpenViX and older images.
ATTRIBUTES = {"terrestrial": (("dvbt", "terrestrial"), ("terrestrial",)),
	"cables": (("dvbc", "scan_provider"), ("cable", "scan_provider"))}
FORMAT = 1
MAX_ROWS = 20000
MAX_NAME = 200
ID = re.compile(r"[a-z]{2}(:[A-Za-z0-9-]+){1,2}")
IN_USE, POSSIBLE = ":in-use", ":possible"  # the two lists of a whole country, after its code
RENAMED = {"all": IN_USE, "scan": POSSIBLE}  # their IDs until December 2026: in a table or a memory of before
MAP_KINDS = ("1:1", "n:1", "1:n", "dropped")

# how a name was found
SAME = "same"  # the region has another name in this list
SPLIT = "split"  # several regions: the country list until the user chooses
COUNTRY = "country"  # the region is not in this list: the country list
BACK = "back"  # the name of before, exactly
UNKNOWN = "unknown"  # not found: nothing is changed

UNINSTALL = "region-uninstall.json"  # written by the removal of the package for the enigma2 that still runs


def table_file(kind):
	return kind + "-region-table.json"


# --- the table ----------------------------------------------------------------------------------------------------

class Table:
	"""rows: [{"old", "kind", "new": [ids], "likely", "cc"}]; names: {id: name in the newest list}; former: {name: id}
	of every name of a region this box has seen (a region the source renames later keeps its ID)."""

	def __init__(self, rows=(), names=None, former=None, sums=None):
		self.rows, self.names, self.former, self.sums = list(rows), dict(names or {}), dict(former or {}), dict(sums or {})
		self.by_old = {}
		for row in self.rows:
			self.by_old.setdefault(row["old"], []).append(row)
		self.ids = dict(self.former)
		self.ids.update((name, ident) for ident, name in self.names.items())

	def __bool__(self):
		return bool(self.rows or self.names)

	def identity(self, name):
		"""The stable ID of a region by one of the names of this project, or None."""
		return self.ids.get(name)

	def country(self, name):
		"""The country (ISO 3166-1 alpha-2, small letters) of an old or new name, or ""."""
		ident = self.identity(name)
		if ident:
			return ident[:2]
		rows = self.by_old.get(name)
		return rows[0]["cc"].lower() if rows else ""

	def whole_country(self, cc, loaded):
		"""The name of the list of a whole country in the loaded list, or None: the channels in use, else (a country
		where not all of them are known) the list of every possible channel."""
		name = self.names.get(cc + IN_USE)
		if name in loaded:
			return name
		old = next((r["old"] for r in self.rows if r["kind"] == "1:1" and r["new"] == [cc + IN_USE] and r["old"] in loaded), None)
		scan = self.names.get(cc + POSSIBLE)
		return old or (scan if scan in loaded else None)

	def find(self, name, loaded):
		"""name (not in loaded) in the loaded list -> (name or None, how, [regions to choose from])."""
		for row in self.by_old.get(name, ()):  # an old name, and a list of this project is loaded
			options = [self.names[i] for i in [row["likely"]] + row["new"] if self.names.get(i) in loaded]
			options = list(dict.fromkeys(options))
			if not options:
				continue
			if row["kind"] == "dropped":
				return options[0], COUNTRY, []
			return self._answer(options, row["cc"].lower(), loaded)
		ident = self.identity(name)
		if ident:
			if self.names.get(ident) in loaded:  # the source renamed it
				return self.names[ident], SAME, []
			# a name of this project, and another list is loaded: the old names that went to this region
			rows = [r for r in self.rows if ident in r["new"] and r["kind"] != "dropped" and r["old"] in loaded]
			best = [r for r in rows if r["likely"] == ident] or rows
			if best:
				return self._answer(list(dict.fromkeys(r["old"] for r in best)), ident[:2], loaded)
		cc = self.country(name)
		whole = self.whole_country(cc, loaded) if cc else None
		return (whole, COUNTRY, []) if whole else (None, UNKNOWN, [])

	def _answer(self, options, cc, loaded):
		if len(options) == 1:
			return options[0], SAME, []
		return self.whole_country(cc, loaded) or options[0], SPLIT, options

	def names_for(self, name):
		"""Every name a list may have for this choice: itself, the regions it went to and the list of the country."""
		out = [name]
		for row in self.by_old.get(name, ()):
			out += [self.names[i] for i in row["new"] if i in self.names]
		ident = self.identity(name)
		if ident:
			out += [self.names[ident]] if ident in self.names else []
			out += [r["old"] for r in self.rows if ident in r["new"]]
		cc = self.country(name)
		whole = self.names.get(cc + IN_USE) or self.names.get(cc + POSSIBLE)
		if whole:
			out.append(whole)
		return list(dict.fromkeys(out))

	def to_json(self):
		return {"format": FORMAT, "rows": self.rows, "names": self.names, "former": self.former, "sums": self.sums}


def _name(value):
	if not isinstance(value, str) or not value or len(value) > MAX_NAME or re.search(r"[\x00-\x1f\x7f]", value):
		raise ValueError("not a region name: %r" % (value,))
	return value


def _ident(value):
	if not isinstance(value, str) or not ID.fullmatch(value):
		raise ValueError("not a region ID: %r" % (value,))
	cc, _sep, part = value.partition(":")
	return cc + RENAMED[part] if part in RENAMED else value


def _row(r, cc):
	new = [_ident(i) for i in r["new"]]
	likely = _ident(r["likely"])
	if r["kind"] not in MAP_KINDS or not new or likely not in new:
		raise ValueError("a row of the table is not complete: %r" % (r.get("old"),))
	return {"old": _name(r["old"]), "kind": r["kind"], "new": new, "likely": likely, "cc": cc}


def build(map_data, regions_data, previous=None, sums=None):
	"""The table from the two files of the results (parsed). previous: the Table the box has: its names stay known as
	former names. Unknown fields are ignored; another format or a damaged file raises ValueError."""
	try:
		if map_data["format"] != FORMAT or regions_data["format"] != FORMAT:
			raise ValueError("a table of another format")
		rows = [_row(r, _name(cc)) for cc, items in map_data["countries"].items() for r in items]
		names = {_ident(r["id"]): _name(r["name"]) for r in regions_data["regions"]}
		for items in map_data["countries"].values():
			for r in items:
				for ident, name in zip(r["new"], r.get("names") or ()):
					if name != ident:
						names.setdefault(_ident(ident), _name(name))
	except (KeyError, TypeError, AttributeError) as e:
		raise ValueError("the table of region names is not complete (%s: %s)" % (type(e).__name__, e))
	if len(rows) > MAX_ROWS or len(names) > MAX_ROWS:
		raise ValueError("the table of region names is too large")
	former = {}
	if previous:
		former.update(previous.former)
		former.update((name, ident) for ident, name in previous.names.items())
	current = set(names.values())
	return Table(rows, names, {n: i for n, i in former.items() if n not in current}, sums)


def load_table(workdir, kind):
	"""The saved table; an empty one (nothing is converted) when there is none or it is damaged."""
	data = _load(os.path.join(workdir, table_file(kind)))
	try:
		if data.get("format") != FORMAT:
			return Table()
		rows = [_row(r, _name(r["cc"])) for r in data["rows"]]
		names = {_ident(i): _name(n) for i, n in data["names"].items()}
		return Table(rows, names, {_name(n): _ident(i) for n, i in data["former"].items()}, data.get("sums"))
	except (KeyError, TypeError, AttributeError, ValueError):
		return Table()


def _load(path):
	try:
		with open(path, encoding="utf-8") as f:  # NOSONAR - fixed paths of the box: the package removal and the plugin give the folders
			data = json.load(f)
		return data if isinstance(data, dict) else {}
	except (OSError, ValueError):
		return {}


# --- the decision for one tuner -------------------------------------------------------------------------------------

def _country_list(entry):
	"""The list of the whole country the plugin took instead of the region of the tuner, or None."""
	return entry.get("country") or (entry["current"] if entry.get("by") == "plugin" and entry.get("how") in (COUNTRY, SPLIT) else None)


def _back(entry):
	"""The entry after the change to the other name it remembers."""
	out = {"current": entry["other"], "other": entry["current"], "by": "plugin", "how": BACK}
	country = _country_list(entry)
	return dict(out, country=country) if country else out


def decide(saved, loaded, entry, table, default_chosen=False):
	"""What to do with one tuner. saved: the name in the settings (None: no line, enigma2 then uses the first entry);
	loaded: the names of the list enigma2 has loaded, in its order; entry: what was remembered; default_chosen: the
	user confirmed the tuner setup without a line in the settings, so the first entry is a choice.
	-> (name to set or None, the entry to remember or None). Nothing is ever set over a name the list has."""
	entry = entry if isinstance(entry, dict) and isinstance(entry.get("current"), str) else None
	if not loaded:
		return None, entry
	names = set(loaded)
	if saved is None:
		if entry is None:
			return None, {"current": loaded[0], "by": "user"} if default_chosen else None
		if entry.get("missing") and entry["current"] in names:  # its list is back, but enigma2 lost the line meanwhile
			return entry["current"], {k: v for k, v in entry.items() if k != "missing"}
		if entry["current"] in names:
			return None, entry if entry["current"] == loaded[0] else None  # the settings were reset
		saved = entry["current"]  # the line was lost: enigma2 saved the tuner while the list lacked the name
	if saved in names:
		if entry and saved == entry["current"]:
			if _country_list(entry) == saved and entry.get("other") in names:  # the list has the region of before again
				return entry["other"], _back(entry)
			return None, {k: v for k, v in entry.items() if k != "missing"}
		if entry and saved == entry.get("other"):  # an older backup of the settings, with the list it belongs to
			return None, _back(entry)
		return None, {"current": saved, "by": "user"}
	if entry and saved == entry.get("other") and entry["current"] in names:
		return entry["current"], dict(entry)  # an older backup of the settings: the same conversion (and answer) again
	if entry and saved == entry["current"] and entry.get("other") in names:
		return entry["other"], _back(entry)
	name, how, options = table.find(saved, names)
	if name is None:
		return None, dict(entry or {"by": "user"}, current=saved, missing=True)
	out = {"current": name, "other": saved, "by": "plugin", "how": how}
	if how == SAME and table.identity(saved) and table.identity(saved) == table.identity(name):
		out["other"] = (entry or {}).get("other") or saved  # renamed by the source: the way back stays the old one
	if options:
		out["ask"] = options
	return name, out


def answer(entry, name):
	"""The entry after the question about a split region: name, or None (closed without a choice: the country list
	stays). It is asked once."""
	out = {k: v for k, v in entry.items() if k != "ask"}
	if name is not None and name in entry.get("ask", ()):
		out.update(current=name, how=SAME)
	return out


def merge_notes(waiting, new):
	"""The lines of the note that waits (standby), with those of a later start: one per tuner, from the first name to
	the last one; a tuner that is back at its first name has none."""
	out = {(x["kind"], x["tuner"]): x for x in waiting}
	for x in new:
		key = (x["kind"], x["tuner"])
		before = out.pop(key, None)
		if before and "missing" not in (before["how"], x["how"]):
			x = dict(x, old=before["old"])
		if x["old"] != x["new"]:
			out[key] = x
	return list(out.values())


def list_replaced(kind, state, target):
	"""True when this project installed the list of kind and something else (a settings package, a flash without this
	file) replaced or removed it since."""
	sha = (state.get(kind) or {}).get("installed_sha")
	return bool(sha) and sha != fingerprint(target)


def fingerprint(path):
	"""The sha1 of a file as in state.json ("installed_sha"); "" when it can not be read."""
	try:
		with open(path, "rb") as f:  # NOSONAR - fixed paths of the box: the package removal and the plugin give the folders
			return hashlib.sha1(f.read(), usedforsecurity=False).hexdigest()
	except OSError:
		return ""


# --- the removal of the package -------------------------------------------------------------------------------------

_LINE = re.compile(r"config\.Nims\.(\d+)\.([A-Za-z_.]+)=(.*)")


def settings_names(text, kind):
	"""{slot: name} of the settings file of enigma2."""
	keys = {".".join(a) for a in ATTRIBUTES[kind]}
	out = {}
	for line in text.splitlines():
		m = _LINE.fullmatch(line)
		if m and m.group(2) in keys:
			out[m.group(1)] = m.group(3).strip()
	return out


def with_names(text, kind, names):
	"""The settings text with the names {slot: name}; every other line stays as it is."""
	keys = {".".join(a) for a in ATTRIBUTES[kind]}
	out = []
	for line in text.splitlines(True):
		m = _LINE.fullmatch(line.rstrip("\r\n"))
		if m and m.group(2) in keys and m.group(1) in names:
			line = "config.Nims.%s.%s=%s\n" % (m.group(1), m.group(2), names[m.group(1)])
		out.append(line)
	return "".join(out)


def list_names(path):
	"""The names in a cables.xml or terrestrial.xml, in its order; [] when it can not be read."""
	try:
		return [n.get("name") for n in ET.parse(path).getroot() if n.get("name")]
	except (OSError, ET.ParseError, LookupError, ValueError):  # the last two: an encoding Python does not know
		return []


def _write(path, data):
	"""data (bytes) in place of path in one move, with its mode."""
	mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600
	fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix="." + os.path.basename(path) + ".", suffix=".channellistsupdate-tmp")
	try:
		with os.fdopen(fd, "wb") as f:
			f.write(data)
			f.flush()
			os.fsync(f.fileno())
		os.chmod(tmp, mode)
		os.replace(tmp, path)  # NOSONAR - fixed paths of the box: the package removal and the plugin give the folders
	except BaseException:
		os.unlink(tmp)
		raise


def uninstall(etc="/etc/enigma2", tuxbox="/etc/tuxbox", out=print):
	"""Before the package is removed: a list of this project for which the plugin converted the name of a tuner goes
	back to the list of before (the user's own file, else the image's), and the tuners get the name that list has. A
	list without a converted name stays, as does one where a tuner would lose its region. The enigma2 that still runs
	writes its settings again when it stops: it gets the names through UNINSTALL. -> {kind: {slot: name}}."""
	workdir = os.path.join(etc, "channellistsupdate")
	state_path, settings_path = os.path.join(workdir, "state.json"), os.path.join(etc, "settings")
	state = _load(state_path)
	try:
		with open(settings_path, encoding="utf-8", errors="surrogateescape", newline="") as f:  # NOSONAR - fixed paths of the box: the package removal and the plugin give the folders
			settings = f.read()
	except OSError:
		return {}
	done = {}
	for kind in KINDS:
		entries = (state.get("regions") or {}).get(kind) or {}
		target, own = os.path.join(etc, FILES[kind]), os.path.join(workdir, FILES[kind] + ".own")
		own = own + "-later" if os.path.exists(own + "-later") else own  # the user's last own file
		now = settings_names(settings, kind)
		converted = [s for s, e in entries.items() if e.get("by") == "plugin" and now.get(s) == e.get("current")]
		if not converted or not (state.get(kind) or {}).get("installed_sha") or list_replaced(kind, state, target):
			continue
		before = own if os.path.exists(own) else os.path.join(tuxbox, FILES[kind])
		loaded, table, names = list_names(before), load_table(workdir, kind), {}
		for slot, name in now.items():
			new, _entry = decide(name, loaded, entries.get(slot), table)
			names[slot] = new or name
		if not loaded or any(n not in loaded for n in names.values()):
			out("%s stays: a region or provider of a tuner is not in the list of before" % FILES[kind])
			continue
		with open(target, "rb") as f:  # NOSONAR - fixed paths of the box: the package removal and the plugin give the folders
			_write(os.path.join(workdir, FILES[kind] + ".previous"), f.read())
		if before == own:
			with open(own, "rb") as f:
				_write(target, f.read())
		else:
			os.remove(target)  # NOSONAR - fixed paths of the box: the package removal and the plugin give the folders
		settings = with_names(settings, kind, names)
		state[kind] = dict(state[kind], installed_sha="", selection="all", active=False, message="the list of before is used again")
		state["regions"][kind] = {}
		done[kind] = names
		out("%s: the list of before is used again, with the regions or providers of before" % FILES[kind])
	if done:
		_write(settings_path, settings.encode("utf-8", "surrogateescape"))
		_write(state_path, (json.dumps(state, indent=1, sort_keys=True) + "\n").encode("utf-8"))
		_write(os.path.join(workdir, UNINSTALL), json.dumps(done).encode("utf-8"))
	return done


def main(argv):
	if len(argv) not in (1, 3) or argv[0] != "uninstall":
		print("usage: regionchoice.py uninstall [ETC_ENIGMA2 ETC_TUXBOX]")
		return 2
	uninstall(*argv[1:])
	return 0


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
