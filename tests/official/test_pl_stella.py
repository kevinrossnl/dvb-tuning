"""Stella (PL cable): the table with the frequencies (dvbgen/official/parsers/cables_pl_stella.py). The text is made up in the layout of the
document, with other programmes and other channels."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_pl_stella as stella

from official_samples import data

SAMPLES = {"pl-stella": "stella-sample.txt"}


def test_every_row_of_the_table_is_a_line():
	stats = Stats()
	lines = stella.parse(data("stella-sample.txt", "r"), stats)
	assert [x.frequency // 1000 for x in lines] == [114, 122, 130, *range(546, 763, 8)]
	assert {(x.network, x.name, x.nid, x.tsid, x.values["symbol_rate"], x.values["modulation"]) for x in lines} == {("PL-stella", "Stella", 65281, None, 6900000, 3)}
	assert stats.day == "2026-10-01"


@pytest.mark.parametrize("old, new, message", [
	("K30             546", "K30             554", "K30 is not at 554"), ("K30             546", "K30                ", "without its number"), ("K57", "K58", "K58 is not at"),
	("  4   K30", "  5   K30", "missing or there twice"), ("QAM64", "QAM", "modulation"), ("SR: 6900 kS/s", "SR: auto", "symbol rate"), ("SR: 6900", "SR: 9900", "9900 kBd"),
	("Network ID: 65281", "Network ID: 70000", "70000"), ("Parametry sygnału", "Parametry", "not the channel list"), ("Wykaz kanałów", "Lista kanałów", "not the channel list")],
	ids=["another channel", "no frequency", "a frequency of another channel", "a row twice", "no modulation", "no symbol rate", "no symbol rate of cable", "no network ID of DVB",
		"no table", "another title"])
def test_another_document_is_refused(old, new, message):
	text = data("stella-sample.txt", "r")
	assert old in text
	with pytest.raises(ValueError, match=message):
		stella.parse(text.replace(old, new), Stats())


def test_a_short_table_is_refused():
	rows = data("stella-sample.txt", "r").splitlines()
	with pytest.raises(ValueError, match="fewer than 30"):
		stella.parse("\n".join(r for r in rows if not any(c in r for c in ("K55", "K56", "K57"))), Stats())


def test_the_workflow_reads_it():
	assert not stella.FEED.maintainers and not stella.FEED.start_values and not stella.FEED.complete
	assert guard.read_baseline(guard.BASELINE)[stella.FEED.feed] == {"transponders": 49, "networks": 1}
