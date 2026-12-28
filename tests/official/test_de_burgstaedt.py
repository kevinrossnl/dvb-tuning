"""GAG Burgstädt (DE cable): the list for Lunzenau (dvbgen/official/parsers/cables_de_burgstaedt.py). The text is made up in the layout of the
document, with other programmes. The reader of the blocks has its tests in test_de_satkabel.py."""
import pytest

from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_burgstaedt as burgstaedt

from official_samples import data

SAMPLES = {"de-burgstaedt": "burgstaedt-sample.txt"}


def test_every_channel_with_the_network_id_and_the_date():
	stats = Stats()
	lines = burgstaedt.parse(data("burgstaedt-sample.txt", "r"), stats)
	assert [x.frequency // 1000 for x in lines] == [*range(122, 171, 8), *range(314, 419, 8), *range(538, 611, 8), 802]
	assert {(x.network, x.nid, x.values["symbol_rate"]) for x in lines} == {("DE-gagburgstadtlunzenau", 1, 6900000)}
	assert [x.frequency // 1000 for x in lines if x.values["modulation"] == 3] == [394]
	assert stats.day == "2026-12-17" and not stats.rest


@pytest.mark.parametrize("old, new", [("Network ID: 0001", ""), ("Network ID: 0001", "Network ID: 70000"), ("Lunzenau", "Burgstädt"), ("Symbolrate 6900", "Symbolrate")],
	ids=["no network ID", "no valid network ID", "another place", "no symbol rate"])
def test_another_document_is_refused(old, new):
	text = data("burgstaedt-sample.txt", "r")
	assert old in text
	with pytest.raises(ValueError):
		burgstaedt.parse(text.replace(old, new), Stats())
