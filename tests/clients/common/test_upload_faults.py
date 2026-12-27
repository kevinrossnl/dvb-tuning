"""An upload that half worked, a pull request the maintainer closed, a renamed fork, and an answer of GitHub that is about
GitHub and not about the token. Everything against the FakeAPI."""
import json

import pytest

from test_receiver import FakeAPI, LAMEDB5, fork_of, settings, up, write

ACCOUNT = "inputs/receivers/anna/account.json"


def upload(api, tmp_path, date, out=None, text=LAMEDB5, **kw):
	return up.run(settings(mode="pr", tmp=tmp_path, **kw), write(tmp_path, text), transport=api, out=(out if out is not None else []).append,
		date=date, sleep=lambda t: None)


class Once(FakeAPI):
	"""The first request with this method and end of the path gets another answer (or raises it)."""

	def __init__(self, *a, method="PUT", path="", answer=(500, b""), **k):
		super().__init__(*a, **k)
		self.method, self.path, self.answer = method, path, answer

	def __call__(self, method, url, headers, body, timeout):
		if self.answer and method == self.method and url.endswith(self.path):
			answer, self.answer = self.answer, None
			if isinstance(answer, Exception):
				raise answer
			return answer
		return super().__call__(method, url, headers, body, timeout)


# --- account.json ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["pr", "direct"])
def test_an_account_json_that_failed_is_written_by_the_next_run(tmp_path, mode):
	"""The scan and its description were there, so the next run saw nothing to do; the check of the pull request asks for
	the file and the contribution hung."""
	user = "anna" if mode == "pr" else "tester"
	api = Once(user=user, path="/account.json")
	if mode == "pr":
		fork_of(api)
	kw = dict(mode=mode)
	def run(date):
		return up.run(settings(tmp=tmp_path, **kw), write(tmp_path), transport=api, out=lambda t: None, date=date, sleep=lambda t: None)
	with pytest.raises(up.UploadError):
		run("2026-12-11")
	r = run("2026-12-12")
	files = api.repos["anna/dvbgen"]["branches"]["receiver/vusolo4k"] if mode == "pr" else api.branches["main"]
	assert json.loads(files["inputs/receivers/%s/account.json" % user])["login"] == user
	assert r["unchanged"] is False and r["uploaded"] == [] and "account.json" in up.result_text(r)
	assert api.commits == 3 and len(api.pulls) == (1 if mode == "pr" else 0)
	assert run("2026-12-13")["unchanged"] is True and api.commits == 3


def test_without_the_account_id_an_unchanged_scan_stays_unchanged(tmp_path):
	api = FakeAPI(user="anna", fail={("GET", "/user"): 403})
	fork_of(api)
	upload(api, tmp_path, "2026-12-11", fork_owner="anna")
	assert upload(api, tmp_path, "2026-12-12", fork_owner="anna")["unchanged"] is True and api.commits == 2


# --- a pull request that was closed without merging -------------------------------------------------------------------------

def test_a_closed_pull_request_is_not_opened_again(tmp_path):
	api, out = FakeAPI(user="anna"), []
	fork_of(api)
	upload(api, tmp_path, "2026-12-11")
	upload(api, tmp_path, "2026-12-12")
	api.pulls[0]["state"] = "closed"
	for day in ("2026-12-18", "2026-12-25"):
		r = upload(api, tmp_path, day, out)
		assert len(api.pulls) == 1 and r["unchanged"] is True
	assert any("closed" in line and api.pulls[0]["html_url"] in line for line in out)
	assert "closed" in up.result_text(r) and "already has" not in up.result_text(r)
	# another scan is something new to look at
	upload(api, tmp_path, "2026-12-26", text=LAMEDB5.replace("22000000:1:2:192", "27500000:1:2:192"))
	assert len(api.pulls) == 2


# --- a fork with another name -----------------------------------------------------------------------------------------------

def test_a_renamed_fork_takes_the_upload(tmp_path):
	"""GitHub redirects reads of the old name only: the test said "fork found" and every upload failed with HTTP 307."""
	api = FakeAPI(user="anna")
	fork_of(api)
	api.repos["anna/my-lists"] = api.repos.pop("anna/dvbgen")
	api.moved["anna/dvbgen"] = "anna/my-lists"
	ok, lines = up.test_connection(settings(mode="pr", tmp=tmp_path), api)
	assert ok and any("fork anna/my-lists found" in text for _state, text in lines)
	r = upload(api, tmp_path, "2026-12-11")
	assert r["repo"] == "anna/my-lists" and ACCOUNT in api.repos["anna/my-lists"]["branches"]["receiver/vusolo4k"]
	assert len(api.pulls) == 1
	assert upload(api, tmp_path, "2026-12-12")["unchanged"] is True


# --- an answer about GitHub, not about the token ------------------------------------------------------------------------------

class WithHeaders:
	gives_headers = True

	def __init__(self, status, message="", headers=None):
		self.answer = status, json.dumps({"message": message}).encode(), headers or {}

	def __call__(self, method, url, headers, body, timeout, response_headers=None):
		status, raw, got = self.answer
		if response_headers is not None:
			response_headers.update(got)
		return status, raw


@pytest.mark.parametrize("answer", [
	WithHeaders(403, "API rate limit exceeded for user ID 1.", {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1"}),
	WithHeaders(403, "You have exceeded a secondary rate limit.", {"retry-after": "600"}),
	WithHeaders(403, "You have exceeded a secondary rate limit."), WithHeaders(429)],
	ids=["limit", "secondary", "no-headers", "429"])
def test_the_rate_limit_is_not_a_fault_of_the_token(answer):
	with pytest.raises(up.TemporaryError, match="rate limit was reached") as e:
		up.api_call(settings(), answer, "GET", "/user")
	assert "token" not in str(e.value) and "60 per hour" not in str(e.value) and e.value.status in (403, 429)
	assert ("10 minutes" in str(e.value)) == ("retry-after" in answer.answer[2])
	with pytest.raises(up.TemporaryError):  # not "the token can not read its user": the fork owner is no way out
		up.account(settings(mode="pr", fork_owner="anna"), answer)


def test_a_server_error_is_worth_another_try():
	with pytest.raises(up.TemporaryError, match=r"HTTP 502.*\(a server error\)"):
		up.api_call(settings(), WithHeaders(502), "GET", "/user")


def test_a_refused_token_stays_a_refused_token():
	with pytest.raises(up.UploadError, match="write access") as e:
		up.api_call(settings(), WithHeaders(403, "Resource not accessible", {"x-ratelimit-remaining": "12"}), "GET", "/user")
	assert not isinstance(e.value, up.TemporaryError)


# --- Sign in with GitHub on a connection that drops -------------------------------------------------------------------------

def sign_in(answers, expires_in=900):
	now = [0]
	def transport(method, url, headers, body, timeout):
		answer = answers.pop(0) if len(answers) > 1 else answers[0]
		if isinstance(answer, Exception):
			raise answer
		return answer[0], json.dumps(answer[1]).encode()
	def sleep(seconds):
		now[0] += seconds
	return up.poll_device_token("id", {"device_code": "d", "interval": 5, "expires_in": expires_in}, transport, sleep, lambda: now[0])


PENDING = (200, {"error": "authorization_pending"})


@pytest.mark.parametrize("fault", [TimeoutError("timed out"), OSError("network is unreachable"), (502, {}), (429, {})],
	ids=["timeout", "network", "502", "429"])
def test_the_sign_in_goes_on_after_a_short_fault(fault):
	assert sign_in([PENDING, fault, PENDING, (200, {"access_token": "gho_x"})]) == "gho_x"


def test_the_sign_in_ends_with_the_code_when_the_network_stays_away():
	with pytest.raises(up.UploadError, match="could not reach https://github.com: timed out"):
		sign_in([PENDING, TimeoutError("timed out")], expires_in=60)
	with pytest.raises(up.UploadError, match="expired"):
		sign_in([PENDING], expires_in=60)


# --- a damaged line of the scan -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("line", ["t:ffff0000:0001:0001,c::6875000:2:5:0:0:0", "t:eeee0000:0906:2210,t:x:0:5:5:3:2:4:4:2:0:0:0"])
def test_a_line_without_a_frequency_is_left_out(line):
	row = {"type": "c", "tsid": 1, "onid": 1, "nid": 1, "freq": 394000, "sr": 6875000, "fec": 0, "mod": 3}
	assert up.upload_si([row], line + "\n") == []
	assert up.upload_si([row], line + "\nt:ffff0000:0001:0001,c:394000:6875000:2:5:0:0:0\n") == [row]
