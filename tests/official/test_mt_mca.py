"""Malta: the one free multiplex in the decision of the regulator of March 2023, entered by hand (curated/terrestrial/mt-channel-plan.json)."""
from collections import Counter

from dvbgen.official import guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_mt_mca as mt

from test_bg_vivacom import ROOT, run, text


def test_channel_43_with_dvb_t():
	lines = mt.parse(text(mt), Counter())
	assert [(line.name, line.values) for line in lines] == [("Malta", {"centre_frequency": 650000000, "bandwidth": 0, "system": 0})]
	_, fed = network_feed.read(str(ROOT / "inputs" / "feeds" / mt.FEED.feed))
	assert [(line.network, line.values) for line in fed] == [(line.network, line.values) for line in lines]


def test_the_country_has_one_list(tmp_path, monkeypatch):
	assert run(tmp_path, monkeypatch, modules=[mt])[0] == {"Malta: channels in use": [650]}


def test_it_is_never_fetched_and_not_complete():
	assert mt.FEED in registry.MAINTAINERS and not mt.FEED.complete and mt.FEED.feed in guard.read_baseline(guard.BASELINE)
