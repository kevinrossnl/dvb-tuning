"""Translations of the plugin without external tools: find the texts (_(), N_(), ngettext()), write the .pot, merge the
.po files and compile them to .mo (the format of GNU gettext, read by Python's gettext module). Standard library only.

Used by scripts/release/i18n_extract.py and clients/enigma2/build_ipk.py.
"""
import ast
import os
import re
import struct

DOMAIN = "ChannelListsUpdate"
HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.join(HERE, "plugin", "ChannelListsUpdate")
LOCALE = os.path.join(PLUGIN, "locale")
POT = os.path.join(LOCALE, DOMAIN + ".pot")
SOURCES = ("plugin.py", "layout.py", "changes.py", "webconfig.py", "scanlogic.py", "selftest.py", "languagepack.py")
# The core translation (i18n.CORE_DOMAIN), in the package of the plugin for every language: the texts someone sees up to
# the choice to install the language pack, so the first question, the main screen of a new installation and the texts of
# the language pack itself. Their translations are in the .po file of the language, like all others; a text the first
# screen shows and that is missing here fails tests/clients/enigma2/test_language_packs.py.
CORE_DOMAIN = "ChannelListsUpdateCore"
CORE_CONSTANTS = {
	"layout.py": ("PLUGIN_DESCRIPTION", "ABOUT", "FIRST_QUESTION", "FIRST_YES", "FIRST_NO"),
	"languagepack.py": ("OFFER", "LABEL", "DESCRIPTION", "INSTALLING", "DONE", "FAILED"),
}
CORE_TEXTS = (
	"Update lists", "Contribute scans", "Test and report a problem", "Advanced", "Close", "Open", "Off", "On · weekly",
	"Keeps the satellite list (and the cable or terrestrial list if you have such a tuner) up to date. No account needed.",
	"Help make the list better for everyone: your receiver sends the transponders it receives to the project. Free GitHub account needed.",
	"Check that everything works, or make a report for an issue.",
	"Settings you hardly ever need.",
	"In use now: %(file)s", "the satellites.xml that came with the box", "own satellites.xml in /etc/enigma2",
	"community satellites.xml", "community satellites.xml, %(count)d satellites (%(when)s)",
	"No automatic update planned", "Not updated yet; next check: %(when)s", "Next automatic update: %(when)s",
)
# The messages of the command line tool that the plugin shows (Message(N_(...)) in channel_lists_update.py); the tool
# itself prints them in English.
TOOL = os.path.join(HERE, "..", "common", "channel_lists_update.py")
PLACEHOLDER = re.compile(r"%\([a-z_]+\)[sd]|%[sd]")


# --- finding the texts ------------------------------------------------------------------------------------------

def _string(node):
	if isinstance(node, ast.Constant) and isinstance(node.value, str):
		return node.value
	if isinstance(node, ast.JoinedStr):
		raise ValueError("an f-string can not be translated (line %d)" % node.lineno)
	return None


def extract(paths=None):
	"""-> ordered list of (msgid, msgid_plural or None, [references]) of every _(), N_() and ngettext() call."""
	found = {}
	order = []
	for path in paths or [os.path.join(PLUGIN, name) for name in SOURCES] + [TOOL]:
		with open(path, encoding="utf-8") as f:
			tree = ast.parse(f.read(), path)
		for node in ast.walk(tree):
			if not isinstance(node, ast.Call):
				continue
			name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
			if name in ("_", "N_") and node.args:
				msgid, plural = _string(node.args[0]), None
			elif name == "ngettext" and len(node.args) >= 2:
				msgid, plural = _string(node.args[0]), _string(node.args[1])
			else:
				continue
			if msgid is None:
				continue
			ref = "%s:%d" % (os.path.basename(path), node.lineno)
			key = (msgid, plural)
			if key not in found:
				found[key] = []
				order.append(key)
			found[key].append(ref)
	return [(m, p, sorted(found[(m, p)], key=lambda r: (r.split(":")[0], int(r.split(":")[1])))) for m, p in order]


# --- .po files ---------------------------------------------------------------------------------------------------

def _quote(text):
	text = text.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\n", "\\n")
	return '"%s"' % text


def _unquote(text):
	text = text.strip()
	if not (text.startswith('"') and text.endswith('"')):
		raise ValueError("not a quoted string: %r" % text)
	out, i, s = [], 0, text[1:-1]
	while i < len(s):
		c = s[i]
		if c == "\\" and i + 1 < len(s):
			n = s[i + 1]
			out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(n, "\\" + n))
			i += 2
		else:
			out.append(c)
			i += 1
	return "".join(out)


def parse_po(text):
	"""-> list of entries: dict(msgid, msgid_plural, msgstr (str) or msgstrs (list), flags (set), comments (list))."""
	entries = []
	cur = None
	field = None

	def flush():
		if cur is not None and (cur.get("msgid") is not None):
			entries.append(cur)

	for raw in text.splitlines():
		line = raw.strip()
		if not line:
			flush()
			cur, field = None, None
			continue
		if cur is None:
			cur = {"msgid": None, "msgid_plural": None, "msgstr": None, "msgstrs": {}, "flags": set(), "comments": []}
		if line.startswith("#,"):
			cur["flags"] |= {f.strip() for f in line[2:].split(",") if f.strip()}
		elif line.startswith("#"):
			cur["comments"].append(raw)
		elif line.startswith("msgid_plural "):
			cur["msgid_plural"], field = _unquote(line[13:]), ("msgid_plural",)
		elif line.startswith("msgid "):
			if cur.get("msgid") is not None:  # two entries without a blank line
				flush()
				cur = {"msgid": None, "msgid_plural": None, "msgstr": None, "msgstrs": {}, "flags": set(), "comments": []}
			cur["msgid"], field = _unquote(line[6:]), ("msgid",)
		elif line.startswith("msgstr["):
			m = re.match(r"msgstr\[(\d+)\]\s+(.*)$", line)  # NOSONAR - polynomial at worst; one short line or text of the box itself
			cur["msgstrs"][int(m.group(1))] = _unquote(m.group(2))
			field = ("msgstrs", int(m.group(1)))
		elif line.startswith("msgstr "):
			cur["msgstr"], field = _unquote(line[7:]), ("msgstr",)
		elif line.startswith('"') and field:
			if field[0] == "msgstrs":
				cur["msgstrs"][field[1]] += _unquote(line)
			else:
				cur[field[0]] += _unquote(line)
		else:
			raise ValueError("cannot read line: %r" % raw)
	flush()
	return entries


def header(entries):
	"""The header of a .po file as a dict."""
	for e in entries:
		if e["msgid"] == "":
			out = {}
			for line in (e["msgstr"] or "").split("\n"):
				if ":" in line:
					k, v = line.split(":", 1)
					out[k.strip()] = v.strip()
			return out
	return {}


def _lines(keyword, text):
	if "\n" in text[:-1] or len(text) > 70:
		parts = re.findall(r".*?(?:\n|$)", text)
		parts = [p for p in parts if p]
		chunks = []
		for p in parts:
			while len(p) > 70:
				cut = p.rfind(" ", 0, 70) + 1 or 70
				chunks.append(p[:cut])
				p = p[cut:]
			chunks.append(p)
		return ['%s ""' % keyword] + [_quote(c) for c in chunks]
	return ["%s %s" % (keyword, _quote(text))]


def format_po(entries):
	out = []
	for e in entries:
		block = list(e.get("comments") or [])
		if e.get("flags"):
			block.append("#, " + ", ".join(sorted(e["flags"])))
		block += _lines("msgid", e["msgid"])
		if e.get("msgid_plural") is not None:
			block += _lines("msgid_plural", e["msgid_plural"])
			for i in sorted(e["msgstrs"]):
				block += _lines("msgstr[%d]" % i, e["msgstrs"][i])
		else:
			block += _lines("msgstr", e.get("msgstr") or "")
		out.append("\n".join(block))
	return "\n\n".join(out) + "\n"


def pot_entries(found):
	head = {"msgid": "", "msgid_plural": None, "msgstr": "Project-Id-Version: Channel Lists Update\nMIME-Version: 1.0\n"
		"Content-Type: text/plain; charset=UTF-8\nContent-Transfer-Encoding: 8bit\n", "msgstrs": {}, "flags": set(), "comments": []}
	out = [head]
	for msgid, plural, refs in found:
		e = {"msgid": msgid, "msgid_plural": plural, "msgstr": "", "msgstrs": {0: "", 1: ""} if plural else {}, "flags": set(),
			"comments": ["#: " + " ".join(refs)]}
		if PLACEHOLDER.search(msgid):
			e["flags"].add("python-format")
		out.append(e)
	return out


def merge(po_entries, found, nplurals):
	"""The .po entries brought in line with the texts found: new texts are added (empty), texts that are gone are
	removed, references are renewed. Translations of unchanged texts are kept."""
	head = [e for e in po_entries if e["msgid"] == ""]
	old = {(e["msgid"], e.get("msgid_plural")): e for e in po_entries if e["msgid"] != ""}
	out = head[:1]
	for msgid, plural, refs in found:
		e = old.get((msgid, plural))
		if e is None:
			e = {"msgid": msgid, "msgid_plural": plural, "msgstr": "", "msgstrs": {i: "" for i in range(nplurals)} if plural else {},
				"flags": set(), "comments": []}
		e = dict(e, comments=[c for c in e.get("comments", []) if not c.startswith("#:")] + ["#: " + " ".join(refs)])
		if PLACEHOLDER.search(msgid):
			e["flags"] = set(e.get("flags") or ()) | {"python-format"}
		out.append(e)
	return out


def core_msgids():
	"""The texts of the core translation: CORE_TEXTS and the constants (NAME = N_("...")) of CORE_CONSTANTS."""
	out = set(CORE_TEXTS)
	for name, constants in CORE_CONSTANTS.items():
		with open(os.path.join(PLUGIN, name), encoding="utf-8") as f:
			tree = ast.parse(f.read(), name)
		texts = {t.id: _string(n.value.args[0]) for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
			and getattr(n.value.func, "id", "") == "N_" for t in n.targets if isinstance(t, ast.Name)}
		out |= {texts[c] for c in constants}
	return out


def core_entries(entries):
	"""The entries of a .po file that make up its core translation (with the header)."""
	wanted = core_msgids() | {""}
	return [e for e in entries if e["msgid"] in wanted]


# --- .mo files ---------------------------------------------------------------------------------------------------

def compile_mo(entries):
	"""-> the .mo bytes of the translated entries (fuzzy and empty ones are left out; the header is always included)."""
	pairs = {}
	for e in entries:
		if "fuzzy" in e.get("flags", ()) and e["msgid"] != "":
			continue
		if e.get("msgid_plural") is not None:
			strs = [e["msgstrs"][i] for i in sorted(e["msgstrs"])]
			if not all(strs):
				continue
			pairs[e["msgid"] + "\0" + e["msgid_plural"]] = "\0".join(strs)
		elif e.get("msgstr") or e["msgid"] == "":
			pairs[e["msgid"]] = e.get("msgstr") or ""
	keys = sorted(pairs, key=lambda k: k.encode("utf-8"))
	ids = b"".join(k.encode("utf-8") + b"\0" for k in keys)
	strs = b"".join(pairs[k].encode("utf-8") + b"\0" for k in keys)
	n = len(keys)
	key_start = 7 * 4 + 16 * n
	value_start = key_start + len(ids)
	koffsets, voffsets = [], []
	pos = 0
	for k in keys:
		b = k.encode("utf-8")
		koffsets += [len(b), key_start + pos]
		pos += len(b) + 1
	pos = 0
	for k in keys:
		b = pairs[k].encode("utf-8")
		voffsets += [len(b), value_start + pos]
		pos += len(b) + 1
	out = struct.pack("Iiiiiii", 0x950412de, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
	out += struct.pack("%di" % (2 * n), *koffsets) + struct.pack("%di" % (2 * n), *voffsets)
	return out + ids + strs


def languages(locale_dir=LOCALE):
	"""The languages that have a .po file."""
	if not os.path.isdir(locale_dir):
		return []
	return sorted(name for name in os.listdir(locale_dir)
		if os.path.exists(os.path.join(locale_dir, name, "LC_MESSAGES", DOMAIN + ".po")))


def po_path(lang, locale_dir=LOCALE):
	return os.path.join(locale_dir, lang, "LC_MESSAGES", DOMAIN + ".po")


def nplurals(head):
	m = re.search(r"nplurals\s*=\s*(\d+)", head.get("Plural-Forms", ""))
	return int(m.group(1)) if m else 2
