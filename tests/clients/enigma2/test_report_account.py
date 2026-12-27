"""The report of the self-test goes into a public GitHub issue (filled in by the link, the QR code or a copy) and
may be passed on in a forum. It named the GitHub user of the token ("token accepted (user ...)", "fork .../dvb-tuning"),
which nothing in the report needs: what helps is whether the fork belongs to the user of the token. The account is
written as <account>, another owner of the fork as <other account>."""
from test_user_first import selftest, up

M = up.Message
N_ = up.N_


def results():
	return [
		(selftest.OK, "account", M(N_("token accepted (user %(user)s, written as contributor)"), user="Example-Test1")),
		(selftest.OK, "account", M(N_("fork %(fork)s found"), fork="Example-Test1/dvb-tuning")),
		(selftest.FAIL, "account", M(N_("the token cannot write to the fork %(fork)s (it needs Contents read and write on it)"),
			fork="some-org/dvb-tuning")),
		(selftest.OK, "repository", M(N_("%(repo)s: satellites.xml downloaded, %(size)d KB"), repo="kevinrossnl/dvb-tuning", size=400)),
	]


def test_the_report_names_no_github_account():
	report = selftest.report_markdown(results())
	assert "Example-Test1" not in report and "example-test1" not in report.lower() and "some-org" not in report
	assert "token accepted (user <account>, written as contributor)" in report
	assert "fork <account>/dvb-tuning found" in report
	assert "the token cannot write to the fork <other account>/dvb-tuning" in report
	assert "kevinrossnl/dvb-tuning: satellites.xml downloaded" in report  # the project itself stays


def test_the_qr_link_names_no_github_account():
	url = selftest.qr_issue_url("kevinrossnl/dvb-tuning", "Receiver problem", results())
	assert "Example-Test1" not in url and "some-org" not in url
