"""Terrestrial regions per country (dvbgen/regions.py): a country list, area lists and the main stations for the
countries with an official feed; the other sites of a feed are folded into their area and the country list. Site and
area names are invented or taken from the public source lists."""
import json
import os
from collections import Counter
from datetime import date

import pytest

from dvbgen import __main__ as cli
from dvbgen import network_report, networks, provenance, regions
from dvbgen.formats import networkxml
from dvbgen.combine import Config
from dvbgen.model import TERRESTRIAL, Network, Observation, TerrestrialTransponder
from dvbgen.official import network_feed
from dvbgen.official.parsers import terrestrial_de_dvbt2hd, terrestrial_nl_rdi, terrestrial_se_teracom

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "cables-terrestrial")
CONFIG = {"format": 1, "about": "test", "limit": 60, "main": [], "relay": [], "areas": {}, "countries": {
	"SE": {"fold": True, "main_channels": None, "areas": "feed"},
	"GB": {"fold": True, "main_channels": 6, "areas": None},
	"FI": {"fold": True, "main_channels": 7, "areas": "map"},
	"ES": {"fold": False, "main_channels": None, "areas": None}}}


def config(**changes):
	c = json.loads(json.dumps(CONFIG))
	c.update(changes)
	return regions.check(c)


def obs(source, key, mhz, i=0, **values):
	return Observation(source, 0, key, TerrestrialTransponder(int(mhz * 1000000), **values), index=i, delivery=TERRESTRIAL,
		network=key)


def line(cc, name, mhz, area=None):
	return network_feed.make_line(TERRESTRIAL, cc, name, {"centre_frequency": int(mhz * 1000000), "bandwidth": 0}, area=area)


def result_of(observations):
	weights = Counter({o.source: 1.0 for o in observations})
	return networks.combine(observations, TERRESTRIAL, Config(weights=dict(weights)))


def sweden():
	"""Invented frequencies, site names of the Teracom pages: the feed has one channel at Stockholm/Nacka (490 MHz), a
	second source five more there that no other site has (530 ... 594 MHz); two small sites in the same county and one
	site of another county. The mechanism, not the Swedish network: a channel only one site has is not lost when its
	site is folded."""
	found = [obs("se-teracom", "SE-stockholmnacka", 490)]
	found += [obs("dtv-scan-tables", "SE-stockholmnacka", f, i) for i, f in enumerate((490, 530, 546, 562, 578, 594))]
	found += [obs("se-teracom", "SE-norrtalje", 506), obs("se-teracom", "SE-sodertalje", 522),
		obs("se-teracom", "SE-halmstadhamnen", 474)]
	feed = [line("SE", "Stockholm/Nacka", 490, "Stockholms län"), line("SE", "Norrtälje", 506, "Stockholms län"),
		line("SE", "Södertälje", 522, "Stockholms län"), line("SE", "Halmstad/Hamnen", 474, "Hallands län")]
	return result_of(found), feed


def by_key(nets):
	return {n.key: n for n in nets}


def mhz(net):
	return sorted(t.centre_frequency / 1000000 for t in net.transponders)


# --- the feed field "area" ---

def test_a_feed_line_carries_its_area_and_schema_2_feeds_are_still_read():
	lines = [line("SE", "Halmstad/Hamnen", 474, "Hallands län"), line("SE", "Kiruna", 482)]
	text = network_feed.dumps(lines, "se-teracom", TERRESTRIAL, "2026-12-18")
	header, back = network_feed.loads(text)
	assert header["schema_version"] == network_feed.SCHEMA_VERSION == 3
	assert [(l.network, l.area) for l in back] == [("SE-halmstadhamnen", "Hallands län"), ("SE-kiruna", None)]
	old = text.replace('"schema_version": 3', '"schema_version": 2').replace(', "area": "Hallands län"', "")
	assert [l.area for l in network_feed.loads(old)[1]] == [None, None]
	with pytest.raises(network_feed.FeedError, match="area"):  # schema 2 has no area
		network_feed.loads(text.replace('"schema_version": 3', '"schema_version": 2'))
	with pytest.raises(network_feed.FeedError, match="area"):
		network_feed.loads(text.replace('"area": "Hallands län"', '"area": ""'))


def test_the_parsers_give_the_area_the_source_has():
	files = {n: os.path.join(DATA, "teracom", n) for n in sorted(os.listdir(os.path.join(DATA, "teracom")))}
	se = {l.network: l.area for l in terrestrial_se_teracom.parse(files, Counter())}
	assert se["SE-halmstadhamnen"] == "Hallands län" and se["SE-vasteraslillharad"] == "Västmanlands län"
	assert terrestrial_se_teracom.county("vastra-gotaland.html") == "Västra Götalands län"
	assert terrestrial_se_teracom.county("nytt-lan.html") == "Nytt Lan"  # a county page the table does not know yet
	with open(os.path.join(DATA, "dvbt2hd-sample.txt"), encoding="utf-8") as f:
		de = {l.network: l.area for l in terrestrial_de_dvbt2hd.parse(f.read(), Counter())}
	assert de["DE-stuttgartfrauenkopf"] == "Baden-Württemberg" and de["DE-untersberg"] == "Bayern"
	assert de["DE-bremen"] == "Bremen" and de["DE-helgoland"] == "Schleswig-Holstein"
	with open(os.path.join(DATA, "rdi-sample.txt"), "rb") as f:
		nl = terrestrial_nl_rdi.parse(f.read(), Counter())
	assert nl and all(l.area for l in nl)
	assert {l.area for l in nl} <= {"Groningen", "Friesland", "Drenthe", "Overijssel", "Flevoland", "Gelderland", "Utrecht",
		"Noord-Holland", "Zuid-Holland", "Zeeland", "Noord-Brabant", "Limburg"}


# --- regrouping ---

def test_an_area_list_is_the_union_of_the_output_lines_of_its_sites_not_only_the_feed_lines():
	"""A channel that only one site uses (and only another source gives) is not lost when the sites are folded."""
	result, feed = sweden()
	rg = regions.regroup(result, feed, config())
	nets = by_key(rg.networks)
	stockholm = nets["SE-stockholmslanallsites"]
	assert stockholm.name == "Sweden: Stockholms län, all sites" and stockholm.countrycode == "SWE"
	# the channels only one site has, from another source than the feed, are in its area list and in the country list
	assert {530, 546, 562, 578, 594} <= set(mhz(stockholm))
	assert mhz(stockholm) == [490, 506, 522, 530, 546, 562, 578, 594]
	assert mhz(nets["SE-hallandslanallsites"]) == [474]
	country = nets["SE-allchannelsinuse"]
	assert country.name == "Sweden: channels in use" and mhz(country) == [474, 490, 506, 522, 530, 546, 562, 578, 594]
	assert not {"SE-stockholmnacka", "SE-norrtalje", "SE-sodertalje", "SE-halmstadhamnen"} & set(nets)
	assert rg.moved["SE-stockholmnacka"] == ["SE-stockholmslanallsites", "SE-allchannelsinuse"]


def test_the_country_list_comes_first_in_its_country_then_the_areas():
	result, feed = sweden()
	extra = [obs("oe-alliance", "SE-gavle", 474), obs("oe-alliance", "DK-copenhagen", 482)]
	result = result_of([o for c in sweden()[0].clusters for o in c.observations] + extra)
	nets = regions.regroup(result, feed, config()).networks
	networks.unique_names(nets)
	nets.sort(key=networks.order_key)
	assert [n.name for n in nets if n.countrycode == "SWE"] == ["Sweden: channels in use",
		"Sweden: Hallands län, all sites", "Sweden: Stockholms län, all sites"]  # SE-gavle: no feed has it, in the country list


def test_main_stations_keep_their_region_relays_are_folded_overrides_win():
	found, feed = [], []
	for f in (474, 482, 490, 498, 506, 514):
		found.append(obs("gb-ofcom", "GB-winterhill", f))
		feed.append(line("GB", "Winter Hill", f))
	for name, chans in (("Aberbeeg", (626, 650, 674)), ("Darwen", (530, 546, 554))):
		for f in chans:
			found.append(obs("gb-ofcom", networks.network_key("GB", name), f))
			feed.append(line("GB", name, f))
	result = result_of(found)
	nets = by_key(regions.regroup(result, feed, config()).networks)
	assert set(nets) == {"GB-allchannelsinuse", "GB-winterhill"}  # no GB areas (no area in the source)
	assert len(nets["GB-allchannelsinuse"].transponders) == 12
	nets = by_key(regions.regroup(result, feed, config(main=["GB-darwen"], relay=["GB-winterhill"])).networks)
	assert set(nets) == {"GB-allchannelsinuse", "GB-darwen"}


def test_a_country_that_is_not_folded_only_gets_its_country_list():
	found = [obs("es-mtdfp", "ES-madrid", 562), obs("es-mtdfp", "ES-acoruna", 482), obs("es-mtdfp", "ES-acoruna", 586)]
	feed = [line("ES", "Madrid", 562), line("ES", "A Coruña", 482), line("ES", "A Coruña", 586)]
	nets = by_key(regions.regroup(result_of(found), feed, config()).networks)
	assert set(nets) == {"ES-madrid", "ES-acoruna", "ES-allchannelsinuse"}
	assert mhz(nets["ES-allchannelsinuse"]) == [482, 562, 586]


def test_a_country_without_settings_is_not_changed():
	found = [obs("pt-meo", "PT-portugal", 474)]
	rg = regions.regroup(result_of(found), [line("PT", "Portugal", 474)], config())
	assert [n.key for n in rg.networks] == ["PT-portugal"] and not rg.generated


def test_the_country_list_has_one_line_per_centre_frequency_offsets_included_and_auto_where_sites_differ():
	found = [obs("gb-ofcom", "GB-aberbeeg", 474.166, system=0, constellation=2),
		obs("gb-ofcom", "GB-darwen", 474.166, system=1, constellation=2),
		obs("gb-ofcom", "GB-crosby", 474, system=0, constellation=2)]
	feed = [line("GB", "Aberbeeg", 474.166), line("GB", "Darwen", 474.166), line("GB", "Crosby", 474)]
	country = by_key(regions.regroup(result_of(found), feed, config()).networks)["GB-allchannelsinuse"]
	assert [(t.centre_frequency, t.system, t.constellation) for t in country.transponders] == [
		(474000000, 0, 2), (474166000, -1, 2)]  # DVB-T and DVB-T2 on one frequency: DVB-T/T2


def test_every_feed_frequency_is_in_the_country_list_and_in_at_most_one_area_list():
	result, feed = sweden()
	rg = regions.regroup(result, feed, config())
	nets = by_key(rg.networks)
	country = set(mhz(nets["SE-allchannelsinuse"]))
	for l in feed:
		f = l.frequency / 1000
		assert f in country
		assert sum(1 for k, n in nets.items() if k.endswith("allsites") and l.network in rg.members[k] and f in mhz(n)) == 1


def test_sites_without_an_area_are_only_in_the_country_list_and_named_in_the_report():
	found = [obs("fi-traficom", "FI-kuopio", 498), obs("fi-traficom", "FI-salo", 506)]
	feed = [line("FI", "Kuopio", 498), line("FI", "Salo", 506)]
	rg = regions.regroup(result_of(found), feed, config(areas={"FI-salo": "Varsinais-Suomi"}))
	nets = by_key(rg.networks)
	assert set(nets) == {"FI-allchannelsinuse", "FI-varsinaissuomiallsites"}  # Suomi is part of the name of the area here
	assert rg.unmapped == {"FI": ["Kuopio"]}
	text = "\n".join(network_report.regions_per_country(rg, rg.networks, names_listed={"FI-kuopio"}))
	assert "Kuopio" in text and "FI-kuopio" in text  # no area, and still in names.json


def zones(**more):
	"""Two feeds of one country: large zones that keep their region, and the sites of a broadcaster in counties. North lies in the counties North and East."""
	found = [obs("plan", "SE-north", 474), obs("plan", "SE-north", 482, 1), obs("plan", "SE-south", 490), obs("sites", "SE-hill", 474), obs("sites", "SE-lake", 482)]
	feed = [line("SE", "North", 474), line("SE", "North", 482), line("SE", "South", 490), line("SE", "Hill", 474, "North"), line("SE", "Lake", 482, "East")]
	return regions.regroup(result_of(found), feed, config(main=["SE-north", "SE-south"], areas={"SE-north": ["North", "East"], "SE-south": ["South"]}, **more))


def test_a_region_that_is_an_area_itself_is_in_the_list_of_every_area_it_lies_in():
	rg = zones()
	nets = by_key(rg.networks)
	assert mhz(nets["SE-eastallsites"]) == [474, 482] and rg.members["SE-eastallsites"] == ["SE-lake", "SE-north"]
	assert mhz(nets["SE-north"]) == [474, 482] and rg.moved["SE-lake"] == ["SE-eastallsites", "SE-allchannelsinuse"]


def test_an_area_list_with_nothing_more_than_the_region_of_that_name_is_not_made():
	"""A site folded into it went to that region."""
	rg = zones()
	assert set(by_key(rg.networks)) == {"SE-allchannelsinuse", "SE-eastallsites", "SE-north", "SE-south"}
	assert rg.moved["SE-hill"] == ["SE-north", "SE-allchannelsinuse"]


def test_the_folded_sites_still_in_names_json_are_counted_with_a_few_examples_not_listed():
	"""The names stay in curated/terrestrial/names.json, but the report gives a count and at
	most LISTED_EXAMPLES of them on every run, no folded list (it became a report file named after its summary)."""
	found = [obs("fi-traficom", f"FI-site{i:02d}", 498) for i in range(12)]
	feed = [line("FI", f"Site{i:02d}", 498) for i in range(12)]
	rg = regions.regroup(result_of(found), feed, config(areas={f"FI-site{i:02d}": "Uusimaa" for i in range(12)}))
	text = "\n".join(network_report.regions_per_country(rg, rg.networks, names_listed={f"FI-site{i:02d}" for i in range(12)}))
	assert "- 12 folded sites are still in curated/terrestrial/names.json (kept, not used while they are folded), for example " \
		"Site00 (FI-site00), Site01 (FI-site01), Site02 (FI-site02), Site03 (FI-site03), Site04 (FI-site04) and 7 more." in text
	assert "FI-site05" not in text and "<summary>12 folded sites" not in text


def test_the_generated_names_give_their_key_back_when_the_file_is_read():
	result, feed = sweden()
	nets = regions.regroup(result, feed, config()).networks
	data = networks.write(TERRESTRIAL, nets).encode("utf-8")
	back = {n.name: n.key for n in networkxml.parse_terrestrial(data)}
	assert all(back[n.name] == n.key for n in nets)


def test_a_folded_region_leaves_at_once_without_losing_a_line():
	result, feed = sweden()
	rg = regions.regroup(result, feed, config())
	previous = [Network("SE-stockholmnacka", "Stockholm/Nacka", "SWE", 5,
		[TerrestrialTransponder(490000000), TerrestrialTransponder(530000000)]),
		Network("SE-closedsite", "Closed site", "SWE", 5, [TerrestrialTransponder(498000000)])]
	nets, state, kept, removed = networks.retain(previous, rg.networks, TERRESTRIAL, {}, 3, date(2026, 12, 18), moved=rg.moved)
	keys = {n.key for n in nets}
	assert "SE-stockholmnacka" not in keys and "SE-closedsite" in keys  # a site no feed has any more: normal retention
	assert [k["network"] for k in kept] == ["SE-closedsite"] and not removed
	# a line of the folded site that the area does not have stays under its old name, as before
	previous[0].transponders.append(TerrestrialTransponder(778000000))
	nets, state, kept, removed = networks.retain(previous, rg.networks, TERRESTRIAL, {}, 3, date(2026, 12, 18), moved=rg.moved)
	assert [n.key for n in nets if n.key == "SE-stockholmnacka"] and {k["transponder"] for k in kept} == {"778 MHz", "498 MHz"}


def test_the_provenance_has_one_entry_per_published_line_and_keeps_the_sites_inside():
	result, feed = sweden()
	rg = regions.regroup(result, feed, config())
	prov = provenance.networks(result, rg.networks, (), rg)
	# Exactly the lines of the output, under the names of the output; no entry of a folded site of its own
	lines = sorted((n.name, t.label()) for n in rg.networks for t in n.transponders)
	assert sorted((e["name"], e["transponder"]) for e in prov) == lines
	assert not any(e.get("in") for e in prov)
	folded = {"SE-stockholmnacka", "SE-norrtalje", "SE-sodertalje", "SE-halmstadhamnen"}
	assert not {e["network"] for e in prov} & folded
	area = [e for e in prov if e["network"] == "SE-stockholmslanallsites"]
	line = next(e for e in area if e["transponder"] == "490 MHz")
	assert len(area) == 8 and line["sources"] == ["dtv-scan-tables", "se-teracom"]
	assert line["from"] == ["SE-stockholmnacka"]
	# where the line came from: every site with its name and its own sources
	assert line["sites"] == [{"network": "SE-stockholmnacka", "name": "Stockholm/Nacka", "sources": ["dtv-scan-tables", "se-teracom"]}]
	country = [e for e in prov if e["network"] == "SE-allchannelsinuse"]
	assert {s["network"] for e in country for s in e["sites"]} >= folded
	assert all(e["from"] == [s["network"] for s in e["sites"]] for e in area + country)


def test_the_provenance_of_a_country_list_says_what_the_sources_of_a_site_disagree_on():
	feed = [line("SE", "A", 490, "Stockholms län"), line("SE", "B", 490, "Stockholms län")]
	result = result_of([obs("se-teracom", "SE-a", 490, system=1), obs("oe-alliance", "SE-a", 490, system=0), obs("se-teracom", "SE-b", 490, system=1)])
	rg = regions.regroup(result, feed, config())
	entry = next(e for e in provenance.networks(result, rg.networks, (), rg) if e["network"] == "SE-allchannelsinuse")
	votes = {s["network"]: s.get("votes") for s in entry["sites"]}
	assert votes["SE-b"] is None and {v["value"]: v["sources"] for v in votes["SE-a"]["system"]} == {"DVB-T2": ["se-teracom"], "DVB-T": ["oe-alliance"]}
	assert entry["disputed"] == []


def test_a_line_the_retention_keeps_in_a_country_or_area_list_has_one_provenance_entry():
	"""A line of an area list that its sources no longer give (a complete list made it unconfirmed) stays in that
	list through the retention; terrestrial-provenance.json has it once, with kept_days, not a second time without
	sources (the check of the published files refuses that)."""
	result, feed = sweden()
	rg = regions.regroup(result, feed, config())
	previous = [Network(n.key, n.name, n.countrycode, n.flags, list(n.transponders)) for n in rg.networks]
	area = next(n for n in previous if n.key == "SE-stockholmslanallsites")
	area.transponders.append(TerrestrialTransponder(610000000))
	nets, state, kept, removed = networks.retain(previous, rg.networks, TERRESTRIAL, {}, 3, date(2026, 12, 18), moved=rg.moved)
	assert [(k["network"], k["transponder"]) for k in kept] == [("SE-stockholmslanallsites", "610 MHz")]
	prov = provenance.networks(result, nets, kept, rg)
	lines = sorted((n.name, t.label()) for n in nets for t in n.transponders)
	assert sorted((e["name"], e["transponder"]) for e in prov) == lines
	entry = [e for e in prov if e["transponder"] == "610 MHz"]
	assert len(entry) == 1 and entry[0]["kept_days"] == 1 and entry[0]["sources"] == []
	assert all(e["sources"] or e.get("kept_days") for e in prov)


def test_the_report_counts_the_regions_per_country_and_warns_above_the_limit():
	result, feed = sweden()
	rg = regions.regroup(result, feed, config())
	many = rg.networks + [Network(f"DE-site{i}", f"Site {i}", "DEU", 5, [TerrestrialTransponder(474000000)]) for i in range(61)]
	text = "\n".join(network_report.regions_per_country(rg, many))
	assert "| Sweden (SE) | 3 | 1 | 2 | 0 | 4 | 0 |" in text
	assert "Germany (DE): 61 regions, more than 60" in text


def test_the_settings_file_is_checked():
	with open(os.path.join(os.path.dirname(__file__), "..", "..", "curated", "terrestrial", "regions.json"), encoding="utf-8") as f:
		c = regions.check(json.load(f))
	assert c["countries"]["GB"] == {"fold": True, "main_channels": 6, "areas": None}
	assert c["countries"]["ES"]["fold"] is False and c["countries"]["PT"]["fold"] is False
	for bad in ({"format": 2}, {"countries": {"gb": {}}}, {"countries": {"GB": {"fold": True, "main_channels": 0, "areas": None}}},
			{"countries": {"GB": {"fold": True, "main_channels": None, "areas": "guess"}}}, {"main": ["not a key"]},
			{"areas": {"FI-salo": ""}}, {"areas": {"FI-salo": []}}, {"areas": {"FI-salo": ["Uusimaa", ""]}}, {"areas": {"FI-salo": ["Uusimaa", "Uusimaa"]}}, {"limit": -1}):
		with pytest.raises(ValueError):
			config(**bad)


def test_command_networks_regroups_with_the_settings_file(tmp_path, monkeypatch):
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	src = tmp_path / "oe.xml"
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n'
		'\t<terrestrial name="Winter Hill (Europe DVB-T/T2)" flags="5" countrycode="GBR">\n'
		'\t\t<transponder centre_frequency="474000000" bandwidth="0" constellation="3" />\n\t</terrestrial>\n</locations>\n',
		encoding="utf-8")
	(tmp_path / "feeds" / "terrestrial").mkdir(parents=True)
	network_feed.write(str(tmp_path / "feeds" / "terrestrial" / "se-teracom.json"),
		[line("SE", "Halmstad/Hamnen", 474, "Hallands län"), line("SE", "Falkenberg/Ringsegård", 482, "Hallands län")],
		"se-teracom", TERRESTRIAL, "2026-12-18")
	settings = tmp_path / "regions.json"
	settings.write_text(json.dumps(CONFIG), encoding="utf-8")
	previous = tmp_path / "previous.xml"
	previous.write_text(networks.write(TERRESTRIAL, [Network("SE-halmstadhamnen", "Halmstad/Hamnen", "SWE", 5,
		[TerrestrialTransponder(474000000, bandwidth=0)])]), encoding="utf-8")
	out, report, prov = tmp_path / "terrestrial.xml", tmp_path / "README.md", tmp_path / "prov.json"
	assert cli.main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:oe-alliance={src}:1.5",
		"--feeds", str(tmp_path / "feeds"), "--regions", str(settings), "--previous", str(previous),
		"--out", str(out), "--report", str(report), "--provenance", str(prov)]) == 0
	names = [n.name for n in networkxml.read(str(out), TERRESTRIAL)]
	assert names == ["Winter Hill (Europe DVB-T/T2)", "Sweden: channels in use (Europe DVB-T)", "Sweden: Hallands län, all sites (Europe DVB-T)"]
	assert "### Terrestrial: regions per country" in report.read_text(encoding="utf-8")
	entries = json.loads(prov.read_text(encoding="utf-8"))
	sites = {s["network"] for e in entries for s in e.get("sites", [])}
	assert sites == {"SE-halmstadhamnen", "SE-falkenbergringsegard"} and not any(e.get("in") for e in entries)
	assert sorted(e["name"] for e in entries) == sorted(n.name for n in networkxml.read(str(out), TERRESTRIAL) for _ in n.transponders)
	# the previous Halmstad/Hamnen left at once: its line is in the area list
	assert not any(e.get("kept_days") for e in entries)


def test_changes_md_says_once_why_the_region_names_are_gone():
	result, feed = sweden()
	rg = regions.regroup(result, feed, config())
	previous = [Network("SE-stockholmnacka", "Stockholm/Nacka", "SWE", 5, [TerrestrialTransponder(490000000)])]
	note = regions.changes_note(rg, previous)
	assert note.startswith("**Regions per country.** 1 regions are no longer regions of their own") and "--force" in note
	assert regions.changes_note(rg, rg.networks) == ""  # the next run: nothing folded any more


def test_poland_folds_the_towns_per_voivodeship_also_the_towns_of_the_open_lists():
	"""Poland as AT, NL and SE (curated/terrestrial/regions.json); the regions follow
	the source, so a town of the UKE feed that oe-alliance has is folded like every other town into its voivodeship
	list and the country list. Frequencies invented; town and voivodeship names of the UKE list."""
	path = os.path.join(os.path.dirname(__file__), "..", "..", "curated", "terrestrial", "regions.json")
	settings = regions.read(path)
	with open(path, encoding="utf-8") as f:
		assert json.load(f)["countries"]["PL"] == {"fold": True, "main_channels": None, "areas": "feed"}
	found = [obs("oe-alliance", "PL-wroclaw", 506), obs("pl-uke", "PL-wroclaw", 506, 1),
		obs("pl-uke", "PL-bolewice", 554, 2), obs("pl-uke", "PL-ornontowice", 682, 3)]
	feed = [line("PL", "Wrocław", 506, "Dolnośląskie"), line("PL", "Bolewice", 554, "Wielkopolskie"),
		line("PL", "Ornontowice", 682, "Śląskie")]
	rg = regions.regroup(result_of(found), feed, settings)
	nets = by_key(rg.networks)
	assert not {"PL-wroclaw", "PL-bolewice", "PL-ornontowice"} & set(nets)
	area = networks.network_key("PL", regions.area_list_name("PL", "Wielkopolskie"))
	assert mhz(nets[area]) == [554] and rg.moved["PL-bolewice"][0] == area
	country = networks.network_key("PL", regions.country_list_name("PL"))
	assert mhz(nets[country]) == [506, 554, 682]


def ireland_twice():
	"""Invented frequencies, region names of the open lists: dtv-scan-tables names a main station by its site, oe-alliance
	as "<County> (Primary Tx), (<site>)" with the same channels; Dungarvan has other channels in the two lists."""
	found = [obs("dtv-scan-tables", "IE-threerock", 546, 0), obs("dtv-scan-tables", "IE-threerock", 570, 1),
		obs("oe-alliance", "IE-dublinprimarytxthreerock", 546, 2), obs("oe-alliance", "IE-dublinprimarytxthreerock", 570, 3),
		obs("oe-alliance", "IE-corkbantry", 570, 4), obs("dtv-scan-tables", "IE-dungarvan", 746, 5),
		obs("oe-alliance", "IE-waterfordprimarytxdungarvan", 562, 6)]
	return found


def test_a_region_of_the_same_channels_under_another_name_is_one_region():
	"""The setting "same" in curated/terrestrial/regions.json names a region that is the same as another (same site, the same channels; another open list's name): it leaves the output and
	its lines go to the other (moved, for the retention). Only when every channel it has is in the other; otherwise
	both stay and the report says why. Every other region of the output stays byte for byte the same."""
	se_feed = sweden()[1]
	found = ireland_twice()
	result = result_of(found + [obs(o.source, o.network, o.transponder.centre_frequency / 1e6, 100 + i)
		for i, o in enumerate(found_sweden())])
	feed = se_feed + [line("IE", "Three Rock", 546, "Dublin"), line("IE", "Three Rock", 570, "Dublin")]
	same = {"IE-dublinprimarytxthreerock": "IE-threerock", "IE-waterfordprimarytxdungarvan": "IE-dungarvan"}
	plain = regions.regroup(result, feed, config())
	merged = regions.regroup(result, feed, config(same=same))
	keys = set(by_key(merged.networks))
	assert "IE-threerock" in keys and "IE-dublinprimarytxthreerock" not in keys
	assert {"IE-dungarvan", "IE-waterfordprimarytxdungarvan", "IE-corkbantry"} <= keys  # other channels: both stay
	assert merged.moved["IE-dublinprimarytxthreerock"] == ["IE-threerock"]
	assert merged.same == {"IE-dublinprimarytxthreerock": "IE-threerock"}
	assert any("IE-waterfordprimarytxdungarvan" in n and "not the same channels" in n for n in merged.notes)
	assert mhz(by_key(merged.networks)["IE-threerock"]) == [546, 570]
	rest = [n for n in plain.networks if n.key != "IE-dublinprimarytxthreerock"]
	assert networkxml.format_terrestrial(merged.networks, created=date(2026, 12, 21)) == networkxml.format_terrestrial(rest, created=date(2026, 12, 21))
	assert "The same region once" in regions.changes_note(merged, plain.networks)
	assert regions.changes_note(plain, plain.networks) == ""
	text = "\n".join(network_report.regions_per_country(merged, merged.networks))
	assert "IE-dublinprimarytxthreerock" in text and "IE-threerock" in text
	for bad in ({"IE-a": "IE-a"}, {"IE-a": "IE-b", "IE-b": "IE-c"}, {"not a key": "IE-b"}):
		with pytest.raises(ValueError):
			config(same=bad)


def found_sweden():
	return [obs("se-teracom", "SE-stockholmnacka", 490), obs("se-teracom", "SE-norrtalje", 506),
		obs("dtv-scan-tables", "SE-halmstadhamnen", 474)]


def test_a_country_without_its_feed_waits_with_the_regions_it_had(tmp_path, monkeypatch):
	"""Without the feed the regions of the open lists came back at once, and the country list left after three days."""
	from datetime import date, timedelta

	import dvbgen.__main__ as cli
	from dvbgen.official import vote
	monkeypatch.setenv(vote.SETTING, "on")
	src, settings, feeds = tmp_path / "t.xml", tmp_path / "regions.json", tmp_path / "feeds"
	sites = "".join(f'\t<terrestrial name="{n}" flags="5" countrycode="{cc}">\n\t\t<transponder centre_frequency="{mhz}000000" bandwidth="0" />\n'
		"\t</terrestrial>\n" for n, cc, mhz in (("Oldtown", "SWE", 474), ("Gavle", "SWE", 482), ("Oslo", "NOR", 490)))
	src.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n{sites}</locations>\n', encoding="utf-8")
	settings.write_text(json.dumps(CONFIG), encoding="utf-8")

	def run(day, sweden_there=True):
		folder = tmp_path / f"feeds{day}"
		(folder / "terrestrial").mkdir(parents=True)
		for name, cc in [("se-teracom", "SE")] * sweden_there + [("dk-digst", "DK")]:
			network_feed.write(str(folder / "terrestrial" / f"{name}.json"), [line(cc, "Gävle", 482, "X län"), line(cc, "Boda", 498, "X län")], name,
				"terrestrial", "2026-12-18")
		out, before = tmp_path / f"{day}.xml", tmp_path / f"{day - 1}.xml"
		monkeypatch.setattr(cli, "date", type("Day", (date,), {"today": classmethod(lambda cls: date(2026, 12, 20) + timedelta(days=day))}))
		args = ["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={src}:1", "--feeds", str(folder),
			"--regions", str(settings), "--out", str(out), "--state-out", str(tmp_path / f"{day}.json"), "--report", str(tmp_path / f"{day}.md")]
		if day:
			args += ["--previous", str(before), "--state", str(tmp_path / f"{day - 1}.json")]
		assert cli.main(args) == 0
		return {n.name: mhz(n) for n in networks.read_output(str(out), "terrestrial") if n.countrycode != "DNK"}
	first = run(0)
	assert first["Sweden: channels in use"] == [474, 482, 498] and "Oldtown" not in first
	for day in range(1, 6):
		assert run(day, sweden_there=False) == first
	assert "SE: no official feed in this run, its regions stay as they were" in (tmp_path / "5.md").read_text(encoding="utf-8")
	assert run(6) == first
