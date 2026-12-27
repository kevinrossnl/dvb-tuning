"""The ways back: the previous list, the list of the image, and the user's own list of before the plugin."""
import pytest
from conftest import CHOICE, ETC, FILES, QUESTION, WORK, part

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

OWN = {
	"satellites": b'<?xml version="1.0" encoding="iso-8859-1"?>\n<satellites>\n\t<sat name="My dish \xe9" flags="0" position="192">\n'
		b'\t\t<transponder frequency="11494000" symbol_rate="22000000" polarization="0" fec_inner="3" system="1" modulation="2"/>\n\t</sat>\n</satellites>\n',
	"cables": b'<?xml version="1.0" encoding="utf-8"?>\n<cables>\n\t<cable name="My cable" flags="9">\n'
		b'\t\t<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="3"/>\n\t</cable>\n</cables>\n',
	"terrestrial": b'<?xml version="1.0" encoding="utf-8"?>\n<locations>\n\t<terrestrial name="My aerial" flags="5">\n'
		b'\t\t<transponder centre_frequency="506000000" bandwidth="0" system="1"/>\n\t</terrestrial>\n</locations>\n',
}
WHAT = {"satellites": "satellites.xml", "cables": "cables.xml", "terrestrial": "terrestrial.xml"}


def older(published):
	"""The lists of a week ago: every list has one network less, in the full list and in every part."""
	copy = published.copy().drop("satellites", lambda n, name: n != 20)
	for path in [p for p in copy.files if "/cables/" in p or "/terrestrial/" in p]:
		data = copy.files[path]
		copy.files[path] = data.replace(b"\t\t<transponder ", b"\t\t<!-- older --><transponder ", 1)
	return copy.seal()


def choose(box, text):
	"""Update lists, Restore, this line, Yes, and no restart. -> the screen."""
	screen = box.enter(box.open(), "Update lists", "satellites")
	choice = box.go(screen, "Restore").press("ok", opens=CHOICE)
	for _ in range(12):
		if (choice.read().selected or "") == text:
			break
		choice.press("down")
	assert choice.read().selected == text
	question = choice.press("ok", opens=QUESTION)
	question.press("ok")  # Yes is the default
	restart = box.screens.wait_for(QUESTION)
	assert "Restart the GUI now?" in restart.read().texts["text"]
	restart.close()
	return box.screens.wait_for(part("satellites"))


@pytest.fixture
def twice(start_box, published):
	"""Two updates after each other, over the user's own lists."""
	first = older(published)
	box = start_box(offered=first, files={ETC + FILES[kind]: data for kind, data in OWN.items()})
	assert box.update_all().code == 0
	box.first = {kind: box.installed(kind) for kind in FILES}
	box.github.offer(published)
	done = box.update_all()
	assert done.code == 0, done.stdout
	box.second = {kind: box.installed(kind) for kind in FILES}
	assert all(box.first[kind] != box.second[kind] for kind in FILES)
	return box


@pytest.mark.parametrize("kind", FILES)
def test_previous(twice, kind):
	"""The previous list comes back byte for byte, and doing it again undoes it. The other lists stay."""
	text = "Restore the previous " + WHAT[kind]
	choose(twice, text)
	assert twice.installed(kind) == twice.first[kind]
	twice.screens.current().close()
	choose(twice, text)
	assert twice.installed(kind) == twice.second[kind]
	for other in set(FILES) - {kind}:
		assert twice.installed(other) == twice.second[other]


@pytest.mark.parametrize("kind", FILES)
def test_the_list_of_the_image(twice, kind):
	"""Ours goes away, enigma2 reads that of the image again; /etc/tuxbox was never touched."""
	image = twice.read("/etc/tuxbox/" + FILES[kind])
	choose(twice, "Use the list that came with the box again" if kind == "satellites" else "Use the %s that came with the box again" % WHAT[kind])
	assert twice.installed(kind) is None
	assert twice.read("/etc/tuxbox/" + FILES[kind]) == image
	twice.restart_enigma2()
	found = twice.dut.python("from Components.NimManager import nimmanager\nresult = [str(x[1] if %r == 'satellites' else x[0]) for x in %s]" % (
		kind, {"satellites": "nimmanager.satList", "cables": "nimmanager.cablesList", "terrestrial": "nimmanager.terrestrialsList"}[kind]))
	assert len(found) == 1 and "Pretend" in found[0]


@pytest.mark.parametrize("kind", FILES)
def test_the_own_list(twice, kind):
	"""The user's own list of before the first update, byte for byte, also after two updates."""
	choose(twice, "Put your own %s back" % WHAT[kind])
	assert twice.installed(kind) == OWN[kind]
	assert twice.read(WORK + FILES[kind] + ".previous") == twice.second[kind]


def test_command_line(twice):
	"""The same three ways back without a screen."""
	for kind in FILES:
		for which, expected in (("previous", twice.first[kind]), ("previous", twice.second[kind]), ("own", OWN[kind]), ("image", None)):
			done = twice.cli("--restore-" + kind, which)
			assert done.code == 0, done.stdout
			assert twice.installed(kind) == expected, (kind, which)
	again = twice.cli("--restore-satellites", "image")
	assert again.code == 0 and "already reads the image" in again.stdout


def test_nothing_to_go_back_to(box):
	"""Before the first update there is no line Restore, and the command line says why it can not."""
	screen = box.enter(box.open(), "Update lists", "satellites")
	assert not any(line[0].startswith("Restore") for line in box.lines(screen))
	done = box.cli("--restore-satellites", "previous")
	assert done.code == 1 and "there is no satellites.xml.previous" in done.stdout


def test_an_update_after_going_back(twice):
	"""After the list of the image, an update installs ours again, and the own list is still the first one."""
	assert twice.cli("--restore-satellites", "image").code == 0
	assert twice.cli("--update-satellites").code == 0
	assert twice.installed() == twice.second["satellites"]
	assert twice.read(WORK + "satellites.xml.own") == OWN["satellites"]
