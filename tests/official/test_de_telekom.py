"""Telekom Zuhause Kabel (DE cable): the lists of five regions (dvbgen/official/parsers/cables_de_telekom.py). The text is made up in the layout of the
documents, with other programmes."""
import pytest

from dvbgen.official import fetch, guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_telekom as telekom

from official_samples import by_network, folder_files

SAMPLES = {"de-telekom": "telekom"}
WEST, NORD = "PL-West-01.pdf", "PL-Nord-01.pdf"


@pytest.fixture(autouse=True)
def text_samples(monkeypatch):
	monkeypatch.setattr(fetch, "pdf_text", lambda b: b.decode("utf-8"))


def test_a_network_per_region_and_the_modulation_only_where_the_list_has_it():
	nets = by_network(telekom.parse(folder_files("telekom"), Stats()))
	assert {k.removeprefix("DE-telekomzuhausekabel"): len(v) for k, v in nets.items()} == {"nord": 47, "ost": 47, "mitte": 46, "west": 46, "sud": 46}
	assert {v[0].name for v in nets.values()} == {f"Telekom Zuhause Kabel {r}" for r in ("Nord", "Ost", "Mitte", "West", "Süd")}
	assert {x.values["symbol_rate"] for v in nets.values() for x in v} == {6900000}
	assert {k: {x.values.get("modulation") for x in v} for k, v in nets.items()} == {k: {5} if k.endswith("west") else {None} for k in nets}
	mhz = {k: {x.frequency // 1000 for x in v} for k, v in nets.items()}
	assert mhz["DE-telekomzuhausekabelnord"] - mhz["DE-telekomzuhausekabelwest"] == {370}
	assert not {m for v in mhz.values() for m in v} & {114, 122, 130}  # places in the list of the television


@pytest.mark.parametrize("file, old, new, message", [
	(NORD, "PL-Nord-01", "PL-Neu-01", "no list of one of the regions"),
	(NORD, "PL-Nord-01", "PL-West-01", "or a second one"),
	(NORD, "S41", "S40", "not on 466 MHz"),
	(NORD, "474       K21", "          K21", "without a frequency"),
	(NORD, "Programm 0", "Programm 1", "other frequencies than West"),
	(WEST, "256QAM sowie 6,9", "siehe unten", "not one modulation"),
	(WEST, "256QAM sowie 6,9", "256QAM sowie 7,9", "no values of a German"),
	(NORD, "       K", "       X", "frequencies instead of")])
def test_another_document_is_refused(tmp_path, file, old, new, message):
	files = folder_files("telekom")
	with open(files[file], encoding="utf-8") as f:
		text = f.read()
	assert old in text
	(tmp_path / file).write_text(text.replace(old, new), encoding="utf-8")
	with pytest.raises(ValueError, match=message):
		telekom.parse({**files, file: str(tmp_path / file)}, Stats())


def test_a_missing_list_is_refused():
	files = folder_files("telekom")
	del files[NORD]
	with pytest.raises(ValueError, match="no list of Nord"):
		telekom.parse(files, Stats())


def test_the_feed_has_five_fixed_addresses_and_a_lower_limit():
	assert telekom.FEED.pattern is None and len(telekom.FEED.file_entries()) == 5 and not telekom.FEED.maintainers
	assert guard.read_baseline(guard.BASELINE)[telekom.FEED.feed] == {"transponders": 232, "networks": 5}
