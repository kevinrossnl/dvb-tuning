"""Countries that were added or changed last: does enigma2 find their channels with our list, and what happens to a tuner
whose region is not in the newest list any more. As in farm_air.py, with pretended tuners."""
import json

import pytest
from conftest import LISTS_CONF, QUESTION, WORK
from dvb_testfarm.modules import tables
from dvb_testfarm.modules.stream import PretendTuner, Transponder
from dvb_testfarm.wait import wait_until
from farm_air import RATE, networks_of, search, set_tuner

pytestmark = pytest.mark.dut("enigma2.python", "pretend-tuner", impact="reversible")

TUNER = "config.Nims.2.dvbt.terrestrial"
IN_USE = "from Components.NimManager import nimmanager\nresult = nimmanager.getTerrestrialDescription(2)"
# What enigma2 has loaded: {region: [frequencies in kHz]}.
LOADED = """
from Components.NimManager import nimmanager
result = {each[0]: sorted(t[1] // 1000 for t in nimmanager.getTranspondersTerrestrial(each[0])) for each in nimmanager.terrestrialsList}
"""


def on_air(channels):
	"""{kHz: DVB-T generation, 1 or 2} -> transponders that only lock when enigma2 asks for that generation."""
	return [Transponder("dvb-t", frequency=f, rate=RATE, strict={"generation": generation},
		data=tables.stream(tables.basic(tsid=n, onid=0x20FA, services=[tables.Service(1000 + n, name(f))]), seconds=2, rate=RATE))
		for n, (f, generation) in enumerate(sorted(channels.items()), 1)]


def name(khz):
	return "%d kHz" % khz


def official(request, file):
	"""{region: {kHz: the systems the source gives}} of the authority or the operator."""
	found = networks_of(request.config.getoption("--results"), "sources/terrestrial/" + file, "terrestrial")
	return {region: {int(t["centre_frequency"]) // 1000: t.get("system") for t in lines} for region, lines in found.items()}


def region_name(published, ident):
	return next(r["name"] for r in json.loads(published.files["metadata/terrestrial-regions.json"])["regions"] if r["id"] == ident)


def updated(start_box, country, **more):
	box = start_box(files={LISTS_CONF: b"TERRESTRIAL_COUNTRIES=%s\n" % country.encode()}, **more)
	done = box.cli("--update-terrestrial")
	assert done.code == 0, done.stdout
	return box


# --- what is on air is found ---------------------------------------------------------------------------------------

def test_greece(start_box, request, published):
	"""DVB-T and DVB-T2 next to each other: the frequency map does not say which, so the list leaves it open and enigma2 has
	to try both. Every second channel is on air as DVB-T, the others as DVB-T2."""
	real = official(request, "gr-fek.xml")
	assert len(real) == 31
	assert {system for lines in real.values() for system in lines.values()} == {None}
	channels = sorted({f for lines in real.values() for f in lines})
	box = updated(start_box, "gr")
	set_tuner(box, TUNER, region_name(published, "gr:in-use"))
	loaded = box.dut.python(LOADED)
	more = {region: set(loaded.get(region, ())) - set(lines) for region, lines in real.items() if loaded.get(region) != sorted(lines)}
	assert set(more) <= {"Athens", "Thessaloniki"} and all(more.values()), more  # had a region before: lines of then may stay a while
	PretendTuner(box.dut).on_air(*on_air({f: 1 + n % 2 for n, f in enumerate(channels)}))
	for region in (region_name(published, "gr:in-use"), "Athens", "Thessaloniki", "Kastellorizo"):
		_count, found = search(box, "terrestrial", region)
		assert found == {name(f) for f in loaded[region] if f in channels} >= {name(f) for f in (real.get(region) or channels)}, region


def test_bulgaria(start_box, request, published):
	"""DVB-T only: the whole country, and every zone on its own."""
	real = official(request, "bg-vivacom.xml")
	assert {system for lines in real.values() for system in lines.values()} == {"0"}
	channels = {f for lines in real.values() for f in lines}
	box = updated(start_box, "bg")
	set_tuner(box, TUNER, region_name(published, "bg:in-use"))
	loaded = box.dut.python(LOADED)
	assert {region: set(lines) - set(loaded.get(region, ())) for region, lines in real.items()} == {region: set() for region in real}
	PretendTuner(box.dut).on_air(*on_air(dict.fromkeys(channels, 1)))
	_count, found = search(box, "terrestrial", region_name(published, "bg:in-use"))
	assert found == {name(f) for f in channels}
	for region, lines in list(real.items())[:3]:
		assert search(box, "terrestrial", region)[1] == {name(f) for f in loaded[region] if f in channels} >= {name(f) for f in lines}, region


def test_cyprus(start_box, request, published):
	"""Not every channel in use is known: the scan list of the whole country finds what is on air on any channel, as DVB-T
	or DVB-T2. The two lists with known channels are DVB-T2."""
	real = official(request, "cy-dvbt2.xml")
	scan = region_name(published, "cy:possible")
	commercial, famagusta = region_name(published, "cy:dvbt2:commercialchannels"), region_name(published, "cy:dvbt2:famagusta")
	assert {commercial, famagusta} <= set(real) and set(real[scan]) == set(range(474000, 694000, 8000))
	known = {f: 2 for region in (commercial, famagusta) for f in real[region]}
	others = {f: 1 for f in (474000, 514000, 658000) if f not in known}  # not in any list of known channels
	box = updated(start_box, "cy")
	set_tuner(box, TUNER, scan)
	PretendTuner(box.dut).on_air(*on_air({**known, **others}))
	assert search(box, "terrestrial", scan)[1] == {name(f) for f in {**known, **others}}
	for region in (commercial, famagusta):
		assert search(box, "terrestrial", region)[1] == {name(f) for f in real[region]}, region


def test_the_generation_counts(start_box, published):
	"""The control of the tests above: a list that says DVB-T does not find a channel that is DVB-T2."""
	box = updated(start_box, "bg")
	region = "Varna"
	set_tuner(box, TUNER, region)
	channel = box.dut.python(LOADED)[region][0]
	air = PretendTuner(box.dut)
	air.on_air(*on_air({channel: 2}))
	assert search(box, "terrestrial", region)[1] == set()
	air.on_air(*on_air({channel: 1}))
	assert search(box, "terrestrial", region)[1] == {name(channel)}


# --- a region that is gone -----------------------------------------------------------------------------------------

GONE = {
	"be": ("be:possible", "be:in-use", {642000: 2}),
	"lu": ("lu:possible", "lu:in-use", {522000: 1}),
}


@pytest.mark.parametrize("country", GONE)
def test_a_scan_list_that_is_gone(start_box, published, country):
	"""The tuner is set to the scan list, and the next results only have the channels in use. enigma2 then searches those, and
	not the first region of the list; the user is told once."""
	old, new, channels = GONE[country]
	old_name, new_name = region_name(published, old), region_name(published, new)
	box = updated(start_box, country)
	set_tuner(box, TUNER, old_name)
	assert box.dut.python(IN_USE) == old_name
	box.github.offer(published.copy().without_regions([old]))
	done = box.cli("--update-terrestrial", "--force")  # without it: the test below
	assert done.code == 0, done.stdout
	box.restart_enigma2()
	wait_until(lambda: box.dut.python(IN_USE) == new_name, 60, "the new region")
	entry = box.state()["regions"]["terrestrial"]["2"]
	assert (entry["current"], entry["other"], entry["how"]) == (new_name, old_name, "country")
	note = box.screens.wait_for(QUESTION)
	assert old_name in note.read().texts["text"] and new_name in note.read().texts["text"]
	note.picture("a region that is gone")
	note.press("ok")
	PretendTuner(box.dut).on_air(*on_air(channels))
	assert search(box, "terrestrial", new_name)[1] == {name(f) for f in channels}


@pytest.mark.parametrize("country", GONE)
def test_one_region_less_is_an_ordinary_update(start_box, published, country):
	"""The lists of a country are small: a region that the project takes out is no reason to ask for --force."""
	box = updated(start_box, country)
	box.github.offer(published.copy().without_regions([GONE[country][0]]))
	done = box.cli("--update-terrestrial")
	assert done.code == 0, done.stdout


def test_a_country_without_any_region_left(start_box, published):
	"""Switzerland has no terrestrial television any more. Once its last regions are gone the list of all countries comes, and
	there is nothing to change to: the choice stays in the settings and the user is told. If the region comes back, so does the
	tuner."""
	ids = [r["id"] for r in json.loads(published.files["metadata/terrestrial-regions.json"])["regions"] if r["id"].startswith("ch:")]
	assert ids and "ch:in-use" not in ids
	region = region_name(published, "ch:geneva")
	box = updated(start_box, "ch")
	set_tuner(box, TUNER, region)
	assert box.dut.python(IN_USE) == region
	box.github.offer(published.copy().without_regions(ids))
	done = box.cli("--update-terrestrial")
	assert done.code == 0 and "not in the lists of the project: ch" in done.stdout, done.stdout
	box.restart_enigma2()
	wait_until(lambda: "regions" in box.state(), 60, "the look at the regions")
	assert "%s=%s" % (TUNER, region) in box.dut.read("/etc/enigma2/settings").decode().splitlines()
	assert box.state()["regions"]["terrestrial"]["2"].get("missing") is True
	note = box.screens.wait_for(QUESTION)
	assert region in note.read().texts["text"]
	note.picture("a region that is missing")
	note.press("ok")
	box.github.offer(published)
	done = box.cli("--update-terrestrial")
	assert done.code == 0, done.stdout
	box.restart_enigma2()
	wait_until(lambda: box.dut.python(IN_USE) == region, 60, "the region again")


@pytest.mark.parametrize("region", ["Athens", "Thessaloniki"])
def test_a_city_that_keeps_its_name(start_box, published, region):
	"""These two had a region before the frequency map came: the same name, other channels. Nothing to convert or to tell."""
	image = ('<?xml version="1.0" encoding="utf-8"?>\n<locations>\n\t<terrestrial name="Another region" flags="5">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n\t<terrestrial name="%s" flags="5" countrycode="GRC">\n'
		'\t\t<transponder centre_frequency="818000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n</locations>\n' % region).encode()
	box = start_box(files={"/etc/tuxbox/terrestrial.xml": image, LISTS_CONF: b"TERRESTRIAL_COUNTRIES=gr\n"}, enigma={TUNER: region})
	assert box.dut.python(LOADED)[region] == [818000]
	assert box.cli("--update-terrestrial").code == 0
	box.restart_enigma2()
	wait_until(lambda: "regions" in box.state(), 60, "the look at the regions")
	assert box.dut.python(IN_USE) == region
	assert 818000 not in box.dut.python(LOADED)[region] and len(box.dut.python(LOADED)[region]) > 5
	assert "region_notice" not in box.state() and box.read(WORK + "terrestrial.xml.previous") is None


def test_the_old_name_of_greece(start_box, published):
	"""The lists of the images had one region for Greece, with an old channel plan: that becomes the list of the country."""
	old = "Greece (Europe DVB-T/T2)"
	image = ('<?xml version="1.0" encoding="utf-8"?>\n<locations>\n\t<terrestrial name="Another region" flags="5">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n\t<terrestrial name="%s" flags="5" countrycode="GRC">\n'
		'\t\t<transponder centre_frequency="818000000" bandwidth="0" system="0"/>\n\t</terrestrial>\n</locations>\n' % old).encode()
	box = start_box(files={"/etc/tuxbox/terrestrial.xml": image}, enigma={TUNER: old})
	assert box.cli("--update-terrestrial").code == 0  # the country comes from the region in the tuner
	assert b'countrycode="GRC"' in box.installed("terrestrial")
	box.restart_enigma2()
	new = region_name(published, "gr:in-use")
	wait_until(lambda: box.dut.python(IN_USE) == new, 60, "the list of the country")
