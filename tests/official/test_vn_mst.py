"""Vietnam: the channel plan of digital television per zone (curated/terrestrial/vn-channel-plan.json,
dvbgen/official/parsers/_nationalplan.py), its feed and the lists it gives."""
import json
from collections import Counter
from datetime import date

from dvbgen.official import channelplan, guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_vn_mst as mst

from test_bg_vivacom import ROOT, areas, region, run, text
from test_bg_vivacom import test_what_is_not_the_plan_is_refused as what_is_not_the_plan_is_refused

SCAN = "Vietnam: all possible channels"
NATIONAL = list(range(21, 33))
# Article 3.2 of the circular: the channels of each zone, next to those of the whole country
ZONES = {"Tay Bac (Lao Cai)": [33, 34], "Bac Bo (Hanoi)": [35, 36, 37], "Bac Trung Bo (Hue)": [33, 34], "Nam Trung Bo and Tay Nguyen (Da Nang)": [36, 37],
	"Nam Bo (Ho Chi Minh City)": [33, 34, 35]}
MHZ = {name: [306 + 8 * c for c in NATIONAL + own] for name, own in ZONES.items()}
UHF = list(range(474, 691, 8))


def feed():
	return network_feed.read(str(ROOT / "inputs" / "feeds" / mst.FEED.feed))


def test_the_zones_have_the_national_channels_and_their_own_without_a_system():
	"""The channels of before may stay in use until the end of 2028, so the list of the whole country has every channel."""
	assert areas(mst) == {**MHZ, SCAN: UHF}
	lines = mst.parse(text(mst), Counter())
	assert len(lines) == 72 + 28 and all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0} for line in lines)


def test_every_zone_names_its_provinces():
	places = {a["name"]: a["places"] for a in json.loads(text(mst))["areas"]}
	assert {name: len(p) for name, p in places.items()} == dict(zip(ZONES, (9, 8, 5, 6, 8)))
	assert "Hà Nội" in places["Bac Bo (Hanoi)"] and not any(c.isdigit() for p in places.values() for name in p for c in name)


def test_the_regions_of_the_open_lists_stay(tmp_path, monkeypatch):
	"""They have channels that are not in the plan of their zone, and that may still be in use: Hanoi 34 (578 MHz), Thaibinh 40 and 41."""
	got, _ = run(tmp_path, monkeypatch, region("Hanoi", "VNM", 514, 578), region("HAIPHONG", "VNM", 506, 522), region("Thaibinh", "VNM", 626, 634),
		region("BuonMaThuot DVBT2 SCTV", "VNM", 530, 642), modules=[mst])
	zones = {name: sorted(line.frequency // 1000 for line in feed()[1] if line.name == name) for name in ZONES}
	assert next(iter(got)) == SCAN and got == {SCAN: UHF, **zones, "Hanoi": [514, 578], "HAIPHONG": [506, 522], "Thaibinh": [626, 634],
		"BuonMaThuot DVBT2 SCTV": [530, 642]}
	ids = {channelplan.plain(r["name"]): r["id"] for r in json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]}
	assert ids[SCAN] == "vn:possible" and ids["Hanoi"] == "vn:hanoi" and ids["Bac Bo (Hanoi)"] == "vn:mst:bacbohanoi" and "vn:in-use" not in ids.values()


def test_the_feed_has_the_zones_and_the_form_of_the_plan():
	"""The feed is read from the document itself, so its channels may be newer than those of the file; the zones stay."""
	header, lines = feed()
	assert {(line.network, line.name) for line in lines} == {(line.network, line.name) for line in mst.parse(text(mst), Counter())}
	assert len({(line.network, line.frequency) for line in lines}) == len(lines) and not channelplan.problems(lines, "VN")
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0} for line in lines)
	assert header["source"] == mst.FEED.name and date.fromisoformat(header["source_fetched"][:10]) >= date.fromisoformat(json.loads(text(mst))["checked"])


def test_the_file_and_the_source():
	what_is_not_the_plan_is_refused(mst)
	source = mst.FEED
	assert source in registry.MAINTAINERS and not source.complete and source.basis == "plan" and source.feed in guard.read_baseline(guard.BASELINE)
