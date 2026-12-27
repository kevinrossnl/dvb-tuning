"""Taiwan: the six channels of the frequency supply plan (the rest of the tests: test_be_rtbf.py)."""
from collections import Counter

from dvbgen.official import channelplan
from dvbgen.official.parsers import terrestrial_tw_moda

from test_be_rtbf import mhz, text


def test_six_channels_of_6_mhz_without_a_system():
	"""The plan names no system, so the lines have none (a scan then tries DVB-T and DVB-T2)."""
	assert mhz(terrestrial_tw_moda) == [533, 545, 557, 569, 581, 593]
	lines = terrestrial_tw_moda.parse(text(terrestrial_tw_moda), Counter())
	assert all(set(line.values) == {"centre_frequency", "bandwidth"} and line.values["bandwidth"] == 2 for line in lines)


def test_the_channel_plan_of_taiwan():
	plan = channelplan.plan_of("TW")
	assert plan.frequency(24) == 533000 and plan.frequency(34) == 593000 and plan.frequency(42) is None
	assert plan.bandwidth(533000) == channelplan.BANDWIDTH_6MHZ and plan.bandwidth(642000) is None
