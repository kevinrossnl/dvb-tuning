"""The start frequency of bg-vivacomcable (dvbgen/official/parsers/cables_bg_vivacomcable.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("bg-vivacomcable") == ("BG-vivacom", 183000, 6875, 5, None)
