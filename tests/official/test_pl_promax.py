"""The start frequency of pl-promax (dvbgen/official/parsers/cables_pl_promax.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("pl-promax") == ("PL-promax", 402000, 6875, 4, 319)
