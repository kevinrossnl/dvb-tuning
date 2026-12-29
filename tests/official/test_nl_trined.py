"""The start frequency of nl-trined (dvbgen/official/parsers/cables_nl_trined.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("nl-trined") == ("NL-trined", 304000, 6875, 5, 1000)
