"""The question on the TV after "Contribute scans" was switched on from the settings page: it names what the receiver will
send and when, with the values that Yes then switches on."""
import textwrap

import pytest

from test_receiver_web import body, box, browser, confirm_box, save_without_key, up, wc  # noqa: F401  (box: fixture)
from test_i18n import LANGUAGES, mo_dir

import i18n
import layout


def off(box):
	"""Contributing off, and the page saved everything else of the form of save_without_key once."""
	confirm_box(box)
	save_without_key(box, contribute="")
	assert not box["web"].pending.waiting()


def test_the_question_names_the_values_that_were_saved_while_contributing_was_off(box):
	"""While contributing is off, the channel list as source, the channels and a daily schedule are saved without a
	question, as switching it on asks. That question showed a fixed text without them."""
	off(box)
	save_without_key(box, contribute="", schedule="daily", source="lamedb", services="yes", time="04:20")
	assert not box["web"].pending.waiting()
	save_without_key(box, contribute="yes", schedule="daily", source="lamedb", services="yes", time="04:20")
	lines = box["web"].pending.waiting()["lines"]
	assert lines[:-2] == ["Contribute scans: on", "Automatic scan: Daily, 04:20", "Scan type: No scan: the box's channel list",
		"Send right after the scan: on", "Send the channels too: on", "Receiver name: vusolo4k", "Country: Netherlands (NL)"]
	assert lines[-2].startswith("Public: your GitHub name") and layout.CONSENT_PROVIDERS not in lines[-2]
	assert lines[-1].startswith("Never: ")


def test_the_question_names_shared_cable_the_dishes_and_a_scan_that_does_more(box):
	off(box)
	s, sections = wc.load_settings(str(box["conf"]))
	new = up.normalize(dict(s, share_cable=True, cable_provider="Cablenet", dishes="192=85-90;235=>120", name="", region="DE", only_satellite=False))
	scan = wc._scan_with(sections, source="full", positioner=True, upload=False)
	lines = wc.describe(wc.sensitive_diff(s, sections, new, layout.apply_contribute(scan, True, "off")), s, sections)
	assert ", ".join(lines[:-3]) == ", ".join(["Contribute scans: on", "Automatic scan: Not automatically",
		"Scan type: full scan, channel list restored afterwards", "Also scan behind a positioner: on",
		"Receiver name: " + up.box_model(), "Country: Germany (DE)", "Dish 19.2E: 85\u201390 cm, Dish 23.5E: more than 120 cm",
		"Share cable transponders and channels: on (Cablenet)"])
	assert len(lines) < 11 and all(len(x) <= 70 for x in lines[:-3])  # short ones share a line, so that the warning fits
	assert layout.CONSENT_PROVIDERS in lines[-3] and lines[-1] == layout.SHARE_WARNING


def test_yes_switches_on_what_the_question_said(box):
	"""Between the question and Yes any device on the network can save other values (contributing is still off, so they do
	not wait): Yes is for what the TV shows."""
	off(box)
	save_without_key(box, contribute="yes", schedule="off", source="scan")
	item = box["web"].pending.waiting()
	assert "Automatic scan: Not automatically" in item["lines"] and not any(x.startswith("Send the channels") for x in item["lines"])
	save_without_key(box, contribute="", schedule="daily", source="lamedb", services="yes", name="other-name", region="BE")
	assert box["web"].pending.waiting()["id"] == item["id"]
	assert box["web"].confirm(item["id"], True)
	s, sections = up.load_config(str(box["conf"]))
	assert sections["plugin"]["contribute"] == "yes" and sections["scan"]["schedule"] == "off" and sections["scan"]["source"] == "scan"
	assert s["services"] is False and s["name"] == "vusolo4k" and s["region"] == "NL"


@pytest.mark.parametrize("both", [False, True])
@pytest.mark.parametrize("lang", LANGUAGES)
def test_the_question_fits_on_the_tv_in_every_language(lang, both, tmp_path):
	"""A MessageBox can not scroll. 70 characters of 22 pixels high fill about 770 of the 1280 pixels; 20 lines with the two
	answers below fit in the 720 of an HD skin."""
	old = up.normalize({"region": "NL", "name": "vusolo4k", "dishes": "192=85-90"})
	new = up.normalize(dict(old, share_cable=True, share_terrestrial=both, only_satellite=False, services=True))
	on = layout.apply_contribute(wc._scan_with({}, source="lamedb", positioner=True), True, "weekly")
	i18n.set_language(lang, mo_dir(tmp_path, lang))
	try:
		text = i18n._("Apply these changes made on the web page of Channel Lists Update?") + "\n\n" + "\n".join(
			wc.describe(wc.sensitive_diff(old, {}, new, on), old, {}))
	finally:
		i18n.set_language(None)
	assert sum(len(textwrap.wrap(part, 70)) or 1 for part in text.split("\n")) <= 20, text


def test_the_page_says_that_what_scans_or_sends_more_waits_for_the_tv(box):
	confirm_box(box)
	text = body(browser(box).request("GET", {}))[2]
	assert "everything that makes the receiver scan or send more" in text
