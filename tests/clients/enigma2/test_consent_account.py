"""The consent text names what an upload publishes besides the scan: the first upload of an account writes account.json (login
and account number), and the description or the signal values hold the name of the tuner."""
import pytest

from test_receiver import up
from test_receiver_web import body, box, browser, confirm_box, save_without_key  # noqa: F401  (box: fixture)

import layout

SENTENCE = "Also public: the number of your GitHub account and the name of the tuner."


def test_an_upload_holds_the_account_number_and_the_tuner_name():
	assert b'"id": 12345' in up.account_json("anna", 12345)
	s = up.normalize({"name": "vusolo4k", "region": "NL"})
	described = up.description(s, [192], "2026-12-23", "test", "anna", dishes=[{"positions": [192], "size": "85-90"}], tuner="AVL6222")
	assert b'"tuner": "AVL6222"' in described


@pytest.mark.parametrize("source", ["scan", "full", "lamedb"])
def test_the_consent_text_names_both_in_the_line_of_what_becomes_public(source):
	public, never = layout.consent_text({"source": source}, 0, (3, 30)).split("\n")[-2:]
	assert public.startswith("Public: ") and SENTENCE in public and never.startswith("Never: ")


def test_the_settings_page_and_the_question_on_the_tv_name_both(box):  # noqa: F811
	confirm_box(box)
	assert SENTENCE in body(browser(box).request("GET", {}))[2]
	save_without_key(box, contribute="")
	save_without_key(box, contribute="yes")
	assert SENTENCE in box["web"].pending.waiting()["lines"][-2]
