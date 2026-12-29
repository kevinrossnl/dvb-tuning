"""The start frequency of nl-skv (dvbgen/official/parsers/cables_nl_skv.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("nl-skv") == ("NL-skv", 234000, 6875, 3, 9641)
