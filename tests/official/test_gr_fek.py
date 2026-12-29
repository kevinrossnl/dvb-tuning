"""Greece: the frequency map (the rest of the tests: test_bg_vivacom.py)."""
import json
from collections import Counter

from dvbgen.official.parsers import terrestrial_gr_fek

from test_bg_vivacom import GREECE, ROOT, areas, region, run, text


def test_greece_has_the_areas_of_the_frequency_map_without_a_system():
	"""Seven channels per area, eight in Attica and nine in Evros. DVB-T2 is allowed since 2026, so the system is not stated (a scan tries both)."""
	assert areas(terrestrial_gr_fek) == GREECE and len(GREECE) == 31
	assert {len(mhz) for name, mhz in GREECE.items() if name not in ("Athens", "Evros")} == {7}
	lines = terrestrial_gr_fek.parse(text(terrestrial_gr_fek), Counter())
	assert all(l.values == {"centre_frequency": l.frequency * 1000, "bandwidth": 0} for l in lines)
	official = {a["name"]: a["official"] for a in json.loads(text(terrestrial_gr_fek))["areas"]}
	assert official["Athens"] == "ATTIKI (SFN-1) - ATHINA (SFN-2)" and official["Chalkidiki"] == "XALKIDIKI" and all(official.values())


def test_athens_and_thessaloniki_keep_their_names_and_lose_the_channels_of_a_neighbour(tmp_path, monkeypatch):
	"""The regions of the open lists get the channels of the plan. 666 MHz (channel 45) is in use in Corinth, not in Athens, and 610 MHz (38) in
	Chalkidiki, not in Thessaloniki. The list of oe-alliance with every channel is the country list, no second one."""
	got, report = run(tmp_path, monkeypatch, region("Athens", "GRC", 474, 482, 522, 530, 666),
		region("Thessaloniki", "GRC", 498, 522, 546, 594, 610, 650), region("Greece (Europe DVB-T/T2)", "GRC", *range(474, 691, 8)))
	assert got["Athens"] == GREECE["Athens"] and got["Thessaloniki"] == GREECE["Thessaloniki"]
	assert 'system="0"' not in (tmp_path / "out.xml").read_text(encoding="utf-8").split('name="Athens (Europe DVB-T)"')[1].split("</terrestrial>")[0]
	assert got["Greece: channels in use"] == list(range(474, 691, 8))
	assert {n for n in got if "Greece" in n and not n.endswith(", all sites")} == {"Greece: channels in use"}
	assert all(f"| {name} | {mhz} MHz | channel not in use in this area (channels of GR since 2020-05-07) | dtv-scan-tables |" in report
		for name, mhz in (("Athens (GR-athens)", 666), ("Thessaloniki (GR-thessaloniki)", 610)))
	ids = json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]
	assert {"GR-athens", "GR-thessaloniki"} <= {e["key"] for e in ids}
