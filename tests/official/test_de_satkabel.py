"""SAT-Kabel (DE cable): the channel lists of seven places (dvbgen/official/parsers/cables_de_satkabel.py) and the reader of their blocks
(_channelblocks.py). The texts are made up in the layout of the documents, with other programmes."""
import pytest

from dvbgen.official import fetch
from dvbgen.official.common import Stats
from dvbgen.official.parsers import _channelblocks as blocks
from dvbgen.official.parsers import cables_de_satkabel as satkabel

from official_samples import by_network, data, folder_files

SAMPLES = {"de-satkabel": "satkabel"}
BASE = [*range(122, 171, 8), *range(306, 427, 8)]


@pytest.fixture(autouse=True)
def text_samples(monkeypatch):
	monkeypatch.setattr(fetch, "pdf_text", lambda b: b.decode("utf-8"))


def values(lines):
	return {x.frequency // 1000: (x.values["symbol_rate"] // 1000, x.values["modulation"]) for x in lines}


def read(text, place="Geithain", stats=None):
	return blocks.lines_of_blocks(text, "DE", "x", place, Stats() if stats is None else stats, 20)


def test_a_network_per_place_with_the_values_of_every_channel():
	stats = Stats()
	found = {k: values(v) for k, v in by_network(satkabel.parse(folder_files("satkabel"), stats)).items()}
	plain = {mhz: (6900, 5) for mhz in BASE}
	assert found == {
		"DE-satkabelchemnitzadelsberg": {**plain, 394: (6875, 3), 610: (6900, 5), 626: (6900, 5)},  # with the test channels
		"DE-satkabelgeithain": {**plain, 418: (6900, 3)},
		"DE-satkabelniederfrohna": {**plain, 114: (6875, 3), 394: (6111, 3)},
		"DE-satkabelwittgensdorfchemnitzerstr": plain,
		"DE-satkabelwittgensdorfherzogshohe": plain,
		"DE-satkabelwittgensdorfoberdorf": {**plain, 394: (6900, 3), 802: (6900, 5)},  # the symbol rate is at its top
		"DE-satkabelwittgensdorfsteinberg": {mhz: (6900, 5) for mhz in BASE[:21]}}
	assert [(x.network, x.frequency, x.status) for x in stats.rest] == [("DE-satkabelgeithain", 514000, "inactive")]


@pytest.mark.parametrize("old, new, message", [
	("S 23/ 322 MHz", "S 23/ 330 MHz", "S 23 is not at 330"), ("S 23/ 322 MHz", "S 22/ 314 MHz", "314 MHz is there twice"), ("S 23/ 322 MHz", "S 23         ", "S 23: not one"),
	("6900/ 64 QAM", "6900/ 65 QAM", "65-QAM"), ("6900/ 64 QAM", "9900/ 64 QAM", "9900 kBd"), ("6900/ 64 QAM", "", "S 35: not one"), ("6900/ 64 QAM", "418 MHz/ 64 QAM", "S 35: not one"),
	("S 23/ 322 MHz", "X 23/ 322 MHz", "S 22: not one"), ("Geithain", "Göritzhain", "not the channel list"), ("empfangbare", "", "not the channel list")],
	ids=["another channel", "twice", "no frequency", "no modulation of cable", "no symbol rate of cable", "no values", "two frequencies", "an unknown channel name", "another place", "no list"])
def test_another_document_is_refused(old, new, message):
	text = data("satkabel/geithain.pdf", "r")
	assert old in text
	with pytest.raises(ValueError, match=message):
		read(text.replace(old, new))


def test_a_short_list_and_a_list_without_its_symbol_rate_are_refused():
	text = data("satkabel/geithain.pdf", "r")
	with pytest.raises(ValueError, match="fewer than 20"):
		read(text[:text.index("S 31/")])
	with pytest.raises(ValueError, match="not one frequency and one symbol rate"):
		read(data("satkabel/wittgensdorf-oberdorf.pdf", "r").replace("Symbolrate 6900", ""), "Oberdorf")


def test_all_places_or_nothing(tmp_path):
	files = folder_files("satkabel")
	with pytest.raises(ValueError, match="geithain.pdf"):
		satkabel.parse({k: v for k, v in files.items() if k != "geithain.pdf"}, Stats())
	with pytest.raises(ValueError, match="^geithain.pdf: not the channel list"):  # the document of another place
		satkabel.parse({**files, "geithain.pdf": files["niederfrohna.pdf"]}, Stats())


def test_the_addresses_are_fixed():
	entries = dict(satkabel.FEED.file_entries())
	assert set(entries) == set(folder_files("satkabel"))
	assert entries["wittgensdorf-herzogshoehe.pdf"] == "https://synology.skdatahub.de/Kanalbelegungen/Wittgensdorf_Herzogsh%C3%B6he_digital.pdf"


@pytest.mark.parametrize("name, mhz", [("S2", 114), ("S3", 121), ("S20", 240), ("S21", 306), ("S41", 466), ("K21", 474), ("K65", 826), ("D23", 490), ("D122", 122),
	("S1", None), ("S42", None), ("K70", None), ("D20", None)])
def test_the_frequency_of_a_channel(name, mhz):
	assert blocks.channel_mhz(name[0], int(name[1:])) == mhz


def test_one_set_of_values_per_frequency():
	assert values(blocks.strict_lines("DE", "x", [(114, 6900, 256), (114, 6900, 256)])) == {114: (6900, 5)}
	for rows in ([(114, 6900, 256), (114, 6900, 64)], [(73, 6900, 256)], []):
		with pytest.raises(ValueError):
			blocks.strict_lines("DE", "x", rows)
