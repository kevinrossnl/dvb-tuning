"""The channel plans kept by hand (dvbgen/official/parsers/_nationalplan.py): the channels that are only planned."""
import json
from collections import Counter

import pytest

from dvbgen.official import feeds, registry
from dvbgen.official.common import Stats
from dvbgen.official.parsers import _nationalplan

NOTE = "still to be assigned"


def plan(*areas, **more):
	return json.dumps({"format": 1, "country": "BE", "system": None, "planned_note": NOTE, "areas": list(areas), **more})


def test_planned_channels_are_for_the_feed_and_not_for_the_lists():
	stats = Stats()
	lines = _nationalplan.parse(plan({"name": "Ostend", "area": "West", "channels": [30], "planned": [21, 22]}, {"name": "Ghent", "channels": [], "planned": [40]}), stats, "BE")
	assert [(line.name, line.frequency, line.status) for line in lines] == [("Ostend", 546000, None)]
	assert [(line.name, line.area, line.frequency, line.status, line.note) for line in stats.rest] == [
		("Ostend", "West", 474000, "planned", NOTE), ("Ostend", "West", 482000, "planned", NOTE), ("Ghent", None, 626000, "planned", NOTE)]
	assert stats["channels"] == 1 and stats["planned channels"] == 3
	assert feeds.rest_of(registry.BY_NAME["be-rtbf"], lines, stats) == sorted(stats.rest, key=lambda line: line.key())


def test_a_caller_that_only_counts_gets_the_same_lines():
	text = plan({"name": "Ostend", "channels": [30], "planned": [21]})
	assert _nationalplan.parse(text, Counter(), "BE") == _nationalplan.parse(text, Stats(), "BE")


@pytest.mark.parametrize("area", [{"channels": []}, {"channels": [], "planned": []}, {"channels": [30], "planned": [30]},
	{"channels": [30], "planned": [21, 21]}, {"channels": [30], "planned": [99]}])
def test_what_can_not_be_right_is_refused(area):
	with pytest.raises(ValueError):
		_nationalplan.parse(plan({"name": "Ostend", **area}), Stats(), "BE")


def test_planned_channels_need_the_reason():
	with pytest.raises(ValueError, match="planned_note"):
		_nationalplan.parse(plan({"name": "Ostend", "channels": [30], "planned": [21]}, planned_note=None), Stats(), "BE")


def test_an_area_can_have_the_system_of_some_channels():
	lines = _nationalplan.parse(plan({"name": "Ostend", "channels": [30, 31, 32], "systems": {"DVB-T": [30], "DVB-T2": [32]}}, {"name": "Ghent", "channels": [30]}), Stats(), "BE")
	assert [(line.name, line.frequency, line.values.get("system")) for line in lines] == [
		("Ostend", 546000, 0), ("Ostend", 554000, None), ("Ostend", 562000, 1), ("Ghent", 546000, None)]


@pytest.mark.parametrize("systems", [{"DVB-T": [21]}, {"DVB-T": [30], "DVB-T2": [30]}, {"DVB-S": [30]}, {"DVB-T": [30, 30]}])
def test_a_system_is_for_a_channel_of_the_area(systems):
	with pytest.raises(ValueError, match="systems"):
		_nationalplan.parse(plan({"name": "Ostend", "channels": [30], "systems": systems}), Stats(), "BE")
