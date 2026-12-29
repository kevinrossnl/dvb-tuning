"""The three shell clients (enigma2, Neutrino and VDR) with a real download: every shell with every downloader of this
computer, from a real web server, without stand-ins. Each time an update, the same update again, and the way back. The other
tests of the clients use a stand-in for curl and wget, so they do not see an option that a real one refuses."""
import functools
import http.server
import os
import shutil
import subprocess
import threading

import pytest

import test_neutrino_update as neutrino
import test_update_script as enigma2
import test_vdr_update as vdr

BUSYBOX_WGET = "busybox-wget"


def applets():
	return subprocess.run(["busybox", "--list"], capture_output=True, text=True).stdout.split() if shutil.which("busybox") else []


def gnu_wget():
	return shutil.which("wget") and "GNU Wget" in subprocess.run(["wget", "--version"], capture_output=True, text=True).stdout


WAYS = [pytest.param((shell, downloader), id="%s-%s" % (shell, downloader)) for shell in ("sh", "dash", "busybox")
	for downloader in ("curl", "wget", BUSYBOX_WGET) if (shell, downloader) != ("busybox", "wget")]  # busybox sh takes its own wget


@pytest.fixture
def way(request, tmp_path):
	"""-> (the shell, the environment that chooses the downloader, the options the client then needs)."""
	shell, downloader = request.param
	if not shutil.which(shell):
		pytest.skip("no " + shell)
	env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "no_proxy": "127.0.0.1", "NO_PROXY": "127.0.0.1",
		"SATUPD_DOWNLOADER": "curl" if downloader == "curl" else "wget"}
	if downloader == BUSYBOX_WGET:
		if "wget" not in applets():
			pytest.skip("no BusyBox with wget")
		folder = tmp_path / "busybox-bin"
		folder.mkdir()
		(folder / "wget").symlink_to(shutil.which("busybox"))
		env["PATH"] = "%s:%s" % (folder, env["PATH"])
	elif not (gnu_wget() if downloader == "wget" else shutil.which(downloader)):
		pytest.skip("no " + downloader)
	return shell, env, ["-k"] if downloader == BUSYBOX_WGET else []


@pytest.fixture
def serve():
	"""serve(folder) -> its address on a web server of this test."""
	servers = []

	class Quiet(http.server.SimpleHTTPRequestHandler):
		def log_message(self, *args):
			pass

	def start(folder):
		server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
		servers.append(server)
		threading.Thread(target=server.serve_forever, daemon=True).start()
		return "http://127.0.0.1:%d" % server.server_port
	yield start
	for server in servers:
		server.shutdown()
		server.server_close()


def client(shell, script, env):
	"""run(*options) of a client. A word of the shell or the downloader itself is an error in the client."""
	def run(*options, code=0):
		done = subprocess.run(enigma2.shell_cmd(shell) + [str(script), *map(str, options)], capture_output=True, text=True, env=env, timeout=120)
		assert (done.returncode, done.stderr) == (code, ""), done.stdout + done.stderr
		return done.stdout
	return run


@pytest.mark.parametrize("way", WAYS, indirect=True)
def test_enigma2(way, serve, tmp_path):
	shell, env, options = way
	root, lists = tmp_path / "root", tmp_path / "lists"
	for folder in (root / "etc/tuxbox", root / "etc/enigma2", root / "usr/lib", tmp_path / "work", lists):
		folder.mkdir(parents=True)
	(root / "usr/lib/enigma.info").write_text("distro=openatv\n")
	(root / "etc/tuxbox/satellites.xml").write_text(enigma2.GOOD)
	(lists / "satellites.xml").write_text(enigma2.newer())
	(lists / "SHA256SUMS").write_text("%s  satellites.xml\n" % enigma2.sha256_text(enigma2.newer()))
	run = client(shell, enigma2.SCRIPT, dict(env, SATUPD_ROOT=str(root), SATUPD_TMP=str(tmp_path / "work"), SATUPD_LOG=str(tmp_path / "log")))
	installed = root / "etc/enigma2/satellites.xml"

	update = [*options, "-l", "satellites", "-u", serve(lists)]
	assert "matches SHA256SUMS" in run(*update)
	assert installed.read_text() == enigma2.newer()
	assert "unchanged" in run(*update)
	run("restore")
	assert not installed.exists() and (root / "etc/tuxbox/satellites.xml").read_text() == enigma2.GOOD
	assert list((tmp_path / "work").iterdir()) == []


@pytest.mark.parametrize("way", WAYS, indirect=True)
def test_neutrino(way, serve, tmp_path):
	shell, env, options = way
	root = tmp_path / "root"
	config = root / "var/tuxbox/config"
	config.mkdir(parents=True)
	(tmp_path / "work").mkdir()
	image = neutrino.satellites(40, name="Image")
	(config / "satellites.xml").write_text(image)
	lists = neutrino.results(tmp_path / "lists")
	run = client(shell, neutrino.SCRIPT, dict(env, SATUPD_ROOT=str(root), SATUPD_TMP=str(tmp_path / "work"), SATUPD_LOG=str(tmp_path / "log")))

	update = [*options, "-R", "none", "-o", "satellites", "-u", serve(lists)]
	assert "matches SHA256SUMS" in run(*update)
	assert (config / "satellites.xml").read_text() == (lists / "satellites.xml").read_text()
	assert "up to date" in run(*update)
	run("original", "-R", "none")
	assert (config / "satellites.xml").read_text() == image


@pytest.mark.parametrize("way", WAYS, indirect=True)
def test_vdr(way, serve, tmp_path):
	shell, env, options = way
	(tmp_path / "work").mkdir()
	conf = tmp_path / "channels.conf"
	conf.write_text(vdr.OLD)
	address = serve(vdr.results(tmp_path / "lists"))
	run = client(shell, vdr.SCRIPT, dict(env, SATUPD_TMP=str(tmp_path / "work"), SATUPD_LOG=str(tmp_path / "log"),
		SATUPD_SYSTEMCTL=str(tmp_path / "no-systemctl")))

	install = [*options, "-u", address, "-c", conf, "-R", "none", "install", "be-Telenet", "services/satellites/19.2e/"]
	run(*install)
	assert conf.read_text() == (vdr.EXPECTED / "dvb-c/be-Telenet.conf").read_text() + vdr.SERVICES
	assert "unchanged" in run(*install)
	run("-c", conf, "-R", "none", "restore")
	assert conf.read_text() == vdr.OLD


@pytest.mark.parametrize("way", [pytest.param(("dash", BUSYBOX_WGET), id="dash"), pytest.param(("busybox", BUSYBOX_WGET), id="busybox")],
	indirect=True)
@pytest.mark.parametrize("script, options", [(enigma2.SCRIPT, ["-l", "satellites"]), (neutrino.SCRIPT, ["-R", "none", "-o", "satellites"])],
	ids=["enigma2", "neutrino"])
def test_the_real_busybox_wget_is_recognised(way, tmp_path, script, options):
	"""It can not check a certificate, so without -k the client stops, before it asks for anything: nobody listens at this address."""
	shell, env, _options = way
	for folder in ("etc/enigma2", "var/tuxbox/config"):
		(tmp_path / "root" / folder).mkdir(parents=True)
	env = dict(env, SATUPD_ROOT=str(tmp_path / "root"), SATUPD_TMP=str(tmp_path), SATUPD_LOG=str(tmp_path / "log"))
	assert "only BusyBox wget" in client(shell, script, env)(*options, "-u", "http://127.0.0.1:9", code=1)
