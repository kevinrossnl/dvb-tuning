"""The country of a receiver as an ISO 3166-1 alpha-2 code (clients/enigma2/plugin/ChannelListsUpdate/countries.py): the list,
the conversion of free text of older versions, the validation in the upload tool and in the pull request check, the
list on the settings page and on the TV, and the country offered from the language or time zone of the box."""
import gettext
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from test_receiver import PLUGIN, RECEIVER, load, settings
from test_receiver_web import body, browser, full_form, get, post, box  # noqa: F401  (box is a fixture)
from test_compat import full_enigma, load_plugin
from test_screen_names import openatv7  # noqa: F401  (a fixture)

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [PLUGIN, RECEIVER, str(ROOT / "scripts" / "checks")]
import countries  # noqa: E402
import i18n  # noqa: E402
import layout  # noqa: E402
import receiver_pr as check_receiver_pr  # noqa: E402
up = load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))
wc = load("webconfig", os.path.join(PLUGIN, "webconfig.py"))
wc.uploader = up


@pytest.fixture(autouse=True)
def english_afterwards():
	yield
	i18n.set_language(None)


# --- the list ---------------------------------------------------------------------------------------------------

def test_every_assigned_code_once_with_a_unique_name():
	codes = list(countries.COUNTRIES)
	assert len(codes) == 249 == len(set(codes))  # the officially assigned alpha-2 codes
	assert all(re.fullmatch(r"[A-Z]{2}", c) for c in codes)
	names = [countries.key(n) for n in countries.COUNTRIES.values()]
	assert len(names) == len(set(names)) and all(names)
	for c in ("NL", "BE", "DE", "GB", "SS", "SX", "CW", "BQ", "MK", "SZ", "AX", "PS", "TL", "VA"):
		assert countries.valid(c)


def test_reserved_and_user_assigned_codes_are_not_in_the_list():
	user = {"AA", "ZZ"} | {"Q" + x for x in "MNOPQRSTUVWXYZ"} | {"X" + x for x in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
	assert not user & set(countries.COUNTRIES)
	for gone in ("UK", "EU", "YU", "CS", "AN", "TP", "ZR", "SU", "DD", "EL"):  # reserved or withdrawn
		assert not countries.valid(gone)


@pytest.mark.parametrize("value", ["nl", "NL ", "Netherlands", None, 31, "", "N L", "XX"])
def test_only_assigned_codes_in_capitals_are_valid(value):
	assert countries.valid("NL") and not countries.valid(value)


def test_aliases_point_at_one_country_each():
	seen = {}
	for c, n in countries.COUNTRIES.items():
		seen.setdefault(countries.key(n), set()).add(c)
	for c, names in countries.ALIASES.items():
		assert c in countries.COUNTRIES, c
		for n in names:
			seen.setdefault(countries.key(n), set()).add(c)
	assert not {k: v for k, v in seen.items() if len(v) > 1}
	assert set(countries.OTHER_CODES.values()) <= set(countries.COUNTRIES)


@pytest.mark.parametrize("text,code", [
	("NL", "NL"), ("nl", "NL"), (" Nl ", "NL"), ("Netherlands", "NL"), ("the netherlands", "NL"), ("Nederland", "NL"),
	("Holland", "NL"), ("Deutschland", "DE"), ("Germany", "DE"), ("germany", "DE"), ("België", "BE"), ("Belgie", "BE"),
	("Belgique", "BE"), ("Österreich", "AT"), ("Oesterreich", None), ("Schweiz", "CH"), ("Suisse", "CH"),
	("España", "ES"), ("Espana", "ES"), ("Italia", "IT"), ("Polska", "PL"), ("Česko", "CZ"), ("Czech Republic", "CZ"),
	("Magyarország", "HU"), ("Ελλάδα", "GR"), ("Россия", "RU"), ("Україна", "UA"), ("Türkiye", "TR"), ("Sverige", "SE"),
	("Norge", "NO"), ("Suomi", "FI"), ("Danmark", "DK"), ("Éire", "IE"), ("UK", "GB"), ("Great Britain", "GB"),
	("United Kingdom", "GB"), ("England", "GB"), ("EL", "GR"), ("USA", "US"), ("Côte d'Ivoire", "CI"),
	("Cote d’Ivoire", "CI"), ("Bosnia & Herzegovina", "BA"), ("Hrvatska", "HR"), ("Lëtzebuerg", "LU"),
	("Atlantis", None), ("XX", None), ("", None), (None, None), ("N", None), ("[x](y)", None)])
def test_free_text_of_older_versions_becomes_the_code(text, code):
	assert countries.code(text) == code


def test_every_english_name_and_alias_converts_to_its_code():
	for c, n in countries.COUNTRIES.items():
		assert countries.code(n) == c and countries.code(n.upper()) == c and countries.code(c.lower()) == c
	for c, names in countries.ALIASES.items():
		for n in names:
			assert countries.code(n) == c, n


def test_choices_are_sorted_by_the_shown_name_with_the_code():
	out = countries.choices()
	assert len(out) == 249 and out[0] == ("AF", "Afghanistan (AF)") and ("NL", "Netherlands (NL)") in out
	assert out[1][0] == "AX"  # Åland sorts as Aland
	shown = [t for _c, t in out]
	assert shown == sorted(shown, key=countries.sort_key)
	nl = countries.choices(lambda n: {"Germany": "Duitsland", "Netherlands": "Nederland"}.get(n, n))
	order = [c for c, _t in nl]
	assert order.index("DK") < order.index("DE") < order.index("EC") and order.index("NR") < order.index("NL") < order.index("NP") and dict(nl)["DE"] == "Duitsland (DE)" and dict(nl)["NL"] == "Nederland (NL)"


# --- the country offered from the box ---------------------------------------------------------------------------

@pytest.mark.parametrize("language,code", [("nl_NL", "NL"), ("de_DE", "DE"), ("de_AT", "AT"), ("pt_BR", "BR"),
	("en_GB", "GB"), ("nl-BE.UTF-8", "BE"), ("fr_FR@euro", "FR"), ("de", "DE"), ("en", None), ("en_EN", None), ("xx_XX", None),
	("", None), (None, None)])
def test_country_of_the_language(language, code):
	assert countries.from_language(language) == code


def test_country_of_the_time_zone(tmp_path):
	tab = tmp_path / "zone.tab"
	tab.write_text("# comment\nNL\t+5222+00454\tEurope/Amsterdam\nKR\t+3733+12658\tAsia/Seoul\n")
	assert countries.from_timezone("Asia/Seoul", (str(tab),)) == "KR"
	assert countries.from_timezone("Europe/Brussels", (str(tmp_path / "missing"),)) == "BE"  # the built-in list
	assert countries.from_timezone("Etc/UTC", (str(tab),)) is None and countries.from_timezone("", ()) is None
	assert set(countries.TIMEZONES.values()) <= set(countries.COUNTRIES)


def test_system_time_zone(tmp_path):
	(tmp_path / "etc").mkdir()
	assert countries.system_timezone(str(tmp_path)) == ""
	os.symlink("/usr/share/zoneinfo/Europe/Vienna", tmp_path / "etc" / "localtime")
	assert countries.system_timezone(str(tmp_path)) == "Europe/Vienna"
	(tmp_path / "etc" / "timezone").write_text("Europe/Oslo\n")
	assert countries.system_timezone(str(tmp_path)) == "Europe/Oslo"


@pytest.mark.parametrize("language,zone,code", [("en_GB", "Europe/Moscow", "RU"), ("nl_NL", "Europe/Berlin", "DE"),
	("en_GB", "Europe/Berlin", "DE"), ("de_DE", "", "DE"), ("de_DE", None, "DE"), ("en_GB", "", "GB"), ("en_US", "Etc/UTC", "US"),
	("", "Europe/Brussels", "BE"), ("en", "Mars/Olympus_Mons", None), ("en", "", None), ("de", "", None), ("de", "Etc/UTC", None),
	("nl", "Europe/Amsterdam", "NL"), (None, None, None)])
def test_guess_from_time_zone_then_language(language, zone, code):
	assert countries.guess(language, zone, ()) == code


def test_guess_with_a_time_zone_of_several_countries(tmp_path):
	# zone1970.tab style: one zone for several countries (the first is where the zone's city is), or one zone on several
	# lines; the language (with a country part) picks among them, else the first.
	tab = tmp_path / "zone.tab"
	tab.write_text("# comment\nDE,DK,NO,SE,SJ\t+5230+01322\tEurope/Berlin\nCH\t+4723+00832\tEurope/Zurich\n"
		"DE\t+4742+00841\tEurope/Zurich\nRU\t+554521+0373704\tEurope/Moscow\n")
	zones = (str(tab),)
	assert countries.timezone_countries("Europe/Berlin", zones) == ("DE", "DK", "NO", "SE", "SJ")
	assert countries.timezone_countries("Europe/Zurich", zones) == ("CH", "DE")
	assert countries.timezone_countries("Etc/UTC", zones) == () and countries.timezone_countries("", zones) == ()
	assert countries.from_timezone("Europe/Berlin", zones) == "DE"
	assert countries.guess("da_DK", "Europe/Berlin", zones) == "DK"
	assert countries.guess("nl_NL", "Europe/Berlin", zones) == "DE"
	assert countries.guess("en", "Europe/Berlin", zones) == "DE"
	assert countries.guess("de_DE", "Europe/Zurich", zones) == "DE" and countries.guess("fr_FR", "Europe/Zurich", zones) == "CH"
	assert countries.guess("en_GB", "Europe/Moscow", zones) == "RU"


# --- translated names -------------------------------------------------------------------------------------------

def test_country_names_use_enigma2_translations_when_the_plugin_has_none(monkeypatch):
	i18n.set_language(None)
	monkeypatch.setattr(gettext, "dgettext", lambda domain, text: {"Germany": "Deutschland"}.get(text, text) if domain == "enigma2" else text)
	assert i18n.country_name("Germany") == "Deutschland" and i18n.country_name("Netherlands") == "Netherlands"
	out = layout.country_choices()
	assert out[0] == ("", "(choose a country)") and len(out) == 250
	assert ("DE", "Deutschland (DE)") in out and ("NL", "Netherlands (NL)") in out
	shown = [t for _c, t in out[1:]]
	assert shown == sorted(shown, key=countries.sort_key)


def test_dutch_country_texts(tmp_path):
	from test_i18n import mo_dir
	i18n.set_language("nl", mo_dir(tmp_path, "nl"))
	assert i18n._(layout.COUNTRY_LABEL) == "Land" and layout.country_choices()[0] == ("", "(kies een land)")
	v = {"contribute": True, "token_set": True, "mode": "pr", "region": ""}
	assert layout.descriptions("contribute", v)["region"].startswith("Kies het land van de ontvanger")
	assert layout.descriptions("contribute", dict(v, region="NL"))["region"] == "Openbaar. Waar de ontvanger staat."
	assert ("field", "region", "Land") in layout.rows("contribute", v)


def test_dutch_names_where_the_image_has_none(tmp_path, monkeypatch):
	"""OpenATV translates only part of the names into Dutch: the rest comes from countries.OWN_NAMES, so the Dutch list
	has no English names in between."""
	from test_i18n import mo_dir
	i18n.set_language("nl_NL", mo_dir(tmp_path, "nl"))
	monkeypatch.setattr(gettext, "dgettext", lambda domain, text: text)
	assert i18n.country_name("Russia") == "Rusland" and i18n.country_name("United States") == "Verenigde Staten"
	assert i18n.country_name("Palestine") == "Palestina" and i18n.country_name("Netherlands") == "Nederland"
	assert i18n.country_name("Poland") == "Polen" and i18n.country_name("Peru") == "Peru"
	out = dict(layout.country_choices())
	assert out["RU"] == "Rusland (RU)" and out["PN"] == "Pitcairneilanden (PN)" and out["US"] == "Verenigde Staten (US)"
	shown = [t for _c, t in layout.country_choices()[1:]]
	assert shown == sorted(shown, key=countries.sort_key)


def test_own_names_are_complete_and_only_for_known_codes():
	for language, names in countries.OWN_NAMES.items():
		assert set(names) <= set(countries.COUNTRIES), language
		assert all(text.strip() and text != countries.COUNTRIES[c] for c, text in names.items()), language
	assert countries.own_name("Russia", ["de_DE", "de"]) is None and countries.own_name("Atlantis", ["nl"]) is None

# --- the upload tool ---------------------------------------------------------------------------------------------

def test_normalize_takes_a_code_and_settings_problem_wants_one():
	assert settings(region="nl")["region"] == "NL" and settings(region="de")["region"] == "DE"
	assert "ISO 3166-1" in up.settings_problem(settings(region="Holland"))  # names of before 1.0 are not converted
	problem = up.settings_problem(settings(region="Atlantis"))
	assert "a two-letter ISO 3166-1 country code, for example NL" in problem
	assert "not chosen" in up.settings_problem(settings(region=""))
	assert json.loads(up.description(settings(region="de"), [192], "2026-12-13", "plugin", "anna"))["region"] == "DE"


def test_countries_found_next_to_the_tool_on_the_receiver(tmp_path):
	"""On the box channel_lists_update.py and countries.py are in the plugin folder: as a module of the plugin package and
	as the script /usr/bin/channel-lists-update runs."""
	pkg = tmp_path / "ChannelListsUpdateCopy"
	pkg.mkdir()
	(pkg / "__init__.py").write_text("")
	shutil.copy(os.path.join(RECEIVER, "channel_lists_update.py"), pkg)
	shutil.copy(os.path.join(PLUGIN, "countries.py"), pkg)
	shutil.copy(os.path.join(PLUGIN, "regionchoice.py"), pkg)
	code = ("import sys; sys.path.insert(0, %r); import ChannelListsUpdateCopy.channel_lists_update as u; "
		"print(u.countries.__name__, u.normalize({'region': 'nl'})['region'], u.countries.valid('NL'))" % str(tmp_path))
	out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=str(tmp_path))
	assert out.stdout.split() == ["ChannelListsUpdateCopy.countries", "NL", "True"], out.stderr
	out = subprocess.run([sys.executable, "-I", str(pkg / "channel_lists_update.py"), "--help"], capture_output=True, text=True, cwd=str(tmp_path))
	assert out.returncode == 0, out.stderr


def test_the_package_contains_the_country_list(tmp_path):
	build = load("build_ipk", os.path.join(ROOT, "clients", "enigma2", "build_ipk.py"))
	data = open(build.build(str(tmp_path), version="1.0"), "rb").read()
	start = data.index(b"data.tar.gz")
	size = int(data[start + 48:start + 58].decode().strip())
	names = tarfile.open(fileobj=io.BytesIO(data[start + 60:start + 60 + size])).getnames()
	assert "./" + build.TARGET + "/countries.py" in names and "./" + build.TARGET + "/channel_lists_update.py" in names


def test_conf_example_and_receiver_scans_use_codes():
	text = open(os.path.join(RECEIVER, "channellistsupdate.conf.example"), encoding="utf-8").read()
	assert re.search(r"^region =$", text, re.M) and "ISO 3166-1" in text  # nobody uploads as another country by copying it
	scans = [p for p in (ROOT / "inputs" / "receivers").glob("*/*.json") if p.name != "account.json"]
	assert scans
	for path in scans:
		assert countries.valid(json.loads(path.read_text(encoding="utf-8"))["region"]), path


# --- the pull request check --------------------------------------------------------------------------------------

def meta(**over):
	m = {"name": "vusolo4k", "contributor": "satbox-test", "region": "NL", "dish": "80cm", "positions": [192],
		"scanned": "2026-12-12", "tool": "plugin", "format": 1, "version": "1.0"}
	m.update(over)
	return json.dumps(m)


@pytest.mark.parametrize("region,ok", [("NL", True), ("GB", True), ("nl", False), ("Netherlands", False), ("XX", False),
	("UK", False), ("", False), (None, False), (31, False), ("[x](y)", False)])
def test_pull_request_check_accepts_only_codes(region, ok):
	problems = []
	check_receiver_pr.check_json(meta(region=region), "vusolo4k", "satbox-test", problems)
	region_problems = [p for p in problems if '"region"' in p]
	assert (region_problems == []) == ok, problems
	if not ok:
		assert region_problems == ['"region" must be a two-letter ISO 3166-1 country code, for example NL']


def test_upload_tool_and_pull_request_check_agree():
	for value in list(countries.COUNTRIES) + ["nl", "UK", "XX", "Netherlands", ""]:
		problems = []
		check_receiver_pr.check_json(meta(region=value), "vusolo4k", "satbox-test", problems)
		pr_ok = not [p for p in problems if '"region"' in p]
		tool_ok = "country" not in up.settings_problem(dict(settings(), region=value))
		assert pr_ok == tool_ok, value


# --- the settings page -------------------------------------------------------------------------------------------

def region_select(text):
	m = re.search(r'<select name="region" id="region">(.*?)</select>', text)
	assert m, "no country list on the page"
	return re.findall(r'<option value="([^"]*)"( selected)?>([^<]*)</option>', m.group(1))


def test_page_has_a_country_list_instead_of_a_text_field(box):
	text = body(get(box))[2]
	assert 'name="region" id="region" value=' not in text and 'type="text" name="region"' not in text
	options = region_select(text)
	assert len(options) == 250 and options[0] == ("", "", "(choose a country)")
	assert [o for o in options if o[1]] == [("NL", " selected", "Netherlands (NL)")]
	shown = [o[2] for o in options[1:]]
	assert shown == sorted(shown, key=countries.sort_key)
	assert "Public. Where the receiver is." in text


def test_page_offers_the_country_of_the_box_when_none_is_saved(box):
	box["conf"].write_text(box["conf"].read_text().replace("region = NL\n", ""))
	box["web"].country = lambda: "BE"
	text = body(get(box))[2]
	assert [o[0] for o in region_select(text) if o[1]] == ["BE"]
	# the offered country counts as chosen (the plugin uses it too), so no warning
	assert "Choose the country of the receiver: scans are only uploaded once it is chosen." not in text
	box["web"].country = lambda: ""
	text = body(get(box))[2]
	assert [o[0] for o in region_select(text) if o[1]] == [""]
	assert "Choose the country of the receiver: scans are only uploaded once it is chosen." in text


def test_page_saves_the_offered_country(box):
	box["conf"].write_text(box["conf"].read_text().replace("region = NL\n", ""))
	box["web"].country = lambda: ""
	assert "Choose the country of the receiver" in body(get(box))[2]
	box["web"].country = lambda: "BE"
	status, _headers, text = body(post(box, **full_form(box, region="BE")))
	assert status == 200 and up.load_config(str(box["conf"]))[0]["region"] == "BE"
	assert "Choose the country of the receiver" not in body(get(box))[2]


def test_page_without_contributing_has_no_country_warning(box):
	box["conf"].write_text(box["conf"].read_text().replace("region = NL\n", ""))
	box["web"].country = lambda: "BE"
	assert body(post(box, **full_form(box, region="", contribute="")))[0] == 200
	assert "Choose the country of the receiver" not in body(get(box))[2]


def test_missing_text_only_without_a_shown_country():
	v = {"contribute": True, "mode": "pr", "region": "NL"}
	assert layout.descriptions("contribute", v)["region"] == "Public. Where the receiver is."
	assert layout.descriptions("contribute", dict(v, region=""))["region"] == layout.COUNTRY_MISSING


def test_page_saves_the_chosen_code(box):
	status, _headers, text = body(post(box, **full_form(box, region="AT")))
	assert status == 200 and up.load_config(str(box["conf"]))[0]["region"] == "AT"
	status, _headers, text = body(post(box, **full_form(box, region="Austria")))
	assert status == 400 and "a two-letter ISO 3166-1 country code, for example NL" in text
	assert up.load_config(str(box["conf"]))[0]["region"] == "AT"


def test_page_with_contributing_off_saves_without_a_country(box):
	status, _headers, text = body(post(box, **full_form(box, region="", contribute="")))
	assert status == 200
	status, _headers, text = body(post(box, **full_form(box, region="")))
	assert status == 400 and "not chosen" in text


# --- the plugin on the TV ----------------------------------------------------------------------------------------

class Value:
	def __init__(self, value):
		self.value = value


class Section:
	def __init__(self, **values):
		for k, v in values.items():
			setattr(self, k, Value(v) if not isinstance(v, Section) else v)


def test_plugin_offers_the_country_of_the_time_zone_or_language(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(plugin, "config", Section(osd=Section(language="de_AT"), timezone=Section(area="Europe", val="Amsterdam")))
	assert plugin.box_language() == "de_AT" and plugin.box_timezone() == "Europe/Amsterdam"
	assert plugin.guessed_country() == "NL"
	monkeypatch.setattr(plugin, "config", Section(osd=Section(language="en_GB"), timezone=Section(area="Europe", val="Moscow")))
	assert plugin.guessed_country() == "RU"
	monkeypatch.setattr(plugin, "config", Section(osd=Section(language="de_AT")))
	monkeypatch.setattr(plugin.countries, "system_timezone", lambda: "")
	assert plugin.box_timezone() == "" and plugin.guessed_country() == "AT"
	monkeypatch.setattr(plugin, "config", Section(osd=Section(language="en_GB"), timezone=Section(val="Europe/Brussels")))
	assert plugin.box_timezone() == "Europe/Brussels" and plugin.guessed_country() == "BE"
	monkeypatch.setattr(plugin, "config", Section())
	monkeypatch.setattr(plugin, "enigma2_language", lambda: "")
	monkeypatch.setattr(plugin.countries, "system_timezone", lambda: "")
	assert plugin.guessed_country() == ""


def test_plugin_country_field_is_a_list(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())
	assert "region" not in plugin.Settings.TEXT_KEYS and "region" in plugin.Settings.UPLOAD_KEYS
	source = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert "c.region = ConfigSelection(choices=layout.country_choices()" in source


def test_plugin_offered_country_is_no_change(monkeypatch):
	plugin = load_plugin(monkeypatch, full_enigma())

	class Element:
		def __init__(self, value):
			self.value = value

		def isChanged(self):
			return False

	class Values:
		contribute = Element(True)
		region = Element("NL")  # offered from the language or time zone of the box (read_conf)

	s = object.__new__(plugin.Settings)
	s.c = Values()
	s.elements = lambda: [s.c.contribute, s.c.region]
	s.loaded = {"region": "NL"}
	assert not s.changed("contribute") and not s.changed()
	assert not hasattr(plugin.Settings, "region_saved")
	source = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	assert source.count("self.settings.changed(self.part)") == 4  # the buttons when opened, rebuilt and typed in, and leaving


# --- a country that is shown counts as chosen ---------------------------------------------------------------------
# The list starts at the country of the language or time zone of the box when none is saved. What is shown is what
# is saved and what the checks use, so no "choose the country" message while a country is shown.

def test_shown_country_has_no_missing_text_on_the_tv():
	v = {"contribute": True, "mode": "pr", "region": "NL"}
	assert layout.descriptions("contribute", dict(v, region_saved=False))["region"] == "Public. Where the receiver is."
	assert layout.descriptions("contribute", dict(v, region=""))["region"] == layout.COUNTRY_MISSING


def test_shown_country_has_no_missing_text_on_the_page(box):
	box["conf"].write_text(box["conf"].read_text().replace("region = NL\n", ""))
	box["web"].country = lambda: "NL"
	text = body(get(box))[2]
	assert [o[0] for o in region_select(text) if o[1]] == ["NL"]
	assert "Choose the country of the receiver" not in text


def test_plugin_checks_the_shown_country_when_none_is_saved(monkeypatch, tmp_path):
	plugin = load_plugin(monkeypatch, full_enigma())
	conf = tmp_path / "channellistsupdate.conf"
	up.save_config(str(conf), up.normalize({"region": "", "token": "t"}), {})
	monkeypatch.setattr(plugin, "CONF", str(conf))
	monkeypatch.setattr(plugin, "guessed_country", lambda: "NL")
	s = plugin.read_conf()[0]
	assert s["region"] == "NL" and "country" not in plugin.uploader.settings_problem(s)
	monkeypatch.setattr(plugin, "guessed_country", lambda: "")
	assert "country" in plugin.uploader.settings_problem(plugin.read_conf()[0])
	up.save_config(str(conf), up.normalize({"region": "BE", "token": "t"}), {})
	monkeypatch.setattr(plugin, "guessed_country", lambda: "NL")
	assert plugin.read_conf()[0]["region"] == "BE"  # a saved country always wins


@pytest.mark.parametrize("part, region, warns", [("contribute", "", True), ("contribute", "NL", False), ("scan", "", False)])
def test_plugin_status_warns_only_without_a_shown_country(openatv7, part, region, warns):  # noqa: F811
	settings = openatv7.Settings()
	settings.c.contribute.value, settings.c.region.value = True, region
	screen = openatv7.SubScreen(None, settings, part)
	screen.show_state()
	assert (openatv7.layout.COUNTRY_MISSING in screen["status"].getText()) is warns


# The Dutch translation of OpenATV 8.0.1 as seen on the settings page: errors and a name used for two countries.
OPENATV_NL = {"Cayman Islands": "Kaaiman Eilanden", "Solomon Islands": "Kaaiman Eilanden", "El Salvador": "El Savador",
	"Switzerland": "Zwitzerland", "Puerto Rico": "Porto Rico", "Maldives": "Maladiven", "Iceland": "Ijsland",
	"Poland": "Polen"}


def test_own_names_come_before_the_images_translation(tmp_path, monkeypatch):
	"""For a language with its own names (OWN_NAMES, checked by hand) those come first, and a name that is not in it
	is the same as the English one: the faulty or doubled names of the image's translation are never shown."""
	from test_i18n import mo_dir
	i18n.set_language("nl_NL", mo_dir(tmp_path, "nl"))
	monkeypatch.setattr(gettext, "dgettext", lambda domain, text: OPENATV_NL.get(text, text) if domain == "enigma2" else text)
	out = dict(layout.country_choices())
	assert out["KY"] == "Kaaimaneilanden (KY)" and out["SB"] == "Salomonseilanden (SB)"
	assert out["SV"] == "El Salvador (SV)" and out["CH"] == "Zwitserland (CH)" and out["PR"] == "Puerto Rico (PR)"
	assert out["MV"] == "Maldiven (MV)" and out["IS"] == "IJsland (IS)" and out["PL"] == "Polen (PL)"
	names = [t.rsplit(" (", 1)[0] for c, t in layout.country_choices()[1:]]
	assert len(names) == len(set(names))  # no name for two countries
	# a language without own names still takes the image's translation
	i18n.set_language("de")
	monkeypatch.setattr(gettext, "dgettext", lambda domain, text: {"Germany": "Deutschland"}.get(text, text) if domain == "enigma2" else text)
	assert i18n.country_name("Germany") == "Deutschland"


@pytest.mark.parametrize("text, link, zone", [
	("Europe/Berlin\n", "Europe/Amsterdam", "Europe/Berlin"),
	("Universal\n", "Europe/Amsterdam", "Europe/Amsterdam"),  # OpenPLi up to 7.2 sets only the link
	("Etc/UTC\n", "Europe/Amsterdam", "Europe/Amsterdam"),
	("UTC\n", None, "UTC"),
	(None, "Europe/Amsterdam", "Europe/Amsterdam"),
	(None, None, ""),
])
def test_the_time_zone_of_the_system(tmp_path, text, link, zone):
	(tmp_path / "etc").mkdir()
	if text is not None:
		(tmp_path / "etc" / "timezone").write_text(text)
	if link is not None:
		(tmp_path / "etc" / "localtime").symlink_to("/usr/share/zoneinfo/" + link)
	assert countries.system_timezone(str(tmp_path)) == zone
	# the scripts find the same one
	common = ROOT / "clients" / "shell" / "lists-common.sh"
	run = subprocess.run(["sh", "-c", '. "$1"; ROOT="$2"; box_zone', "sh", str(common), str(tmp_path)], capture_output=True, text=True)
	assert run.stdout.strip() == zone, run.stderr
