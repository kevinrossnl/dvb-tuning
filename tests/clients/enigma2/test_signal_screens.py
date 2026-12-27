"""The dish sizes and the weak transponders on the screens and the phone page (layout.py, webconfig.py)."""
import os
import sys

from test_receiver import PLUGIN, RECEIVER, load
from test_receiver_web import body, box, full_form, get, post, wc  # noqa: F401  (box is a fixture)

sys.path[:0] = [PLUGIN, RECEIVER]
import layout  # noqa: E402
import scanlogic  # noqa: E402
import selftest  # noqa: E402

up = load("channel_lists_update", os.path.join(RECEIVER, "channel_lists_update.py"))


def test_dish_choices_require_a_choice_and_offer_dont_know():
	choices = layout.dish_choices()
	assert choices[0] == ("", "Choose") and choices[-1] == ("unknown", "Don't know")
	assert [v for v, _t in choices[1:]] == list(scanlogic.DISH_SIZES)
	assert dict(choices)["65-70"] == "65\u201370 cm" and dict(choices)[">120"] == "more than 120 cm"


def test_dish_labels():
	assert layout.dish_label("192") == "Dish 19.2E"
	assert layout.dish_label("192,235") == "Dish 19.2E, 23.5E"
	assert layout.dish_label("130,192,235,282") == "Dish 13.0E\u201328.2E (4)"
	assert layout.dish_label("m:-50,130") == "Motor dish 5.0W, 13.0E"


def test_dish_rows_have_a_description():
	v = {"contribute": True, "dishes": ["192,235"], "dish_positions": [192, 235], "region": "NL", "dish_sizes": {}}
	assert "Required" in layout.descriptions("dishes", v)["dish:192,235"]
	assert layout.descriptions("dishlayout", v)["pos:192"] and layout.descriptions("contribute", v)["dishes"]


def test_the_line_dishes_says_what_is_chosen():
	v = {"dishes": ["192,235", "m:-50"], "dish_sizes": {"192,235": "75-80"}}
	assert layout.values_of("contribute", v)["dishes"] == "Choose"
	v["dish_sizes"]["m:-50"] = "unknown"
	assert layout.values_of("contribute", v)["dishes"] == "2 dishes"
	assert layout.values_of("consent", {"dishes": ["192"], "dish_sizes": {"192": "75-80"}})["dishes"] == "75\u201380 cm"


def test_dish_number_choices():
	assert layout.dish_number_choices(3) == [("1", "Dish 1"), ("2", "Dish 2"), ("3", "Dish 3")]


def test_weak_text():
	assert layout.weak_text([]) == ""
	text = layout.weak_text([("19.2E", 11229, "V", 0.4), ("23.5E", 12070, "H", 2.0)], 12)
	assert text.startswith("12 transponders lock with little margin") and "19.2E 11229 V: 0.4 dB" in text and "and 10 more" in text


def test_the_self_test_report_names_the_weak_transponders():
	state = {"scan": {"time": 0, "ok": True, "message": "2 transponders locked", "weak": [["19.2E", 11229, "V", 0.4]], "weak_count": 3}}
	lines = [t for _st, area, t in selftest.last_runs(state) if area == "signal"]
	assert lines == ["little margin in the last scan (dB above the SNR needed): 19.2E 11229 V 0.4 dB and 2 more"]


def test_consent_says_that_dish_sizes_and_signal_become_public():
	assert "dish sizes" in layout.CONSENT_TEXT and "signal" in layout.CONSENT_TEXT


def test_phone_page_lays_out_the_dishes(box):
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, dishes="130,192=60;m:-50=unknown"), sections)
	text = body(get(box))[2]
	assert 'name="pos:130"' in text and 'name="pos:192"' in text and 'name="pos:-50"' not in text  # a motor is one dish
	status, _headers, text = body(post(box, **full_form(box, **{"pos:130": "1", "pos:192": "2"})))
	assert status in (200, 303), text
	assert up.load_config(str(box["conf"]))[0]["dishes"] == "130=?;192=?;m:-50=unknown"  # new dishes: choose their size
	status, _headers, text = body(post(box, **full_form(box, **{"pos:130": "1", "pos:192": "1", "dish:130,192": "100"})))
	assert up.load_config(str(box["conf"]))[0]["dishes"] == "130,192=100;m:-50=unknown"
	status, _headers, text = body(post(box, **full_form(box, **{"pos:130": "x"})))
	assert status == 400


def test_phone_page_chooses_the_size_of_every_dish(box):
	s, sections = up.load_config(str(box["conf"]))
	up.save_config(str(box["conf"]), dict(s, dishes="130,192=?;m:-50=?"), sections)
	text = body(get(box))[2]
	assert 'name="dish:130,192"' in text and 'name="dish:m:-50"' in text and layout.DISH_MISSING in text
	status, _headers, text = body(post(box, **full_form(box, **{"dish:130,192": "75-80", "dish:m:-50": "unknown"})))
	assert status in (200, 303), text
	assert up.load_config(str(box["conf"]))[0]["dishes"] == "130,192=75-80;m:-50=unknown"
	status, _headers, text = body(post(box, **full_form(box, **{"dish:130,192": "80cm"})))
	assert status == 400 and "unknown dish size" in text


# --- the TV: dish sizes and the layout by hand (plugin.Settings with the enigma2 stand-ins of test_setup_ux) -----------

from test_setup_ux import tv, write_conf  # noqa: E402,F401  (tv: fixture)

QUAD = [{"positions": [130, 192, 235, 282], "motor": False}]


def tv_settings(tv, monkeypatch, conf="[upload]\nregion = NL\n"):
	monkeypatch.setattr(tv, "box_dishes", lambda: [dict(d) for d in QUAD])
	write_conf(tv, conf)
	return tv.Settings()


def test_tv_asks_the_size_of_the_derived_dish(tv, monkeypatch):
	settings = tv_settings(tv, monkeypatch)
	assert [k for k, _e in settings.dishes] == ["130,192,235,282"] and not settings.changed()
	assert settings.collect()[0]["dishes"] == "130,192,235,282=?"
	settings.element("dish:130,192,235,282").value = "75-80"
	assert settings.collect()[0]["dishes"] == "130,192,235,282=75-80"


def test_tv_splits_a_dish_by_hand_and_asks_the_size_of_the_new_dishes(tv, monkeypatch):
	settings = tv_settings(tv, monkeypatch, "[upload]\nregion = NL\ndishes = 130,192,235,282=75-80\n")
	assert settings.values()["dish_positions"] == [130, 192, 235, 282]
	settings.element("pos:130").value = "2"
	v = settings.values()
	assert v["dishes"] == ["130", "192,235,282"] and v["dish_sizes"] == {}
	settings.element("dish:130").value = "60"
	settings.element("dish:192,235,282").value = "100"
	assert settings.collect()[0]["dishes"] == "130=60;192,235,282=100"
	settings.element("pos:130").value = "1"  # back together: the size of before is still known
	assert settings.collect()[0]["dishes"] == "130,192,235,282=75-80"


def test_tv_keeps_a_layout_by_hand_while_it_fits_the_tuners(tv, monkeypatch):
	settings = tv_settings(tv, monkeypatch, "[upload]\nregion = NL\ndishes = 130,282=60;192,235=85-90\n")
	assert [k for k, _e in settings.dishes] == ["130,282", "192,235"] and not settings.changed()
	assert {p: e.value for p, e in settings.positions} == {130: "1", 192: "2", 235: "2", 282: "1"}


# --- the phone page without dishes saved by the TV: the derived dishes, none chosen yet ---------------------------------

TWO = [{"positions": [192, 235], "motor": False}, {"positions": [3550], "motor": False}]


def test_phone_page_offers_the_derived_dishes_when_none_are_saved(box):
	box["web"].dishes = lambda: [dict(d) for d in TWO]
	text = body(get(box))[2]
	assert 'name="dish:192,235"' in text and 'name="dish:-50"' in text and layout.DISH_MISSING in text
	assert 'name="pos:192"' in text and 'name="pos:-50"' in text  # which dish each satellite is on, as on the TV
	status, _headers, text = body(post(box, **full_form(box, **{"dish:192,235": "75-80", "dish:-50": "unknown"})))
	assert status in (200, 303), text
	assert up.load_config(str(box["conf"]))[0]["dishes"] == "-50=unknown;192,235=75-80"


def test_phone_page_without_a_dish_choice_saves_but_stops_the_upload(box):
	box["web"].dishes = lambda: [dict(d) for d in TWO]
	status, _headers, text = body(post(box, **full_form(box)))
	assert status in (200, 303), text
	s = up.load_config(str(box["conf"]))[0]
	assert s["dishes"] == "-50=?;192,235=?"
	assert getattr(up.settings_problem(dict(s, token="x")), "field", None) == "dishes"  # no silent upload without dishes
	assert layout.DISH_MISSING in body(get(box))[2]


def test_the_plugin_uploads_with_the_derived_dishes_not_chosen(tv, monkeypatch):
	monkeypatch.setattr(tv, "box_dishes", lambda: [dict(d) for d in QUAD])
	s = tv.upload_settings({"dishes": ""})
	assert s["dishes"] == "130,192,235,282=?"
	assert tv.upload_settings({"dishes": "130,192,235,282=60"})["dishes"] == "130,192,235,282=60"
	monkeypatch.setattr(tv, "box_dishes", lambda: 1 / 0)  # the tuner setup can not be read: the settings as saved
	assert tv.upload_settings({"dishes": ""})["dishes"] == ""
