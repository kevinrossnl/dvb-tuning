"""While a change waits for Yes on the TV (or the sign-in with GitHub waits), the phone page refreshes itself; that
page has no settings form, so nothing typed is lost by the refresh. The change can be withdrawn there."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_receiver_web import body, box, browser, confirm_box, save_without_key, wc  # noqa: E402,F401
import test_receiver_web as trw  # noqa: E402


def test_the_waiting_page_has_no_settings_form(box):
	confirm_box(box)
	status, headers, text = save_without_key(box, upstream="someone/else")
	assert 'http-equiv="refresh"' in text and 'name="action" value="save"' not in text and 'name="dish"' not in text
	assert "Look at the TV and choose Yes." in text and "Waiting for Yes on the TV (5 min left)." in text
	assert "This page refreshes itself." in text and wc.CONFIRM_TRUTH.split(";")[0] in text
	again = body(browser(box).request("GET", {}))[2]
	assert 'http-equiv="refresh"' in again and 'name="action" value="save"' not in again
	assert 'name="action" value="confirm_withdraw"' in again


def test_after_the_answer_the_form_is_back_without_a_refresh(box):
	confirm_box(box)
	save_without_key(box, upstream="someone/else")
	box["web"].confirm(box["web"].pending.waiting()["id"], True)
	text = body(browser(box).request("GET", {}))[2]
	assert "Confirmed on the TV and applied" in text and 'name="action" value="save"' in text and 'http-equiv="refresh"' not in text


def test_a_waiting_change_can_be_withdrawn_on_the_phone(box):
	confirm_box(box)
	save_without_key(box, upstream="someone/else")
	item = box["web"].pending.waiting()
	status, headers, text = body(browser(box).post({"action": ["confirm_withdraw"]}))
	assert box["web"].pending.waiting() is None and not box["web"].confirm(item["id"], True)
	assert "Withdrawn; nothing was changed." in text and 'name="action" value="save"' in text
	assert trw.up.load_config(str(box["conf"]))[0]["upstream"] == "tester/dvbgen"


def test_the_sign_in_waits_on_a_page_without_the_form(box):
	class Waiting:
		def snapshot(self):
			return {"state": "waiting", "user_code": "WDJB-MJHT", "uri": "https://github.com/login/device", "remaining": 600}

	box["web"].github = Waiting()
	text = body(trw.get(box))[2]
	assert "WDJB-MJHT" in text and 'http-equiv="refresh"' in text and 'name="action" value="save"' not in text
	assert 'name="action" value="github_cancel"' in text
