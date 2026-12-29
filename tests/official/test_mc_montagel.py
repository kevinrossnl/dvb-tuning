"""Monaco: the two multiplexes of Mont Agel, from a post on a forum, entered by hand (curated/terrestrial/mc-channel-plan.json)."""
from collections import Counter

from dvbgen.official import guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_mc_montagel as mc

from test_bg_vivacom import ROOT, run, text


def test_channels_30_and_35_with_dvb_t():
	lines = mc.parse(text(mc), Counter())
	assert [(line.name, line.values) for line in lines] == [("Monaco", {"centre_frequency": hz, "bandwidth": 0, "system": 0}) for hz in (546000000, 586000000)]
	_, fed = network_feed.read(str(ROOT / "inputs" / "feeds" / mc.FEED.feed))
	assert [(line.network, line.values) for line in fed] == [(line.network, line.values) for line in lines]


def test_the_country_has_one_list(tmp_path, monkeypatch):
	assert run(tmp_path, monkeypatch, modules=[mc])[0] == {"Monaco: channels in use": [546, 586]}


def test_it_is_never_fetched_and_not_complete():
	assert mc.FEED in registry.MAINTAINERS and not mc.FEED.complete and mc.FEED.feed in guard.read_baseline(guard.BASELINE)


def test_it_says_that_it_is_not_from_the_operator():
	assert "unofficial" in mc.FEED.attribution and mc.FEED.basis is None
