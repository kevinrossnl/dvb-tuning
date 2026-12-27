"""Linking with GitHub, against a GitHub that is made up: nothing here has a real account or token."""
import re

import pytest
from conftest import CHOICE, GITHUB, MAIN, QUESTION, part, settings
from dvb_testfarm.screens import Description
from dvb_testfarm.wait import wait_until
from fakegithub import TOKEN

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

TOKEN_FILE = "/etc/enigma2/channellistsupdate.token"
LINK = Description("link", shows="LinkScreen")
CONSENT = Description("consent", shows="ConsentScreen")
READY = settings(upload={"region": "NL", "dishes": "100=75-80"}, plugin={"asked": "yes", "contribute": "no"})


def switch_on(box):
	"""Contribute scans, on, agree. -> the screen with the code."""
	screen = box.enter(box.open(), "Contribute scans", "contribute")
	consent = screen.press("right", opens=CONSENT)
	assert "Public:" in consent.read().texts["intro"]
	return consent.press("green", opens=LINK)


def holds_token(box):
	"""Files with the token in them, outside the fake GitHub."""
	out = box.dut.run(["sh", "-c", "grep -rlF %s /etc /tmp /home /var /usr/lib/enigma2 2>/dev/null" % TOKEN], timeout=60).stdout
	return sorted(p for p in out.split() if not p.startswith(GITHUB))


def test_link_with_the_code(start_box):
	"""The code is on the screen; once GitHub agrees the receiver is linked, and the token is only in its own file."""
	box = start_box(conf=READY)
	link = switch_on(box)
	wait_until(lambda: link.read().texts.get("code") == "ABCD-1234", 30, "the code")
	link.picture("the code")
	assert "github.com/login/device" in link.read().texts["text"]
	assert box.read(TOKEN_FILE) is None
	box.github.say(signin="accepted")
	screen = box.screens.wait_for(part("contribute"), timeout=40)
	wait_until(lambda: dict(map(tuple, box.lines(screen))).get("GitHub", "").startswith("example-user"), 30, "the account")
	screen.press("green")
	box.screens.wait_for(MAIN)
	assert holds_token(box) == [TOKEN_FILE]
	assert box.dut.run(["stat", "-c", "%a", TOKEN_FILE]).stdout.strip() == "600"
	assert re.search(r"(?m)^contribute = yes$", box.conf())
	assert {r["host"] for r in box.github.requests() if r["token"]} == {"api.github.com"}
	# an update after that still goes without the token
	asked = len(box.github.requests())
	assert box.cli("--update-satellites").code == 0
	assert not any(r["token"] for r in box.github.requests()[asked:])


@pytest.mark.parametrize("end", ["denied", "cancelled"])
def test_not_linked(start_box, end):
	"""Refused on GitHub, or EXIT on the TV: contributing stays off and there is no token."""
	box = start_box(conf=READY)
	link = switch_on(box)
	wait_until(lambda: link.read().texts.get("code") == "ABCD-1234", 30, "the code")
	if end == "denied":
		box.github.say(signin="denied")
		wait_until(lambda: link.read().texts.get("status", "").startswith("Error:"), 30, "the message")
	link.press("exit")
	screen = box.screens.wait_for(part("contribute"))
	assert screen.read().line[1].lower() in ("off", "no"), screen.read()
	if end == "cancelled":  # GitHub agrees too late
		box.github.say(signin="accepted")
		with pytest.raises(TimeoutError):
			wait_until(lambda: box.read(TOKEN_FILE) is not None, 8, "a token")
	assert holds_token(box) == []


def test_consent_refused(start_box):
	"""RED on the consent screen: off, and GitHub was never asked for a code."""
	box = start_box(conf=READY)
	screen = box.enter(box.open(), "Contribute scans", "contribute")
	screen.press("right", opens=CONSENT).press("red")
	assert box.screens.wait_for(part("contribute")).read().line[1].lower() in ("off", "no")
	assert not any(r["host"] == "github.com" for r in box.github.requests())


def test_project_that_is_not_public(start_box):
	"""As it is now: the screens say so, and linking offers only a token."""
	box = start_box(conf=READY)
	box.github.say(private=True)
	main = box.open()
	wait_until(lambda: "not public yet" in main.read().texts["status"], 30, "the message")
	screen = box.enter(main, "Contribute scans", "contribute")
	link = screen.press("right", opens=CONSENT).press("green", opens=LINK)
	wait_until(lambda: "not public" in link.read().texts.get("text", ""), 20, "the message")
	link.picture("not public")
	assert link.read().cut_off == []
	assert not any(r["host"] == "github.com" for r in box.github.requests())


def test_remove_the_link(start_box):
	"""Remove the link: the file with the token goes, and the token is nowhere else."""
	box = start_box(conf=settings(upload={"region": "NL", "dishes": "100=75-80"}, plugin={"asked": "yes", "contribute": "yes"}),
		files={TOKEN_FILE: TOKEN.encode() + b"\n"})
	assert holds_token(box) == [TOKEN_FILE]
	screen = box.enter(box.open(), "Contribute scans", "contribute")
	choice = box.go(screen, "GitHub").press("ok", opens=CHOICE)
	question = choice.press("down", "ok", opens=QUESTION)
	question.press("up", "ok")
	wait_until(lambda: box.read(TOKEN_FILE) is None, 10, "the token to go")
	assert holds_token(box) == []
