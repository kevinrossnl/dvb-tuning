"""The start frequency of dk-aura (dvbgen/official/parsers/cables_dk_aura.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("dk-aura") == ("DK-aura", 234000, 6875, 5, 100)
