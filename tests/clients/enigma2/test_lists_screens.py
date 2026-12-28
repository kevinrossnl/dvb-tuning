"""Which lists (lists per country and per position) on the TV and on the phone page: the line on Update lists, the
screen with satellites, countries per kind and the search lists, the border area (the neighbours of the proposal), the
choice saved in /etc/channel-lists-update.conf (shared with channel-lists-update.sh and the lite plugin), and the same
fields on the phone page."""
import json
import sys
from pathlib import Path

from test_setup_ux import tv, write_conf  # noqa: F401  (tv: fixture)
from test_screen_names import openatv7  # noqa: F401  (fixture)
from test_region_choice import MAP, REGIONS
from test_receiver_web import body, box, full_form, post, wc  # noqa: F401  (box: fixture)

import layout  # noqa: E402  (path set by test_setup_ux)

INDEX = {"format": 1, "parts": [
	{"kind": "terrestrial", "group": "common", "code": "_common", "alpha3": ""},
	{"kind": "terrestrial", "group": "country", "code": "be", "alpha3": "BEL"},
	{"kind": "terrestrial", "group": "country", "code": "de", "alpha3": "DEU"},
	{"kind": "terrestrial", "group": "country", "code": "nl", "alpha3": "NLD"},
	{"kind": "terrestrial", "group": "country", "code": "gb", "alpha3": "GBR"},
	{"kind": "cables", "group": "country", "code": "nl", "alpha3": "NLD"},
	{"kind": "satellites", "group": "position", "code": "19.2e", "position": 192},
	{"kind": "satellites", "group": "position", "code": "13.0e", "position": 130}],
	"zones": {}, "neighbours": {"nl": ["be", "de"], "de": ["nl"], "be": ["de", "nl"]}}


def v(**kw):
	out = {"tuners": {"satellite", "cable", "terrestrial"}, "sat_cables": True, "sat_terrestrial": True, "lists": {
		"satellites": "default", "strength": "middle",
		"terrestrial": {"mode": "default", "proposal": ["nl"], "chosen": [], "neighbours": ["be", "de"],
			"available": ["be", "de", "gb", "nl"], "names": {"nl": "Netherlands (NL)", "de": "Germany (DE)",
			"be": "Belgium (BE)", "gb": "United Kingdom (GB)"}},
		"cables": {"mode": "all", "proposal": ["nl"], "chosen": [], "neighbours": [], "available": ["nl"], "names": {}}}}
	out.update(kw)
	return out


def keys(screen, values):
	return [key for _kind, key, _label in layout.rows(screen, values)]


def test_update_lists_has_one_line_which_lists():
	assert "lists" in keys("satellites", v()) and "sat_cables" not in keys("satellites", v())
	assert keys("lists", v()) == ["lists_satellites", "sat_cables", "countries_cables", "sat_terrestrial",
		"countries_terrestrial", "lists_search", "all_lists"]
	assert keys("lists", v(tuners={"satellite"})) == ["lists_satellites", "all_lists"]
	assert keys("lists", v(sat_cables=False)).count("countries_cables") == 0 and "lists_search" not in keys("lists", v(sat_cables=False))
	shown = layout.values_of("lists", v())
	assert shown["countries_terrestrial"] == "NL" and shown["countries_cables"] == "All countries"
	assert layout.values_of("satellites", v())["lists"] == "Satellites: All satellites · All countries · NL"
	assert layout.descriptions("lists", v())["all_lists"].startswith("Installs the full lists once")


def test_atsc_only_with_a_tuner_for_it_and_nothing_to_choose(tv, tmp_path, monkeypatch):
	"""atsc.xml has its switch and no countries; without such a tuner no screen, value or page names it."""
	assert keys("lists", v(tuners={"atsc"}, sat_atsc=True)) == ["lists_satellites", "sat_atsc", "all_lists"]
	assert layout.values_of("satellites", v(tuners={"satellite", "atsc"}))["lists"] == "Satellites: All satellites"
	assert layout.descriptions("lists", v(tuners={"atsc"}))["sat_atsc"] == "Same time and checks as the satellite list."
	assert "atsc" not in str(layout.rows("lists", v())) + str(layout.values_of("lists", v())) + str(layout.descriptions("lists", v()))
	assert layout.network_kinds({"atsc": True}, {"satellite", "atsc"}) == ["atsc"] and layout.network_kinds({}, {"satellite"}) == []
	assert layout.network_kinds(layout.sat_settings({"satellites": {"atsc": "no"}}), {"atsc"}) == []
	assert "atsc.xml" in layout.network_status({}, "atsc", False)
	for tuners, shown in (({"satellite", "cable", "terrestrial"}, False), ({"satellite", "atsc"}, True)):
		monkeypatch.setattr(wc, "lists_proposal", lambda tuners: {})
		html = wc.form_html(wc.load_settings("/nonexistent")[0], {}, [], "", False, tuners=tuners)
		assert ("atsc" in html) == shown and "lists_atsc" not in html
	s, _conf = settings(tv, tmp_path, monkeypatch)
	monkeypatch.setattr(tv.uploader, "tuner_deliveries", lambda *a: {"satellite", "atsc"})
	s = tv.Settings()
	assert s.c.sat_atsc.value is True and s.values()["sat_atsc"] is True and "atsc" not in s.lists_modes
	s.c.sat_atsc.value = False
	assert s.collect()[1]["satellites"]["atsc"] == "no"


def test_the_proposal_with_the_border_area():
	rows = layout.rows("countries_terrestrial", v())
	assert [(k, key) for k, key, _l in rows] == [("field", "mode:terrestrial"), ("info", "border")]
	assert rows[1][2] == 'Near a border? Choose "Chosen countries" and tick BE, DE too.'
	labels = [t for _k, t in layout.country_mode_choices(["nl"])]
	assert labels == ["Proposal: NL", "All countries", "Chosen countries"]
	assert layout.country_mode_choices([])[0][1] == "Proposal: no country found"


def test_chosen_countries_list_the_proposal_then_the_border_area_then_the_others():
	values = v()
	values["lists"]["terrestrial"].update(mode="chosen", chosen=["nl"])
	rows = layout.rows("countries_terrestrial", values)
	assert [key for _k, key, _l in rows] == ["mode:terrestrial", "cc:terrestrial:nl", "border_head", "cc:terrestrial:be",
		"cc:terrestrial:de", "other_head", "cc:terrestrial:gb"]
	assert rows[1][2] == "Netherlands (NL)"


def test_a_ticked_country_stays_on_its_line(openatv7, tmp_path, monkeypatch):  # noqa: F811
	"""A tick moved the country to the top of the list, out of sight, and the cursor then stood on another country. The list
	is only sorted (the chosen ones first) when the screen is opened."""
	s, _conf = settings(openatv7, tmp_path, monkeypatch, "TERRESTRIAL_COUNTRIES=nl\n")
	screen = openatv7.SubScreen(None, s, "countries_terrestrial")
	before = list(screen.row_keys)
	assert before[1] == "cc:terrestrial:nl" and before[-1] == "cc:terrestrial:gb"
	for key in ("cc:terrestrial:gb", "cc:terrestrial:de", "cc:terrestrial:nl"):
		s.element(key).value = not s.element(key).value
		screen.build()
		assert screen.row_keys == before, key
	again = openatv7.SubScreen(None, s, "countries_terrestrial").row_keys
	assert set(again[1:4]) == {"cc:terrestrial:de", "cc:terrestrial:gb", "cc:terrestrial:nl"} and again != before


def test_the_lines_stay_after_the_choice_of_chosen_countries(openatv7, tmp_path, monkeypatch):  # noqa: F811
	s, _conf = settings(openatv7, tmp_path, monkeypatch)
	screen = openatv7.SubScreen(None, s, "countries_terrestrial")
	s.lists_modes["terrestrial"].value = "chosen"
	screen.build()
	before = list(screen.row_keys)
	assert before[1] == "cc:terrestrial:nl"
	s.element("cc:terrestrial:gb").value = True
	screen.build()
	assert screen.row_keys == before


def test_satellite_choices_depend_on_the_box():
	assert layout.sat_list_choices("weak")[0] == ("default", "Default of this box: My positions")
	assert layout.sat_list_choices("strong")[0] == ("default", "Default of this box: All satellites")
	choices = dict(layout.sat_list_choices("middle", "54.0W-64.0E", "19.2E,13.0E"))
	assert choices["54.0W-64.0E"] == "Visible arc 54.0W-64.0E" and choices["19.2E,13.0E"] == "19.2E,13.0E"
	assert "30W-45E" in choices and "60W-75E" in choices


def settings(tv, tmp_path, monkeypatch, conf_text=""):
	conf = tmp_path / "channel-lists-update.conf"
	conf.write_text(conf_text)
	monkeypatch.setattr(tv.uploader, "LISTS_CONF", str(conf))
	monkeypatch.setattr(tv.uploader, "ENIGMA2_SETTINGS", str(tmp_path / "settings"))
	(tmp_path / "index.json").write_text(json.dumps(INDEX))
	monkeypatch.setattr(tv, "lists_tuners", lambda: {"positions": [192], "rotor": False, "site": None})
	monkeypatch.setattr(tv.uploader, "box_strength", lambda *a, **k: "middle")
	monkeypatch.setattr(tv.uploader, "tuner_deliveries", lambda *a: {"satellite", "cable", "terrestrial"})
	write_conf(tv, "[upload]\nregion = NL\n")
	return tv.Settings(), conf


def test_tv_loads_and_saves_the_choice_in_the_shared_file(tv, tmp_path, monkeypatch):
	s, conf = settings(tv, tmp_path, monkeypatch, "URL=https://example.org\nTERRESTRIAL_COUNTRIES=de,nl\nPOSITIONS=19.2E\n")
	assert s.lists_modes["terrestrial"].value == "chosen" and s.lists_modes["cables"].value == "default"
	assert [c for c, e in s.lists_ticks["terrestrial"] if e.value] == ["de", "nl"]
	assert s.c.lists_satellites.value == "19.2E" and not s.changed()
	assert s.lists_info["kinds"]["terrestrial"]["proposal"] == ["nl"]  # the time zone of the box (Europe/Amsterdam)
	assert s.lists_info["kinds"]["terrestrial"]["neighbours"] == ["be", "de"]
	s.c.lists_satellites.value = "default"
	s.lists_modes["terrestrial"].value = "all"
	s.lists_modes["cables"].value = "chosen"
	assert s.lists_values()["cables"]["chosen"] == ["nl"]  # Chosen countries starts with the proposal ticked
	s.c.lists_search.value = "extended"
	assert s.changed()
	s.save()
	text = conf.read_text()
	assert "URL=https://example.org\n" in text and "POSITIONS" not in text
	assert "TERRESTRIAL_COUNTRIES=all\n" in text and "CABLE_COUNTRIES=nl\n" in text and "SEARCH_LISTS=extended\n" in text


def test_tv_proposal_keeps_auto_when_the_script_sets_countries(tv, tmp_path, monkeypatch):
	s, conf = settings(tv, tmp_path, monkeypatch, "COUNTRIES=de\n")
	assert s.lists_modes["terrestrial"].value == "chosen"
	s.lists_modes["terrestrial"].value = "default"
	s.save()
	assert "TERRESTRIAL_COUNTRIES=auto\n" in conf.read_text() and "COUNTRIES=de\n" in conf.read_text()


def test_tv_without_an_index_offers_the_countries_of_europe(tv, tmp_path, monkeypatch):
	s, _conf = settings(tv, tmp_path, monkeypatch)
	(tmp_path / "index.json").unlink()
	s = tv.Settings()
	available = s.lists_info["kinds"]["terrestrial"]["available"]
	assert "nl" in available and "de" in available and s.lists_info["kinds"]["terrestrial"]["proposal"] == ["nl"]


def test_the_first_visit_proposes_the_country_of_the_region_in_the_tuner_not_of_the_time_zone(tv, tmp_path, monkeypatch):
	"""Before the first update there is no index. The screen then showed the country of the time zone, while the update took
	that of the region set in the tuner: DE on the screen, NL installed."""
	settings(tv, tmp_path, monkeypatch)
	lists_read(tv, monkeypatch, tmp_path)  # Region X is of NLD; the time zone is that of Brussels
	for with_index in (True, False):
		if not with_index:
			(tmp_path / "index.json").unlink()
		for kind in ("terrestrial", "cables"):
			item = tv.Settings().lists_info["kinds"][kind]
			assert (item["proposal"], item["why"]) == (["nl"], "tuner"), (with_index, kind)
	assert item["neighbours"] == ["be", "de"]


def test_after_the_update_a_region_under_its_old_name_still_has_its_country(tv, tmp_path, monkeypatch):
	"""Until the GUI starts again the tuner has the name of the image's list, which the new list does not have: the update looks it
	up in the table of old and new names, the TV, the phone page and `suggest` went back to the time zone."""
	settings(tv, tmp_path, monkeypatch)
	lists_read(tv, monkeypatch, tmp_path, names=("Hill (Oldland)",))
	table = tv.uploader.regionchoice.build(MAP, REGIONS)
	for folder in (tmp_path, tmp_path / "work"):
		(folder / tv.uploader.regionchoice.table_file("terrestrial")).write_text(json.dumps(table.to_json()))
	monkeypatch.setattr(tv.webconfig, "LISTS_INDEX", str(tmp_path / "work" / "index.json"))
	monkeypatch.setattr(tv.uploader, "SAT_WORKDIR", str(tmp_path))
	item = tv.Settings().lists_info["kinds"]["terrestrial"]
	assert (item["proposal"], item["why"]) == (["nl"], "tuner")
	assert "Proposal: NL" in tv.webconfig.lists_html({"terrestrial"})
	proposal = tv.uploader.lists_proposal(tv.uploader.lists_context(), INDEX, ("terrestrial",))["terrestrial"]["proposal"]
	assert (proposal["codes"], proposal["unknown"]) == (["nl"], [])


def test_every_country_of_the_first_visit_is_found_by_its_code_in_the_lists(tv):
	"""The lists of the images name a country with its alpha-3 code; dvbgen has the table of all of them."""
	sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
	from dvbgen.countries import ALPHA3_OF
	parts = tv.fallback_index()["parts"]
	assert {p["code"].upper() for p in parts} == set(tv.countries.TIMEZONES.values()) | set(tv.countries.NEIGHBOURS)
	assert [p for p in parts if p["alpha3"] != ALPHA3_OF[p["code"].upper()]] == []


def lists_read(module, monkeypatch, tmp_path, names=("Region X",), tuners=("satellite", "cable", "terrestrial")):
	"""A box with a cables.xml and a terrestrial.xml and names (regions or providers) set in its tuners. -> the list that
	gets a line for every time one of the two files is parsed."""
	up, parsed = module.uploader, []
	real = up.parse_box_xml
	(tmp_path / "work").mkdir(exist_ok=True)
	(tmp_path / "work" / "index.json").write_text(json.dumps(INDEX))
	for kind in ("cables", "terrestrial"):
		(tmp_path / (kind + ".xml")).write_text('<locations><terrestrial name="Region X" countrycode="NLD"/></locations>')
	monkeypatch.setattr(up, "network_target", lambda kind: str(tmp_path / (kind + ".xml")))
	monkeypatch.setattr(up, "network_image", lambda kind: str(tmp_path / "none"))
	monkeypatch.setattr(up, "tuner_deliveries", lambda *a: set(tuners))
	monkeypatch.setattr(up, "lists_context", lambda **kw: {"conf": {}, "settings": {"cables": list(names), "terrestrial": list(names)},
		"tuners": None, "timezone": "Europe/Brussels", "strength": "middle", "zone_tab": None})
	monkeypatch.setattr(up, "parse_box_xml", lambda data, name: parsed.append(name) or real(data, name))
	return parsed


def test_the_phone_page_parses_the_large_lists_only_when_they_changed(tmp_path, monkeypatch):
	"""Every view of the page parsed cables.xml and terrestrial.xml (a megabyte each) while enigma2 waited."""
	import os
	parsed = lists_read(wc, monkeypatch, tmp_path)
	monkeypatch.setattr(wc, "LISTS_INDEX", str(tmp_path / "work" / "index.json"))
	wc.lists_html({"satellite"})
	assert parsed == []  # no tuner for them
	assert "Proposal: NL" in wc.lists_html({"satellite", "terrestrial"}) and len(parsed) == 1
	wc.lists_html({"satellite", "terrestrial"})
	assert len(parsed) == 1
	(tmp_path / "terrestrial.xml").write_text('<locations><terrestrial name="Region X" countrycode="DEU"/><!-- --></locations>')
	os.utime(tmp_path / "terrestrial.xml", (1, 1))
	assert "Proposal: DE" in wc.lists_html({"satellite", "terrestrial"}) and len(parsed) == 2  # an update


def test_without_a_region_or_provider_in_a_tuner_the_large_lists_are_not_read(tmp_path, monkeypatch):
	parsed = lists_read(wc, monkeypatch, tmp_path, names=())
	monkeypatch.setattr(wc, "LISTS_INDEX", str(tmp_path / "work" / "index.json"))
	assert "Proposal: BE" in wc.lists_html({"satellite", "cable", "terrestrial"}) and parsed == []  # the time zone


def test_opening_the_plugin_parses_the_large_lists_only_for_a_tuner_and_when_they_changed(tv, tmp_path, monkeypatch):
	parsed = lists_read(tv, monkeypatch, tmp_path, tuners=("satellite",))
	monkeypatch.setattr(tv, "WORKDIR", str(tmp_path / "work"))
	write_conf(tv, "[upload]\nregion = NL\n")
	tv.Settings()
	assert parsed == []
	monkeypatch.setattr(tv.uploader, "tuner_deliveries", lambda *a: {"satellite", "terrestrial"})
	for _visit in range(2):
		assert tv.Settings().lists_info["kinds"]["terrestrial"]["proposal"] == ["nl"]
	assert len(parsed) == 1


def test_phone_page_shows_and_saves_the_choice(box, tmp_path, monkeypatch):
	conf = tmp_path / "channel-lists-update.conf"
	conf.write_text("COUNTRIES=nl\n")
	monkeypatch.setattr(wc.uploader, "LISTS_CONF", str(conf))
	html = wc.lists_html({"satellite", "cable", "terrestrial"})
	assert 'name="lists_terrestrial"' in html and 'value="nl"' in html and 'name="lists_search"' in html
	assert 'name="lists_cables"' not in wc.lists_html({"satellite", "terrestrial"})
	got, problem = wc.apply_lists_form({"has_lists": "1", "lists_satellites": "auto", "lists_terrestrial": "NL, DE",
		"lists_cables": "", "lists_search": "extended"})
	assert problem == "" and got == {"POSITIONS": "auto", "TERRESTRIAL_COUNTRIES": "nl,de", "CABLE_COUNTRIES": "auto",
		"SEARCH_LISTS": "extended"}
	_got, problem = wc.apply_lists_form({"has_lists": "1", "lists_terrestrial": "Holland"})
	assert getattr(problem, "field", None) == "lists_terrestrial"
	assert wc.apply_lists_form({"schedule": "off"}) == ({}, "")
	form = full_form(box, has_lists="1", lists_satellites="default", lists_terrestrial="de")
	status, _h, page = body(post(box, **form))
	assert status == 200 and "TERRESTRIAL_COUNTRIES=de" in conf.read_text()


def test_after_a_problem_the_lists_show_what_was_typed(box, tmp_path, monkeypatch):
	"""The page showed the saved lists again: who corrected the time and pressed Save lost the countries."""
	conf = tmp_path / "channel-lists-update.conf"
	conf.write_text("TERRESTRIAL_COUNTRIES=nl\n")
	monkeypatch.setattr(wc.uploader, "LISTS_CONF", str(conf))
	box["web"].tuners = lambda: {"satellite", "cable", "terrestrial"}
	wrong = full_form(box, has_lists="1", sat_time="25:99", lists_satellites="auto", lists_terrestrial="DE, be", lists_cables='x"><script>',
		lists_search="extended")
	html = wc.lists_html({"satellite", "cable", "terrestrial"}, raw=wrong)
	assert 'value="DE, be"' in html and "<script>" not in html and 'value="x&quot;&gt;&lt;script&gt;"' in html
	assert '<option value="auto" selected>' in html and '<option value="extended" selected>' in html
	status, _h, page = body(post(box, **dict(wrong, lists_cables="")))
	assert status == 400 and 'value="DE, be"' in page
	assert conf.read_text() == "TERRESTRIAL_COUNTRIES=nl\n"


def test_an_explicit_all_satellites_is_kept_where_all_is_the_default(tv, box, tmp_path, monkeypatch):
	"""The choice "All satellites" writes POSITIONS=all also on a box where all is the default, so the
	choice survives a change of the default of the box (the limits of a weak box are provisional); only "Default of
	this box" removes the key. The same on the TV and on the phone page."""
	s, conf = settings(tv, tmp_path, monkeypatch, "POSITIONS=19.2E\n")
	monkeypatch.setattr(tv.uploader, "box_strength", lambda *a, **k: "strong")
	s.c.lists_satellites.value = "all"
	s.save()
	assert "POSITIONS=all\n" in conf.read_text()
	s.c.lists_satellites.value = "default"
	s.save()
	assert "POSITIONS" not in (conf.read_text() if conf.exists() else "")
	monkeypatch.setattr(wc.uploader, "LISTS_CONF", str(conf))
	got, problem = wc.apply_lists_form({"has_lists": "1", "lists_satellites": "all"})
	assert problem == "" and got == {"POSITIONS": "all"}


def test_the_proposal_of_countries_removes_the_key_on_the_phone_page_too(box, tmp_path, monkeypatch):
	"""The proposal is the default of cable and terrestrial on every box: "auto" typed on the phone page removes the key,
	as Proposal on the TV does, unless COUNTRIES= of the script would otherwise decide (then auto is kept)."""
	conf = tmp_path / "channel-lists-update.conf"
	conf.write_text("TERRESTRIAL_COUNTRIES=de\nURL=https://example.org\n")
	monkeypatch.setattr(wc.uploader, "LISTS_CONF", str(conf))
	got, problem = wc.apply_lists_form({"has_lists": "1", "lists_terrestrial": "auto"})
	assert problem == "" and got == {"TERRESTRIAL_COUNTRIES": None}
	conf.write_text("COUNTRIES=de\n")
	got, _problem = wc.apply_lists_form({"has_lists": "1", "lists_terrestrial": "AUTO"})
	assert got == {"TERRESTRIAL_COUNTRIES": "auto"}
	got, _problem = wc.apply_lists_form({"has_lists": "1", "lists_terrestrial": "all"})
	assert got == {"TERRESTRIAL_COUNTRIES": "all"}


def test_the_tuners_from_the_settings_when_enigma2_gives_no_satellites(tv, tmp_path, monkeypatch):
	"""An image that does not read the form of the keys of the tuner setup (the keys of OpenATV, config.Nims.N.dvbs.*,
	on an image that reads config.Nims.N.* only, or the other way round) gives no satellites: the tuners of the lists
	come from the settings file then, both forms (as channel-lists-update.sh and the lite plugin read them)."""
	class NoSatellites:
		def getNimListOfType(self, kind):
			return [0]

		def getSatListForNim(self, slot):
			return []

		def getRotorSatListForNim(self, slot):
			return []

	settings_file = tmp_path / "settings"
	settings_file.write_text("config.Nims.0.dvbs.diseqcA=192\nconfig.Nims.0.dvbs.diseqcB=130\n")
	monkeypatch.setattr(tv, "nimmanager", NoSatellites())
	monkeypatch.setattr(tv, "configured_satellites", lambda: [])
	monkeypatch.setattr(tv.uploader, "ENIGMA2_SETTINGS", str(settings_file))
	assert tv.lists_tuners() == {"positions": [130, 192], "rotor": False, "site": None}
	settings_file.write_text("")
	assert tv.lists_tuners() == {"positions": [], "rotor": False, "site": None}
