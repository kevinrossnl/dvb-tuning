"""Does a list work? Proven without a dish: the plugin installs its list, enigma2 starts with it and searches, and
pretended transponders are on air. A transponder is only received at its own frequency, polarisation and symbol rate, so
every channel that is found proves one line of the list, and that enigma2 reads that line the way it is meant.

What is on air does not come from the list itself where that is possible: for satellite what receivers really received
(services/), for cable and terrestrial the data of the operator or the authority (sources/).
"""
import json
import os
import re

import pytest
from conftest import LISTS_CONF
from dvb_testfarm.modules import tables
from dvb_testfarm.modules.stream import PretendTuner, Transponder
from dvb_testfarm.report import evidence
from dvb_testfarm.wait import wait_until

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

POSITION = 192
RATE = 200_000
# enigma2's own functions for "all transponders of this satellite / provider / region", from its own search screen.
SEARCH = """
from Screens import ScanSetup
from Screens.ServiceScan import ServiceScan
transponders = []
ScanSetup.%s
session.testfarm_wanted = len(transponders)
session.testfarm_search = session.open(ServiceScan, [dict(transponders=transponders, feid=%d, flags=0, networkid=0)])
result = len(transponders)
"""
KINDS = {
	"satellite": ("getInitialTransponderList(transponders, %d)" % POSITION, 0),
	"cable": ("getInitialCableTransponderList(transponders, 1)", 1),
	"terrestrial": ("getInitialTerrestrialTransponderList(transponders, %r)", 2),
}


def on_air(system, number, name, frequency, polarisation=None, symbol_rate=None):
	"""A transponder with one channel, that is called what we want to find."""
	data = tables.stream(tables.basic(tsid=number, onid=0x20FA, services=[tables.Service(1000 + number, name)]), seconds=2, rate=RATE)
	return Transponder(system, frequency=frequency, data=data, rate=RATE, polarisation=polarisation, symbol_rate=symbol_rate)


def search(box, kind, *words, limit=600):
	"""Let enigma2 search with the list it has loaded. -> (how many transponders the list gave, the names it found)."""
	source, tuner = KINDS[kind]
	count = box.dut.python(SEARCH % (source % words if words else source, tuner))
	if not count:
		box.screens.current().close()
		return 0, set()
	wait_until(lambda: box.dut.python("s = session.testfarm_search\nresult = s.state != s.RUNNING"), limit, "the search")
	done, found = box.dut.python("s = session.testfarm_search\nresult = [s.state == s.DONE, [each[0] for each in s.serviceList]]\ns.close()")
	assert done, "enigma2 reports an error while searching"
	evidence.log("search: %s" % kind, "%d transponders in the list, %d channels found\n%s" % (count, len(found), "\n".join(sorted(found))))
	return count, set(found)


def received(folder, position):
	"""{name: (frequency, polarisation, symbol rate)} of what receivers received at a position."""
	with open(os.path.join(folder, "services/satellites/%s/services.json" % position), encoding="utf-8") as f:
		found = json.load(f)["transponders"]
	return {"%d %s %d" % (t["frequency"] // 1000, t["polarization"], t["symbol_rate"] // 1000): (t["frequency"], t["polarization"].lower(), t["symbol_rate"])
		for t in found if t["polarization"] in "HV"}


OLD = b"""<?xml version="1.0" encoding="utf-8"?>
<satellites>
	<sat name="Astra (old)" flags="0" position="192">
		<transponder frequency="11494000" symbol_rate="22000000" polarization="0" fec_inner="3" system="1" modulation="2"/>
		<transponder frequency="12999000" symbol_rate="22000000" polarization="0" fec_inner="3" system="1" modulation="2"/>
	</sat>
</satellites>
"""


def test_satellite(start_box, request):
	"""All that receivers really receive on 19.2E is on air. With the old list of the image enigma2 finds next to nothing;
	after the update it finds every transponder."""
	real = received(request.config.getoption("--results"), "19.2E")
	assert len(real) > 60
	box = start_box(files={"/etc/tuxbox/satellites.xml": OLD}, enigma={"config.Nims.0.dvbs.diseqcA": str(POSITION)})
	air = PretendTuner(box.dut)
	air.on_air(*(on_air("dvb-s", number, name, *values) for number, (name, values) in enumerate(real.items(), 1)))
	count, before = search(box, "satellite")
	assert count == 2 and len(before) <= 1

	assert box.cli("--update-satellites").code == 0
	box.restart_enigma2()
	count, after = search(box, "satellite")
	assert count == published_count(box, 'position="%d"' % POSITION)
	assert after == set(real), "not found: %s" % sorted(set(real) - after)


def published_count(box, wanted):
	return re.search(r"<sat [^>]*%s>(.*?)</sat>" % wanted, box.installed().decode(), re.S)[1].count("<transponder ")


def test_what_is_not_in_the_list_is_not_found(start_box, published):
	"""The control: without these lines the same search does not find them, so the test above can fail."""
	smaller = published.copy()
	text = smaller["satellites.xml"].decode()
	element = re.search(r'\t<sat [^>]*position="%d">.*?</sat>\n' % POSITION, text, re.S)[0]
	lines = re.findall(r"\t\t<transponder .*?/>\n", element)
	keep = [line for line in lines if 'polarization="0"' in line or 'polarization="1"' in line]
	short = element.replace("".join(lines), "".join(keep[:3] + [keep[4].replace('polarization="0"', 'polarization="X"').replace(
		'polarization="1"', 'polarization="0"').replace('polarization="X"', 'polarization="1"')]))
	smaller["satellites.xml"] = text.replace(element, short).encode()
	box = start_box(offered=smaller.seal(), enigma={"config.Nims.0.dvbs.diseqcA": str(POSITION)})

	def values(line):
		v = dict(re.findall(r'(\w+)="(\d+)"', line))
		return int(v["frequency"]), "hv"[int(v["polarization"])], int(v["symbol_rate"])
	assert box.cli("--update-satellites").code == 0
	box.restart_enigma2()
	PretendTuner(box.dut).on_air(*(on_air("dvb-s", n + 1, "line %d" % n, *values(line)) for n, line in enumerate(keep[:5])))
	count, found = search(box, "satellite")
	assert count == 4
	assert found == {"line 0", "line 1", "line 2"}  # 3 is not in the list, 4 has the other polarisation there


def networks_of(folder, path, tag):
	with open(os.path.join(folder, path), encoding="utf-8") as f:
		text = f.read()
	return {m[1]: [dict(re.findall(r'(\w+)="([^"]*)"', line)) for line in re.findall(r"<transponder .*?/>", m[2])]
		for m in re.finditer(r'<%s name="([^"]*)"[^>]*>(.*?)</%s>' % (tag, tag), text, re.S)}


CABLES = [("fi-telia.xml", "Telia", "fi"), ("li-dorfnetz.xml", "kabel Dorfnetz", "li"), ("mk-telekabel.xml", "Telekabel Bitola", "mk")]


@pytest.mark.parametrize("file, provider, country", CABLES, ids=[c[2] for c in CABLES])
def test_cable(start_box, request, file, provider, country):
	"""What the operator itself says is on air; enigma2 searches with the provider of our list."""
	real = {t["frequency"]: t for t in networks_of(request.config.getoption("--results"), "sources/cables/" + file, "cable")[provider]}
	assert len(real) > 5
	box = start_box(files={LISTS_CONF: b"CABLE_COUNTRIES=%s\n" % country.encode()})
	assert box.cli("--update-cables").code == 0
	set_tuner(box, "config.Nims.1.dvbc.scan_provider", provider)
	names = {"%d kHz" % int(f): t for f, t in real.items()}
	PretendTuner(box.dut).on_air(*(on_air("dvb-c", n, name, int(t["frequency"]), symbol_rate=int(t["symbol_rate"]))
		for n, (name, t) in enumerate(names.items(), 1)))
	count, found = search(box, "cable")
	assert count >= len(real)
	assert found == set(names), "not found: %s" % sorted(set(names) - found)


REGIONS = [("nl-rdi.xml", "nl"), ("se-teracom.xml", "se"), ("cz-ctu.xml", "cz")]


@pytest.mark.parametrize("file, country", REGIONS, ids=[r[1] for r in REGIONS])
def test_terrestrial(start_box, request, published, file, country):
	"""Every channel that the authority or the operator uses somewhere in the country is on air; enigma2 searches with the
	region for the whole country."""
	official = networks_of(request.config.getoption("--results"), "sources/terrestrial/" + file, "terrestrial")
	real = sorted({int(t["centre_frequency"]) // 1000 for each in official.values() for t in each})
	assert len(real) > 5
	region = next(r["name"] for r in json.loads(published.files["metadata/terrestrial-regions.json"])["regions"] if r["id"] == country + ":all")
	box = start_box(files={LISTS_CONF: b"TERRESTRIAL_COUNTRIES=%s\n" % country.encode()})
	assert box.cli("--update-terrestrial").code == 0
	set_tuner(box, "config.Nims.2.dvbt.terrestrial", region)
	PretendTuner(box.dut).on_air(*(on_air("dvb-t", n, "%d kHz" % f, f) for n, f in enumerate(real, 1)))
	count, found = search(box, "terrestrial", region)
	assert count >= len(real)
	assert found == {"%d kHz" % f for f in real}, region


@pytest.mark.parametrize("provider", ["CableBruteforce Symbolrate 6900", "CableBruteforce Lang", "CableBruteforce Kurz"])
def test_a_cable_tuner_on_a_search_list(start_box, published, provider):
	"""The user chose a search list for the tuner instead of a provider. It is in the full list of the project, so the update
	must keep it: a list without it is not installed, or enigma2 would silently take another one."""
	assert provider in {name for _e, name in published.networks("cables")}
	image = ('<?xml version="1.0" encoding="utf-8"?>\n<cables>\n\t<cable name="CableBruteforce All" satfeed="true" flags="9">\n'
		'\t\t<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="3"/>\n\t</cable>\n\t<cable name="%s" satfeed="true" flags="9">\n'
		'\t\t<transponder frequency="306000" symbol_rate="6900000" fec_inner="0" modulation="3"/>\n\t</cable>\n</cables>\n' % provider).encode()
	box = start_box(files={"/etc/tuxbox/cables.xml": image}, enigma={"config.Nims.1.dvbc.scan_provider": provider})
	in_use = "from Components.NimManager import nimmanager\nresult = nimmanager.getCableDescription(1)"
	assert box.dut.python(in_use) == provider
	done = box.cli("--update-cables")
	assert done.code == 0, done.stdout
	box.restart_enigma2()
	assert box.dut.python(in_use) == provider


def set_tuner(box, setting, value):
	with box.screens.stopped():
		text = box.dut.read("/etc/enigma2/settings").decode()
		box.dut.write("/etc/enigma2/settings", ("".join(r for r in text.splitlines(True) if not r.startswith(setting + "=")) + "%s=%s\n" % (setting, value)).encode())


def test_a_region_with_another_name(start_box, published):
	"""The tuner is set to a region by the name the old list had. After the update enigma2 still searches the right
	region, not the first one of the new list; and going back gives the old name again."""
	table = json.loads(published.files["metadata/terrestrial-region-map.json"])["countries"]
	names = {n for _e, n in published.networks("terrestrial")}
	row = next(r for r in table["NZ"] if r["kind"] == "1:1" and r["names"][0] in names and r["old"] not in names)
	old, new = row["old"], row["names"][0]
	image = ('<?xml version="1.0" encoding="utf-8"?>\n<locations>\n\t<terrestrial name="Another region" flags="5">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n\t<terrestrial name="%s" flags="5" countrycode="NZL">\n'
		'\t\t<transponder centre_frequency="506000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n</locations>\n' % old).encode()
	setting = "config.Nims.2.dvbt.terrestrial"
	in_use = "from Components.NimManager import nimmanager\nresult = nimmanager.getTerrestrialDescription(2)"
	box = start_box(files={"/etc/tuxbox/terrestrial.xml": image}, enigma={setting: old})
	assert box.dut.python(in_use) == old
	assert box.cli("--update-terrestrial").code == 0
	box.restart_enigma2()
	wait_until(lambda: box.dut.python(in_use) == new, 60, "the new name %r of %r" % (new, old))
	assert box.cli("--restore-terrestrial", "image").code == 0
	# as a user does it: enigma2 stops in the usual way, so it saves its settings
	box.dut.python("from Components.config import configfile\nconfigfile.save()")
	box.restart_enigma2()
	wait_until(lambda: box.dut.python(in_use) == old, 60, "the old name again")
