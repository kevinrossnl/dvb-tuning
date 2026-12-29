"""The start frequency of pl-telpol (dvbgen/official/parsers/cables_pl_telpol.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("pl-telpol") == ("PL-telpol", 610000, 6875, 5, 1)
