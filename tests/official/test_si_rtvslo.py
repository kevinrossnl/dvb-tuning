"""Slovenia: the channels of multiplex A kept by hand (curated/terrestrial/si-channel-plan.json) and their feed
(dvbgen/official/parsers/terrestrial_si_rtvslo.py)."""
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen.official import network_feed, registry
from dvbgen.official.parsers import terrestrial_si_rtvslo as si_rtvslo

ROOT = Path(__file__).resolve().parents[2]
PLAN = (ROOT / si_rtvslo.FILE).read_text(encoding="utf-8")


def test_one_multiplex_in_three_areas_the_channel_of_the_main_transmitters_first():
	stats = Counter()
	lines = si_rtvslo.parse(PLAN, stats)
	assert stats == {"lines of main transmitters": 3, "lines of relays": 7}
	found = {}
	for line in lines:
		found.setdefault((line.network, line.name), []).append((line.frequency // 1000 - 306) // 8)
	assert found == {("SI-vzhod", "Slovenija vzhod"): [27, 32, 39], ("SI-center", "Slovenija center"): [32, 27, 39],
		("SI-zahod", "Slovenija zahod"): [27, 28, 29, 32]}
	assert all(l.values == {"centre_frequency": l.frequency * 1000, "bandwidth": 0, "system": 0} for l in lines)


def test_only_channels_of_the_transmitter_list_and_no_sites():
	"""Channels 26, 37 and 38 of an older open list are not channels of multiplex A; the file has channels and areas, no sites."""
	areas = json.loads(PLAN)["areas"]
	assert {c for a in areas for c in (a["main"], *a["relays"])} == {27, 28, 29, 32, 39}
	assert all(set(a) == {"area", "name", "main", "relays"} for a in areas)


def test_the_feed_is_the_plan():
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / si_rtvslo.FEED.feed))
	key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, si_rtvslo.parse(PLAN, Counter())))
	checked = json.loads(PLAN)["checked"]
	assert date.fromisoformat(checked) and header["source_fetched"][:10] == checked and header["source"] == "si-rtvslo"


def test_it_is_never_fetched_and_not_complete():
	assert si_rtvslo.FEED in registry.MAINTAINERS and si_rtvslo.FEED not in registry.WORKFLOW and not si_rtvslo.FEED.complete


@pytest.mark.parametrize("change", ["x", "{}", PLAN.replace('"main": 32', '"main": 90'), PLAN.replace('"country": "SI"', '"country": "HR"')],
	ids=["no json", "other json", "no channel", "other country"])
def test_what_is_not_the_plan_is_refused(change):
	with pytest.raises(ValueError):
		si_rtvslo.parse(change, Counter())
