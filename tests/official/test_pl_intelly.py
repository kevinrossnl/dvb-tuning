"""The start frequency of pl-intelly (dvbgen/official/parsers/cables_pl_intelly.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("pl-intelly") == ("PL-intelly", 362000, 6875, 3, 1)
