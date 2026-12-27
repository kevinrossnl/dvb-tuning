"""Telia (FI cable): the channel bundles
(dvbgen/official/parsers/cables_fi_telia.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_fi_telia

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"fi-telia": "telia-sample.html"}


def test_telia_one_network_every_bundle_frequency():
	lines = cables_fi_telia.parse(data("telia-sample.html"), Counter())
	assert [(l.network, l.values) for l in lines] == [("FI-telia", {"frequency": f, "symbol_rate": 6900000, "modulation": 5})
		for f in (266000, 274000, 330000)]
	with pytest.raises(ValueError):
		cables_fi_telia.parse(b"<table><tr><td>Kanava</td></tr></table>", Counter())
