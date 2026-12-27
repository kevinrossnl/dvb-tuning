"""The areas of curated/terrestrial/regions.json ("areas": network key -> area) for the countries whose source gives none:
Finland (the regions, maakunta), Lithuania (the counties, apskritis), Czechia and Slovakia (the regions, kraj), Hungary (the
counties and Budapest) and the islands of the Ofcom list."""
import json
from collections import Counter, defaultdict
from pathlib import Path

from dvbgen import networks, region_ids, regions
from dvbgen.combine import Config
from dvbgen.model import TERRESTRIAL, Observation, TerrestrialTransponder
from dvbgen.official import network_feed

ROOT = Path(__file__).resolve().parents[2]
SETTINGS = ROOT / "curated" / "terrestrial" / "regions.json"


def areas(cc):
	out = defaultdict(set)
	for key, area in regions.read(str(SETTINGS))["areas"].items():
		if key.startswith(cc + "-"):
			out[area].add(key)
	return out


def test_finland_has_its_eighteen_mainland_regions_and_lithuania_its_ten_counties():
	assert len(areas("FI")) == 18 and len(areas("LT")) == 10
	for cc in ("FI", "LT"):
		codes = {region_ids.area_code(cc, area) for area in areas(cc)}
		assert None not in codes and len(codes) == len(areas(cc))
		keys = {regions.list_key(cc, regions.area_list_name(cc, area)) for area in areas(cc)}
		assert len(keys) == len(areas(cc))  # Suomi is left out of a key: no two areas with one key


def test_known_sites_are_in_their_area():
	assert "FI-kuopio" in areas("FI")["Pohjois-Savo"] and "FI-espoo" in areas("FI")["Uusimaa"]
	assert "LT-vilnius" in areas("LT")["Vilniaus apskritis"] and "LT-nida" in areas("LT")["Klaipėdos apskritis"]


def test_the_islands_of_the_ofcom_list_are_area_lists():
	"""Jersey, Guernsey and the Isle of Man have relays of three channels only, so no site there is a main station."""
	feed = [l for l in network_feed.read(str(ROOT / "inputs" / "feeds" / "terrestrial" / "gb-ofcom.json"))[1]]
	found = [Observation("gb-ofcom", 0, l.network, TerrestrialTransponder(l.frequency * 1000), index=i, delivery=TERRESTRIAL, network=l.network)
		for i, l in enumerate(feed)]
	result = networks.combine(found, TERRESTRIAL, Config(weights=dict(Counter({"gb-ofcom": 2.0}))))
	rg = regions.regroup(result, feed, regions.read(str(SETTINGS)))
	lists = {n.name: {round((t.centre_frequency / 1e6 - 306) / 8) for t in n.transponders} for n in rg.networks if n.name.endswith(regions.AREA_SUFFIX)}
	assert set(lists) == {"United Kingdom: Guernsey, all sites", "United Kingdom: Isle of Man, all sites", "United Kingdom: Jersey, all sites"}
	assert {41, 44, 47} <= lists["United Kingdom: Jersey, all sites"] and {41, 44, 47} <= lists["United Kingdom: Isle of Man, all sites"]
	assert {32, 33, 48} <= lists["United Kingdom: Guernsey, all sites"]
	assert not rg.unmapped and len(rg.networks) <= 100


def test_every_key_with_an_area_is_a_site_of_a_feed_of_its_country():
	countries = json.loads(SETTINGS.read_text(encoding="utf-8"))["countries"]
	assert {k[:2] for k in regions.read(str(SETTINGS))["areas"]} <= set(countries)


def test_czechia_hungary_and_slovakia_have_all_their_regions():
	counts = {"CZ": 14, "HU": 20, "SK": 8}
	for cc, n in counts.items():
		codes = {region_ids.area_code(cc, area) for area in areas(cc)}
		assert None not in codes and len(codes) == len(areas(cc)) == n
		assert len({regions.list_key(cc, regions.area_list_name(cc, area)) for area in areas(cc)}) == n
	assert region_ids.derive("CZ-krajvysocinaallsites", "area", None, "Kraj Vysočina") == "cz:area:CZ-63"
	assert region_ids.derive("HU-vasallsites", "area", None, "Vas") == "hu:area:HU-VA"
	assert region_ids.derive("SK-zilinskykrajallsites", "area", None, "Žilinský kraj") == "sk:area:SK-ZI"


def test_czech_hungarian_and_slovak_sites_are_in_their_area():
	cz, hu, sk = areas("CZ"), areas("HU"), areas("SK")
	# Praha is the site Cukrák, south of the city, and Praha Mesto is in it
	assert "CZ-praha" in cz["Středočeský kraj"] and "CZ-prahamesto" in cz["Hlavní město Praha"]
	# mountain tops on a border between two regions: the region of the town the register names
	assert "CZ-jesenik" in cz["Olomoucký kraj"] and "CZ-valasskemezirici" in cz["Zlínský kraj"]
	assert "CZ-modra" in cz["Ústecký kraj"]  # not the village of the same name in Zlínský kraj
	assert "HU-kekes" in hu["Heves"] and "HU-uzd" in hu["Tolna"] and "HU-ozd" in hu["Borsod-Abaúj-Zemplén"]
	assert hu["Budapest"] == {"HU-budapesthhh", "HU-budapestomk", "HU-budapestszava"}
	assert "SK-bralovaskala" in sk["Žilinský kraj"] and "SK-kosice" in sk["Košický kraj"]


def regrouped(name):
	feed = network_feed.read(str(ROOT / "inputs" / "feeds" / "terrestrial" / f"{name}.json"))[1]
	found = [Observation(name, 0, l.network, TerrestrialTransponder(l.frequency * 1000), index=i, delivery=TERRESTRIAL, network=l.network)
		for i, l in enumerate(feed)]
	result = networks.combine(found, TERRESTRIAL, Config(weights={name: 2.0}))
	return feed, regions.regroup(result, feed, regions.read(str(SETTINGS)))


def test_every_czech_site_of_the_register_has_an_area_and_the_main_stations_stay():
	feed, rg = regrouped("cz-ctu")
	assert not rg.unmapped and not rg.notes
	# a site that leaves the register keeps its area: it can come back, and a new edition must not stop the lists
	assert {l.network for l in feed} <= set().union(*areas("CZ").values())
	kept = {n.key for n in rg.networks}
	recorded = json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]
	assert {e["key"] for e in recorded if e["id"].startswith("cz:ctu:")} <= kept  # no region ID is lost
	lists = {n.name: n for n in rg.networks if n.name.endswith(regions.AREA_SUFFIX)}
	assert len(lists) == 14 and len(rg.networks) == 1 + 14 + 14  # the country list, the area lists, the main stations
	everything = {t.centre_frequency for n in lists.values() for t in n.transponders}
	assert everything == {l.frequency * 1000 for l in feed}
