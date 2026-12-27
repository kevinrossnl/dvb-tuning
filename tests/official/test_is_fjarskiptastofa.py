"""Fjarskiptastofa (IS): the matrix of UHF channels
(dvbgen/official/parsers/terrestrial_is_fjarskiptastofa.py), on a trimmed copy of the source."""
from collections import Counter

from dvbgen.official import network_feed as feed
from dvbgen.official.parsers import terrestrial_is_fjarskiptastofa

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"is-fjarskiptastofa": "fjarskiptastofa-sample.xls"}


def test_fjarskiptastofa_one_network_per_region_from_the_matrix():
	stats = Counter()
	lines = terrestrial_is_fjarskiptastofa.parse(data("fjarskiptastofa-sample.xls"), stats)
	nets = by_network(feed.unique(lines))
	assert {k: sorted(l.values["centre_frequency"] // 1000000 for l in v) for k, v in nets.items()} == {
		"IS-svlandogvesturland": [514], "IS-breidarfjordur": [490, 522, 650]}
	assert nets["IS-breidarfjordur"][0].name == "Breiðarfjörður"
