"""The start frequency of dk-jordrup (dvbgen/official/parsers/cables_dk_jordrup.py): its values as the provider gives them. The rules for all
start frequencies: test_at_kufnet.py."""
from test_at_kufnet import value


def test_the_values_of_the_provider():
	assert value("dk-jordrup") == ("DK-jordrupantenneforening", 346000, 6900, 5, 100)
