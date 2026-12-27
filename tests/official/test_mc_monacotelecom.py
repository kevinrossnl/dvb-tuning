"""The start frequency of mc-monacotelecom (dvbgen/official/parsers/cables_mc_monacotelecom.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("mc-monacotelecom") == ("MC-monacotelecom", 345125, 6875, 3, 44100)
