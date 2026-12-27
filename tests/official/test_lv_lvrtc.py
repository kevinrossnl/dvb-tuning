"""LVRTC (LV): the stations and their channels
(dvbgen/official/parsers/terrestrial_lv_lvrtc.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official import network_feed as feed, registry as sources

from official_samples import by_network, data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"lv-lvrtc": "lvrtc-sample.html"}


def test_lvrtc_one_network_per_station_with_the_channels_of_its_networks():
	"""LVRTC (LV): the table of digital TV stations (Network 1 to 6, an empty cell: not at that station). One network
	per station without the suffix "RTS"; system auto; a cell that is no channel (made up) is counted."""
	from dvbgen.official.parsers import terrestrial_lv_lvrtc as lv_lvrtc
	stats = Counter()
	lines = feed.unique(lv_lvrtc.parse(data("lvrtc-sample.html"), stats))
	nets = by_network(lines)
	assert set(nets) == {"LV-riga", "LV-berjozovka", "LV-kuldiga", "LV-viesite", "LV-vilakaaizpurve", "LV-testa"}
	channels = lambda key: sorted((l.frequency - 306000) // 8000 for l in nets[key])
	assert channels("LV-riga") == [28, 31, 43, 44, 45, 48] and channels("LV-berjozovka") == [27]
	assert channels("LV-testa") == [21] and stats["cells left out: no UHF channel"] == 1
	assert {l.name for l in nets["LV-riga"]} == {"Rīga"} and {l.name for l in nets["LV-vilakaaizpurve"]} == {"Viļaka Aizpurve"}
	assert all(l.values["bandwidth"] == 0 and "system" not in l.values and l.area is None for l in lines)
	with pytest.raises(ValueError):
		lv_lvrtc.parse(b"<table><tr><th>Station</th><th>Channel</th></tr></table>", Counter())
	assert not lv_lvrtc.FEED.maintainers and not lv_lvrtc.FEED.complete and lv_lvrtc.FEED in sources.WORKFLOW
