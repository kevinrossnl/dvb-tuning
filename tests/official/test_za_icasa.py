"""South Africa: the channels of multiplexes 1 and 2 per province, entered by hand (curated/terrestrial/za-channel-plan.json,
dvbgen/official/parsers/_nationalplan.py)."""
import json
from collections import Counter

from dvbgen.official import channelplan, guard, registry
from dvbgen.official.parsers import terrestrial_za_icasa

from test_bg_vivacom import areas, region, run, text
from test_bg_vivacom import test_the_feed_is_the_plan as the_feed_is_the_plan
from test_bg_vivacom import test_what_is_not_the_plan_is_refused as what_is_not_the_plan_is_refused

SCAN = "South Africa: all possible channels"
# Annexures A and B of Government Gazette 43341: the channel of the first phase and the final one of every transmitter of the province
PROVINCES = {"Eastern Cape": "23 24 35 41 44 46", "Free State": "21 25 30 47", "Gauteng": "36 44", "KwaZulu-Natal": "30 34 40 43 44 46 47",
	"Limpopo": "21 26 30 31 33 35", "Mpumalanga": "27 31 35 38 42", "North West": "34 46", "Northern Cape": "21 24 25 27 31 34 35 40",
	"Western Cape": "24 29 33 38 41 45"}
PROVINCES = {name: [306 + 8 * int(c) for c in channels.split()] for name, channels in PROVINCES.items()}
UHF = list(range(474, 691, 8))


def test_the_provinces_with_dvb_t2_and_a_scan_list_without_a_system():
	"""The other multiplexes are not in the plan with their channels, so the list of the whole country has every channel."""
	assert areas(terrestrial_za_icasa) == {**PROVINCES, SCAN: UHF}
	for line in terrestrial_za_icasa.parse(text(terrestrial_za_icasa), Counter()):
		values = {"centre_frequency": line.frequency * 1000, "bandwidth": 0}
		assert line.values == (values if line.name == SCAN else {**values, "system": 1})


def test_the_final_channels_are_among_those_of_the_province():
	plan = json.loads(text(terrestrial_za_icasa))
	for area in plan["areas"]:
		final = {c for channels in area["final"].values() for c in channels}
		first = {c for channel in area["first_phase"] for c in [channel["channel"]]}
		assert final | first == set(area["channels"]), area["name"]
		assert all(entry["sites"] and entry["multiplex"] in (1, 2) for entry in area["first_phase"])


def test_the_regions_and_those_of_the_open_lists(tmp_path, monkeypatch):
	"""Brixton and Cape Town of the open lists stay: the plan does not know every channel in use."""
	got, _ = run(tmp_path, monkeypatch, region("Brixton", "ZAF", 602), region("CapeTown", "ZAF", 618), modules=[terrestrial_za_icasa])
	assert next(iter(got)) == SCAN and got == {**PROVINCES, SCAN: UHF, "Brixton": [602], "CapeTown": [618]}
	ids = {channelplan.plain(r["name"]): r["id"] for r in json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]}
	assert ids[SCAN] == "za:possible" and ids["Brixton"] == "za:brixton" and "za:in-use" not in ids.values()


def test_the_file_and_the_feed():
	the_feed_is_the_plan(terrestrial_za_icasa)
	what_is_not_the_plan_is_refused(terrestrial_za_icasa)
	feed = terrestrial_za_icasa.FEED
	assert feed in registry.MAINTAINERS and not feed.complete and feed.feed in guard.read_baseline(guard.BASELINE)
