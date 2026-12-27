"""Translations of the plugin: gettext domain "ChannelListsUpdate", files in locale/<language>/LC_MESSAGES/.

The package of the plugin has that full translation for a few languages only; the others are in a language pack each
(languagepack.py). The domain "ChannelListsUpdateCore" is always there for every language: the first screen and the
question about the language pack. Looked up in this order: full, core, English.

_() follows the language of enigma2 (Components.Language). A text without a translation of the plugin stays English;
only a few standard words (Cancel, Save, ...) then fall back to enigma2's own translation, so that the buttons look like
the rest of the image. Log lines, the command line and the issue report stay English on purpose.
"""
import gettext
import os
import struct

DOMAIN = "ChannelListsUpdate"
CORE_DOMAIN = "ChannelListsUpdateCore"
LOCALE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locale")
# Words that every image translates itself; used when the plugin has no translation for the language.
ENIGMA2_WORDS = ("Cancel", "Save", "Close", "OK", "Yes", "No")
# Languages whose translation a person checked; the others are a machine translation and say so.
CHECKED = ("nl",)

_state = {"language": None, "translation": None, "loaded": False, "folder": None,
	"core": None, "core_folder": None}


def enigma2_language():
	"""The language code of enigma2, e.g. "nl_NL", or None outside enigma2."""
	try:
		from Components.Language import language
		return language.getLanguage()
	except Exception:
		return None


# languages that share a translation with another code
ALIASES = {"zh_TW": "zh_HK", "zh_MO": "zh_HK", "zh_SG": "zh_CN", "zh": "zh_CN"}


def candidates(code):
	"""Folder names to try for a language code: "nl_NL" -> ["nl_NL", "nl"]; "zh_TW" -> ["zh_TW", "zh_HK", "zh", "zh_CN"]."""
	if not code:
		return []
	code = str(code).split(".")[0].replace("-", "_")
	out = [code]
	if "_" in code:
		out.append(code.split("_")[0])
	for name in list(out):
		if name in ALIASES:
			out.insert(out.index(name) + 1, ALIASES[name])
	return out


def _load(code, domain, locale_dir):
	"""(translation, folder name) of a domain for a language code, or (None, None)."""
	for name in candidates(code):
		path = os.path.join(locale_dir, name, "LC_MESSAGES", domain + ".mo")
		if os.path.exists(path):
			try:
				with open(path, "rb") as f:
					return gettext.GNUTranslations(f), name
			except (OSError, ValueError, struct.error):  # damaged: as if it is not there
				pass
	return None, None


def set_language(code, locale_dir=None):
	"""Loads the translations of the plugin for code (None or an unknown language: English). -> whether there is a full
	translation."""
	locale_dir = locale_dir or LOCALE_DIR
	translation, folder = _load(code, DOMAIN, locale_dir)
	core, core_folder = _load(code, CORE_DOMAIN, locale_dir)
	_state.update(language=code, translation=translation, loaded=True, folder=folder, core=core, core_folder=core_folder)
	return translation is not None


def missing_pack():
	"""The language (its folder name) of which only the core translation is installed, so a language pack exists; None
	when the full translation is there, or for a language the plugin is not translated into."""
	_ensure()
	return _state["core_folder"] if _state["translation"] is None else None


def has_translation(folder, locale_dir=None):
	"""Whether the full translation of a language can be read, from the file (also right after its installation)."""
	path = os.path.join(locale_dir or LOCALE_DIR, folder, "LC_MESSAGES", DOMAIN + ".mo")
	try:
		with open(path, "rb") as f:
			gettext.GNUTranslations(f)
		return True
	except (OSError, ValueError, struct.error):
		return False


def machine_translated():
	"""True when the texts are shown in a language no person checked (a machine translation)."""
	_ensure()
	folder = _state["folder"]
	return _state["translation"] is not None and bool(folder) and folder.split("_")[0] not in CHECKED


def _ensure():
	if not _state["loaded"]:
		set_language(enigma2_language())


def _enigma2(text):
	try:
		return gettext.dgettext("enigma2", text)
	except Exception:
		return text


def _(text):
	_ensure()
	for t in (_state["translation"], _state["core"]):
		if t is not None:
			out = t.gettext(text)
			if out != text:
				return out
	if text in ENIGMA2_WORDS:
		return _enigma2(text)
	return text


def country_name(name):
	"""The English name of a country (countries.COUNTRIES) in the language of the box: the plugin's own translation,
	else for a language with its own names (countries.OWN_NAMES, checked by hand) that name, or the English one when the
	list has none (it holds only names that differ); else enigma2's (most images translate country names, many only
	part of them), else English. The own names come before the image's: OpenATV's Dutch translation has errors and
	gives the Solomon Islands the name of the Cayman Islands, and the country is public in an upload."""
	_ensure()
	t = _state["translation"]
	if t is not None:
		out = t.gettext(name)
		if out != name:
			return out
	try:
		from . import countries
	except ImportError:
		import countries
	languages = candidates(_state["language"])
	if countries.has_own_names(languages):
		return countries.own_name(name, languages) or name
	out = _enigma2(name)
	return out if out != name else name


def ngettext(singular, plural, n):
	_ensure()
	t = _state["translation"]
	if t is not None:
		return t.ngettext(singular, plural, n)
	return singular if n == 1 else plural


def N_(text):
	"""Marks a text for translation where it is defined; it is translated with _() where it is shown."""
	return text


def follow_enigma2(then=lambda: None):
	"""Reloads the translation when the language of enigma2 changes; then(): what else follows the language."""
	try:
		from Components.Language import language
		language.addCallback(lambda: (set_language(enigma2_language()), then()))
	except Exception:
		pass
