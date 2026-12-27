"""Serbia: the allotment plan of December 2024, entered by hand (curated/terrestrial/rs-channel-plan.json,
dvbgen/official/parsers/_nationalplan.py)."""
import json
from collections import Counter
from datetime import date

from dvbgen.official import channelplan, guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_rs_ratel

from test_bg_vivacom import ROOT, areas, region, run, text
from test_bg_vivacom import test_what_is_not_the_plan_is_refused as what_is_not_the_plan_is_refused

# Table 2 of the plan (Official Gazette 103/2024, pages 439 and 440): area -> the channels of MUX1 to MUX6
SERBIA = {"Avala (Belgrade)": "22 28 33 37 45 42", "Besna Kobila": "35 39 29 33 43 38", "Cer-Maljen": "39 32 34 37 47 42",
	"Čot-Venac (Novi Sad)": "24 30 34 40 41 48", "Deli Jovan": "43 23 29 39 41 24", "Jastrebac": "25 27 45 33 42 38",
	"Kikinda": "24 30 46 40 29 32", "Kopaonik": "34 32 22 41 24 28", "Rudnik-Crni Vrh": "43 26 29 46 47 35", "Sombor": "24 43 34 40 39 48",
	"Subotica": "24 43 46 40 29 48", "Tornik-Ovčar": "39 36 30 41 24 23", "Tupižnica-Crni Vrh": "25 22 31 37 28 44", "Vršac": "25 31 33 37 45 42"}
SERBIA = {name: [int(c) for c in channels.split()] for name, channels in SERBIA.items()}
MHZ = {name: sorted(306 + 8 * c for c in channels) for name, channels in SERBIA.items()}
COUNTRY_LIST = "Serbia: channels in use"


def test_the_areas_of_the_plan_with_dvb_t2():
	assert areas(terrestrial_rs_ratel) == MHZ and len(MHZ) == 14
	lines = terrestrial_rs_ratel.parse(text(terrestrial_rs_ratel), Counter())
	assert len(lines) == 84 and all(l.values == {"centre_frequency": l.frequency * 1000, "bandwidth": 0, "system": 1} for l in lines)


def test_every_channel_has_its_multiplex():
	for area in json.loads(text(terrestrial_rs_ratel))["areas"]:
		assert [area["multiplexes"][str(n)] for n in range(1, 7)] == SERBIA[area["name"]] and sorted(SERBIA[area["name"]]) == area["channels"]
		assert area["official"]


def feed():
	"""(header, lines) of the feed in the repository."""
	return network_feed.read(str(ROOT / "inputs" / "feeds" / terrestrial_rs_ratel.FEED.feed))


def test_the_regions(tmp_path, monkeypatch):
	"""A region per area with the channels of the feed, and the country list; a region of an open list goes to the country list."""
	got, _ = run(tmp_path, monkeypatch, region("Beograd", "SRB", 482), modules=[terrestrial_rs_ratel])
	mhz = {name: sorted(line.frequency // 1000 for line in feed()[1] if line.name == name) for name in MHZ}
	assert next(iter(got)) == COUNTRY_LIST
	assert got == {**mhz, COUNTRY_LIST: sorted({m for channels in mhz.values() for m in channels} | {482})}


def test_the_feed_has_the_areas_and_the_form_of_the_plan():
	"""The maintainers can deliver the feed again when the source has a newer plan, before the file kept by hand follows. So its channels may
	be others than those of the file; the areas, the system and the channels of the UHF band stay what they are."""
	header, lines = feed()
	plan = terrestrial_rs_ratel.parse(text(terrestrial_rs_ratel), Counter())
	assert {(line.network, line.name, line.area) for line in lines} == {(line.network, line.name, line.area) for line in plan}
	assert len({(line.network, line.frequency) for line in lines}) == len(lines) and not channelplan.problems(lines, "RS")
	for line in lines:
		assert line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0, "system": 1} and 474000 <= line.frequency <= 690000
	assert header["source"] == terrestrial_rs_ratel.FEED.name
	assert date.fromisoformat(header["source_fetched"][:10]) >= date.fromisoformat(json.loads(text(terrestrial_rs_ratel))["checked"])


def test_the_file_and_the_feed():
	what_is_not_the_plan_is_refused(terrestrial_rs_ratel)
	source = terrestrial_rs_ratel.FEED
	assert source in registry.MAINTAINERS and not source.complete and source.feed in guard.read_baseline(guard.BASELINE)
