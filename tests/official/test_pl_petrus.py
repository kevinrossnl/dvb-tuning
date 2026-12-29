"""The start frequency of pl-petrus (dvbgen/official/parsers/cables_pl_petrus.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("pl-petrus") == ("PL-petrus", 442000, 6900, 5, 3)
