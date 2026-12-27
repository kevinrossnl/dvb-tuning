"""The start frequency of ch-breitband (dvbgen/official/parsers/cables_ch_breitband.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("ch-breitband") == ("CH-breitband", 266000, 6900, 5, 186)
