"""The start frequency of se-koping (dvbgen/official/parsers/cables_se_koping.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("se-koping") == ("SE-kopingskabeltv", 314000, 6875, 3, 41001)
