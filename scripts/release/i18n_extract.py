#!/usr/bin/env python3
"""Finds the translatable texts of the plugin and updates the translation files.

	python3 scripts/release/i18n_extract.py

Writes clients/enigma2/plugin/ChannelListsUpdate/locale/ChannelListsUpdate.pot and brings every
locale/<language>/LC_MESSAGES/ChannelListsUpdate.po in line with it: new texts are added with an empty translation,
texts that are gone are removed, existing translations are kept. Then translate the empty ones and open a pull request.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "clients", "enigma2"))
import po_tools  # noqa: E402


def main():
	found = po_tools.extract()
	os.makedirs(po_tools.LOCALE, exist_ok=True)
	with open(po_tools.POT, "w", encoding="utf-8") as f:
		f.write(po_tools.format_po(po_tools.pot_entries(found)))
	print("%d texts in %s" % (len(found), os.path.relpath(po_tools.POT)))
	for lang in po_tools.languages():
		path = po_tools.po_path(lang)
		with open(path, encoding="utf-8") as f:
			entries = po_tools.parse_po(f.read())
		merged = po_tools.merge(entries, found, po_tools.nplurals(po_tools.header(entries)))
		with open(path, "w", encoding="utf-8") as f:
			f.write(po_tools.format_po(merged))
		empty = sum(1 for e in merged[1:] if not (e.get("msgstr") or all(e.get("msgstrs", {}).values()) and e.get("msgstrs")))
		print("%s: %d untranslated" % (lang, empty))
	return 0


if __name__ == "__main__":
	sys.exit(main())
