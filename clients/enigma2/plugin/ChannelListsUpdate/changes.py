"""What changed in satellites.xml: satellites-changes.json of the results branch (next to satellites.xml), saved on the
box as changes.json (channel_lists_update.save_changes) and shown after an update.

The file is optional and every field is optional: anything missing or malformed simply shows nothing.

	{"generated": "2026-12-13", "summary": "3 transponders added, 1 removed",
	 "counts": {"satellites": 1, "new_transponders": 2, "removed_transponders": 0, "changed_transponders": 1,
	            "new_satellites": 0, "removed_satellites": 0},
	 "satellites": [{"position": 192, "name": "19.2E Astra 1KR/1L/1M/1N", "added": 2, "removed": 0, "changed": 1,
	                 "lines": ["+ 10773 H 22000 DVB-S2", "~ 11597 V symbol rate 22000 -> 23000"]}]}

A run that changed very much lists only part of the satellites (dvbgen/changes.py for_receivers keeps the file well
below MAX_BYTES): "not_listed" counts the rest, shown as "and N more"; the counts always cover everything.

The summary line on the box is built from the numbers ("counts", or the counts of the satellites) and translated; the
English "summary" is only used for a file without numbers. After the first installation the tool saves
{"replaces_image": true, "total_satellites": N, "total_transponders": M} instead (channel_lists_update.save_changes).
"""
import json
import os
import re

try:
	from . import channel_lists_update as uploader, scanlogic
	from .i18n import N_, _, ngettext
except ImportError:  # loaded as a plain module (tests)
	import channel_lists_update as uploader
	import scanlogic
	from i18n import N_, _, ngettext

COUNT_KEYS = ("satellites", "new_transponders", "removed_transponders", "changed_transponders", "new_satellites", "removed_satellites")

MAX_BYTES = 256 * 1024
FILE = "changes.json"  # the saved copy in the work folder of the box (not a file of the results branch)
MAX_LINES = 500
MAX_TEXT = 200


def _text(value, limit=MAX_TEXT):
	if not isinstance(value, (str, int, float)) or isinstance(value, bool):
		return ""
	return " ".join(str(value).split())[:limit]


def _count(value):
	return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _lines(value):
	return [_text(l) for l in value if _text(l)] if isinstance(value, list) else []


def parse(data):
	"""-> {"generated", "summary", "satellites": [...]} or None when there is nothing usable."""
	if not data or len(data) > MAX_BYTES:
		return None
	try:
		raw = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
	except (ValueError, RecursionError):  # RecursionError: nested too deep
		return None
	if not isinstance(raw, dict):
		return None
	sats = []
	for item in raw.get("satellites") if isinstance(raw.get("satellites"), list) else []:
		if not isinstance(item, dict):
			continue
		sat = {"position": item.get("position") if isinstance(item.get("position"), int) and not isinstance(item.get("position"), bool) else None,
			"name": _text(item.get("name")), "added": _count(item.get("added", item.get("new"))), "removed": _count(item.get("removed")),
			"changed": _count(item.get("changed")), "lines": _lines(item.get("lines"))[:MAX_LINES]}
		if sat["name"] or sat["position"] is not None:
			sats.append(sat)
	out = {"generated": _text(raw.get("generated"), 40), "summary": _text(raw.get("summary"), 300), "satellites": sats,
		"not_listed": _count(raw.get("not_listed"))}
	counts = raw.get("counts")
	if isinstance(counts, dict) and counts and not raw.get("first_version"):  # {}: a list of chosen satellites, count those
		out["counts"] = {k: _count(counts.get(k)) for k in COUNT_KEYS}
	if raw.get("replaces_image") is True and _count(raw.get("total_satellites")):
		out["replaces_image"] = {"satellites": _count(raw.get("total_satellites")), "transponders": _count(raw.get("total_transponders"))}
	if not out["summary"] and sats:
		added, removed, changed = (sum(s[k] for s in sats) for k in ("added", "removed", "changed"))
		out["summary"] = "%d transponders added, %d removed, %d changed on %d satellites" % (added, removed, changed, len(sats))
	if not out["summary"] and not sats and not out.get("replaces_image"):
		return None
	return out


def has_changes(c):
	return bool(c) and (any(s["added"] or s["removed"] or s["changed"] or s["lines"] for s in c["satellites"]) or
		(bool(c["summary"]) and not c["satellites"]))


def count_texts(added=0, removed=0, changed=0):
	"""["2 added", "1 removed"]: only the numbers that are not 0. Each text has its own number, so a language can have
	another form for one."""
	texts = ((added, lambda n: ngettext("%(count)d added", "%(count)d added", n)),
		(removed, lambda n: ngettext("%(count)d removed", "%(count)d removed", n)),
		(changed, lambda n: ngettext("%(count)d changed", "%(count)d changed", n)))
	return [text(n) % {"count": n} for n, text in texts if n]


# The lines of the changes files are English (lines() in dvbgen/changes.py and dvbgen/network_changes.py). What a line does
# and the names of the fields are shown in the language of the box; abbreviations such as FEC and T2MI PID stay.
LINE_KINDS = (("New: ", N_("New: %(what)s")), ("Removed: ", N_("Removed: %(what)s")), ("Changed: ", N_("Changed: %(what)s")))
LINE_FIELDS = (N_("frequency"), N_("symbol rate"), N_("system"), N_("modulation"), N_("bandwidth"), N_("constellation"),
	N_("code rate"), N_("guard interval"), N_("transmission mode"), N_("hierarchy"), N_("inversion"), N_("lines"))
_FIELD = re.compile(r"(?<!\S)(%s)(?!\S)" % "|".join(LINE_FIELDS))


def line_text(line):
	"""A line of a changes file in the language of the box; a line it does not know stays as it is."""
	for start, text in LINE_KINDS:
		if line.startswith(start):
			what = line[len(start):]
			if start == "Changed: ":
				what = _FIELD.sub(lambda m: _(m.group(1)), what)
			return _(text) % {"what": what.replace("(unknown)", "(%s)" % _("unknown"))}
	m = re.match(r"Removed from (\w+\.xml)\.$", line)
	if m:
		return _("Removed from %(file)s.") % {"file": m.group(1)}
	start, end = "Renamed (was ", ")."
	if line.startswith(start) and line.endswith(end):
		return _("Renamed (was %(name)s).") % {"name": line[len(start):-len(end)]}
	return line


def summary_text(c):
	"""The summary in the language of the box, built from the numbers; the English summary of changes.json only when
	it has no numbers (the first version of the repository)."""
	if c.get("replaces_image"):
		return _("replaces the satellites.xml that came with the box (%(satellites)d satellites, %(transponders)d transponders)") % c["replaces_image"]
	counts = c.get("counts")
	if counts is None and c["satellites"]:
		counts = {"satellites": len(c["satellites"]), "new_transponders": sum(s["added"] for s in c["satellites"]),
			"removed_transponders": sum(s["removed"] for s in c["satellites"]),
			"changed_transponders": sum(s["changed"] for s in c["satellites"]), "new_satellites": 0, "removed_satellites": 0}
	if counts is None:
		return c["summary"]
	if not any(counts.values()):
		return _("no changes")
	parts = []
	if counts["new_satellites"] or counts["removed_satellites"]:
		parts.append(_("satellites: %(new)d new, %(removed)d removed") % {"new": counts["new_satellites"], "removed": counts["removed_satellites"]})
	if counts["new_transponders"] or counts["removed_transponders"] or counts["changed_transponders"] or not parts:
		parts.append(ngettext("transponders: %(new)d new, %(removed)d removed, %(changed)d changed on %(satellites)d satellite",
			"transponders: %(new)d new, %(removed)d removed, %(changed)d changed on %(satellites)d satellites", counts["satellites"]) % {
			"new": counts["new_transponders"], "removed": counts["removed_transponders"],
			"changed": counts["changed_transponders"], "satellites": counts["satellites"]})
	return "; ".join(parts)


def summary_line(c):
	if not c:
		return ""
	text = summary_text(c)
	day = scanlogic.clock_day(c["generated"]) or c["generated"]
	return "%s (%s)" % (text, day) if day else text


def _about_the_list(c, text):
	"""The changes are those of the newest version of the list, for everyone: say so, because the lines above it are about
	this box. The first installation is about this box itself."""
	return text if c.get("replaces_image") else _("Newest version of the satellite list: %(changes)s") % {"changes": text}


def _nothing(c):
	return summary_text(c) in (_("no changes"), "No changes.")


def details(c):
	"""Lines for the screen and the phone page: one heading per satellite, then its lines."""
	if not c:
		return [_("Nothing is known about the changes of this version.")]
	out = [_about_the_list(c, summary_line(c)), ""]
	for s in c["satellites"]:
		counts = ", ".join(count_texts(s["added"], s["removed"], s["changed"]))
		out.append("%s%s" % (s["name"] or str(s["position"]), ": " + counts if counts else ""))
		out += ["  " + line_text(l) for l in s["lines"]]
	if c.get("not_listed"):
		out.append(_("and %(count)d more") % {"count": c["not_listed"]})
	return out


# cables.xml and terrestrial.xml: after an update the tool takes what changed from cables-changes.json /
# terrestrial-changes.json of the results branch (channel_lists_update.repository_changes, "from_repository", with the
# lines per network); without them it counts itself against the file enigma2 read before (network_changes). Both are
# kept in state.json ("cables", "terrestrial", "changes"). atsc.xml: the same (atsc-changes.json).
NETWORK_FILE_NAMES = {"cables": "cables.xml", "terrestrial": "terrestrial.xml", "atsc": "atsc.xml"}


def network_line(kind, entry):
	"""The "what's new" line of an installed cables.xml or terrestrial.xml (entry: its part of state.json), or ''."""
	entry = entry if isinstance(entry, dict) else {}
	c = entry.get("changes") if isinstance(entry.get("changes"), dict) else {}
	name = NETWORK_FILE_NAMES.get(kind, kind)
	if not entry.get("installed_sha") or not c:
		return ""
	if c.get("replaces_image"):
		return _("%(file)s replaces the file that came with the box (%(networks)d networks, %(transponders)d transponders)") % {
			"file": name, "networks": _count(entry.get("networks")), "transponders": _count(entry.get("transponders"))}
	added, removed, changed = _count(c.get("transponders_added")), _count(c.get("transponders_removed")), _count(c.get("transponders_changed"))
	if c.get("own_choice"):  # what came and went with the countries is no change of the list: not counted (network_changes)
		counts = ", ".join(count_texts(added, removed, changed))
		return _("%(file)s: the list now follows your choice of countries") % {"file": name} + ("; " + counts if counts else "")
	if not added and not removed and not changed:
		return ""
	line = ngettext("%(file)s: %(added)d transponder added, %(removed)d removed",
		"%(file)s: %(added)d transponders added, %(removed)d removed", added) % {"file": name, "added": added, "removed": removed}
	return ", ".join([line] + count_texts(changed=changed))


def network_details(state, kinds=None):
	"""network_lines with, under each, the networks and their lines from the repository (when it gave them)."""
	state = state if isinstance(state, dict) else {}
	out = []
	for kind in NETWORK_FILE_NAMES if kinds is None else kinds:
		entry = state.get(kind) if isinstance(state.get(kind), dict) else {}
		line = network_line(kind, entry)
		if not line:
			continue
		out.append(line)
		c = entry.get("changes") if isinstance(entry.get("changes"), dict) else {}
		for net in c.get("networks") if isinstance(c.get("networks"), list) else []:
			if isinstance(net, dict) and _text(net.get("name")):
				out.append("  " + _text(net.get("name")))
				out += ["    " + line_text(l) for l in _lines(net.get("lines"))[:MAX_LINES]]
		if _count(c.get("not_listed")):
			out.append("  " + _("and %(count)d more") % {"count": _count(c.get("not_listed"))})
	return out


def network_lines(state, kinds=None):
	"""The lines of network_line for the files of kinds (default: all) that have one."""
	state = state if isinstance(state, dict) else {}
	lines = [network_line(kind, state.get(kind)) for kind in (NETWORK_FILE_NAMES if kinds is None else kinds)]
	return [line for line in lines if line]


# What an update changed for the satellites, regions and providers of this box (channel_lists_update.own_changes), kept in
# state.json until it was told.
OWN_NOTE_ENTRIES = 3
OWN_NOTE_NAME = 36  # characters of a name on the note


def own_entries(state, untold=False):
	own = state.get("own_changes") if isinstance(state, dict) else None
	own = own if isinstance(own, dict) else {}
	return [e for kind in uploader.FILE_KINDS for e in own.get(kind) or [] if isinstance(e, dict) and not (untold and e.get("told"))]


def own_counts(entry):
	return ", ".join(count_texts(_count(entry.get("added")), _count(entry.get("removed")), _count(entry.get("changed"))))


# The channels that "Add new channels automatically" added (plugin.NewChannelsJob): state.json, "new_channels", "news".

def keep_channel_news(entry, found, now):
	"""Adds the result of a search to entry, the part "new_channels" of state.json. found: {"names", "moved"}. What the user
	was not told yet is added up."""
	names, moved = found["names"], found["moved"]
	if not names and not moved:
		return
	old = entry.get("news") or {}
	if old.get("told"):
		old = {}
	entry["news"] = {"time": int(now), "count": _count(old.get("count")) + len(names), "moved": _count(old.get("moved")) + moved,
		"names": (list(old.get("names") or []) + names)[:scanlogic.NEW_CHANNELS_NAMES], "told": False}


def channel_news(state, untold=False):
	"""The news of the added channels as saved, {} when there is none."""
	entry = state.get(uploader.NEW_CHANNELS) if isinstance(state, dict) else None
	news = entry.get("news") if isinstance(entry, dict) else None
	return news if isinstance(news, dict) and not (untold and news.get("told")) else {}


def channel_line(news):
	return _("Channels added: %(count)d") % {"count": _count(news.get("count"))} if _count(news.get("count")) else ""


def channel_details(state):
	"""The part of "What's new" about the added channels."""
	news = channel_news(state)
	out = [channel_line(news)] if channel_line(news) else []
	names = _lines(news.get("names"))
	out += ["  " + name for name in names]
	if out and _count(news.get("count")) > len(names):
		out.append("  " + _("and %(count)d more") % {"count": _count(news.get("count")) - len(names)})
	if _count(news.get("moved")):
		out.append(_("Transponders with a new frequency: %(count)d. Run a channel search for them.") % {"count": _count(news.get("moved"))})
	return out


def own_note(state):
	"""The text of the note after switching on; '' when there is nothing (new) for this box."""
	entries, added = own_entries(state, untold=True), channel_line(channel_news(state, untold=True))
	if not entries:
		return added
	lines = [_("Changed for your satellites and regions:")]
	lines += ["%s: %s" % (_text(e.get("short"), OWN_NOTE_NAME), own_counts(e)) for e in entries[:OWN_NOTE_ENTRIES]]
	if len(entries) > OWN_NOTE_ENTRIES:
		lines.append(_("and %(count)d more") % {"count": len(entries) - OWN_NOTE_ENTRIES})
	return "\n".join(lines + ([added] if added else []))


def own_details(state):
	"""The first part of "What's new": the same with the transponders."""
	out = []
	for e in own_entries(state):
		out.append("%s: %s" % (_text(e.get("name")) or _text(e.get("short")), own_counts(e)))
		out += ["  " + l for l in _lines(e.get("lines"))]
	return [_("Changed for your satellites and regions:")] + out if out else []


def whats_new_lines(state, c):
	"""satellites.xml in "What's new", on the TV and on the phone page: first this box, then the newest version of the list
	(c: changes.json). When something changed for this box, "no changes" in that version says nothing and only confuses."""
	added = channel_details(state)
	own = added + ([""] if added and own_entries(state) else []) + own_details(state)
	if own and (not c or _nothing(c)):
		return own
	return (own + [""] if own else []) + details(c)


def whats_new_networks(state, lines):
	"""lines (of satellites.xml) with those of the cables.xml, terrestrial.xml and atsc.xml that are installed below them,
	on the TV and on the phone page."""
	more = network_details(state, [kind for kind in NETWORK_FILE_NAMES if os.path.exists(uploader.network_target(kind))])
	return lines + ([""] if lines and lines[-1] and more else []) + more


def whats_new_news(state, c):
	"""The same in short, for the grey line of the screen Update lists -> list of texts."""
	own = ["%s: %s" % (e.get("short"), own_counts(e)) for e in own_entries(state)[:OWN_NOTE_ENTRIES]]
	own += [line for line in [channel_line(channel_news(state))] if line]
	return own if not c or (own and _nothing(c)) else own + [_about_the_list(c, summary_text(c))]


def save(c, path):
	uploader.write_atomic(path, json.dumps(c).encode("utf-8"))


def load(path):
	try:
		with open(path, "rb") as f:
			return parse(f.read(MAX_BYTES + 1))
	except OSError:
		return None
