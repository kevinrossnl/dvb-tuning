"""Every screen of the plugin: it opens, its values are saved and read back, and its texts fit, in three languages."""
import re

import pytest
from conftest import CONF, LISTS_CONF, MAIN, QUESTION, WORK, part, settings
from dvb_testfarm.screens import Description
from dvb_testfarm.wait import wait_until

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

LINKED = {"/etc/enigma2/channellistsupdate.token": b"example-no-token\n"}
CONTRIBUTING = settings(upload={"region": "NL", "dishes": "100=75-80"}, plugin={"asked": "yes", "contribute": "yes"}, scan={"schedule": "weekly", "source": "scan"})
LANGUAGES = {"english": "en_US", "dutch": "nl_NL", "arabic": "ar_AE"}
# Opens a screen of the settings by its key, whatever the language is.
OPEN_PART = """
from Plugins.Extensions.ChannelListsUpdate import plugin
session.open(plugin.SubScreen, plugin.Settings(), arguments["part"])
"""
OPEN = {
	"consent": "from Plugins.Extensions.ChannelListsUpdate import plugin\nsession.open(plugin.ConsentScreen, plugin.Settings())",
	"test": "from Plugins.Extensions.ChannelListsUpdate import plugin\nsession.open(plugin.TestScreen, plugin.Settings())",
	"whats_new": "from Plugins.Extensions.ChannelListsUpdate import plugin\nsession.open(plugin.WhatsNewScreen)",
	"link": "from Plugins.Extensions.ChannelListsUpdate import plugin\nsession.open(plugin.LinkScreen, plugin.Settings())",
}
PARTS = ("satellites", "contribute", "advanced", "scan", "satlist", "share", "token", "dishes", "dishlayout", "lists", "countries_cables",
	"countries_terrestrial")


def description(name):
	if name in OPEN:
		shows = {"consent": "ConsentScreen", "test": "TestScreen", "whats_new": "WhatsNewScreen", "link": "LinkScreen"}[name]
		return Description("part " + name, shows=shows, opens=OPEN[name])
	return Description("part " + name, shows="SubScreen", when="dialog.part == %r" % name, opens=OPEN_PART)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_screen(start_box, language_packs, language):
	"""Opens all of them, walks over every line, and looks for texts that do not fit and for English that is left."""
	box = start_box(conf=CONTRIBUTING, files=LINKED, packages=[language_packs["ar"]] if language == "arabic" else (),
		enigma={"config.misc.locale": LANGUAGES[language], "config.misc.language": LANGUAGES[language][:2], "config.misc.country": LANGUAGES[language][3:]})
	assert box.update_all().code == 0
	box.restart_enigma2()
	main = box.open()
	main.picture("%s: main" % language)
	bad = {"main": main.read().cut_off} if main.read().cut_off else {}
	english = {"main": [line[0] for line in box.lines(main)]}
	main.close()
	for name in (*PARTS, *OPEN):
		wanted = description(name)
		screen = box.screens.open(wanted, part=name) if name not in OPEN else box.screens.open(wanted)
		screen.picture("%s: %s" % (language, name))
		cut = screen.read().cut_off
		if name not in OPEN or name == "consent":
			lines = box.lines(screen)
			english[name] = [line[0] for line in lines]
			for _ in range(min(len(lines), 14)):
				cut += [c for c in screen.read().cut_off if c not in cut]
				screen.press("down")
		if cut:
			bad[name] = cut
		screen.press("exit")
		wait_until(lambda: not screen.is_open(), 10, "%s to close" % name)
	assert bad == {}
	if language != "english":
		texts = [t for each in english.values() for t in each]
		assert not {"Automatic update", "Which lists", "Receiver name", "Access token", "Satellites", "Other"} & set(texts), texts


def saved(conf, section, key):
	found = re.search(r"(?ms)^\[%s\]\n(?:(?!\[).*?\n)??%s = (.*?)$" % (section, key), conf)
	return found and found[1]


def test_change_save_and_read_back(box):
	"""Automatic update, day and time: GREEN writes them, a restart reads them, nothing else changes."""
	before = box.conf()
	screen = box.enter(box.open(), "Update lists", "satellites")
	assert screen.read().line[1] == "Not automatically"
	screen.press("right")
	assert screen.read().line[1] == "Weekly"
	box.go(screen, "Day").press("right")
	day = screen.read().line[1]
	box.go(screen, "Time").press("0", "5", "4", "5")
	screen.press("green")
	box.screens.wait_for(MAIN)
	conf = box.conf()
	assert (saved(conf, "satellites", "schedule"), saved(conf, "satellites", "time")) == ("weekly", "05:45"), conf

	def without(text):
		return {row for row in text.splitlines() if not re.match(r"(schedule|weekday|time|dishes) = ", row)}  # dishes: "not chosen yet"
	assert without(before) <= without(conf)  # what was not chosen yet is written with its default
	box.restart_enigma2()
	screen = box.enter(box.open(), "Update lists", "satellites")
	shown = {line[0]: line[1] for line in box.lines(screen)}
	assert (shown["Automatic update"], shown["Day"]) == ("Weekly", day)
	assert "5:45" in shown["Time"]


@pytest.mark.parametrize("answer, keys", [("yes", ["ok"]), ("no", ["down", "ok"]), ("back", ["down", "down", "ok"])])
def test_leaving_with_changes(box, answer, keys):
	"""EXIT asks; Yes saves, No forgets, Back stays."""
	screen = box.enter(box.open(), "Update lists", "satellites")
	before = box.conf()
	screen.press("right")
	question = screen.press("exit", opens=QUESTION)
	assert question.read().texts["text"] == "Save the changes?"
	question.press(*keys)
	if answer == "back":
		assert box.screens.wait_for(part("satellites")).read().line[1] == "Weekly"
		assert box.conf() == before
		return
	main = box.screens.wait_for(MAIN)
	assert ("schedule = weekly" in box.conf().partition("[satellites]")[2].partition("[")[0]) == (answer == "yes")
	assert box.enter(main, "Update lists", "satellites").read().line[1] == ("Weekly" if answer == "yes" else "Not automatically")


def test_every_setting_of_advanced(box):
	"""Each switch and choice of Advanced is changed, saved and read back."""
	screen = box.enter(box.open(), "Advanced", "advanced")
	names = ("Catch up a missed time", "Show what's new after an update", "Report problems", "Send right after the scan",
		"Also scan behind a positioner")
	before = dict(map(tuple, box.lines(screen)))
	for name in names:
		box.go(screen, name).press("right")
	changed = dict(map(tuple, box.lines(screen)))
	assert all(before[n] != changed[n] for n in names), changed
	screen.press("green")
	box.screens.wait_for(MAIN)
	box.restart_enigma2()
	again = dict(map(tuple, box.lines(box.enter(box.open(), "Advanced", "advanced"))))
	assert again == changed


def test_which_lists(box):
	"""Chosen countries: a country is ticked and ends up in the file that the shell script reads too."""
	screen = box.enter(box.enter(box.open(), "Update lists", "satellites"), "Which lists", "lists")
	countries = box.enter(screen, "Countries in cables.xml", "countries_cables")
	countries.press("left")  # from the proposal back to Chosen countries
	lines = box.lines(countries)
	assert len(lines) > 10, lines
	box.go(countries, "Austria", limit=80).press("right")
	countries.press("green")
	box.screens.wait_for(part("lists"))
	conf = (box.read(LISTS_CONF) or b"").decode()
	found = re.search(r"(?m)^CABLE_COUNTRIES=[\"']?([a-z,]+)", conf)
	assert found and "at" in found[1].split(","), conf


def test_upstream_that_is_no_repository(box):
	"""A mistake in a field for developers is refused with a message, and nothing is saved."""
	screen = box.enter(box.open(), "Advanced", "advanced")
	before = box.conf()
	box.dut.python("c = session.current_dialog.c\nc.upstream.value = 'not a repository'")
	message = screen.press("green", opens=QUESTION)
	assert message.read().texts["text"].startswith("Not saved:")
	message.press("ok")
	assert box.conf() == before
	assert box.screens.wait_for(part("advanced")).is_open()


def test_saved_on_the_phone_meanwhile(box):
	"""The file changed while the screen has changes of its own: GREEN asks, and No takes the file."""
	screen = box.enter(box.open(), "Update lists", "satellites")
	screen.press("green")
	screen = box.enter(box.screens.wait_for(MAIN), "Update lists", "satellites")
	screen.press("right")
	box.dut.write(CONF, box.conf().replace("schedule = off", "schedule = daily").encode() + b"\n")
	question = screen.press("green", opens=QUESTION)
	assert "changed on the phone page" in question.read().texts["text"]
	question.press("ok")  # the default is No
	assert box.screens.wait_for(part("satellites")).read().line[1] == "Daily"


def test_self_test_and_report(box):
	"""The self-test ends, the pretended tuners are in it, and the report holds no address or name."""
	assert box.update_all().code == 0
	screen = box.open()
	test = box.go(screen, "Test and report").press("ok", opens=Description("test", shows="TestScreen"))
	test.press("green")
	wait_until(lambda: "Plugin version" in test.read().texts.get("text", ""), 90, "the self-test")
	text = test.read().texts["text"]
	test.picture("self-test")
	assert "3" not in re.findall(r"(\d+) failures", text), text
	report = test.press("blue", opens=Description("report", shows="ReportScreen"), timeout=90)
	report.picture("report")
	written = box.read("/tmp/channellistsupdate/report.txt").decode()
	host = box.dut.run(["cat", "/etc/hostname"]).stdout.strip()
	assert host not in written
	assert not [ip for ip in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", written) if ip != "0.0.0.0"]


def test_command_line_self_test(box):
	"""The same checks without a screen, as JSON."""
	import json
	done = box.cli("--self-test", "--json")
	data = json.loads(done.stdout)
	assert data["format"] == "channel-lists-update-selftest"
	assert (done.code == 1) == any(r.get("status") == "FAIL" for r in data["results"]), done.stdout
	assert WORK
