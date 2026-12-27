"""The description in the plugin browser is short enough for one line (OpenPLi cut the long one off) in every
language; the long text is on the help of the main screen (HELP key)."""
import ast
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")
sys.path.insert(0, os.path.join(ROOT, "clients", "enigma2"))

import po_tools  # noqa: E402

LONG = ("Keep satellites.xml, cables.xml and terrestrial.xml up to date; optionally contribute what this receiver "
	"finds")
MAX_ENGLISH = 64
MAX_TRANSLATED = 80


def source(name):
	with open(os.path.join(PLUGIN, name), encoding="utf-8") as f:
		return f.read()


def browser_description():
	"""The text of description=... of the plugin menu entry: a literal in _() or a name of layout.py in _()."""
	tree = ast.parse(source("plugin.py"))
	layout_tree = ast.parse(source("layout.py"))
	names = {t.id: n.value.args[0].value for n in layout_tree.body if isinstance(n, ast.Assign)
		for t in n.targets if isinstance(t, ast.Name) and isinstance(n.value, ast.Call)
		and getattr(n.value.func, "id", "") == "N_"}
	for node in ast.walk(tree):
		if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "PluginDescriptor":
			for kw in node.keywords:
				if kw.arg == "description":
					arg = kw.value.args[0]
					if isinstance(arg, ast.Constant):
						return arg.value
					return names[arg.attr]
	raise AssertionError("no description")


def test_the_english_description_fits_one_line():
	text = browser_description()
	assert len(text) <= MAX_ENGLISH, text


@pytest.mark.parametrize("lang", po_tools.languages())
def test_every_translation_of_the_description_fits_and_is_there(lang):
	text = browser_description()
	with open(po_tools.po_path(lang), encoding="utf-8") as f:
		entries = {e["msgid"]: e["msgstr"] for e in po_tools.parse_po(f.read())}
	assert entries.get(text), "%s: no translation of the description" % lang
	assert len(entries[text]) <= MAX_TRANSLATED, entries[text]


def test_the_long_text_is_on_the_help_of_the_main_screen():
	plugin = source("plugin.py")
	main = plugin[plugin.index("class MainScreen("):]
	main = main[:main.index("\nclass ")]
	assert '"HelpActions"' in main and "layout.ABOUT" in main
	assert 'ABOUT = N_("%s' % LONG[:40] in source("layout.py")
