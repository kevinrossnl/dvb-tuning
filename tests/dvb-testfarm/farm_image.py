"""The package in the image of a receiver, with its own opkg, Python, OpenSSL and enigma2. There are no tuners here, so
this is about satellites.xml."""
import re
import subprocess
import sys

import pytest
from conftest import CONF, ETC, MAIN, PACKAGE, PLUGIN, QUESTION, REPO, WORK, Box, GitHub, part, settings
from dvb_testfarm.wait import wait_until

pytestmark = pytest.mark.dut("enigma2.python", "opkg", "files", impact="reversible")

FEED = "/etc/opkg/channellistsupdate-feed.conf"
TOKEN = "/etc/enigma2/channellistsupdate.token"
# What changes by itself when enigma2 starts again, or when opkg works.
EXPECTED = re.compile(r"/var/volatile/.*|/home/root/logs(/.*)?|/etc/enigma2/(settings|profile|timers\.xml|epg\.dat|lamedb5?|.*\.(tv|radio))"
	r"|/var/local/profile|/var/lib/opkg/lists(/.*)?|/tmp/.*|/srv/fake-github(/.*)?|/etc/hosts|.*/__pycache__(/.*)?|/etc/enigma2/?|/etc/tuxbox/?|/srv")
MENU = """
from Components.PluginComponent import plugins
from Plugins.Plugin import PluginDescriptor
result = sorted(str(plugin.name) for plugin in plugins.getPlugins(PluginDescriptor.WHERE_PLUGINMENU))
"""


def opkg(dut, *words):
	done = dut.run(["opkg", *words], timeout=180)
	assert done.code == 0, done.stdout + done.stderr
	return done.stdout


def changed(before, after):
	return {p for p in before.keys() | after.keys() if before.get(p) != after.get(p) and not EXPECTED.fullmatch(p)}


@pytest.fixture
def started(dut):
	"""An image after its first start: it then finishes the packages it came with."""
	opkg(dut, "configure")
	dut.restart()
	return dut


@pytest.fixture(scope="session")
def older(tmp_path_factory):
	"""The same plugin as a version before this one."""
	out = tmp_path_factory.mktemp("older")
	subprocess.run([sys.executable, REPO + "/clients/enigma2/build_ipk.py", str(out), "--version", "0.9"], check=True, capture_output=True)
	return next(out.glob("*.ipk")).read_bytes()


def test_install_and_remove(started, package):
	"""Never opened: after the removal every file of the image is as before."""
	dut = started
	before = dut.files()
	dut.write("/tmp/plugin.ipk", package)
	opkg(dut, "install", "/tmp/plugin.ipk")
	dut.restart()
	assert "Channel Lists Update" in dut.python(MENU)
	assert PLUGIN + "plugin.py" in changed(before, dut.files())
	opkg(dut, "remove", PACKAGE)
	dut.restart()
	assert "Channel Lists Update" not in dut.python(MENU)
	left = changed(before, dut.files())
	assert {p for p in left if not p.startswith((WORK.rstrip("/"), CONF))} == set()


def test_remove_after_use(started, screens, published, package, certificate):
	"""Updated and linked: the lists and the settings of the user stay, the token, the program and the feed go."""
	dut = started
	before = dut.files()
	github = GitHub(dut)
	github.start(published, certificate)
	dut.write("/tmp/plugin.ipk", package)
	opkg(dut, "install", "/tmp/plugin.ipk")
	dut.write(CONF, settings())
	dut.write(TOKEN, b"example-no-token\n")
	dut.restart()
	box = Box(dut, screens, github, tuners=False)
	done = box.cli("--update-satellites")
	assert done.code == 0, done.stdout + done.stderr
	assert box.installed() == published["satellites.xml"]
	out = opkg(dut, "remove", PACKAGE)
	assert "token was removed" in out
	dut.restart()
	left = changed(before, dut.files())
	assert not [p for p in left if p.startswith(PLUGIN.rstrip("/")) or p == FEED or p == TOKEN or "channel-lists-update" in p]
	trust = {p for p in left if "/ssl/" in p}  # the certificate of this test
	assert {p for p in left - trust if not p.startswith((WORK.rstrip("/"), CONF, ETC + "satellites.xml"))} == set()


def test_update_of_the_package(started, screens, older, package):
	"""An older version is replaced: the settings, the token and the lists stay, enigma2 loads the new one."""
	dut = started
	dut.write("/tmp/older.ipk", older)
	opkg(dut, "install", "/tmp/older.ipk")
	dut.write(CONF, settings(satellites={"schedule": "daily"}))
	dut.write(TOKEN, b"example-no-token\n")
	dut.restart()
	kept = dut.read(CONF)
	assert dut.read(PLUGIN + "package_version").strip() == b"0.9"
	dut.write("/tmp/plugin.ipk", package)
	opkg(dut, "install", "/tmp/plugin.ipk")
	assert dut.read(CONF) == kept
	assert dut.read(TOKEN) == b"example-no-token\n"
	dut.restart()
	version = dut.python("from Plugins.Extensions.ChannelListsUpdate.plugin import uploader\nresult = uploader.package_version()")
	assert version != "0.9" and version == dut.read(PLUGIN + "package_version").decode().strip()
	assert b"schedule = daily" in dut.read(CONF)
	screens.wait_until_started()
	screens.open(MAIN).close()


def test_update_on_the_screen(box, published):
	"""The whole route with the software of the image: menu, YELLOW, download over https, question."""
	assert "Channel Lists Update" in box.dut.python(MENU)
	screen = box.enter(box.open(), "Update lists", "satellites")
	assert [line[0] for line in box.lines(screen)][0] == "Automatic update"
	question = screen.press("yellow", opens=QUESTION, timeout=90)
	question.close()
	assert box.installed() == published["satellites.xml"]
	box.dut.restart()
	assert box.state()["satellites"]["active"] is True
	# without a tuner enigma2 does not load the list by itself, so ask the reader of this image
	loaded = box.dut.python("from enigma import eDVBDB\nsatellites, names, transponders = [], {}, {}\n"
		"eDVBDB.getInstance().readSatellites(satellites, names, transponders)\nresult = [len(satellites), sum(map(len, transponders.values()))]")
	assert loaded == [published["satellites.xml"].count(b"<sat "), published["satellites.xml"].count(b"<transponder ")]
	again = box.cli("--update-satellites")
	assert again.code == 0 and "unchanged:" in again.stdout


def test_no_cable_or_terrestrial_without_a_tuner(box):
	"""A receiver without such tuners gets nothing of them."""
	done = box.cli("--update-cables", "--update-terrestrial")
	assert done.code == 0 and done.stdout.count("nothing to do") == 2, done.stdout
	assert box.installed("cables") is None and box.installed("terrestrial") is None


def test_failure_in_the_image(box):
	"""The Python and OpenSSL of the image also give plain messages."""
	box.github.say(faults=[{"match": "raw", "do": "status", "status": 503}])
	screen = box.enter(box.open(), "Update lists", "satellites")
	screen.press("yellow")
	wait_until(lambda: "server error" in screen.read().texts["status"], 90, "the message")
	assert box.installed() is None
	assert box.screens.wait_for(part("satellites")).is_open()
