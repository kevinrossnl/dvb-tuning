"""The pictures of the user guide (docs/users/images), made again in the image of a receiver: guide/scenes.json says which keys lead
to which screen. A test fails when the keys lead somewhere else, the title is another one or a text does not fit. How many pixels
differ from the guide is only reported: the guide may lag behind. The pictures go to out/testfarm/guide (TESTFARM_PICTURES)."""
import configparser
import io
import json
import os
from pathlib import Path

import pytest
from conftest import ETC, HERE, REPO, WORK
from dvb_testfarm.report import evidence
from dvb_testfarm.screens import Description
from pictures import differences, read_png

pytestmark = pytest.mark.dut("enigma2.python", "opkg", "pretend-tuner", impact="reversible")

GUIDE = Path(HERE, "guide")
SCENES = {scene["name"]: scene for scene in json.loads((GUIDE / "scenes.json").read_text(encoding="utf-8"))["scenes"]}
OUT = Path(os.environ.get("TESTFARM_PICTURES") or Path(REPO, "out/testfarm/guide"))
OPEN = "from Plugins.Extensions.ChannelListsUpdate.plugin import main\nmain(session)"
# What differs at every start gets a fixed value: the address and the key of the QR code, the time that is left, and the clock.
# The receiver of the guide has only satellite tuners. farm_phone.py is about the page itself; here it only has to be there.
FIXED = """
import sys, time
from Plugins.Extensions.ChannelListsUpdate import plugin as p
issue = p.webconfig.Keys.issue
def example_key(keys):
    issue(keys)
    keys.key = "EXAMPLEKEY"
    return "EXAMPLEKEY"
p.webconfig.Keys.issue = example_key
p.webconfig.Keys.remaining = lambda keys: 594 if keys.key or keys.session else 0
p.box_ip = lambda: "192.0.2.10"
p.uploader.tuner_deliveries = lambda *words, **more: {"satellite"}
p.web_registered = True

class Clock:
    def __getattr__(self, name):
        return getattr(time, name)
    def time(self):
        return 1797878100.0
    def localtime(self, moment=None):
        return time.localtime(self.time() if moment is None else moment)
for name, module in list(sys.modules.items()):
    if "ChannelListsUpdate" in name and getattr(module, "time", None) is time:
        module.time = Clock()
"""


def conf(changes):
	"""The settings of the guide with those of a scene: {section: {name: value, None: left out}}."""
	found = configparser.ConfigParser(interpolation=None)
	found.read(GUIDE / "plugin.conf", encoding="utf-8")
	for section, values in changes.items():
		for name, value in values.items():
			if value is None:
				found.remove_option(section, name)
			else:
				found.set(section, name, value)
	text = io.StringIO()
	found.write(text)
	return text.getvalue().encode()


def wait_for(box, screen):
	return box.screens.wait_for(Description("guide " + screen, shows=screen), timeout=30)


@pytest.mark.parametrize("name", SCENES)
def test_a_picture_of_the_guide(start_box, published, name):
	scene = SCENES[name]
	files = {WORK + each: (GUIDE / each).read_bytes() for each in ("state.json", "changes.json")}
	files[ETC + "satellites.xml"] = published["satellites.xml"]  # a pretended tuner brings a list with one satellite
	if scene.get("token", True):
		files["/etc/enigma2/channellistsupdate.token"] = b"example-no-token\n"
	tuner = dict(line.split("=", 1) for line in (GUIDE / "tuner").read_text(encoding="utf-8").splitlines())
	box = start_box(conf=conf(scene.get("conf", {})), files=files, enigma=tuner)
	box.dut.python(FIXED)
	box.screens.main()
	box.dut.python(OPEN)
	screen = wait_for(box, "MessageBox" if name == "first-start-question" else "MainScreen")
	for key in scene.get("keys", ()):
		if isinstance(key, str):
			box.screens.current().press(key)
		elif "choose" in key:
			box.go(box.screens.current(), key["choose"])
		else:
			wait_for(box, key["wait"])
	screen = wait_for(box, scene["screen"])
	said, picture = screen.read(), screen.picture(name)
	# several screens of the plugin are the same class, so the class alone says too little
	assert said.title == scene["title"]
	assert said.cut_off == []
	report(name, picture)


def report(name, picture):
	OUT.mkdir(parents=True, exist_ok=True)
	(OUT / (name + ".png")).write_bytes(picture)
	guide = read_png(Path(REPO, "docs/users/images", name + ".png").read_bytes())
	count = differences(read_png(picture), guide)
	evidence.log("next to the user guide", "%d of %d pixels differ" % (count, guide[0] * guide[1]))
	notes = OUT / "differences.json"
	said = json.loads(notes.read_text(encoding="utf-8")) if notes.is_file() else {}
	notes.write_text(json.dumps(dict(said, **{name: count}), indent=1), encoding="utf-8")
