"""Gibraltar: the one television channel of Gibraltar Freeview since 29 September 2020, entered by hand
(curated/terrestrial/gi-channel-plan.json; the rest of the tests: test_be_rtbf.py)."""
from collections import Counter

from dvbgen.official.parsers import terrestrial_gi_freeview

from test_be_rtbf import text
from test_bg_vivacom import run


def test_channel_30_without_a_system():
	"""Channel 56, closed that day, is not there; the announcement names no system."""
	lines = terrestrial_gi_freeview.parse(text(terrestrial_gi_freeview), Counter())
	assert [(line.name, line.values) for line in lines] == [("Gibraltar", {"centre_frequency": 546000000, "bandwidth": 0})]


def test_the_country_has_one_list(tmp_path, monkeypatch):
	assert run(tmp_path, monkeypatch, modules=[terrestrial_gi_freeview])[0] == {"Gibraltar: channels in use": [546]}
