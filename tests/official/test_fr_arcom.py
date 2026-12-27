"""France: the frequency plans of 2024 kept by hand (curated/terrestrial/fr-channel-plan.json) and their feed
(dvbgen/official/parsers/terrestrial_fr_arcom.py)."""
import copy
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen import networks, regions
from dvbgen.model import TERRESTRIAL
from dvbgen.official import network_feed, registry
from dvbgen.official.parsers import terrestrial_fr_arcom as fr_arcom
from dvbgen.sources import e2networks

from test_regions import obs, result_of

ROOT = Path(__file__).resolve().parents[2]
TEXT = (ROOT / fr_arcom.FILE).read_text(encoding="utf-8")
PLAN = json.loads(TEXT)
SITES = {s["code"]: s for s in PLAN["sites"]}
SETTINGS = regions.read(str(ROOT / "curated" / "terrestrial" / "regions.json"))
PARIS = {24: 1, 25: 0, 28: 0, 30: 0, 32: 0, 35: 0, 42: 0}  # channel -> system (1: DVB-T2)


def lines(doc=PLAN):
	return fr_arcom.parse(json.dumps(doc), Counter())


def channels(name, doc=PLAN):
	return {(l.frequency // 1000 - 306) // 8: l.values.get("system") for l in lines(doc) if l.name == name}


def output():
	"""The regions of France of a run: the feed, Paris and the scan list of the open lists."""
	feed = lines()
	scan = networks.network_key("FR", networks.scan_list_name("FR"))
	found = [obs("fr-arcom", l.network, l.frequency / 1000, i) for i, l in enumerate(feed)]
	found += [obs("dtv-scan-tables", "FR-paris", 306.166 + 8 * c, i) for i, c in enumerate(PARIS)]
	found += [obs("oe-alliance", scan, 306.166 + 8 * c, i) for i, c in enumerate(range(21, 49))]
	return regions.regroup(result_of(found), feed, SETTINGS), scan


def test_the_eiffel_tower_has_the_seven_channels_the_region_paris_already_had():
	assert SITES["75003"]["channels"] == {"R1": 35, "R2": 25, "R4": 30, "R6": 32, "R7": 42, "R9": 24, "local": 28}
	assert channels("Paris") == PARIS
	paris = [l for l in lines() if l.name == "Paris"]
	# the key and the frequencies (offset of +166 kHz) of dtv-scan-tables, so the region stays as it was
	assert {l.network for l in paris} == {"FR-paris"} and paris[0].values["centre_frequency"] == 498166000


@pytest.mark.parametrize("code, name, document, expected", [
	("42019", "Saint-Galmier", "2024-04-23", {"R1": 45, "R2": 39, "R4": 33, "R6": 24, "R7": 37, "R9": 27}),
	("56011", "Guer", "2024-04-02", {"R1": 31, "R2": 40, "R4": 36, "R6": 24, "R7": 46, "R9": 26}),
	("2001", "Saint-Quentin", "2024-07-18", {"R1": 42, "R2": 31, "R4": 47, "R6": 44, "R7": 37, "R9": 22}),
	("9002", "Bélesta", "2024-05-22", {"R1": 35, "R2": 31, "R4": 42, "R6": 48, "R7": 41, "R9": 45}),
	("74008", "Annecy", "2024-05-22", {"R1": 48, "R2": 21, "R4": 28, "R6": 24, "R7": 39, "R9": 31}),
	("66026", "Tuchan", "2024-06-11", {"R1": 33, "R2": 21, "R4": 28, "R6": 25, "R7": 22, "R9": 44}),
	("A59009", "Lille - Loos Wattignies", "2024-07-18", {"R9": 41, "local": 36})],
	ids=["in two PDFs", "in two PDFs, footnote", "new R1", "new R6", "local network gone", "no R3", "code with a letter"])
def test_a_site_has_the_values_of_the_plan_after_the_change(code, name, document, expected):
	"""Read from the pages apart from the file."""
	site = SITES[code]
	assert (site["name"], site["document"], site["channels"]) == (name, document, expected)


def test_every_site_of_the_seven_plans_is_there_once():
	fr_arcom.check(PLAN)
	assert Counter(s["document"] for s in PLAN["sites"]) == {"2024-01-23": 19, "2024-02-27": 8, "2024-04-02": 20,
		"2024-04-23": 23, "2024-05-22": 12, "2024-06-11": 32, "2024-07-18": 21}
	assert len(SITES) == len(PLAN["sites"]) == 135 and list(PLAN["documents"]) == sorted(PLAN["documents"])
	assert all("R3" not in s["channels"] and "R9" in s["channels"] for s in PLAN["sites"])
	assert [s["code"] for s in PLAN["sites"] if len(set(s["channels"].values())) != len(s["channels"])] == ["4035"]  # Manosque


def test_r9_is_dvb_t2_the_others_dvb_t_and_a_channel_with_both_auto():
	assert channels("Agen") == {25: 0, 29: 1, 34: 0, 40: 0, 42: 0, 48: 0}
	lyon = channels("Lyon, Saint-Étienne, Roanne, Romans-sur-Isère")
	assert lyon[31] is None and lyon[36] == 1 and lyon[48] == 0  # 31: R1 of Roanne, R9 of Romans-sur-Isère
	assert all(l.values["bandwidth"] == 0 for l in lines())


def test_the_regions_fit_the_list_and_paris_and_the_scan_list_stay():
	rg, scan = output()
	names = {n.key: n.name for n in rg.networks}
	assert len(names) == len(set(names.values())) == 60 <= SETTINGS["limit"]
	assert {"FR-paris", "FR-toursblois", scan} <= set(names)
	found = {n.key: {(t.centre_frequency // 1000000 - 306) // 8 for t in n.transponders} for n in rg.networks}
	assert found["FR-paris"] == set(PARIS) and found[scan] == set(range(21, 49))
	# Lille has only the local network and R9 in the plans: in the country list, no region that misses the other networks
	assert set(rg.folded) == {"FR-lillelooswattignies"}
	assert {36, 41} <= found["FR-allchannelsinuse"] and not rg.dropped


def test_france_tnt_of_oe_alliance_is_the_scan_list(tmp_path):
	"""It lists every channel: a region of its own would put them all in "all channels in use"."""
	xml = tmp_path / "terrestrial.xml"
	xml.write_text('<locations>\n\t<terrestrial name="France TNT (Europe DVB-T/T2)" flags="5" countrycode="FRA">\n'
		'\t\t<transponder centre_frequency="474166000" bandwidth="0" constellation="3" />\n\t</terrestrial>\n</locations>\n', encoding="utf-8")
	found = e2networks.terrestrial(str(xml), "oe-alliance")
	assert [(o.network, o.satellite, o.scan_list, o.delivery) for o in found] == [
		("FR-allchannelsscanlist", "France: all possible channels", True, TERRESTRIAL)]


def test_the_feed_is_the_plan():
	header, found = network_feed.read(str(ROOT / "inputs" / "feeds" / fr_arcom.FEED.feed))
	key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, found)) == sorted(map(key, network_feed.unique(lines())))
	assert date.fromisoformat(PLAN["checked"]) and header["source_fetched"][:10] == PLAN["checked"] and header["source"] == "fr-arcom"


def test_it_is_never_fetched_and_not_complete():
	assert fr_arcom.FEED in registry.MAINTAINERS and fr_arcom.FEED not in registry.WORKFLOW and not fr_arcom.FEED.complete


def site(doc, code):
	return next(s for s in doc["sites"] if s["code"] == code)


@pytest.mark.parametrize("change, message", [
	(lambda d: site(d, "47002")["channels"].update(R1=49), "49 is no channel"),
	(lambda d: site(d, "47002")["channels"].update(R1=42), "a channel twice"),
	(lambda d: site(d, "47002")["channels"].update(R3=45), "the networks are"),
	(lambda d: site(d, "47002").update(document="2023-01-01"), "not in documents"),
	(lambda d: site(d, "47002").update(code="x1"), "no station code"),
	(lambda d: d["sites"].append(copy.deepcopy(site(d, "47002"))), "there twice"),
	(lambda d: site(d, "77008")["channels"].update(R2=26), "Paris: other channels"),
	(lambda d: d["regions"][1]["sites"].append("77008"), "unknown or in two regions"),
	(lambda d: d["regions"][0]["sites"].remove("77008"), "in no region: 77008"),
	(lambda d: d["regions"].append(dict(d["regions"][0])), "Paris: twice"),
	(lambda d: d.update(country="IT"), "not the channel plan")],
	ids=["above 694 MHz", "channel twice", "R3", "document", "code", "site twice", "other area", "two regions", "no region", "region twice",
		"other country"])
def test_a_mistake_in_the_plan_file_is_refused(change, message):
	doc = copy.deepcopy(PLAN)
	change(doc)
	with pytest.raises(ValueError, match=message):
		lines(doc)


def test_what_is_no_json_is_refused():
	with pytest.raises(ValueError, match="not JSON"):
		fr_arcom.parse("x", Counter())
