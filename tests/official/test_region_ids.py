"""Stable IDs of the terrestrial regions (dvbgen/region_ids.py), the table of old and new region names
(dvbgen/region_map.py) and the file names of the other formats after the ID."""
import json
import os
import re

import pytest

from dvbgen import bandlimits, region_ids, region_map
from dvbgen.formats import dvbv5, neutrino, vdr
from dvbgen.model import Network, TerrestrialTransponder

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
IDS = os.path.join(ROOT, "curated", "terrestrial", "region-ids.json")


def net(key, name, *mhz, cc=None):
	return Network(key, name, cc or "GBR", 5, [TerrestrialTransponder(int(f * 1e6)) for f in mhz])


def test_the_ids_follow_the_rules():
	assert region_ids.derive("GB-allchannelsinuse", "country") == "gb:in-use"
	assert region_ids.derive("AU-allchannelsscanlist", "scan") == "au:possible"
	assert region_ids.derive("PL-wielkopolskieallsites", "area", area="Wielkopolskie") == "pl:area:PL-30"
	assert region_ids.derive("SE-hallandslanallsites", "area", area="Hallands län") == "se:area:SE-N"
	assert region_ids.derive("AU-extallsites", "area", area="EXT") == "au:area:ext"  # no official code: from the name
	assert region_ids.derive("GB-winterhill", "site", "gb-ofcom") == "gb:ofcom:winterhill"
	assert region_ids.derive("FR-paris") == "fr:paris"


def test_a_recorded_id_is_never_computed_again_and_a_renamed_region_keeps_its_id():
	recorded = region_ids.check({"format": 1, "regions": [
		{"id": "gb:ofcom:winterhill", "key": "GB-winterhillnew", "former_keys": ["GB-winterhill"]}]})
	nets = [net("GB-winterhill", "Winter Hill", 474), net("GB-winterhillnew", "Winter Hill (new name)", 474)]
	ids, new = region_ids.assign(nets, recorded, {"GB-winterhill": ("site", "gb-ofcom", None)})
	assert ids == {"GB-winterhill": "gb:ofcom:winterhill", "GB-winterhillnew": "gb:ofcom:winterhill"} and new == []
	# a new region whose derived ID is taken gets another one
	ids, new = region_ids.assign([net("GB-other", "Other", 474)], {"GB-x": "gb:other"})
	assert ids == {"GB-other": "gb:other-2"} and new == ["GB-other"]


def test_record_adds_new_regions_and_never_changes_an_entry():
	current = {"format": 1, "about": "x", "regions": [{"id": "gb:in-use", "key": "GB-allchannelsinuse"}]}
	data = region_ids.record(current, [{"id": "gb:everything", "key": "GB-allchannelsinuse"},
		{"id": "gb:ofcom:winterhill", "key": "GB-winterhill"}])
	assert data["regions"] == [{"id": "gb:in-use", "key": "GB-allchannelsinuse"}, {"id": "gb:ofcom:winterhill", "key": "GB-winterhill"}]
	assert region_ids.check(json.loads(region_ids.dumps(data)))


def test_the_recorded_ids_are_unique_and_well_formed():
	with open(IDS, encoding="utf-8") as f:
		data = json.load(f)
	keys = region_ids.check(data)
	assert len({e["id"] for e in data["regions"]}) == len(data["regions"]) and keys
	for bad in ({"format": 1, "regions": [{"id": "gb:a", "key": "GB-a"}, {"id": "gb:a", "key": "GB-b"}]},
			{"format": 1, "regions": [{"id": "gb:a", "key": "GB-a"}, {"id": "gb:b", "key": "GB-b", "former_keys": ["GB-a"]}]},
			{"format": 1, "regions": [{"id": "GB A", "key": "GB-a"}]}):
		with pytest.raises(ValueError):
			region_ids.check(bad)


def test_the_table_of_names_knows_one_to_one_merged_split_and_dropped():
	old = [net("GB-crystalpalacelondon", "Crystal Palace, London (Europe DVB-T/T2)", 474, 490, 506),
		net("GB-bluebellhill", "Bluebell Hill (Europe DVB-T/T2)", 474, 490, 506),
		net("GB-someoldplace", "Some old place", 802),
		net("GB-allregionsunitedkingdom", "All regions, United Kingdom", 474),
		net("NL-groningenfriesland", "Groningen/Friesland (Europe DVB-T2)", 474, cc="NLD"),
		net("FR-paris", "Paris", 474, cc="FRA")]
	new = [net("GB-allchannelsinuse", "United Kingdom: channels in use", 474, 490, 506, 522),
		net("GB-crystalpalace", "Crystal Palace", 474, 490, 506), net("GB-bluebellhill", "Bluebell Hill", 474, 490, 506),
		net("NL-allchannelsinuse", "Netherlands: channels in use", 474, cc="NLD"),
		net("NL-groningenallsites", "Netherlands: Groningen, all sites", 474, cc="NLD"),
		net("NL-frieslandallsites", "Netherlands: Friesland, all sites", 474, cc="NLD")]
	ids = {"GB-allchannelsinuse": "gb:in-use", "GB-crystalpalace": "gb:ofcom:crystalpalace",
		"GB-bluebellhill": "gb:ofcom:bluebellhill", "NL-allchannelsinuse": "nl:in-use", "NL-groningenallsites": "nl:area:NL-GR",
		"NL-frieslandallsites": "nl:area:NL-FR"}
	data = region_map.check(region_map.build(old, new, ids, {"GB", "NL"}))
	rows = {r["old"]: r for rs in data["countries"].values() for r in rs}
	assert rows["Crystal Palace, London (Europe DVB-T/T2)"]["likely"] == "gb:ofcom:crystalpalace"
	assert rows["Crystal Palace, London (Europe DVB-T/T2)"]["kind"] == "1:1"
	assert rows["Bluebell Hill (Europe DVB-T/T2)"]["kind"] == "1:1"  # the same key
	assert rows["Some old place"] == dict(rows["Some old place"], kind="dropped", new=["gb:in-use"])
	assert rows["All regions, United Kingdom"]["new"] == ["gb:in-use"]
	assert rows["Groningen/Friesland (Europe DVB-T2)"]["kind"] == "1:n"
	assert set(rows["Groningen/Friesland (Europe DVB-T2)"]["new"]) == {"nl:area:NL-GR", "nl:area:NL-FR"}
	assert "Paris" not in rows  # a country whose regions do not follow a source
	merged = region_map.build([net("GB-oldsite", "Old site", 474), net("GB-oldsite2", "Old site 2", 474)],
		[net("GB-allchannelsinuse", "United Kingdom: channels in use", 474), net("GB-a", "A", 474, 490)],
		{"GB-allchannelsinuse": "gb:in-use", "GB-a": "gb:ofcom:a"}, {"GB"})
	assert [r["kind"] for r in merged["countries"]["GB"]] == ["n:1", "n:1"]


def test_an_area_with_the_name_of_the_country_gets_no_other_old_regions():
	"""An old key has no "Holland" or "Suomi": the list of all of Finland is not Keski-Suomi, and Zuid Holland Zuid is Zuid-Holland."""
	old = [net("FI-suomi", "Suomi (Europe DVB-T/T2)", 474), net("NL-zuidzuid", "Zuid Holland Zuid (Europe DVB-T2)", 474, cc="NLD")]
	new = [net("FI-allchannelsinuse", "Finland: channels in use", 474, 482),
		net("FI-keskisuomiallsites", "Finland: Keski-Suomi, all sites", 474, 482, 490),
		net("NL-zuidhollandallsites", "Netherlands: Zuid-Holland, all sites", 482, cc="NLD")]
	data = region_map.build(old, new, {n.key: n.key for n in new}, {"FI", "NL"})
	assert [data["countries"][cc][0]["new"] for cc in ("FI", "NL")] == [["FI-allchannelsinuse"], ["NL-zuidhollandallsites"]]


@pytest.mark.parametrize("kind", ["terrestrial", "cables"])
def test_the_tables_in_the_repository_are_well_formed(kind):
	folder = os.path.join(ROOT, "curated", kind)
	with open(os.path.join(folder, "region-map.json"), encoding="utf-8") as f:
		data = region_map.check(json.load(f))
	with open(os.path.join(folder, "region-ids.json"), encoding="utf-8") as f:
		recorded = json.load(f)
	region_ids.check(recorded)
	known = {e["id"] for e in recorded["regions"]}
	if kind == "terrestrial":  # the countries without DVB-T: an ID no list has
		known |= {f"{cc.lower()}:in-use" for cc in bandlimits.read(os.path.join(folder, "band-limits.json")).other_systems()}
	assert all(i in known for rows in data["countries"].values() for r in rows for i in r["new"])
	assert all(r["sources"] for rows in data["countries"].values() for r in rows)
	if kind == "terrestrial":
		assert len(data["countries"]["RU"]) == 7  # Russia follows its source too


def test_the_file_names_of_the_other_formats_follow_the_id_and_are_unique_and_valid():
	nets = [Network("GB-winterhill", "Winter Hill", "GBR", 5, [TerrestrialTransponder(474000000)], region_id="gb:ofcom:winterhill"),
		Network("GB-winterhillb", "Winter Hill", "GBR", 5, [TerrestrialTransponder(482000000)], region_id="gb:ofcom:winterhillb"),
		Network("PL-mazowieckieallsites", "Poland: Mazowieckie, all sites", "POL", 5, [TerrestrialTransponder(490000000)],
			region_id="pl:area:PL-14"),
		Network("XX-default", "Default", "", 5, [TerrestrialTransponder(474000000)], region_id="xx:default")]
	files = dvbv5.export_networks(nets, "terrestrial")
	assert sorted(files) == ["auto-default", "pl-area-PL-14", "uk-ofcom-winterhill", "uk-ofcom-winterhillb"]
	renamed = [Network("GB-winterhill", "Winter Hill (renamed)", "GBR", 5, nets[0].transponders, region_id="gb:ofcom:winterhill")]
	assert list(dvbv5.export_networks(renamed, "terrestrial")) == ["uk-ofcom-winterhill"]  # the name changed, the file did not
	conf, _ = vdr.export({"terrestrial": nets})
	names = [p for p in conf if p.startswith("dvb-t/")]
	assert len({n.lower() for n in names}) == len(names) == 4
	for name in list(files) + names:
		assert re.fullmatch(r"[A-Za-z0-9_./-]+", name)
	out, _ = neutrino.export({"terrestrial": nets})
	assert out  # Neutrino names the regions after their shown names (unique per file)


def test_a_region_only_the_retention_keeps_is_marked_and_no_target_of_the_table_of_names(tmp_path):
	"""For REMOVE_AFTER_DAYS days a region that left still has lines in terrestrial.xml: it is no new region, so the
	table of names does not send an old name to it and its ID is not recorded."""
	import importlib.util
	from dvbgen.model import TERRESTRIAL
	from dvbgen import networks
	spec = importlib.util.spec_from_file_location("region_ids_script", os.path.join(ROOT, "scripts", "results", "region_ids.py"))
	script = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(script)
	old = net("GB-oldtownarea", "Old Town Area", 474, 800)
	nets = [net("GB-allchannelsinuse", "United Kingdom: channels in use", 474), old]
	run, out = tmp_path / "terrestrial-regions.json", tmp_path / "map.json"
	region_ids.write(str(run), nets, {"GB-allchannelsinuse": "gb:in-use", "GB-oldtownarea": "gb:oldtownarea"}, kept={"GB-oldtownarea"})
	rows = json.loads(run.read_text())["regions"]
	assert [r.get("kept", False) for r in rows] == [False, True]
	for name, ns in (("old.xml", [old]), ("new.xml", nets)):
		(tmp_path / name).write_text(networks.write(TERRESTRIAL, ns), encoding="utf-8")
	assert script.main(["map", str(tmp_path / "new.xml"), str(run), str(out), "--old", "oe-alliance=" + str(tmp_path / "old.xml"),
		"--regions", os.path.join(ROOT, "curated", "terrestrial", "regions.json")]) == 0
	assert json.loads(out.read_text())["countries"]["GB"][0]["new"] == ["gb:in-use"]
	assert [e["id"] for e in region_ids.record(None, rows)["regions"]] == ["gb:in-use"]
