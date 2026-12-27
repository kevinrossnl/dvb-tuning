"""Regions after the official source: in a country with an official
feed the regions, their names and their grouping follow the source. A region the feed does not have (an oe-alliance or
dtv-scan-tables region) is folded into the country list; a site keeps its own region only by the rule of the feed (main
station), not because an open list has it; the name of a site is the name in the source. Frequencies invented, names of
the public source lists."""
import os
from collections import Counter
from datetime import date

from dvbgen import network_report, networks, provenance, regions
from dvbgen.model import TERRESTRIAL, Network, TerrestrialTransponder

from test_regions import by_key, config, line, mhz, obs, result_of


def great_britain():
	found, feed = [], []
	for i, f in enumerate((474, 482, 490, 498, 506, 514)):
		found += [obs("gb-ofcom", "GB-winterhill", f, i), obs("oe-alliance", "GB-winterhill", f, 10 + i)]
		feed.append(line("GB", "Winter Hill", f))
	for i, f in enumerate((626, 650, 674)):
		found += [obs("gb-ofcom", "GB-aberbeeg", f, 20 + i), obs("oe-alliance", "GB-aberbeeg", f, 30 + i)]
		feed.append(line("GB", "Aberbeeg", f))
	found += [obs("dtv-scan-tables", "GB-someoldsite", 700, 40), obs("oe-alliance", "GB-someoldsite", 626, 41),
		obs("dtv-scan-tables", "GB-allchannelsscanlist", 474, 42), obs("oe-alliance", "IE-cork", 482, 43)]
	return result_of(found), feed


def test_a_region_the_source_does_not_have_is_folded_into_the_country_list():
	result, feed = great_britain()
	rg = regions.regroup(result, feed, config())
	nets = by_key(rg.networks)
	# Aberbeeg (3 channels, no main station) is folded although oe-alliance has it; the old region goes to the country list
	assert set(k for k in nets if k.startswith("GB-")) == {"GB-allchannelsinuse", "GB-winterhill", "GB-allchannelsscanlist"}
	assert "IE-cork" in nets  # a country without settings is not touched
	assert mhz(nets["GB-allchannelsinuse"]) == [474, 482, 490, 498, 506, 514, 626, 650, 674, 700]  # no frequency lost
	assert rg.moved["GB-someoldsite"] == ["GB-allchannelsinuse"] and rg.dropped == {"GB-someoldsite": "GB-someoldsite"}
	assert "GB-aberbeeg" in rg.folded
	assert "GB-someoldsite" in rg.members["GB-allchannelsinuse"]
	text = "\n".join(network_report.regions_per_country(rg, rg.networks))
	assert "| United Kingdom (GB) | 3 | 1 | 0 | 1 | 1 | 0 | 1 |" in text


def test_a_kept_site_has_the_name_of_the_source():
	result, feed = great_britain()
	nets = by_key(regions.regroup(result, feed, config()).networks)
	assert nets["GB-winterhill"].name == "Winter Hill"


def test_with_a_used_complete_list_a_line_only_the_open_lists_give_leaves_with_its_folded_region():
	"""The official source is the truth: a line of a folded region that only the open lists give and that the complete
	list of the country has nowhere (within 1 MHz) does not go into the country list (it leaves through the retention)."""
	result, feed = great_britain()
	rg = regions.regroup(result, feed, config(), complete=[{"country": "GB", "source": "gb-ofcom", "lines": feed}])
	country = by_key(rg.networks)["GB-allchannelsinuse"]
	assert 700 not in mhz(country) and 626 in mhz(country)
	assert rg.unconfirmed == [{"network": "GB-someoldsite", "transponder": "700 MHz", "feed": "gb-ofcom"}]


def test_names_json_is_not_used_for_a_country_that_follows_its_source():
	result, feed = great_britain()
	rg = regions.regroup(result, feed, config())
	listed = [{"key": "GB-winterhill", "name": "Winter Hill (North West England)", "countrycode": "GBR", "flags": 5},
		{"key": "IE-cork", "name": "Cork (Ireland)", "countrycode": "IRL", "flags": 5}]
	assert [e["key"] for e in regions.names_used(listed, rg)] == ["IE-cork"]
	assert regions.names_used(listed, None) == listed


def test_region_names_are_unique_per_country():
	result, feed = great_britain()
	nets = regions.regroup(result, feed, config()).networks
	networks.unique_names(nets)
	seen = set()
	for n in nets:
		assert (n.countrycode, n.name) not in seen
		seen.add((n.countrycode, n.name))


def test_the_settings_follow_the_source_for_every_country_with_an_official_feed():
	path = os.path.join(os.path.dirname(__file__), "..", "..", "curated", "terrestrial", "regions.json")
	settings = regions.read(path)
	from dvbgen.official import registry
	feeds = {s.country for s in registry.SOURCES if s.delivery == TERRESTRIAL}
	assert feeds <= set(settings["countries"]), sorted(feeds - set(settings["countries"]))
	assert settings["same"] == {}  # no merging on the names of the open lists any more


def test_areas_with_cyrillic_names_get_a_list_each():
	"""Russia (RTRS): the regions are Cyrillic; the key of an area list comes from its Latin form, so two regions are
	two lists, not one key twice."""
	feed = [line("RU", "Bogatishchevo", 546, "Московская область"), line("RU", "Kimovsk", 554, "Тульская область")]
	found = [obs("ru-rtrs", l.network, l.frequency / 1000, i) for i, l in enumerate(feed)]
	c = config()
	c["countries"]["RU"] = {"fold": True, "main_channels": None, "areas": "feed"}
	rg = regions.regroup(result_of(found), feed, c)
	areas = sorted(n.key for n in rg.networks if n.name.endswith(regions.AREA_SUFFIX))
	assert areas == ["RU-moskovskayaoblastallsites", "RU-tulskayaoblastallsites"]
	assert not any("already a region" in n for n in rg.notes)


def test_a_line_of_a_folded_region_the_retention_keeps_has_one_provenance_entry():
	"""The results run of 2026-12-21: a line of a region that left the output and that a used complete list has nowhere
	is not in the country list, so the retention keeps it under its old region for some days. Its provenance entry is
	the kept one only, not a second one as if a source of this run gave it (published.check_provenance)."""
	result, feed = great_britain()
	rg = regions.regroup(result, feed, config(), complete=[{"country": "GB", "source": "gb-ofcom", "lines": feed}])
	previous = [Network("GB-someoldsite", "Some old site", "GBR", 5, [TerrestrialTransponder(700000000), TerrestrialTransponder(626000000)])]
	nets, _, kept, _ = networks.retain(previous, rg.networks, TERRESTRIAL, {}, 3, date(2026, 12, 21), moved=rg.moved)
	assert [(k["network"], k["transponder"]) for k in kept] == [("GB-someoldsite", "700 MHz")]
	entries = provenance.networks(result, nets, kept, rg)
	assert Counter((e["name"], e["transponder"]) for e in entries) == Counter((n.name, t.label()) for n in nets for t in n.transponders)
	assert [(e["sources"], e.get("kept_days")) for e in entries if e["network"] == "GB-someoldsite"] == [([], 1)]
