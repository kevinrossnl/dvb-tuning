"""Algeria: the channels per wilaya in the two lists of the Ministry of Communication, entered by hand (curated/terrestrial/dz-channel-plan.json)."""
import json
import re
from collections import Counter

from dvbgen.official import guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_dz_mincom as dz

from test_bg_vivacom import ROOT, run, text


def test_the_channels_per_wilaya_with_the_system_open():
	lines = dz.parse(text(dz), Counter())
	got = {n: [x.values["centre_frequency"] // 1000000 for x in lines if x.name == n] for n in ("Alger", "Oran", "Jijel")}
	assert got == {"Alger": [498, 562, 690, 754, 786], "Oran": [490], "Jijel": [522]}
	assert all(x.values["bandwidth"] == 0 and x.values.get("system") is None for x in lines)
	assert len({x.network for x in lines}) == 41
	_, fed = network_feed.read(str(ROOT / "inputs" / "feeds" / dz.FEED.feed))
	assert [(x.network, x.values) for x in fed] == [(x.network, x.values) for x in lines]


def test_the_channels_are_those_of_the_stations_of_the_wilaya():
	areas = json.loads(text(dz))["areas"]
	stations = {a["name"]: [int(c) for c in re.findall(r" (\d\d)(?:,|$)", a["official"])] for a in areas}
	assert {a["name"]: a["channels"] for a in areas} == {n: sorted(set(cs)) for n, cs in stations.items()}
	assert sum(map(len, stations.values())) == 76  # 27 of medium and high power and 49 relay stations


def test_the_country_has_a_list_per_wilaya_and_one_of_the_channels_in_use(tmp_path, monkeypatch):
	out = run(tmp_path, monkeypatch, modules=[dz])[0]
	assert out["Oran"] == [490] and len(out["Algeria: channels in use"]) > 25


def test_it_is_never_fetched_and_not_complete():
	assert dz.FEED in registry.MAINTAINERS and not dz.FEED.complete and dz.FEED.feed in guard.read_baseline(guard.BASELINE)
