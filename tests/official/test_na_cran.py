"""Namibia: the frequency channelling plan in the Government Gazette, per site, entered by hand
(curated/terrestrial/na-channel-plan.json, dvbgen/official/parsers/_nationalplan.py)."""
import json
from collections import Counter

from dvbgen.official import channelplan, guard, registry
from dvbgen.official.parsers import terrestrial_na_cran

from test_bg_vivacom import areas, region, run, text
from test_bg_vivacom import test_the_feed_is_the_plan as the_feed_is_the_plan
from test_bg_vivacom import test_what_is_not_the_plan_is_refused as what_is_not_the_plan_is_refused

COUNTRY_LIST = "Namibia: channels in use"
VHF = [178, 186, 194, 202, 210]


def test_namibia_has_8_mhz_channels_in_vhf_too():
	"""Channel 5 is 178 MHz there, 177.5 MHz with 7 MHz in Europe."""
	plan = channelplan.plan_of("NA")
	assert [plan.frequency(c) for c in range(5, 10)] == [mhz * 1000 for mhz in VHF] and plan.frequency(4) is None
	assert plan.frequency(21) == 474000 and plan.bandwidth(178000) == plan.bandwidth(474000) == channelplan.BANDWIDTH_8MHZ
	assert plan.channel(210000) == 9 and channelplan.plan_of("DE").frequency(5) == 177500


def test_the_sites_of_the_table():
	"""183 rows, two of them there twice (Klein Windhoek 530 MHz, Kongola 538 MHz): 181 channels at 68 sites."""
	got = areas(terrestrial_na_cran)
	assert len(got) == 68 and sum(map(len, got.values())) == 181
	assert got["Aminius"] == [210, 538] and got["Arendsnes"] == [202, 474, 482, 498, 530] and got["Klein Windhoek"] == [178, 530]
	assert got["Kongola"] == [474, 538, 554] and got["Katima Mulilo"] == [178, 490, 522, 586] and got["Gross Hertzog"] == [482, 498, 546, 562]
	assert got["Oshakati"] == [194, 482, 490] and got["Swakopmund"] == [210] and got["Tsumkwe"] == [186, 210] and got["Walvis Bay"] == [178]
	assert got["Rossing"] == [194, 474, 594] and got["Ur"] == [194, 546, 594] and got["Uis"] == [490, 506, 530, 594]
	assert sorted({m for mhz in got.values() for m in mhz}) == VHF + list(range(474, 595, 8))


def test_no_system_and_8_mhz():
	"""The plan does not say DVB-T or DVB-T2."""
	lines = terrestrial_na_cran.parse(text(terrestrial_na_cran), Counter())
	assert all(l.values == {"centre_frequency": l.frequency * 1000, "bandwidth": 0} for l in lines)


def test_the_regions(tmp_path, monkeypatch):
	"""At most 60 regions: a site with one channel is only in the country list, five towns excepted."""
	got, report = run(tmp_path, monkeypatch, modules=[terrestrial_na_cran])
	sites = areas(terrestrial_na_cran)
	assert got.pop(COUNTRY_LIST) == VHF + list(range(474, 595, 8))
	one = {"Gobabis", "Mariental", "Opuwo", "Swakopmund", "Walvis Bay"}
	assert got == {name: mhz for name, mhz in sites.items() if len(mhz) > 1 or name in one}
	assert len(got) + 1 == 60 and "more than 60" not in report


def test_a_region_of_an_open_list_goes_to_the_country_list(tmp_path, monkeypatch):
	got, _ = run(tmp_path, monkeypatch, region("Windhoek", "NAM", 474), modules=[terrestrial_na_cran])
	assert "Windhoek" not in got and 474 in got[COUNTRY_LIST]


def test_the_file_and_the_feed():
	the_feed_is_the_plan(terrestrial_na_cran)
	what_is_not_the_plan_is_refused(terrestrial_na_cran)
	feed = terrestrial_na_cran.FEED
	assert feed in registry.MAINTAINERS and not feed.complete and feed.feed in guard.read_baseline(guard.BASELINE)
	official = {a["name"]: a["official"] for a in json.loads(text(terrestrial_na_cran))["areas"] if "official" in a}
	assert official == {"Katima Mulilo": "Katima Mulio"}
