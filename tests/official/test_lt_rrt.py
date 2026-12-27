"""RRT (LT): the tables of the digital networks
(dvbgen/official/parsers/terrestrial_lt_rrt.py), on a trimmed copy of the source."""
from collections import Counter

from dvbgen.official.parsers import terrestrial_lt_rrt

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"lt-rrt": "rrt-sample.html"}


def test_rrt_one_network_per_site_of_each_channel_row():
	stats = Counter()
	lines = terrestrial_lt_rrt.parse(data("rrt-sample.html"), stats)
	nets = by_network(lines)
	assert sorted(l.values["centre_frequency"] // 1000000 for l in nets["LT-vilnius"]) == [554, 610, 690]
	assert sorted(l.values["centre_frequency"] // 1000000 for l in nets["LT-kaunas"]) == [474, 570, 658]
	assert "LT-akmene" not in nets and "LT-nakmene" in nets
	assert all(70 < l.values["centre_frequency"] // 1000000 for l in lines)  # the radio table is not read
	assert terrestrial_lt_rrt.sites("Papliauškų k. (Elektrėnų sav.), Trakai") == ["Papliauškų k.", "Trakai"]
