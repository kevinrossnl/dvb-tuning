"""The start frequency of pl-koba (dvbgen/official/parsers/cables_pl_koba.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("pl-koba") == ("PL-koba", 298000, 6952, 5, None)
