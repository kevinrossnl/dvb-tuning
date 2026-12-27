"""Cyprus: the DVB-T2 platform (the rest of the tests: test_bg_vivacom.py)."""
import json
from collections import Counter

import pytest

from dvbgen.official import channelplan
from dvbgen.official.parsers import terrestrial_cy_dvbt2

from test_bg_vivacom import ROOT, areas, run, text

SCAN = "Cyprus: all possible channels"
PRIVATE = "Cyprus: commercial channels"


def test_the_private_platform_with_dvb_t2_and_a_scan_list_without_a_system():
	"""The platform is not all there is, so the list of the whole country has every UHF channel."""
	assert areas(terrestrial_cy_dvbt2) == {PRIVATE: [586, 690], "Famagusta": [490, 514], SCAN: list(range(474, 691, 8))}
	for line in terrestrial_cy_dvbt2.parse(text(terrestrial_cy_dvbt2), Counter()):
		values = {"centre_frequency": line.frequency * 1000, "bandwidth": 0}
		assert line.values == (values if line.name == SCAN else {**values, "system": 1})


def test_the_scan_list_is_the_list_of_the_country_and_the_first(tmp_path, monkeypatch):
	"""No "all channels in use": the feed does not know them all. enigma2 takes the first region of a list for a tuner without a choice."""
	got, _ = run(tmp_path, monkeypatch)
	names = [n for n in got if n.startswith("Cyprus") or n == "Famagusta"]
	assert names == [SCAN, PRIVATE, "Famagusta"]
	assert got[SCAN] == list(range(474, 691, 8)) and got[PRIVATE] == [586, 690] and got["Famagusta"] == [490, 514]
	lines = (tmp_path / "out.xml").read_text(encoding="utf-8").split(f'name="{SCAN} (Europe DVB-T)"')[1].split("</terrestrial>")[0]
	assert " system=" not in lines
	ids = {channelplan.plain(r["name"]): r["id"] for r in json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]}
	assert ids[SCAN] == "cy:possible" and "cy:in-use" not in ids.values()


@pytest.mark.parametrize("scan", [[21], [48, 21], [21, 99], "all"])
def test_a_scan_list_that_is_no_range_of_channels_is_refused(scan):
	plan = json.loads(text(terrestrial_cy_dvbt2))
	with pytest.raises(ValueError):
		terrestrial_cy_dvbt2.parse(json.dumps({**plan, "scan_list": scan}), Counter())


def test_the_public_broadcaster_is_not_listed_apart():
	assert set(json.loads(text(terrestrial_cy_dvbt2))["sources"]) == {"channels", "channels 35 and 48"}
	assert "corporate.rik.cy" not in (ROOT / terrestrial_cy_dvbt2.FILE).read_text(encoding="utf-8")
