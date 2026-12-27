"""Kosovo: the seven channels of the allotment plan of December 2024, entered by hand (curated/terrestrial/xk-channel-plan.json; the rest
of the tests: test_be_rtbf.py)."""
import json
from collections import Counter

from dvbgen import parts
from dvbgen.official import channelplan
from dvbgen.official.parsers import terrestrial_rs_ratel, terrestrial_xk_ratel

from test_be_rtbf import mhz, text
from test_bg_vivacom import run

# Table 2 of the plan (Official Gazette 103/2024, pages 439 and 440), the three rows
ROWS = [{"1": 21, "2": 31, "3": 46, "4": 48, "5": 44}, {"6": 47}, {"6": 37}]
CHANNELS = [21, 31, 37, 44, 46, 47, 48]
COUNTRY_LIST = "Kosovo: channels in use"


def test_the_channels_of_the_three_rows_with_dvb_t2():
	plan = json.loads(text(terrestrial_xk_ratel))
	assert [row["multiplexes"] for row in plan["rows"]] == ROWS and plan["channels"] == CHANNELS == sorted(c for r in ROWS for c in r.values())
	lines = terrestrial_xk_ratel.parse(text(terrestrial_xk_ratel), Counter())
	assert mhz(terrestrial_xk_ratel) == [474, 554, 602, 658, 674, 682, 690]
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0, "system": 1} for line in lines)


def test_the_country_has_its_own_list(tmp_path, monkeypatch):
	"""Next to Serbia, not in it: a list, a file and an ID of its own."""
	got, _ = run(tmp_path, monkeypatch, modules=[terrestrial_rs_ratel, terrestrial_xk_ratel])
	assert got[COUNTRY_LIST] == mhz(terrestrial_xk_ratel) and "Serbia: channels in use" in got
	ids = {channelplan.plain(r["name"]): r["id"] for r in json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]}
	assert ids[COUNTRY_LIST] == "xk:in-use"
	made = {p["code"]: p for p in parts.make_parts((tmp_path / "out.xml").read_text(encoding="utf-8"), "terrestrial")}
	assert (made["xk"]["alpha3"], made["xk"]["name"], made["xk"]["names"]) == ("XKX", "Kosovo", [f"{COUNTRY_LIST} (Europe DVB-T)"])
	assert not [n for n in made["rs"]["names"] if "Kosovo" in n]
