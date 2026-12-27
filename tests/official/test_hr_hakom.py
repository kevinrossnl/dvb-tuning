"""Croatia: the channel plan kept by hand (curated/terrestrial/hr-channel-plan.json) and its feed
(dvbgen/official/parsers/terrestrial_hr_hakom.py)."""
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen.official import network_feed, registry
from dvbgen.official.parsers import terrestrial_hr_hakom as hr_hakom

ROOT = Path(__file__).resolve().parents[2]
PLAN = (ROOT / hr_hakom.FILE).read_text(encoding="utf-8")
M1 = [36, 39, 25, 25, 28, 30, 21, 33, 21]  # D1 .. D9
M2 = [44, 43, 34, 40, 23, 46, 22, 23, 22]


def test_two_multiplexes_in_each_of_the_nine_regions_and_the_two_local_ones():
	stats = Counter()
	lines = hr_hakom.parse(PLAN, stats)
	assert stats == {"lines of M1": 9, "lines of M2": 9, "lines of local": 2}
	channels = [(l.frequency // 1000 - 306) // 8 for l in lines]
	assert channels[0:18:2] == M1 and channels[1:18:2] == M2 and channels[18:] == [22, 43]
	assert len({l.network for l in lines}) == 11 and all(l.values["system"] == 1 and l.values["bandwidth"] == 0 for l in lines)
	assert (lines[0].network, lines[0].name) == ("HR-d1osijek", "D1 Osijek")
	# channel 43 is another network than channel 22, known at one site only: a region of its own, "Zagreb local" stays as it was
	assert [(l.network, l.name) for l in lines[18:]] == [("HR-zagreblocal", "Zagreb local"), ("HR-svetanedeljalocal", "Sveta Nedelja local")]


def test_the_feed_is_the_plan():
	"""inputs/feeds/terrestrial/hr-hakom.json is written from the plan (the command in the docs), dated by its check."""
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / hr_hakom.FEED.feed))
	key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, hr_hakom.parse(PLAN, Counter())))
	checked = json.loads(PLAN)["checked"]
	assert date.fromisoformat(checked) and header["source_fetched"][:10] == checked and header["source"] == "hr-hakom"


def test_it_is_never_fetched_and_not_complete():
	assert hr_hakom.FEED in registry.MAINTAINERS and hr_hakom.FEED not in registry.WORKFLOW and not hr_hakom.FEED.complete


@pytest.mark.parametrize("change", ["x", "{}", PLAN.replace('"M1": 36', '"M1": 90'), PLAN.replace('"country": "HR"', '"country": "SI"')],
	ids=["no json", "other json", "no channel", "other country"])
def test_what_is_not_the_plan_is_refused(change):
	with pytest.raises(ValueError):
		hr_hakom.parse(change, Counter())
