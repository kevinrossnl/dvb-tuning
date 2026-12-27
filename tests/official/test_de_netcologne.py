"""NetCologne (DE cable): the channel list with frequencies (dvbgen/official/parsers/cables_de_netcologne.py), on a trimmed
copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.common import Stats
from dvbgen.official.parsers import cables_de_netcologne as netcologne

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"de-netcologne": "netcologne-sample.txt"}


def test_every_frequency_once_without_a_modulation():
	stats = Stats()
	lines = netcologne.parse(data("netcologne-sample.txt", "r"), stats)
	assert [x.frequency // 1000 for x in lines] == [113, 121, 322, 338, 346, 354, 386, 442, 466, 474, 482, 490, 498, 570, 586]
	assert {(x.network, x.name, x.nid) for x in lines} == {("DE-netcologne", "NetCologne", None)}
	assert all(x.values["symbol_rate"] == 6900000 and "modulation" not in x.values for x in lines)


def test_a_channel_that_does_not_fit_its_frequency_is_left_out():
	"""The edition of June 2026 has K30/564 (546 MHz) next to K30/546."""
	stats = Stats()
	netcologne.parse(data("netcologne-sample.txt", "r"), stats)
	assert [(x.frequency // 1000, x.status) for x in stats.rest] == [(564, "implausible")]


def test_the_feed_names_the_list_the_symbol_rate_is_from():
	for text in (netcologne.FEED.terms, netcologne.FEED.attribution):
		assert "symbol rate" in text and "oe-alliance" in text


def test_a_changed_document_is_refused():
	with pytest.raises(ValueError, match="has the document changed"):
		netcologne.parse(data("netcologne-sample.txt", "r").replace("/", " "), Counter())
