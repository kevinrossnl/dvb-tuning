"""Lesotho: the sites of Lesotho Television that are on air, entered by hand (curated/terrestrial/ls-channel-plan.json,
dvbgen/official/parsers/_nationalplan.py)."""
import json
from collections import Counter

from dvbgen.official import channelplan, guard, registry
from dvbgen.official.parsers import terrestrial_ls_lca

from test_bg_vivacom import areas, run, text
from test_bg_vivacom import test_the_feed_is_the_plan as the_feed_is_the_plan
from test_bg_vivacom import test_what_is_not_the_plan_is_refused as what_is_not_the_plan_is_refused

SCAN = "Lesotho: all possible channels"
ON_AIR = {"Berea Plateau": [538], "Teyateyaneng": [658], "Leribe (Chafo)": [690], "Quthing (Sheep Stud)": [666], "Mafeteng": [650],
	"Lebelonyane": [562], "Mokhotlong": [538], "Thaba Tseka": [674], "Thaba Tseka Town": [674], "Qacha's Nek": [770]}


def test_the_sites_that_are_on_air_and_a_scan_list():
	"""Eleven of the twenty rows are "ON AIR", Mafeteng is there twice. The scan list goes up to channel 58, the highest one of the licence."""
	assert areas(terrestrial_ls_lca) == {**ON_AIR, SCAN: list(range(474, 771, 8))}
	lines = terrestrial_ls_lca.parse(text(terrestrial_ls_lca), Counter())
	assert all(l.values == {"centre_frequency": l.frequency * 1000, "bandwidth": 0} for l in lines)


def test_a_site_that_is_not_on_air_is_no_region():
	names = {a["name"] for a in json.loads(text(terrestrial_ls_lca))["areas"]}
	assert not names & {"Ratjomose", "Qholaque", "Ha Ponoane", "Thaba Putsoa", "Pela Tsoeu", "Mohale's Hoek", "Mants'oyane", "Semongkong", "Katse", "Koeneng"}


def test_the_regions(tmp_path, monkeypatch):
	"""The scan list is the list of the whole country and the first. 770 MHz stays: no limit of the broadcasting band is known for Lesotho."""
	got, _ = run(tmp_path, monkeypatch, modules=[terrestrial_ls_lca])
	assert next(iter(got)) == SCAN and got == {**ON_AIR, SCAN: list(range(474, 771, 8))}
	ids = {channelplan.plain(r["name"]): r["id"] for r in json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]}
	assert ids[SCAN] == "ls:possible" and "ls:in-use" not in ids.values()


def test_the_file_and_the_feed():
	the_feed_is_the_plan(terrestrial_ls_lca)
	what_is_not_the_plan_is_refused(terrestrial_ls_lca)
	feed = terrestrial_ls_lca.FEED
	assert feed in registry.MAINTAINERS and not feed.complete and feed.feed in guard.read_baseline(guard.BASELINE)
