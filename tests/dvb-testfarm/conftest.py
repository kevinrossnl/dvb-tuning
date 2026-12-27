"""The plugin in the enigma2 of dvb-testfarm: on the pc (with pretended tuners) or in the image of a receiver.

`box` gives a Box with the plugin installed, a fake GitHub next to it and enigma2 started. See README.md.
"""
import base64
import json
import os
import re
import subprocess
import sys

import pytest
from dvb_testfarm.report import evidence
from dvb_testfarm.screens import Description
from dvb_testfarm.wait import wait_until

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import lists  # noqa: E402
from fakegithub import UPSTREAM  # noqa: E402

GITHUB = "/srv/fake-github"
ETC = "/etc/enigma2/"
WORK = ETC + "channellistsupdate/"
CONF = ETC + "channellistsupdate.conf"
LISTS_CONF = "/etc/channel-lists-update.conf"
PLUGIN = "/usr/lib/enigma2/python/Plugins/Extensions/ChannelListsUpdate/"
PACKAGE = "enigma2-plugin-extensions-channellistsupdate"
HOSTS = "127.0.0.1 raw.githubusercontent.com api.github.com github.com"
# What enigma2 or the plugin writes when something of the plugin went wrong without a crash.
ERRORS = re.compile(r"\[ChannelListsUpdate\] (error|could not open|start: .* failed)")
STAMP = re.compile(r"^<\s*[\d.]+> ?")
FILES = {"satellites": "satellites.xml", "cables": "cables.xml", "terrestrial": "terrestrial.xml"}

MAIN = Description("plugin", shows="MainScreen", opens="from Plugins.Extensions.ChannelListsUpdate.plugin import main\nmain(session)")
QUESTION = Description("question", shows=("MessageBox", "MessageBoxSimple"))
CHOICE = Description("choice", shows="ChoiceBox")


def part(name):
	"""A screen of the settings (layout.SCREENS), which all are the class SubScreen."""
	return Description("part " + name, shows=("SubScreen", "ConsentScreen"), when="dialog.part == %r" % name)


def pytest_addoption(parser):
	parser.addoption("--results", default=os.environ.get("TESTFARM_RESULTS"), help="a checkout of the results branch")


@pytest.fixture(scope="session")
def published(request):
	"""The lists as the project publishes them now."""
	folder = request.config.getoption("--results")
	if not folder:
		pytest.exit("say where a checkout of the results branch is: --results FOLDER", returncode=2)
	return lists.Lists.read(folder)


@pytest.fixture(scope="session")
def package(tmp_path_factory):
	"""The .ipk of this checkout, as the release makes it."""
	out = tmp_path_factory.mktemp("ipk")
	subprocess.run([sys.executable, os.path.join(REPO, "clients/enigma2/build_ipk.py"), str(out)], check=True, capture_output=True)
	return next(out.glob("*.ipk")).read_bytes()


@pytest.fixture(scope="session")
def language_packs(tmp_path_factory):
	"""{language: .ipk} of the full translations that are packages of their own."""
	out = tmp_path_factory.mktemp("packs")
	subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import build_ipk; build_ipk.build_language_packs(sys.argv[2])",
		os.path.join(REPO, "clients/enigma2"), str(out)], check=True, capture_output=True)
	return {path.name.split("_")[0].removeprefix("channellistsupdate-locale-"): path.read_bytes() for path in out.glob("*.ipk")}


def member(ipk, wanted):
	"""One file of an .ipk, which is an ar archive."""
	at = 8
	while at < len(ipk):
		name, size = ipk[at:at + 16].strip().rstrip(b"/").decode(), int(ipk[at + 48:at + 58])
		if name == wanted:
			return ipk[at + 60:at + 60 + size]
		at += 60 + size + size % 2
	raise KeyError(wanted)


@pytest.fixture(scope="session")
def certificate(tmp_path_factory):
	"""A certificate for GitHub's names that only the container of a test trusts. -> (the authority, key and
	certificate of the server, the name of the authority's file in a folder with certificates)."""
	folder = tmp_path_factory.mktemp("certificate")

	def openssl(*words):
		return subprocess.run(["openssl", *words], cwd=folder, check=True, capture_output=True, text=True).stdout
	openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "3650", "-subj", "/CN=fake authority of the test farm",
		"-addext", "keyUsage=critical,keyCertSign", "-keyout", "ca.key", "-out", "ca.pem")
	openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=github.com", "-keyout", "server.key", "-out", "server.csr")
	(folder / "san").write_text("subjectAltName=" + ",".join("DNS:" + name for name in HOSTS.split()[1:]) + "\nbasicConstraints=CA:FALSE\n"
		"authorityKeyIdentifier=keyid\n")
	openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-days", "3650",
		"-extfile", "san", "-out", "server.crt")
	return ((folder / "ca.pem").read_bytes(), (folder / "server.key").read_bytes() + (folder / "server.crt").read_bytes(),
		openssl("x509", "-hash", "-noout", "-in", "ca.pem").strip() + ".0")


class GitHub:
	"""The other side, in the container of the test."""

	def __init__(self, dut):
		self.dut = dut
		self.state = {}
		self.count = 0

	def start(self, offered, certificate):
		authority, server, name = certificate
		sh(self.dut, "mkdir -p " + GITHUB)
		with open(os.path.join(HERE, "fakegithub.py"), "rb") as f:
			self.dut.write(GITHUB + "/fakegithub.py", f.read())
		self.dut.write(GITHUB + "/server.pem", server)
		self.dut.write(GITHUB + "/ca.pem", authority)
		self.dut.write(GITHUB + "/trust.py", TRUST.encode())
		sh(self.dut, "echo '%s' >>/etc/hosts && python3 %s/trust.py %s/ca.pem %s" % (HOSTS, GITHUB, GITHUB, name))
		self.offer(offered)
		with open(os.path.join(REPO, "clients/common/minimum-version.json"), "rb") as f:
			files = {"clients/common/minimum-version.json": base64.b64encode(f.read()).decode()}
		self.dut.write(GITHUB + "/repositories.json", json.dumps({"repos": {UPSTREAM: {"parent": None, "branches": {"main": files}}},
			"pulls": [], "commits": []}).encode())
		self.run()

	def run(self):
		sh(self.dut, "(python3 %s/fakegithub.py %s </dev/null >%s/log 2>&1 &)" % (GITHUB, GITHUB, GITHUB))
		wait_until(lambda: self.dut.run(["python3", "-c", "import socket; socket.create_connection(('127.0.0.1', 443), 2)"]).code == 0,
			20, "the fake GitHub")

	def stop(self):
		"""Nobody listens any more: a connection is refused."""
		sh(self.dut, r"for f in /proc/[0-9]*/cmdline; do if tr '\0' ' ' <$f 2>/dev/null | grep -q '^python3 %s/fakegithub.py'; then n=${f#/proc/}; "
			"kill -9 ${n%%/cmdline}; fi; done" % GITHUB)

	def offer(self, offered):
		self.dut.write(GITHUB + "/lists.tar.gz", offered.archive())
		sh(self.dut, "cd %s && rm -rf results && tar xzf lists.tar.gz" % GITHUB)

	def say(self, **state):
		"""What goes wrong from now on: faults=[...], private=True, signin="accepted". Without anything: nothing."""
		self.count += 1
		self.dut.write(GITHUB + "/control.json", json.dumps(dict(state, id=self.count)).encode())

	def repositories(self, change=None):
		"""The repository of the project, its fork and the pull requests (fakegithub.Repositories); change(data) changes it."""
		data = json.loads(self.dut.read(GITHUB + "/repositories.json"))
		if change:
			change(data)
			self.dut.write(GITHUB + "/repositories.json", json.dumps(data).encode())
		return data

	def requests(self):
		try:
			return [json.loads(line) for line in self.dut.read(GITHUB + "/requests.jsonl").splitlines()]
		except FileNotFoundError:
			return []


# Where this Python looks for certificates differs per image; ask it, and add ours there.
TRUST = r"""
import os, ssl, sys
paths, data = ssl.get_default_verify_paths(), open(sys.argv[1]).read()
if paths.cafile:
    with open(paths.cafile, "a") as f:
        f.write("\n" + data)
folder = paths.capath or os.path.join(os.path.dirname(paths.openssl_cafile), "certs")
os.makedirs(folder, exist_ok=True)
with open(os.path.join(folder, sys.argv[2]), "w") as f:
    f.write(data)
"""


def sh(dut, script, timeout=60):
	done = dut.run(["sh", "-c", script], timeout=timeout)
	assert done.code == 0, "%s\n%s%s" % (script, done.stdout, done.stderr)
	return done.stdout


class Box:
	"""enigma2 with the plugin."""

	def __init__(self, dut, screens, github, tuners):
		self.dut, self.screens, self.github, self.tuners = dut, screens, github, tuners
		self.expected = []  # regular expressions of errors in the log that a test makes on purpose

	# files

	def read(self, path):
		"""The content, None when it is not there."""
		try:
			return self.dut.read(path)
		except FileNotFoundError:
			return None

	def installed(self, kind="satellites"):
		return self.read(ETC + FILES[kind])

	def state(self):
		return json.loads(self.read(WORK + "state.json") or b"{}")

	def conf(self):
		return (self.read(CONF) or b"").decode()

	def tree(self, *folders):
		"""{path: checksum} of every file below the folders."""
		out = sh(self.dut, "find %s -type f -exec cksum {} + 2>/dev/null || true" % " ".join(folders or ("/etc/enigma2/", "/etc/tuxbox/")))
		return {line.split(None, 2)[2]: line.split(None, 2)[0] for line in out.splitlines()}

	def leftovers(self):
		"""Temporary files of the plugin that should be gone."""
		# with a slash: a test makes /etc/enigma2 a link to a full disk, and find does not follow a link by itself
		return [p for p in self.tree("/etc", "/etc/enigma2/", "/tmp/channellistsupdate") if "channellistsupdate-tmp" in p or p.endswith(".tmpswap")]

	# the command line and the screens

	def cli(self, *words, timeout=200):
		return self.dut.run(["channel-lists-update", *words], timeout=timeout)

	def update_all(self, *words, timeout=200):
		return self.cli("--update-satellites", *(["--update-cables", "--update-terrestrial"] if self.tuners else []), *words, timeout=timeout)

	def open(self):
		return self.screens.open(MAIN)

	def go(self, screen, name, limit=40):
		"""Move down to the line that starts with this text."""
		seen = []
		for _ in range(limit):
			view = screen.read()
			text = (view.line or ("",))[0]
			if text.strip().startswith(name):
				return screen
			seen.append(text)
			screen.press("down")
		raise AssertionError("no line %r; there are: %s" % (name, seen))

	def lines(self, screen):
		"""Every line of a settings screen, as its texts."""
		self.screens.wait_for(Description("the same", shows=screen.name))
		return self.dut.python(LINES)

	def enter(self, screen, name, wanted):
		"""Go to a line, press OK and wait for the screen it opens."""
		return self.go(screen, name).press("ok", opens=wanted if isinstance(wanted, Description) else part(wanted))

	def restart_enigma2(self):
		with self.screens.stopped():
			pass

	def log(self):
		return self.dut.read("/tmp/enigma2.log").decode(errors="replace")

	def problems(self):
		"""What the plugin wrote about an error, and every traceback that goes through the plugin."""
		rows = [STAMP.sub("", row) for row in self.log().splitlines()]
		found = []
		for at, row in enumerate(rows):
			if row.startswith("Traceback (most recent call last)"):
				end = next((n for n in range(at + 1, len(rows)) if not rows[n].startswith(" ")), len(rows))
				block = rows[at:end + 1]
				wrong = any("ChannelListsUpdate" in each for each in block)
			else:
				block, wrong = rows[at:at + 8], ERRORS.search(row)
			if wrong and not any(re.search(each, "\n".join(block)) for each in self.expected):
				found.append("\n".join(block))
		return found


LINES = """
result = []
for entry in session.current_dialog["config"].list:
    value = entry[1] if len(entry) > 1 else None
    result.append([entry[0], value.getText() if hasattr(value, "getText") else ""])
"""


def settings(**sections):
	"""The settings file of the plugin; the welcome question was answered unless plugin={"asked": "no"}."""
	sections.setdefault("plugin", {"asked": "yes", "contribute": "no"})
	return "".join("[%s]\n%s\n" % (name, "".join("%s = %s\n" % kv for kv in values.items())) for name, values in sections.items()).encode()


@pytest.fixture
def start_box(dut, screens, published, package, certificate, request):
	"""start_box(offered=Lists, conf=bytes, files={path: bytes}, enigma={setting: value}, packages=[ipk]) -> Box. Before enigma2 starts the
	files are there and the plugin is installed: from its package files on the pc, with opkg in an image."""
	made = []

	def start(offered=None, conf=None, files=None, enigma=None, packages=()):
		github = GitHub(dut)
		tuners = any(mark.args and "pretend-tuner" in mark.args for mark in request.node.iter_markers("dut"))
		box = Box(dut, screens, github, tuners)
		made.append(box)
		dut.stop_enigma2()
		github.start(offered or published, certificate)
		for each in (package, *packages):
			install_package(dut, each)
		for path, data in dict({CONF: settings() if conf is None else conf}, **(files or {})).items():
			sh(dut, "mkdir -p " + os.path.dirname(path))
			dut.write(path, data)
		if enigma:
			lines = "".join("%s=%s\n" % kv for kv in enigma.items())
			old = [row for row in dut.read("/etc/enigma2/settings").decode().splitlines(True) if row.partition("=")[0] not in enigma]
			dut.write("/etc/enigma2/settings", ("".join(old) + lines).encode())
		start_enigma2(dut)
		screens.wait_until_started()
		return box

	yield start
	for box in made:
		log = box.log()
		evidence.log("enigma2 about the plugin", "\n".join(r for r in log.splitlines() if "ChannelListsUpdate" in r))
		evidence.log("requests to GitHub", "\n".join("%(method)s %(host)s%(path)s" % r for r in box.github.requests()))
		assert box.problems() == [], "the plugin wrote an error in the log of enigma2"
		assert box.leftovers() == []


def has_opkg(dut):
	return bool(dut.properties().get("opkg"))


def start_enigma2(dut):
	if has_opkg(dut):
		dut.restart()
	else:
		dut.start_enigma2()


def install_package(dut, package):
	if has_opkg(dut):
		dut.write("/tmp/plugin.ipk", package)
		done = dut.run(["opkg", "install", "/tmp/plugin.ipk"], timeout=180)
		assert done.code == 0, done.stdout + done.stderr
	else:
		dut.write("/tmp/plugin.tar.gz", member(package, "data.tar.gz"))
		sh(dut, "tar xzf /tmp/plugin.tar.gz --no-overwrite-dir --no-same-owner -C /")


@pytest.fixture
def box(start_box):
	return start_box()

