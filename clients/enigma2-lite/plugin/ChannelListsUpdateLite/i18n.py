# -*- coding: utf-8 -*-
"""Translations of Channel Lists Update Lite: gettext domain "ChannelListsUpdateLite", files in
locale/<language>/LC_MESSAGES/ (compiled from the .po files when the package is built), as in the full plugin.

_() follows the language of enigma2 (Components.Language); a text without a translation stays English, and a few
standard words (Cancel, Yes, No, ...) then fall back to enigma2's own translation. Python 2.7 and 3: under Python 2
the texts are UTF-8 byte strings, as enigma2 expects there.
"""
from __future__ import absolute_import, division, print_function

import gettext
import os

try:
	import __builtin__ as builtins  # Python 2
except ImportError:
	import builtins

DOMAIN = "ChannelListsUpdateLite"
LOCALE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale")
ENIGMA2_WORDS = ("Cancel", "Close", "OK", "Yes", "No")

_state = {"translation": None, "loaded": False}


def enigma2_language():
	"""The language code of enigma2, e.g. "nl_NL", or None outside enigma2."""
	try:
		from Components.Language import language
		return language.getLanguage()
	except Exception:
		return None


def candidates(code):
	""""nl_NL" -> ["nl_NL", "nl"]."""
	if not code:
		return []
	code = str(code).split(".")[0].replace("-", "_")
	out = [code]
	if "_" in code:
		out.append(code.split("_")[0])
	return out


def set_language(code, locale_dir=None):
	"""Loads the translation for code (None or an unknown language: English); True when there is one."""
	translation = None
	for name in candidates(code):
		path = os.path.join(locale_dir or LOCALE_DIR, name, "LC_MESSAGES", DOMAIN + ".mo")
		if os.path.exists(path):
			try:
				with open(path, "rb") as f:
					translation = gettext.GNUTranslations(f)
				break
			except (IOError, OSError, ValueError):
				translation = None
	_state.update(translation=translation, loaded=True)
	return translation is not None


def _enigma2(text):
	try:
		return gettext.dgettext("enigma2", text)
	except Exception:
		return text


def _(text):
	if not _state["loaded"]:
		set_language(enigma2_language())
	t = _state["translation"]
	if t is not None:
		out = t.gettext(text)
		if out != text:
			return out
	if text in ENIGMA2_WORDS:
		return _enigma2(text)
	return text


def image_text(text):
	"""text as the screens of the image show it: through the _() that enigma2 gives all its modules."""
	return getattr(builtins, "_", lambda same: same)(text)


def follow_enigma2(then=None):
	"""Reloads the translation when the language of enigma2 changes; then(): what to translate again afterwards (the
	description in the plugin menu)."""
	_state["then"] = then
	try:
		from Components.Language import language
		language.addCallback(language_changed)
	except Exception:
		pass


def language_changed():
	set_language(enigma2_language())
	if _state.get("then"):
		_state["then"]()
