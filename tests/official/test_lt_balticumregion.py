"""The start frequency of lt-balticumregion (dvbgen/official/parsers/cables_lt_balticumregion.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("lt-balticumregion") == ("LT-balticumtvoutsidethecity", 234000, 6875, 3, None)
