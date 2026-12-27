"""The table of old and new names (dvbgen/region_map.py) beyond oe-alliance's regions: the providers of cables.xml, the
names of OpenPLi, the former names of this project and the corrections by hand. The clients read the fields old, kind,
new, likely and names as before; "sources" is extra."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from dvbgen import networks, region_ids, region_map
from dvbgen.model import CABLE, TERRESTRIAL, CableTransponder, Network, TerrestrialTransponder

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"))
import regionchoice  # noqa: E402

ALL = "United Kingdom: channels in use"


@pytest.fixture
def script():
	spec = importlib.util.spec_from_file_location("region_ids_script", ROOT / "scripts" / "results" / "region_ids.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def region(key, name, *mhz, cc="GBR"):
	return Network(key, name, cc, 5, [TerrestrialTransponder(int(f * 1e6)) for f in mhz or (474,)])


def provider(key, name, cc="CHE"):
	return Network(key, name, cc, 9, [CableTransponder(306000, 6900000)])


def make(tmp_path, script, kind, new, ids, old, name="run", kept=(), members=None, before=None, *extra):
	"""One run: the list, its regions file and the table. before: the name of the run before."""
	delivery = TERRESTRIAL if kind == "terrestrial" else CABLE
	folder = tmp_path / name
	folder.mkdir()
	(folder / f"{kind}.xml").write_text(networks.write(delivery, new), encoding="utf-8")
	args = []
	previous = []
	if before:
		args = ["--previous-regions", str(tmp_path / before / f"{kind}-regions.json"), "--previous-map", str(tmp_path / before / f"{kind}-region-map.json")]
		previous = region_ids.read_run(args[1])
	region_ids.write(str(folder / f"{kind}-regions.json"), new, ids, members, kept, f"{kind}.xml", previous=previous)
	for source, nets in old.items():
		(folder / f"{source}.xml").write_text(networks.write(delivery, nets), encoding="utf-8")
		args += ["--old", f"{source}={folder / (source + '.xml')}"]
	out = folder / f"{kind}-region-map.json"
	assert script.main(["map", str(folder / f"{kind}.xml"), str(folder / f"{kind}-regions.json"), str(out), *args, *extra]) == 0
	data = region_map.check(json.loads(out.read_text(encoding="utf-8")))
	table = regionchoice.build(data, json.loads((folder / f"{kind}-regions.json").read_text(encoding="utf-8")))
	return {r["old"]: r for rows in data["countries"].values() for r in rows}, table


def test_a_cable_provider_keeps_its_id_and_is_found_under_its_old_name(tmp_path, script):
	new = [provider("CH-ttv", "TTV Basel"), provider("CH-other", "Other")]
	ids, _ = region_ids.assign(new, {}, {n.key: ("provider", None, region_ids.country_of(n)) for n in new})
	assert ids == {"CH-ttv": "ch:cable:ttv", "CH-other": "ch:cable:other"}
	rows, table = make(tmp_path, script, "cables", new, ids, {"oe-alliance": [provider("CH-ttv", "TTV"), provider("CH-gone", "Gone")]})
	assert rows["TTV"]["kind"] == "1:1" and rows["TTV"]["names"] == ["TTV Basel"]
	assert table.find("TTV", {"TTV Basel", "Other"}) == ("TTV Basel", regionchoice.SAME, [])
	assert table.find("TTV Basel", {"TTV", "Gone"})[0] == "TTV"  # the list of the image is back
	# no list of a whole country for cable: a provider that is gone changes nothing in the tuner
	assert rows["Gone"]["kind"] == "dropped" and table.find("Gone", {"TTV Basel", "Other"})[0] is None


def test_a_provider_with_another_country_than_its_key_is_of_the_country_of_the_list():
	n = provider("AT-ggapratteln", "GGA Pratteln (AT)")
	ids, _ = region_ids.assign([n], {}, {n.key: ("provider", None, region_ids.country_of(n))})
	assert ids[n.key] == "ch:cable:ggapratteln"
	assert region_ids.country_of(provider("XX-search", "Search", cc="")) == "XX"


def test_the_names_of_openpli_are_rows_of_the_same_table(tmp_path, script):
	new = [region("GB-allchannelsinuse", ALL, 474, 490), region("GB-winterhill", "Winter Hill", 474, 490)]
	ids = {"GB-allchannelsinuse": "gb:in-use", "GB-winterhill": "gb:ofcom:winterhill"}
	both, only = region("GB-winterhill", "Winter Hill (Europe DVB-T/T2)", 474, 490), region("GB-winterhilluk", "Winter Hill, UK North", 474, 490)
	rows, table = make(tmp_path, script, "terrestrial", new, ids, {"oe-alliance": [both], "openpli": [both, only]})
	assert rows["Winter Hill (Europe DVB-T/T2)"]["sources"] == ["oe-alliance", "openpli"]
	assert rows["Winter Hill, UK North"]["sources"] == ["openpli"]
	assert table.find("Winter Hill, UK North", {ALL, "Winter Hill"})[0] == "Winter Hill"
	# a source that is not there (OpenPLi not downloaded) is left out
	assert script.main(["map", str(tmp_path / "run" / "terrestrial.xml"), str(tmp_path / "run" / "terrestrial-regions.json"),
		str(tmp_path / "x.json"), "--old", f"oe-alliance={tmp_path / 'run' / 'oe-alliance.xml'}", "--old", "openpli=/none.xml"]) == 0


def test_the_names_of_the_images_stay_when_their_lists_are_no_longer_read(tmp_path, script):
	"""Without a list the rows of the table of before stay; a provider that is gone goes to the scan list of its country."""
	new = [provider("CH-ttv", "TTV Basel"), provider("CH-allchannelsscanlist", "Switzerland: all possible channels")]
	ids = {"CH-ttv": "ch:cable:ttv", "CH-allchannelsscanlist": "ch:possible"}
	image = {"oe-alliance": [provider("CH-ttv", "TTV"), provider("CH-gone", "Gone")]}
	make(tmp_path, script, "cables", [*new, provider("CH-gone", "Gone")], {**ids, "CH-gone": "ch:cable:gone"}, image, "one")
	make(tmp_path, script, "cables", new, ids, {}, "two", before="one")
	run, out = tmp_path / "two", tmp_path / "later.json"
	assert script.main(["map", str(run / "cables.xml"), str(run / "cables-regions.json"), str(out), "--previous-map", str(tmp_path / "one" / "cables-region-map.json")]) == 0
	rows = {r["old"]: r for r in json.loads(out.read_text(encoding="utf-8"))["countries"]["CH"]}
	assert rows["TTV"]["new"] == ["ch:cable:ttv"] and rows["TTV"]["sources"] == ["oe-alliance"]
	assert (rows["Gone"]["kind"], rows["Gone"]["new"]) == ("dropped", ["ch:possible"])


def test_a_former_name_of_this_project_is_in_the_table_once_it_is_out_of_the_list(tmp_path, script):
	country, old, new = region("GB-allchannelsinuse", ALL), region("GB-old", "Hill"), region("GB-new", "New Hill")
	ids = {country.key: "gb:in-use", old.key: "gb:ofcom:hill", new.key: "gb:ofcom:newhill"}
	image = {"oe-alliance": [region("GB-hillimage", "Image name")]}
	make(tmp_path, script, "terrestrial", [country, old], ids, image, "one")
	# the retention still has it: a box needs no conversion, no row
	rows, _ = make(tmp_path, script, "terrestrial", [country, old, new], ids, image, "two", kept={old.key}, before="one")
	assert "Hill" not in rows
	rows, table = make(tmp_path, script, "terrestrial", [country, new], ids, image, "three", before="two")
	assert rows["Hill"] == {"old": "Hill", "kind": "dropped", "new": ["gb:in-use"], "likely": "gb:in-use", "names": [ALL], "sources": ["own"]}
	assert table.find("Hill", {ALL, "New Hill"})[:2] == (ALL, regionchoice.COUNTRY)
	rows, _ = make(tmp_path, script, "terrestrial", [country, new], ids, image, "four", before="three")
	assert rows["Hill"]["kind"] == "dropped"  # carried from run to run, the same
	# the maintainers know better: a former name recorded with an ID wins
	recorded = tmp_path / "ids.json"
	recorded.write_text(json.dumps({"format": 1, "regions": [{"id": "gb:ofcom:newhill", "key": "GB-new", "former_names": ["Hill"]}]}))
	rows, _ = make(tmp_path, script, "terrestrial", [country, new], ids, image, "five", (), None, "four", "--ids", str(recorded))
	assert rows["Hill"]["new"] == ["gb:ofcom:newhill"] and rows["Hill"]["kind"] == "1:1"


def test_a_renamed_region_and_an_area_with_the_same_sites_are_followed(tmp_path, script):
	country = region("GB-allchannelsinuse", ALL)
	site, area = region("GB-site", "Site"), region("GB-northallsites", "United Kingdom: North, all sites")
	ids = {country.key: "gb:in-use", site.key: "gb:ofcom:site", area.key: "gb:area:north", "GB-nordallsites": "gb:area:nord"}
	members = {area.key: ["GB-a", "GB-b", "GB-c"]}
	make(tmp_path, script, "terrestrial", [country, site, area], ids, {}, "one", (), members, None, "--old", "oe-alliance=/none.xml")
	renamed = region("GB-site", "Site (new name)")
	nord = region("GB-nordallsites", "United Kingdom: Nord, all sites")
	make(tmp_path, script, "terrestrial", [country, renamed, area, nord], ids, {}, "two", {area.key}, {nord.key: ["GB-a", "GB-b"]}, "one",
		"--old", "oe-alliance=/none.xml")
	left = {r["key"]: r for r in region_ids.read_run(str(tmp_path / "two" / "terrestrial-regions.json"))}[area.key]
	assert left["kept"] and left["goes_to"] == "gb:area:nord"
	rows, _ = make(tmp_path, script, "terrestrial", [country, renamed, nord], ids, {}, "three", (), {nord.key: ["GB-a", "GB-b"]}, "two",
		"--old", "oe-alliance=/none.xml")
	assert rows["Site"]["names"] == ["Site (new name)"]
	assert rows["United Kingdom: North, all sites"]["new"] == ["gb:area:nord"]


def test_an_id_of_the_run_before_is_used_before_a_new_one_is_made():
	nets = [region("GB-a", "A"), region("GB-b", "B")]
	ids, new = region_ids.assign(nets, {"GB-b": "gb:b"}, {}, [{"key": "GB-a", "id": "gb:area:a"}, {"key": "GB-b", "id": "gb:other"}])
	assert ids == {"GB-a": "gb:area:a", "GB-b": "gb:b"} and new == ["GB-a"]


def test_former_names_are_recorded_only_when_they_are_gone(tmp_path, script, capsys):
	ids, run, names = tmp_path / "region-ids.json", tmp_path / "terrestrial-regions.json", tmp_path / "names.json"
	ids.write_text(json.dumps({"format": 1, "regions": [{"id": "gb:a", "key": "GB-a"}]}))
	names.write_text(json.dumps({"Old A": "gb:a", "Still there": "gb:a"}))
	region_ids.write(str(run), [region("GB-a", "A"), region("GB-x", "Still there")], {"GB-a": "gb:a", "GB-x": "gb:x"}, kept={"GB-x"})
	assert script.main(["former", str(run), str(names), str(ids)]) == 0
	assert "still in the list, not added: 1 (Still there)" in capsys.readouterr().out
	assert json.loads(ids.read_text())["regions"] == [{"id": "gb:a", "key": "GB-a", "former_names": ["Old A"]}]
	names.write_text(json.dumps({"Other": "gb:none"}))
	assert script.main(["former", str(run), str(names), str(ids)]) == 1
	with pytest.raises(ValueError):
		region_ids.check({"format": 1, "regions": [{"id": "gb:a", "key": "GB-a", "former_names": ["X"]}, {"id": "gb:b", "key": "GB-b", "former_names": ["X"]}]})


def test_a_correction_by_hand_wins_and_the_ones_of_the_repository_are_regions():
	new = [region("RU-allchannelsinuse", "Russia: channels in use", cc="RUS"), region("RU-aallsites", "Russia: A, all sites", cc="RUS"),
		region("RU-ballsites", "Russia: B, all sites", cc="RUS")]
	ids = {n.key: "ru:" + n.key[3:] for n in new}
	old = [region("RU-elets", "Elets", cc="RUS")]
	data = region_map.build(old, new, ids, {"RU"}, overrides={"Elets": "RU-ballsites"})
	assert data["countries"]["RU"][0]["new"] == ["ru:ballsites"]
	with open(ROOT / "curated" / "terrestrial" / "region-overrides.json", encoding="utf-8") as f:
		overrides = json.load(f)["regions"]
	with open(ROOT / "curated" / "terrestrial" / "region-ids.json", encoding="utf-8") as f:
		assert set(overrides.values()) <= {e["key"] for e in json.load(f)["regions"]}


@pytest.mark.parametrize("cc,alpha3,old,country", [
	("AU", "AUS", "All regions, Australia, (DVB-T)", "Australia"),
	("BR", "BRA", "Brazil, All Regions. ISDB-T Frequencies", "Brazil"),
	("DK", "DNK", "All regions, Denmark, (Europe DVB-T/T2)", "Denmark"),
	("ES", "ESP", "All regions, Spain, (Europe DVB-T/T2)", "Spain"),
	("FR", "FRA", "France TNT (Europe DVB-T/T2)", "France"),
	("GB", "GBR", "All regions, United Kingdom, (Europe DVB-T/T2)", "United Kingdom"),
	("IE", "IRL", "All regions, Republic of Ireland, (Europe DVB-T/T2)", "Ireland"),
	("IT", "ITA", "Italia (Europe DVB-T/T2)", "Italy"),
	("NZ", "NZL", "All Regions, New Zealand, (Europe DVB-T/T2)", "New Zealand")])
def test_all_regions_goes_to_the_country_list_or_else_to_the_scan_list(cc, alpha3, old, country):
	"""The name leaves the list with the retention, so every country needs a row, also one without settings (DK)."""
	scan = region(cc + "-allchannelsscanlist", country + ": all possible channels", 474, 482, cc=alpha3)
	whole = region(cc + "-allchannelsinuse", country + ": channels in use", 474, cc=alpha3)
	ids = {scan.key: cc.lower() + ":scan", whole.key: cc.lower() + ":all"}
	before = [region(networks.network_key(cc, old), old, 474, 482, cc=alpha3), region(cc + "-town", "Town", 474, cc=alpha3)]
	for settings, new, name in (({cc}, [whole, scan], whole.name), (set(), [scan], scan.name)):
		rows = region_map.build(before, new, ids, settings)["countries"][cc]
		row = next(r for r in rows if r["old"] == old)
		assert (row["kind"], row["names"]) == ("1:1", [name])
		town = next(r for r in rows if r["old"] == "Town")  # gone: the list of the country, without one its scan list
		assert (town["kind"], town["names"]) == ("dropped", [name]) and len(rows) == 2
	# still a region of its own: no row
	assert not region_map.build(before[:1], [before[0], scan], dict(ids, **{before[0].key: "x"}), set())["countries"]


def test_the_names_of_a_country_that_left_the_list_are_gone():
	"""Brazil, China and Hong Kong have no DVB-T: no region and no list of the country is left. Their names stay in the table, with an
	ID no list has, so a client changes nothing."""
	old = [region("BR-allregionsfrequencies", "Brazil, All Regions. ISDB-T Frequencies", 473, cc="BRA"), region("HK-hongkong", "HongKong", 482, cc="HKG"),
		region("PT-lisbon", "Lisbon", 482, cc="PRT")]
	new = [region("SE-gavle", "Gavle", 482, cc="SWE")]
	data = region_map.build(old, new, {"SE-gavle": "se:x:gavle"}, {"SE"}, gone={"BR", "CN", "HK"})
	assert {cc: [(r["old"], r["kind"], r["new"], r["likely"], r["names"]) for r in rows] for cc, rows in data["countries"].items()} == {
		"BR": [("Brazil, All Regions. ISDB-T Frequencies", "dropped", ["br:in-use"], "br:in-use", ["br:in-use"])],
		"HK": [("HongKong", "dropped", ["hk:in-use"], "hk:in-use", ["hk:in-use"])]}  # not Portugal: nothing says its television is another system
	for r in (r for rows in data["countries"].values() for r in rows):
		r["sources"] = ["oe-alliance"]
	previous = [{"id": "br:scan", "key": "BR-allchannelsscanlist", "name": "Brazil: all channels, scan list", "countrycode": "BRA"},
		{"id": "hk:hongkong", "key": "HK-hongkong", "name": "HongKong", "countrycode": "HKG"}]
	run = [{"id": "se:x:gavle", "key": "SE-gavle", "name": "Gavle", "countrycode": "SWE"}]
	data = region_map.check(region_map.own_rows(data, run, previous, gone={"BR", "CN", "HK"}))
	assert [(r["old"], r["kind"], r["new"], r["sources"]) for r in data["countries"]["BR"]] == [
		("Brazil, All Regions. ISDB-T Frequencies", "dropped", ["br:in-use"], ["oe-alliance"]), ("Brazil: all channels, scan list", "dropped", ["br:in-use"], ["own"])]
	assert len(data["countries"]["HK"]) == 1
	# the next run has the name only in the table of before, also when the lists of the images can not be read
	again = {"countries": {}}
	region_map.rows_of_absent_lists(again, data["countries"], {"oe-alliance"}, {"se:x:gavle": "Gavle"})
	region_map.own_rows(again, run, (), data["countries"].items(), gone={"BR", "CN", "HK"})
	assert again["countries"] == data["countries"]


def test_the_table_in_the_repository_has_a_row_for_every_all_regions_list():
	with open(ROOT / "curated" / "terrestrial" / "region-map.json", encoding="utf-8") as f:
		countries = json.load(f)["countries"]
	found = {cc: r["new"] for cc, rows in countries.items() for r in rows if "-allregions" in r["key"] or r["key"] in ("FR-tnt", "IT-italia")}
	assert found == {"AU": ["au:in-use"], "BR": ["br:in-use"], "DK": ["dk:possible"], "ES": ["es:in-use"], "FR": ["fr:in-use"], "GB": ["gb:in-use"], "IE": ["ie:in-use"], "IT": ["it:in-use"], "NZ": ["nz:in-use"]}


def test_the_results_run_makes_both_tables():
	compare = (ROOT / "scripts" / "results" / "compare.sh").read_text(encoding="utf-8")
	workflow = (ROOT / ".github" / "workflows" / "results.yml").read_text(encoding="utf-8")
	assert '"$O/$f-region-map.json"' in compare and '|| OLD_NAMES="curated/$f/region-map.json"' in compare
	assert "for n in regions region-map" in workflow
