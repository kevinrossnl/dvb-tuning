"""Italy: the frequency plan of AGCOM kept by hand (curated/terrestrial/it-channel-plan.json) and its feed
(dvbgen/official/parsers/terrestrial_it_agcom.py). The tables here are invented; the last tests are about the real file."""
import copy
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen import networks, regions
from dvbgen.official import network_feed, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import terrestrial_it_agcom as it_agcom

from test_regions import obs, result_of

ROOT = Path(__file__).resolve().parents[2]
PLAN = json.loads((ROOT / it_agcom.FILE).read_text(encoding="utf-8"))
FEED = ROOT / "inputs" / "feeds" / it_agcom.FEED.feed


def national(first):
	return {str(n): first + n for n in it_agcom.NATIONAL}


def plan(**change):
	"""An invented plan: one area in two groups of provinces, one area as a whole."""
	doc = {"format": 1, "country": "IT", "documents": {"162/20/CONS": "https://example.org/a.pdf", "43/22/CONS": "https://example.org/b.pdf"},
		"replaced": {"Lazio": "43/22/CONS"}, "tables": [
		{"area": "Lazio", "document": "43/22/CONS", "page": 3, "checked": "2026-12-23", "groups": [
			{"provinces": ["RM", "LT", "VT"], "national": national(20), "local": {"1": 40}},
			{"provinces": ["RI", "FR"], "national": {**national(21), "7": None}, "local": {"1": 40, "2": 41},
				"sites": [{"network": "4", "channel": 47, "site": "Monte Prova"}]}]},
		{"area": "Umbria", "document": "162/20/CONS", "page": 9, "checked": "2026-12-23", "groups": [
			{"provinces": ["PG", "TR"], "national": national(22), "local": {}}]}]}
	doc.update(change)
	return doc


def parse(doc, stats=None):
	return it_agcom.parse(json.dumps(doc), Counter() if stats is None else stats)


def channels(lines):
	out = {}
	for line in lines:
		out.setdefault((line.network, line.name), []).append((line.frequency // 1000 - 306) // 8)
	return {k: sorted(v) for k, v in out.items()}


def test_a_region_per_group_of_provinces_named_after_the_area_and_split_areas_after_their_provinces():
	stats = Counter()
	lines = parse(plan(), stats)
	assert channels(lines) == {
		("IT-laziormltvt", "Lazio: Roma, Latina, Viterbo"): [*range(21, 32), 40],
		("IT-laziorifr", "Lazio: Rieti, Frosinone"): [c for c in range(22, 33) if c != 28] + [40, 41, 47],
		("IT-umbria", "Umbria"): list(range(23, 34))}
	assert stats["channels of single sites (footnotes)"] == 1 and stats["networks without a channel in a group"] == 1


def test_the_system_is_auto_unless_the_plan_file_says_it():
	doc = plan()
	assert all("system" not in line.values and line.values["bandwidth"] == 0 for line in parse(doc))
	doc["tables"][1]["groups"][0]["system"] = {"1": "DVB-T2", "2": "DVB-T"}
	umbria = {l.frequency: l.values.get("system") for l in parse(doc) if l.name == "Umbria"}
	assert umbria[(306 + 8 * 23) * 1000] == 1 and umbria[(306 + 8 * 24) * 1000] == 0 and set(list(umbria.values())[2:]) == {None}


def test_a_footnote_can_be_about_a_local_network():
	doc = plan()
	doc["tables"][1]["groups"][0].update(local={"1": 40, "4b-3": 42}, sites=[{"network": "local 4b-3", "channel": 35, "site": "Monte Prova"}])
	assert channels(parse(doc))[("IT-umbria", "Umbria")] == [*range(23, 34), 35, 40, 42]
	doc["tables"][1]["groups"][0]["sites"][0]["network"] = "local 9"
	with pytest.raises(ValueError, match="network local 9"):
		parse(doc)


def second(**change):
	"""The invented plan with networks of the second level: one in Roma and Latina, one in Rieti."""
	doc = plan()
	doc["documents"]["93/26/CONS"] = "https://example.org/c.pdf"
	doc["tables"][0]["second_level"] = {"document": "93/26/CONS", "page": 1, "checked": "2026-12-23", "networks": {
		"1": {"channel": 45, "provinces": ["RM", "LT"]}, "2": {"channel": 46, "provinces": ["RI"]}}, **change}
	return doc


def test_a_local_network_of_the_second_level_is_in_the_region_of_its_provinces():
	"""Also when it is planned in a part of the provinces of the region; the regions stay the same."""
	before, after = channels(parse(plan())), channels(parse(second()))
	assert after == {**before, ("IT-laziormltvt", "Lazio: Roma, Latina, Viterbo"): [*range(21, 32), 40, 45],
		("IT-laziorifr", "Lazio: Rieti, Frosinone"): [c for c in range(22, 33) if c != 28] + [40, 41, 46, 47]}
	assert channels(parse(second(checked=None))) == before


@pytest.mark.parametrize("change, message", [
	({"document": "1/99/CONS"}, "document"), ({"page": None}, "page"),
	({"networks": {"1": {"channel": 51, "provinces": ["RM"]}}}, "51 is no channel"),
	({"networks": {"1": {"channel": 45, "provinces": ["PG"]}}}, "PG is not in the table"),
	({"networks": {"1": {"channel": 45, "provinces": []}}}, "no province"),
	({"networks": {"1": {"channel": 40, "provinces": ["RM"]}}}, "channel 40 twice"),
	({"networks": {"1": {"channel": 45, "provinces": ["RM"]}, "2": {"channel": 45, "provinces": ["RM", "LT"]}}}, "channel 45 twice")],
	ids=["unknown document", "no page", "no channel", "province of another area", "no province", "channel of the first level", "channel twice"])
def test_a_mistake_in_the_second_level_is_refused(change, message):
	with pytest.raises(ValueError, match=message):
		parse(second(**change))


def test_a_table_that_was_not_compared_with_the_pdf_does_not_count():
	doc, stats = plan(), Counter()
	doc["tables"][0]["checked"] = None
	assert {l.name for l in parse(doc, stats)} == {"Umbria"} and stats["tables left out: not checked against the PDF"] == 1
	doc["tables"][1]["checked"] = None
	with pytest.raises(ValueError, match="no table is checked"):
		parse(doc)


def wrong(change):
	doc = plan()
	change(doc["tables"][0], doc)
	return doc


@pytest.mark.parametrize("change, message", [
	(lambda t, d: t.update(document="162/20/CONS"), "Lazio is replaced by 43/22/CONS"),
	(lambda t, d: t.update(document="1/99/CONS"), "document"),
	(lambda t, d: t.update(page=None), "page"),
	(lambda t, d: t["groups"][0]["national"].update({"12": 48}), "networks"),
	(lambda t, d: t["groups"][0]["national"].pop("3"), "networks"),
	(lambda t, d: t["groups"][0]["national"].update({"3": 22}), "channel 22 twice"),
	(lambda t, d: t["groups"][0]["national"].update({"3": 51}), "51 is no channel"),
	(lambda t, d: t["groups"][0]["local"].update({"1": 90}), "90 is no channel"),
	(lambda t, d: t["groups"][0]["provinces"].append("XX"), "XX is no province"),
	(lambda t, d: t["groups"][0]["provinces"].append("PG"), "PG is there twice"),
	(lambda t, d: d["tables"].append(copy.deepcopy(d["tables"][1])), "Umbria is there twice"),
	(lambda t, d: t["groups"][0].update(system={"1": "T2"}), "system"),
	(lambda t, d: t["groups"][1]["sites"][0].update(network="12"), "network 12")],
	ids=["replaced table", "unknown document", "no page", "network 12", "network missing", "channel twice", "above 694 MHz", "no channel",
		"no province", "province twice", "area twice", "system", "footnote of network 12"])
def test_a_mistake_in_the_plan_file_is_refused(change, message):
	with pytest.raises(ValueError, match=message):
		parse(wrong(change))


@pytest.mark.parametrize("text", ["x", "{}", json.dumps(plan(country="HR"))], ids=["no json", "other json", "other country"])
def test_what_is_not_the_plan_is_refused(text):
	with pytest.raises(ValueError):
		it_agcom.parse(text, Counter())


def test_the_list_of_every_channel_stays_next_to_the_regions():
	lines = parse(plan())
	scan = networks.network_key("IT", networks.scan_list_name("IT"))
	assert networks.is_scan_list(scan)
	found = [obs("it-agcom", l.network, l.frequency / 1000, i) for i, l in enumerate(lines)] + [obs("oe-alliance", scan, 474)]
	result = result_of(found)
	settings = regions.read(str(ROOT / "curated" / "terrestrial" / "regions.json"))
	keys = {n.key for n in regions.regroup(result, lines, settings).networks}
	assert {scan, "IT-laziormltvt", "IT-umbria"} <= keys


# ---------------------------------------------------------------- the real file

def test_the_real_file_holds_only_what_the_parser_takes():
	it_agcom.check(PLAN)
	assert PLAN["documents"].keys() >= set(PLAN["replaced"].values())
	for table in PLAN["tables"]:
		assert table["checked"] is None or date.fromisoformat(table["checked"])


def test_every_province_is_in_the_real_file_once_and_every_area_is_checked():
	assert len(PLAN["tables"]) == 18 and all(t["checked"] for t in PLAN["tables"])
	provinces = [p for t in PLAN["tables"] for g in t["groups"] for p in g["provinces"]]
	assert len(provinces) == len(set(provinces)) == 109  # Piacenza is in no table of the decisions
	assert set(it_agcom.PROVINCES) - set(provinces) == set(PLAN["not_in_tables"]) == {"PC"}
	assert {t["area"]: t["document"] for t in PLAN["tables"] if t["document"] != "162/20/CONS"} == PLAN["replaced"]
	lines = parse(PLAN)
	names = {l.network: l.name for l in lines}
	assert len(names) == len(set(names.values())) == sum(len(t["groups"]) for t in PLAN["tables"]) == 42


@pytest.mark.parametrize("name, expected", [
	("Trentino-Alto Adige: Trento", [24, 25, 26, 27, 35, 36, 38, 39, 40, 41, 43, 44, 45, 46, 48]),
	("Trentino-Alto Adige: Bolzano", [21, 22, 23, 25, 26, 27, 28, 29, 30, 31, 33, 34, 35, 36, 38, 39, 40, 41, 42, 43, 45, 46, 48]),
	("Friuli-Venezia Giulia", [24, 25, 26, 28, 29, 30, 32, 34, 36, 38, 40, 44, 46, 47, 48]),
	("Piemonte: Torino, Cuneo, Asti", [23, 26, 27, 29, 30, 32, 33, 36, 38, 40, 41, 42, 46, 47]),
	("Sicilia: Trapani", [27, 28, 31, 32, 34, 35, 36, 37, 40, 42, 46, 47, 48]),
	("Lazio: Rieti", [24, 25, 26, 27, 36, 38, 40, 44, 45, 46, 47, 48])])
def test_the_real_file_has_the_channels_of_the_pdf(name, expected):
	"""Read from the PDFs apart from the file: the areas with footnotes or a channel of their own."""
	assert {n: sorted(set(c)) for (_key, n), c in channels(parse(PLAN)).items()}[name] == expected


def test_the_second_level_of_three_areas():
	"""Annex 1 of decision 93/26/CONS, tables 1, 15 and 16: twelve networks, read from the PDF apart from the file."""
	found = {t["area"]: {n: (x["channel"], " ".join(sorted(x["provinces"]))) for n, x in t["second_level"]["networks"].items()}
		for t in PLAN["tables"] if "second_level" in t}
	assert found == {
		"Piemonte": {"1": (27, "AT CN TO"), "2": (29, "AT"), "3": (28, "AL BI NO VB VC")},
		"Sicilia": {"1": (32, "AG CL EN PA RG TP"), "2": (45, "PA"), "3": (21, "ME"), "4": (22, "ME"), "5": (29, "CT SR")},
		"Sardegna": {"1": (28, "NU OG"), "2": (34, "NU OG"), "3": (31, "CA CI VS"), "4": (27, "OR OT SS")}}


def test_the_networks_that_are_not_assigned_yet_are_planned_and_in_no_region():
	"""Piemonte 3, Sicilia 5, Sardegna 3 and 4: their rights of use are still to be assigned by tender."""
	new = {(t["area"], n) for t in PLAN["tables"] for n, x in t.get("second_level", {}).get("networks", {}).items() if x.get("planned")}
	assert new == {("Piemonte", "3"), ("Sicilia", "5"), ("Sardegna", "3"), ("Sardegna", "4")}
	planned = network_feed.read(str(FEED), statuses=("planned",))[1]
	assert {(line.name.split(":")[0], (line.frequency // 1000 - 306) // 8) for line in planned} == {("Piemonte", 28), ("Sicilia", 29), ("Sardegna", 31), ("Sardegna", 27)}
	assert len(planned) == 4 and all("still to be assigned" in line.note for line in planned)
	stats = Stats()
	doc = second()
	doc["tables"][0]["second_level"]["networks"]["2"]["planned"] = True
	lines = parse(doc, stats)
	assert len(stats.rest) == 1 and stats.rest[0].network not in {line.network for line in lines if line.frequency == stats.rest[0].frequency}
	assert len(lines) == len(parse(second())) - 1


def test_the_feed_is_the_plan_and_there_is_none_without_a_checked_table():
	checked = [x["checked"] for t in PLAN["tables"] for x in (t, t.get("second_level", {})) if x.get("checked")]
	assert FEED.exists() == bool(checked)
	if checked:
		header, lines = network_feed.read(str(FEED))
		key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
		assert sorted(map(key, lines)) == sorted(map(key, network_feed.unique(parse(PLAN))))
		assert header["source"] == "it-agcom" and header["source_fetched"][:10] == max(checked)


def test_it_is_never_fetched_and_not_complete():
	assert it_agcom.FEED in registry.MAINTAINERS and it_agcom.FEED not in registry.WORKFLOW and not it_agcom.FEED.complete


def test_a_name_that_is_too_long_for_the_scan_screen_has_the_codes_of_the_provinces():
	from dvbgen.official.parsers import terrestrial_it_agcom as it
	names = {line.network: line.name for line in parse(PLAN)}
	assert max(map(len, names.values())) <= it.NAME_LENGTH
	assert names["IT-emiliaromagnabofefcmorarn"] == "Emilia-Romagna: BO, FE, FC, MO, RA, RN" and names["IT-emiliaromagnaprre"] == "Emilia-Romagna: Parma, Reggio Emilia"
	with open(ROOT / "inputs" / "feeds" / "terrestrial" / "it-agcom.json", encoding="utf-8") as f:
		assert {o["network"]: o["name"] for o in json.load(f)["observations"]} == names  # the feed is written again after a change here
