"""The start frequency of pl-rtk (dvbgen/official/parsers/cables_pl_rtk.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("pl-rtk") == ("PL-rtknowysacz", 682000, 6875, 5, 72)
