"""The delivery system in the lists of a whole country (dvbgen/list_systems.py): DVB-T or DVB-T2 only when an official
source or a receiver says so, else "DVB-T or T2". Frequencies and region names are invented."""
import json

import pytest

from dvbgen import __main__ as cli
from dvbgen import list_systems, networks, regions
from dvbgen.combine import Config
from dvbgen.formats import networkxml
from dvbgen.model import TERRESTRIAL, Network, Observation, TerrestrialTransponder
from dvbgen.official import channelplan, network_feed

SETTINGS = {"format": 1, "countries": {cc: {"fold": False, "main_channels": None, "areas": None} for cc in ("NL", "PT", "SI")}}
T_QAM64 = {"bandwidth": 0, "constellation": 2, "code_rate_hp": 1, "code_rate_lp": 1, "guard_interval": 1,
	"transmission_mode": 1, "hierarchy_information": 0, "system": 0}
T2_PLP1 = {"bandwidth": 0, "constellation": 4, "code_rate_hp": 1, "guard_interval": 5, "transmission_mode": 6, "system": 1, "plp_id": 1}


def tp(mhz, **values):
	return TerrestrialTransponder(int(mhz * 1000000), **values)


def obs(source, key, mhz, i=0, name=None, **values):
	return Observation(source, 0, name or key, tp(mhz, **values), index=i, delivery=TERRESTRIAL, network=key)


def feed_line(cc, name, mhz, **values):
	return network_feed.make_line(TERRESTRIAL, cc, name, {"centre_frequency": int(mhz * 1000000), "bandwidth": 0, **values})


def run(observations, feed=(), groups=None):
	"""The networks of one run: the vote, the country lists and the rule. -> ({key: Network}, List of a list_systems.apply)."""
	sources = {o.source for o in observations}
	result = networks.combine(observations, TERRESTRIAL, Config(weights={s: 1.0 for s in sources}, groups=groups or {}))
	regrouped = regions.regroup(result, list(feed), regions.check(SETTINGS))
	done = list_systems.apply(regrouped.networks, result, regrouped.members, feed)
	return {n.key: n for n in done.networks}, done


def test_a_system_only_the_open_lists_give_is_dvb_t_or_t2_in_the_scan_list_of_a_country():
	nets, _ = run([obs("dtv-scan-tables", "DK-allchannelsscanlist", 474, 0, **T_QAM64),
		obs("dtv-scan-tables", "DK-allchannelsscanlist", 482, 0, **T2_PLP1)])
	assert nets["DK-allchannelsscanlist"].transponders == [tp(474, bandwidth=0), tp(482, bandwidth=0), tp(482, **T2_PLP1)]


def test_a_dvb_t2_line_with_a_plp_stays_next_to_the_open_one_and_every_plp_does():
	key, plp2 = "AT-allchannelsscanlist", {**T2_PLP1, "plp_id": 2}
	nets, done = run([obs("dtv-scan-tables", key, 474, 0, **T2_PLP1), obs("dtv-scan-tables", key, 474, 1, **plp2),
		obs("dtv-scan-tables", key, 482, 2, **{**T2_PLP1, "plp_id": 0}), obs("dtv-scan-tables", key, 482, 3, **T2_PLP1),
		obs("dtv-scan-tables", key, 490, 4, bandwidth=0, plp_id=3), obs("dtv-scan-tables", key, 490, 5, **T_QAM64)])
	assert nets[key].transponders == [tp(474, bandwidth=0), tp(474, **T2_PLP1), tp(474, **plp2),
		tp(482, bandwidth=0), tp(482, **T2_PLP1), tp(490, bandwidth=0), tp(490, bandwidth=0, plp_id=3)]
	assert done.with_plp == {key: 3}


def test_a_plp_of_a_dvb_t_line_is_not_lost_either():
	"""An open list with DVB-T and a PLP: the system is open, the number stays for the DVB-T2 try."""
	nets, _ = run([obs("dtv-scan-tables", "SE-allchannelsscanlist", 506, 0, **{**T_QAM64, "plp_id": 1}),
		obs("dtv-scan-tables", "SE-allchannelsscanlist", 506, 1, bandwidth=0)])
	assert nets["SE-allchannelsscanlist"].transponders == [tp(506, bandwidth=0), tp(506, bandwidth=0, plp_id=1)]


def test_the_lines_of_one_frequency_go_through_the_file_as_enigma2_reads_it_and_through_every_format():
	from dvbgen.formats import dvbv5, enigma2, kaffeine, vdr
	nets, _ = run([obs("dtv-scan-tables", "AT-allchannelsscanlist", 474, **T2_PLP1)])
	net = nets["AT-allchannelsscanlist"]
	read = enigma2.read_terrestrials(networks.write(TERRESTRIAL, [net]))
	assert not read.problems
	assert [(t["centre_frequency"], t["system"], t["plp_id"]) for t in read.transponders[net.name]] == [(474000000, -1, 0), (474000000, 1, 1)]
	assert dvbv5.export_networks([net], TERRESTRIAL).popitem()[1].count("[CHANNEL]") == 3  # DVBT, DVBT2, DVBT2 with the PLP
	lines = [line for t in net.transponders for line in kaffeine.terrestrial_lines(t)[0]]
	assert [(line.split()[0], line.split()[-1]) for line in lines] == [("T", "AUTO"), ("T2", "0"), ("T2", "1")]
	assert vdr.terrestrial_systems(net.transponders[0]) == (0, 1)


def test_a_region_keeps_the_values_of_the_open_lists():
	nets, _ = run([obs("dtv-scan-tables", "DK-odense", 474, **T_QAM64), obs("dtv-scan-tables", "DK-aarhus", 482, **T2_PLP1)])
	assert nets["DK-odense"].transponders == [tp(474, **T_QAM64)] and nets["DK-aarhus"].transponders == [tp(482, **T2_PLP1)]


def test_a_region_of_a_country_that_is_changing_to_dvb_t2_has_no_system_of_the_open_lists():
	"""Greece: DVB-T2 is allowed, without a date per area. A receiver's lock keeps the system."""
	nets, _ = run([obs("dtv-scan-tables", "GR-example", 474, 0, **T_QAM64), obs("dtv-scan-tables", "GR-example", 482, 1, bandwidth=0)]
		+ [obs(f"{a}/box", "GR-example", 490, **T_QAM64) for a in ("one", "two")], groups={"one/box": "receivers", "two/box": "receivers"})
	assert nets["GR-example"].transponders == [tp(474, bandwidth=0), tp(482, bandwidth=0), tp(490, **T_QAM64)]


def test_the_country_list_keeps_a_system_of_the_official_feed_with_its_modes():
	feed = [feed_line("NL", "Example", 474, system=1), feed_line("NL", "Example", 482)]
	nets, _ = run([obs("nl-rdi", "NL-example", 474, 0, bandwidth=0, system=1), obs("nl-rdi", "NL-example", 482, 1, bandwidth=0),
		obs("dtv-scan-tables", "NL-other", 490, 0, **T_QAM64)], feed)
	assert nets["NL-allchannelsinuse"].transponders == [tp(474, bandwidth=0, system=1), tp(482, bandwidth=0), tp(490, bandwidth=0)]
	assert nets["NL-example"].transponders[0].system == 1


def test_a_feed_without_a_system_does_not_confirm_the_one_of_the_open_lists():
	feed = [feed_line("PT", "Monte", 474)]
	official = Observation("pt-meo", 0, "Monte", tp(474, **T_QAM64), delivery=TERRESTRIAL, network="PT-monte",
		unstated=tuple(k for k in T_QAM64 if k != "bandwidth"))
	nets, _ = run([official, obs("dtv-scan-tables", "PT-monte", 474, **T_QAM64)], feed)
	assert nets["PT-monte"].transponders == [tp(474, **T_QAM64)]
	assert nets["PT-allchannelsinuse"].transponders == [tp(474, bandwidth=0)]


def test_the_scan_list_keeps_the_system_the_official_source_gives_for_that_channel():
	feed = [feed_line("NL", "Example", 474, system=1), feed_line("NL", "Example", 482, system=1), feed_line("NL", "Small", 482, system=0)]
	scan = "NL-allchannelsscanlist"
	nets, _ = run([obs("nl-rdi", "NL-example", 474, bandwidth=0, system=1)]
		+ [obs("dtv-scan-tables", scan, f, i, bandwidth=0, system=1) for i, f in enumerate((474.166, 482, 490))], feed)
	# 474 (an offset of 166 kHz): DVB-T2 in the feed; 482: both systems in the feed; 490: not in the feed
	assert [(t.frequency, t.system) for t in nets[scan].transponders] == [(474166, 1), (482000, -1), (490000, -1)]


def test_a_receiver_with_a_lock_is_evidence():
	feed = [feed_line("SI", "Example", 474)]
	nets, _ = run([obs("si-rtvslo", "SI-example", 474, bandwidth=0)] + [obs(f"{a}/box", "SI-example", 490, **T_QAM64) for a in ("one", "two")],
		feed, groups={"one/box": "receivers", "two/box": "receivers"})
	assert nets["SI-allchannelsinuse"].transponders == [tp(474, bandwidth=0), tp(490, **T_QAM64)]


def test_double_lines_become_one_and_no_frequency_is_lost():
	key = "CH-allchannelsscanlist"
	found = [obs("dtv-scan-tables", key, 474, 0, **T_QAM64), obs("dtv-scan-tables", key, 474, 1, **T2_PLP1),
		obs("dtv-scan-tables", key, 482, 2, **T_QAM64), obs("dtv-scan-tables", key, 482, 3, **{**T_QAM64, "bandwidth": 1}),
		obs("dtv-scan-tables", key, 490, 4, bandwidth=0), obs("dtv-scan-tables", key, 490, 5, **T2_PLP1)]
	nets, done = run(found)
	# T and T2 on one frequency: one line; another bandwidth stays a line of its own; T2 PLP 1 stays
	assert nets[key].transponders == [tp(474, bandwidth=0), tp(474, **T2_PLP1), tp(482, bandwidth=0), tp(482, bandwidth=1), tp(490, bandwidth=0),
		tp(490, **T2_PLP1)]
	assert sum(len(x.before) for x in done.lines[key]) == 3


@pytest.mark.parametrize("key", ["BR-allchannelsscanlist", "CN-allchannelsscanlist", "JP-allchannelsscanlist"])
def test_countries_without_dvb_t_are_not_changed(key):
	nets, done = run([obs("dtv-scan-tables", key, 474, **T_QAM64)])
	assert nets[key].transponders == [tp(474, **T_QAM64)] and not done.lines


@pytest.mark.parametrize("key,national", [("BE-all", True), ("DK-allregions", True), ("LU-allchannelsscanlist", True),
	("FR-tnt", True), ("SE-allchannelsinuse", True), ("SE-hallandslanallsites", False), ("XX-default", False), ("CN-china", False),
	("BR-allregionsfrequencies", False), ("CH-geneva", False)])
def test_which_lists_are_lists_of_a_whole_country(key, national):
	assert list_systems.is_national(key) is national


def test_lines_of_the_previous_file_meet_the_new_ones_and_a_missing_one_has_no_unproven_system():
	key = "AT-allchannelsscanlist"
	nets, done = run([obs("dtv-scan-tables", key, 474, **T2_PLP1)])
	before = [Network(key, "x", "AUT", 5, [tp(474, **T2_PLP1), tp(482, **T_QAM64)]),
		Network("AT-region", "y", "AUT", 5, [tp(482, **T_QAM64)]),
		Network("PT-allchannelsinuse", "z", "PRT", 5, [tp(490, **T_QAM64)])]  # the feed is missing in this run: as it was
	after = {n.key: n for n in list_systems.previous(before, done)}
	assert after[key].transponders == [tp(474, **T2_PLP1), tp(482, bandwidth=0)]
	assert after["AT-region"] == before[1] and after["PT-allchannelsinuse"] == before[2]
	kept = networks.retain(list(after.values()), list(nets.values()), TERRESTRIAL)[2]
	assert [k["transponder"] for k in kept if k["network"] == key] == ["482 MHz"]
	assert before[0].transponders[0].system == 1  # the previous list itself is not changed: CHANGES.md compares with it


def test_a_previous_line_that_the_new_list_still_has_with_its_system_stays():
	feed = [feed_line("SI", "Example", 474, system=0)]
	_, done = run([obs("si-rtvslo", "SI-example", 474, bandwidth=0, system=0)]
		+ [obs(f"{a}/box", "SI-example", 490, **T2_PLP1) for a in ("one", "two")], feed, groups={"one/box": "receivers", "two/box": "receivers"})
	before = Network("SI-allchannelsinuse", "x", "SVN", 5, [tp(474, bandwidth=0, system=0), tp(490, **T2_PLP1)])
	assert list_systems.previous([before], done) == [before]


def write_feed(folder, lines):
	(folder / "terrestrial").mkdir(parents=True)
	network_feed.write(str(folder / "terrestrial" / "pt-meo.json"), lines, "pt-meo", TERRESTRIAL, "2026-12-18")


def test_command_networks_writes_one_provenance_entry_per_line_and_says_so_in_the_report(tmp_path, monkeypatch):
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	line = '\t\t<transponder centre_frequency="%d" bandwidth="0" constellation="2" system="%d" plp_id="%d" />\n'
	source = tmp_path / "oe.xml"
	source.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n'
		'\t<terrestrial name="Monte" flags="5" countrycode="PRT">\n' + line % (474000000, 0, 0) + "\t</terrestrial>\n"
		'\t<terrestrial name="Portugal: all possible channels" flags="5" countrycode="PRT">\n' + line % (474000000, 0, 0)
		+ line % (474000000, 1, 1) + "\t</terrestrial>\n</locations>\n", encoding="utf-8")
	write_feed(tmp_path / "feeds", [feed_line("PT", "Monte", 474)])
	settings, out, prov = tmp_path / "regions.json", tmp_path / "terrestrial.xml", tmp_path / "prov.json"
	settings.write_text(json.dumps(SETTINGS), encoding="utf-8")
	args = ["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={source}:1.5", "--feeds",
		str(tmp_path / "feeds"), "--regions", str(settings), "--out", str(out), "--provenance", str(prov)]
	assert cli.main([*args, "--report", str(tmp_path / "README.md")]) == 0
	nets = {channelplan.plain(n.name): n for n in networkxml.read(str(out), TERRESTRIAL)}
	assert nets["Monte"].transponders[0].system == 0
	for name in ("Portugal: channels in use", "Portugal: all possible channels"):
		stays = [tp(474, bandwidth=0, constellation=2, system=1, plp_id=1)] if name.endswith("possible channels") else []
		assert nets[name].transponders == [tp(474, bandwidth=0), *stays]
	entries = json.loads(prov.read_text(encoding="utf-8"))
	assert sorted((e["name"], e["transponder"]) for e in entries) == sorted((n.name, t.label()) for n in nets.values() for t in n.transponders)
	for e in entries:
		assert e["sources"] and ("system" in e["fields"]) == (e["name"] == "Monte (Europe DVB-T)" or e["transponder"].endswith("PLP 1"))
	report = (tmp_path / "README.md").read_text(encoding="utf-8")
	assert "### Terrestrial: DVB-T or DVB-T2 in the lists of a country" in report and "| Portugal (PT) | 2 | 2 | 1 |" in report
	# the next run, with this file as the previous one: nothing is missing, nothing changes
	previous, changes, state = tmp_path / "previous.xml", tmp_path / "changes.json", tmp_path / "state.json"
	previous.write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
	assert cli.main([*args, "--previous", str(previous), "--state-out", str(state), "--changes-json", str(changes),
		"--report", str(tmp_path / "second.md")]) == 0
	assert json.loads(state.read_text())["kept"] == [] and json.loads(changes.read_text())["networks"] == []
	assert networkxml.read(str(out), TERRESTRIAL) == networkxml.read(str(previous), TERRESTRIAL)


def test_what_is_new_says_one_new_line_next_to_the_plp_that_was_there():
	from dvbgen import network_changes
	key = "AT-allchannelsscanlist"
	nets, done = run([obs("dtv-scan-tables", key, 474, name="Austria", **T2_PLP1)])
	before = [Network(key, nets[key].name, "AUT", 5, [tp(474, **T2_PLP1)])]
	entry, = network_changes.compare(before, done.networks, TERRESTRIAL)
	assert (entry["new"], entry["removed"], entry["changed"]) == (["474 MHz"], [], [])
	assert network_changes.compare(done.networks, done.networks, TERRESTRIAL) == []
	kept = networks.retain(list_systems.previous(before, done), done.networks, TERRESTRIAL)[2]
	assert kept == []
