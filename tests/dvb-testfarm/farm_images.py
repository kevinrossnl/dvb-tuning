"""The scripts, the lite plugin and the command line of the plugin in every image of images.tsv, also those without the plugin
(Python 2, VTi) and with Neutrino. The checks are a script that runs in the image (in_image/inside.sh), with nothing but the shell,
BusyBox, Python, opkg and OpenSSL of that image; enigma2 does not run. farm_image.py and farm_shell.py look at one image with enigma2."""
import io
import os
import subprocess
import tarfile
from pathlib import Path

import checklines
import containers
import pytest
from conftest import HERE
from dvb_testfarm.report import evidence

GROUPS = {"env": "", "script": "enigma2", "lists": "enigma2", "shells": "", "neutrino": "neutrino", "lite": "23", "cli": "3", "langpack": "3"}
WITH_FEED = {"script", "neutrino", "shells", "cli", "langpack"}
LIMIT = 1500
pytestmark = pytest.mark.dut("files", impact="reversible")


def table(name, columns, needed):
	variable = {"images": "TESTFARM_IMAGE_TABLE", "known-failures": "TESTFARM_KNOWN_FAILURES"}[name]
	path = Path(os.environ.get(variable) or Path(HERE, name + ".tsv"))
	if not path.is_file():
		if needed:
			pytest.skip("no %s: copy %s.example.tsv and name your images" % (path, name))
		return ""
	text = path.read_text(encoding="utf-8")
	checklines.table(text, columns)
	return text


@pytest.fixture
def image(dut):
	"""-> (the name, the kind, its Python) of the image of this device."""
	mine = [row for row in checklines.table(table("images", 3, True), 3) if row[0] == dut.device.name]
	if not mine:
		pytest.skip("%s is not in images.tsv" % dut.device.name)
	return mine[0]


@pytest.fixture(scope="session")
def content(tmp_path_factory, request):
	"""The folder with everything the checks need, and the same as a tar file."""
	folder = tmp_path_factory.mktemp("in-image") / "t"
	results = request.config.getoption("--results")
	subprocess.run(["sh", os.path.join(HERE, "in_image/prepare.sh"), results, str(folder)], check=True)
	data = io.BytesIO()
	with tarfile.open(fileobj=data, mode="w", format=tarfile.USTAR_FORMAT) as archive:
		archive.add(folder, "t")
	return folder, data.getvalue()


def is_for(group, kind, python):
	wanted = GROUPS[group]
	if wanted in ("enigma2", "neutrino"):
		return (kind == "neutrino") == (wanted == "neutrino")
	return not wanted or kind != "neutrino" and any(each in wanted for each in python.split("+"))


def judge(name, group, text):
	evidence.log("checks of " + group, text)
	found = checklines.read(text)
	assert found, "no check said anything: " + text[-2000:]
	new, gone = checklines.judge(found, checklines.known(table("known-failures", 3, False), name))
	if gone:
		evidence.log("known failures that are gone", "\n".join(gone))
	assert new == {}


@pytest.mark.parametrize("group", GROUPS)
def test_in_the_image(dut, services, image, content, group):
	name, kind, python = image
	if not is_for(group, kind, python):
		pytest.skip("%s is not for %s (%s, Python %s)" % (group, name, kind, python))
	folder, data = content
	address = ""
	if group in WITH_FEED:
		feed = folder / "feed"
		files = {path.relative_to(feed).as_posix(): path for path in feed.rglob("*") if path.is_file() and "metadata" not in path.parts}
		address = services.start("packages", files=files, beside=dut).url
	dut.write("/tmp/t.tar", data)
	done = dut.run(["tar", "-xf", "/tmp/t.tar", "-C", "/"], timeout=300)
	assert done.code == 0, done.stderr
	dut.run(["rm", "/tmp/t.tar"])
	done = dut.run(["/bin/sh", "-c", "export KIND=%s FEED_URL=%s OFFLINE=1; exec /bin/sh /t/in_image/inside.sh %s 2>&1" % (kind, address, group)],
		timeout=LIMIT)
	assert done.code == 0, done.stdout[-2000:]
	judge(name, group, done.stdout)


def test_the_real_server(dut, image, content):
	"""The certificates of the image against github.com, and the lists from the address that is built in. The containers of
	dvb-testfarm have no network, so this is one next to it, and only when asked for."""
	if os.environ.get("TESTFARM_ONLINE") != "1":
		pytest.skip("asks github.com: start it with TESTFARM_ONLINE=1")
	name, kind, _python = image
	of = containers.docker("inspect", "--format={{.Config.Image}}", dut.container).decode().strip()
	platform = containers.docker("inspect", "--format={{.Os}}/{{.Architecture}}/{{.Variant}}", of).decode().strip().rstrip("/")
	code, text = containers.run(of, ["/bin/sh", "-c", "exec /bin/sh /t/in_image/inside.sh online 2>&1"], content[1],
		["--platform=" + platform, "--env=KIND=" + kind])
	assert code == 0, text[-2000:]
	judge(name, "online", text)
