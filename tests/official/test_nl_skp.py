"""The start frequency of nl-skp (dvbgen/official/parsers/cables_nl_skp.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("nl-skp") == ("NL-skppijnacker", 554000, 6900, 3, 8888)
