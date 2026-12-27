"""The lists to search every channel (dvbgen/sources/scan_lists.py), made by calculation from curated/<kind>/scan-lists.json."""
import json
from pathlib import Path

import pytest

from dvbgen import bandlimits, networks, region_map
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, Observation, TerrestrialTransponder
from dvbgen.official import channelplan
from dvbgen.sources import scan_lists

ROOT = Path(__file__).resolve().parents[2]
FILES = {CABLE: ROOT / "curated" / "cables" / "scan-lists.json", TERRESTRIAL: ROOT / "curated" / "terrestrial" / "scan-lists.json"}
LIMITS = bandlimits.read(str(ROOT / "curated" / "terrestrial" / "band-limits.json"))
READ = {CABLE: scan_lists.cable_observations, TERRESTRIAL: scan_lists.terrestrial_observations}


def lists(*entries):
	return {"about": "x", "format": 1, "lists": [{"note": "x", **e} for e in entries]}


DUTCH = {"country": "NL", "frequencies": [[306000, 322000, 8000]], "symbol_rates": [6875, 6900], "modulations": ["QAM64", "QAM256"]}


def test_every_combination_is_a_line():
	(country, name, lines), = scan_lists.check(lists(DUTCH), CABLE)
	assert (country, name) == ("NL", "Netherlands: all possible channels") and len(lines) == 3 * 2 * 2
	assert {(t.frequency, t.symbol_rate, t.modulation) for t in lines} >= {(306000, 6875000, 3), (322000, 6900000, 5)}
	(country, name, lines), = scan_lists.check(lists({"country": "IL", "frequencies": [[474000, 690000, 8000]]}), TERRESTRIAL)
	assert (lines[0].centre_frequency, lines[-1].centre_frequency, len(lines)) == (474000000, 690000000, 28)


@pytest.mark.parametrize("entry, delivery, message", [
	({"country": "QQ"}, CABLE, "alpha-2"), ({}, CABLE, "a country or a name"), ({**DUTCH, "name": "x"}, CABLE, "a country or a name"),
	({**DUTCH, "frequencies": [[306000, 323000, 8000]]}, CABLE, "end on a step"), ({**DUTCH, "frequencies": [[306000, 306000]]}, CABLE, "a run is"),
	({**DUTCH, "frequencies": [[306000, 322000, 8000], [322000, 322000, 8000]]}, CABLE, "once"), ({**DUTCH, "modulations": ["8PSK"]}, CABLE, "modulations"),
	({**DUTCH, "channels": [[21, 22]]}, CABLE, "unknown fields"), ({**DUTCH, "frequencies": [[100000, 800000, 1000]]}, CABLE, "more than"),
	({"name": "x", "channels": [[21, 99]]}, TERRESTRIAL, "that is none"), ({"country": "IL"}, TERRESTRIAL, "channels or frequencies"),
	({"country": "CH", "channels": [[21, 48]]}, TERRESTRIAL, "has a channel plan")])
def test_a_mistake_in_the_file_is_named(entry, delivery, message):
	with pytest.raises(ValueError, match=message):
		scan_lists.check(lists(entry), delivery)


@pytest.mark.parametrize("delivery", [CABLE, TERRESTRIAL])
def test_the_files_of_the_repository_give_every_line_and_confirm_nothing(delivery):
	planned = {name: lines for _, name, lines in scan_lists.check(json.loads(FILES[delivery].read_text(encoding="utf-8")), delivery)}
	if delivery == TERRESTRIAL:
		planned.update((name, lines) for _, name, lines in scan_lists.planned(LIMITS))
	else:
		data = json.loads(FILES[delivery].read_text(encoding="utf-8"))
		planned.update((name, planned[networks.scan_list_name(cc)]) for name, cc in scan_lists.providers_of(data).values())
	found = READ[delivery](str(FILES[delivery]), "scan-lists")
	assert all(o.scan_list for o in found if o.satellite.endswith(networks.SCAN_LIST_SUFFIX))
	made = {n.name: n for n in networks.combine(found, delivery).networks}
	assert {name: len(lines) for name, lines in planned.items()} == {name: len(n.transponders) for name, n in made.items()}  # no line lost in the vote


def test_the_countries_with_only_dvb_t2_say_so():
	"""Israel: only DVB-T2 since January 2025 (docs/sources/cables-terrestrial-overseas.md). Thailand has a channel plan."""
	found = scan_lists.check(json.loads(FILES[TERRESTRIAL].read_text(encoding="utf-8")), TERRESTRIAL)
	systems = {country: {t.system for t in lines} for country, _, lines in found if country}
	assert {cc for cc, s in systems.items() if s == {1}} == {"IL"} and all(s == {-1} for cc, s in systems.items() if cc != "IL")


def test_the_short_list_of_the_boxes_is_one_of_them():
	from dvbgen import parts
	names = {name for _, name, _ in scan_lists.check(json.loads(FILES[CABLE].read_text(encoding="utf-8")), CABLE)}
	assert set(parts.SHORT_NAMES["cables"]) <= names


def cable(key, name, alpha3="NLD"):
	return Network(key, name, alpha3, 9, [CableTransponder(306000, 6900000)])


def test_a_provider_that_is_gone_goes_to_the_scan_list_of_its_country():
	scan, old = cable("NL-allchannelsscanlist", "Netherlands: all possible channels"), cable("NL-oldnet", "Oldnet")
	rows = region_map.build_cables([old], [scan], {scan.key: "nl:possible"})["countries"]["NL"]
	assert [(r["old"], r["kind"], r["new"], r["names"]) for r in rows] == [("Oldnet", "dropped", ["nl:possible"], [scan.name])]
	rows = region_map.build_cables([old], [], {})["countries"]["NL"]  # a country without one: nothing changes in the box
	assert rows[0]["new"] == ["nl:in-use"]


def test_the_names_of_a_list_we_no_longer_read_stay_and_fall_back_on_the_scan_list():
	previous = {"NL": [{"old": "Oldnet", "key": "NL-oldnet", "kind": "1:1", "new": ["nl:cable:oldnet"], "likely": "nl:cable:oldnet",
		"names": ["Oldnet"], "sources": ["oe-alliance"]}]}
	data = region_map.rows_of_absent_lists({"countries": {}}, previous, {"oe-alliance"}, {"nl:possible": "Netherlands: all possible channels"})
	row, = data["countries"]["NL"]
	assert (row["kind"], row["new"], row["likely"], row["names"]) == ("dropped", ["nl:possible"], "nl:possible", ["Netherlands: all possible channels"])


def test_the_plugin_moves_a_tuner_to_the_scan_list():
	import importlib.util
	path = ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate" / "regionchoice.py"
	spec = importlib.util.spec_from_file_location("regionchoice_scan", path)
	plugin = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(plugin)
	scan = "Netherlands: all possible channels"
	table = plugin.build({"format": 1, "countries": {"NL": [{"old": "Oldnet", "kind": "dropped", "new": ["nl:possible"], "likely": "nl:possible",
		"names": [scan]}]}}, {"format": 1, "regions": [{"id": "nl:possible", "name": scan}, {"id": "nl:cable:ziggo", "name": "Ziggo"}]})
	assert plugin.decide("Oldnet", ["Ziggo", scan], None, table)[0] == scan
	assert plugin.decide("Ziggo", ["Ziggo", scan], None, table)[0] is None  # a name the list has is never changed


def test_a_country_with_a_channel_plan_gets_every_channel_of_it():
	made = {cc: [t.centre_frequency // 1000 for t in lines] for cc, _, lines in scan_lists.planned(LIMITS)}
	assert set(made) == set(channelplan.PLANS)
	assert made["NL"] == [142500 + 7000 * n for n in range(5, 13)] + [306000 + 8000 * n for n in range(21, 49)]  # up to 694 MHz
	assert made["GE"] == [306000 + 8000 * n for n in range(21, 70)]  # no limit: the whole UHF band
	assert 205500 in made["AU"] and {t.bandwidth for cc, _, lines in scan_lists.planned(LIMITS) if cc == "AU" for t in lines} == {1}
	assert all(t.system == -1 for _, _, lines in scan_lists.planned(LIMITS) for t in lines)  # DVB-T or DVB-T2


def test_the_plan_replaces_the_scan_list_of_another_source():
	def seen(source, network):
		return Observation(source=source, position=0, satellite="x", transponder=TerrestrialTransponder(474000000), delivery=TERRESTRIAL, network=network)
	found = [seen("dtv-scan-tables", "NL-allchannelsscanlist"), seen("scan-lists", "NL-allchannelsscanlist"), seen("dtv-scan-tables", "NL-lopik"),
		seen("dtv-scan-tables", "IL-allchannelsscanlist")]  # Israel has no plan here
	assert scan_lists.without_others(found) == found[1:]


def test_a_provider_with_only_a_start_frequency_gets_every_channel_of_its_country():
	found = scan_lists.cable_observations(str(FILES[CABLE]), "scan-lists")
	per = {}
	for o in found:
		per.setdefault(o.network, []).append(o)
	for key, name, country in (("NL-ziggo", "Ziggo", "NL"), ("NL-delta", "DELTA", "NL"), ("BE-voo", "VOO-Belgium", "BE")):
		assert [o.transponder for o in per[key]] == [o.transponder for o in per[f"{country}-allchannelsscanlist"]]
		assert {(o.satellite, o.scan_list) for o in per[key]} == {(name, True)}  # it confirms no channel
	data = json.loads(FILES[CABLE].read_text(encoding="utf-8"))
	next(e for e in data["lists"] if e.get("country") == "NL")["also_for"] = {"BE-voo": "VOO"}
	with pytest.raises(ValueError, match="also_for"):
		scan_lists.check(data, CABLE)


def test_a_channel_a_source_gives_for_the_provider_gets_no_calculated_line():
	def line(source, network, khz, scan=False):
		return Observation(source=source, position=0, satellite="x", transponder=CableTransponder(khz, 6900000, modulation=5), delivery=CABLE,
			network=network, scan_list=scan)
	made = [line("scan-lists", "NL-ziggo", khz, True) for khz in (154000, 162000, 170000, 474000, 482000)]
	country = line("scan-lists", "NL-allchannelsscanlist", 474000, True)
	known = [line("dtv-scan-tables", "NL-ziggo", 474000), line("dtv-scan-tables", "NL-delta", 482000)]
	official = type("Line", (), {"network": "NL-ziggo", "frequency": 164000})
	got = scan_lists.around([*made, country, *known], [("nl-ziggo.json", {}, [official])])
	assert got == [made[0], made[2], made[4], country, *known]
