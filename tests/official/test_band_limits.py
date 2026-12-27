"""Terrestrial lines above the broadcasting band of their country (curated/terrestrial/band-limits.json,
dvbgen/bandlimits.py) leave through the normal retention unless an official feed of that country lists them."""
import json
import os

import pytest

from dvbgen import bandlimits, report_pages
from dvbgen import networks as nw
from dvbgen.official import common
from dvbgen.official import network_feed as feed

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
SITE = "Sundsvall S Stadsberget"
KEY = nw.network_key("SE", SITE)
EU_EEA = {"AT", "BE", "BG", "CY", "CZ", "DE", "DK", "EE", "ES", "FI", "FR", "GR", "HR", "HU", "IE", "IT", "LT", "LU", "LV",
	"MT", "NL", "PL", "PT", "RO", "SE", "SI", "SK", "IS", "LI", "NO"}


def region(name, country, mhz_list):
	rows = "".join(f'\t\t<transponder centre_frequency="{m * 1000000}" bandwidth="0" />\n' for m in mhz_list)
	return f'\t<terrestrial name="{name}" flags="5" countrycode="{country}">\n{rows}\t</terrestrial>\n'


def xml(*regions):
	return '<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n' + "".join(regions) + "</locations>\n"


def se_feed(folder, channels, network=KEY, name="se-teracom"):
	(folder / "terrestrial").mkdir(parents=True, exist_ok=True)
	lines = [feed.Line("terrestrial", network, SITE, common.terrestrial_values(channel=ch)) for ch in channels]
	feed.write(str(folder / "terrestrial" / f"{name}.json"), lines, name, "terrestrial", "2026-12-18",
		source_fetched="2026-12-18T04:00:00Z", attribution="Source: Teracom")


def run(tmp_path, source_xml, feeds=None, previous=None, limits=os.path.join(ROOT, bandlimits.PATH), days=3, tag="out"):
	from dvbgen.__main__ import main
	src = tmp_path / f"{tag}-src.xml"
	src.write_text(source_xml, encoding="utf-8")
	out, report = tmp_path / f"{tag}.xml", tmp_path / f"{tag}.md"
	args = ["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={src}:1", "--out", str(out),
		"--report", str(report), "--remove-after-days", str(days)]
	if limits:
		args += ["--band-limits", str(limits)]
	if feeds:
		args += ["--feeds", str(feeds)]
	if previous:
		prev = tmp_path / f"{tag}-previous.xml"
		prev.write_text(previous, encoding="utf-8")
		args += ["--previous", str(prev), "--state", str(tmp_path / "none.json")]
	pages = tmp_path / f"{tag}-pages"
	pages.mkdir()
	with report_pages.collecting(pages):
		assert main(args) == 0
		text = report.read_text() + "".join(report_pages.markdown(kind, code, parts) for (kind, code), parts in report_pages.pages().items())
	nets = nw.read_output(str(out), "terrestrial")
	return {n.name: [t.centre_frequency // 1000000 for t in n.transponders] for n in nets}, text


OVERSEAS = {"AU", "KE", "UG", "VN", "ZA"}  # each with the rule of its own country


def test_the_limits_file_gives_694_mhz_to_eu_eea_gb_and_ch_and_to_five_countries_of_their_own():
	limits = bandlimits.read(os.path.join(ROOT, bandlimits.PATH))
	assert set(limits) == EU_EEA | {"GB", "CH"} | OVERSEAS
	assert all(l.limit_mhz == 694 and l.since <= "2026-12-26" and l.url for l in limits.values())
	assert all("2017/899" in limits[cc].reference for cc in set(limits) - OVERSEAS) and all(limits[cc].group == cc for cc in OVERSEAS)
	assert "UA" not in limits and "RU" not in limits and "NZ" not in limits and "TH" not in limits


@pytest.mark.parametrize("cc, alpha3, old, stays", [
	("AU", "AUS", [697.5, 711.625, 809.5], [690.5, 543.5]), ("KE", "KEN", [851.968], [474, 602]), ("UG", "UGA", [714, 730], [474, 594]),
	("VN", "VNM", [698, 826], [578, 690]), ("ZA", "ZAF", [706, 738, 770], [610])])
def test_the_lines_mobile_networks_have_now_leave_and_the_others_stay(tmp_path, cc, alpha3, old, stays):
	rows = "".join(f'\t\t<transponder centre_frequency="{round(m * 1000000)}" bandwidth="0" />\n' for m in old + stays)
	source = xml(f'\t<terrestrial name="Place" flags="5" countrycode="{alpha3}">\n{rows}\t</terrestrial>\n')
	from dvbgen.__main__ import main
	src, out = tmp_path / "in.xml", tmp_path / "out.xml"
	src.write_text(source, encoding="utf-8")
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={src}:1", "--out", str(out),
		"--band-limits", os.path.join(ROOT, bandlimits.PATH)]) == 0
	(net,) = nw.read_output(str(out), "terrestrial")
	assert net.key == f"{cc}-place" and [t.centre_frequency for t in net.transponders] == sorted(round(m * 1000000) for m in stays)


def test_the_limits_file_is_checked():
	good = json.load(open(os.path.join(ROOT, bandlimits.PATH), encoding="utf-8"))
	for bad in ({**good, "format": 2}, {**good, "groups": [{**good["groups"][0], "countries": ["SE", "XQ"]}]},
			{**good, "groups": [{**good["groups"][0], "from": "30 June"}]},
			{**good, "groups": [good["groups"][0], {**good["groups"][0], "name": "again"}]},  # SE in two groups
			{**good, "countries": {"SE": {"limit_mhz": 694}}}):
		with pytest.raises(ValueError):
			bandlimits.parse(bad)
	# a maintainer can lift the limit of one country, or give it another one
	free = bandlimits.parse({**good, "countries": {"SE": {"limit_mhz": None, "from": "2022-06-30", "reference": "x", "url": ""},
		"UA": {"limit_mhz": 790, "from": "2020-01-01", "reference": "y", "url": ""}}})
	assert "SE" not in free and free["UA"].limit_mhz == 790


def test_a_line_above_694_mhz_that_only_an_open_list_has_is_left_out_and_reported(tmp_path):
	"""Acceptance: SE 682 MHz (official) and 706 MHz (only dtv-scan-tables): 706 is reported as above the
	broadcasting band of SE and is not in the output."""
	feeds = tmp_path / "feeds"
	se_feed(feeds, [47])  # 682 MHz
	got, report = run(tmp_path, xml(region(f"Sweden, {SITE}", "SWE", [682, 706, 754])), feeds)
	assert got == {f"Sweden, {SITE}": [682]}
	assert "### Terrestrial: above the broadcasting band (2)" in report
	assert f"| Sweden, {SITE} ({KEY}) | 706 MHz | above the broadcasting band of SE (694 MHz since 2022-06-30) | dtv-scan-tables |" in report
	assert "Above 694 MHz: SE 2." in report and "Decision (EU) 2017/899" in report


def test_without_the_limits_file_the_line_stays(tmp_path):
	got, report = run(tmp_path, xml(region(f"Sweden, {SITE}", "SWE", [682, 706])), limits=None)
	assert got == {f"Sweden, {SITE}": [682, 706]} and "above the broadcasting band" not in report


def test_a_line_of_the_previous_output_leaves_through_the_retention(tmp_path):
	"""Not at once: kept for REMOVE_AFTER_DAYS days like any line its sources no longer support, then removed."""
	previous = xml(region(f"Sweden, {SITE}", "SWE", [682, 706]))
	source = xml(region(f"Sweden, {SITE}", "SWE", [682, 706]))
	kept, report = run(tmp_path, source, previous=previous, days=3, tag="kept")
	assert kept == {f"Sweden, {SITE}": [682, 706]} and "| 706 MHz | day 1 of 3 | above the broadcasting band of SE" in report
	gone, report = run(tmp_path, source, previous=previous, days=1, tag="gone")
	assert gone == {f"Sweden, {SITE}": [682]} and "Removed in this run: 1." in report


def test_the_same_line_listed_by_an_official_feed_of_that_country_stays(tmp_path):
	feeds = tmp_path / "feeds"
	se_feed(feeds, [47, 50])  # 682 and 706 MHz
	got, report = run(tmp_path, xml(region(f"Sweden, {SITE}", "SWE", [682, 706])), feeds)
	assert got == {f"Sweden, {SITE}": [682, 706]}
	assert "Kept because an official feed of the country lists them: 1" in report and "(se-teracom)" in report


def test_a_feed_of_another_region_or_country_does_not_keep_the_line(tmp_path):
	feeds = tmp_path / "feeds"
	se_feed(feeds, [50], network=nw.network_key("SE", "Gavle"))  # 706 MHz, another site
	got, _ = run(tmp_path, xml(region(f"Sweden, {SITE}", "SWE", [682, 706])), feeds)
	assert got == {f"Sweden, {SITE}": [682]}
	feeds2 = tmp_path / "feeds2"
	se_feed(feeds2, [50], network=KEY, name="fi-traficom")  # a Finnish feed naming a Swedish region: not of that country
	got, _ = run(tmp_path, xml(region(f"Sweden, {SITE}", "SWE", [682, 706])), feeds2, tag="fi")
	assert got == {f"Sweden, {SITE}": [682]}


def test_a_country_without_a_limit_is_only_reported(tmp_path):
	got, report = run(tmp_path, xml(region("Ukraine, Kyiv", "UKR", [682, 706, 794]), region("Europe: all channels", "", [698])))
	assert got["Ukraine, Kyiv"] == [682, 706, 794] and [698] in got.values()
	assert "### Terrestrial: above the broadcasting band (0)" in report
	assert "reported only): 3 (UA 2, any country 1)" in report


def test_a_limit_applies_from_its_date():
	limits = {"SE": bandlimits.Limit("SE", 694, "2030-01-01", "a later plan")}
	from datetime import date
	from dvbgen.combine import Config
	from dvbgen.model import Observation, TerrestrialTransponder
	found = [Observation(source="dtv-scan-tables", position=0, satellite=SITE, delivery="terrestrial", network=KEY,
		transponder=TerrestrialTransponder(centre_frequency=m * 1000000)) for m in (682, 706)]
	result = nw.combine(found, "terrestrial", Config())
	got = bandlimits.apply(result, limits, today=date(2026, 12, 18))
	assert not got["dropped"] and sum(len(n.transponders) for n in result.networks) == 2
	got = bandlimits.apply(result, limits, today=date(2030, 1, 1))
	assert [d["transponder"] for d in got["dropped"]] == ["706 MHz"]
	assert [t.centre_frequency for n in result.networks for t in n.transponders] == [682000000]
	assert [c.reason for c in result.clusters if not c.included] == ["above the broadcasting band of SE (694 MHz, a later plan)"]


def in_use(tmp_path, **countries):
	"""The limits file of the repository with these channels in use."""
	good = json.load(open(os.path.join(ROOT, bandlimits.PATH), encoding="utf-8"))
	path = tmp_path / "limits.json"
	path.write_text(json.dumps({**good, "in_use": {cc: {"mhz": mhz, "from": "2020-01-01", "reference": "The regulator: a list", "url": ""}
		for cc, mhz in countries.items()}}))
	return path


def test_the_countries_with_the_channels_still_in_use():
	"""Bulgaria, Colombia and Greece: the channels of their plans (test_bg_vivacom.py, test_co_ane.py)."""
	assert {cc: u.mhz for cc, u in bandlimits.read(os.path.join(ROOT, bandlimits.PATH)).in_use.items() if not u.system} == {
		"AX": (506, 530), "BE": (642,), "BG": (514, 522, 538, 562, 578, 586, 602, 626, 634, 642, 666), "CH": (554, 578),
		"CO": tuple(389 + 6 * c for c in range(14, 51) if c != 37), "GR": tuple(range(474, 691, 8)), "LU": (522,)}


def test_the_countries_with_another_television_system():
	"""A DVB-T tuner receives nothing there, and terrestrial.xml has no value for their system."""
	from dvbgen.list_systems import OTHER_STANDARDS
	found = {cc: u for cc, u in bandlimits.read(os.path.join(ROOT, bandlimits.PATH)).in_use.items() if u.system}
	assert {cc: (u.system, u.mhz) for cc, u in found.items()} == {"BR": ("ISDB-T", ()), "CN": ("DTMB", ()), "HK": ("DTMB", ())}
	assert set(found) <= OTHER_STANDARDS and all(u.url and u.reference for u in found.values())


def test_the_lines_of_a_country_with_another_system_leave(tmp_path):
	source = xml(region("Brazil, All Regions. ISDB-T Frequencies", "BRA", [473, 479]), region("HongKong", "HKG", [482]),
		region("China (China DTMB)", "CHN", [474]), region(f"Sweden, {SITE}", "SWE", [482]))
	got, report = run(tmp_path, source)
	assert got == {f"Sweden, {SITE}": [482]}
	assert "### Terrestrial: channels no longer in use (4)" in report and "- HK: none, the television there is DTMB (since " in report
	assert "| HongKong (HK-hongkong), not in the list | 482 MHz | HK broadcasts in DTMB, which a DVB-T tuner can not receive | dtv-scan-tables |" in report


def test_a_line_of_an_open_list_on_a_channel_no_longer_in_use_is_left_out(tmp_path):
	"""Also in the scan list of the country, and a country without a channel left has no region any more."""
	source = xml(region("Belgium: all possible channels", "BEL", [482, 642, 666]), region("Geneva", "CHE", [570]),
		region(f"Sweden, {SITE}", "SWE", [482]))
	got, report = run(tmp_path, source, limits=in_use(tmp_path, BE=[642], CH=[]))
	assert got == {"Belgium: all possible channels": [642], f"Sweden, {SITE}": [482]}
	assert "### Terrestrial: channels no longer in use (3)" in report
	assert "| Belgium: all possible channels (BE-allchannelsscanlist) | 482 MHz | channel no longer in use in BE (since " in report
	assert "| Geneva (CH-geneva), not in the list | 570 MHz | channel no longer in use in CH (since " in report
	assert "BE: 642 MHz (since 2020-01-01, The regulator: a list)" in report and "CH: none (since" in report


def test_the_scan_list_leaves_when_an_official_feed_has_the_channel(tmp_path):
	"""The list of the whole country has it already: no second region with the same line."""
	feeds = tmp_path / "feeds"
	se_feed(feeds, [22])  # 482 MHz
	source = xml(region("Sweden: all possible channels", "SWE", [482, 490, 666]), region(f"Sweden, {SITE}", "SWE", [482]))
	limits = in_use(tmp_path, SE=[482, 490])
	got, _ = run(tmp_path, source, feeds, limits=limits)
	assert got == {"Sweden: all possible channels": [490], f"Sweden, {SITE}": [482]}
	got, _ = run(tmp_path, source, limits=limits, tag="without")
	assert got["Sweden: all possible channels"] == [482, 490]


def test_a_channel_of_another_region_is_not_in_use_here(tmp_path):
	"""The official feed gives the region: a channel in use elsewhere in the country is not one of this region. A region the
	feed does not give keeps it."""
	feeds = tmp_path / "feeds"
	se_feed(feeds, [22])  # 482 MHz
	source = xml(region(f"Sweden, {SITE}", "SWE", [482, 490]), region("Sweden, Elsewhere", "SWE", [490]))
	got, report = run(tmp_path, source, feeds, limits=in_use(tmp_path, SE=[482, 490]))
	assert got == {f"Sweden, {SITE}": [482], "Sweden, Elsewhere": [490]}
	assert "### Terrestrial: channels no longer in use (1)" in report


def test_a_line_on_a_channel_no_longer_in_use_leaves_through_the_retention(tmp_path):
	source = xml(region("Geneva", "CHE", [570]), region(f"Sweden, {SITE}", "SWE", [482]))
	limits = in_use(tmp_path, CH=[])
	kept, _ = run(tmp_path, source, previous=source, days=3, tag="kept", limits=limits)
	assert kept["Geneva"] == [570]
	gone, _ = run(tmp_path, source, previous=source, days=1, tag="gone", limits=limits)
	assert set(gone) == {f"Sweden, {SITE}"}


def test_a_receiver_or_a_feed_keeps_a_line_on_another_channel():
	"""Only what no more than the open lists say leaves: a lock of a receiver is newer than the list of channels."""
	from dvbgen.combine import Config
	from dvbgen.model import Observation, TerrestrialTransponder
	found = [Observation(source=s, position=0, satellite="Geneva", delivery="terrestrial", network="CH-geneva",
		transponder=TerrestrialTransponder(centre_frequency=m * 1000000)) for s, m in (("dtv-scan-tables", 570), ("ch-example", 554), ("dtv-scan-tables", 554))]
	result = nw.combine(found, "terrestrial", Config())
	limits = bandlimits.Limits(in_use={"CH": bandlimits.InUse("CH", (), "2019-06-03", "x")})
	got = bandlimits.apply(result, limits)
	assert [d["transponder"] for d in got["unused"]] == ["570 MHz"]
	assert [t.centre_frequency for n in result.networks for t in n.transponders] == [554000000]


def test_the_channels_in_use_are_checked():
	good = json.load(open(os.path.join(ROOT, bandlimits.PATH), encoding="utf-8"))
	entry = {"mhz": [642], "from": "2020-01-01", "reference": "x", "url": ""}
	for bad in ({"XQ": entry}, {"BE": {**entry, "mhz": 642}}, {"BE": {**entry, "mhz": ["642"]}}, {"BE": {**entry, "mhz": [9000]}},
			{"BE": {**entry, "from": "June"}}, {"BE": {**entry, "reference": " "}}, {"BE": {"mhz": [642]}}, [],
			{"HK": {**entry, "system": "DTMB"}}, {"HK": {**entry, "mhz": [], "system": " "}}, {"HK": {**entry, "mhz": [], "system": 1}}):
		with pytest.raises(ValueError):
			bandlimits.parse({**good, "in_use": bad})
	assert bandlimits.parse({k: v for k, v in good.items() if k != "in_use"}).in_use == {}


def test_the_results_run_passes_the_limits_file_for_terrestrial():
	text = open(os.path.join(ROOT, "scripts", "results", "compare.sh"), encoding="utf-8").read()
	assert '--band-limits "curated/$f/band-limits.json"' in text


def test_a_frequency_that_is_no_tv_channel_of_the_country_leaves_when_only_an_open_list_has_it(tmp_path):
	"""Not from a scan list, and not where the channel plan of the country is not known."""
	source = xml(region("Telecable", "ESP", [122, 178, 474]), region("Stiavnica", "SVK", [306, 482]),
		region("Taiwan: all channels, scan list", "TWN", [527]), region("Somewhere", "BRA", [477]))
	got, report = run(tmp_path, source, limits=in_use(tmp_path))
	assert got == {"Telecable": [178, 474], "Stiavnica": [482], "Taiwan: all channels, scan list": [527], "Somewhere": [477]}
	assert "### Terrestrial: no TV channel (2)" in report and "ES 1, SK 1." in report
	assert "| 306 MHz | no TV channel of SK has this frequency" in report


def test_a_feed_or_a_receiver_keeps_a_frequency_outside_the_channel_plan():
	from dvbgen.model import Observation, TerrestrialTransponder
	from dvbgen.combine import Config
	limits = bandlimits.Limits()
	for source, stays in (("dtv-scan-tables", False), ("fi-traficom", True)):
		line = Observation(source, 0, "Site", TerrestrialTransponder(470000000), delivery="terrestrial", network="FI-site")
		result = nw.combine([line], "terrestrial", Config(weights={source: 2.0}))
		bandlimits.apply(result, limits)
		assert [len(n.transponders) for n in result.networks] == ([1] if stays else [])
