"""Belgium, Gibraltar, Kosovo, Luxembourg and Taiwan: the channels kept by hand, one list for the whole country
(curated/terrestrial/<cc>-channel-plan.json, dvbgen/official/parsers/_nationalplan.py), and their feeds. The tests of
all of them are here; test_gi_freeview.py, test_lu_ilr.py, test_tw_moda.py and test_xk_ratel.py have what is of one country only."""
import json
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

from dvbgen.official import guard, network_feed, registry
from dvbgen.official.parsers import terrestrial_be_rtbf, terrestrial_gi_freeview, terrestrial_lu_ilr, terrestrial_tw_moda, terrestrial_xk_ratel

ROOT = Path(__file__).resolve().parents[2]
PLANS = {"BE": terrestrial_be_rtbf, "GI": terrestrial_gi_freeview, "LU": terrestrial_lu_ilr, "TW": terrestrial_tw_moda, "XK": terrestrial_xk_ratel}
MODULES = pytest.mark.parametrize("module", PLANS.values(), ids=list(PLANS))


def text(module):
	return (ROOT / module.FILE).read_text(encoding="utf-8")


def mhz(module):
	return [line.frequency / 1000 for line in module.parse(text(module), Counter())]


def test_belgium_has_one_channel_with_dvb_t2():
	lines = terrestrial_be_rtbf.parse(text(terrestrial_be_rtbf), Counter())
	assert [(line.frequency, line.values) for line in lines] == [(642000, {"centre_frequency": 642000000, "bandwidth": 0, "system": 1})]


@MODULES
def test_the_feed_is_the_plan(module):
	header, lines = network_feed.read(str(ROOT / "inputs" / "feeds" / module.FEED.feed))
	key = lambda l: (l.network, l.name, l.frequency, sorted(l.values.items()))  # noqa: E731
	assert sorted(map(key, lines)) == sorted(map(key, module.parse(text(module), Counter())))
	checked = json.loads(text(module))["checked"]
	assert date.fromisoformat(checked) and header["source_fetched"][:10] == checked and header["source"] == module.FEED.name


@MODULES
def test_it_is_never_fetched_and_not_complete(module):
	assert module.FEED in registry.MAINTAINERS and module.FEED not in registry.WORKFLOW and not module.FEED.complete
	assert module.FEED.feed in guard.read_baseline(guard.BASELINE)


@MODULES
def test_the_country_has_one_list(module):
	"""Folded without main stations: only "<Country>: channels in use"."""
	settings = json.loads((ROOT / "curated" / "terrestrial" / "regions.json").read_text(encoding="utf-8"))["countries"]
	assert settings[module.COUNTRY] == {"fold": True, "main_channels": None, "areas": None}
	assert len({line.network for line in module.parse(text(module), Counter())}) == 1


@MODULES
def test_what_is_not_the_plan_is_refused(module):
	plan = json.loads(text(module))
	for bad in ("x", "{}", json.dumps({**plan, "country": "HR"}), json.dumps({**plan, "channels": []}),
			json.dumps({**plan, "channels": [99]}), json.dumps({**plan, "channels": plan["channels"][:1] * 2}),
			json.dumps({**plan, "system": "DVB-S"})):
		with pytest.raises(ValueError):
			module.parse(bad, Counter())
