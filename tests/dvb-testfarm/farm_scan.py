"""Scanning and sending it in: what the pretended tuners receive ends up in a pull request at a GitHub that is made up, and that
pull request passes the check of the project itself (scripts/checks/receiver_pr.py)."""
import base64
import json
import os
import subprocess
import sys

import pytest
from conftest import CONF, QUESTION, REPO, WORK, part, settings, sh
from dvb_testfarm.modules import tables
from dvb_testfarm.modules.stream import PretendTuner, Transponder
from dvb_testfarm.report import evidence
from dvb_testfarm.wait import wait_until
from fakegithub import LOGIN, TOKEN, UPSTREAM
from farm_air import search
from farm_schedule import STANDBY, moment, standby, wake

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

RATE = 200_000
TOKEN_FILE = "/etc/enigma2/channellistsupdate.token"
FOLDER = "inputs/receivers/%s/" % LOGIN
DISH = "config.Nims.0.dvbs.diseqcA"
# On 19.2 east. (frequency, polarisation, symbol rate, TSID); the last one is in no list: only its provider names it.
AIR = {"first": (11493750, "h", 22000000, 1019), "second": (11361750, "h", 22000000, 1011), "third": (11953500, "h", 27500000, 1079)}
UNLISTED = (12246000, "h", 22000000, 1026)
SILENT = [(10743750, "h", 22000000), (12515250, "h", 22000000)]  # in the list, not on air
LIST = ('<?xml version="1.0" encoding="utf-8"?>\n<satellites>\n\t<sat name="Astra 1" flags="0" position="192">\n%s\t</sat>\n</satellites>\n' % "".join(
	'\t\t<transponder frequency="%d" symbol_rate="%d" polarization="%d" fec_inner="3" system="1" modulation="2"/>\n' % (f, r, "hv".index(p))
	for f, p, r, *_ in [*AIR.values(), *SILENT])).encode()
CABLES = b"""<?xml version="1.0" encoding="utf-8"?>
<cables>
	<cable name="Example cable" satfeed="false" flags="9" countrycode="NLD">
		<transponder frequency="306000" symbol_rate="6875000" fec_inner="0" modulation="3"/>
		<transponder frequency="314000" symbol_rate="6875000" fec_inner="0" modulation="3"/>
	</cable>
</cables>
"""
TERRESTRIAL = b"""<?xml version="1.0" encoding="utf-8"?>
<locations>
	<terrestrial name="Example region" flags="5" countrycode="NLD">
		<transponder centre_frequency="474000000" bandwidth="0" constellation="3" system="1"/>
		<transponder centre_frequency="498000000" bandwidth="0" constellation="3"/>
	</terrestrial>
</locations>
"""


def satellite(values, name, also=()):
	"""A transponder that describes itself in its NIT, and the ones in also."""
	frequency, way, rate, tsid = values
	placed = tables.basic(tsid=tsid, onid=1, services=[tables.Service(tsid * 10, name)], tuning=tables.satellite(frequency, 192, way, rate))
	if also:
		streams = [(t, 1, tables.satellite(f, 192, w, r)) for f, w, r, t in (values, *also)]
		placed = [t for t in placed if t.pid != tables.NIT] + [tables.Table(tables.NIT, tables.nit(1, streams), 1)]
	return Transponder("dvb-s", frequency=frequency, data=tables.stream(placed, seconds=2, rate=RATE), rate=RATE, polarisation=way, symbol_rate=rate)


def all_on_air(box, unlisted=True):
	air = PretendTuner(box.dut)
	on = [satellite(v, name, also=[UNLISTED] if unlisted and name == "first" else ()) for name, v in AIR.items()]
	air.on_air(*on, *([satellite(UNLISTED, "unlisted")] if unlisted else ()), network("dvb-c", 306000, 7, tables.cable(306000, 6875000), 6875000),
		network("dvb-t", 474000, 8, b"", strict={"generation": 2}), network("dvb-t", 498000, 9, b"", strict={"generation": 2}))
	return air


def network(system, frequency, tsid, tuning, symbol_rate=None, strict=None):
	data = tables.stream(tables.basic(tsid=tsid, onid=0x2210, services=[tables.Service(tsid * 100, "%s %d" % (system, frequency), provider="Example")], tuning=tuning), seconds=2, rate=RATE)
	return Transponder(system, frequency=frequency, data=data, rate=RATE, symbol_rate=symbol_rate, strict=strict or {})


def contributing(upload=None, **sections):
	return settings(upload=dict({"region": "NL", "dishes": "192=75-80", "name": "example-box", "token_file": TOKEN_FILE}, **(upload or {})),
		plugin={"asked": "yes", "contribute": "yes"}, **dict({"satellites": {"schedule": "off"}, "scan": {"schedule": "off"}}, **sections))


@pytest.fixture
def linked(start_box):
	"""A receiver on 19.2 east that is linked with GitHub and may send its scans."""
	def start(upload=None, **sections):
		box = start_box(conf=contributing(upload, **sections), enigma={DISH: "192"}, files={TOKEN_FILE: TOKEN.encode() + b"\n",
			"/etc/tuxbox/satellites.xml": LIST, "/etc/tuxbox/cables.xml": CABLES, "/etc/tuxbox/terrestrial.xml": TERRESTRIAL})
		box.air = all_on_air(box)
		return box
	return start


def scan_on_screen(box):
	"""Contribute scans, When and what, YELLOW, Yes. -> the text of the result."""
	screen = box.enter(box.enter(box.open(), "Contribute scans", "contribute"), "When and what", "scan")
	screen.press("yellow", opens=QUESTION).press("ok")
	wait_until(lambda: box.state().get("scan"), 300, "the scan")
	box.screens.wait_for(part("scan"))
	return screen


def channel_files(box):
	"""{path: checksum} of the channel list of enigma2."""
	return {p: s for p, s in box.tree("/etc/enigma2").items() if p.endswith(("lamedb", "lamedb5", ".tv", ".radio")) and not p.startswith(WORK)}


def with_channels(box):
	"""enigma2 searched before, so there is a channel list to lose. -> its files."""
	assert search(box, "satellite")[1] == set(AIR)
	box.dut.python("from enigma import eDVBDB\neDVBDB.getInstance().saveServicelist()")
	files = channel_files(box)
	assert "/etc/enigma2/lamedb5" in files and b"first" in box.read("/etc/enigma2/lamedb5")
	return files


def frequencies(text, letter="s"):
	"""{kHz} of the lines of one kind in a lamedb5."""
	return {int(line.split(",%s:" % letter)[1].split(":")[0]) for line in text.splitlines() if line.startswith("t:") and ",%s:" % letter in line}


def sent(box, name="example-box"):
	"""(lamedb5, description) in the branch of the fork, and the open pull requests."""
	data = box.github.repositories()
	files = data["repos"][LOGIN + "/dvb-tuning"]["branches"]["receiver/" + name]
	return tuple(base64.b64decode(files[FOLDER + name + end]).decode() for end in (".lamedb5", ".json")), [p for p in data["pulls"] if p["state"] == "open"]


def check_of_the_project(box, tmp_path, name="example-box"):
	"""The files of the pull request in a repository of their own, through the check that GitHub Actions runs."""
	def git(*words):
		return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *words], cwd=tmp_path, check=True, capture_output=True, text=True).stdout
	git("init", "-q", "-b", "main")
	with open(os.path.join(REPO, "clients/common/minimum-version.json"), "rb") as f:
		(tmp_path / "clients/common").mkdir(parents=True)
		(tmp_path / "clients/common/minimum-version.json").write_bytes(f.read())
	(tmp_path / "inputs").mkdir()
	(tmp_path / "inputs/denylist.json").write_text('{"accounts": {}, "receivers": {}}\n')
	git("add", ".")
	git("commit", "-q", "-m", "base")
	git("checkout", "-q", "-b", "scan")
	(tmp_path / FOLDER).mkdir(parents=True)
	for path, content in box.github.repositories()["repos"][LOGIN + "/dvb-tuning"]["branches"]["receiver/" + name].items():
		if path.startswith(FOLDER):
			(tmp_path / path).write_bytes(base64.b64decode(content))
	git("add", ".")
	git("commit", "-q", "-m", "scan")
	done = subprocess.run([sys.executable, os.path.join(REPO, "scripts/checks/receiver_pr.py"), "--base", "main", "--head", "scan", "--author", LOGIN,
		"--author-created", "2015-01-01T00:00:00Z"], cwd=tmp_path, capture_output=True, text=True)
	evidence.log("the check of the project", "exit code %d\n%s%s" % (done.returncode, done.stdout, done.stderr))
	return done


def test_scan_and_send(linked, tmp_path):
	"""By hand: three of the five transponders of the list are on air, and a fourth that only its provider names. They go to a
	branch of the fork with one pull request, that passes the check of the project."""
	box = linked()
	channels = channel_files(box)
	screen = scan_on_screen(box)
	scan = box.state()["scan"]
	assert scan["ok"], scan
	assert (scan["found"], scan["total"], scan["positions"]) == (4, 5, ["19.2E"]), scan
	screen.picture("after the scan")
	assert {v[0] for v in (*AIR.values(), UNLISTED)} == frequencies(box.read(WORK + "scan.lamedb5").decode())
	assert channel_files(box) == channels  # untouched
	assert not any(r["method"] != "GET" for r in box.github.requests())  # nothing is sent unasked

	question = screen.press("exit") and box.screens.wait_for(part("contribute")).press("yellow", opens=QUESTION)
	text = question.read().texts["text"]
	question.picture("what is sent")
	assert "4 transponders" in text and "19.2E" in text and "example-box" in text and "public" in text.lower()
	question.press("up", "ok")
	wait_until(lambda: box.state().get("upload"), 120, "the pull request")
	assert box.state()["upload"]["ok"], box.state()["upload"]
	(lamedb, description), pulls = sent(box)
	assert frequencies(lamedb) == {v[0] for v in (*AIR.values(), UNLISTED)}
	said = json.loads(description)
	assert said["contributor"] == LOGIN and TOKEN not in lamedb + description
	assert [(p["base"], p["head"]["label"]) for p in pulls] == [("main", LOGIN + ":receiver/example-box")]
	commits = box.github.repositories()["commits"]
	assert {c["author"]["email"] for c in commits} == {"1001+%s@users.noreply.github.com" % LOGIN}
	assert {c["repo"] for c in commits} == {LOGIN + "/dvb-tuning"} and UPSTREAM != LOGIN + "/dvb-tuning"
	done = check_of_the_project(box, tmp_path)
	assert done.returncode == 0, done.stdout + done.stderr


def test_the_second_scan_of_a_day(linked):
	"""The same again is not sent; something new on the same day is refused with the reason; the next day it goes to the same
	pull request."""
	box = linked()
	scan_on_screen(box)
	first = box.cli("--file", WORK + "scan.lamedb5", timeout=120)
	assert first.code == 0, first.stdout + first.stderr
	commits = len(box.github.repositories()["commits"])
	again = box.cli("--file", WORK + "scan.lamedb5", timeout=120)
	assert again.code == 0 and "unchanged" in again.stdout.lower(), again.stdout
	text = box.read(WORK + "scan.lamedb5").decode()
	line = next(row for row in text.splitlines() if ",s:%d:" % UNLISTED[0] in row)
	box.dut.write(WORK + "scan.lamedb5", text.replace(line + "\n", "").encode())
	refused = box.cli("--file", WORK + "scan.lamedb5", timeout=120)
	assert refused.code != 0 and "already uploaded today" in refused.stdout + refused.stderr
	assert len(box.github.repositories()["commits"]) == commits
	sh(box.dut, "sed -i 's/20[0-9][0-9]-[0-9][0-9]-[0-9][0-9]/2020-01-01/' %supload-state.json" % WORK)
	done = box.cli("--file", WORK + "scan.lamedb5", timeout=120)
	assert done.code == 0, done.stdout
	(lamedb, _d), pulls = sent(box)
	assert frequencies(lamedb) == {v[0] for v in AIR.values()} and len(pulls) == 1


def test_a_scan_in_standby_is_sent_by_itself(linked):
	"""The whole route at night: due, standby, scan, pull request, and the receiver stays in standby."""
	box = linked()
	box.dut.write(CONF, contributing(scan={"schedule": "daily", "time": moment(box, -2), "upload": "yes", "source": "scan"}))
	standby(box)
	wait_until(lambda: box.state().get("upload"), 300, "the scan and the pull request")
	state = box.state()
	assert state["scan"]["ok"] and state["upload"]["ok"], state
	assert box.dut.python(STANDBY)
	assert len(sent(box)[1]) == 1
	wake(box)
	box.open().close()


def test_switched_on_during_a_scan(linked):
	"""The tuner is for the viewer: the scan stops at once, nothing is sent, and it is tried again."""
	box = linked()
	box.dut.write(CONF, contributing(scan={"schedule": "daily", "time": moment(box, -2), "upload": "yes", "source": "scan"}))
	standby(box)
	wait_until(lambda: box.dut.python("from Plugins.Extensions.ChannelListsUpdate import plugin\nresult = plugin.active_job.name"), 60, "the scan")
	wake(box)
	wait_until(lambda: box.state().get("scan"), 30, "the end of the scan")
	state = box.state()
	assert state["scan"]["ok"] is False and "left standby" in state["scan"]["message"]
	assert box.dut.python("from Plugins.Extensions.ChannelListsUpdate import plugin\nresult = plugin.active_job.name") is None
	assert "upload" not in state and box.read(WORK + "scan.lamedb5") is None
	assert state["scheduled"] == 0  # due again
	box.air.play("1:0:19:%X:%X:1:C00000:0:0:0:" % (AIR["first"][3] * 10, AIR["first"][3]))  # the tuner is free
	standby(box)
	wait_until(lambda: box.state().get("upload"), 300, "the second try")
	assert box.state()["upload"]["ok"]


def agree(box):
	"""The Yes to the warning on the TV (the settings alone share nothing)."""
	assert box.dut.python("from Plugins.Extensions.ChannelListsUpdate import plugin\ns = plugin.read_conf()[0]\n"
		"for delivery in ('cable', 'terrestrial'):\n\tplugin.uploader.agree_sharing(s, delivery)\n"
		"result = all(plugin.uploader.share_agreed(s, d) for d in ('cable', 'terrestrial'))")


def test_shared_in_the_settings_file_only_is_not_sent(linked):
	box = linked(upload={"only_satellite": "no", "share_cable": "yes", "share_terrestrial": "yes", "cable_provider": "Example", "terrestrial_region": "Example"})
	done = box.cli("--dry-run", timeout=120)
	assert "cable: not sent, not agreed to on this box" in done.stdout and "terrestrial: not sent, not agreed" in done.stdout


def test_cable_and_terrestrial_only_when_shared(linked, tmp_path):
	"""Shared by choice: also what the cable and the terrestrial tuner receive, with the provider and the region."""
	box = linked(upload={"only_satellite": "no", "share_cable": "yes", "share_terrestrial": "yes", "cable_provider": "Example", "terrestrial_region": "Example"})
	agree(box)
	screen = scan_on_screen(box)
	assert screen
	text = box.read(WORK + "scan.lamedb5").decode()
	assert frequencies(text, "c") == {306000} and frequencies(text, "t") == {474000000, 498000000}, box.state()["scan"]
	assert box.state()["scan"]["positions"] == ["19.2E", "cable", "terrestrial"]
	done = box.cli("--file", WORK + "scan.lamedb5", timeout=120)
	assert done.code == 0, done.stdout
	(lamedb, description), _pulls = sent(box)
	assert frequencies(lamedb, "c") == {306000} and frequencies(lamedb, "t") == {474000000, 498000000}, done.stdout
	assert set(json.loads(description)["opt_in"]) == {"cable", "terrestrial"}
	assert check_of_the_project(box, tmp_path).returncode == 3  # valid; a new provider and region wait for a maintainer


def test_not_shared_is_not_sent(linked):
	box = linked()
	scan_on_screen(box)
	assert box.state()["scan"]["positions"] == ["19.2E"]  # not even looked at
	assert box.cli("--file", WORK + "scan.lamedb5", timeout=120).code == 0
	(lamedb, description), _pulls = sent(box)
	assert frequencies(lamedb, "c") == frequencies(lamedb, "t") == set() and "opt_in" not in json.loads(description)
	assert "Example" not in lamedb + description


FAILURES = {
	"no-token": (dict(match="api.github.com/user", do="status", status=401, body='{"message": "Bad credentials"}'), "did not accept the access token"),
	"busy": (dict(match="api.github.com", do="status", status=502), "HTTP 502"),
	"no-pull-request": (dict(match=r"/pulls$", do="status", status=500), "HTTP 500"),
}


@pytest.mark.parametrize("name", FAILURES)
def test_sending_that_fails(linked, name):
	"""The message is plain and without the token, and the next try finishes the work, with one pull request."""
	fault, text = FAILURES[name]
	box = linked()
	scan_on_screen(box)
	box.github.say(faults=[fault])
	done = box.cli("--file", WORK + "scan.lamedb5", timeout=120)
	assert done.code != 0 and text in done.stdout + done.stderr, done.stdout + done.stderr
	assert TOKEN not in done.stdout + done.stderr and "Traceback" not in done.stdout + done.stderr
	box.github.say()
	again = box.cli("--file", WORK + "scan.lamedb5", timeout=120)
	assert again.code == 0, again.stdout + again.stderr
	assert len(sent(box)[1]) == 1


def test_a_full_scan_leaves_the_channel_list_alone(linked):
	"""The full scan writes the channel list of enigma2 and puts it back: afterwards the files are the same, and enigma2 has the
	channels of before."""
	box = linked(scan={"schedule": "off", "source": "full"})
	before = with_channels(box)
	scan_on_screen(box)
	scan = box.state()["scan"]
	assert scan["ok"], scan
	assert {v[0] for v in (*AIR.values(), UNLISTED)} <= frequencies(box.read(WORK + "scan.lamedb5").decode())
	assert channel_files(box) == before
	assert b"unlisted" not in (box.read("/etc/enigma2/lamedb5") or b"")


def test_enigma2_stops_during_a_full_scan(linked):
	"""The power goes halfway: at the next start the channel list is put back first."""
	box = linked(scan={"schedule": "off", "source": "full"})
	before = with_channels(box)
	screen = box.enter(box.enter(box.open(), "Contribute scans", "contribute"), "When and what", "scan")
	screen.press("yellow", opens=QUESTION).press("ok")
	wait_until(lambda: box.dut.python("from Plugins.Extensions.ChannelListsUpdate import plugin\nresult = plugin.scanlogic.restore_pending()"), 30, "the backup")
	box.restart_enigma2()
	wait_until(lambda: "interrupted" in (box.state().get("scan") or {}).get("message", ""), 60, "the message")
	assert "restored" in box.state()["scan"]["message"]
	assert channel_files(box) == before
