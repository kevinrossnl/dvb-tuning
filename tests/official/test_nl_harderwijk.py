"""The start frequency of nl-harderwijk (dvbgen/official/parsers/cables_nl_harderwijk.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("nl-harderwijk") == ("NL-caiharderwijk", 456000, 6900, 3, 3355)
