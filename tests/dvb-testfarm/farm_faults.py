"""What goes wrong between GitHub and the receiver. Whatever it is: the lists in use stay byte for byte the same, nothing
half-done stays behind, the message says what happened, and the next update works."""
import json
import re

import pytest
from conftest import FILES, LISTS_CONF, MAIN, QUESTION, WORK, part, settings, sh
from dvb_testfarm.wait import wait_until

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

SAT = r"/satellites\.xml$"
QUICK = settings(upload={"timeout": "3"})


@pytest.fixture
def updated(start_box, published):
	"""A receiver with an older list of the project; GitHub offers a newer one."""
	box = start_box(offered=published.copy().drop("satellites", lambda n, name: n != 20).seal(), conf=QUICK)
	assert box.update_all().code == 0
	box.old = {kind: box.installed(kind) for kind in FILES}
	box.github.offer(published)
	return box


def refused(box, *texts, code=1):
	"""Update; the list of before must still be there, and the message must say one of the texts."""
	done = box.cli("--update-satellites")
	assert done.code == code, done.stdout + done.stderr
	assert "Traceback" not in done.stdout + done.stderr
	assert box.installed() == box.old["satellites"]
	assert box.leftovers() == []
	assert any(re.search(text, done.stdout) for text in texts), done.stdout
	state = box.state()["satellites"]
	assert state["ok"] is False and state["message"] in done.stdout
	return done.stdout


def works_again(box, published):
	done = box.update_all()
	assert done.code == 0, done.stdout
	assert box.installed() == published["satellites.xml"]


NETWORK = {
	"cut": ({"match": SAT, "do": "cut"}, r"could not reach .*the connection was lost after \d+ of \d+ KB"),
	"stalled": ({"match": SAT, "do": "stall"}, "timed out"),
	"no-answer": ({"match": "raw", "do": "silent"}, "timed out"),
	"500": ({"match": SAT, "do": "status", "status": 500}, "a server error"),
	"404": ({"match": SAT, "do": "status", "status": 404}, r"not found \(404\)"),
	"rate-limit": ({"match": "raw", "do": "status", "status": 429, "headers": {"Retry-After": "600"}}, "rate limit was reached.*10 minutes"),
	"login-page": ({"match": SAT, "do": "status", "status": 200, "body": "<html><body>Log in to the hotel</body></html>"}, "does not match SHA256SUMS"),
	"empty": ({"match": SAT, "do": "status", "status": 200, "body": ""}, "does not match SHA256SUMS"),
	"no-checksums": ({"match": "SHA256SUMS", "do": "status", "status": 404}, "SHA256SUMS of the results could not be read"),
}


@pytest.mark.parametrize("name", NETWORK)
def test_download_that_fails(updated, published, name):
	fault, text = NETWORK[name]
	updated.github.say(faults=[fault])
	refused(updated, text)
	updated.github.say()
	works_again(updated, published)


def test_no_network(updated, published):
	"""Names can not be looked up."""
	sh(updated.dut, "cp /etc/hosts /tmp/hosts && grep -v github /tmp/hosts >/etc/hosts")
	refused(updated, "could not reach")
	sh(updated.dut, "cat /tmp/hosts >/etc/hosts")
	works_again(updated, published)


def test_connection_refused(updated, published):
	updated.github.stop()
	refused(updated, "could not reach.*refused")
	updated.github.run()
	works_again(updated, published)


def test_somebody_in_between(updated):
	"""A certificate that this receiver does not trust: nothing is taken from there."""
	sh(updated.dut, "openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=raw.githubusercontent.com"
		" -addext subjectAltName=DNS:raw.githubusercontent.com -keyout /tmp/k -out /tmp/c 2>/dev/null && cat /tmp/k /tmp/c >/srv/fake-github/server.pem")
	updated.github.stop()
	updated.github.run()
	refused(updated, "CERTIFICATE_VERIFY_FAILED|certificate")
	assert not any(r["path"].endswith(".xml") for r in updated.github.requests()[-1:])


CONTENT = {
	"half-xml": (lambda d: d[:len(d) // 2], "not well-formed|no element found|not valid|XML"),
	"no-text": (lambda d: d[:5000] + b"\xff\xfe\x00\xc3(" + d[5005:], "UTF-8|NUL"),
	"entities": (lambda d: d.replace(b"<satellites>", b'<!DOCTYPE satellites [<!ENTITY a "b">]>\n<satellites>', 1), "DOCTYPE|entit"),
	"another-list": (lambda d: b'<?xml version="1.0"?>\n<cables><cable name="x"/></cables>\n', "satellites"),
	"too-few": (lambda d: re.sub(rb"(?s)(<satellites>\n(?:\t<sat .*?</sat>\n){10}).*", rb"\1</satellites>\n", d), "50|satellites"),
	"frequency": (lambda d: d.replace(b'frequency="4152000"', b'frequency="99999999999"', 1), "frequency"),
	"letters": (lambda d: d.replace(b'symbol_rate="2127000"', b'symbol_rate="fast"', 1), "symbol_rate"),
	"too-large": (lambda d: d.replace(b"</satellites>", b"<!--" + b"x" * (2 * 1024 * 1024) + b"-->\n</satellites>", 1), "KB|refused"),
}


@pytest.mark.parametrize("name", CONTENT)
def test_broken_list_with_a_right_checksum(updated, published, name):
	"""The project itself publishes something broken: the checks on the receiver stop it."""
	change, text = CONTENT[name]
	broken = published.copy()
	broken["satellites.xml"] = change(broken["satellites.xml"])
	assert broken["satellites.xml"] != published["satellites.xml"]
	updated.github.offer(broken.seal())
	refused(updated, text)
	updated.github.offer(published)
	works_again(updated, published)


@pytest.mark.parametrize("fault", [{"do": "status", "status": 500}, {"do": "status", "status": 200, "body": "{"}], ids=["500", "half"])
def test_index_that_can_not_be_read(updated, published, fault):
	"""Only index.json is out of reach for a moment. The receiver has the lists of its own country: that is not a list that
	differs too much, and nobody should be asked to install all countries."""
	before = {kind: updated.installed(kind) for kind in ("cables", "terrestrial")}
	updated.github.say(faults=[dict(fault, match=r"index\.json$")])
	done = updated.update_all()
	assert "differs too much" not in done.stdout, done.stdout
	assert {kind: updated.installed(kind) for kind in before} == before


def test_one_part_that_does_not_fit(updated, published):
	"""The list of one country is damaged: cables.xml stays, the other two lists are updated."""
	code = "de" if b"de.xml" in published["SHA256SUMS"] else "nl"
	broken = published.copy()
	broken["cables/%s.xml" % code] += b"\n"
	updated.github.offer(broken)
	done = updated.update_all("--cable-countries", code)
	assert done.code == 1 and "does not match index.json" in done.stdout, done.stdout
	assert updated.installed("cables") == updated.old["cables"]
	assert updated.installed() == published["satellites.xml"]


def test_killed_during_a_download(updated, published):
	"""The power goes, or somebody kills it: no damage, and the lock is not left behind."""
	updated.github.say(faults=[{"match": SAT, "do": "stall"}])
	asked = len(updated.github.requests())
	sh(updated.dut, "(channel-lists-update --update-satellites </dev/null >/tmp/killed 2>&1 & echo $! >/tmp/number)")
	wait_until(lambda: any(r["path"].endswith("/satellites.xml") for r in updated.github.requests()[asked:]), 30, "the download")
	sh(updated.dut, "kill -9 $(cat /tmp/number)")
	assert updated.installed() == updated.old["satellites"]
	updated.github.say()
	works_again(updated, published)


def test_enigma2_stops_during_a_download(updated, published):
	"""The same for an update from the screen."""
	updated.github.say(faults=[{"match": SAT, "do": "stall"}])
	screen = updated.enter(updated.open(), "Update lists", "satellites")
	asked = len(updated.github.requests())
	screen.press("yellow")
	wait_until(lambda: any(r["path"].endswith("/satellites.xml") for r in updated.github.requests()[asked:]), 30, "the download")
	updated.restart_enigma2()
	assert updated.installed() == updated.old["satellites"]
	updated.github.say()
	works_again(updated, published)


def test_failure_on_the_screen(updated, published):
	"""The screen says in plain words what is wrong, stays usable, and the next try works."""
	updated.github.say(faults=[{"match": "raw", "do": "status", "status": 503}])
	screen = updated.enter(updated.open(), "Update lists", "satellites")
	screen.press("yellow")
	wait_until(lambda: "server error" in screen.read().texts["status"], 60, "the message")
	view = screen.read()
	screen.picture("the update failed")
	assert "Traceback" not in view.texts["status"] and "503" not in view.texts["status"]
	assert view.cut_off == []
	updated.github.say()
	screen.press("yellow", opens=QUESTION, timeout=60)
	assert updated.installed() == published["satellites.xml"]


def test_closing_the_screen_during_a_download(updated, published):
	"""The answer comes when nobody looks any more: no crash, and the state is right."""
	updated.github.say(faults=[{"match": SAT, "do": "status", "status": 503, "times": 1}])
	main = updated.open()
	screen = updated.enter(main, "Update lists", "satellites")
	screen.press("yellow", "exit")
	wait_until(lambda: updated.state()["satellites"].get("ok") is False, 60, "the end of the update")
	assert updated.installed() == updated.old["satellites"]


@pytest.mark.parametrize("left", [0, 200, 500])
def test_full_disk(start_box, published, left):
	"""/etc/enigma2 is on a disk with only this many KB left. An update that does not fit changes nothing."""
	box = start_box(offered=published.copy().drop("satellites", lambda n, name: n != 20).seal())
	assert box.update_all().code == 0
	with box.screens.stopped():
		sh(box.dut, "cp -a /etc/enigma2 /dev/shm/enigma2 && mv /etc/enigma2 /etc/enigma2.before && ln -s /dev/shm/enigma2 /etc/enigma2")
	before = {kind: box.installed(kind) for kind in FILES}
	state = box.read(WORK + "state.json")
	box.github.offer(published)
	sh(box.dut, "dd if=/dev/zero of=/dev/shm/filler bs=1024 2>/dev/null; truncate -s -%dK /dev/shm/filler" % left if left else
		"dd if=/dev/zero of=/dev/shm/filler bs=1024 2>/dev/null; true")
	done = box.cli("--update-satellites")
	assert done.code == 1, done.stdout + done.stderr
	assert "No space left" in done.stdout and "Traceback" not in done.stdout + done.stderr
	assert {kind: box.installed(kind) for kind in FILES} == before
	assert json.loads(box.read(WORK + "state.json")) and state
	assert box.leftovers() == []

	screen = box.enter(box.open(), "Update lists", "satellites")
	screen.press("yellow")
	wait_until(lambda: "Downloading" not in screen.read().texts["status"], 60, "the end")
	assert box.installed() == before["satellites"]
	screen.picture("full disk")

	sh(box.dut, "rm /dev/shm/filler")
	works_again(box, published)


def test_a_region_on_a_full_disk(start_box):
	"""The region of the tuner has another name in the new list, and enigma2 starts while the disk is full: the plugin waits, as it
	could not remember the old name. With space again the region changes, and the way back has the old name."""
	tuner, old = "config.Nims.2.dvbt.terrestrial", "Greece (Europe DVB-T/T2)"
	in_use = "from Components.NimManager import nimmanager\nresult = nimmanager.getTerrestrialDescription(2)"
	image = ('<?xml version="1.0" encoding="utf-8"?>\n<locations>\n\t<terrestrial name="%s" flags="5" countrycode="GRC">\n'
		'\t\t<transponder centre_frequency="818000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n</locations>\n' % old).encode()
	box = start_box(files={"/etc/tuxbox/terrestrial.xml": image, LISTS_CONF: b"TERRESTRIAL_COUNTRIES=gr\n"}, enigma={tuner: old})
	assert box.cli("--update-terrestrial").code == 0
	with box.screens.stopped():
		sh(box.dut, "cp -a /etc/enigma2 /dev/shm/enigma2 && mv /etc/enigma2 /etc/enigma2.before && ln -s /dev/shm/enigma2 /etc/enigma2")
		sh(box.dut, "dd if=/dev/zero of=/dev/shm/filler bs=1024 2>/dev/null; true")
	wait_until(lambda: "looked at later" in box.log(), 30, "the look at the regions")
	assert box.dut.python(in_use) != "Greece: channels in use" and "regions" not in box.state()
	sh(box.dut, "rm /dev/shm/filler")
	wait_until(lambda: box.dut.python(in_use) == "Greece: channels in use", 90, "the new name")
	assert box.state()["regions"]["terrestrial"]["2"]["other"] == old


def test_settings_on_a_full_disk(start_box):
	"""GREEN on a full disk says so; the old settings stay whole."""
	box = start_box()
	with box.screens.stopped():
		sh(box.dut, "cp -a /etc/enigma2 /dev/shm/enigma2 && mv /etc/enigma2 /etc/enigma2.before && ln -s /dev/shm/enigma2 /etc/enigma2")
	screen = box.enter(box.open(), "Update lists", "satellites")
	before = box.conf()
	sh(box.dut, "dd if=/dev/zero of=/dev/shm/filler bs=1024 2>/dev/null; true")
	screen.press("right")
	message = screen.press("green", opens=QUESTION)
	message.picture("settings on a full disk")
	assert "Not saved" in message.read().texts["text"]
	message.press("ok")
	assert box.conf() == before
	assert box.screens.wait_for(part("satellites")).read().line[1] == "Weekly"


BROKEN_SETTINGS = {
	"half-a-line": b"[upload]\nregion = NL\nname = example\n[satellites\nschedule = daily\n[plugin]\nasked = yes\n",
	"no-text": b"[satellites]\nschedule = daily\n[plugin]\nasked = yes\n\xff\xfe\x00\n",
	"newer-version": b"[upload]\nconfig_version = 2\nregion = NL\n[satellites]\nschedule = daily\n[plugin]\nasked = yes\n",
}


@pytest.mark.parametrize("name", BROKEN_SETTINGS)
def test_settings_that_can_not_be_read(start_box, name):
	"""The file is damaged, or of a newer version. Opening the plugin and answering the question that comes must not throw the
	settings and the link with GitHub away unasked."""
	token = "/etc/enigma2/channellistsupdate.token"
	box = start_box(conf=BROKEN_SETTINGS[name], files={token: b"example-no-token\n"})
	box.dut.python(MAIN.opens)
	notice = box.screens.wait_for(QUESTION)
	notice.picture("settings that can not be read")
	assert "channellistsupdate.conf.broken" in notice.read().texts["text"]
	notice.press("ok")
	wait_until(lambda: "Welcome!" in box.screens.current().read().texts.get("text", ""), 15, "the first question")
	box.screens.current().press("ok")
	box.screens.wait_for(MAIN)
	kept = [path for path, sum_ in box.tree().items() if (box.read(path) or b"") == BROKEN_SETTINGS[name]]
	assert box.read(token) == b"example-no-token\n", "the token is gone"
	assert kept, "the settings are gone"


def test_broken_state_file(updated, published):
	"""state.json is half a file after a power cut."""
	updated.dut.write(WORK + "state.json", updated.read(WORK + "state.json")[:40])
	updated.restart_enigma2()
	updated.open().close()
	works_again(updated, published)
