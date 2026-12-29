"""The start frequency of nl-kabelnoord (dvbgen/official/parsers/cables_nl_kabelnoord.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("nl-kabelnoord") == ("NL-kabelnoord", 306000, 6875, 5, 9100)
