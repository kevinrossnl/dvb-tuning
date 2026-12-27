"""The start frequency of dk-glenten (dvbgen/official/parsers/cables_dk_glenten.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("dk-glenten") == ("DK-glenten", 434000, 6875, 5, 1)
