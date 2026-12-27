"""An upload that fails because the fork is behind and GitHub refuses to bring it up to date (a token without
the workflow permission, or "Update my fork automatically" off). The tool recognises it from GitHub's answer, the TV
asks what to do (do it myself with a link and a QR code, automatically from now on, later), and the phone page, the
status line and the report say the same."""
import re
import textwrap

import pytest

from test_receiver import FakeAPI, settings, stale_fork, write
from test_receiver_web import box, get, up, wc  # noqa: F401  (box: fixture)

import po_tools  # noqa: E402  (receiver/ is on the path through test_receiver_web)

layout = wc.layout

# GitHub's answers to merge-upstream when the token may not take over changed workflow files (the wording of GitHub
# differs per kind of token), and answers that have nothing to do with it.
OAUTH_403 = (403, "refusing to allow an OAuth App to create or update workflow `.github/workflows/ci.yml` without `workflow` scope")
PAT_422 = (422, "refusing to allow a Personal Access Token to create or update workflow `.github/workflows/ci.yml` without `workflow` scope")
APP_403 = (403, "refusing to allow a GitHub App to create or update workflow `.github/workflows/ci.yml` without `workflows` permission")
CONFLICT_409 = (409, "There are merge conflicts")
OTHER_422 = (422, "Branch not found")


class RefusingAPI(FakeAPI):
	"""FakeAPI whose merge-upstream answers with (status, message)."""

	def __init__(self, answer, **kw):
		super().__init__(**kw)
		self.answer = answer

	def __call__(self, method, url, headers, body, timeout):
		if method == "POST" and url.endswith("/merge-upstream"):
			status, message = self.answer
			return status, ('{"message": "%s"}' % message.replace("`", "\\u0060")).encode()
		return super().__call__(method, url, headers, body, timeout)


def stale(answer=None):
	api = stale_fork()
	if answer is not None:
		refusing = RefusingAPI(answer, user="anna", branches={})
		refusing.__dict__.update({k: v for k, v in api.__dict__.items() if k != "answer"})
		api = refusing
	api.foreign_sha = False
	return api


# --- the tool: recognising the situation from GitHub's answer ---------------------------------------------------

@pytest.mark.parametrize("status,message", [OAUTH_403, PAT_422, APP_403], ids=["oauth-403", "pat-422", "app-403"])
def test_a_refusal_for_lack_of_the_workflow_permission_is_recognised(status, message):
	assert up.workflow_refusal("GitHub refused (%d): %s" % (status, message))


@pytest.mark.parametrize("text", [CONFLICT_409[1], OTHER_422[1], up.SYNC_OFF, "", None,
	"could not reach api.github.com: timed out", "repository workflow-tools not found (404)"],
	ids=["conflict-409", "other-422", "sync-off", "empty", "none", "network", "404"])
def test_other_answers_are_not_a_workflow_refusal(text):
	assert not up.workflow_refusal(text)


@pytest.mark.parametrize("answer", [OAUTH_403, PAT_422, APP_403], ids=["oauth-403", "pat-422", "app-403"])
def test_a_fork_behind_that_github_may_not_update_is_reported_as_such(tmp_path, answer):
	api = stale(answer)
	with pytest.raises(up.ForkBehind) as e:
		up.run(settings(mode="pr", tmp=tmp_path, sync_fork=True), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert isinstance(e.value, up.UploadError)
	assert (e.value.fork, e.value.url, e.value.workflow) == ("anna/dvbgen", "https://github.com/anna/dvbgen", True)
	assert "receiver/vusolo4k" not in api.repos["anna/dvbgen"]["branches"] and not api.pulls


def test_a_fork_behind_with_update_my_fork_automatically_off(tmp_path):
	api = stale()
	with pytest.raises(up.ForkBehind) as e:
		up.run(settings(mode="pr", tmp=tmp_path, sync_fork=False), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert (e.value.fork, e.value.workflow) == ("anna/dvbgen", False)
	assert not any(u.endswith("/merge-upstream") for m, u in api.writes())


def test_another_refusal_of_merge_upstream_is_a_fork_behind_without_the_workflow_hint(tmp_path):
	api = stale(CONFLICT_409)
	with pytest.raises(up.ForkBehind) as e:
		up.run(settings(mode="pr", tmp=tmp_path, sync_fork=True), write(tmp_path), transport=api, out=lambda t: None, date="2026-12-13")
	assert e.value.workflow is False


def test_the_situation_is_recognised_from_the_saved_message(tmp_path):
	"""The plugin keeps only the message (state.json, the thread of the upload): it is recognised from it again."""
	for answer, sync, workflow in ((PAT_422, True, True), (None, False, False)):
		with pytest.raises(up.ForkBehind) as e:
			up.run(settings(mode="pr", tmp=tmp_path, sync_fork=sync), write(tmp_path), transport=stale(answer), out=lambda t: None,
				date="2026-12-13")
		for value in (e.value, up.message_of(e.value), str(e.value)):
			assert up.fork_behind(value) == {"fork": "anna/dvbgen", "url": "https://github.com/anna/dvbgen", "workflow": workflow}


@pytest.mark.parametrize("text", ["the access token was not accepted (401)", "uploaded 2 files", "", None,
	"busy: another update or upload is running"], ids=["401", "uploaded", "empty", "none", "busy"])
def test_other_failures_are_no_fork_behind(text):
	assert up.fork_behind(text) is None
	assert up.fork_behind(up.UploadError(text or "x")) is None


def test_a_token_of_sign_in_with_github_is_told_apart_from_a_token_made_by_hand():
	assert up.signed_in_token("gho_" + "a" * 36)
	for token in ("ghp_" + "a" * 36, "github_pat_" + "a" * 60, "", None, "s3cr3t"):
		assert not up.signed_in_token(token)


# --- the TV --------------------------------------------------------------------------------------------------------

def test_the_tv_offers_three_choices():
	assert [key for key, _label in layout.fork_choices()] == ["self", "auto", "later"]
	assert [label for _key, label in layout.fork_choices()] == ["Do it myself", "Automatically from now on", "Later"]


def test_automatically_signs_in_again_or_explains_the_token():
	assert layout.fork_auto_route("gho_" + "a" * 36, True) == "signin"
	assert layout.fork_auto_route("", True) == "signin"
	assert layout.fork_auto_route("ghp_" + "a" * 36, True) == "token"  # made by hand: which permission is missing
	assert layout.fork_auto_route("gho_" + "a" * 36, False) == "token"  # no sign-in possible (no client ID, private)


def test_the_message_says_what_happened_in_plain_words():
	assert layout.FORK_BEHIND == ("Not sent: your fork is behind. The project changed something in its automatic checks. "
		"Your copy (fork) on GitHub must therefore be updated once. The receiver may not do that itself now.")
	text = layout.fork_self_text("https://github.com/anna/dvb-tuning")
	assert "https://github.com/anna/dvb-tuning" in text and '"Sync fork"' in text and "Try again" in text


def tv_texts():
	return [layout.FORK_BEHIND, layout.fork_self_text("https://github.com/anna/dvb-tuning")] + [l for _k, l in layout.fork_choices()]


JARGON = re.compile(r"\b(branch|upstream|OAuth|merge|workflow|token|API|repository|pull request|scope|sync_fork|403|422)\b", re.I)


def test_the_tv_texts_have_no_jargon_and_explain_fork():
	assert not [t for t in tv_texts() if JARGON.search(t)]
	assert "copy (fork)" in layout.FORK_BEHIND


def test_the_token_text_names_the_missing_permission():
	assert "workflow" in layout.FORK_TOKEN and "Workflows" in layout.FORK_TOKEN and "phone" in layout.FORK_TOKEN


def wrapped(text, width):
	return sum(len(textwrap.wrap(part, width) or [""]) for part in text.split("\n"))


@pytest.mark.parametrize("lang", ["en"] + po_tools.languages())
def test_every_screen_has_at_most_six_lines(lang, tmp_path):
	from test_i18n import mo_dir
	import i18n
	try:
		if lang != "en":
			i18n.set_language(lang, mo_dir(tmp_path, lang))
		message = i18n._(layout.FORK_BEHIND)
		assert wrapped(message, 75) <= 6 and len(layout.fork_choices()) <= 6  # the question: a ChoiceBox
		assert wrapped(layout.fork_self_text("https://github.com/someone-long-name/dvb-tuning"), 50) <= 6  # next to the QR code
		assert wrapped(i18n._(layout.FORK_TOKEN), 75) <= 6
		status = layout.job_status({"upload": {"ok": False, "time": 1765000000, "message": "your fork a/b is behind c/d"}}, "upload")
		assert len(status) <= layout.STATUS_WIDTH and "%" not in status
	finally:
		i18n.set_language("en")


def test_the_status_line_and_the_result_say_the_fork_is_behind():
	message = str(up.ForkBehind("your fork anna/dvbgen is behind tester/dvbgen and a pull request from it could not be merged "
		"(not found (404)). Open https://github.com/anna/dvbgen on github.com, press \"Sync fork\" and upload again", "anna/dvbgen", False))
	line = layout.result_line(False, message, token=True)
	assert line == 'Failed: your fork on GitHub is behind; press "Sync fork" there'  # not "repository not found"
	status = layout.job_status({"upload": {"ok": False, "time": 0, "message": message}}, "upload")
	assert status.endswith("not sent: your fork is behind") and len(status) <= layout.STATUS_WIDTH
	assert layout.job_status({"upload": {"ok": False, "time": 0, "message": "busy"}}, "upload").endswith(", failed")


# --- the phone page -----------------------------------------------------------------------------------------------

FORK_MESSAGE = ("your fork anna/dvbgen is behind tester/dvbgen and GitHub refused to bring it up to date (refused): "
	"\"Update my fork automatically\" (sync_fork) needs a token with the workflow permission (x). Give the token that "
	"permission, or open https://github.com/anna/dvbgen on github.com, press \"Sync fork\" and upload again")


def test_the_phone_page_shows_the_message_with_the_link(box):
	box["web"].upload_state = lambda: {"ok": False, "time": 0, "message": FORK_MESSAGE}
	_status, _headers, html = get(box); html = html.decode("utf-8")
	assert "Your copy (fork) on GitHub must therefore be updated once" in html
	assert 'href="https://github.com/anna/dvbgen"' in html and "Sync fork" in html
	assert "Update my fork automatically" in html


def test_the_phone_page_says_nothing_without_a_fork_behind(box):
	for state in ({}, {"ok": True, "message": "uploaded"}, {"ok": False, "message": "the access token was not accepted (401)"}):
		box["web"].upload_state = lambda: state
		assert "Your copy (fork)" not in get(box)[2].decode("utf-8")


def test_the_phone_page_takes_a_new_token_when_the_token_was_made_by_hand(box):
	"""A token made by hand lacks "workflow": the page that the TV opens ("Token via phone") has a field for a new
	one, also while a token is saved."""
	box["web"].upload_state = lambda: {"ok": False, "time": 0, "message": FORK_MESSAGE}
	html = get(box)[2].decode("utf-8")
	assert 'name="token"' in html and 'New access token (with the permission "workflow")' in html.replace("&quot;", '"')
	box["token"].write_text("gho_" + "a" * 36)  # from Sign in with GitHub: linking again is the way, no field
	assert "New access token" not in get(box)[2].decode("utf-8")


def test_the_plugin_has_the_question_the_fork_screen_and_gives_the_page_the_last_upload(monkeypatch):
	import inspect
	from test_compat import full_enigma, load_plugin
	plugin = load_plugin(monkeypatch, full_enigma())
	for name in ("ask_fork_behind", "fork_automatically", "retry_upload", "switch_on_sync_fork"):
		assert callable(getattr(plugin.SubScreen, name))
	assert issubclass(plugin.ForkSyncScreen, plugin.QrScreen)
	assert "sync_fork" in inspect.signature(plugin.LinkScreen.__init__).parameters
	monkeypatch.setattr(plugin, "current_state", lambda: {"upload": {"ok": False, "message": FORK_MESSAGE}})
	assert plugin.web.upload_state()["message"] == FORK_MESSAGE
	source = inspect.getsource(plugin.SubScreen.uploaded)
	assert "fork_behind" in source and "ask_fork_behind" in source
