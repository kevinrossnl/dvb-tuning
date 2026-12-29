"""Iran: the channels per town of the list of volunteers of November and December 2026, entered by hand (curated/terrestrial/ir-channel-plan.json;
dvbgen/official/parsers/terrestrial_ir_ostaniha.py)."""
import json
from collections import Counter
from datetime import date

from dvbgen import networks as nw, region_map
from dvbgen.official import channelplan, guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_ir_ostaniha as ir

from test_bg_vivacom import ROOT, areas, region, run, text

# the regions of the open lists until now: every line DVB-T
OLD = (region("Tehran", "IRN", 482, 506, 530, 554, 602, 674), region("Kermanshah", "IRN", 490, 538, 586))


def systems(folder, name):
	return {t.centre_frequency // 1000000: t.system for n in nw.read_output(str(folder / "out.xml"), "terrestrial") if n.name == name for t in n.transponders}


def test_a_town_has_the_channels_of_all_its_transmitters():
	got = areas(ir)
	assert len(got) == 50 and sum(map(len, got.values())) == 294
	assert got["Tehran"] == [482, 506, 530, 554, 602, 674] and got["Kermanshah"] == [490, 538, 586, 634, 826]
	assert got["Khorramabad"] == [474, 498, 514, 546, 562, 594, 642, 706, 754, 834]  # two transmitters of five channels


def test_a_transmitter_that_is_off_is_not_in_it():
	"""Isfahan on channel 59 (778 MHz), and Damavand."""
	got = areas(ir)
	assert 778 not in got["Isfahan"] and "Damavand" not in got


def test_only_tehran_has_a_system():
	"""The list names DVB-T and DVB-T2 there only; elsewhere a receiver tries both. Every channel is 8 MHz wide."""
	lines = ir.parse(text(ir), Counter())
	assert {line.frequency // 1000: line.values["system"] for line in lines if line.name == "Tehran"} == {482: 0, 506: 0, 602: 0, 530: 1, 554: 1, 674: 1}
	assert not [line for line in lines if line.name != "Tehran" and "system" in line.values] and {line.values["bandwidth"] for line in lines} == {0}


def test_the_systems_of_the_open_list_do_not_come_back(tmp_path, monkeypatch):
	"""586 MHz in Kermanshah is probably DVB-T2: the DVB-T of the open list says nothing."""
	got, _ = run(tmp_path, monkeypatch, *OLD, modules=[ir])
	assert systems(tmp_path, "Kermanshah") == dict.fromkeys((490, 538, 586, 634, 826), -1)
	assert systems(tmp_path, "Tehran") == {482: 0, 506: 0, 602: 0, 530: 1, 554: 1, 674: 1}
	assert set(got) == {*areas(ir), "Iran: channels in use"} and got["Iran: channels in use"] == sorted({m for mhz in areas(ir).values() for m in mhz})


def test_a_box_with_tehran_or_kermanshah_keeps_its_region(tmp_path, monkeypatch):
	"""Their names get the words of the channel plan. The IDs stay, so the table of old and new names has the name of before."""
	run(tmp_path, monkeypatch, *OLD, modules=[ir])
	now = json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]
	before = [{"id": f"ir:{key}", "key": f"IR-{key}", "name": key.capitalize(), "countrycode": "IRN"} for key in ("tehran", "kermanshah")]
	assert {r["id"]: r["name"] for r in now if r["id"] in ("ir:tehran", "ir:kermanshah")} == {r["id"]: channelplan.shown(r["name"], "IR") for r in before}
	rows = region_map.own_rows({"countries": {}}, now, before)["countries"]["IR"]
	assert {(r["old"], r["kind"], *r["new"]) for r in rows} == {("Tehran", "1:1", "ir:tehran"), ("Kermanshah", "1:1", "ir:kermanshah")}


def test_the_feed_is_the_plan():
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / ir.FEED.feed))
	key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, ir.parse(text(ir), Counter())))
	checked = json.loads(text(ir))["checked"]
	assert date.fromisoformat(checked) and header["source_fetched"][:10] == checked and header["source"] == "ir-ostaniha"


def test_it_says_who_made_the_list_and_that_irib_did_not_confirm_it():
	assert ir.FEED in registry.MAINTAINERS and not ir.FEED.complete and ir.FEED.basis is None and ir.FEED.feed in guard.read_baseline(guard.BASELINE)
	assert all("volunteers" in t and "not confirmed by IRIB" in t for t in (ir.FEED.title, ir.FEED.attribution))
