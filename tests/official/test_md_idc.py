"""IDC (MD cable): the list the maintainers read (dvbgen/official/parsers/cables_md_idc.py), as the text of page 9 of the document gives it."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_md_idc as idc

LOW = [320500 + 8000 * n for n in range(13)]  # in MHz with a comma
HIGH = list(range(554000, 626001, 8000))  # in kHz
BUNDLES = [*range(10, 16), *range(1, 8)]  # the numbers of the low rows, as in the table
ROW = "   Ствол {:<11}{:<16}64QAM             6900\n"
TEXT = ("-\n                   400.500.\n             NIT\n   Частота          Частота        Модуляция      Симв.скорость\n"
	+ "".join(ROW.format(n, f"{khz // 1000},50") for n, khz in zip(BUNDLES, LOW)) + "".join(ROW.format(n, khz) for n, khz in enumerate(HIGH, 16))
	+ "Частота NIT             554000\nПримечание: Частота NIT для настройки SD- и HD-каналов -\n554000 кГц\n")


def test_every_row_of_the_table():
	lines = idc.parse(TEXT, Stats())
	assert [(x.network, x.values) for x in lines] == [("MD-idc", {"frequency": khz, "symbol_rate": 6900000, "modulation": 3}) for khz in LOW + HIGH]
	assert len(lines) == 23


@pytest.mark.parametrize("old, new", [("586000", "-"), ("626000", "618000"), ("626000", "926000"), ("626000", "622000"), ("Ствол 25", "Ствол 24"),
	("360,50          64QAM", "360,50          512QAM"), ("360,50          64QAM             6900", "360,50          64QAM             69"),
	("Частота NIT             554000", "Частота NIT             546000"), ("Частота NIT             554000", "")],
	ids=["a row without a frequency", "twice", "no cable frequency", "too close", "a number twice", "another modulation", "another rate", "a NIT that is not in the table", "no NIT"])
def test_another_document_is_refused(old, new):
	assert old in TEXT
	with pytest.raises(ValueError):
		idc.parse(TEXT.replace(old, new, 1), Stats())


def test_a_table_that_is_too_short_or_not_there_is_refused():
	for text in (TEXT[TEXT.index("Частота NIT"):], "\n".join(line for line in TEXT.split("\n") if ",50" not in line)):
		with pytest.raises(ValueError):
			idc.parse(text, Stats())


def test_the_feed_is_of_the_maintainers_and_has_a_lower_limit():
	assert idc.FEED.maintainers and idc.FEED.feed == "cables/md-idc.json"
	assert guard.read_baseline(guard.BASELINE)[idc.FEED.feed] == {"transponders": 23, "networks": 1}
