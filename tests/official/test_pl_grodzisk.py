"""Grodziska Spółdzielnia Mieszkaniowa (PL cable): the frequencies of its page (dvbgen/official/parsers/cables_pl_grodzisk.py). The page is
made up in the form of the real one, with other frequencies."""
import pytest

from dvbgen.official import guard
from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_pl_grodzisk as grodzisk

from official_samples import data

SAMPLES = {"pl-grodzisk": "grodzisk-sample.html"}


def test_every_frequency_of_the_line():
	lines = grodzisk.parse(data("grodzisk-sample.html"), Stats())
	assert [(x.network, x.name, x.nid, x.values) for x in lines] == [("PL-grodziskaspoldzielniamieszkaniowa", "Grodziska Spółdzielnia Mieszkaniowa", None,
		{"frequency": f * 1000, "symbol_rate": 6900000, "modulation": 5}) for f in (250, 258, 266, 306, 314)]


@pytest.mark.parametrize("old, new", [("266,", "258,"), ("266,", "267,"), ("266,", "266.5,"), ("symbol rate – 6900", "symbol rate – auto"), ("QAM – 256", "QAM – 250"),
	("QAM – 256", ""), ("cyfrowej DVB-C", "cyfrowej DVB-T"), ("częstotliwości", "kanały")],
	ids=["a frequency twice", "another raster", "another notation", "no symbol rate", "no such modulation", "no modulation", "another standard", "no frequencies"])
def test_another_page_is_refused(old, new):
	text = data("grodzisk-sample.html", "r")
	assert old in text
	with pytest.raises(ValueError):
		grodzisk.parse(text.replace(old, new), Stats())


def test_the_workflow_reads_it():
	assert not grodzisk.FEED.maintainers and not grodzisk.FEED.start_values and not grodzisk.FEED.complete
	assert guard.read_baseline(guard.BASELINE)[grodzisk.FEED.feed] == {"transponders": 16, "networks": 1}
