"""Åland: the two multiplexes of the page of Ålands Radio och TV (curated/terrestrial/ax-channel-plan.json,
dvbgen/official/parsers/terrestrial_ax_artv.py), the feed and the list it gives."""
import json
from collections import Counter

import pytest

from dvbgen import bandlimits
from dvbgen import networks as nw
from dvbgen.official import guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_ax_artv as artv

from test_bg_vivacom import ROOT, region

TEXT = (ROOT / artv.FILE).read_text(encoding="utf-8")
FEED = ROOT / "inputs" / "feeds" / artv.FEED.feed


def test_channels_25_and_28_with_dvb_t2():
	lines = artv.parse(TEXT, Counter())
	assert [(line.network, line.name, line.values) for line in lines] == [("AX-smedsbole", "Smedsböle",
		{"centre_frequency": mhz * 1000000, "bandwidth": 0, "system": 1}) for mhz in (506, 530)]


def test_the_country_has_one_list_without_the_old_dvb_t(tmp_path, monkeypatch):
	"""The open list still has channels 25 and 35 with DVB-T: 586 MHz leaves, 506 MHz is DVB-T2."""
	from dvbgen.__main__ import main
	monkeypatch.setenv("CABLES_TERRESTRIAL_FEEDS_VOTE", "on")
	feeds, src, out = tmp_path / "feeds", tmp_path / "src.xml", tmp_path / "out.xml"
	(feeds / "terrestrial").mkdir(parents=True)
	(feeds / artv.FEED.feed).write_bytes(FEED.read_bytes())
	src.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<locations>\n' + region("Smedsbole", "ALA", 506, 586) + region("Oslo", "NOR", 474)
		+ "</locations>\n", encoding="utf-8")
	assert main(["networks", "--delivery", "terrestrial", "--source", f"terrestrialxml:dtv-scan-tables={src}:1", "--feeds", str(feeds),
		"--out", str(out), "--report", str(tmp_path / "out.md"), "--regions", str(ROOT / "curated" / "terrestrial" / "regions.json"),
		"--region-ids", str(ROOT / "curated" / "terrestrial" / "region-ids.json"), "--regions-out", str(tmp_path / "terrestrial-regions.json"),
		"--band-limits", str(ROOT / bandlimits.PATH)]) == 0
	got = {n.name: [(t.centre_frequency // 1000000, t.system) for t in n.transponders] for n in nw.read_output(str(out), "terrestrial")}
	assert got.pop("Oslo") == [(474, 0)]
	assert got == {"Åland Islands: channels in use": [(506, 1), (530, 1)]}


def test_the_feed_is_the_plan_never_fetched_and_not_complete():
	header, lines = network_feed.read(str(FEED))
	key = lambda x: (x.network, x.name, x.frequency, sorted(x.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, artv.parse(TEXT, Counter()))) and header["source"] == "ax-artv"
	assert header["source_fetched"][:10] == json.loads(TEXT)["checked"]
	assert artv.FEED in registry.MAINTAINERS and not artv.FEED.complete and artv.FEED.feed in guard.read_baseline(guard.BASELINE)


@pytest.mark.parametrize("change", [{"country": "FI"}, {"channels": []}, {"channels": [99]}, {"system": "DVB-S"}])
def test_what_is_not_the_plan_is_refused(change):
	with pytest.raises(ValueError):
		artv.parse(json.dumps({**json.loads(TEXT), **change}), Counter())
