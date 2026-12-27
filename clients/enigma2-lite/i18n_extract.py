#!/usr/bin/env python3
"""Translations of Channel Lists Update Lite, the same way as the full plugin (clients/enigma2/po_tools.py): find the
texts of _() in the plugin, write the .pot and bring every .po in line with it. The .mo files are compiled by
build_ipk.py, not kept in git.

	python3 clients/enigma2-lite/i18n_extract.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, "enigma2"))
import po_tools  # noqa: E402

DOMAIN = "ChannelListsUpdateLite"
PLUGIN = os.path.join(HERE, "plugin", DOMAIN)
LOCALE = os.path.join(PLUGIN, "locale")
POT = os.path.join(LOCALE, DOMAIN + ".pot")
SOURCES = ("plugin.py",)


def found():
	return po_tools.extract([os.path.join(PLUGIN, name) for name in SOURCES])


def languages():
	"""The languages that have a .po file."""
	return sorted(name for name in os.listdir(LOCALE) if os.path.exists(po_path(name)))


def po_path(lang):
	return os.path.join(LOCALE, lang, "LC_MESSAGES", DOMAIN + ".po")


def pot_text(texts=None):
	entries = po_tools.pot_entries(found() if texts is None else texts)
	entries[0] = dict(entries[0], msgstr=entries[0]["msgstr"].replace("Channel Lists Update", "Channel Lists Update Lite"))
	return po_tools.format_po(entries)


def merged_po(lang, texts=None):
	with open(po_path(lang), encoding="utf-8") as f:
		entries = po_tools.parse_po(f.read())
	texts = found() if texts is None else texts
	return po_tools.format_po(po_tools.merge(entries, texts, po_tools.nplurals(po_tools.header(entries))))


def compiled(lang):
	"""The .mo bytes of a language."""
	with open(po_path(lang), encoding="utf-8") as f:
		return po_tools.compile_mo(po_tools.parse_po(f.read()))


def main():
	texts = found()
	with open(POT, "w", encoding="utf-8") as f:
		f.write(pot_text(texts))
	print("%d texts in %s" % (len(texts), os.path.relpath(POT)))
	for lang in languages():
		text = merged_po(lang, texts)
		with open(po_path(lang), "w", encoding="utf-8") as f:
			f.write(text)
		print("merged %s" % os.path.relpath(po_path(lang)))


if __name__ == "__main__":
	main()
