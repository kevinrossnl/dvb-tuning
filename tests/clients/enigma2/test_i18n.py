"""Translations of the plugin: the .pot covers every text, every .po is complete and correct, the .mo files work and
are in the package, and the setup screens stay short in every language."""
import gettext
import importlib
import io
import os
import re
import sys
import tarfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RECEIVER = os.path.join(ROOT, "clients", "common")
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")
sys.path.insert(0, RECEIVER)
sys.path.insert(0, PLUGIN)

import po_tools  # noqa: E402
import i18n  # noqa: E402
import layout  # noqa: E402

LANGUAGES = po_tools.languages()
MAX_ROW = 60  # characters of a field/action line on the TV, after filling in the longest value
# Plural-Forms per language (gettext / CLDR); languages not listed use the common rule n != 1.
PLURALS = {
	"ar": 6, "cs": 3, "sk": 3, "ru": 3, "uk": 3, "sr": 3, "hr": 3, "pl": 3, "lt": 3, "lv": 3, "ro": 3, "sl": 4,
	"th": 1, "vi": 1, "id": 1, "zh_CN": 1, "zh_HK": 1,
}
# the languages enigma2 images (OpenATV, OpenPLi, OpenViX) offer, without English
ENIGMA2 = ("ar bg ca cs da de el es et fa fi fr fy gl he hr hu id is it ku lt lv mk nb nl nn no pl pt pt_BR ro ru sk sl "
	"sq sr sv ta th tr uk vi zh_CN zh_HK").split()


def pot():
	with open(po_tools.POT, encoding="utf-8") as f:
		return po_tools.parse_po(f.read())


def po(lang):
	with open(po_tools.po_path(lang), encoding="utf-8") as f:
		return po_tools.parse_po(f.read())


def mo_dir(tmp_path, lang):
	path = tmp_path / lang / "LC_MESSAGES"
	path.mkdir(parents=True)
	(path / (po_tools.DOMAIN + ".mo")).write_bytes(po_tools.compile_mo(po(lang)))
	return str(tmp_path)


@pytest.fixture(autouse=True)
def english_afterwards():
	yield
	i18n.set_language(None)


def test_pot_has_every_text_of_the_sources():
	found = {(m, p) for m, p, _refs in po_tools.extract()}
	in_pot = {(e["msgid"], e["msgid_plural"]) for e in pot() if e["msgid"]}
	assert found == in_pot, "run scripts/release/i18n_extract.py"
	assert len(found) > 150


def test_extract_finds_the_marked_texts(tmp_path):
	src = tmp_path / "x.py"
	src.write_text('a = _("One")\nb = N_("Two")\nc = ngettext("%(n)d box", "%(n)d boxes", n)\nd = other("No")\n')
	texts = {(m, p) for m, p, _r in po_tools.extract([str(src)])}
	assert texts == {("One", None), ("Two", None), ("%(n)d box", "%(n)d boxes")}


def test_extract_refuses_an_f_string(tmp_path):
	src = tmp_path / "x.py"
	src.write_text('x = 1\na = _(f"value {x}")\n')
	with pytest.raises(ValueError):
		po_tools.extract([str(src)])


def test_all_enigma2_languages_are_there():
	assert sorted(ENIGMA2) == LANGUAGES


@pytest.mark.parametrize("lang", LANGUAGES)
def test_po_is_complete_and_correct(lang):
	entries = po(lang)
	head = po_tools.header(entries)
	assert head["Language"] == lang
	assert head["Content-Type"] == "text/plain; charset=UTF-8"
	n = po_tools.nplurals(head)
	assert n == PLURALS.get(lang, 2)
	assert re.fullmatch(r"nplurals=\d; plural=.+;", head["Plural-Forms"])
	assert any("please review" in c for e in entries if e["msgid"] == "" for c in e["comments"])
	ids = {e["msgid"]: e for e in entries if e["msgid"]}
	assert set(ids) == {e["msgid"] for e in pot() if e["msgid"]}
	for msgid, e in ids.items():
		assert "fuzzy" not in e["flags"], msgid
		strs = [e["msgstrs"][i] for i in range(n)] if e["msgid_plural"] else [e["msgstr"]]
		for text in strs:
			assert text.strip(), msgid
			assert sorted(po_tools.PLACEHOLDER.findall(text)) == sorted(po_tools.PLACEHOLDER.findall(msgid)), (msgid, text)
			assert text.count("\n") == msgid.count("\n"), msgid
			if msgid.endswith(" "):  # a prefix that text is appended to
				assert text.endswith((" ", "：")), (msgid, text)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_mo_roundtrip(lang, tmp_path):
	entries = po(lang)
	with open(os.path.join(mo_dir(tmp_path, lang), lang, "LC_MESSAGES", po_tools.DOMAIN + ".mo"), "rb") as f:
		t = gettext.GNUTranslations(f)
	for e in entries:
		if e["msgid"] and not e["msgid_plural"]:
			assert t.gettext(e["msgid"]) == e["msgstr"]
	assert t.info()["language"] == lang
	plural = gettext.c2py(po_tools.header(entries)["Plural-Forms"].split("plural=")[1].rstrip(";"))
	assert {plural(n) for n in range(200)} == set(range(po_tools.nplurals(po_tools.header(entries))))


def test_compile_skips_fuzzy_and_empty(tmp_path):
	entries = [{"msgid": "", "msgid_plural": None, "msgstr": "Content-Type: text/plain; charset=UTF-8\n", "msgstrs": {}, "flags": set(), "comments": []},
		{"msgid": "A", "msgid_plural": None, "msgstr": "B", "msgstrs": {}, "flags": set(), "comments": []},
		{"msgid": "C", "msgid_plural": None, "msgstr": "D", "msgstrs": {}, "flags": {"fuzzy"}, "comments": []},
		{"msgid": "E", "msgid_plural": None, "msgstr": "", "msgstrs": {}, "flags": set(), "comments": []}]
	t = gettext.GNUTranslations(io.BytesIO(po_tools.compile_mo(entries)))
	assert (t.gettext("A"), t.gettext("C"), t.gettext("E")) == ("B", "C", "E")


def test_merge_keeps_translations_and_adds_new_texts():
	old = [{"msgid": "", "msgid_plural": None, "msgstr": "Language: xx\n", "msgstrs": {}, "flags": set(), "comments": []},
		{"msgid": "Keep", "msgid_plural": None, "msgstr": "Behalten", "msgstrs": {}, "flags": set(), "comments": ["#: a.py:1"]},
		{"msgid": "Gone", "msgid_plural": None, "msgstr": "Weg", "msgstrs": {}, "flags": set(), "comments": []}]
	out = po_tools.merge(old, [("Keep", None, ["b.py:2"]), ("New %(n)s", None, ["b.py:3"])], 2)
	assert [(e["msgid"], e["msgstr"]) for e in out] == [("", "Language: xx\n"), ("Keep", "Behalten"), ("New %(n)s", "")]
	assert out[1]["comments"] == ["#: b.py:2"] and "python-format" in out[2]["flags"]
	assert po_tools.parse_po(po_tools.format_po(out))[1]["msgstr"] == "Behalten"


def test_language_choice_and_fallback(tmp_path):
	d = mo_dir(tmp_path, "de")
	assert i18n.set_language("de_DE", d)
	assert i18n._("Close") == "Schließen"
	assert not i18n.set_language("xx_YY", d)
	assert i18n._("Close") == "Close"
	assert not i18n.set_language(None, d)
	assert i18n._("Settings saved from the phone (%(time)s).") % {"time": "12:00"} == "Settings saved from the phone (12:00)."
	assert i18n.candidates("zh_TW")[:2] == ["zh_TW", "zh_HK"]
	assert i18n.candidates("nl_NL.UTF-8") == ["nl_NL", "nl"]


def test_the_installed_tree_finds_its_mo(tmp_path):
	"""build_ipk lays the .mo out the way i18n looks for it."""
	build = importlib.import_module("build_ipk")
	files = {name: data for name, data, _mode in build.locale_files()}
	prefix = build.TARGET + "/locale/"
	for name, data in files.items():
		if data is not None:
			target = tmp_path / name[len(prefix):]
			target.parent.mkdir(parents=True, exist_ok=True)
			target.write_bytes(data)
	assert i18n.set_language("nl_NL", str(tmp_path))
	assert i18n._("Close") == "Sluiten"


def test_package_contains_a_core_mo_per_language(tmp_path):
	build = importlib.import_module("build_ipk")
	data = open(build.build(str(tmp_path), version="1.0"), "rb").read()
	start = data.index(b"data.tar.gz")
	size = int(data[start + 48:start + 58].decode().strip())
	tar = tarfile.open(fileobj=io.BytesIO(data[start + 60:start + 60 + size]))
	names = tar.getnames()
	base = "./" + build.TARGET + "/locale/"
	for lang in LANGUAGES:
		assert base + lang + "/LC_MESSAGES/ChannelListsUpdateCore.mo" in names
	assert not [n for n in names if n.endswith((".po", ".pot"))]


def rendered_rows(lang, tmp_path):
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	summary = i18n.ngettext("%(count)d added", "%(count)d added", 12) % {"count": 12} + ", " + i18n.ngettext("%(count)d changed", "%(count)d changed", 3) % {"count": 3}
	out = set()
	for contribute in (False, True):
		for signin in (False, True):
			for mode in ("pr", "direct"):
				for sched in ("off", "weekly", "daily"):
					v = dict(contribute=contribute, github_signin=signin, mode=mode, token_set=True, sat_schedule=sched,
						scan_schedule=sched, source="scan", previous_exists=True, ours_exists=True, satellites=[], web=True,
						whats_new=summary, tuners={"satellite", "cable", "terrestrial"}, share_cable=True, share_terrestrial=True)
					for screen in ("main", "satellites", "contribute", "scan", "test"):
						out |= {label for kind, _key, label in layout.rows(screen, v) if kind != "header"}
	return out


@pytest.mark.parametrize("lang", LANGUAGES)
def test_screen_rows_fit_in_every_language(lang, tmp_path):
	too_long = sorted(r for r in rendered_rows(lang, tmp_path) if len(r) > MAX_ROW)
	assert not too_long


@pytest.mark.parametrize("lang", ["ar", "nl"])
def test_phone_page_follows_the_language(lang, tmp_path):
	webconfig = importlib.import_module("webconfig")
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	html = webconfig.page("x")
	assert ('lang="%s"' % lang) in html
	assert ('dir="rtl"' in html) == (lang == "ar")
	i18n.set_language(None)
	assert 'lang="en" dir="ltr"' in webconfig.page("x")


def test_the_phone_page_has_nothing_outside_the_screen_in_right_to_left_languages():
	"""The hidden default button stood at left:-10000px; with dir="rtl" that made the page 10000 px wide, a
	phone zoomed out and the page looked empty. Only offsets that work in both directions (logical properties)."""
	webconfig = importlib.import_module("webconfig")
	style = webconfig.STYLE
	assert not re.search(r"(?<![-\w])(left|right)\s*:\s*-", style)
	assert not re.search(r"-\d{3,}px", style)
	rule = re.search(r"button\.default\{([^}]*)\}", style).group(1)
	assert "inset-inline-start:0" in rule and "clip-path:inset(50%)" in rule and "overflow:hidden" in rule
	assert not re.search(r"(?<![-\w])margin-(left|right)\s*:", style)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_descriptions_and_buttons_are_translated(lang, tmp_path):
	"""The line under the list explains the selected line in the language of the box (no English left over)."""
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	v = dict(contribute=True, github_signin=False, mode="pr", token_set=False, sat_schedule="weekly", scan_schedule="weekly",
		source="scan", previous_exists=True, ours_exists=True, satellites=[(192, "Astra")], web=True, whats_new="",
		tuners={"satellite", "cable", "terrestrial"}, share_cable=True, share_terrestrial=True)
	for screen in ("main", "satellites", "contribute", "scan", "advanced", "consent", "share", "token", "countries_cables"):
		for key, text in layout.descriptions(screen, v).items():
			english = layout.DESCRIPTIONS.get("%s:%s" % (screen, key)) if screen == "main" else layout.DESCRIPTIONS.get("sat:" if key.startswith("sat:") else key)
			if lang != "en":
				assert text != english or english == i18n._(english), (screen, key)
	help_text = i18n._("The tune test (YELLOW) tunes up to %(count)d transponders of a position, only on a free tuner.") % {"count": 3}
	assert "3" in help_text and (lang == "en" or not help_text.startswith("The tune test"))
	import textwrap
	for source in ("scan", "full", "lamedb"):  # above the list of the consent screen: a line too many cut off "Never: ..."
		shown = layout.consent_text(dict(v, source=source), 6, (3, 30)).split("\n")
		assert sum(len(textwrap.wrap(part, 97)) for part in shown) * 18 * layout.LINE_HEIGHT <= 190, (source, shown)
	text = layout.consent_text(v, 6, (3, 30))
	assert "03:30" in text and (lang == "en" or not text.startswith("Every"))



@pytest.mark.parametrize("lang", LANGUAGES)
def test_descriptions_fit_in_their_box_in_every_language(lang, tmp_path):
	"""The description under the list has room for DESCRIPTION_LINES lines; a longer one was cut off on the TV (the
	explanation of "Update my fork automatically" in Dutch)."""
	import textwrap
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	too_long = []
	for share in (False, True):
		for signin in (False, True):
			v = dict(contribute=True, github_signin=signin, mode="pr", token_set=True, sat_schedule="weekly",
				scan_schedule="weekly", source="scan", previous_exists=True, ours_exists=True, satellites=[(192, "Astra")],
				web=True, whats_new="", tuners={"satellite", "cable", "terrestrial"}, share_cable=share,
				share_terrestrial=share, region="", region_saved=False)
			for screen in ("main", "satellites", "contribute", "scan", "advanced", "consent", "share", "token"):
				for key, text in layout.descriptions(screen, v).items():
					lines = sum(len(textwrap.wrap(part, layout.DESCRIPTION_CHARS) or [""]) for part in text.split("\n"))
					if lines > layout.DESCRIPTION_LINES:
						too_long.append((screen, key, lines))
	assert not too_long

def test_dutch_buttons_and_descriptions(tmp_path):
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	assert layout.buttons("contribute", True) == {"red": "Sluiten", "green": "Opslaan", "yellow": "Nu versturen", "blue": "Verbinding testen"}
	assert layout.buttons("contribute", True, changed=True)["red"] == "Annuleren"
	assert layout.descriptions("satellites", {"sat_schedule": "weekly"})["sat_schedule"].startswith("De ontvanger kijkt in standby")
	assert [layout.screen_title(k) for k in layout.MAIN_SCREENS] == ["Lijsten bijwerken", "Scans bijdragen", "Testen en probleem melden", "Geavanceerd"]
	assert layout.first_answers() == [("Ja, actueel houden", True), ("Nee, nu niet", False)]
	assert layout.values_of("main", {"sat_schedule": "weekly"})["satellites"] == "Aan \u00b7 wekelijks"
	i18n.set_language(None)
	assert layout.buttons("main", False) == {"red": "Close", "green": "Open"}
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "c.upper()" not in plugin and "help_line" not in plugin and '"menu"' not in plugin


def test_dutch_title_of_the_scan_screen(tmp_path):
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	assert layout.screen_title("scan") == "Wanneer en wat" and layout.screen_title("satellites") == "Lijsten bijwerken"
	assert i18n._("In use now: %(file)s") % {"file": i18n._("the satellites.xml that came with the box")} == "Nu in gebruik: de satellites.xml die bij de box hoort"


def test_dutch_self_test_summary(tmp_path):
	"""The summary of the self-test on the TV in singular and plural, also in the language of the box."""
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	assert layout.selftest_summary(1, 1, 1) == "1 OK, 1 waarschuwing, 1 fout"
	assert layout.selftest_summary(3, 2, 0) == "3 OK, 2 waarschuwingen, 0 fouten"
	i18n.set_language(None)
	assert layout.selftest_summary(1, 1, 1) == "1 OK, 1 warning, 1 failure"
	assert layout.selftest_summary(0, 2, 3) == "0 OK, 2 warnings, 3 failures"


def test_plugin_description_names_all_three_lists(tmp_path):
	"""The line in the Plugin Browser: the plugin keeps satellites.xml, cables.xml and terrestrial.xml up to date."""
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert 'PluginDescriptor(name="Channel Lists Update", description=_(layout.PLUGIN_DESCRIPTION)' in plugin
	text = layout.PLUGIN_DESCRIPTION
	files = ("satellites.xml", "cables.xml", "terrestrial.xml")
	assert all(f in text for f in files) and "transponders" not in text
	for lang in LANGUAGES:
		i18n.set_language(lang, mo_dir(tmp_path / lang, lang))
		translated = i18n._(text)
		assert translated != text and all(f in translated for f in files), lang
	i18n.set_language("nl", mo_dir(tmp_path / "nl2", "nl"))
	assert i18n._(text) == "Houd satellites.xml, cables.xml en terrestrial.xml actueel"


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_tune_test_has_one_name(lang):
	"""The YELLOW button of the Test screen, the text above it and the question after it name the same test."""
	t = {e["msgid"]: e["msgstr"] for e in po(lang)}
	button = t["Tune test"].casefold()
	assert button in t["The tune test (YELLOW) tunes up to %(count)d transponders of a position, only on a free tuner."].casefold()
	assert t["Tune test: which position?"].casefold().startswith(button)


def test_dutch_name_of_the_tune_test():
	t = {e["msgid"]: e["msgstr"] for e in po("nl")}
	assert t["Tune test"] == "Afsteltest" and t["Tune test: which position?"].startswith("Afsteltest:")


def test_german_says_sie_throughout_and_polish_says_user_name():
	"""The German translation mixed Sie and du and called Restore "Zurücksetzen" (reset); the Polish consent
	text said "under your surname" (nazwiskiem) for the GitHub name."""
	du = re.compile(r"\b(du|dich|dir|dein|deine|deinen|deinem|deiner|deines)\b", re.I)
	german = {e["msgid"]: e["msgstr"] for e in po("de") if e["msgid"] and e.get("msgstr")}
	assert [m for m, s in german.items() if du.search(s)] == []
	assert german["Restore"] != "Zurücksetzen"
	assert not [e["msgid"] for e in po("pl") if "nazwisk" in (e.get("msgstr") or "")]


# --- what the quick scan skipped of cable and terrestrial ----------------------------------------------------------------

SKIPPED = {"scan": {"time": 0, "ok": True, "count": 3, "skipped": [["DVB-C", 28, "DVB-T"], ["DVB-T2", 1, ""]]}}


@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_skipped_frequencies_are_named_in_every_language(lang, tmp_path):
	"""Both reasons in the language of the box, with the name of the quick scan this language uses elsewhere, on one line of
	the status block."""
	english = layout.skipped_lines(SKIPPED)
	assert english == ["Quick scan: 28 DVB-C frequencies skipped, the tuner is set to DVB-T",
		"Quick scan: 1 DVB-T2 frequency skipped, the tuner has no DVB-T2"]
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	elsewhere = i18n._("the quick scan is not available on this image").casefold()
	other, no_t2 = layout.skipped_lines(SKIPPED)
	assert "28" in other and "DVB-C" in other and "DVB-T" in other.replace("DVB-C", "") and "1" in no_t2 and no_t2.count("DVB-T2") == 2
	for text, source in zip((other, no_t2), english):
		assert text != source and len(text) <= 97, text
		name = re.split("[:：]", text)[0].casefold()
		assert name != text.casefold() and all(word[:4] in elsewhere for word in name.split()), (name, elsewhere)


def test_the_skipped_frequencies_have_a_form_for_one(tmp_path):
	one, more = {"scan": {"skipped": [["DVB-T2", 1, ""]]}}, {"scan": {"skipped": [["DVB-T2", 5, ""]]}}
	i18n.set_language("nl", mo_dir(tmp_path / "a", "nl"))
	assert layout.skipped_lines(one) == ["Snelle scan: 1 DVB-T2-frequentie overgeslagen, de tuner heeft geen DVB-T2"]
	assert layout.skipped_lines(more) == ["Snelle scan: 5 DVB-T2-frequenties overgeslagen, de tuner heeft geen DVB-T2"]
	i18n.set_language("ru", mo_dir(tmp_path / "b", "ru"))
	assert " 1 частота " in layout.skipped_lines(one)[0] and " 5 частот " in layout.skipped_lines(more)[0]


def test_nothing_skipped_is_no_line():
	assert layout.skipped_lines({}) == layout.skipped_lines(None) == layout.skipped_lines({"scan": {"ok": True}}) == []
