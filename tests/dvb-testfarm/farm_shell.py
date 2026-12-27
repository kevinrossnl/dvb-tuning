"""channel-lists-update.sh on a receiver without the plugin: with the shell and the programs of the place where it runs, over
https from the made-up GitHub, and with an enigma2 that then reads the lists. On the pc with pretended tuners, in the image with
its own shell, BusyBox and wget."""
import os
import re
import subprocess

import pytest
from conftest import ETC, FILES, GITHUB, REPO, GitHub, sh
from dvb_testfarm.report import evidence
from farm_air import PretendTuner, search
from farm_countries import IN_USE, TUNER, name, on_air
from farm_update import LOADED, names_in

SCRIPT = "/usr/bin/channel-lists-update.sh"
SETTINGS = "/etc/enigma2/settings"
SOCKETS = "/tmp/nim_sockets"
ALL_TUNERS = b"NIM Socket 0:\n\tType: DVB-S2\n\tName: Example\nNIM Socket 1:\n\tType: DVB-C\n\tName: Example\nNIM Socket 2:\n\tType: DVB-T2\n\tName: Example\n"
on_the_pc = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")
in_an_image = pytest.mark.dut("enigma2.python", "opkg", impact="reversible")


class Receiver:
	"""enigma2 without the plugin, with the script."""

	def __init__(self, dut, screens, github, shell="sh"):
		self.dut, self.screens, self.github, self.shell = dut, screens, github, shell
		# enigma2 on the pc sees the pretended tuners; a program next to it has to be told where their list is
		self.environment = "CURL_CA_BUNDLE=%s/ca.pem SATUPD_NIM=%s " % (GITHUB, SOCKETS)

	def script(self, *words, code=0, timeout=300):
		done = self.dut.run(["sh", "-c", "%s%s %s %s" % (self.environment, self.shell, SCRIPT, " ".join(words))], timeout=timeout)
		evidence.log("channel-lists-update.sh " + " ".join(words), "exit code %d\n%s%s" % (done.code, done.stdout, done.stderr))
		assert done.code == code, done.stdout + done.stderr
		assert done.stderr == "", done.stderr  # a word of the shell itself is an error in the script
		return done.stdout

	def installed(self, kind="satellites"):
		try:
			return self.dut.read(ETC + FILES[kind])
		except FileNotFoundError:
			return None

	def restart(self):
		with self.screens.stopped():
			pass

	def set(self, setting, value):
		with self.screens.stopped():
			self.write_setting(setting, value)

	def write_setting(self, setting, value):
		old = [r for r in self.dut.read(SETTINGS).decode().splitlines(True) if not r.startswith(setting + "=")]
		self.dut.write(SETTINGS, ("".join(old) + "%s=%s\n" % (setting, value)).encode())


@pytest.fixture(scope="session")
def bundle():
	"""The script as the release attaches it: one file."""
	return subprocess.run(["sh", os.path.join(REPO, "clients/shell/bundle.sh")], check=True, capture_output=True).stdout


@pytest.fixture
def receiver(dut, screens, published, certificate, bundle):
	def start(offered=None, files=None, enigma=None, shell="sh"):
		github = GitHub(dut)
		github.start(offered or published, certificate)
		box = Receiver(dut, screens, github, shell)
		dut.write(SCRIPT, bundle)
		dut.write(SOCKETS, ALL_TUNERS)
		sh(dut, "chmod 755 " + SCRIPT)
		if files or enigma:
			with screens.stopped():
				for path, data in (files or {}).items():
					dut.write(path, data)
				for setting, value in (enigma or {}).items():
					box.write_setting(setting, value)
		return box
	return start


@on_the_pc
def test_the_same_lists_as_the_plugin(receiver, start_box, published):
	"""For the same receiver and the same choice the script and the plugin install the same three files."""
	box = start_box(files={"/etc/channel-lists-update.conf": b"POSITIONS=19.2E,13.0E\nCOUNTRIES=nl,de\n"})
	assert box.update_all().code == 0
	plugin = {kind: box.installed(kind) for kind in FILES}
	sh(box.dut, "rm -rf /etc/enigma2/channellistsupdate /etc/enigma2/satellites.xml /etc/enigma2/cables.xml /etc/enigma2/terrestrial.xml")
	script = receiver()
	script.script("update")
	stamp = re.compile(rb"<!--.*?-->", re.S)  # who put it together
	assert {kind: stamp.sub(b"", script.installed(kind)) for kind in FILES} == {kind: stamp.sub(b"", data) for kind, data in plugin.items()}


@on_the_pc
def test_update_again_previous_and_restore(receiver, published):
	"""The lists for the tuners of this receiver, loaded by enigma2; the second time nothing; and the two ways back."""
	image = {}
	box = receiver(published.copy().drop("satellites", lambda n, _name: n != 20).seal())
	for kind, file in FILES.items():
		image[kind] = box.dut.read("/etc/tuxbox/" + file)
	box.script("update")
	first = {kind: box.installed(kind) for kind in FILES}
	assert all(first.values())
	assert {kind: box.dut.read("/etc/tuxbox/" + file) for kind, file in FILES.items()} == image
	box.restart()
	loaded = box.dut.python(LOADED)
	assert loaded["cables"] == names_in(first["cables"], "cable") and loaded["terrestrial"] == names_in(first["terrestrial"], "terrestrial")
	assert len(loaded["satellites"]) == first["satellites"].count(b"<sat ")
	before = box.dut.run(["sh", "-c", "ls -l --time-style=full-iso /etc/enigma2/*.xml*"]).stdout
	assert box.script("update").count("already") + box.script("update").count("unchanged") >= 1
	assert box.dut.run(["sh", "-c", "ls -l --time-style=full-iso /etc/enigma2/*.xml*"]).stdout == before

	box.github.offer(published)
	box.script("update")
	assert box.installed() == published["satellites.xml"]
	box.script("-l satellites previous")
	assert box.installed() == first["satellites"]
	box.script("restore")
	assert {kind: box.installed(kind) for kind in FILES} == dict.fromkeys(FILES)
	left = box.dut.run(["sh", "-c", "ls /etc/enigma2 | grep -E 'channel-lists-update|[.]xml[.]' || true"]).stdout
	assert left == ""


SAT = r"/satellites\.xml$"
WRONG = {
	"cut": {"match": SAT, "do": "cut"},
	"500": {"match": SAT, "do": "status", "status": 500},
	"login-page": {"match": SAT, "do": "status", "status": 200, "body": "<html>Log in to the hotel</html>"},
	"no-checksums": {"match": "SHA256SUMS", "do": "status", "status": 404},
}


@on_the_pc
@pytest.mark.parametrize("fault", WRONG)
def test_a_download_that_fails(receiver, published, fault):
	"""The list in use stays, the message says which list and why, nothing is left behind, and the next run works."""
	box = receiver(published.copy().drop("satellites", lambda n, _name: n != 20).seal())
	box.script("-l satellites")
	old = box.installed()
	box.github.offer(published)
	box.github.say(faults=[WRONG[fault]])
	out = box.script("-l satellites", code=1)
	assert box.installed() == old and "satellites.xml" in out
	assert box.dut.run(["sh", "-c", "ls /tmp | grep -v '[.]log$' | grep channel-lists-update"]).stdout == ""
	box.github.say()
	box.script("-l satellites")
	assert box.installed() == published["satellites.xml"]


@on_the_pc
def test_a_broken_list_with_a_right_checksum(receiver, published):
	broken = published.copy()
	broken["satellites.xml"] = broken["satellites.xml"][:300000]
	box = receiver()
	box.script("-l satellites")
	box.github.offer(broken.seal())
	box.script("-l satellites", code=1)
	assert box.installed() == published["satellites.xml"]


@on_the_pc
def test_a_region_that_gets_another_name(receiver):
	"""The region of the tuner has another name in our list. enigma2 runs, so the script can not change its settings: it puts
	the region in the list under the old name as well, and enigma2 searches the right channels after a restart."""
	old = "Greece (Europe DVB-T/T2)"
	image = ('<?xml version="1.0" encoding="utf-8"?>\n<locations>\n\t<terrestrial name="Another region" flags="5">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n\t<terrestrial name="%s" flags="5" countrycode="GRC">\n'
		'\t\t<transponder centre_frequency="818000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n</locations>\n' % old).encode()
	box = receiver(files={"/etc/tuxbox/terrestrial.xml": image}, enigma={TUNER: old})
	assert box.dut.python(IN_USE) == old
	box.script("-l terrestrial update")
	assert old in names_in(box.installed("terrestrial"), "terrestrial")
	box.restart()
	region = box.dut.python(IN_USE)
	assert region in (old, "Greece: channels in use")
	PretendTuner(box.dut).on_air(*on_air({474000: 1, 482000: 2}))
	assert search(box, "terrestrial", region)[1] == {name(474000), name(482000)}
	box.script("-l terrestrial restore")
	box.restart()
	assert box.dut.python(IN_USE) == old


@on_the_pc
def test_a_region_that_is_gone(receiver, published):
	"""The scan list of Belgium leaves the results: the tuner goes on with the channels in use."""
	old = "Belgium: all possible channels"
	box = receiver(files={"/etc/channel-lists-update.conf": b"TERRESTRIAL_COUNTRIES=be\n"})
	box.script("-l terrestrial update")
	box.set(TUNER, old)
	assert box.dut.python(IN_USE) == old
	box.github.offer(published.copy().without_regions(["be:possible"]))
	out = box.dut.run(["sh", "-c", "%ssh %s -l terrestrial update" % (box.environment, SCRIPT)], timeout=300)
	evidence.log("the update", out.stdout + out.stderr)
	box.restart()
	region = box.dut.python(IN_USE)
	assert region in (old, "Belgium: channels in use"), out.stdout
	PretendTuner(box.dut).on_air(*on_air({642000: 2}))
	if out.code == 0:
		assert search(box, "terrestrial", region)[1] == {name(642000)}
	else:  # refused, with the name: the list that has the region stays
		assert old in out.stdout and region == old


# --- in the image ---------------------------------------------------------------------------------------------------

# The functions with which enigma2 itself reads its lists: {kind: {name: number of transponders}}.
READ = """
from enigma import eDVBDB
db, result = eDVBDB.getInstance(), {}
for kind, read in (("cables", db.readCables), ("terrestrial", db.readTerrestrials)):
    names, transponders = [], {}
    read(names, transponders)
    result[kind] = {each[0]: len(transponders.get(each[0], ())) for each in names}
"""


# The command line of the plugin, on a receiver with other tuners.
AS_IF = """
import sys
sys.path.insert(0, "/usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate")
import channel_lists_update as tool
tool.tuner_deliveries.__defaults__ = (%r, None)
sys.exit(tool.main(sys.argv[1:]))
"""


def in_file(data, tag):
	"""{name: number of transponders} of a cables.xml or terrestrial.xml."""
	out = {}
	for m in re.finditer(r'<%s name="([^"]*)".*?</%s>' % (tag, tag), data.decode(), re.S):
		out[m[1].replace("&quot;", '"').replace("&apos;", "'").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")] = m[0].count("<transponder ")
	return out


@in_an_image
@pytest.mark.parametrize("shell", ["sh", "busybox sh"])
def test_the_script_in_an_image(receiver, published, shell):
	"""The shell, awk, sha256sum and wget of the image; its enigma2 reads all three lists as they are meant."""
	box = receiver(shell=shell)
	assert "satellite yes, cable yes, terrestrial yes" in box.script("status")
	box.script("-c all", "-p all", "update")
	assert {kind: box.installed(kind) == published[file] for kind, file in FILES.items()} == dict.fromkeys(FILES, True)
	box.dut.restart()
	found = box.dut.python(READ)
	assert found == {"cables": in_file(published["cables.xml"], "cable"), "terrestrial": in_file(published["terrestrial.xml"], "terrestrial")}
	box.script("-c nl,gr", "update")
	box.dut.restart()
	found = box.dut.python(READ)
	assert found["terrestrial"] == in_file(box.installed("terrestrial"), "terrestrial") and "Athens" in found["terrestrial"] and "Varna" not in found["terrestrial"]
	box.script("restore")
	assert {kind: box.installed(kind) for kind in FILES} == dict.fromkeys(FILES)


@in_an_image
def test_the_weekly_job(receiver):
	"""crontab of the image: one line, once, at night; other lines stay; and it goes again."""
	box = receiver()
	sh(box.dut, "echo '5 5 * * * /bin/true # of the user' | crontab -")
	box.script("cron")
	box.script("cron")
	lines = box.dut.run(["crontab", "-l"]).stdout.splitlines()
	mine = [line for line in lines if "channel-lists-update.sh" in line]
	assert len(mine) == 1 and re.match(r"[0-5]?\d [1-5] \* \* [0-6] /usr/bin/channel-lists-update\.sh -q", mine[0]), lines
	assert "5 5 * * * /bin/true # of the user" in lines
	box.script("uncron")
	lines = box.dut.run(["crontab", "-l"]).stdout
	assert "channel-lists-update" not in lines and "of the user" in lines


@in_an_image
def test_the_plugin_installs_cable_and_terrestrial_in_an_image(start_box, published):
	"""The Python tool of the plugin with the tuners of another receiver: cables.xml and terrestrial.xml of all countries and of
	chosen ones, read by the enigma2 of the image."""
	box = start_box()
	box.dut.write(SOCKETS, ALL_TUNERS)

	def update(countries):
		done = box.dut.run(["python3", "-c", AS_IF % SOCKETS, "--update-cables", "--update-terrestrial", "--countries", countries], timeout=300)
		assert done.code == 0, done.stdout + done.stderr
		box.dut.restart()
		return box.dut.python(READ)
	assert update("all") == {"cables": in_file(published["cables.xml"], "cable"), "terrestrial": in_file(published["terrestrial.xml"], "terrestrial")}
	assert (box.installed("cables"), box.installed("terrestrial")) == (published["cables.xml"], published["terrestrial.xml"])
	found = update("nl,gr")
	assert found["terrestrial"] == in_file(box.installed("terrestrial"), "terrestrial") and "Athens" in found["terrestrial"] and "Varna" not in found["terrestrial"]
	assert found["cables"] == in_file(box.installed("cables"), "cable")
