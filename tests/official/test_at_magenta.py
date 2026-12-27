"""Magenta (AT cable): the start values per region
(dvbgen/official/parsers/cables_at_magenta.py), on a trimmed copy of the source."""
from collections import Counter

import pytest

from dvbgen.official.parsers import cables_at_magenta as at_magenta

from official_samples import data

# the trimmed copy in tests/data/cables-terrestrial/ of each source of the workflow (official_samples.raw_dir)
SAMPLES = {"at-magenta": "magenta-sample.txt"}


def test_magenta_start_frequency_and_network_id_per_region():
	text = data("magenta-sample.txt", "r")
	lines = at_magenta.parse(text, Counter())
	nets = {l.network: l for l in lines}
	assert len(lines) == 9
	tirol = nets["AT-magentatirol"]
	assert tirol.name == "Magenta Tirol" and tirol.nid == 43177
	assert tirol.values == {"frequency": 410000, "symbol_rate": 6900000, "modulation": 5}
	assert nets["AT-magentavorarlberg"].nid == 511  # "00511"
	assert nets["AT-magentawrneustadtbaden"].values["frequency"] == 338000 and nets["AT-magentawrneustadtbaden"].nid == 43170
	assert at_magenta.stand(text) == "April 2019"
	with pytest.raises(ValueError):
		at_magenta.parse(text.replace("Symbolrate", "Rate"), Counter())
