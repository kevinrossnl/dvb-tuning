"""ERT (GR): the HTML table of its transmitter sites (dvbgen/official/parsers/terrestrial_gr_ert.py), on a made-up page in the form of the source, and
how its sites go together with the areas of the frequency map (test_gr_fek.py)."""
import json
import re
from collections import Counter

import pytest

from dvbgen.official import guard, network_feed, registry
from dvbgen.official.common import NOT_UNDERSTOOD, Stats
from dvbgen.official.parsers import terrestrial_gr_ert as ert, terrestrial_gr_fek

from official_samples import data
from test_bg_vivacom import GREECE, ROOT, run

SAMPLES = {"gr-ert": "ert-sample.html"}


def page():
	return data("ert-sample.html", "r")


def sites(text):
	out = {}
	for line in ert.parse(text, Stats()):
		out.setdefault((line.name, line.area), []).append(line.frequency // 1000)
	return out


def test_a_site_has_the_channels_of_its_one_or_two_multiplexes():
	assert sites(page()) == {("Parnitha", "Attica"): [474, 530], ("Geraneia", "Attica"): [618, 658], ("Kythira", "Attica"): [626, 474], ("Ano Mera", "Cyclades"): [514],
		("Ios", "Cyclades"): [610], ("Plaka", "Evros"): [498, 554], ("Soufli", "Evros"): [562, 586], ("Profitis Ilias (Lesbos)", "Lesbos"): [618, 506],
		("Profitis Ilias (Dodecanese)", "Dodecanese"): [474], ("Vasilaki", "Arta"): [482], ("Aroi", "Achaea"): [498]}


def test_the_system_is_not_stated():
	assert all(line.values == {"centre_frequency": line.frequency * 1000, "bandwidth": 0} for line in ert.parse(page(), Counter()))


def test_a_channel_that_is_not_its_frequency_is_not_in_the_lists():
	"""Channel 30 is 546 MHz; the made-up row says 550."""
	stats = Stats()
	ert.parse(page(), stats)
	assert [(line.name, line.frequency // 1000, line.status, line.more["extra"]) for line in stats.rest] == [("Aroi", 550, "implausible", {"channel": 30})]


@pytest.mark.parametrize("greek, latin", [("ΧΟΡΤΙΑΤΗΣ", "Chortiatis"), ("ΛΑΥΡΙΟ", "Lavrio"), ("ΝΑΥΠΛΙΟ", "Nafplio"), ("ΛΕΥΚΙΜΗ", "Lefkimi"), ("ΡΟΥΣΣΟΠΟΥΛΙ", "Roussopouli"),
	("ΛΙΓΓΙΑΔΕΣ", "Lingiades"), ("ΞΑΝΘΗ", "Xanthi"), ("ΨΑΚΑ", "Psaka"), ("ΚΑΛΑΜΠΑΚΑ", "Kalampaka"), ("ΜΠΟΥΡΑ", "Boura"), ("ΒΑΘΥ (ΣΑΜΟΣ)", "Vathy (Samos)"), ("MONTE SMITH", "Monte Smith")])
def test_the_names_are_in_latin_letters(greek, latin):
	assert ert.latin(greek) == latin


@pytest.mark.parametrize("change", [lambda p: p.replace("ΚΑΝΑΛΙ (MUX 2)", "ΚΑΝΑΛΙ"), lambda p: p.replace("ΕΒΡΟΥ", "ΝΕΟΣ ΝΟΜΟΣ"),
	lambda p: re.sub(r"<td>\d\d</td><td>\d{3}</td>.*?</tr>", "</tr>", p), lambda p: "<html></html>"], ids=["another heading", "an unknown prefecture", "no channels", "no table"])
def test_a_page_that_looks_different_is_refused(change):
	assert change(page()) != page()
	with pytest.raises(ValueError):
		ert.parse(change(page()), Counter())


@pytest.mark.parametrize("cells", ["<td>21</td>", "<td>21</td><td>474 MHz</td>", "<td>21</td><td>474</td><td>28.0</td>"])
def test_a_row_that_is_not_understood_is_counted(cells):
	stats = Stats()
	lines = ert.parse(page().replace("<td>22</td><td>482</td>", cells), stats)
	assert stats[NOT_UNDERSTOOD] == 1 and "Vasilaki" not in {line.name for line in lines}


def test_the_source_is_read_by_the_workflow():
	assert ert.FEED in registry.WORKFLOW and not ert.FEED.complete and ert.FEED.feed in guard.read_baseline(guard.BASELINE)


# --- together with the frequency map ---

def both(tmp_path, monkeypatch):
	"""The regions with both feeds: {name: [MHz]}, {name: ID}."""
	feed = tmp_path / "gr-ert.json"
	network_feed.write(str(feed), ert.parse(page(), Stats()), "gr-ert", "terrestrial", "2026-12-29", source_fetched="2026-12-29T00:00:00Z")
	got, _ = run(tmp_path, monkeypatch, modules=[terrestrial_gr_fek], more={"terrestrial/gr-ert.json": feed.read_bytes()})
	return got, json.loads((tmp_path / "terrestrial-regions.json").read_text(encoding="utf-8"))["regions"]


def test_the_areas_of_the_frequency_map_stay_as_they_are(tmp_path, monkeypatch):
	"""Every area of the map with its channels and its ID, and no region per site of ERT."""
	got, regions = both(tmp_path, monkeypatch)
	assert {name: mhz for name, mhz in got.items() if not name.startswith("Greece: ")} == GREECE
	recorded = {r["key"]: r["id"] for r in json.loads((ROOT / "curated" / "terrestrial" / "region-ids.json").read_text(encoding="utf-8"))["regions"]}
	ids = {r["key"]: r["id"] for r in regions if not r["name"].startswith("Greece: ")}
	assert len(ids) == len(GREECE) + 1 and all(recorded[key] == ident for key, ident in ids.items() if key[:2] == "GR")
	assert got["Greece: channels in use"] == [306 + 8 * c for c in range(21, 49)]


def test_a_prefecture_has_the_channels_of_ert_and_of_the_areas_it_lies_in(tmp_path, monkeypatch):
	"""Attica: Athens, Corinth (the site Geraneia) and Sparta (Kythira), so the channels of Digea are in it too. Arta has a channel of ERT that is not in the map."""
	got, regions = both(tmp_path, monkeypatch)
	assert got["Greece: Attica, all sites"] == sorted({*GREECE["Athens"], *GREECE["Corinth"], *GREECE["Sparta"]})
	assert got["Greece: Evros, all sites"] == sorted({*GREECE["Evros"], *GREECE["Plaka"]})
	assert got["Greece: Arta, all sites"] == sorted({482, *GREECE["Acarnania and Ainos"]})
	assert {r["id"] for r in regions} >= {"gr:area:attica", "gr:area:evros", "gr:area:arta"}


def test_a_prefecture_that_is_an_area_of_the_map_is_not_there_twice(tmp_path, monkeypatch):
	got, _ = both(tmp_path, monkeypatch)
	twice = {name[len("Greece: "):-len(", all sites")] for name in got if name.endswith(", all sites")} & set(GREECE)
	assert twice == {"Dodecanese", "Evros"}  # more than the area of that name: with Kastellorizo, with Plaka
	assert "Greece: Cyclades, all sites" not in got


def test_every_area_of_the_map_has_its_prefectures():
	settings = json.loads((ROOT / "curated" / "terrestrial" / "regions.json").read_text(encoding="utf-8"))
	keys = {line.network for line in terrestrial_gr_fek.parse((ROOT / terrestrial_gr_fek.FILE).read_text(encoding="utf-8"), Counter())}
	assert keys == {k for k in settings["main"] if k[:2] == "GR"} == {k for k in settings["areas"] if k[:2] == "GR"}
	assert {a for k in keys for a in settings["areas"][k]} <= set(ert.PREFECTURES.values())
