"""The update that runs by itself: only in standby, only when nothing records and no timer is near, with a restart of enigma2
that comes back in standby. The times are real; only the waiting before the first look is shorter (QUICK)."""
import re
import time

import pytest
from conftest import CONF, FILES, LISTS_CONF, settings, sh
from dvb_testfarm.wait import wait_until

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

PLUGIN = "from Plugins.Extensions.ChannelListsUpdate import plugin\n"
# The plugin waits ten minutes after a start, two and a half after going to standby, and five between two looks.
QUICK = PLUGIN + "plugin.scanlogic.START_DELAY, plugin.scanlogic.STANDBY_DELAY, plugin.CHECK_INTERVAL = 0, 2, 3"
STANDBY = "from Screens import Standby\nresult = Standby.inStandby is not None"
SLEEP = "from Screens.Standby import Standby\nsession.open(Standby)"
WAKE = "from Screens import Standby\nStandby.inStandby.Power()"
IDLE = PLUGIN + "result = not plugin.scheduler.busy and plugin.active_job.name is None"
DISH = "config.Nims.0.dvbs.diseqcA"
ENDED = "/opt/dvb-testfarm/ended"


def moment(box, minutes):
	"""HH:MM on the clock of the receiver, this many minutes from now."""
	return sh(box.dut, "date -d '%+d minutes' +%%H:%%M" % minutes).strip()


def daily(minutes, box, window=0, **more):
	return settings(satellites=dict({"schedule": "daily", "time": moment(box, minutes), "window": str(window)}, **more), scan={"schedule": "off"})


def set_conf(box, conf):
	box.dut.write(CONF, conf)


def standby(box):
	box.dut.python(QUICK)
	box.dut.python(SLEEP)
	wait_until(lambda: box.dut.python(STANDBY), 15, "standby")


def wake(box):
	box.dut.python(WAKE)
	wait_until(lambda: not box.dut.python(STANDBY), 15, "the end of standby")


def looks(box):
	"""How often the scheduler said something about the update of the lists."""
	return [row for row in box.log().splitlines() if "satellites.xml" in row and "ChannelListsUpdate" in row]


def restarted(box):
	"""enigma2 ended by itself with the code for a restart of the GUI; start it, as the image does."""
	wait_until(lambda: box.read(ENDED) is not None, 90, "the restart of enigma2")
	assert box.read(ENDED).strip() == b"3"
	log = box.log()
	box.screens.restarted = True
	box.dut.run(["rm", "-f", ENDED, "/opt/dvb-testfarm/socket"])
	box.dut.start_enigma2()
	box.screens.wait_until_started()
	return log


def quiet(box, seconds=12):
	"""Several looks later there is still nothing installed and enigma2 still runs."""
	end = time.monotonic() + seconds
	while time.monotonic() < end:
		assert box.installed() is None and box.read(ENDED) is None
		time.sleep(1)


def test_an_update_in_standby(box, published):
	"""Due, but the receiver is in use: nothing. In standby: the lists come, enigma2 restarts once, is in standby again, has
	loaded them, and does not update a second time. Switched on it is a normal receiver."""
	set_conf(box, daily(-2, box))
	box.dut.python(QUICK)
	box.dut.python(PLUGIN + "plugin.scheduler.check()")
	quiet(box, 8)
	assert any("not in standby" in row for row in looks(box))

	standby(box)
	log = restarted(box)
	assert "Traceback" not in log.split("restarting the GUI")[0].split("[ChannelListsUpdate]", 1)[-1]
	assert {kind: box.installed(kind) is not None for kind in FILES} == dict.fromkeys(FILES, True)
	assert box.installed() == published["satellites.xml"]
	wait_until(lambda: box.dut.python(STANDBY), 40, "standby after the restart")
	state = box.state()
	assert state["satellites"]["active"] is True and state["satellites"]["ok"] is True
	assert len(box.dut.python("from Components.NimManager import nimmanager\nresult = [x[0] for x in nimmanager.satList]")) == published["satellites.xml"].count(b"<sat ")

	asked = len(box.github.requests())
	box.dut.python(QUICK)
	for _ in range(3):
		box.dut.python(PLUGIN + "plugin.scheduler.check()")
	assert len(box.github.requests()) == asked and box.read(ENDED) is None
	wake(box)
	box.open().close()


def test_without_a_schedule(box):
	set_conf(box, settings(satellites={"schedule": "off"}, scan={"schedule": "off"}))
	standby(box)
	quiet(box)
	assert box.github.requests() == []


@pytest.mark.parametrize("window", [30, 0])
def test_a_missed_time(box, window):
	"""Two hours late: outside the window it waits for the next day, without a window it is caught up."""
	set_conf(box, daily(-120, box, window))
	standby(box)
	if window:
		quiet(box)
		assert box.github.requests() == []
	else:
		restarted(box)
		assert box.installed() is not None


def test_a_timer_that_starts_soon(box):
	"""A timer in four minutes: the update waits; without the timer it goes on."""
	set_conf(box, daily(-2, box))
	box.dut.python(TIMER)
	standby(box)
	quiet(box)
	assert any("a timer starts at" in row for row in looks(box))
	box.dut.python("timer = session.nav.RecordTimer\nfor each in list(timer.timer_list):\n    timer.removeEntry(each)\nresult = len(timer.timer_list)")
	restarted(box)
	assert box.installed() is not None


TIMER = """
import time
from RecordTimer import RecordTimerEntry
from ServiceReference import ServiceReference
begin = int(time.time()) + 240
entry = RecordTimerEntry(ServiceReference("1:0:1:3E9:1:20FA:640000:0:0:0:"), begin, begin + 600, "example", "", None)
session.nav.RecordTimer.record(entry)
result = len(session.nav.RecordTimer.timer_list)
"""


def test_a_download_that_fails_at_night(box, published):
	"""The server is busy: another try after a quarter of an hour, not at every look; then it works."""
	box.github.say(faults=[{"match": "raw", "do": "status", "status": 503}])
	set_conf(box, daily(-2, box))
	standby(box)
	wait_until(lambda: box.state().get("satellites_scheduled_retry_at"), 60, "the time of the next try")
	now = int(sh(box.dut, "date +%s"))
	assert 13 * 60 <= box.state()["satellites_scheduled_retry_at"] - now <= 15 * 60
	wait_until(lambda: box.dut.python(IDLE), 15, "the end of this try")
	wait_until(lambda: "self-test after the update" in box.log(), 30, "the self-test, which looks once itself")
	asked = len(box.github.requests())
	quiet(box)
	assert len(box.github.requests()) == asked
	box.github.say()
	box.dut.python(PLUGIN + "plugin.uploader.update_json(plugin.STATE_FILE, lambda s: s.__setitem__('satellites_scheduled_retry_at', 1))")
	restarted(box)
	assert box.installed() == published["satellites.xml"]


def test_switched_on_during_the_update(box, published):
	"""Somebody switches the receiver on while the lists come in: no restart under his hands. The lists wait for the next
	standby, and the plugin says that a restart is needed."""
	set_conf(box, daily(-2, box))
	box.github.say(faults=[{"match": r"SHA256SUMS$", "do": "slow", "seconds": 6}])
	standby(box)
	wait_until(lambda: box.github.requests(), 40, "the first request")
	wake(box)
	wait_until(lambda: box.installed() is not None and box.dut.python(IDLE), 90, "the lists")
	time.sleep(8)
	assert box.read(ENDED) is None and box.state()["satellites"]["active"] is False
	box.open().close()
	standby(box)
	restarted(box)
	assert box.state()["satellites"]["active"] is True
	wait_until(lambda: box.dut.python(STANDBY), 40, "standby after the restart")


def test_a_change_of_the_tuner_brings_other_lists(start_box):
	"""The dish points at another position: the next standby fetches the list of that position, also when the update of today
	is done."""
	box = start_box(files={LISTS_CONF: b"POSITIONS=auto\n"}, enigma={DISH: "192"})
	set_conf(box, daily(-2, box))
	assert box.cli("--update-satellites").code == 0
	assert re.findall(rb'position="(-?\d+)"', box.installed()) == [b"192"]
	box.dut.python(PLUGIN + "import time\nplugin.uploader.update_json(plugin.STATE_FILE, lambda s: s.__setitem__('satellites_scheduled', int(time.time())))")
	standby(box)
	time.sleep(8)
	assert re.findall(rb'position="(-?\d+)"', box.installed()) == [b"192"]  # nothing changed, so nothing to do
	restarted(box)  # for the list of the command line
	with box.screens.stopped():
		text = box.dut.read("/etc/enigma2/settings").decode()
		box.dut.write("/etc/enigma2/settings", re.sub(r"(?m)^%s=.*$" % re.escape(DISH), DISH + "=130", text).encode())
	standby(box)
	restarted(box)
	assert re.findall(rb'position="(-?\d+)"', box.installed()) == [b"130"]
