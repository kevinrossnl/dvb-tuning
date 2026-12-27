"""All 45 languages stay, marked as a machine translation in the plugin (TV and phone page) and in the docs; Dutch
was checked by hand and English is the source."""
import importlib
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RECEIVER = os.path.join(ROOT, "clients", "common")
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")
sys.path.insert(0, RECEIVER)
sys.path.insert(0, PLUGIN)

import po_tools  # noqa: E402
import i18n  # noqa: E402
import layout  # noqa: E402

from test_screen_names import Widget, openatv7  # noqa: E402,F401  (openatv7 is a fixture)


def mo_dir(tmp_path, lang):
	path = tmp_path / lang / "LC_MESSAGES"
	path.mkdir(parents=True)
	with open(po_tools.po_path(lang), encoding="utf-8") as f:
		(path / (po_tools.DOMAIN + ".mo")).write_bytes(po_tools.compile_mo(po_tools.parse_po(f.read())))
	return str(tmp_path)


@pytest.fixture(autouse=True)
def english_afterwards():
	yield
	i18n.set_language(None)


@pytest.mark.parametrize("lang", [l for l in po_tools.languages() if l != "nl"])
def test_a_machine_translation_says_so(lang, tmp_path):
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	assert i18n.machine_translated()
	note = layout.translation_note()
	assert note and note != layout.MACHINE_TRANSLATION  # in the language itself


@pytest.mark.parametrize("code", ["nl", "nl_NL", None, "en", "en_GB"])
def test_english_and_dutch_have_no_note(code, tmp_path):
	i18n.set_language(code, mo_dir(tmp_path, "nl"))
	assert not i18n.machine_translated() and layout.translation_note() == ""


def test_the_note_is_on_the_test_screen(openatv7, monkeypatch):  # noqa: F811
	class Scroll(Widget):
		pageUp = pageDown = None
	monkeypatch.setattr(openatv7, "ScrollLabel", Scroll)
	for note in ("", "translated by a machine"):
		monkeypatch.setattr(openatv7.layout, "translation_note", lambda note=note: note)
		text = openatv7.TestScreen(None, openatv7.Settings())["text"].getText()
		assert text and text.endswith("\n\n" + note) is bool(note)


def test_the_note_is_on_the_phone_page(tmp_path):
	webconfig = importlib.import_module("webconfig")
	i18n.set_language("de", mo_dir(tmp_path, "de"))
	html = webconfig.form_html(webconfig.load_settings("/nonexistent")[0], {}, [], "", False)
	assert layout.translation_note() in html
	i18n.set_language(None)
	assert layout.MACHINE_TRANSLATION not in webconfig.form_html(webconfig.load_settings("/nonexistent")[0], {}, [], "", False)


def test_the_docs_name_the_machine_translation():
	readme = open(os.path.join(ROOT, "docs", "plugin", "languages.md"), encoding="utf-8").read()
	guide = open(os.path.join(ROOT, "docs", "users", "faq.md"), encoding="utf-8").read()
	assert "machine translation" in readme and "machine translation" in guide
