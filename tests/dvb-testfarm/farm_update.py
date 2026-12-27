"""Updating the lists from a source of our own: what is installed, and what changes in /etc/enigma2 and /etc/tuxbox."""
import hashlib
import json
import re

import pytest
from conftest import CONF, ETC, FILES, LISTS_CONF, MAIN, QUESTION, WORK, part, settings
from dvb_testfarm.wait import wait_until

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

# What enigma2 itself has loaded.
LOADED = """
from Components.NimManager import nimmanager
result = {
	"satellites": sorted(each[0] for each in nimmanager.satList),
	"cables": sorted(each[0] for each in nimmanager.cablesList),
	"terrestrial": sorted(each[0] for each in nimmanager.terrestrialsList),
}
"""
# Files that the plugin or enigma2 rewrites at any moment, whatever the update does.
OWN_STATE = {WORK + name for name in ("state.json", "state.json.lock", "lock", "tuners")}
ENIGMA2 = re.compile(r"/etc/enigma2/(settings|lamedb5?|profile|timers\.xml|epg\.dat|.*\.(tv|radio))")


def unescape(name):
	return name.replace("&quot;", '"').replace("&apos;", "'").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def names_in(data, tag):
	return sorted(unescape(name) for name in re.findall(r'<%s name="([^"]*)"' % tag, data.decode()))


def update_on_screen(box):
	"""Update lists, YELLOW. -> (the screen, the question that comes)."""
	screen = box.enter(box.open(), "Update lists", "satellites")
	return screen, screen.press("yellow", opens=QUESTION, timeout=60)


def test_update_from_the_screen(box, published):
	"""YELLOW installs the published lists, and after Yes enigma2 itself has loaded them."""
	before = box.dut.python(LOADED)
	assert before["satellites"] == [100]
	screen, question = update_on_screen(box)
	question.picture("after the update")
	for name in FILES.values():
		assert name in question.read().texts["text"]
	question.close()  # EXIT is No
	assert "installed" in screen.read().texts["status"]
	assert box.installed() == published["satellites.xml"]
	assert box.state()["satellites"]["active"] is False

	box.restart_enigma2()
	loaded = box.dut.python(LOADED)
	positions = sorted(int(p) % 3600 for p in re.findall(r'position="(-?\d+)"', published["satellites.xml"].decode()))
	assert loaded["satellites"] == positions
	assert loaded["cables"] == names_in(box.installed("cables"), "cable")
	assert loaded["terrestrial"] == names_in(box.installed("terrestrial"), "terrestrial")
	assert box.state()["satellites"]["active"] is True


def test_yes_restarts_enigma2(box):
	"""Yes on the question really ends enigma2 with the exit code for a restart of the GUI."""
	_screen, question = update_on_screen(box)
	question.press("ok")
	wait_until(lambda: box.read("/opt/dvb-testfarm/ended") is not None, 20, "the end of enigma2")
	assert box.read("/opt/dvb-testfarm/ended").strip() == b"3"
	box.screens.restarted = True
	box.dut.run(["rm", "-f", "/opt/dvb-testfarm/ended", "/opt/dvb-testfarm/socket"])
	box.dut.start_enigma2()
	box.screens.wait_until_started()
	assert box.state()["satellites"]["active"] is True


def test_screen_and_command_line_give_the_same(start_box):
	"""Both routes install the same three files."""
	box = start_box()
	done = box.update_all()
	assert done.code == 0, done.stdout
	by_command = {kind: box.installed(kind) for kind in FILES}
	assert all(by_command.values())
	box.dut.run(["sh", "-c", "rm -rf %s %s*.xml" % (WORK, ETC)])
	box.restart_enigma2()
	_screen, question = update_on_screen(box)
	question.close()
	# "File created on" and the rest: the source did not change, so not one byte may differ
	assert {kind: hashlib.sha256(box.installed(kind) or b"").hexdigest() for kind in FILES} == {
		kind: hashlib.sha256(data).hexdigest() for kind, data in by_command.items()}


def test_second_time_changes_nothing(box):
	"""The same source twice: the second run says so and leaves every file as it is."""
	assert box.update_all().code == 0
	before, state = box.tree(), box.state()
	again = box.update_all()
	assert again.code == 0
	assert again.stdout.count("unchanged:") == 3, again.stdout
	after = box.tree()
	assert {p for p in before.keys() | after.keys() if before.get(p) != after.get(p)} - OWN_STATE == set()
	for kind in FILES:
		assert box.state()[kind]["installed_sha"] == state[kind]["installed_sha"]
	assert box.read(WORK + "satellites.xml.previous") is None


def test_only_the_date_differs(box, published):
	"""A newer run of the results with the same content is not an update, so the way back stays."""
	assert box.update_all().code == 0
	first = {kind: box.installed(kind) for kind in FILES}
	box.github.offer(published.copy().newer())
	again = box.update_all()
	assert again.stdout.count("unchanged:") == 3, again.stdout
	assert {kind: box.installed(kind) for kind in FILES} == first


def test_what_changes_on_the_receiver(box):
	"""Only the lists and the plugin's own folder: nothing in /etc/tuxbox, no channels, no settings of enigma2."""
	before = box.tree("/etc")
	assert box.update_all().code == 0
	after = box.tree("/etc")
	changed = {p for p in before.keys() | after.keys() if before.get(p) != after.get(p) and not ENIGMA2.fullmatch(p)}
	assert {p for p in changed if not p.startswith(WORK)} == {ETC + name for name in FILES.values()}
	known = {"state.json", "state.json.lock", "lock", "tuners", "index.json", "changes.json", "cables-region-table.json",
		"terrestrial-region-table.json", "satellites.xml.own", "cables.xml.own", "terrestrial.xml.own"}
	assert {p[len(WORK):] for p in changed if p.startswith(WORK)} <= known


def test_a_real_change(box, published):
	"""A satellite more and one less: installed, the old list is kept, and What's new can be opened."""
	old = published.copy().drop("satellites", lambda n, name: n != 20).seal()
	box.github.offer(old)
	assert box.update_all().code == 0
	box.github.offer(published)
	done = box.update_all()
	assert done.code == 0, done.stdout
	assert box.installed() == published["satellites.xml"]
	assert box.read(WORK + "satellites.xml.previous") == old["satellites.xml"]
	screen = box.enter(box.open(), "Update lists", "satellites")
	news = box.go(screen, "What's new").press("ok")
	shown = box.screens.current()
	assert shown.name == "WhatsNewScreen", news
	assert shown.read().texts


def test_no_token_and_no_account_needed(box):
	"""An update asks only for files of the public repository, without a token."""
	assert box.update_all().code == 0
	requests = box.github.requests()
	assert requests
	assert {r["host"] for r in requests} == {"raw.githubusercontent.com"}
	assert not any(r["token"] for r in requests)


def test_a_very_different_list_is_refused(box, published):
	"""The command line refuses it; the screen asks, No keeps the old list and Yes installs it."""
	assert box.update_all().code == 0
	smaller = published.copy().drop("satellites", lambda n, name: n % 2 == 0).seal()
	box.github.offer(smaller)
	done = box.cli("--update-satellites")
	assert done.code == 1 and "differs too much" in done.stdout
	assert box.installed() == published["satellites.xml"]

	_screen, question = update_on_screen(box)
	view = question.read()
	assert "105 of 210" in view.texts["text"], view.texts["text"]
	question.press("ok")  # the default is No
	assert box.installed() == published["satellites.xml"]
	screen = box.screens.wait_for(part("satellites"))
	question = screen.press("yellow", opens=QUESTION, timeout=60)
	question.press("up", "ok")
	wait_until(lambda: box.installed() == smaller["satellites.xml"], 60, "the smaller list")
	assert box.read(WORK + "satellites.xml.previous") == published["satellites.xml"]


def test_two_at_once(box, published):
	"""A second run waits for nothing and breaks nothing: it says that another one is busy."""
	box.github.say(faults=[{"match": r"satellites\.xml$", "do": "stall"}])
	box.dut.run(["sh", "-c", "(channel-lists-update --update-satellites >/tmp/first 2>&1; echo $? >/tmp/first.code) </dev/null >/dev/null 2>&1 &"])
	wait_until(lambda: any(r["path"].endswith("/satellites.xml") for r in box.github.requests()), 30, "the first download")
	second = box.cli("--update-satellites", timeout=30)
	assert second.code == 1 and "busy" in second.stdout
	screen = box.enter(box.open(), "Update lists", "satellites")
	screen.press("yellow")
	wait_until(lambda: "another update" in screen.read().texts["status"], 20, "the message on the screen")
	assert box.installed() is None


@pytest.mark.parametrize("answer, schedule", [("yes", "weekly"), ("no", "off")])
def test_the_first_question(start_box, answer, schedule):
	"""The welcome question sets the schedule and is asked once."""
	box = start_box(conf=b"")
	box.dut.python(MAIN.opens)
	question = box.screens.wait_for(QUESTION)
	question.picture("the first question")
	question.press(*(["ok"] if answer == "yes" else ["down", "ok"]))
	box.screens.wait_for(MAIN).close()
	conf = box.conf()
	assert re.search(r"(?m)^asked = yes$", conf)
	assert re.search(r"(?ms)^\[satellites\].*?^schedule = %s$" % schedule, conf), conf
	box.open().close()


def test_chosen_countries_and_positions(start_box, published):
	"""The lists hold exactly what was chosen, in the order of the index, plus what a tuner is set to."""
	box = start_box(files={LISTS_CONF: b"POSITIONS=19.2E,13.0E\nCABLE_COUNTRIES=nl,at\nTERRESTRIAL_COUNTRIES=nl\n"})
	done = box.update_all()
	assert done.code == 0, done.stdout
	index = json.loads(published["index.json"])

	def names(kind, wanted):
		return [n for p in index["parts"] if p["kind"] == kind and wanted(p) for _e, n in published.networks(kind, p["path"])]
	assert [n for n in re.findall(r'<sat name="([^"]*)"', box.installed().decode())] == names("satellites", lambda p: p["position"] in (100, 130, 192))
	assert re.findall(r'<cable name="([^"]*)"', box.installed("cables").decode()) == names("cables",
		lambda p: p["group"] == "common-short" or p["code"] in ("nl", "at"))
	assert re.findall(r'<terrestrial name="([^"]*)"', box.installed("terrestrial").decode()) == names("terrestrial",
		lambda p: p["group"] == "common" or p["code"] == "nl")
	box.restart_enigma2()
	assert box.dut.python(LOADED)["satellites"] == [100, 130, 192]


def test_own_source_without_checksums(start_box, published):
	"""A source of the user's own in a folder without index.json and SHA256SUMS: only the content is checked."""
	offered = published.copy()
	offered.files["mine/satellites.xml"] = offered["satellites.xml"]
	box = start_box(offered=offered, conf=settings(satellites={"source": "results:mine/satellites.xml"}))
	done = box.cli("--update-satellites", "--satellites-source", "results:mine/satellites.xml")
	assert done.code == 0 and "only the content was checked" in done.stdout, done.stdout
	assert box.installed() == published["satellites.xml"]
	assert CONF in box.tree()
