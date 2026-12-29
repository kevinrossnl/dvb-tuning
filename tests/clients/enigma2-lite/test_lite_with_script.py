"""Channel Lists Update Lite with the script that is in its package: the command lines of the menu (logic.py) run the real
script in a folder that plays the receiver, and the plugin reads what the script said. test_lite_plugin.py uses a stand-in
for the script, so a changed word in the script does not show there."""
import hashlib
import io
import subprocess
import tarfile
from pathlib import Path

import pytest

from dvbgen import parts
from test_lists_script import results, target
from test_lite_build import ar_members, build_ipk, load
from test_update_script import GOOD, newer

CRONTAB = """#!/bin/sh
case $1 in
	-l) cat "%(tab)s" 2>/dev/null ;;
	-) cat > "%(tab)s" ;;
	*) cat "$1" > "%(tab)s" ;;
esac
"""


class Lite:
	"""The files of the package on a receiver with a satellite, a cable and a terrestrial tuner."""

	def __init__(self, tmp_path, monkeypatch):
		self.root, self.tmp = tmp_path / "root", tmp_path
		for folder in ("etc/tuxbox", "etc/enigma2/channellistsupdate", "usr/lib", "proc/bus"):
			(self.root / folder).mkdir(parents=True)
		(self.root / "usr/lib/enigma.info").write_text("distro=openatv\n")
		(self.root / "proc/bus/nim_sockets").write_text("NIM Socket 0:\n\tType: DVB-S2\nNIM Socket 1:\n\tType: DVB-C\nNIM Socket 2:\n\tType: DVB-T2\n")
		(self.root / "etc/timezone").write_text("Europe/Berlin\n")
		(self.root / "etc/tuxbox/satellites.xml").write_text(GOOD)
		(tmp_path / "work").mkdir()
		(tmp_path / "meminfo").write_text("MemTotal:        3000000 kB\n")
		(tmp_path / "bin").mkdir()
		self.crontab = tmp_path / "bin/crontab"
		self.crontab.write_text(CRONTAB % {"tab": tmp_path / "tab"})
		self.crontab.chmod(0o755)
		(self.root / "var/spool/cron/crontabs").mkdir(parents=True)
		for name, value in {"ROOT": self.root, "LOG": tmp_path / "log", "TMP": tmp_path / "work", "MEMINFO": tmp_path / "meminfo", "ARCH": "armv7l",
				"GUI": "no", "CRONTAB": self.crontab}.items():
			monkeypatch.setenv("SATUPD_" + name, str(value))
		package = ar_members(Path(build_ipk.build(str(tmp_path / "ipk"))).read_bytes())
		with tarfile.open(fileobj=io.BytesIO(package["data.tar.gz"])) as files:
			for member in files:
				if member.isfile():
					path = self.root / member.name
					path.parent.mkdir(parents=True, exist_ok=True)
					path.write_bytes(files.extractfile(member).read())
		self.folder = self.root / build_ipk.TARGET
		self.logic = load("lite_logic_with_script", self.folder / "logic.py")
		self.output = str(tmp_path / "output")
		self.settings = self.root / "etc/channel-lists-update.conf"

	def source(self, folder, more=""):
		self.settings.write_text("SOURCE=%s\n%s" % (folder, more))

	def line(self, line):
		done = subprocess.run(["/bin/sh", "-c", line], capture_output=True, text=True, timeout=120)
		assert done.returncode == 0 and done.stderr == "", done.stdout + done.stderr
		return self.logic.read_output(self.output)

	def menu(self, command):
		"""A line of the menu: what its console shows."""
		return self.line(self.logic.command_line(command, output=self.output))

	def list(self, name="satellites.xml"):
		path = target({"root": self.root}, name)
		return path.read_text(encoding="utf-8") if path.exists() else None


@pytest.fixture
def lite(tmp_path, monkeypatch):
	return Lite(tmp_path, monkeypatch)


def seal(folder):
	names = sorted(path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file() and path.name != "SHA256SUMS")
	(folder / "SHA256SUMS").write_text("".join("%s  %s\n" % (hashlib.sha256((folder / name).read_bytes()).hexdigest(), name) for name in names))


@pytest.fixture
def lists(tmp_path):
	"""The results with a whole satellites.xml: the script refuses a small one."""
	folder = results(tmp_path, index=False)
	(folder / "satellites.xml").write_text(newer(), encoding="utf-8")
	parts.write(str(tmp_path / "res"), say=lambda text: None)
	seal(folder)
	return folder


def test_the_script_is_found_and_tells_the_status(lite):
	assert not lite.logic.script_missing()
	text = lite.menu("status")
	assert "/etc/enigma2" in text and lite.logic.error_in(text) == ""


def test_a_restart_is_asked_only_after_a_change(lite, lists):
	lite.source(lists, "POSITIONS=all\n")
	assert lite.logic.needs_restart(lite.menu("update"))
	assert lite.list() == (lists / "satellites.xml").read_text()
	assert not lite.logic.needs_restart(lite.menu("update"))


def test_previous_and_restore(lite, lists):
	lite.source(lists, "POSITIONS=all\nLISTS=satellites\n")
	lite.menu("update")
	first, second = lite.list(), newer(newer())
	assert first == newer()
	(lists / "satellites.xml").write_text(second)
	seal(lists)
	lite.menu("update")
	assert lite.list() == second
	assert lite.logic.needs_restart(lite.menu("previous")) and lite.list() == first
	assert lite.logic.needs_restart(lite.menu("restore")) and lite.list() is None


def test_the_countries_of_the_menu(lite, lists):
	"""The proposal of the script as the menu reads it, a country ticked, and the list of the next update."""
	lite.source(lists, "LISTS=cables\n")
	lite.menu("update")
	cables = lite.logic.read_proposal()["cables"]
	assert cables["proposal"] == ["de"] and "nl" in cables["near"] and dict(cables["have"]).keys() == {"de", "nl"}
	assert "NLD provider" not in lite.list("cables.xml")
	lite.line(lite.logic.set_line("CABLE_COUNTRIES", "de,nl", output=lite.output))
	assert lite.logic.countries_of(lite.logic.read_proposal()["cables"]["choice"]) == ["de", "nl"]
	assert "put together from" in lite.menu("update")
	assert "NLD provider 1" in lite.list("cables.xml") and "DEU provider 1" in lite.list("cables.xml")


def test_all_lists_for_now(lite, lists):
	"""Once the full list, and the choice stays for the next update."""
	lite.source(lists, "POSITIONS=19.2E\nLISTS=satellites\n")
	lite.menu("update")
	assert lite.list().count("<sat ") == 1
	lite.line(lite.logic.all_lists_line(output=lite.output))
	assert lite.list() == (lists / "satellites.xml").read_text()
	lite.menu("update")
	assert lite.list().count("<sat ") == 1


def test_the_tuners_of_enigma2_reach_the_script(lite, lists):
	"""The file that the plugin writes at the start of enigma2."""
	lite.source(lists, "POSITIONS=auto\nLISTS=satellites\n")
	(lite.root / "etc/enigma2/channellistsupdate/tuners").write_text(lite.logic.format_tuners([192, 130, 3601]))
	lite.menu("update")
	assert lite.list().count("<sat ") == 2


def test_the_weekly_job(lite):
	"""On and off, as the menu sees it."""
	path = str(lite.crontab.parent)
	assert lite.logic.schedule_state(path) == "off"
	lite.menu("cron")
	assert lite.logic.schedule_state(path) == "on"
	assert "ChannelListsUpdateLite/channel-lists-update.sh" in lite.logic.cron_job((lite.tmp / "tab").read_text())
	lite.menu("uncron")
	assert lite.logic.schedule_state(path) == "off"


def test_the_reason_of_a_refusal(lite):
	lite.source(lite.tmp / "nothing-here")
	text = lite.menu("update")
	assert lite.logic.error_in(text) and not lite.logic.needs_restart(text)
